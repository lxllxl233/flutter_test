"""DSL / Python / JSON / Markdown 语法高亮与 DSL 补全。"""
from __future__ import annotations

from PySide6.QtCore import QObject, QRegularExpression, QStringListModel, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QFont,
    QSyntaxHighlighter,
    QTextCharFormat,
    QTextDocument,
)
from PySide6.QtWidgets import QCompleter, QPlainTextEdit

from app.theme import CODE_BLUE, CODE_GREEN, CODE_ORANGE, MUTED, PRIMARY

_SECTION_NAMES = ('基本信息', '前后置', '步骤')
_BUILTINS = ('用例', '输出', '断言', 'True', 'False', 'None')
_STRING_PATTERN = r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\''
_COMMENT_PATTERN = r'#[^\n]*'

_STATIC_COMPLETIONS = (
    '用例.基本信息(',
    '基本信息(',
    '前后置(',
    '步骤(',
    '输出()',
    '断言()',
    '等待次数=',
    '等待间隔=',
    '等待条件=',
    '成功提示=',
    '失败提示=',
)


def _text_format(color: str, bold: bool = False, italic: bool = False) -> QTextCharFormat:
    fmt = QTextCharFormat()
    fmt.setForeground(QColor(color))
    if bold:
        fmt.setFontWeight(QFont.Weight.DemiBold)
    fmt.setFontItalic(italic)
    return fmt


class DslHighlighter(QSyntaxHighlighter):
    """DSL 语法高亮。"""

    def __init__(self, document: QTextDocument) -> None:
        super().__init__(document)
        self._keyword_names: tuple[str, ...] = ()
        self._comment = _text_format(MUTED, italic=True)
        self._string = _text_format(CODE_GREEN)
        self._number = _text_format(CODE_ORANGE)
        self._section = _text_format(CODE_BLUE, bold=True)
        self._builtin = _text_format(PRIMARY, bold=True)
        self._keyword = _text_format('#00695C', bold=True)

    def set_keywords(self, names: list[str] | tuple[str, ...]) -> None:
        filtered = tuple(sorted(
            {name for name in names if name and name not in _SECTION_NAMES},
            key=len,
            reverse=True,
        ))
        if filtered != self._keyword_names:
            self._keyword_names = filtered
            self.rehighlight()

    def highlightBlock(self, text: str) -> None:  # noqa: N802 - Qt 接口
        for name in _SECTION_NAMES:
            self._apply(text, rf'(?<![\w]){name}(?![\w])', self._section)
        for name in _BUILTINS:
            self._apply(text, rf'(?<![\w]){name}(?![\w])', self._builtin)
        if self._keyword_names:
            alternatives = '|'.join(
                QRegularExpression.escape(name) for name in self._keyword_names
            )
            self._apply(
                text,
                rf'(?<![\w])(?:{alternatives})(?=\s*\()',
                self._keyword,
            )
        self._apply(text, _STRING_PATTERN, self._string)
        self._apply(text, r'\b\d+(?:\.\d+)?\b', self._number)
        self._apply(text, _COMMENT_PATTERN, self._comment)

    def _apply(self, text: str, pattern: str, fmt: QTextCharFormat) -> None:
        expression = QRegularExpression(pattern)
        iterator = expression.globalMatch(text)
        while iterator.hasNext():
            match = iterator.next()
            self.setFormat(match.capturedStart(), match.capturedLength(), fmt)


