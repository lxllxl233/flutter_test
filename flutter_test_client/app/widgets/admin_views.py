"""后台管理风格的列表页与 Allure 报告页。"""
from __future__ import annotations

import logging
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import webbrowser
from pathlib import Path

from PySide6.QtCore import QProcess, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMenu,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from app.services.project import (
    CaseEntry,
    EnvInfo,
    KeywordEntry,
    PlanEntry,
    ReportRecord,
    category_root,
    discover_envs,
    display_path,
    display_relative,
    json_payload,
    scan_cases,
    scan_keywords,
    scan_plans,
    scan_reports,
)
from app.services.report_server import (
    clear_report_request,
    report_url,
    wait_for_report_request,
)

logger = logging.getLogger('flutter_test_client.report')

TABLE_STYLE = """
QTableWidget {
    border-radius: 12px;
}
"""


def _make_table(headers: list[str], widths: list[int | None]) -> QTableWidget:
    table = QTableWidget(0, len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.verticalHeader().setVisible(False)
    table.setShowGrid(False)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setAlternatingRowColors(False)
    table.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    table.setWordWrap(False)
    table.setSortingEnabled(False)
    header = table.horizontalHeader()
    header.setHighlightSections(False)
    for index, width in enumerate(widths):
        if width is None:
            header.setSectionResizeMode(index, QHeaderView.ResizeMode.Stretch)
        elif width <= 0:
            header.setSectionResizeMode(index, QHeaderView.ResizeMode.ResizeToContents)
        else:
            header.setSectionResizeMode(index, QHeaderView.ResizeMode.Fixed)
            header.resizeSection(index, width)
    return table


def _scope_title(project: Path, directory: Path, category: str, label: str) -> str:
    if directory.resolve() == category_root(project, category).resolve():
        return label
    relative = display_relative(project, directory)
    if relative.startswith(f'{label} / '):
        return relative
    return f'{label} / {directory.name}'


def _page_header(
    layout: QVBoxLayout,
    title: str,
    subtitle: str,
    breadcrumb: str = '',
) -> tuple[QLabel, QLabel]:
    if breadcrumb:
        crumb = QLabel(breadcrumb)
        crumb.setObjectName('Breadcrumb')
        layout.addWidget(crumb)
    title_label = QLabel(title)
    title_label.setObjectName('PageTitle')
    layout.addWidget(title_label)
    subtitle_label = QLabel(subtitle)
    subtitle_label.setObjectName('MutedLabel')
    subtitle_label.setWordWrap(True)
    layout.addWidget(subtitle_label)
    return title_label, subtitle_label


class CaseListView(QWidget):
    """用例列表：多选框、当前行、分页。"""

    selectionChanged = Signal(object, object)
    caseActivated = Signal(object, int)
    statusInfo = Signal(str)

    PAGE_SIZES = (8, 12, 20)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.project: Path | None = None
        self.directory: Path | None = None
        self._cases: list[CaseEntry] = []
        self._page_cases: list[CaseEntry] = []
        self._checked: set[str] = set()
        self._current: CaseEntry | None = None
        self._page = 0
        self._page_size = 8
        self._loading = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 12)
        layout.setSpacing(10)

        self.breadcrumb = QLabel('')
        self.breadcrumb.setObjectName('Breadcrumb')
        layout.addWidget(self.breadcrumb)

        title_row = QHBoxLayout()
        self.title = QLabel('用例')
        self.title.setObjectName('PageTitle')
        title_row.addWidget(self.title)
        self.count_chip = QLabel('')
        self.count_chip.setObjectName('Chip')
        title_row.addWidget(self.count_chip)
        title_row.addStretch(1)
        self.page_size_combo = QComboBox()
        for size in self.PAGE_SIZES:
            self.page_size_combo.addItem(f'每页 {size} 条', size)
        self.page_size_combo.setCurrentIndex(self.PAGE_SIZES.index(self._page_size))
        self.page_size_combo.currentIndexChanged.connect(self._page_size_changed)
        title_row.addWidget(self.page_size_combo)
        layout.addLayout(title_row)

        self.subtitle = QLabel('')
        self.subtitle.setObjectName('MutedLabel')
        self.subtitle.setWordWrap(True)
        layout.addWidget(self.subtitle)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(10)
        self.select_all = QCheckBox('全选本页')
        self.select_all.toggled.connect(self._toggle_page)
        toolbar.addWidget(self.select_all)
        self.selected_label = QLabel('未选择用例')
        self.selected_label.setObjectName('MutedLabel')
        toolbar.addWidget(self.selected_label)
        toolbar.addStretch(1)
        clear = QPushButton('清空勾选')
        clear.setObjectName('TextButton')
        clear.clicked.connect(self._clear_checked)
        toolbar.addWidget(clear)
        layout.addLayout(toolbar)

        self.table = _make_table(
            ['', '用例 ID', '用例名称', '标签', '作者', '文件'],
            [44, 92, None, 190, 82, 240],
        )
        self.table.itemChanged.connect(self._on_item_changed)
        self.table.itemSelectionChanged.connect(self._on_selection)
        self.table.cellDoubleClicked.connect(self._on_double_click)
        self.table.setStyleSheet(TABLE_STYLE)
        layout.addWidget(self.table, 1)

        self.empty = QLabel(
            '这个目录还没有 DSL 用例。\n'
            '在左侧「用例」目录右键，新建 DSL 用例或目录。'
        )
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setObjectName('MutedLabel')
        self.empty.setWordWrap(True)
        layout.addWidget(self.empty, 1)

        footer = QHBoxLayout()
        footer.setSpacing(8)
        self.prev_button = QPushButton('上一页')
        self.prev_button.setObjectName('TextButton')
        self.prev_button.clicked.connect(lambda: self._change_page(-1))
        self.page_label = QLabel('')
        self.page_label.setObjectName('MutedLabel')
        self.next_button = QPushButton('下一页')
        self.next_button.setObjectName('TextButton')
        self.next_button.clicked.connect(lambda: self._change_page(1))
        footer.addWidget(self.prev_button)
        footer.addWidget(self.page_label)
        footer.addWidget(self.next_button)
        footer.addStretch(1)
        layout.addLayout(footer)

    def set_project(self, project: Path, directory: Path) -> None:
        self.project = project
        self.directory = directory
        self._page = 0
        self._current = None
        self._checked.clear()
        self.refresh()

    def reset(self) -> None:
        self.project = None
        self.directory = None
        self._cases = []
        self._current = None
        self._checked.clear()
        self.selectionChanged.emit([], None)

    def refresh(self) -> None:
        if self.project is None or self.directory is None:
            return
        self._cases = scan_cases(self.directory, recursive=True)
        self._cases.sort(key=lambda case: (case.case_id.lower(), str(case.file), case.line))
        title = _scope_title(self.project, self.directory, 'cases', '用例')
        self.title.setText(title)
        self.breadcrumb.setText(display_path(self.project, self.directory))
        self.count_chip.setText(f'{len(self._cases)} 条')
        self.subtitle.setText(
            f'{display_relative(self.project, self.directory)} · '
            '勾选用例后构建选中用例，或点选一条用例构建当前用例；双击查看 DSL 内容。'
        )
        self.statusInfo.emit(f'{title} · {len(self._cases)} 条用例')
        self._page = 0
        self._current = None
        self._render_page()

    def selected_cases(self) -> list[CaseEntry]:
        return [case for case in self._cases if case.case_id in self._checked]

    def current_case(self) -> CaseEntry | None:
        return self._current

    def _render_page(self) -> None:
        self._loading = True
        self._current = None
        self.table.clearSelection()
        self.table.setRowCount(0)
        if not self._cases:
            self.table.setVisible(False)
            self.empty.setVisible(True)
            self.page_label.setText('第 0 / 0 页')
            self.prev_button.setEnabled(False)
            self.next_button.setEnabled(False)
        else:
            self.table.setVisible(True)
            self.empty.setVisible(False)
            total_pages = max(1, (len(self._cases) + self._page_size - 1) // self._page_size)
            self._page = max(0, min(self._page, total_pages - 1))
            start = self._page * self._page_size
            self._page_cases = self._cases[start:start + self._page_size]
            self.table.setRowCount(len(self._page_cases))
            for row, case in enumerate(self._page_cases):
                check = QTableWidgetItem()
                check.setFlags(
                    Qt.ItemFlag.ItemIsUserCheckable
                    | Qt.ItemFlag.ItemIsEnabled
                    | Qt.ItemFlag.ItemIsSelectable
                )
                check.setCheckState(
                    Qt.CheckState.Checked
                    if case.case_id in self._checked
                    else Qt.CheckState.Unchecked
                )
                check.setData(Qt.ItemDataRole.UserRole, case.key)
                self.table.setItem(row, 0, check)
                values = [
                    case.case_id or '未命名',
                    case.name,
                    ' / '.join(case.tags),
                    case.author or '-',
                    display_relative(self.project, case.file) if self.project else case.file.name,
                ]
                for column, value in enumerate(values, start=1):
                    item = QTableWidgetItem(value)
                    item.setToolTip(str(case.file))
                    self.table.setItem(row, column, item)
                self.table.setRowHeight(row, 40)
            self.page_label.setText(f'第 {self._page + 1} / {total_pages} 页')
            self.prev_button.setEnabled(self._page > 0)
            self.next_button.setEnabled(self._page < total_pages - 1)
        self._loading = False
        self._sync_select_all()
        self._emit_selection()

    def _on_item_changed(self, item: QTableWidgetItem) -> None:
        if self._loading or item.column() != 0:
            return
        case = self._case_for_row(item.row())
        if case is None:
            return
        if item.checkState() == Qt.CheckState.Checked:
            self._checked.add(case.case_id)
        else:
            self._checked.discard(case.case_id)
        self._sync_select_all()
        self._emit_selection()

    def _on_selection(self) -> None:
        if self._loading:
            return
        row = self.table.currentRow()
        self._current = self._case_for_row(row) if row >= 0 else None
        self._emit_selection()

    def _on_double_click(self, row: int, _column: int) -> None:
        case = self._case_for_row(row)
        if case is not None:
            self.caseActivated.emit(case.file, case.line)

    def _case_for_row(self, row: int) -> CaseEntry | None:
        if 0 <= row < len(self._page_cases):
            return self._page_cases[row]
        return None

    def _sync_select_all(self) -> None:
        all_checked = bool(self._page_cases) and all(
            case.case_id in self._checked for case in self._page_cases
        )
        self.select_all.blockSignals(True)
        self.select_all.setChecked(all_checked)
        self.select_all.blockSignals(False)

    def _emit_selection(self) -> None:
        selected = self.selected_cases()
        current = self._current
        if selected:
            self.selected_label.setText(f'已勾选 {len(selected)} 条用例')
        elif current is not None:
            self.selected_label.setText(f'当前用例：{current.name}')
        else:
            self.selected_label.setText('未选择用例')
        self.selectionChanged.emit(selected, current)

    def _toggle_page(self, checked: bool) -> None:
        if self._loading:
            return
        for case in self._page_cases:
            if not case.case_id:
                continue
            if checked:
                self._checked.add(case.case_id)
            else:
                self._checked.discard(case.case_id)
        for row, case in enumerate(self._page_cases):
            item = self.table.item(row, 0)
            if item is None:
                continue
            self._loading = True
            item.setCheckState(
                Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
            )
            self._loading = False
        self._sync_select_all()
        self._emit_selection()

    def _clear_checked(self) -> None:
        self._checked.clear()
        self._loading = True
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 0)
            if item is not None:
                item.setCheckState(Qt.CheckState.Unchecked)
        self._loading = False
        self._sync_select_all()
        self._emit_selection()

    def _change_page(self, delta: int) -> None:
        if not self._cases:
            return
        total_pages = max(1, (len(self._cases) + self._page_size - 1) // self._page_size)
        new_page = max(0, min(self._page + delta, total_pages - 1))
        if new_page != self._page:
            self._page = new_page
            self._render_page()

    def _page_size_changed(self, index: int) -> None:
        self._page_size = int(self.page_size_combo.itemData(index))
        self._page = 0
        self._render_page()


class KeywordListView(QWidget):
    """关键字目录：关键字列表或文件检视入口。"""

    fileActivated = Signal(object, int)
    statusInfo = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.project: Path | None = None
        self.directory: Path | None = None
        self._entries: list[KeywordEntry] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 12)
        layout.setSpacing(10)
        self.breadcrumb = QLabel('')
        self.breadcrumb.setObjectName('Breadcrumb')
        layout.addWidget(self.breadcrumb)
        title_row = QHBoxLayout()
        self.title = QLabel('关键字')
        self.title.setObjectName('PageTitle')
        title_row.addWidget(self.title)
        self.count_chip = QLabel('')
        self.count_chip.setObjectName('Chip')
        title_row.addWidget(self.count_chip)
        title_row.addStretch(1)
        layout.addLayout(title_row)
        self.subtitle = QLabel('')
        self.subtitle.setObjectName('MutedLabel')
        self.subtitle.setWordWrap(True)
        layout.addWidget(self.subtitle)

        self.table = _make_table(
            ['关键字', '模块', '来源', '行号'],
            [220, None, 360, 72],
        )
        self.table.cellDoubleClicked.connect(self._open_row)
        layout.addWidget(self.table, 1)
        self.hint = QLabel('双击来源文件可在右侧检视 Python 实现；关键字目录右键只提供新建 Markdown 文档。')
        self.hint.setObjectName('MutedLabel')
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)

    def set_project(self, project: Path, directory: Path) -> None:
        self.project = project
        self.directory = directory
        self.refresh()

    def refresh(self) -> None:
        if self.project is None or self.directory is None:
            return
        self._entries = scan_keywords(self.project, self.directory)
        title = _scope_title(self.project, self.directory, 'case_lib', '关键字')
        self.title.setText(title)
        self.breadcrumb.setText(display_path(self.project, self.directory))
        self.count_chip.setText(f'{len(self._entries)} 个')
        self.subtitle.setText(
            f'{display_relative(self.project, self.directory)} · '
            '此处只展示关键字索引，不展示模块说明文档。'
        )
        self._populate()
        self.statusInfo.emit(f'{title} · {len(self._entries)} 个关键字')

    def _populate(self) -> None:
        self.table.setRowCount(0)
        for row, entry in enumerate(self._entries):
            self.table.insertRow(row)
            values = [
                entry.name,
                entry.module,
                '内置' if entry.builtin else (
                    display_relative(self.project, entry.file) if self.project and entry.file else '-'
                ),
                '-' if entry.builtin else str(entry.line),
            ]
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if entry.file is not None:
                    item.setToolTip(str(entry.file))
                self.table.setItem(row, column, item)
            self.table.setRowHeight(row, 40)

    def _open_row(self, row: int, _column: int) -> None:
        if 0 <= row < len(self._entries):
            entry = self._entries[row]
            if entry.file is not None:
                self.fileActivated.emit(entry.file, entry.line)


