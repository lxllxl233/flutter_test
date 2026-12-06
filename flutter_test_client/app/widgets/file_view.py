"""文件编辑区：DSL 高亮/补全、Markdown 预览、图片与保存。"""
from __future__ import annotations

import re
from pathlib import Path

from PySide6.QtCore import QRect, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (
    QColor,
    QDesktopServices,
    QFont,
    QFontMetricsF,
    QPainter,
    QPixmap,
    QTextCursor,
    QTextDocument,
    QTextFormat,
)
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QTextBrowser,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.services.project import (
    display_relative,
    format_size,
    is_image,
    is_text,
    language_of,
    read_text,
    write_text,
)
from app.theme import MONO_FAMILY, MUTED, PRIMARY
from app.widgets.dialogs import DslHelpDialog, confirm_save
from app.widgets.syntax import DslCompleter, DslHighlighter, SimpleHighlighter

_INDENT = '    '

MD_STYLESHEET = f"""
body {{
    font-family: 'Microsoft YaHei UI', 'Segoe UI';
    font-size: 10.5pt;
    color: #1D1B20;
    line-height: 1.65;
}}
h1 {{ font-size: 20pt; margin: 10px 0 8px 0; color: #1D1B20; }}
h2 {{ font-size: 15pt; margin: 18px 0 6px 0; color: #21005D; }}
h3 {{ font-size: 12pt; margin: 14px 0 4px 0; color: #49454F; }}
p {{ margin: 6px 0; }}
a {{ color: {PRIMARY}; text-decoration: none; }}
code {{
    font-family: 'Cascadia Mono', 'Consolas';
    background: #F3EDF7;
    color: #21005D;
    padding: 1px 4px;
    border-radius: 4px;
}}
pre {{
    font-family: 'Cascadia Mono', 'Consolas';
    background: #F3EDF7;
    color: #1D1B20;
    padding: 10px;
    border-radius: 10px;
}}
blockquote {{
    border-left: 4px solid #D0BCFF;
    margin: 8px 0;
    padding: 4px 10px;
    color: #49454F;
    background: #FAF5FF;
}}
table {{ border-collapse: collapse; margin: 8px 0; }}
th {{ background: #EADDFF; color: #21005D; padding: 5px 9px; }}
td {{ border: 1px solid #E7E0EC; padding: 5px 9px; }}
hr {{ border: none; border-top: 1px solid #E7E0EC; margin: 14px 0; }}
li {{ margin: 3px 0; }}
"""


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
        top = self.blockBoundingGeometry(block).translated(self.contentOffset()).top()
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
        selection.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
        selection.cursor = self.textCursor()
        selection.cursor.clearSelection()
        self.setExtraSelections([selection])

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt 接口
        if event.key() == Qt.Key.Key_Space and event.modifiers() & Qt.KeyboardModifier.ControlModifier:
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
                min(len(_INDENT), len(cursor.block().text()) - len(cursor.block().text().lstrip())),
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


class MarkdownPreview(QTextBrowser):
    """渲染 Markdown，并处理外链/相对链接。"""

    localLinkClicked = Signal(object)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName('MarkdownView')
        self.setOpenLinks(False)
        self.setOpenExternalLinks(False)
        self.document().setDocumentMargin(18)
        self.document().setDefaultStyleSheet(MD_STYLESHEET)
        self.anchorClicked.connect(self._on_anchor)
        self._base_dir = Path.cwd()

    def set_base_dir(self, directory: Path) -> None:
        self._base_dir = directory

    def set_markdown(self, text: str) -> None:
        self.document().setMarkdown(
            text, QTextDocument.MarkdownDialectGitHub
        )
        cursor = QTextCursor(self.document())
        cursor.movePosition(QTextCursor.MoveOperation.Start)
        self.setTextCursor(cursor)
        QTimer.singleShot(0, self._scroll_to_top)

    def _scroll_to_top(self) -> None:
        self.verticalScrollBar().setValue(0)

    def _on_anchor(self, url: QUrl) -> None:
        if url.scheme() in {'http', 'https', 'mailto'}:
            QDesktopServices.openUrl(url)
            return
        raw = url.toString()
        if not raw:
            return
        target = Path(raw)
        if not target.is_absolute():
            target = (self._base_dir / raw).resolve()
        self.localLinkClicked.emit(target)


