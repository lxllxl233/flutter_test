"""带行号、DSL 高亮和补全的代码编辑器，文件区和预览弹窗共用。"""
from __future__ import annotations

import re

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QPainter,
    QTextCursor,
    QTextFormat,
)
from PySide6.QtWidgets import QFrame, QPlainTextEdit, QTextEdit, QWidget

from app.theme import MUTED, PRIMARY
from app.widgets.syntax import DslCompleter, DslHighlighter, SimpleHighlighter

_INDENT = '    '


class LineNumberArea(QWidget):
    def __init__(self, editor: 'CodeEditor') -> None:
        super().__init__(editor)
        self.editor = editor

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt 接口
        return QSize(self.editor.line_number_area_width(), 0)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt 接口
        self.editor.line_number_area_paint_event(event)


class CodeEditor(QPlainTextEdit):
    """带行号、DSL 高亮和补全的代码编辑器。"""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName('Editor')
        font = QFont('Cascadia Mono')
        if not font.exactMatch():
            font = QFont('Consolas')
        font.setPointSize(11)
        self.setFont(font)
        self.setTabStopDistance(QFontMetricsF(self.font()).horizontalAdvance(' ') * 4)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.setFrameShape(QFrame.Shape.NoFrame)

        self.line_number_area = LineNumberArea(self)
        self.blockCountChanged.connect(self._update_line_number_area_width)
        self.updateRequest.connect(self._update_line_number_area)
        self.cursorPositionChanged.connect(self._highlight_current_line)

        self._highlighter = None
        self._completer: DslCompleter | None = None
        self._keywords: list[str] = []
        self._language = 'text'
        self._update_line_number_area_width(0)
        self._highlight_current_line()

    def set_language(self, language: str, keywords: list[str] | None = None) -> None:
        self._language = language
        if keywords is not None:
            self._keywords = keywords
        if self._highlighter is not None:
            self._highlighter.setDocument(None)
            self._highlighter = None
        if language == 'dsl':
            self._highlighter = DslHighlighter(self.document())
            self._highlighter.set_keywords(self._keywords)
            if self._completer is None:
                self._completer = DslCompleter(self)
            self._completer.set_keywords(self._keywords)
        elif language in {'python', 'json', 'markdown'}:
            self._highlighter = SimpleHighlighter(self.document(), language)
        self._highlight_current_line()

    def set_keywords(self, keywords: list[str]) -> None:
        self._keywords = keywords
        if isinstance(self._highlighter, DslHighlighter):
            self._highlighter.set_keywords(keywords)
        if self._completer is not None:
            self._completer.set_keywords(keywords)

    def request_completion(self) -> None:
        if self._completer is not None:
            self._completer.trigger_all()

    def line_number_area_width(self) -> int:
        digits = max(2, len(str(max(1, self.blockCount()))))
        return 18 + self.fontMetrics().horizontalAdvance('9') * digits

    def _update_line_number_area_width(self, _block_count: int) -> None:
        self.setViewportMargins(self.line_number_area_width(), 0, 0, 0)

    def _update_line_number_area(self, rect: QRect, dy: int) -> None:
        if dy:
            self.line_number_area.scroll(0, dy)
        else:
            self.line_number_area.update(
                0, rect.y(), self.line_number_area.width(), rect.height()
            )
        if rect.contains(self.viewport().rect()):
            self._update_line_number_area_width(0)

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt 接口
        super().resizeEvent(event)
        contents = self.contentsRect()
        self.line_number_area.setGeometry(
            QRect(contents.left(), contents.top(),
                  self.line_number_area_width(), contents.height())
        )

    def line_number_area_paint_event(self, event) -> None:
        painter = QPainter(self.line_number_area)
        painter.fillRect(event.rect(), QColor('#F7F2FA'))
        block = self.firstVisibleBlock()
        block_number = block.blockNumber()
        top = self.blockBoundingGeometry(block).translated(
            self.contentOffset()
        ).top()
        bottom = top + self.blockBoundingRect(block).height()
        current_block = self.textCursor().blockNumber()
        width = self.line_number_area.width() - 8
        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible() and bottom >= event.rect().top():
                color = PRIMARY if block_number == current_block else QColor(MUTED)
                painter.setPen(color)
                painter.setFont(self.font())
                painter.drawText(
                    0, int(top), width, self.fontMetrics().height(),
                    Qt.AlignmentFlag.AlignRight, str(block_number + 1),
                )
            block = block.next()
            top = bottom
            bottom = top + self.blockBoundingRect(block).height()
            block_number += 1
        painter.end()

    def _highlight_current_line(self) -> None:
        selection = QTextEdit.ExtraSelection()
        selection.format.setBackground(QColor('#F3EDF7'))
        selection.format.setProperty(
            QTextFormat.Property.FullWidthSelection, True
        )
        selection.cursor = self.textCursor()
        selection.cursor.clearSelection()
        self.setExtraSelections([selection])

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt 接口
        if (
            event.key() == Qt.Key.Key_Space
            and event.modifiers() & Qt.KeyboardModifier.ControlModifier
        ):
            self.request_completion()
            event.accept()
            return
        if event.key() == Qt.Key.Key_Tab:
            self.insertPlainText(_INDENT)
            event.accept()
            return
        if event.key() == Qt.Key.Key_Backtab:
            cursor = self.textCursor()
            cursor.movePosition(QTextCursor.MoveOperation.StartOfBlock)
            cursor.movePosition(
                QTextCursor.MoveOperation.Right,
                QTextCursor.MoveMode.KeepAnchor,
                min(
                    len(_INDENT),
                    len(cursor.block().text()) - len(cursor.block().text().lstrip()),
                ),
            )
            if cursor.selectedText() == _INDENT:
                cursor.removeSelectedText()
            event.accept()
            return
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            cursor = self.textCursor()
            line = cursor.block().text()
            indent = re.match(r'\s*', line).group(0)
            extra = _INDENT if line.rstrip().endswith(('(', '[', ',', '，')) else ''
            cursor.insertText('\n' + indent + extra)
            self.setTextCursor(cursor)
            event.accept()
            return
        super().keyPressEvent(event)
