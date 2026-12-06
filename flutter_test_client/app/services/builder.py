"""构建运行器：用 QProcess 启动项目，实时回传控制台输出。"""
from __future__ import annotations

import codecs
import os
import shlex
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QElapsedTimer, QObject, QProcess, QProcessEnvironment, QTimer, Signal


@dataclass(frozen=True)
class BuildTarget:
    command: list[str]
    cwd: Path
    description: str
    framework_mode: bool = False
    case_ids: tuple[str, ...] = ()
    task_path: Path | None = None


def _project_python(project: Path) -> str:
    """优先用项目自己的虚拟环境，避免客户端环境缺少框架依赖。"""
    candidates = (
        project / '.venv' / 'Scripts' / 'python.exe',
        project.parent / '.venv' / 'Scripts' / 'python.exe',
        project / '.venv' / 'bin' / 'python',
        project.parent / '.venv' / 'bin' / 'python',
    )
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return sys.executable


def resolve_target(
    project: Path,
    env_stem: str | None = None,
    case_ids: list[str] | None = None,
    task_path: Path | None = None,
) -> BuildTarget | None:
    """按项目布局选择构建入口，并记录本次选择范围。"""
    project = project.resolve()
    python = _project_python(project)
    selected = tuple(str(item) for item in (case_ids or []) if str(item).strip())
    suffix = ''
    if selected:
        suffix = f' · 当前 {len(selected)} 条用例'
    elif task_path is not None:
        suffix = f' · 测试计划 {task_path.stem}'

    if (project / 'main.py').is_file():
        return BuildTarget(
            command=[python, str(project / 'main.py')],
            cwd=project,
            description=f'{project.name}/main.py{suffix}',
            case_ids=selected,
            task_path=task_path,
        )

    if (project.parent / 'main.py').is_file():
        return BuildTarget(
            command=[python, str(project.parent / 'main.py')],
            cwd=project.parent,
            description=(
                f'框架入口 {project.parent.name}/main.py · 项目 {project.name}{suffix}'
            ),
            framework_mode=True,
            case_ids=selected,
            task_path=task_path,
        )

    cases_dir = project / 'cases'
    if cases_dir.is_dir() and not selected and task_path is None:
        return BuildTarget(
            command=[python, '-m', 'pytest', str(cases_dir), '-q'],
            cwd=project.parent,
            description=f'pytest {project.name}/cases',
            framework_mode=True,
        )
    return None


def shell_join(command: list[str]) -> str:
    if sys.platform == 'win32':
        return ' '.join(shlex.quote(part) if ' ' in part else part for part in command)
    return shlex.join(command)


