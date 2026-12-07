"""左侧项目资源树：展开图标、语义化目录、按目录类型新建。"""
from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import QDir, QModelIndex, QSortFilterProxyModel, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QFileSystemModel,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMenu,
    QMessageBox,
    QPushButton,
    QTreeView,
    QVBoxLayout,
    QWidget,
)

from app.services.project import (
    CATEGORY_ORDER,
    category_root,
    display_name,
    is_ignored_name,
    new_file_template,
    top_category,
    validate_entry_name,
    write_json,
    write_text,
)
from app.widgets.dialogs import (
    NewEntryDialog,
    NewEnvironmentDialog,
    NewPlanDialog,
    confirm_delete,
)


class ProjectFilterProxy(QSortFilterProxyModel):
    """隐藏噪音文件，并把顶层目录翻译成产品语义。"""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.project: Path | None = None
        self._name_cache: dict[str, str] = {}

    def set_project(self, project: Path | None) -> None:
        self.project = project
        self._name_cache.clear()
        self.invalidate()

    def filterAcceptsRow(self, source_row: int, source_parent: QModelIndex) -> bool:
        model = self.sourceModel()
        index = model.index(source_row, 0, source_parent)
        name = model.fileName(index)
        if is_ignored_name(name):
            return False
        if self.project is None:
            return True
        path = Path(model.filePath(index))
        try:
            relative = path.relative_to(self.project)
        except ValueError:
            return True
        # 报告只展示一次构建记录，记录内部的 allure 原始文件不进入文件树
        if relative.parts and relative.parts[0] == 'report' and len(relative.parts) > 1:
            return len(relative.parts) == 2 and path.is_dir()
        return True

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if (
            role == Qt.ItemDataRole.DisplayRole
            and index.isValid()
            and index.column() == 0
            and self.project is not None
        ):
            source = self.mapToSource(index)
            model = self.sourceModel()
            path = Path(model.filePath(source))
            cache_key = str(path)
            cached = self._name_cache.get(cache_key)
            if cached is None:
                cached = display_name(self.project, path)
                self._name_cache[cache_key] = cached
            return cached
        return super().data(index, role)

    def lessThan(self, left: QModelIndex, right: QModelIndex) -> bool:
        model = self.sourceModel()
        left_dir = model.isDir(left)
        right_dir = model.isDir(right)
        if left_dir != right_dir:
            return left_dir
        if self.project is not None:
            left_path = Path(model.filePath(left))
            right_path = Path(model.filePath(right))
            left_rank = self._top_rank(left_path)
            right_rank = self._top_rank(right_path)
            if left_rank != right_rank:
                return left_rank < right_rank
            # 报告记录按时间戳目录名倒序，最新构建排在最上面
            report_root = self.project / 'report'
            if (
                left_dir
                and right_dir
                and left_path.parent == report_root
                and right_path.parent == report_root
            ):
                return left_path.name > right_path.name
        return super().lessThan(left, right)

    def _top_rank(self, path: Path) -> int:
        if self.project is None:
            return 99
        try:
            relative = path.relative_to(self.project)
        except ValueError:
            return 99
        if len(relative.parts) != 1:
            return 99
        try:
            return CATEGORY_ORDER.index(relative.parts[0])
        except ValueError:
            return 99


