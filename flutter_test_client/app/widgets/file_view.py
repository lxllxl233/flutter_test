"""文件编辑区：DSL 高亮/补全、Markdown 预览、图片与保存。"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QPixmap, QTextCursor, QTextDocument
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QTextBrowser,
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
from app.services.pytest_preview import (
    PreviewError,
    build_preview,
    framework_root,
)
from app.theme import PRIMARY
from app.widgets.code_editor import CodeEditor
from app.widgets.dialogs import DslHelpDialog, PytestPreviewDialog, confirm_save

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

        self.pytest_button = QPushButton('预览 pytest')
        self.pytest_button.setObjectName('TextButton')
        self.pytest_button.setToolTip(
            '把当前 DSL 转译成等价的 pytest 用例写法（Ctrl+Shift+P）'
        )
        self.pytest_button.setVisible(False)
        self.pytest_button.clicked.connect(self.show_pytest_preview)
        title_row.addWidget(self.pytest_button)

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
        self.pytest_button.setVisible(False)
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
        self.pytest_button.setVisible(False)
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
            self.pytest_button.setVisible(
                self._language == 'dsl' and framework_root(self.project) is not None
            )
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
        self.pytest_button.setVisible(False)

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

    # ------------------------------------------------------------------ pytest 预览
    def show_pytest_preview(self) -> None:
        """把当前编辑器里的 DSL（含未保存修改）转译成 pytest 写法并弹窗预览。"""
        if (
            self.current_path is None
            or self.current_path.suffix.lower() != '.dsl'
            or self.project is None
        ):
            self.statusMessage.emit('打开 .dsl 文件后可预览 pytest')
            return
        try:
            result = build_preview(
                self.project, self.current_path, self.editor.toPlainText()
            )
        except PreviewError as exc:
            self.statusMessage.emit(f'pytest 预览失败：{exc}')
            QMessageBox.warning(self, '无法生成 pytest 预览', str(exc))
            return
        PytestPreviewDialog(
            result.code,
            source=result.source_name,
            case_count=result.case_count,
            parent=self,
        ).exec()
        self.statusMessage.emit(f'已生成 pytest 预览（{result.case_count} 条用例）')