class EnvironmentListView(QWidget):
    """环境列表，环境名称统一使用 env_name。"""

    envActivated = Signal(object)
    envSelected = Signal(object)
    statusInfo = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.project: Path | None = None
        self.directory: Path | None = None
        self._envs: list[EnvInfo] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 12)
        layout.setSpacing(10)
        self.breadcrumb = QLabel('')
        self.breadcrumb.setObjectName('Breadcrumb')
        layout.addWidget(self.breadcrumb)
        title_row = QHBoxLayout()
        self.title = QLabel('环境')
        self.title.setObjectName('PageTitle')
        title_row.addWidget(self.title)
        self.count_chip = QLabel('')
        self.count_chip.setObjectName('Chip')
        title_row.addWidget(self.count_chip)
        title_row.addStretch(1)
        layout.addLayout(title_row)
        self.subtitle = QLabel('')
        self.subtitle.setObjectName('MutedLabel')
        self.subtitle.setWordWrap(True)
        layout.addWidget(self.subtitle)

        self.table = _make_table(
            ['环境名称', '配置文件', 'remote_ip', '用户数'],
            [230, None, 180, 80],
        )
        self.table.itemSelectionChanged.connect(self._selection_changed)
        self.table.cellDoubleClicked.connect(self._open_row)
        layout.addWidget(self.table, 1)
        hint = QLabel('双击环境可在右侧检视 JSON；右键环境目录可以新增环境或目录。')
        hint.setObjectName('MutedLabel')
        hint.setWordWrap(True)
        layout.addWidget(hint)

    def set_project(self, project: Path, directory: Path) -> None:
        self.project = project
        self.directory = directory
        self.refresh()

    def refresh(self) -> None:
        if self.project is None or self.directory is None:
            return
        all_envs = discover_envs(self.project)
        if self.directory.resolve() != (self.project / 'config').resolve():
            try:
                relative = self.directory.relative_to(self.project / 'config')
            except ValueError:
                relative = Path()
            if relative.parts:
                all_envs = [
                    env for env in all_envs
                    if env.path.parent == self.directory
                    or self.directory in env.path.parents
                ]
        self._envs = all_envs
        title = _scope_title(self.project, self.directory, 'config', '环境')
        self.title.setText(title)
        self.breadcrumb.setText(display_path(self.project, self.directory))
        self.count_chip.setText(f'{len(self._envs)} 个')
        self.subtitle.setText(
            f'{display_relative(self.project, self.directory)} · '
            '环境名称统一读取 JSON 中的 env_name。'
        )
        self._populate()
        self.statusInfo.emit(f'{title} · {len(self._envs)} 个环境')

    def _populate(self) -> None:
        self.table.setRowCount(0)
        for row, env in enumerate(self._envs):
            payload = json_payload(env.path)
            users = payload.get('user_list', [])
            values = [
                env.name,
                display_relative(self.project, env.path) if self.project else env.path.name,
                str(payload.get('remote_ip', '-')),
                str(len(users)) if isinstance(users, list) else '-',
            ]
            self.table.insertRow(row)
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setToolTip(str(env.path))
                self.table.setItem(row, column, item)
            self.table.setRowHeight(row, 40)

    def _selection_changed(self) -> None:
        row = self.table.currentRow()
        if 0 <= row < len(self._envs):
            self.envSelected.emit(self._envs[row])

    def _open_row(self, row: int, _column: int) -> None:
        if 0 <= row < len(self._envs):
            self.envActivated.emit(self._envs[row].path)