class FileView(QWidget):
    dirtyChanged = Signal(bool)
    statusMessage = Signal(str)
    localLinkRequested = Signal(object)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.project: Path | None = None
        self.current_path: Path | None = None
        self._dirty = False
        self._loading = False
        self._keywords: list[str] = []
        self._language = 'text'

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 12)
        layout.setSpacing(10)

        self.breadcrumb = QLabel('')
        self.breadcrumb.setObjectName('Breadcrumb')
        layout.addWidget(self.breadcrumb)

        title_row = QHBoxLayout()
        title_row.setSpacing(10)
        self.title_label = QLabel('未打开文件')
        self.title_label.setObjectName('PageTitle')
        title_row.addWidget(self.title_label)
        self.dirty_label = QLabel('● 未保存')
        self.dirty_label.setStyleSheet('color: #B3261E; font-size: 9pt;')
        self.dirty_label.setVisible(False)
        title_row.addWidget(self.dirty_label)
        title_row.addStretch(1)

        self.preview_button = QPushButton('预览')
        self.preview_button.setCheckable(True)
        self.preview_button.setChecked(True)
        self.preview_button.setObjectName('TextButton')
        self.preview_button.clicked.connect(lambda: self._set_markdown_mode('preview'))
        self.edit_button = QPushButton('编辑')
        self.edit_button.setCheckable(True)
        self.edit_button.setObjectName('TextButton')
        self.edit_button.clicked.connect(lambda: self._set_markdown_mode('edit'))
        self.preview_button.setVisible(False)
        self.edit_button.setVisible(False)
        title_row.addWidget(self.preview_button)
        title_row.addWidget(self.edit_button)

        self.save_button = QPushButton('保存')
        self.save_button.setObjectName('TonalButton')
        self.save_button.setEnabled(False)
        self.save_button.clicked.connect(self.save)
        title_row.addWidget(self.save_button)
        layout.addLayout(title_row)

        self.meta_label = QLabel('')
        self.meta_label.setObjectName('MutedLabel')
        layout.addWidget(self.meta_label)

        self.hint_bar = QFrame()
        self.hint_bar.setObjectName('HintBar')
        hint_layout = QHBoxLayout(self.hint_bar)
        hint_layout.setContentsMargins(12, 6, 8, 6)
        hint_layout.setSpacing(8)
        hint = QLabel('DSL 提示：用例.基本信息 → 前后置 → 步骤，Ctrl+Space 补全关键字')
        hint.setStyleSheet('color: #21005D; font-size: 8.8pt;')
        hint_layout.addWidget(hint)
        hint_layout.addStretch(1)
        help_button = QPushButton('语法提示')
        help_button.setObjectName('TextButton')
        help_button.clicked.connect(self.show_help)
        hint_layout.addWidget(help_button)
        self.hint_bar.setVisible(False)
        layout.addWidget(self.hint_bar)

        card = QFrame()
        card.setObjectName('Card')
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(0, 0, 0, 0)
        card_layout.setSpacing(0)
        self.stack = QStackedWidget()

        self.editor = CodeEditor()
        self.stack.addWidget(self.editor)

        self.markdown = MarkdownPreview()
        self.markdown.localLinkClicked.connect(
            lambda path: self.localLinkRequested.emit(path)
        )
        self.stack.addWidget(self.markdown)

        self.image_scroll = QScrollArea()
        self.image_scroll.setWidgetResizable(False)
        self.image_scroll.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_label = QLabel()
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_scroll.setWidget(self.image_label)
        self.stack.addWidget(self.image_scroll)

        self.placeholder = QLabel('')
        self.placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.placeholder.setWordWrap(True)
        self.placeholder.setStyleSheet('color: #79747E; font-size: 11pt;')
        self.stack.addWidget(self.placeholder)

        card_layout.addWidget(self.stack)
        layout.addWidget(card, 1)

        self.editor.document().modificationChanged.connect(self._on_modification_changed)

    # ------------------------------------------------------------------ 打开
    def set_project(self, project: Path) -> None:
        self.project = project

    def reset(self) -> None:
        """切换项目时清空当前文件，避免误保存到旧项目。"""
        self._loading = True
        self.current_path = None
        self.editor.clear()
        self.editor.document().setModified(False)
        self.markdown.clear()
        self.stack.setCurrentWidget(self.placeholder)
        self.placeholder.setText('从左侧文件树选择一个文件开始编辑。')
        self.title_label.setText('未打开文件')
        self.breadcrumb.setText('')
        self.meta_label.setText('')
        self.dirty_label.setVisible(False)
        self.save_button.setEnabled(False)
        self.hint_bar.setVisible(False)
        self.preview_button.setVisible(False)
        self.edit_button.setVisible(False)
        self._set_dirty(False)
        self._loading = False

    def set_keywords(self, keywords: list[str]) -> None:
        self._keywords = keywords
        self.editor.set_keywords(keywords)

    def open_path(
        self,
        path: Path,
        line: int = 0,
        display_name: str | None = None,
        kind_label: str | None = None,
    ) -> bool:
        if not self.maybe_save():
            return False
        if not path.is_file():
            self._show_placeholder('文件不存在', str(path))
            return False

        self._loading = True
        self.current_path = path
        self._set_dirty(False)
        self.preview_button.setVisible(False)
        self.edit_button.setVisible(False)
        self.save_button.setEnabled(False)
        self.hint_bar.setVisible(False)
        self.markdown.set_base_dir(path.parent)
        self.breadcrumb.setText(self._breadcrumb(path))

        suffix = path.suffix.lower()
        try:
            stat = path.stat()
        except OSError:
            stat = None

        if suffix in {'.md', '.markdown'}:
            try:
                text = read_text(path)
            except OSError as exc:
                self._loading = False
                self._show_placeholder('读取失败', str(exc))
                return False
            self._language = 'markdown'
            self.editor.setPlainText(text)
            self.editor.set_language('markdown')
            self.markdown.set_markdown(text)
            self.stack.setCurrentWidget(self.markdown)
            self.preview_button.setVisible(True)
            self.edit_button.setVisible(True)
            self.preview_button.setChecked(True)
            self.edit_button.setChecked(False)
            self.save_button.setEnabled(False)
            self._set_meta(path, stat, kind_label or 'Markdown 文档')
        elif is_image(path):
            pixmap = QPixmap(str(path))
            if pixmap.isNull():
                self._show_placeholder('无法预览图片', str(path))
            else:
                if pixmap.width() > 1400:
                    pixmap = pixmap.scaledToWidth(
                        1400, Qt.TransformationMode.SmoothTransformation
                    )
                self.image_label.setPixmap(pixmap)
                self.image_label.resize(pixmap.size())
                self.stack.setCurrentWidget(self.image_scroll)
                self._set_meta(path, stat, kind_label or '图片')
        elif is_text(path):
            try:
                text = read_text(path)
            except OSError as exc:
                self._loading = False
                self._show_placeholder('读取失败', str(exc))
                return False
            self._language = language_of(path)
            self.editor.setPlainText(text)
            self.editor.set_language(self._language, self._keywords)
            self.stack.setCurrentWidget(self.editor)
            self.hint_bar.setVisible(self._language == 'dsl')
            self.save_button.setEnabled(False)
            self._set_meta(
                path,
                stat,
                kind_label or ('DSL 用例' if self._language == 'dsl' else '文本文件'),
            )
            if line > 0:
                self._goto_line(line)
            self.editor.setFocus()
        else:
            self._show_placeholder('不支持预览此文件', str(path))
            self._set_meta(path, stat, kind_label or '二进制文件')

        self.editor.document().setModified(False)
        self._loading = False
        self._set_dirty(False)
        self.title_label.setText(display_name or path.name)
        self.title_label.setToolTip(str(path))
        self.statusMessage.emit(f'已打开 {path.name}')
        return True

    def _goto_line(self, line: int) -> None:
        block = self.editor.document().findBlockByNumber(max(0, line - 1))
        cursor = QTextCursor(block)
        self.editor.setTextCursor(cursor)
        self.editor.centerCursor()

    def _set_meta(self, path: Path, stat, kind: str) -> None:
        size = format_size(stat.st_size) if stat else ''
        relative = display_relative(self.project, path) if self.project else str(path)
        self.meta_label.setText(f'{kind}   ·   {relative}   ·   {size}')

    def _breadcrumb(self, path: Path) -> str:
        if self.project is None:
            return str(path.parent)
        try:
            parent = path.parent.relative_to(self.project)
        except ValueError:
            return str(path.parent)
        if str(parent) == '.':
            return self.project.name
        return f'{self.project.name} / {display_relative(self.project, path.parent)}'

    def _show_placeholder(self, title: str, detail: str) -> None:
        self.stack.setCurrentWidget(self.placeholder)
        self.placeholder.setText(f'<b>{title}</b><br><br>{detail}')
        self.title_label.setText(self.current_path.name if self.current_path else '文件')
        self.save_button.setEnabled(False)
        self.hint_bar.setVisible(False)

    # ------------------------------------------------------------------ 保存
    def save(self) -> bool:
        if self.current_path is None:
            return False
        text = self.editor.toPlainText()
        try:
            write_text(self.current_path, text)
        except OSError as exc:
            self.statusMessage.emit(f'保存失败：{exc}')
            return False
        self.editor.document().setModified(False)
        self._set_dirty(False)
        if self.current_path.suffix.lower() in {'.md', '.markdown'}:
            self.markdown.set_markdown(text)
        self.statusMessage.emit(f'已保存 {self.current_path.name}')
        return True

    def maybe_save(self) -> bool:
        if not self._dirty or self.current_path is None:
            return True
        result = confirm_save(self, self.current_path.name)
        if result == 'save':
            return self.save()
        return result == 'discard'

    def _on_modification_changed(self, changed: bool) -> None:
        if self._loading:
            return
        self._set_dirty(changed)
        if changed and self.current_path is not None:
            self.statusMessage.emit('文件已修改，Ctrl+S 保存')

    def _set_dirty(self, dirty: bool) -> None:
        if self._dirty == dirty:
            if dirty:
                self.dirty_label.setVisible(True)
                self.save_button.setEnabled(True)
            return
        self._dirty = dirty
        self.dirty_label.setVisible(dirty)
        self.save_button.setEnabled(dirty)
        self.dirtyChanged.emit(dirty)

    # ------------------------------------------------------------------ Markdown
    def _set_markdown_mode(self, mode: str) -> None:
        if self.current_path is None or self.current_path.suffix.lower() not in {'.md', '.markdown'}:
            return
        if mode == 'preview':
            self.markdown.set_markdown(self.editor.toPlainText())
            self.stack.setCurrentWidget(self.markdown)
            self.preview_button.setChecked(True)
            self.edit_button.setChecked(False)
        else:
            self.stack.setCurrentWidget(self.editor)
            self.editor.setFocus()
            self.preview_button.setChecked(False)
            self.edit_button.setChecked(True)

    def show_help(self) -> None:
        DslHelpDialog(self._keywords, self).exec()
