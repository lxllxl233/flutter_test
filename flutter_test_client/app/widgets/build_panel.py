"""底部构建与调试窗口。"""
from __future__ import annotations

import re
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QPalette, QTextCursor
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.services.builder import BuildRunner
from app.theme import ERROR, ERROR_CONTAINER, MUTED, PRIMARY, SUCCESS, SUCCESS_CONTAINER

_ANSI_RE = re.compile(r'\x1b\[[0-9;]*[A-Za-z]')
_PASSED_RE = re.compile(r'(\d+)\s+passed', re.I)
_FAILED_RE = re.compile(r'(\d+)\s+failed', re.I)


class BuildPanel(QFrame):
    runningChanged = Signal(bool)
    statusMessage = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName('BuildPanel')
        self._project: Path | None = None
        self._console_visible = True

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 10)
        layout.setSpacing(6)

        header = QHBoxLayout()
        header.setSpacing(8)
        title = QLabel('构建与调试')
        title.setObjectName('SectionTitle')
        header.addWidget(title)
        self.status_chip = QLabel('就绪')
        self.status_chip.setObjectName('StatusChip')
        header.addWidget(self.status_chip)
        self.summary = QLabel('选择用例或测试计划后点击构建')
        self.summary.setObjectName('MutedLabel')
        header.addWidget(self.summary)
        header.addStretch(1)

        self.clear_button = QPushButton('清空')
        self.clear_button.setObjectName('TextButton')
        self.clear_button.clicked.connect(self.clear)
        header.addWidget(self.clear_button)

        self.stop_button = QPushButton('停止')
        self.stop_button.setObjectName('DangerButton')
        self.stop_button.setVisible(False)
        self.stop_button.clicked.connect(self.stop)
        header.addWidget(self.stop_button)

        self.collapse_button = QPushButton('收起')
        self.collapse_button.setObjectName('TextButton')
        self.collapse_button.clicked.connect(self._toggle_console)
        header.addWidget(self.collapse_button)
        layout.addLayout(header)

        self.console = QPlainTextEdit()
        self.console.setObjectName('Console')
        self.console.setReadOnly(True)
        self.console.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.console.setMaximumBlockCount(6000)
        self.console.setPlaceholderText(
            '构建输出会显示在这里。\n'
            '工作目录、命令行、pytest / 框架日志都会实时同步。'
        )
        palette = self.console.palette()
        palette.setColor(QPalette.ColorRole.PlaceholderText, QColor('#B9B4BE'))
        self.console.setPalette(palette)
        layout.addWidget(self.console, 1)

        self.runner = BuildRunner(self)
        self.runner.started.connect(self._on_started)
        self.runner.output.connect(self._on_output)
        self.runner.finished.connect(self._on_finished)
        self.runner.failed.connect(self._on_failed)
        self._set_status('就绪', 'idle')

    @property
    def is_running(self) -> bool:
        return self.runner.running

    def set_project(self, project: Path) -> None:
        self._project = project
        self.summary.setText(f'项目：{project.name} · 选择用例或测试计划后构建')

    def start_build(
        self,
        project: Path,
        env_stem: str | None = None,
        case_ids: list[str] | None = None,
        task_path: Path | None = None,
        label: str | None = None,
    ) -> None:
        if self.runner.running:
            return
        self._project = project
        if not self._console_visible:
            self._toggle_console()
        self._set_status('构建中', 'running')
        self.summary.setText(label or '正在启动构建…')
        self.stop_button.setVisible(True)
        self.runningChanged.emit(True)
        if not self.runner.start(project, env_stem, case_ids, task_path):
            self.stop_button.setVisible(False)
            self.runningChanged.emit(False)

    def stop(self) -> None:
        if not self.runner.running:
            return
        self._set_status('正在停止', 'running')
        self.runner.stop()

    def clear(self) -> None:
        self.console.clear()
        if self.runner.running:
            self._set_status('构建中', 'running')
        else:
            self._set_status('就绪', 'idle')
            self.summary.setText('选择用例或测试计划后点击构建')

    def _toggle_console(self) -> None:
        self._console_visible = not self._console_visible
        self.console.setVisible(self._console_visible)
        self.collapse_button.setText('收起' if self._console_visible else '展开')

    def _on_started(self, description: str) -> None:
        self._append(f'\n$ {description.strip()}\n')

    def _on_output(self, text: str) -> None:
        self._append(text)

    def _on_finished(self, exit_code: int, elapsed: float) -> None:
        self.stop_button.setVisible(False)
        self.runningChanged.emit(False)
        plain = self._plain_console()
        passed = _PASSED_RE.findall(plain)
        failed = _FAILED_RE.findall(plain)
        details: list[str] = []
        if passed:
            details.append(f'{passed[-1]} passed')
        if failed and failed[-1] != '0':
            details.append(f'{failed[-1]} failed')
        details.append(f'{elapsed:.2f}s')
        summary = ' · '.join(details)
        if exit_code == 0:
            self._set_status('构建成功', 'success')
            self.summary.setText(summary)
            self._append(f'\n[完成] 退出码 {exit_code} · {summary}\n')
            self.statusMessage.emit(f'构建成功 · {summary}')
        else:
            self._set_status('构建失败', 'error')
            self.summary.setText(f'退出码 {exit_code} · {summary}')
            self._append(f'\n[失败] 退出码 {exit_code} · {summary}\n')
            self.statusMessage.emit(f'构建失败 · 退出码 {exit_code}')

    def _on_failed(self, message: str) -> None:
        self.stop_button.setVisible(False)
        self.runningChanged.emit(False)
        self._set_status('构建失败', 'error')
        self.summary.setText('无法启动构建')
        self._append(f'\n[错误] {message}\n')
        self.statusMessage.emit(message)

    def _append(self, text: str) -> None:
        clean = _ANSI_RE.sub('', text).replace('\r\n', '\n').replace('\r', '\n')
        if not clean:
            return
        cursor = self.console.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.insertText(clean)
        self.console.setTextCursor(cursor)
        self.console.ensureCursorVisible()

    def _plain_console(self) -> str:
        return _ANSI_RE.sub('', self.console.toPlainText())

    def _set_status(self, text: str, kind: str) -> None:
        palette = {
            'idle': (MUTED, '#ECE6F0'),
            'running': (PRIMARY, '#EADDFF'),
            'success': (SUCCESS, SUCCESS_CONTAINER),
            'error': (ERROR, ERROR_CONTAINER),
        }
        color, background = palette.get(kind, palette['idle'])
        self.status_chip.setText(text)
        self.status_chip.setStyleSheet(
            f'background: {background}; color: {color}; border-radius: 9px;'
            ' padding: 3px 10px; font-size: 8.5pt; font-weight: 650;'
        )