class BuildRunner(QObject):
    """一次只运行一个构建任务。"""

    started = Signal(str)
    output = Signal(str)
    finished = Signal(int, float)
    failed = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._process: QProcess | None = None
        self._timer = QElapsedTimer()
        self._decoder = codecs.getincrementaldecoder('utf-8')(errors='replace')
        self._started = False
        self._failed_emitted = False
        self._log_path: Path | None = None
        self._log_offset = 0
        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(120)
        self._poll_timer.timeout.connect(self._flush_log)

    @property
    def running(self) -> bool:
        return (
            self._process is not None
            and self._process.state() != QProcess.ProcessState.NotRunning
        )

    def start(
        self,
        project: Path,
        env_stem: str | None = None,
        case_ids: list[str] | None = None,
        task_path: Path | None = None,
    ) -> bool:
        if self.running:
            self.failed.emit('已有构建任务正在运行')
            return False

        target = resolve_target(project, env_stem, case_ids, task_path)
        if target is None:
            self.failed.emit(
                '未找到构建入口：需要项目根目录或上级目录存在 main.py，'
                '或者项目下存在 cases 目录。'
            )
            return False

        self._cleanup_log()
        file_descriptor, log_name = tempfile.mkstemp(
            prefix='flutter_test_build_', suffix='.log'
        )
        os.close(file_descriptor)
        self._log_path = Path(log_name)
        self._log_offset = 0

        process = QProcess(self)
        process.setWorkingDirectory(str(target.cwd))
        process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        process.setStandardInputFile(QProcess.nullDevice())
        process.setStandardOutputFile(
            str(self._log_path), QProcess.OpenModeFlag.Append
        )
        environment = QProcessEnvironment.systemEnvironment()
        environment.insert('PYTHONIOENCODING', 'utf-8')
        environment.insert('PYTHONUNBUFFERED', '1')
        environment.insert('PYTHONUTF8', '1')
        if env_stem:
            environment.insert('FRAME_TEST_BED', env_stem)
        if target.framework_mode:
            environment.insert('FRAME_PROJECT_NAME', project.name)
            environment.insert('FRAME_PROJECT_ROOT', str(project.parent))
            if target.case_ids:
                environment.insert('FRAME_CASE_IDS', ','.join(target.case_ids))
            elif target.task_path is not None:
                task_root = project.resolve() / 'task'
                try:
                    task_name = target.task_path.relative_to(task_root).with_suffix('')
                    environment.insert('FRAME_TASK', task_name.as_posix())
                except ValueError:
                    environment.insert('FRAME_TASK', target.task_path.stem)
        process.setProcessEnvironment(environment)

        if sys.platform == 'win32':
            try:
                process.setCreateProcessArgumentsModifier(_hide_console_window)
            except AttributeError:
                pass

        process.started.connect(self._on_process_started)
        process.finished.connect(self._on_finished)
        process.errorOccurred.connect(self._on_error)

        self._process = process
        self._decoder = codecs.getincrementaldecoder('utf-8')(errors='replace')
        self._started = False
        self._failed_emitted = False
        self._timer.start()
        self._poll_timer.start()
        self.started.emit(f'{shell_join(target.command)}\n工作目录：{target.cwd}\n')
        process.start(target.command[0], target.command[1:])
        return True

    def _on_process_started(self) -> None:
        self._started = True

    def _flush_log(self) -> None:
        if self._log_path is None:
            return
        try:
            with self._log_path.open('rb') as handle:
                handle.seek(self._log_offset)
                chunk = handle.read()
        except OSError:
            return
        if not chunk:
            return
        self._log_offset += len(chunk)
        text = self._decoder.decode(chunk)
        if text:
            self.output.emit(text)

    def _cleanup_log(self) -> None:
        self._poll_timer.stop()
        if self._log_path is None:
            return
        try:
            self._log_path.unlink(missing_ok=True)
        except OSError:
            pass
        self._log_path = None
        self._log_offset = 0


    def stop(self) -> None:
        process = self._process
        if process is None or process.state() == QProcess.ProcessState.NotRunning:
            return
        process.terminate()
        QTimer.singleShot(1500, self._kill_if_running)

    def _kill_if_running(self) -> None:
        process = self._process
        if process is not None and process.state() != QProcess.ProcessState.NotRunning:
            process.kill()

    def _on_finished(self, exit_code: int, _status) -> None:
        if self._failed_emitted:
            return
        if not self._started:
            return
        self._poll_timer.stop()
        self._flush_log()
        tail = self._decoder.decode(b'', final=True)
        if tail:
            self.output.emit(tail)
        elapsed = self._timer.elapsed() / 1000 if self._timer.isValid() else 0.0
        self.finished.emit(exit_code, elapsed)
        self._started = False
        self._cleanup_log()

    def _on_error(self, error: QProcess.ProcessError) -> None:
        if error != QProcess.ProcessError.FailedToStart:
            return
        self._failed_emitted = True
        self._poll_timer.stop()
        self._flush_log()
        process = self._process
        message = process.errorString() if process is not None else '进程启动失败'
        self._cleanup_log()
        self.failed.emit(f'启动失败：{message}')


def _hide_console_window(arguments) -> None:
    """Windows 下不弹出额外控制台窗口。"""
    try:
        arguments.flags |= 0x08000000  # CREATE_NO_WINDOW
    except AttributeError:
        pass