class PlanListView(QWidget):
    """测试计划列表。"""

    planSelected = Signal(object)
    planActivated = Signal(object)
    statusInfo = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.project: Path | None = None
        self.directory: Path | None = None
        self._plans: list[PlanEntry] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 12)
        layout.setSpacing(10)
        self.breadcrumb = QLabel('')
        self.breadcrumb.setObjectName('Breadcrumb')
        layout.addWidget(self.breadcrumb)
        title_row = QHBoxLayout()
        self.title = QLabel('测试计划')
        self.title.setObjectName('PageTitle')
        title_row.addWidget(self.title)
        self.count_chip = QLabel('')
        self.count_chip.setObjectName('Chip')
        title_row.addWidget(self.count_chip)
        title_row.addStretch(1)
        layout.addLayout(title_row)
        self.subtitle = QLabel('')
        self.subtitle.setObjectName('MutedLabel')
        self.subtitle.setWordWrap(True)
        layout.addWidget(self.subtitle)

        self.table = _make_table(
            ['计划名称', '用例数', '文件', '更新时间'],
            [240, 80, None, 160],
        )
        self.table.itemSelectionChanged.connect(self._selection_changed)
        self.table.cellDoubleClicked.connect(self._open_row)
        layout.addWidget(self.table, 1)
        hint = QLabel('点选一个测试计划即可构建；双击或选择文件可查看计划 JSON。')
        hint.setObjectName('MutedLabel')
        hint.setWordWrap(True)
        layout.addWidget(hint)

    def set_project(self, project: Path, directory: Path) -> None:
        self.project = project
        self.directory = directory
        self.refresh()

    def refresh(self) -> None:
        if self.project is None or self.directory is None:
            return
        self._plans = scan_plans(self.project, self.directory)
        title = _scope_title(self.project, self.directory, 'task', '测试计划')
        self.title.setText(title)
        self.breadcrumb.setText(display_path(self.project, self.directory))
        self.count_chip.setText(f'{len(self._plans)} 个')
        self.subtitle.setText(
            f'{display_relative(self.project, self.directory)} · '
            '计划名称读取 JSON 中的 plan_name。'
        )
        self._populate()
        self.statusInfo.emit(f'{title} · {len(self._plans)} 个计划')

    def _populate(self) -> None:
        self.table.setRowCount(0)
        for row, plan in enumerate(self._plans):
            values = [
                plan.name,
                str(len(plan.case_ids)),
                display_relative(self.project, plan.file) if self.project else plan.file.name,
                _format_timestamp(plan.updated),
            ]
            self.table.insertRow(row)
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setToolTip(str(plan.file))
                self.table.setItem(row, column, item)
            self.table.setRowHeight(row, 40)

    def _selection_changed(self) -> None:
        row = self.table.currentRow()
        if 0 <= row < len(self._plans):
            self.planSelected.emit(self._plans[row])

    def _open_row(self, row: int, _column: int) -> None:
        if 0 <= row < len(self._plans):
            self.planActivated.emit(self._plans[row].file)


