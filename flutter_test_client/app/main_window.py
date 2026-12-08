"""主窗口：顶栏 + 语义化资源树 + 管理列表 + 构建窗口。"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QSplitter,
    QStackedWidget,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from app.services.project import (
    CaseEntry,
    PlanEntry,
    ReportRecord,
    discover_envs,
    display_path,
    env_display_name,
    keyword_names,
    parse_case_file,
    plan_display_name,
    scan_reports,
    top_category,
)
from app.services.reports import AllureRunner
from app.widgets.admin_views import (
    CaseListView,
    EnvironmentListView,
    KeywordListView,
    OverviewView,
    PlanListView,
    ReportDetailView,
    ReportListView,
)
from app.widgets.build_panel import BuildPanel
from app.widgets.dialogs import ProjectPickerDialog, SettingsDialog
from app.widgets.file_view import FileView
from app.widgets.project_tree import ProjectTreePanel
from app.widgets.top_bar import TopBar
from app.widgets.welcome import WelcomeView


class MainWindow(QMainWindow):
    def __init__(self, project: Path) -> None:
        super().__init__()
        self.settings = QSettings('FlutterTest', 'Studio')
        self.project: Path | None = None
        self.current_env: str | None = None
        self._base_title = 'Flutter Test Studio'
        self._build_case_ids: list[str] = []
        self._build_task: Path | None = None
        self._build_label = '构建'
        self._allure_runner: AllureRunner | None = None
        self._report_target: Path | None = None

        self.setMinimumSize(1180, 760)
        self.resize(1500, 940)

        root = QWidget()
        root.setObjectName('AppRoot')
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.top_bar = TopBar()
        layout.addWidget(self.top_bar)

        self.vertical_splitter = QSplitter(Qt.Orientation.Vertical)
        self.vertical_splitter.setChildrenCollapsible(False)
        self.vertical_splitter.setHandleWidth(8)
        layout.addWidget(self.vertical_splitter, 1)

        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(14, 12, 14, 8)
        content_layout.setSpacing(0)
        self.content_splitter = QSplitter(Qt.Orientation.Horizontal)
        self.content_splitter.setChildrenCollapsible(False)
        self.content_splitter.setHandleWidth(10)
        content_layout.addWidget(self.content_splitter)

        self.tree = ProjectTreePanel()
        self.content_splitter.addWidget(self.tree)

        self.stack = QStackedWidget()
        self.welcome = WelcomeView()
        self.overview = OverviewView()
        self.case_view = CaseListView()
        self.keyword_view = KeywordListView()
        self.env_view = EnvironmentListView()
        self.plan_view = PlanListView()
        self.report_view = ReportListView()
        self.report_detail = ReportDetailView()
        self.file_view = FileView()
        for widget in (
            self.welcome,
            self.overview,
            self.case_view,
            self.keyword_view,
            self.env_view,
            self.plan_view,
            self.report_view,
            self.report_detail,
            self.file_view,
        ):
            self.stack.addWidget(widget)
        self.content_splitter.addWidget(self.stack)
        self.content_splitter.setSizes([310, 1160])

        self.build_panel = BuildPanel()
        self.vertical_splitter.addWidget(content)
        self.vertical_splitter.addWidget(self.build_panel)
        self.vertical_splitter.setSizes([680, 230])

        status = QStatusBar()
        self.setStatusBar(status)
        self.env_status = QLabel('环境：未配置')
        self.env_status.setObjectName('MutedLabel')
        self.case_status = QLabel('未打开项目')
        self.case_status.setObjectName('MutedLabel')
        status.addPermanentWidget(self.env_status)
        status.addPermanentWidget(self.case_status)
        status.showMessage('就绪')

        self._wire_signals()
        self._install_shortcuts()
        self._restore_state()
        self.load_project(project)

    # ------------------------------------------------------------------ 信号
    def _wire_signals(self) -> None:
        self.top_bar.settingsRequested.connect(self._open_settings)
        self.top_bar.buildRequested.connect(self._build)
        self.top_bar.stopRequested.connect(self.build_panel.stop)
        self.top_bar.envChanged.connect(self._on_env_changed)

        self.tree.pathActivated.connect(self._on_tree_path)
        self.tree.projectOverviewRequested.connect(self._show_overview)
        self.tree.pathDeleted.connect(self._on_path_deleted)
        self.tree.structureChanged.connect(self._on_structure_changed)
        self.tree.createReportRequested.connect(self._create_report)
        self.tree.statusMessage.connect(self._status)

        self.overview.categoryActivated.connect(self._open_category)
        self.overview.statusInfo.connect(self._on_view_status)

        self.case_view.selectionChanged.connect(self._on_case_selection)
        self.case_view.caseActivated.connect(self._open_case)
        self.case_view.statusInfo.connect(self._on_view_status)

        self.keyword_view.fileActivated.connect(self._open_file)
        self.keyword_view.statusInfo.connect(self._on_view_status)

        self.env_view.envActivated.connect(self._open_env)
        self.env_view.envSelected.connect(self._on_env_selected)
        self.env_view.statusInfo.connect(self._on_view_status)

        self.plan_view.planSelected.connect(self._on_plan_selected)
        self.plan_view.planActivated.connect(self._open_plan)
        self.plan_view.statusInfo.connect(self._on_view_status)

        self.report_view.reportActivated.connect(self._open_report)
        self.report_view.createRequested.connect(self._create_report)
        self.report_view.statusInfo.connect(self._on_view_status)

        self.report_detail.createRequested.connect(self._create_report)
        self.report_detail.statusInfo.connect(self._on_view_status)

        self.file_view.dirtyChanged.connect(self._on_dirty_changed)
        self.file_view.statusMessage.connect(self._status)
        self.file_view.localLinkRequested.connect(self._open_local_link)

        self.build_panel.runningChanged.connect(self._on_build_running)
        self.build_panel.statusMessage.connect(self._status)
        self.welcome.chooseProjectRequested.connect(self._choose_project)

    def _install_shortcuts(self) -> None:
        shortcuts = (
            ('Ctrl+O', self._open_settings),
            ('F5', self.tree.refresh),
            ('Ctrl+S', self.file_view.save),
            ('Ctrl+Shift+P', self.file_view.show_pytest_preview),
            ('F1', self._show_help),
        )
        for sequence, callback in shortcuts:
            action = QAction(self)
            action.setShortcut(QKeySequence(sequence))
            action.triggered.connect(callback)
            self.addAction(action)

    # ------------------------------------------------------------------ 项目
    def load_project(self, project: Path) -> bool:
        project = Path(project).expanduser()
        if not project.is_dir():
            QMessageBox.warning(self, '目录无效', f'项目目录不存在：\n{project}')
            return False
        if self.project is not None and project.resolve() == self.project:
            return True
        if not self.file_view.maybe_save():
            return False
        if self.build_panel.is_running:
            self.build_panel.stop()

        self.project = project.resolve()
        self._remember_project(self.project)
        self.tree.set_project(self.project)
        self.build_panel.set_project(self.project)
        self.file_view.set_project(self.project)
        self.file_view.reset()
        self.file_view.set_keywords(keyword_names(self.project))
        self.report_detail.set_project(self.project)
        self.top_bar.set_project(self.project)
        self._clear_build_context()
        self._base_title = f'{self.project.name} · Flutter Test Studio'
        self.setWindowTitle(self._base_title)
        self._refresh_envs()
        self._show_overview()
        self._status(f'已打开项目 {self.project}')
        self.case_status.setText(self.project.name)
        return True

    def _refresh_envs(self) -> None:
        if self.project is None:
            return
        envs = discover_envs(self.project)
        last_env = str(self.settings.value('last_env', '', str))
        self.top_bar.set_envs(envs, last_env)
        if not envs:
            self.current_env = None
            self.env_status.setText('环境：未配置')
        else:
            current = self.current_env or self.top_bar.current_env()
            if current:
                match = next((env for env in envs if env.stem == current), None)
                if match:
                    self.env_status.setText(f'环境：{match.name}')
            self.env_status.setToolTip('\n'.join(f'{env.name} · {env.path}' for env in envs))

    def _on_env_changed(self, stem: str) -> None:
        self.current_env = stem
        self.settings.setValue('last_env', stem)
        if self.project is not None:
            envs = discover_envs(self.project)
            match = next((env for env in envs if env.stem == stem), None)
            if match:
                self.env_status.setText(f'环境：{match.name}（{match.stem}）')
                self.env_status.setToolTip(str(match.path))
                self._status(f'环境切换为 {match.name}')

    def _on_env_selected(self, env) -> None:
        self.top_bar.select_env(env.stem)
        self._status(f'当前环境：{env.name}')

    def _open_settings(self) -> None:
        if self.project is None:
            self._choose_project()
            return
        dialog = SettingsDialog(self.project, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        if dialog.selected_path != self.project:
            self.load_project(dialog.selected_path)

    def _choose_project(self) -> None:
        dialog = ProjectPickerDialog(self._recent_projects(), self)
        if dialog.exec() == QDialog.DialogCode.Accepted and dialog.selected_path:
            self.load_project(Path(dialog.selected_path))

    def _recent_projects(self) -> list[str]:
        value = self.settings.value('recent_projects', [])
        if isinstance(value, str):
            return [value]
        return [str(item) for item in (value or [])]

    def _remember_project(self, project: Path) -> None:
        recent = self._recent_projects()
        path = str(project)
        recent = [item for item in recent if item != path]
        recent.insert(0, path)
        self.settings.setValue('recent_projects', recent[:8])
        self.settings.setValue('last_project', path)

    # ------------------------------------------------------------------ 导航
    def _show_overview(self) -> None:
        if self.project is None:
            self.stack.setCurrentWidget(self.welcome)
            return
        self.overview.set_project(self.project)
        self.stack.setCurrentWidget(self.overview)
        self._clear_build_context()
        self._status('项目总览')

    def _open_category(self, category: str) -> None:
        if self.project is None:
            return
        target = self.project / category
        if target.is_dir():
            self._show_directory(target)
            self.tree.blockSignals(True)
            self.tree.select_path(target)
            self.tree.blockSignals(False)
        else:
            self._status(f'{display_path(self.project, target)} 尚未创建')

    def _on_tree_path(self, path: Path, is_dir: bool) -> None:
        if is_dir:
            self._show_directory(path)
        else:
            self._open_path(path)

    def _show_directory(self, path: Path) -> None:
        if self.project is None:
            return
        target = path or self.project
        if not target.is_dir():
            target = target.parent
        category = top_category(self.project, target)
        if category == 'report' and target.parent == self.project / 'report':
            record = self._find_report(target)
            if record is not None:
                self._open_report(record)
                return
        if category == 'cases':
            self.case_view.set_project(self.project, target)
            self.stack.setCurrentWidget(self.case_view)
            self._status(f'已选择用例目录 {target.name}')
        elif category == 'case_lib':
            self.keyword_view.set_project(self.project, target)
            self.stack.setCurrentWidget(self.keyword_view)
            self._clear_build_context()
        elif category == 'config':
            self.env_view.set_project(self.project, target)
            self.stack.setCurrentWidget(self.env_view)
            self._clear_build_context()
        elif category == 'task':
            self.plan_view.set_project(self.project, target)
            self.stack.setCurrentWidget(self.plan_view)
            self._clear_build_context()
        elif category == 'report':
            self.report_view.set_project(self.project, target)
            self.stack.setCurrentWidget(self.report_view)
            self._clear_build_context()
        else:
            self._show_overview()

    def _open_path(self, path: Path) -> None:
        if not path.is_file():
            self._status(f'文件不存在：{path}')
            return
        category = top_category(self.project, path) if self.project else ''
        if category == 'config' and path.suffix.lower() == '.json':
            env_name = env_display_name(path)
            if not self.file_view.open_path(
                path, display_name=env_name, kind_label='环境配置'
            ):
                return
            self.stack.setCurrentWidget(self.file_view)
            self._sync_tree_selection(path)
            self._clear_build_context()
            for env in discover_envs(self.project):
                if env.path == path:
                    self.top_bar.select_env(env.stem)
                    break
            return
        if category == 'task' and path.suffix.lower() == '.json':
            plan_name = plan_display_name(path)
            if not self.file_view.open_path(
                path, display_name=plan_name, kind_label='测试计划'
            ):
                return
            self.stack.setCurrentWidget(self.file_view)
            self._sync_tree_selection(path)
            self._set_plan_context(path)
            return
        if category == 'report':
            record = self._find_report(path if path.is_dir() else path.parent)
            if record is not None:
                self._open_report(record)
                return
        if self.file_view.open_path(path):
            self.stack.setCurrentWidget(self.file_view)
            self._sync_tree_selection(path)
            if category == 'cases' and path.suffix.lower() == '.dsl':
                entries = parse_case_file(path)
                ids = [entry.case_id for entry in entries if entry.case_id]
                if ids:
                    label = (
                        '构建当前用例'
                        if len(ids) == 1
                        else f'构建当前用例({len(ids)}条)'
                    )
                    self._set_build_context(label, case_ids=ids)
                else:
                    self._clear_build_context()
            else:
                self._clear_build_context()

    def _open_file(self, path: Path, line: int = 0) -> None:
        if not path.is_file():
            self._status(f'文件不存在：{path}')
            return
        if not self.file_view.open_path(path, line):
            return
        self.stack.setCurrentWidget(self.file_view)
        self._sync_tree_selection(path)
        category = top_category(self.project, path) if self.project else ''
        if category == 'cases' and path.suffix.lower() == '.dsl':
            entries = parse_case_file(path)
            ids = [entry.case_id for entry in entries if entry.case_id]
            if ids:
                self._set_build_context('构建当前用例', case_ids=ids)
                return
        self._clear_build_context()

    def _open_case(self, path: Path, line: int) -> None:
        if not self.file_view.open_path(path, line):
            return
        self.stack.setCurrentWidget(self.file_view)
        self._sync_tree_selection(path)
        entries = parse_case_file(path)
        match = next(
            (entry for entry in entries if entry.line == line),
            entries[0] if entries else None,
        )
        if match is not None and match.case_id:
            self._set_build_context('构建当前用例', case_ids=[match.case_id])
        else:
            self._clear_build_context()

    def _open_env(self, path: Path) -> None:
        if self.project is None:
            return
        env_name = env_display_name(path)
        if not self.file_view.open_path(path, display_name=env_name, kind_label='环境配置'):
            return
        self.stack.setCurrentWidget(self.file_view)
        self._sync_tree_selection(path)
        self._clear_build_context()
        for env in discover_envs(self.project):
            if env.path == path:
                self.top_bar.select_env(env.stem)
                break

    def _open_plan(self, path: Path) -> None:
        plan_name = plan_display_name(path)
        if not self.file_view.open_path(path, display_name=plan_name, kind_label='测试计划'):
            return
        self.stack.setCurrentWidget(self.file_view)
        self._sync_tree_selection(path)
        self._set_plan_context(path)

    def _open_local_link(self, path: Path) -> None:
        if path.is_dir():
            self._show_directory(path)
        elif path.is_file():
            self._open_file(path)
        else:
            self._status(f'链接目标不存在：{path}')

    def _sync_tree_selection(self, path: Path) -> None:
        self.tree.blockSignals(True)
        self.tree.select_path(path)
        self.tree.blockSignals(False)

    def _on_path_deleted(self, path: Path) -> None:
        if self.project is None:
            return
        current = self.file_view.current_path
        if current is not None and (current == path or path in current.parents):
            self._show_directory(path.parent if path.parent.is_dir() else self.project)
        elif self.report_detail.record is not None and (
            self.report_detail.record.path == path
            or path in self.report_detail.record.path.parents
        ):
            self._show_directory(self.project / 'report')
        else:
            self._show_directory(path.parent if path.parent.is_dir() else self.project)

    def _on_structure_changed(self) -> None:
        self._refresh_envs()
        widget = self.stack.currentWidget()
        if widget is self.case_view:
            self.case_view.refresh()
        elif widget is self.keyword_view:
            self.keyword_view.refresh()
        elif widget is self.env_view:
            self.env_view.refresh()
        elif widget is self.plan_view:
            self.plan_view.refresh()
        elif widget is self.report_view:
            self.report_view.refresh()

    def _on_view_status(self, message: str) -> None:
        self.case_status.setText(message)
        self._status(message)

    def _on_dirty_changed(self, dirty: bool) -> None:
        prefix = '* ' if dirty else ''
        self.setWindowTitle(f'{prefix}{self._base_title}')

    def _show_help(self) -> None:
        if self.file_view.current_path is not None and self.file_view.current_path.suffix.lower() == '.dsl':
            self.file_view.show_help()
        else:
            self._status('打开 .dsl 文件后可查看 DSL 语法提示')

    # ------------------------------------------------------------------ 构建上下文
    def _clear_build_context(self) -> None:
        self._build_case_ids = []
        self._build_task = None
        self._build_label = '构建'
        self.top_bar.set_build_state('构建', False)

    def _set_build_context(
        self,
        label: str,
        case_ids: list[str] | None = None,
        task_path: Path | None = None,
    ) -> None:
        ids = [item for item in (case_ids or []) if item]
        if not ids and task_path is None:
            self._clear_build_context()
            return
        self._build_case_ids = ids
        self._build_task = task_path
        self._build_label = label
        self.top_bar.set_build_state(label, True)

    def _on_case_selection(self, selected: list, current: CaseEntry | None) -> None:
        if selected:
            ids = [case.case_id for case in selected if case.case_id]
            if ids:
                self._set_build_context(f'构建选中用例({len(ids)}条)', case_ids=ids)
                return
        if current is not None and current.case_id:
            self._set_build_context('构建当前用例', case_ids=[current.case_id])
        else:
            self._clear_build_context()

    def _on_plan_selected(self, plan: PlanEntry) -> None:
        self._set_plan_context(plan.file)

    def _set_plan_context(self, path: Path) -> None:
        self._set_build_context('构建测试计划', task_path=path)

    def _find_report(self, path: Path) -> ReportRecord | None:
        if self.project is None:
            return None
        for record in scan_reports(self.project):
            if record.path == path:
                return record
        return None

    def _open_report(self, record: ReportRecord) -> None:
        if self.project is not None:
            self.report_detail.set_project(self.project)
        self.report_detail.show_record(record)
        self.stack.setCurrentWidget(self.report_detail)
        self._clear_build_context()
        self.tree.blockSignals(True)
        self.tree.select_path(record.path)
        self.tree.blockSignals(False)

    def _create_report(self, record: ReportRecord) -> None:
        if self.project is None:
            return
        if not record.has_results:
            QMessageBox.information(
                self,
                '无法生成 Allure 报告',
                '这条构建记录没有 Allure 原始结果（*-result.json）。\n'
                '请选择包含 pytest 用例结果的构建记录。',
            )
            return
        if self._allure_runner is None:
            self._allure_runner = AllureRunner(self)
            self._allure_runner.completed.connect(self._on_report_finished)
        if self._allure_runner.busy:
            self._status('已有 Allure 报告任务正在运行')
            return
        self._status(f'正在生成 Allure 报告：{record.name}')
        self._report_target = record.path
        self.report_view.refresh()
        self._allure_runner.start(record.path)

    def _on_report_finished(self, success: bool, message: str) -> None:
        if self.project is None:
            return
        if success:
            self.report_view.refresh()
            updated = self._find_report(self._report_target) if self._report_target else None
            if updated is not None:
                self._open_report(updated)
            self._status(message)
            self.case_status.setText(message)
            return
        QMessageBox.warning(self, 'Allure 报告生成失败', message)
        self._status('Allure 报告生成失败')

    # ------------------------------------------------------------------ 构建
    def _build(self) -> None:
        if self.project is None:
            return
        if self._build_task is None and not self._build_case_ids:
            self._status('请先勾选用例、点选用例或选择测试计划')
            return
        sizes = self.vertical_splitter.sizes()
        if len(sizes) == 2 and sizes[1] < 180:
            self.vertical_splitter.setSizes([max(360, sizes[0] - 190), 230])
        self.build_panel.start_build(
            self.project,
            self.current_env,
            case_ids=self._build_case_ids,
            task_path=self._build_task,
            label=self._build_label,
        )

    def _on_build_running(self, running: bool) -> None:
        self.top_bar.set_running(running)
        if running:
            sizes = self.vertical_splitter.sizes()
            if len(sizes) == 2 and sizes[1] < 180:
                self.vertical_splitter.setSizes([max(360, sizes[0] - 190), 230])

    def _status(self, message: str) -> None:
        self.statusBar().showMessage(message, 5000)

    # ------------------------------------------------------------------ 窗口
    def _restore_state(self) -> None:
        geometry = self.settings.value('window_geometry')
        if geometry:
            self.restoreGeometry(geometry)
        content_state = self.settings.value('content_splitter')
        if content_state:
            self.content_splitter.restoreState(content_state)
        vertical_state = self.settings.value('vertical_splitter')
        if vertical_state:
            self.vertical_splitter.restoreState(vertical_state)

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt 接口
        if not self.file_view.maybe_save():
            event.ignore()
            return
        if self.build_panel.is_running:
            answer = QMessageBox.question(
                self,
                '构建仍在运行',
                '构建任务仍在运行，确定退出并停止构建吗？',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self.build_panel.stop()
        self.settings.setValue('window_geometry', self.saveGeometry())
        self.settings.setValue('content_splitter', self.content_splitter.saveState())
        self.settings.setValue('vertical_splitter', self.vertical_splitter.saveState())
        self.settings.setValue('last_project', str(self.project) if self.project else '')
        event.accept()