class ProjectTreePanel(QFrame):
    pathActivated = Signal(object, bool)
    projectOverviewRequested = Signal()
    pathDeleted = Signal(object)
    structureChanged = Signal()
    createReportRequested = Signal(object)
    statusMessage = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName('LeftPanel')
        self.setMinimumWidth(270)
        self.setMaximumWidth(440)
        self.project: Path | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        header = QHBoxLayout()
        title = QLabel('资源管理器')
        title.setObjectName('SectionTitle')
        header.addWidget(title)
        header.addStretch(1)
        overview = QPushButton('总览')
        overview.setObjectName('TextButton')
        overview.setToolTip('查看项目分类总览')
        overview.clicked.connect(self.projectOverviewRequested)
        header.addWidget(overview)
        refresh = QPushButton('刷新')
        refresh.setObjectName('TextButton')
        refresh.setToolTip('刷新文件树（F5）')
        refresh.clicked.connect(self.refresh)
        header.addWidget(refresh)
        layout.addLayout(header)

        self.project_label = QLabel('未打开项目')
        self.project_label.setObjectName('MutedLabel')
        self.project_label.setWordWrap(False)
        layout.addWidget(self.project_label)

        self.model = QFileSystemModel(self)
        self.model.setFilter(
            QDir.Filter.AllDirs | QDir.Filter.Files | QDir.Filter.NoDotAndDotDot
        )
        self.model.setReadOnly(True)
        self.model.setNameFilterDisables(False)
        self.model.setRootPath('')

        self.proxy = ProjectFilterProxy(self)
        self.proxy.setSourceModel(self.model)
        self.proxy.setSortCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.proxy.setDynamicSortFilter(True)

        self.view = QTreeView()
        self.view.setModel(self.proxy)
        self.view.setHeaderHidden(True)
        self.view.setAnimated(False)
        self.view.setIndentation(22)
        self.view.setRootIsDecorated(True)
        self.view.setItemsExpandable(True)
        self.view.setSortingEnabled(True)
        self.view.sortByColumn(0, Qt.SortOrder.AscendingOrder)
        self.view.setEditTriggers(QTreeView.EditTrigger.NoEditTriggers)
        self.view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.view.customContextMenuRequested.connect(self._context_menu)
        self.view.setExpandsOnDoubleClick(True)
        self.view.setUniformRowHeights(True)
        self.view.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.view.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        for column in range(1, self.model.columnCount()):
            self.view.setColumnHidden(column, True)
        layout.addWidget(self.view, 1)
        self.view.selectionModel().currentChanged.connect(self._current_changed)

        hint = QLabel('右键目录新建内容 · 勾选用例后可构建')
        hint.setObjectName('MutedLabel')
        hint.setStyleSheet('font-size: 8.5pt;')
        layout.addWidget(hint)

    # ------------------------------------------------------------------ 项目
    def set_project(self, project: Path) -> None:
        self.project = project.resolve()
        self.project_label.setText(self.project.name)
        self.project_label.setToolTip(str(self.project))
        self.proxy.set_project(self.project)
        self.model.setRootPath(str(self.project))
        root_index = self.model.index(str(self.project))
        self.view.setRootIndex(self.proxy.mapFromSource(root_index))
        self.view.setCurrentIndex(QModelIndex())

    def refresh(self) -> None:
        if self.project is None:
            return
        self.proxy._name_cache.clear()
        self.model.setRootPath(str(self.project))
        self.view.setRootIndex(self.proxy.mapFromSource(self.model.index(str(self.project))))
        self.proxy.invalidate()
        self.statusMessage.emit('文件树已刷新')

    def select_path(self, path: Path) -> None:
        if self.project is None:
            return
        source_index = self.model.index(str(path))
        if not source_index.isValid():
            return
        parent = source_index.parent()
        project_index = self.model.index(str(self.project))
        while parent.isValid() and parent != project_index:
            self.view.expand(self.proxy.mapFromSource(parent))
            parent = parent.parent()
        index = self.proxy.mapFromSource(source_index)
        self.view.setCurrentIndex(index)
        self.view.scrollTo(index)

    # ------------------------------------------------------------------ 新建
    def _selected_dir(self) -> Path:
        if self.project is None:
            raise RuntimeError('项目未打开')
        index = self.view.currentIndex()
        if index.isValid():
            source = self.proxy.mapToSource(index)
            path = Path(self.model.filePath(source))
            if path.is_dir():
                return path
            return path.parent
        return self.project

    def _new_file(self, directory: Path | None = None, suffixes: tuple[str, ...] | None = None) -> None:
        if self.project is None:
            return
        parent_dir = Path(directory) if directory else self._selected_dir()
        dialog = NewEntryDialog('file', parent_dir, self, suffixes=suffixes)
        if dialog.exec() != QDialog.DialogCode.Accepted or dialog.result_path is None:
            return
        target = dialog.result_path
        if not self._inside_project(target):
            QMessageBox.warning(self, '路径无效', '只能在当前项目目录内创建文件。')
            return
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            write_text(target, new_file_template(target))
        except OSError as exc:
            QMessageBox.critical(self, '创建失败', f'无法创建文件：\n{exc}')
            return
        self._after_create(target)

    def _new_folder(self, directory: Path | None = None) -> None:
        if self.project is None:
            return
        parent_dir = Path(directory) if directory else self._selected_dir()
        dialog = NewEntryDialog('directory', parent_dir, self)
        if dialog.exec() != QDialog.DialogCode.Accepted or dialog.result_path is None:
            return
        target = dialog.result_path
        if not self._inside_project(target):
            QMessageBox.warning(self, '路径无效', '只能在当前项目目录内创建目录。')
            return
        try:
            target.mkdir(parents=False, exist_ok=False)
        except OSError as exc:
            QMessageBox.critical(self, '创建失败', f'无法创建目录：\n{exc}')
            return
        self._after_create(target)

    def _new_environment(self, directory: Path) -> None:
        if self.project is None:
            return
        dialog = NewEnvironmentDialog(self.project, directory, self)
        if dialog.exec() != QDialog.DialogCode.Accepted or dialog.result_path is None:
            return
        target = dialog.result_path
        if not self._inside_project(target):
            QMessageBox.warning(self, '路径无效', '只能在当前项目目录内创建环境。')
            return
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            write_json(target, dialog.payload)
        except OSError as exc:
            QMessageBox.critical(self, '创建失败', f'无法创建环境：\n{exc}')
            return
        self._after_create(target)

    def _new_plan(self, directory: Path) -> None:
        if self.project is None:
            return
        dialog = NewPlanDialog(self.project, directory, self)
        if dialog.exec() != QDialog.DialogCode.Accepted or dialog.result_path is None:
            return
        target = dialog.result_path
        if not self._inside_project(target):
            QMessageBox.warning(self, '路径无效', '只能在当前项目目录内创建测试计划。')
            return
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            write_json(target, dialog.payload)
        except OSError as exc:
            QMessageBox.critical(self, '创建失败', f'无法创建测试计划：\n{exc}')
            return
        self._after_create(target)

    def _after_create(self, target: Path) -> None:
        self.refresh()
        self.select_path(target)
        self.structureChanged.emit()
        self.statusMessage.emit(f'已创建 {target.name}')

    def _inside_project(self, path: Path) -> bool:
        if self.project is None:
            return False
        try:
            path.resolve().relative_to(self.project)
            return True
        except ValueError:
            return False

    # ------------------------------------------------------------------ 右键
    def _context_menu(self, position) -> None:
        if self.project is None:
            return
        index = self.view.indexAt(position)
        path: Path | None = None
        is_dir = True
        if index.isValid():
            source = self.proxy.mapToSource(index)
            path = Path(self.model.filePath(source))
            is_dir = path.is_dir()
            self.view.setCurrentIndex(index)
        target_dir = path if is_dir and path else (path.parent if path else self.project)
        category = top_category(self.project, target_dir)
        category_root_path = (
            category_root(self.project, category) if category else None
        )

        menu = QMenu(self)
        can_create = path is None or is_dir
        if can_create and category == 'case_lib':
            menu.addAction(
                '新建 Markdown 文档',
                lambda: self._new_file(target_dir, suffixes=('.md',)),
            )
        elif can_create and category == 'cases':
            menu.addAction(
                '新建 DSL 用例',
                lambda: self._new_file(target_dir, suffixes=('.dsl',)),
            )
            menu.addAction(
                '新建 Markdown 文档',
                lambda: self._new_file(target_dir, suffixes=('.md',)),
            )
            menu.addAction('新建目录', lambda: self._new_folder(target_dir))
        elif can_create and category == 'config':
            menu.addAction('新增环境', lambda: self._new_environment(target_dir))
            menu.addAction('新建目录', lambda: self._new_folder(target_dir))
        elif can_create and category == 'task':
            menu.addAction('新增测试计划', lambda: self._new_plan(target_dir))
            menu.addAction('新建目录', lambda: self._new_folder(target_dir))
        elif category == 'report':
            menu.addAction('刷新报告', self.refresh)
            report_root = self.project / 'report'
            if (
                path is not None
                and path.is_dir()
                and path.parent == report_root
                and not is_ignored_name(path.name)
            ):
                menu.addAction(
                    '创建 Allure 报告',
                    lambda record=path: self.createReportRequested.emit(record),
                )
        else:
            menu.addAction('刷新', self.refresh)

        if path is not None:
            menu.addSeparator()
            if is_dir and category_root_path is not None and path == category_root_path:
                menu.addAction('在资源管理器中显示', lambda: self._reveal(path))
            else:
                menu.addAction('重命名', lambda: self._rename(path))
                menu.addAction('删除', lambda: self._delete(path))
                menu.addSeparator()
                menu.addAction('在资源管理器中显示', lambda: self._reveal(path))
        menu.exec(self.view.viewport().mapToGlobal(position))

    def _rename(self, path: Path) -> None:
        name, accepted = QInputDialog.getText(
            self, '重命名', f'新的名称（{path.name}）：', text=path.name
        )
        if not accepted:
            return
        error = validate_entry_name(name)
        if error:
            QMessageBox.warning(self, '名称无效', error)
            return
        target = path.with_name(name)
        if target.exists():
            QMessageBox.warning(self, '名称冲突', '同名文件或目录已存在。')
            return
        try:
            path.rename(target)
        except OSError as exc:
            QMessageBox.critical(self, '重命名失败', str(exc))
            return
        self.refresh()
        self.select_path(target)
        self.structureChanged.emit()
        self.statusMessage.emit(f'已重命名为 {target.name}')

    def _delete(self, path: Path) -> None:
        if not confirm_delete(self, path):
            return
        try:
            if path.is_dir():
                import shutil

                shutil.rmtree(path)
            else:
                path.unlink()
        except OSError as exc:
            QMessageBox.critical(self, '删除失败', str(exc))
            return
        self.refresh()
        self.pathDeleted.emit(path)
        self.structureChanged.emit()
        self.statusMessage.emit(f'已删除 {path.name}')

    def _reveal(self, path: Path) -> None:
        directory = path if path.is_dir() else path.parent
        if os.name == 'nt':
            os.startfile(str(directory))  # noqa: S606 - Windows 资源管理器
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(directory)))

    # ------------------------------------------------------------------ 选择
    def _current_changed(self, current: QModelIndex, _previous: QModelIndex) -> None:
        if not current.isValid():
            return
        source = self.proxy.mapToSource(current)
        path = Path(self.model.filePath(source))
        self.pathActivated.emit(path, path.is_dir())