class ReportListView(QWidget):
    """报告目录：构建记录、生成 Allure、打开渲染。"""

    reportActivated = Signal(object)
    createRequested = Signal(object)
    statusInfo = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.project: Path | None = None
        self.directory: Path | None = None
        self._records: list[ReportRecord] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 12)
        layout.setSpacing(10)
        self.breadcrumb = QLabel('')
        self.breadcrumb.setObjectName('Breadcrumb')
        layout.addWidget(self.breadcrumb)
        title_row = QHBoxLayout()
        self.title = QLabel('报告')
        self.title.setObjectName('PageTitle')
        title_row.addWidget(self.title)
        self.count_chip = QLabel('')
        self.count_chip.setObjectName('Chip')
        title_row.addWidget(self.count_chip)
        title_row.addStretch(1)
        refresh = QPushButton('刷新')
        refresh.setObjectName('TextButton')
        refresh.clicked.connect(self.refresh)
        title_row.addWidget(refresh)
        layout.addLayout(title_row)
        self.subtitle = QLabel('')
        self.subtitle.setObjectName('MutedLabel')
        self.subtitle.setWordWrap(True)
        layout.addWidget(self.subtitle)

        self.table = _make_table(
            ['构建记录', '用例数', '通过', '失败', 'Allure 状态'],
            [240, 90, 80, 80, None],
        )
        self.table.cellDoubleClicked.connect(self._open_row)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._context_menu)
        layout.addWidget(self.table, 1)
        hint = QLabel('右键构建记录创建 Allure 报告；生成后双击记录在右侧渲染。')
        hint.setObjectName('MutedLabel')
        hint.setWordWrap(True)
        layout.addWidget(hint)

    def set_project(self, project: Path, directory: Path) -> None:
        self.project = project
        self.directory = directory
        self.refresh()

    def refresh(self) -> None:
        if self.project is None or self.directory is None:
            return
        self._records = scan_reports(self.project, self.directory)
        title = _scope_title(self.project, self.directory, 'report', '报告')
        self.title.setText(title)
        self.breadcrumb.setText(display_path(self.project, self.directory))
        self.count_chip.setText(f'{len(self._records)} 条')
        self.subtitle.setText(
            f'{display_relative(self.project, self.directory)} · '
            '报告来自 report 目录，生成后可在右侧渲染 Allure 页面。'
        )
        self._populate()
        self.statusInfo.emit(f'{title} · {len(self._records)} 条构建记录')

    def _populate(self) -> None:
        self.table.setRowCount(0)
        for row, record in enumerate(self._records):
            values = [
                record.name,
                str(record.total) if record.total else '-',
                str(record.passed) if record.total else '-',
                str(record.failed) if record.failed else '-',
                '已生成' if record.has_report else '未生成',
            ]
            self.table.insertRow(row)
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setToolTip(str(record.path))
                self.table.setItem(row, column, item)
            self.table.setRowHeight(row, 40)

    def _record_for_row(self, row: int) -> ReportRecord | None:
        if 0 <= row < len(self._records):
            return self._records[row]
        return None

    def _open_row(self, row: int, _column: int) -> None:
        record = self._record_for_row(row)
        if record is not None:
            self.reportActivated.emit(record)

    def _context_menu(self, position) -> None:
        index = self.table.indexAt(position)
        if not index.isValid():
            return
        row = index.row()
        record = self._record_for_row(row)
        if record is None:
            return
        self.table.selectRow(row)
        menu = QMenu(self)
        menu.addAction('打开报告', lambda: self.reportActivated.emit(record))
        if record.has_results:
            menu.addAction(
                '创建 Allure 报告',
                lambda: self.createRequested.emit(record),
            )
        else:
            action = menu.addAction('没有原始结果，无法生成报告')
            action.setEnabled(False)
        menu.exec(self.table.viewport().mapToGlobal(position))