class SimpleHighlighter(QSyntaxHighlighter):
    """Python / JSON / Markdown 的轻量高亮。"""

    def __init__(self, document: QTextDocument, language: str) -> None:
        super().__init__(document)
        self.language = language
        self._comment = _text_format(MUTED, italic=True)
        self._string = _text_format(CODE_GREEN)
        self._number = _text_format(CODE_ORANGE)
        self._keyword = _text_format(PRIMARY, bold=True)
        self._decorator = _text_format(CODE_BLUE, bold=True)
        self._heading = _text_format(PRIMARY, bold=True)
        self._code = _text_format('#00695C')

    def highlightBlock(self, text: str) -> None:  # noqa: N802 - Qt 接口
        if self.language == 'python':
            self._apply(
                text,
                r'\b(?:def|class|import|from|return|if|elif|else|for|while|in|'
                r'with|as|yield|try|except|finally|raise|pass|lambda|and|or|'
                r'not|is|None|True|False)\b',
                self._keyword,
            )
            self._apply(text, r'@[A-Za-z_]\w*', self._decorator)
            self._apply(text, _STRING_PATTERN, self._string)
            self._apply(text, r'\b\d+(?:\.\d+)?\b', self._number)
            self._apply(text, _COMMENT_PATTERN, self._comment)
        elif self.language == 'json':
            self._apply(text, r'"[^"\n]*"(?=\s*:)', self._keyword)
            self._apply(text, r'"[^"\n]*"', self._string)
            self._apply(text, r'\b(?:true|false|null)\b', self._keyword)
            self._apply(text, r'-?\b\d+(?:\.\d+)?\b', self._number)
        elif self.language == 'markdown':
            self._apply(text, r'^#{1,6}\s.*$', self._heading)
            self._apply(text, r'\*\*[^*]+\*\*', self._keyword)
            self._apply(text, r'`[^`]+`', self._code)
            self._apply(text, r'\[[^\]]+\]\([^)]+\)', self._string)

    def _apply(self, text: str, pattern: str, fmt: QTextCharFormat) -> None:
        expression = QRegularExpression(pattern)
        iterator = expression.globalMatch(text)
        while iterator.hasNext():
            match = iterator.next()
            self.setFormat(match.capturedStart(), match.capturedLength(), fmt)


class DslCompleter(QObject):
    """在 DSL 编辑器里提供章节、内置函数和关键字补全。"""

    def __init__(self, editor: QPlainTextEdit) -> None:
        super().__init__(editor)
        self.editor = editor
        self._model = QStringListModel(self)
        self.completer = QCompleter(self._model, self)
        self.completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        self.completer.setMaxVisibleItems(12)
        self.completer.setWidget(editor)
        self.completer.activated.connect(self._insert_completion)
        popup = self.completer.popup()
        popup.setStyleSheet(
            'QListView { background: #FFFFFF; border: 1px solid #CAC4D0;'
            ' border-radius: 10px; padding: 4px; outline: 0; }'
            'QListView::item { padding: 6px 10px; border-radius: 6px; }'
            'QListView::item:selected { background: #EADDFF; color: #21005D; }'
        )
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(120)
        self._timer.timeout.connect(self._refresh_popup)
        editor.textChanged.connect(self._schedule)
        self.set_keywords([])

    def set_keywords(self, names: list[str] | tuple[str, ...]) -> None:
        items = set(_STATIC_COMPLETIONS)
        items.update(f'{name}()' for name in names if name not in _BUILTINS)
        self._model.setStringList(sorted(items, key=lambda value: (len(value), value)))

    def trigger_all(self) -> None:
        if self.editor.hasFocus():
            self.completer.setCompletionPrefix('')
            self.completer.complete(self.editor.cursorRect())

    def _schedule(self) -> None:
        if self.editor.hasFocus():
            self._timer.start()

    def _refresh_popup(self) -> None:
        if not self.editor.hasFocus():
            return
        cursor = self.editor.textCursor()
        if cursor.hasSelection():
            return
        prefix = self._word_prefix()
        if not prefix:
            self.completer.popup().hide()
            return
        self.completer.setCompletionPrefix(prefix)
        if self.completer.completionCount() == 0:
            self.completer.popup().hide()
            return
        popup = self.completer.popup()
        popup.setCurrentIndex(self.completer.completionModel().index(0, 0))
        rect = self.editor.cursorRect()
        rect.setWidth(
            popup.sizeHintForColumn(0)
            + popup.verticalScrollBar().sizeHint().width()
            + 28
        )
        self.completer.complete(rect)

    def _word_prefix(self) -> str:
        text = self.editor.toPlainText()
        position = self.editor.textCursor().position()
        start = position
        while start > 0:
            char = text[start - 1]
            if char.isalnum() or char == '_' or '\u4e00' <= char <= '\u9fff':
                start -= 1
            else:
                break
        return text[start:position]

    def _insert_completion(self, completion: str) -> None:
        cursor = self.editor.textCursor()
        prefix = self.completer.completionPrefix()
        if prefix:
            for _ in range(len(prefix)):
                cursor.deletePreviousChar()
        cursor.insertText(completion)
        self.editor.setTextCursor(cursor)
