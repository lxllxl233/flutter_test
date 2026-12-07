"""Allure 报告生成器：使用 QProcess，避免阻塞界面。"""
from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, Signal


class AllureRunner(QObject):
    """一次生成一个 Allure HTML 报告。"""

    completed = Signal(bool, str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._process: QProcess | None = None
        self._log_path: Path | None = None
        self._temp_dir: Path | None = None
        self._output_index: Path | None = None
        self._failed = False

    @property
    def busy(self) -> bool:
        return (
            self._process is not None
            and self._process.state() != QProcess.ProcessState.NotRunning
        )

    def start(self, record: Path) -> bool:
        if self.busy:
            self.completed.emit(False, '已有 Allure 报告任务正在运行')
            return False
        if not list(record.glob('*-result.json')):
            self.completed.emit(
                False,
                '该构建记录没有 Allure 原始结果（*-result.json），无法生成报告。',
            )
            return False
        allure = shutil.which('allure')
        if not allure:
            self.completed.emit(False, '未找到 allure 命令，请先安装 Allure CLI。')
            return False
        output = record / 'report'
        try:
            output.mkdir(parents=True, exist_ok=True)
            self._output_index = output / 'index.html'
            self._temp_dir = self._make_temp_dir(record)
        except OSError as exc:
            self._cleanup()
            self.completed.emit(False, f'无法准备 Allure 报告目录：{exc}')
            return False
        self._log_path = self._temp_dir / 'allure.log'
        self._failed = False

        process = QProcess(self)
        process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        process.setStandardInputFile(QProcess.nullDevice())
        process.setStandardOutputFile(str(self._log_path), QProcess.OpenModeFlag.Append)
        process.finished.connect(self._on_finished)
        process.errorOccurred.connect(self._on_error)
        process.setProcessEnvironment(self._process_environment())
        if sys.platform == 'win32':
            try:
                process.setCreateProcessArgumentsModifier(_hide_console_window)
            except AttributeError:
                pass
        self._process = process
        process.start(
            allure,
            ['generate', str(record), '-o', str(output), '--clean', '--single-file'],
        )
        return True

    @staticmethod
    def _make_temp_dir(record: Path) -> Path:
        """为 Java/Allure 准备一个可写临时目录。

        Windows 上从桌面快捷方式或 IDE 启动时，进程可能继承失效的
        TEMP/TMP；Allure 的 ``Files.createTempDirectory`` 会因此失败。
        优先使用系统临时目录，失败时退回到构建记录内的隐藏目录。
        """
        try:
            return Path(tempfile.mkdtemp(prefix='flutter_test_allure_'))
        except OSError:
            fallback = record / '.allure-tmp'
            fallback.mkdir(parents=True, exist_ok=True)
            return fallback

    def _process_environment(self) -> QProcessEnvironment:
        env = QProcessEnvironment.systemEnvironment()
        if self._temp_dir is None:
            return env
        temp_dir = str(self._temp_dir)
        for key in ('TEMP', 'TMP', 'TMPDIR'):
            env.insert(key, temp_dir)
        java_opts = env.value('JAVA_OPTS', '').strip()
        tmp_option = f'-Djava.io.tmpdir="{temp_dir}"'
        env.insert('JAVA_OPTS', f'{java_opts} {tmp_option}'.strip())
        return env

    def _on_finished(self, exit_code: int, _status) -> None:
        if self._failed:
            return
        log = ''
        if self._log_path is not None:
            try:
                log = self._log_path.read_text(encoding='utf-8', errors='replace')
            except OSError:
                pass
        index_exists = self._output_index is not None and self._output_index.is_file()
        self._cleanup()
        if exit_code == 0 and index_exists:
            self.completed.emit(True, 'Allure 报告生成完成')
        else:
            lines = [line.strip() for line in log.splitlines() if line.strip()]
            tail = lines[-6:]
            cause = next(
                (line for line in lines if line.startswith('Caused by:')),
                None,
            )
            if cause and cause not in tail:
                tail.insert(0, cause)
            message = '\n'.join(tail) if tail else f'allure 退出码 {exit_code}'
            self.completed.emit(False, message)

    def _on_error(self, error: QProcess.ProcessError) -> None:
        if error != QProcess.ProcessError.FailedToStart:
            return
        self._failed = True
        message = self._process.errorString() if self._process is not None else '启动失败'
        self._cleanup()
        self.completed.emit(False, f'Allure 启动失败：{message}')

    def _cleanup(self) -> None:
        if self._log_path is not None:
            try:
                self._log_path.unlink(missing_ok=True)
            except OSError:
                pass
        self._log_path = None
        if self._temp_dir is not None:
            shutil.rmtree(self._temp_dir, ignore_errors=True)
        self._temp_dir = None
        self._process = None
        self._output_index = None


def _hide_console_window(arguments) -> None:
    try:
        arguments.flags |= 0x08000000
    except AttributeError:
        pass