class ReportDetailView(QWidget):
    """右侧渲染 Allure 结果摘要；完整 HTML 可交给系统浏览器。"""

    createRequested = Signal(object)
    statusInfo = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.project: Path | None = None
        self.record: ReportRecord | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 12)
        layout.setSpacing(10)
        self.breadcrumb = QLabel('')
        self.breadcrumb.setObjectName('Breadcrumb')
        layout.addWidget(self.breadcrumb)
        title_row = QHBoxLayout()
        self.title = QLabel('Allure 报告')
        self.title.setObjectName('PageTitle')
        title_row.addWidget(self.title)
        title_row.addStretch(1)
        self.open_button = QPushButton('在浏览器打开')
        self.open_button.setObjectName('TextButton')
        self.open_button.clicked.connect(self._open_external)
        title_row.addWidget(self.open_button)
        self.copy_button = QPushButton('复制报告链接')
        self.copy_button.setObjectName('TextButton')
        self.copy_button.clicked.connect(self._copy_report_link)
        title_row.addWidget(self.copy_button)
        self.create_button = QPushButton('创建 Allure 报告')
        self.create_button.setObjectName('PrimaryButton')
        self.create_button.clicked.connect(self._request_create)
        title_row.addWidget(self.create_button)
        layout.addLayout(title_row)
        self.meta = QLabel('')
        self.meta.setObjectName('MutedLabel')
        self.meta.setWordWrap(True)
        layout.addWidget(self.meta)

        card = QFrame()
        card.setObjectName('Card')
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(0, 0, 0, 0)
        self.browser = QTextBrowser()
        self.browser.setObjectName('MarkdownView')
        self.browser.setOpenExternalLinks(True)
        card_layout.addWidget(self.browser)
        layout.addWidget(card, 1)

    def set_project(self, project: Path) -> None:
        self.project = project

    def show_record(self, record: ReportRecord) -> None:
        self.record = record
        self.title.setText(f'Allure 报告 · {record.name}')
        self.breadcrumb.setText(
            display_relative(self.project, record.path) if self.project else str(record.path)
        )
        if record.has_report:
            self.meta.setText(
                f'{record.passed} passed · {record.failed} failed · {record.total} total'
                f'   ·   {display_relative(self.project, record.report_index) if self.project else record.report_index.name}'
            )
            self.open_button.setVisible(True)
            self.copy_button.setVisible(True)
            self.create_button.setVisible(False)
            self.browser.setHtml(_allure_summary_html(record))
        elif not record.has_results:
            self.meta.setText(
                f'构建记录：{record.path} · 没有 Allure 原始结果'
            )
            self.open_button.setVisible(False)
            self.copy_button.setVisible(False)
            self.create_button.setVisible(False)
            self.browser.setHtml(
                f"""
                <div style="font-family:'Microsoft YaHei UI'; padding:40px; color:#49454F;">
                  <h2 style="color:#6750A4;">没有可生成的 Allure 结果</h2>
                  <p>这条记录里没有 <code>*-result.json</code>，可能只是旧的 HTML 报告目录或一次空构建。</p>
                  <p>请选择包含 pytest 原始结果的构建记录；只有执行过用例的记录才能生成 Allure 报告。</p>
                  <p style="color:#79747E;">{record.path}</p>
                </div>
                """
            )
        else:
            self.meta.setText(f'构建记录：{record.path} · Allure 报告尚未生成')
            self.open_button.setVisible(False)
            self.copy_button.setVisible(False)
            self.create_button.setVisible(True)
            self.browser.setHtml(
                f"""
                <div style="font-family:'Microsoft YaHei UI'; padding:40px; color:#49454F;">
                  <h2 style="color:#6750A4;">Allure 报告尚未生成</h2>
                  <p>这条构建记录包含 {record.total} 条结果，当前只有 pytest 原始结果。</p>
                  <p>点击右上角「创建 Allure 报告」，生成完成后会自动在右侧展示报告摘要。</p>
                  <p style="color:#79747E;">{record.path}</p>
                </div>
                """
            )
        self.browser.verticalScrollBar().setValue(0)
        self.statusInfo.emit(f'报告 {record.name}')

    def refresh_current(self) -> None:
        if self.record is not None:
            self.show_record(self.record)

    def _request_create(self) -> None:
        if self.record is not None:
            self.createRequested.emit(self.record)

    def _copy_report_link(self) -> None:
        if self.record is None or not self.record.report_index.is_file():
            return
        try:
            url = report_url(self.record.report_index.parent)
        except OSError as exc:
            logger.exception('copy report link: server start failed')
            QMessageBox.warning(self, '无法生成链接', str(exc))
            return
        QApplication.clipboard().setText(url)
        self.statusInfo.emit(f'报告链接已复制：{url}')
        logger.info('copy report link: url=%s', url)

    def _open_external(self) -> None:
        logger.info('open report: clicked')
        if self.record is None:
            logger.warning('open report: no record selected')
            return
        index = self.record.report_index
        logger.info(
            'open report: record=%s index=%s exists=%s',
            self.record.path,
            index,
            index.is_file(),
        )
        if not index.is_file():
            QMessageBox.information(
                self,
                '报告不存在',
                f'报告文件不存在：\n{index}\n\n请先创建 Allure 报告。',
            )
            return
        try:
            # 始终用 localhost 随机端口提供报告，避免 file:// 下的
            # XHR/同源限制，也避免浏览器直接打开目录内的 index.html。
            target_url = report_url(index.parent)
            target_url = f'{target_url}?open={time.time_ns()}'
            clear_report_request(index.parent)
            logger.info('open report: server ready url=%s', target_url)
        except OSError as exc:
            logger.exception('open report: server start failed')
            QMessageBox.warning(
                self,
                '无法启动报告服务',
                f'无法启动本地报告服务：\n{exc}\n\n报告文件：{index}',
            )
            return

        opened = False
        default_browser: Path | None = None
        if sys.platform == 'win32':
            # 先直接启动默认浏览器；不依赖 QDesktopServices 的返回值，
            # 而是等待浏览器真正请求到本地报告 URL。
            default_browser = _default_http_browser()
            logger.info('open report: default browser=%s', default_browser)
            if default_browser is not None:
                _launch_browser(default_browser, target_url)
                opened = wait_for_report_request(index.parent, 3.0)
                logger.info(
                    'open report: default browser requested report=%s',
                    opened,
                )
            if not opened:
                logger.info('open report: trying Explorer shell')
                _open_with_explorer(target_url)
                opened = wait_for_report_request(index.parent, 1.5)
                logger.info('open report: explorer requested report=%s', opened)
            if not opened:
                for browser in _windows_browser_paths():
                    if (
                        default_browser is not None
                        and browser.resolve() == default_browser.resolve()
                    ):
                        continue
                    logger.info('open report: trying fallback browser=%s', browser)
                    _launch_browser(browser, target_url)
                    opened = wait_for_report_request(index.parent, 2.0)
                    logger.info(
                        'open report: fallback browser=%s requested report=%s',
                        browser,
                        opened,
                    )
                    if opened:
                        break
        if not opened and default_browser is None:
            try:
                opened = QDesktopServices.openUrl(QUrl(target_url))
                logger.info('open report: QDesktopServices returned %r', opened)
            except Exception:  # noqa: BLE001
                logger.exception('open report: QDesktopServices failed')
                opened = False
            if opened:
                opened = wait_for_report_request(index.parent, 2.0)
                logger.info('open report: QDesktopServices requested report=%s', opened)
        if not opened and default_browser is None:
            try:
                opened = webbrowser.open(target_url)
                logger.info('open report: webbrowser returned %r', opened)
            except Exception:  # noqa: BLE001
                logger.exception('open report: webbrowser failed')
                opened = False
            if opened:
                opened = wait_for_report_request(index.parent, 2.0)
                logger.info('open report: webbrowser requested report=%s', opened)
        if opened:
            self.statusInfo.emit(f'已在默认浏览器打开：{target_url}')
            logger.info('open report: success url=%s', target_url)
            return
        logger.error('open report: all browser launch methods failed')
        QMessageBox.warning(
            self,
            '无法打开浏览器',
            f'未能打开报告：\n{target_url}\n\n'
            '请确认系统已安装浏览器并设置了默认浏览器。',
        )


