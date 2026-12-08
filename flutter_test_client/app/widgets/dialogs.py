"""Material 风格对话框：项目选择、设置、新建文件、DSL 帮助。"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTextBrowser,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.services.project import (
    BUILTIN_KEYWORDS,
    CaseEntry,
    build_description,
    discover_envs,
    is_ignored_name,
    new_env_payload,
    new_plan_payload,
    scan_cases,
    validate_entry_name,
)
from app.widgets.code_editor import CodeEditor


def choose_directory(parent: QWidget, title: str, start: str = '') -> str:
    return QFileDialog.getExistingDirectory(
        parent,
        title,
        start,
        QFileDialog.Option.ShowDirsOnly | QFileDialog.Option.DontUseNativeDialog,
    )


class ProjectPickerDialog(QDialog):
    """启动时选择项目目录。"""

    def __init__(self, recent: list[str] | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle('打开项目 · Flutter Test Studio')
        self.setMinimumSize(620, 460)
        self._path = ''

        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 26, 30, 24)
        layout.setSpacing(14)

        brand = QHBoxLayout()
        icon = QLabel('F')
        icon.setObjectName('BrandIcon')
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon.setFixedSize(46, 46)
        brand.addWidget(icon)
        brand_text = QVBoxLayout()
        brand_text.setSpacing(2)
        title = QLabel('Flutter Test Studio')
        title.setObjectName('BrandTitle')
        subtitle = QLabel('DSL 用例 · 文件管理 · 构建调试')
        subtitle.setObjectName('BrandSubtitle')
        brand_text.addWidget(title)
        brand_text.addWidget(subtitle)
        brand.addLayout(brand_text)
        brand.addStretch(1)
        layout.addLayout(brand)

        layout.addSpacing(8)
        heading = QLabel('打开项目')
        heading.setObjectName('PageTitle')
        layout.addWidget(heading)
        hint = QLabel('选择项目目录（例如 simple_project），客户端会读取 config 下的环境并加载用例树。')
        hint.setObjectName('MutedLabel')
        hint.setWordWrap(True)
        layout.addWidget(hint)

        path_row = QHBoxLayout()
        self.path_edit = QLineEdit()
        self.path_edit.setPlaceholderText('项目目录路径')
        self.path_edit.setClearButtonEnabled(True)
        self.path_edit.textChanged.connect(self._on_path_changed)
        browse = QPushButton('浏览…')
        browse.setObjectName('TonalButton')
        browse.clicked.connect(self._browse)
        path_row.addWidget(self.path_edit, 1)
        path_row.addWidget(browse)
        layout.addLayout(path_row)

        recent = [item for item in (recent or []) if Path(item).is_dir()]
        if recent:
            label = QLabel('最近打开')
            label.setObjectName('SectionTitle')
            layout.addWidget(label)
            self.recent_list = QListWidget()
            self.recent_list.setMaximumHeight(150)
            for item_path in recent[:8]:
                item = QListWidgetItem(item_path)
                item.setData(Qt.ItemDataRole.UserRole, item_path)
                self.recent_list.addItem(item)
            self.recent_list.setFixedHeight(min(150, 36 * len(recent) + 16))
            self.recent_list.itemDoubleClicked.connect(self._open_recent)
            layout.addWidget(self.recent_list)
            self.path_edit.setText(recent[0])
        else:
            self.recent_list = QListWidget()
            self.recent_list.hide()

        layout.addStretch(1)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton('取消')
        cancel.setObjectName('TextButton')
        cancel.clicked.connect(self.reject)
        open_button = QPushButton('打开项目')
        open_button.setObjectName('PrimaryButton')
        open_button.setDefault(True)
        open_button.clicked.connect(self._accept)
        buttons.addWidget(cancel)
        buttons.addWidget(open_button)
        layout.addLayout(buttons)

    @property
    def selected_path(self) -> str:
        return self._path

    def _browse(self) -> None:
        selected = choose_directory(self, '选择项目目录', self.path_edit.text())
        if selected:
            self.path_edit.setText(selected)

    def _open_recent(self, item: QListWidgetItem) -> None:
        self.path_edit.setText(str(item.data(Qt.ItemDataRole.UserRole)))
        self._accept()

    def _on_path_changed(self, text: str) -> None:
        for index in range(self.recent_list.count()):
            item = self.recent_list.item(index)
            if item.text() == text:
                self.recent_list.setCurrentItem(item)
                break

    def _accept(self) -> None:
        path = Path(self.path_edit.text().strip()).expanduser()
        if not path.is_dir():
            QMessageBox.warning(self, '目录无效', '请选择一个存在的项目目录。')
            return
        self._path = str(path.resolve())
        self.accept()


class SettingsDialog(QDialog):
    """项目设置。"""

    def __init__(self, project: Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle('设置')
        self.setMinimumWidth(620)
        self._project = project

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 22)
        layout.setSpacing(12)

        title = QLabel('项目设置')
        title.setObjectName('PageTitle')
        layout.addWidget(title)

        label = QLabel('项目目录')
        label.setObjectName('SectionTitle')
        layout.addWidget(label)
        row = QHBoxLayout()
        self.path_edit = QLineEdit(str(project))
        self.path_edit.setClearButtonEnabled(True)
        browse = QPushButton('浏览…')
        browse.setObjectName('TonalButton')
        browse.clicked.connect(self._browse)
        row.addWidget(self.path_edit, 1)
        row.addWidget(browse)
        layout.addLayout(row)

        info = QFrame()
        info.setObjectName('Card')
        info_layout = QVBoxLayout(info)
        info_layout.setContentsMargins(16, 14, 16, 14)
        info_layout.setSpacing(6)
        build_label = QLabel('构建入口')
        build_label.setObjectName('SectionTitle')
        info_layout.addWidget(build_label)
        self.build_value = QLabel(build_description(project))
        self.build_value.setObjectName('MutedLabel')
        self.build_value.setWordWrap(True)
        info_layout.addWidget(self.build_value)
        envs = discover_envs(project)
        env_label = QLabel(
            f'环境：{len(envs)} 个 · ' + '、'.join(env.name for env in envs)
            if envs else '环境：未在 config 目录找到环境配置'
        )
        env_label.setObjectName('MutedLabel')
        env_label.setWordWrap(True)
        info_layout.addWidget(env_label)
        layout.addWidget(info)

        note = QLabel('切换项目会重新加载文件树、环境列表和用例索引。')
        note.setObjectName('MutedLabel')
        layout.addWidget(note)

        layout.addStretch(1)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton('取消')
        cancel.setObjectName('TextButton')
        cancel.clicked.connect(self.reject)
        apply_button = QPushButton('应用')
        apply_button.setObjectName('PrimaryButton')
        apply_button.clicked.connect(self._accept)
        buttons.addWidget(cancel)
        buttons.addWidget(apply_button)
        layout.addLayout(buttons)

    def _browse(self) -> None:
        selected = choose_directory(self, '选择项目目录', self.path_edit.text())
        if selected:
            self.path_edit.setText(selected)
            self.build_value.setText(build_description(Path(selected)))

    def _accept(self) -> None:
        path = Path(self.path_edit.text().strip()).expanduser()
        if not path.is_dir():
            QMessageBox.warning(self, '目录无效', '请选择一个存在的项目目录。')
            return
        self._project = path.resolve()
        self.accept()

    @property
    def selected_path(self) -> Path:
        return self._project


FILE_TYPES = (
    ('DSL 用例', '.dsl'),
    ('Python 关键字', '.py'),
    ('Markdown 文档', '.md'),
    ('JSON 配置', '.json'),
    ('文本文件', '.txt'),
)


class NewEntryDialog(QDialog):
    """新建文件 / 目录。"""

    def __init__(
        self,
        kind: str,
        parent_dir: Path,
        parent: QWidget | None = None,
        suffixes: tuple[str, ...] | None = None,
    ) -> None:
        super().__init__(parent)
        self.kind = kind
        self.parent_dir = parent_dir
        self.setWindowTitle('新建文件' if kind == 'file' else '新建目录')
        self.setMinimumWidth(520)
        self._result_path: Path | None = None
        self._suffixes = suffixes

        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 22, 26, 20)
        layout.setSpacing(10)

        title = QLabel('新建文件' if kind == 'file' else '新建目录')
        title.setObjectName('PageTitle')
        layout.addWidget(title)
        location = QLabel(f'位置：... / {parent_dir.name}')
        location.setObjectName('MutedLabel')
        location.setToolTip(str(parent_dir))
        layout.addWidget(location)

        name_label = QLabel('名称')
        name_label.setObjectName('SectionTitle')
        layout.addWidget(name_label)
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText('例如 new_case.dsl' if kind == 'file' else '例如 smoke')
        self.name_edit.textChanged.connect(self._validate)
        layout.addWidget(self.name_edit)

        self.type_combo: QComboBox | None = None
        if kind == 'file':
            type_label = QLabel('文件类型')
            type_label.setObjectName('SectionTitle')
            layout.addWidget(type_label)
            self.type_combo = QComboBox()
            for label, suffix in FILE_TYPES:
                if self._suffixes is not None and suffix not in self._suffixes:
                    continue
                self.type_combo.addItem(f'{label}  {suffix}', suffix)
            self.type_combo.currentIndexChanged.connect(self._on_type_changed)
            layout.addWidget(self.type_combo)

        self.error_label = QLabel('')
        self.error_label.setStyleSheet('color: #B3261E; font-size: 9pt;')
        self.error_label.setWordWrap(True)
        layout.addWidget(self.error_label)

        self.preview = QLabel('')
        self.preview.setObjectName('MutedLabel')
        self.preview.setWordWrap(True)
        layout.addWidget(self.preview)

        layout.addStretch(1)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton('取消')
        cancel.setObjectName('TextButton')
        cancel.clicked.connect(self.reject)
        self.create_button = QPushButton('创建')
        self.create_button.setObjectName('PrimaryButton')
        self.create_button.setEnabled(False)
        self.create_button.clicked.connect(self._accept)
        buttons.addWidget(cancel)
        buttons.addWidget(self.create_button)
        layout.addLayout(buttons)

        self.name_edit.setFocus()
        self._validate()

    @property
    def result_path(self) -> Path | None:
        return self._result_path

    def _on_type_changed(self) -> None:
        if self.name_edit.text().strip() and not Path(self.name_edit.text().strip()).suffix:
            self._validate()

    def _target(self) -> Path | None:
        name = self.name_edit.text().strip()
        if not name:
            return None
        if self.kind == 'file':
            suffix = self.type_combo.currentData() if self.type_combo else '.txt'
            if not Path(name).suffix:
                name = f'{name}{suffix}'
        return self.parent_dir / name

    def _validate(self) -> None:
        name = self.name_edit.text().strip()
        error = validate_entry_name(name)
        if error is None and self.kind == 'file' and not name:
            error = '文件名不能为空'
        target = self._target()
        if error is None and target is not None and target.exists():
            error = '同名文件或目录已存在'
        self.error_label.setText(error or '')
        self.create_button.setEnabled(error is None and target is not None)
        if target is not None:
            self.preview.setText(f'将创建：{target.name}')
            self.preview.setToolTip(str(target))
        else:
            self.preview.setText('')
            self.preview.setToolTip('')

    def _accept(self) -> None:
        target = self._target()
        if target is None:
            return
        self._result_path = target
        self.accept()


class CasePickerDialog(QDialog):
    """测试计划选用例：左侧只展示目录，右侧展示目录下用例。"""

    def __init__(
        self,
        project: Path,
        selected_ids: list[str] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle('选择用例')
        self.setMinimumSize(900, 560)
        self.project = project
        self._selected: set[str] = {str(item) for item in (selected_ids or [])}
        self._cases: list[CaseEntry] = []
        self._loading = False
        self._accepted_ids: list[str] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(10)

        title = QLabel('选择测试计划用例')
        title.setObjectName('PageTitle')
        layout.addWidget(title)
        hint = QLabel('左侧只展示用例目录；点击目录，在右侧勾选要纳入计划的 DSL 用例。')
        hint.setObjectName('MutedLabel')
        hint.setWordWrap(True)
        layout.addWidget(hint)

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setHandleWidth(8)

        left_card = QFrame()
        left_card.setObjectName('Card')
        left_layout = QVBoxLayout(left_card)
        left_layout.setContentsMargins(10, 10, 10, 10)
        left_layout.setSpacing(6)
        left_title = QLabel('用例目录')
        left_title.setObjectName('SectionTitle')
        left_layout.addWidget(left_title)
        self.dir_tree = QTreeWidget()
        self.dir_tree.setHeaderHidden(True)
        self.dir_tree.setAnimated(False)
        self.dir_tree.setIndentation(18)
        self.dir_tree.itemClicked.connect(self._on_dir_clicked)
        left_layout.addWidget(self.dir_tree, 1)
        self.splitter.addWidget(left_card)

        right_card = QFrame()
        right_card.setObjectName('Card')
        right_layout = QVBoxLayout(right_card)
        right_layout.setContentsMargins(10, 10, 10, 10)
        right_layout.setSpacing(6)
        right_head = QHBoxLayout()
        self.dir_label = QLabel('用例')
        self.dir_label.setObjectName('SectionTitle')
        right_head.addWidget(self.dir_label)
        self.count_label = QLabel('')
        self.count_label.setObjectName('MutedLabel')
        right_head.addWidget(self.count_label)
        right_head.addStretch(1)
        self.select_page = QPushButton('全选本页')
        self.select_page.setObjectName('TextButton')
        self.select_page.clicked.connect(self._toggle_page)
        right_head.addWidget(self.select_page)
        right_layout.addLayout(right_head)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(['', '用例 ID', '用例名称', '标签', '文件'])
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(False)
        self.table.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        header.resizeSection(0, 42)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.table.itemChanged.connect(self._on_item_changed)
        right_layout.addWidget(self.table, 1)
        self.splitter.addWidget(right_card)
        self.splitter.setSizes([260, 620])
        layout.addWidget(self.splitter, 1)

        self.summary = QLabel('尚未选择用例')
        self.summary.setObjectName('MutedLabel')
        layout.addWidget(self.summary)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton('取消')
        cancel.setObjectName('TextButton')
        cancel.clicked.connect(self.reject)
        accept = QPushButton('确定选择')
        accept.setObjectName('PrimaryButton')
        accept.clicked.connect(self._accept)
        buttons.addWidget(cancel)
        buttons.addWidget(accept)
        layout.addLayout(buttons)

        self._build_tree()
        self._sync_summary()
        root_item = self.dir_tree.topLevelItem(0)
        if root_item is not None:
            self._on_dir_clicked(root_item, 0)

    @property
    def selected_ids(self) -> list[str]:
        return list(self._accepted_ids)

    def _build_tree(self) -> None:
        cases_root = self.project / 'cases'
        if not cases_root.is_dir():
            return
        root_item = QTreeWidgetItem(['用例'])
        root_item.setData(0, Qt.ItemDataRole.UserRole, str(cases_root))
        self.dir_tree.addTopLevelItem(root_item)
        self._add_children(root_item, cases_root)
        self.dir_tree.expandAll()
        self.dir_tree.setCurrentItem(root_item)

    def _add_children(self, parent_item: QTreeWidgetItem, directory: Path) -> None:
        try:
            children = sorted(directory.iterdir(), key=lambda item: item.name.lower())
        except OSError:
            return
        for child in children:
            if not child.is_dir() or is_ignored_name(child.name):
                continue
            item = QTreeWidgetItem([child.name])
            item.setData(0, Qt.ItemDataRole.UserRole, str(child))
            parent_item.addChild(item)
            self._add_children(item, child)

    def _on_dir_clicked(self, item: QTreeWidgetItem, _column: int) -> None:
        raw = item.data(0, Qt.ItemDataRole.UserRole)
        if not raw:
            return
        directory = Path(str(raw))
        self.dir_label.setText(f'用例 / {directory.name}')
        self._cases = scan_cases(directory, recursive=True)
        self._cases.sort(key=lambda case: (case.case_id.lower(), str(case.file), case.line))
        self._populate()

    def _populate(self) -> None:
        self._loading = True
        self.table.setRowCount(0)
        for row, case in enumerate(self._cases):
            self.table.insertRow(row)
            check = QTableWidgetItem()
            check.setFlags(
                Qt.ItemFlag.ItemIsUserCheckable
                | Qt.ItemFlag.ItemIsEnabled
                | Qt.ItemFlag.ItemIsSelectable
            )
            check.setCheckState(
                Qt.CheckState.Checked if case.case_id in self._selected
                else Qt.CheckState.Unchecked
            )
            check.setData(Qt.ItemDataRole.UserRole, case.case_id)
            self.table.setItem(row, 0, check)
            values = [
                case.case_id or '未命名',
                case.name,
                ' / '.join(case.tags),
                case.file.name,
            ]
            for column, value in enumerate(values, start=1):
                item = QTableWidgetItem(value)
                item.setToolTip(str(case.file))
                self.table.setItem(row, column, item)
            self.table.setRowHeight(row, 38)
        self._loading = False
        self.count_label.setText(f'{len(self._cases)} 条')
        self._sync_summary()

    def _on_item_changed(self, item: QTableWidgetItem) -> None:
        if self._loading or item.column() != 0:
            return
        case_id = str(item.data(Qt.ItemDataRole.UserRole) or '')
        if not case_id:
            return
        if item.checkState() == Qt.CheckState.Checked:
            self._selected.add(case_id)
        else:
            self._selected.discard(case_id)
        self._sync_summary()

    def _toggle_page(self) -> None:
        if not self._cases:
            return
        all_checked = all(case.case_id in self._selected for case in self._cases)
        for case in self._cases:
            if all_checked:
                self._selected.discard(case.case_id)
            elif case.case_id:
                self._selected.add(case.case_id)
        self._populate()

    def _sync_summary(self) -> None:
        count = len(self._selected)
        self.summary.setText(
            f'已选择 {count} 条用例' if count else '尚未选择用例'
        )

    def _accept(self) -> None:
        if not self._selected:
            QMessageBox.warning(self, '未选择用例', '请至少勾选一条用例。')
            return
        self._accepted_ids = sorted(self._selected)
        self.accept()


class NewEnvironmentDialog(QDialog):
    """新增环境配置。"""

    def __init__(
        self,
        project: Path,
        parent_dir: Path,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle('新增环境')
        self.setMinimumWidth(540)
        self.project = project
        self.parent_dir = parent_dir
        self._result_path: Path | None = None
        self._payload: dict = {}
        self._env_name = ''

        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 22, 26, 20)
        layout.setSpacing(12)
        title = QLabel('新增环境')
        title.setObjectName('PageTitle')
        layout.addWidget(title)
        location = QLabel(f'位置：... / {parent_dir.name}')
        location.setObjectName('MutedLabel')
        location.setToolTip(str(parent_dir))
        layout.addWidget(location)

        form = QFormLayout()
        form.setSpacing(8)
        default_stem = self._next_stem(parent_dir)
        self.name_edit = QLineEdit(default_stem)
        self.name_edit.setPlaceholderText('例如 test_bed_03')
        self.env_name_edit = QLineEdit('新环境')
        self.env_name_edit.setPlaceholderText('展示在环境下拉框中的名称')
        self.remote_edit = QLineEdit('127.0.0.1')
        form.addRow('文件名', self.name_edit)
        form.addRow('环境名称', self.env_name_edit)
        form.addRow('remote_ip', self.remote_edit)
        layout.addLayout(form)

        self.error_label = QLabel('')
        self.error_label.setStyleSheet('color: #B3261E; font-size: 9pt;')
        self.error_label.setWordWrap(True)
        layout.addWidget(self.error_label)

        self.name_edit.textChanged.connect(self._validate)
        self.env_name_edit.textChanged.connect(self._validate)
        layout.addStretch(1)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton('取消')
        cancel.setObjectName('TextButton')
        cancel.clicked.connect(self.reject)
        self.create_button = QPushButton('创建环境')
        self.create_button.setObjectName('PrimaryButton')
        self.create_button.clicked.connect(self._accept)
        buttons.addWidget(cancel)
        buttons.addWidget(self.create_button)
        layout.addLayout(buttons)
        self._validate()

    @property
    def result_path(self) -> Path | None:
        return self._result_path

    @property
    def payload(self) -> dict:
        return self._payload

    def _next_stem(self, parent_dir: Path) -> str:
        used = {
            file.stem for file in parent_dir.glob('*.json')
        } if parent_dir.is_dir() else set()
        index = 1
        while f'test_bed_{index:02d}' in used:
            index += 1
        return f'test_bed_{index:02d}'

    def _validate(self) -> None:
        name = self.name_edit.text().strip()
        env_name = self.env_name_edit.text().strip()
        error = validate_entry_name(name)
        if error is None and not name.lower().endswith('.json'):
            name = f'{name}.json'
        if error is None and not env_name:
            error = '环境名称不能为空'
        target = self.parent_dir / name if name else None
        if error is None and target is not None and target.exists():
            error = '同名环境文件已存在'
        self.error_label.setText(error or '')
        self.create_button.setEnabled(error is None and target is not None)

    def _accept(self) -> None:
        name = self.name_edit.text().strip()
        if not name.lower().endswith('.json'):
            name = f'{name}.json'
        target = self.parent_dir / name
        if target.exists():
            QMessageBox.warning(self, '名称冲突', '同名环境文件已存在。')
            return
        env_name = self.env_name_edit.text().strip()
        if not env_name:
            return
        self._env_name = env_name
        self._result_path = target
        self._payload = new_env_payload(env_name, self.remote_edit.text().strip() or '127.0.0.1')
        self.accept()


class NewPlanDialog(QDialog):
    """新增测试计划。"""

    def __init__(
        self,
        project: Path,
        parent_dir: Path,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle('新增测试计划')
        self.setMinimumWidth(620)
        self.project = project
        self.parent_dir = parent_dir
        self._result_path: Path | None = None
        self._case_ids: list[str] = []
        self._payload: dict = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 22, 26, 20)
        layout.setSpacing(12)
        title = QLabel('新增测试计划')
        title.setObjectName('PageTitle')
        layout.addWidget(title)
        location = QLabel(f'位置：... / {parent_dir.name}')
        location.setObjectName('MutedLabel')
        location.setToolTip(str(parent_dir))
        layout.addWidget(location)

        form = QFormLayout()
        form.setSpacing(8)
        self.name_edit = QLineEdit(
            f'plan_{datetime.now():%Y%m%d_%H%M%S}'
        )
        self.name_edit.setPlaceholderText('例如 smoke_plan')
        self.plan_name_edit = QLineEdit('新测试计划')
        self.plan_name_edit.setPlaceholderText('展示在测试计划列表中的名称')
        form.addRow('文件名', self.name_edit)
        form.addRow('计划名称', self.plan_name_edit)
        layout.addLayout(form)

        picker_row = QHBoxLayout()
        self.case_label = QLabel('尚未选择用例')
        self.case_label.setObjectName('MutedLabel')
        picker_row.addWidget(self.case_label, 1)
        choose = QPushButton('选择用例…')
        choose.setObjectName('TonalButton')
        choose.clicked.connect(self._choose_cases)
        picker_row.addWidget(choose)
        layout.addLayout(picker_row)

        self.error_label = QLabel('')
        self.error_label.setStyleSheet('color: #B3261E; font-size: 9pt;')
        self.error_label.setWordWrap(True)
        layout.addWidget(self.error_label)
        self.name_edit.textChanged.connect(self._validate)
        self.plan_name_edit.textChanged.connect(self._validate)
        layout.addStretch(1)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton('取消')
        cancel.setObjectName('TextButton')
        cancel.clicked.connect(self.reject)
        self.create_button = QPushButton('创建测试计划')
        self.create_button.setObjectName('PrimaryButton')
        self.create_button.clicked.connect(self._accept)
        buttons.addWidget(cancel)
        buttons.addWidget(self.create_button)
        layout.addLayout(buttons)
        self._validate()

    @property
    def result_path(self) -> Path | None:
        return self._result_path

    @property
    def payload(self) -> dict:
        return self._payload

    def _choose_cases(self) -> None:
        dialog = CasePickerDialog(self.project, self._case_ids, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._case_ids = dialog.selected_ids
            self.case_label.setText(f'已选择 {len(self._case_ids)} 条用例')
            self._validate()

    def _validate(self) -> None:
        name = self.name_edit.text().strip()
        plan_name = self.plan_name_edit.text().strip()
        error = validate_entry_name(name)
        if error is None and not name.lower().endswith('.json'):
            name = f'{name}.json'
        if error is None and not plan_name:
            error = '计划名称不能为空'
        target = self.parent_dir / name if name else None
        if error is None and target is not None and target.exists():
            error = '同名测试计划文件已存在'
        if error is None and not self._case_ids:
            error = '请至少选择一条用例'
        self.error_label.setText(error or '')
        self.create_button.setEnabled(error is None and target is not None)

    def _accept(self) -> None:
        name = self.name_edit.text().strip()
        if not name.lower().endswith('.json'):
            name = f'{name}.json'
        target = self.parent_dir / name
        if target.exists():
            QMessageBox.warning(self, '名称冲突', '同名测试计划文件已存在。')
            return
        plan_name = self.plan_name_edit.text().strip()
        if not plan_name or not self._case_ids:
            return
        self._result_path = target
        self._payload = new_plan_payload(plan_name, self._case_ids)
        self.accept()


class DslHelpDialog(QDialog):
    """DSL 语法速查。"""

    def __init__(self, keywords: list[str] | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle('DSL 语法提示')
        self.resize(820, 640)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(10)

        title = QLabel('DSL 语法速查')
        title.setObjectName('PageTitle')
        layout.addWidget(title)

        browser = QTextBrowser()
        browser.setOpenExternalLinks(True)
        browser.setHtml(_help_html(keywords or []))
        layout.addWidget(browser, 1)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        close = QPushButton('知道了')
        close.setObjectName('PrimaryButton')
        close.clicked.connect(self.accept)
        buttons.addWidget(close)
        layout.addLayout(buttons)


def _help_html(keywords: list[str]) -> str:
    keyword_text = '、'.join(keywords or BUILTIN_KEYWORDS)
    return f"""
    <style>
      body {{ font-family: 'Microsoft YaHei UI'; color: #1D1B20; font-size: 10.5pt; }}
      h2 {{ color: #6750A4; margin-top: 18px; }}
      h3 {{ color: #49454F; margin-top: 14px; }}
      code {{ background: #F3EDF7; color: #21005D; padding: 1px 4px; border-radius: 4px; }}
      pre {{ background: #F3EDF7; padding: 12px; border-radius: 10px; color: #1D1B20; }}
      li {{ margin: 4px 0; }}
      .muted {{ color: #79747E; }}
    </style>
    <h2>一条完整的 DSL 用例</h2>
    <pre>用例.基本信息(
    用例id=["TC101"],
    用例名称="用户登录成功",
    用例标签=["user", "smoke"],
    用例作者="lxl",
).前后置(
    凭据=用户凭据,
).步骤(
    "使用正确密码登录",
    token=登录(用户名=凭据["username"], 密码=凭据["password"]),
    输出("登录成功，令牌：{{token}}"),
    断言(token.startswith("token-"), 成功提示="返回了令牌", 失败提示="没有令牌"),
)</pre>
    <h2>三个段落</h2>
    <ul>
      <li><code>基本信息</code>：用例 id、名称、标签、作者；<code>用例id</code> 必填。</li>
      <li><code>前后置</code>：把夹具绑定成变量，例如 <code>凭据=用户凭据</code>；<code>auto_use=True</code> 的夹具不用绑定。</li>
      <li><code>步骤</code>：第一个字符串是步骤描述，后面是赋值、关键字调用、<code>输出</code>、<code>断言</code>。</li>
    </ul>
    <h2>写步骤</h2>
    <ul>
      <li><code>名称=表达式</code> 会把结果保存成变量，后续步骤用 <code>{{名称}}</code> 或表达式引用。</li>
      <li>表达式就是 Python 表达式，支持下标、方法调用和 lambda。</li>
      <li>参数之间可以用逗号或换行，支持 <code>#</code> 注释，中文全角标点会自动兼容。</li>
      <li><code>输出("内容 {{变量}}")</code> 打印日志；<code>断言(条件, 成功提示=..., 失败提示=...)</code> 做断言。</li>
    </ul>
    <h2>关键字与夹具</h2>
    <p>关键字在 <code>case_lib</code> 下用 <code>@frame_keyword</code> 声明；夹具在 <code>cases</code> 的 conftest.py 里用 <code>@frame_fixure</code> 声明，yield 之前是前置、之后是后置。</p>
    <p class="muted">当前项目可用的关键字：{keyword_text}</p>
    <h2>快捷键</h2>
    <ul>
      <li><code>Ctrl+Space</code>：补全章节、内置函数和关键字</li>
      <li><code>Ctrl+S</code>：保存当前文件</li>
      <li>在文件树右键：新建文件 / 新建目录 / 重命名 / 删除</li>
    </ul>
    """


class PytestPreviewDialog(QDialog):
    """把 DSL 转译出的 pytest 写法展示出来（只读预览）。"""

    def __init__(
        self,
        code: str,
        *,
        source: str = '',
        case_count: int = 0,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle('pytest 预览 · Flutter Test Studio')
        self.resize(1020, 720)
        self._code = code

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(10)

        title_row = QHBoxLayout()
        title = QLabel('pytest 预览')
        title.setObjectName('PageTitle')
        title_row.addWidget(title)
        title_row.addStretch(1)
        if source:
            source_label = QLabel(source)
            source_label.setObjectName('MutedLabel')
            source_label.setToolTip(source)
            title_row.addWidget(source_label)
        layout.addLayout(title_row)

        hint = QLabel(
            f'{case_count} 条用例 · 步骤 → allure.step，输出 → logger.info，'
            '断言 → assert；实际执行仍由 DSL runtime 调度，这里只看等价写法。'
        )
        hint.setObjectName('MutedLabel')
        hint.setWordWrap(True)
        layout.addWidget(hint)

        card = QFrame()
        card.setObjectName('Card')
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(1, 1, 1, 1)
        card_layout.setSpacing(0)
        self.editor = CodeEditor()
        self.editor.setReadOnly(True)
        self.editor.set_language('python')
        self.editor.setPlainText(code)
        card_layout.addWidget(self.editor)
        layout.addWidget(card, 1)

        buttons = QHBoxLayout()
        buttons.setSpacing(10)
        copy = QPushButton('复制代码')
        copy.setObjectName('TonalButton')
        copy.clicked.connect(self._copy)
        buttons.addWidget(copy)
        self.copy_hint = QLabel('')
        self.copy_hint.setObjectName('MutedLabel')
        buttons.addWidget(self.copy_hint)
        buttons.addStretch(1)
        close = QPushButton('关闭')
        close.setObjectName('PrimaryButton')
        close.clicked.connect(self.accept)
        buttons.addWidget(close)
        layout.addLayout(buttons)

    def _copy(self) -> None:
        QApplication.clipboard().setText(self._code)
        self.copy_hint.setText('已复制到剪贴板')
        QTimer.singleShot(2000, lambda: self.copy_hint.setText(''))


def confirm_save(parent: QWidget, filename: str) -> str:
    """返回 save / discard / cancel。"""
    box = QMessageBox(parent)
    box.setWindowTitle('未保存的修改')
    box.setIcon(QMessageBox.Icon.Question)
    box.setText(f'“{filename}” 有未保存的修改。')
    box.setInformativeText('是否保存后继续？')
    box.setStandardButtons(
        QMessageBox.StandardButton.Save
        | QMessageBox.StandardButton.Discard
        | QMessageBox.StandardButton.Cancel
    )
    save_button = box.button(QMessageBox.StandardButton.Save)
    discard_button = box.button(QMessageBox.StandardButton.Discard)
    cancel_button = box.button(QMessageBox.StandardButton.Cancel)
    if save_button:
        save_button.setText('保存')
    if discard_button:
        discard_button.setText('不保存')
    if cancel_button:
        cancel_button.setText('取消')
    result = box.exec()
    if result == QMessageBox.StandardButton.Save:
        return 'save'
    if result == QMessageBox.StandardButton.Discard:
        return 'discard'
    return 'cancel'


def confirm_delete(parent: QWidget, path: Path) -> bool:
    box = QMessageBox(parent)
    box.setWindowTitle('确认删除')
    box.setIcon(QMessageBox.Icon.Warning)
    box.setText(f'确定删除“{path.name}”吗？')
    box.setInformativeText('目录会连同内部文件一起删除，此操作不可撤销。')
    box.setStandardButtons(
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel
    )
    yes = box.button(QMessageBox.StandardButton.Yes)
    if yes:
        yes.setText('删除')
    cancel = box.button(QMessageBox.StandardButton.Cancel)
    if cancel:
        cancel.setText('取消')
    return box.exec() == QMessageBox.StandardButton.Yes
