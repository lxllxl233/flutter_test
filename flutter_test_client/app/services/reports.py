"""Allure 报告生成器：使用 QProcess，避免阻塞界面。"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, Signal


class AllureRunner(QObject):
    """一次生成一个 Allure HTML 报告。"""

    completed = Signal(bool, str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._process: QProcess | None = None
        self._log_path: Path | None = None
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
        allure = shutil.which('allure')
        if not allure:
            self.completed.emit(False, '未找到 allure 命令，请先安装 Allure CLI。')
            return False
        output = record / 'report'
        output.mkdir(parents=True, exist_ok=True)
        self._output_index = output / 'index.html'

        fd, log_name = tempfile.mkstemp(prefix='flutter_test_allure_', suffix='.log')
        os.close(fd)
        self._log_path = Path(log_name)
        self._failed = False

        process = QProcess(self)
        process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        process.setStandardInputFile(QProcess.nullDevice())
        process.setStandardOutputFile(str(self._log_path), QProcess.OpenModeFlag.Append)
        process.finished.connect(self._on_finished)
        process.errorOccurred.connect(self._on_error)
        if sys.platform == 'win32':
            try:
                process.setCreateProcessArgumentsModifier(_hide_console_window)
            except AttributeError:
                pass
        self._process = process
        process.start(allure, ['generate', str(record), '-o', str(output), '--clean'])
        return True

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
            tail = log.strip().splitlines()[-6:]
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
        self._process = None
        self._output_index = None


def _hide_console_window(arguments) -> None:
    try:
        arguments.flags |= 0x08000000
    except AttributeError:
        pass