def _windows_browser_paths() -> list[Path]:
    """按优先级查找 Windows 上可用的浏览器可执行文件。"""
    roots = [
        os.environ.get('PROGRAMFILES'),
        os.environ.get('PROGRAMFILES(X86)'),
        os.environ.get('LOCALAPPDATA'),
    ]
    relative = [
        ('Microsoft', 'Edge', 'Application', 'msedge.exe'),
        ('Google', 'Chrome', 'Application', 'chrome.exe'),
        ('Mozilla Firefox', 'firefox.exe'),
    ]
    candidates: list[Path] = []
    for parts in relative:
        for root in roots:
            if not root:
                continue
            candidates.append(Path(root).joinpath(*parts))
    for name in ('msedge.exe', 'chrome.exe', 'firefox.exe'):
        found = shutil.which(name)
        if found:
            candidates.append(Path(found))
    unique: list[Path] = []
    seen: set[str] = set()
    for path in candidates:
        key = str(path).lower()
        if key in seen or not path.is_file():
            continue
        seen.add(key)
        unique.append(path)
    return unique


def _open_with_explorer(target_url: str) -> bool:
    """通过 Explorer 的 ShellExecute 打开 URL，等价于用户点击链接。"""
    if sys.platform != 'win32':
        return False
    explorer = Path(os.environ.get('WINDIR', r'C:\Windows')) / 'explorer.exe'
    if not explorer.is_file():
        logger.warning('explorer: not found path=%s', explorer)
        return False
    try:
        process = subprocess.Popen(
            [str(explorer), target_url],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
        )
        logger.info('explorer: pid=%s url=%s', process.pid, target_url)
        return True
    except OSError:
        logger.exception('explorer: launch failed')
        return False


