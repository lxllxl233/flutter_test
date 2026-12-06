"""顶部栏：品牌、设置、环境切换、构建。"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.services.project import EnvInfo


class TopBar(QFrame):
    settingsRequested = Signal()
    buildRequested = Signal()
    stopRequested = Signal()
    envChanged = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName('TopBar')
        self.setFixedHeight(68)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(22, 10, 22, 10)
        layout.setSpacing(12)

        self.brand_icon = QLabel('F')
        self.brand_icon.setObjectName('BrandIcon')
        self.brand_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.brand_icon.setFixedSize(40, 40)
        layout.addWidget(self.brand_icon)

        brand_text = QVBoxLayout()
        brand_text.setSpacing(1)
        self.brand_title = QLabel('Flutter Test Studio')
        self.brand_title.setObjectName('BrandTitle')
        self.project_label = QLabel('未打开项目')
        self.project_label.setObjectName('BrandSubtitle')
        self.project_label.setMaximumWidth(360)
        brand_text.addWidget(self.brand_title)
        brand_text.addWidget(self.project_label)
        layout.addLayout(brand_text)

        layout.addStretch(1)

        self.settings_button = QPushButton('设置')
        self.settings_button.setObjectName('TextButton')
        self.settings_button.setToolTip('项目设置与切换项目')
        self.settings_button.clicked.connect(self.settingsRequested)
        layout.addWidget(self.settings_button)

        divider = QFrame()
        divider.setObjectName('Divider')
        divider.setFixedSize(1, 26)
        layout.addWidget(divider)

        env_label = QLabel('环境')
        env_label.setObjectName('MutedLabel')
        layout.addWidget(env_label)

        self.env_combo = QComboBox()
        self.env_combo.setMinimumWidth(190)
        self.env_combo.setToolTip('对应项目 config 目录下的 json，显示 env_name')
        self.env_combo.currentIndexChanged.connect(self._on_env_index_changed)
        layout.addWidget(self.env_combo)

        self.stop_button = QPushButton('停止')
        self.stop_button.setObjectName('DangerButton')
        self.stop_button.setVisible(False)
        self.stop_button.clicked.connect(self.stopRequested)
        layout.addWidget(self.stop_button)

        self.build_button = QPushButton('▶  构建')
        self.build_button.setObjectName('PrimaryButton')
        self.build_button.setToolTip('先选择具体用例或测试计划，再执行构建')
        self.build_button.setEnabled(False)
        self.build_button.clicked.connect(self.buildRequested)
        layout.addWidget(self.build_button)

        self._updating = False
        self._running = False
        self._build_label = '构建'
        self._build_enabled = False

    def set_project(self, project: Path | None) -> None:
        if project is None:
            self.project_label.setText('未打开项目')
            self.project_label.setToolTip('')
            self.set_build_state('构建', False)
            return
        self.project_label.setText(project.name)
        self.project_label.setToolTip(str(project))
        self.set_build_state('构建', False)

    def set_envs(self, envs: list[EnvInfo], current_stem: str | None = None) -> None:
        self._updating = True
        self.env_combo.clear()
        if not envs:
            self.env_combo.addItem('未发现环境配置', None)
            self.env_combo.setEnabled(False)
        else:
            self.env_combo.setEnabled(True)
            for env in envs:
                self.env_combo.addItem(env.name, env.stem)
            index = 0
            if current_stem:
                found = self.env_combo.findData(current_stem)
                if found >= 0:
                    index = found
            self.env_combo.setCurrentIndex(index)
        self._updating = False
        if envs:
            self.envChanged.emit(str(self.env_combo.currentData()))

    def current_env(self) -> str | None:
        data = self.env_combo.currentData()
        return str(data) if data else None

    def select_env(self, stem: str) -> None:
        found = self.env_combo.findData(stem)
        if found >= 0 and found != self.env_combo.currentIndex():
            self.env_combo.setCurrentIndex(found)

    def set_build_state(
        self,
        label: str,
        enabled: bool,
        tooltip: str = '',
    ) -> None:
        self._build_label = label or '构建'
        self._build_enabled = bool(enabled)
        if tooltip:
            self._build_tooltip = tooltip
        else:
            self._build_tooltip = (
                '运行已选中的用例或测试计划，并在下方查看实时输出'
                if enabled else '请先在右侧勾选用例、点选用例或选择测试计划'
            )
        self._apply_build_state()

    def set_running(self, running: bool) -> None:
        self._running = running
        self._apply_build_state()
        self.stop_button.setVisible(running)

    def _apply_build_state(self) -> None:
        self.build_button.setVisible(not self._running)
        self.build_button.setText(f'▶  {self._build_label}')
        self.build_button.setEnabled(self._build_enabled and not self._running)
        self.build_button.setToolTip(self._build_tooltip)

    def _on_env_index_changed(self, _index: int) -> None:
        if self._updating:
            return
        data = self.env_combo.currentData()
        if data:
            self.envChanged.emit(str(data))