def _default_http_browser() -> Path | None:
    """从 Windows 注册表解析默认 HTTP 浏览器可执行文件。"""
    if sys.platform != 'win32':
        return None
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r'Software\Microsoft\Windows\Shell\Associations'
            r'\UrlAssociations\http\UserChoice',
        ) as key:
            prog_id, _ = winreg.QueryValueEx(key, 'ProgId')
        with winreg.OpenKey(
            winreg.HKEY_CLASSES_ROOT,
            rf'{prog_id}\shell\open\command',
        ) as key:
            command, _ = winreg.QueryValueEx(key, '')
        executable = shlex.split(command, posix=False)[0].strip('"')
        path = Path(executable)
        if path.is_file():
            return path
    except (OSError, IndexError, ValueError):
        return None
    return None


def _browser_profile_dir(browser: Path) -> Path:
    """为 Chrome 使用全新的独立配置，避免复用后台无窗口实例。"""
    profile = Path(
        tempfile.mkdtemp(prefix=f'flutter_test_{browser.stem}_')
    )
    return profile


def _browser_arguments(browser: Path, profile: Path, target_url: str) -> list[str]:
    """构造浏览器的启动参数。

    Chrome 的默认配置可能不可写，使用独立配置；Edge 在受限环境下用
    默认配置反而更容易复用已有窗口，因此不强制替换 profile。
    """
    if browser.name.lower() == 'firefox.exe':
        return ['-no-remote', target_url]
    args = [
        '--no-first-run',
        '--no-default-browser-check',
        '--disable-crash-reporter',
        '--disable-breakpad',
        '--no-crashpad',
        '--disable-extensions',
        '--disable-gpu',
        '--no-proxy-server',
        '--proxy-bypass-list=<-loopback>',
        '--new-window',
        target_url,
    ]
    if browser.name.lower() == 'chrome.exe':
        args.insert(0, f'--user-data-dir={profile}')
    return args


def _launch_browser(browser: Path, target_url: str) -> bool:
    """启动浏览器，并根据进程是否存活判断是否真的启动成功。"""
    profile = _browser_profile_dir(browser)
    args = _browser_arguments(browser, profile, target_url)
    logger.info('browser: launch exe=%s args=%s', browser, args)
    try:
        process = subprocess.Popen(
            [str(browser), *args],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
        )
    except OSError:
        logger.exception('browser: Popen failed exe=%s', browser)
        return False

    time.sleep(0.8)
    exit_code = process.poll()
    logger.info(
        'browser: pid=%s exit_after_800ms=%r',
        process.pid,
        exit_code,
    )
    # Chromium 可能把 URL 交给已有实例后以 0 退出，这仍然算打开成功。
    return exit_code in (None, 0)


class OverviewView(QWidget):
    """项目总览：分类入口和数量。"""

    categoryActivated = Signal(str)
    statusInfo = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.project: Path | None = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 12)
        layout.setSpacing(10)
        self.breadcrumb = QLabel('')
        self.breadcrumb.setObjectName('Breadcrumb')
        layout.addWidget(self.breadcrumb)
        self.title = QLabel('项目总览')
        self.title.setObjectName('PageTitle')
        layout.addWidget(self.title)
        self.subtitle = QLabel('从左侧选择分类目录；在用例列表勾选用例或选择测试计划后才能构建。')
        self.subtitle.setObjectName('MutedLabel')
        self.subtitle.setWordWrap(True)
        layout.addWidget(self.subtitle)

        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(12)
        self.cards: list[QPushButton] = []
        specs = [
            ('cases', '用例', '勾选用例或点选当前用例构建'),
            ('case_lib', '关键字', '查看关键字索引与 Python 实现'),
            ('config', '环境', '读取 env_name 并切换测试床'),
            ('task', '测试计划', '选择计划构建整组用例'),
            ('report', '报告', '创建并渲染 Allure 报告'),
        ]
        for index, (category, label, description) in enumerate(specs):
            button = QPushButton()
            button.setObjectName('TonalButton')
            button.setMinimumHeight(112)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(
                lambda _checked=False, key=category: self.categoryActivated.emit(key)
            )
            button.setProperty('category', category)
            button.setText(f'{label}\n加载中…')
            button.setToolTip(description)
            grid.addWidget(button, index // 3, index % 3)
            self.cards.append(button)
        layout.addLayout(grid)

        guide = QFrame()
        guide.setObjectName('Card')
        guide_layout = QVBoxLayout(guide)
        guide_layout.setContentsMargins(18, 14, 18, 14)
        guide_layout.setSpacing(6)
        guide_title = QLabel('构建规则')
        guide_title.setObjectName('SectionTitle')
        guide_layout.addWidget(guide_title)
        rules = QLabel(
            '1. 用例目录：勾选一条或多条 → 构建选中用例；只点选一行 → 构建当前用例。\n'
            '2. 测试计划目录：点选计划 → 构建测试计划，按 plan_name 对应的 case_ids 执行。\n'
            '3. 关键字 / 环境 / 报告目录只用于查看和管理，不直接触发构建。\n'
            '4. 报告目录：右键构建记录创建 Allure 报告，生成后右侧展示结果摘要。'
        )
        rules.setObjectName('MutedLabel')
        rules.setWordWrap(True)
        guide_layout.addWidget(rules)
        layout.addWidget(guide)
        layout.addStretch(1)
        self.note = QLabel(
            '提示：关键字目录右键只能新建 Markdown 文档；用例目录支持 DSL、Markdown 和子目录；'
            '环境目录支持环境 JSON 和子目录；测试计划目录支持计划 JSON 和子目录。'
        )
        self.note.setObjectName('MutedLabel')
        self.note.setWordWrap(True)
        layout.addWidget(self.note)

    def set_project(self, project: Path) -> None:
        self.project = project
        self.breadcrumb.setText(project.name)
        self.title.setText('项目总览')
        counts = {
            'cases': len(scan_cases(project / 'cases', recursive=True)),
            'case_lib': len(scan_keywords(project)),
            'config': len(discover_envs(project)),
            'task': len(scan_plans(project)),
            'report': len(scan_reports(project)),
        }
        labels = {
            'cases': '用例',
            'case_lib': '关键字',
            'config': '环境',
            'task': '测试计划',
            'report': '报告',
        }
        for button in self.cards:
            category = str(button.property('category'))
            unit = '个' if category != 'cases' else '条'
            button.setText(f'{labels[category]}\n{counts[category]} {unit}')
        self.statusInfo.emit('项目总览')


def _format_timestamp(value: float) -> str:
    if not value:
        return '-'
    from datetime import datetime

    return datetime.fromtimestamp(value).strftime('%Y-%m-%d %H:%M')


def _allure_summary_html(record: ReportRecord) -> str:
    import html as html_lib

    rows: list[str] = []
    status_meta = {
        'passed': ('通过', '#2E7D32', '#D7F3D9'),
        'failed': ('失败', '#B3261E', '#F9DEDC'),
        'broken': ('异常', '#B3261E', '#F9DEDC'),
        'skipped': ('跳过', '#8A5A00', '#FFE0A3'),
    }
    for result_file in sorted(record.path.glob('*-result.json')):
        payload = json_payload(result_file)
        status = str(payload.get('status', 'unknown')).lower()
        label, color, background = status_meta.get(
            status, ('未知', '#49454F', '#F3EDF7')
        )
        name = str(payload.get('name') or payload.get('fullName') or result_file.stem)
        start = payload.get('start') or 0
        stop = payload.get('stop') or 0
        duration = max(0, int(stop) - int(start)) / 1000 if start and stop else 0
        labels = payload.get('labels') or []
        tags = []
        for item in labels:
            if not isinstance(item, dict):
                continue
            label_name = str(item.get('name') or '')
            value = str(item.get('value') or '')
            if not value:
                continue
            if label_name in {'feature', 'story', 'severity'}:
                tags.append(value)
            elif label_name == 'tag' and len(value) <= 28:
                tags.append(value)
        tags = tags[:3]
        details = payload.get('statusDetails') or {}
        message = str(details.get('message') or '') if isinstance(details, dict) else ''
        message_html = (
            f'<div style="color:#B3261E; font-size:9pt; margin-top:3px;">'
            f'{html_lib.escape(message[:300])}</div>' if message else ''
        )
        rows.append(
            '<tr>'
            f'<td style="padding:8px 10px; border-bottom:1px solid #F1EBF5;">'
            f'<span style="background:{background}; color:{color}; padding:3px 9px; '
            f'border-radius:8px; font-weight:600;">{label}</span></td>'
            f'<td style="padding:8px 10px; border-bottom:1px solid #F1EBF5;">'
            f'<b>{html_lib.escape(name)}</b>{message_html}</td>'
            f'<td style="padding:8px 10px; border-bottom:1px solid #F1EBF5; color:#79747E;">'
            f'{duration:.2f}s</td>'
            f'<td style="padding:8px 10px; border-bottom:1px solid #F1EBF5; color:#79747E;">'
            f'{html_lib.escape(" / ".join(tags))}</td>'
            '</tr>'
        )
    if not rows:
        rows.append(
            '<tr><td colspan="4" style="padding:24px; color:#79747E;">'
            '没有找到 Allure result JSON。</td></tr>'
        )
    total = len(list(record.path.glob('*-result.json')))
    return f"""
    <html><body style="font-family:'Microsoft YaHei UI'; color:#1D1B20;">
      <div style="padding:14px 18px 8px 18px;">
        <div style="color:#79747E; font-size:9pt;">ALLURE REPORT</div>
        <h1 style="font-size:22pt; margin:4px 0 2px 0; color:#1D1B20;">{record.name}</h1>
        <div style="color:#79747E; font-size:9pt;">{record.path}</div>
      </div>
      <table width="100%" cellspacing="0" cellpadding="10" style="margin:10px 14px;">
        <tr>
          <td width="25%" style="background:#F3EDF7; border-radius:12px;">
            <div style="color:#79747E; font-size:9pt;">用例总数</div>
            <div style="font-size:20pt; font-weight:700;">{total}</div>
          </td>
          <td width="8%"></td>
          <td width="25%" style="background:#D7F3D9; border-radius:12px;">
            <div style="color:#2E7D32; font-size:9pt;">通过</div>
            <div style="font-size:20pt; font-weight:700; color:#2E7D32;">{record.passed}</div>
          </td>
          <td width="8%"></td>
          <td width="25%" style="background:#F9DEDC; border-radius:12px;">
            <div style="color:#B3261E; font-size:9pt;">失败 / 异常</div>
            <div style="font-size:20pt; font-weight:700; color:#B3261E;">{record.failed}</div>
          </td>
        </tr>
      </table>
      <div style="padding:12px 18px 4px 18px;">
        <h2 style="font-size:14pt; color:#21005D; margin:8px 0;">用例结果</h2>
        <table width="100%" cellspacing="0" cellpadding="0">
          <tr style="background:#F3EDF7; color:#49454F;">
            <th align="left" style="padding:8px 10px;">状态</th>
            <th align="left" style="padding:8px 10px;">用例</th>
            <th align="left" style="padding:8px 10px;">耗时</th>
            <th align="left" style="padding:8px 10px;">标签</th>
          </tr>
          {''.join(rows)}
        </table>
        <p style="color:#79747E; font-size:9pt; margin-top:12px;">
          右侧为 Allure 结果摘要；点击「在浏览器打开」查看完整 Allure 交互报告。
        </p>
      </div>
    </body></html>
    """
