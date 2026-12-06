"""未打开项目时的欢迎页。"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QLabel, QPushButton, QVBoxLayout, QWidget


class WelcomeView(QWidget):
    chooseProjectRequested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 30, 40, 30)
        layout.addStretch(1)

        card = QFrame()
        card.setObjectName('Card')
        card.setMaximumWidth(640)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(34, 30, 34, 30)
        card_layout.setSpacing(10)

        icon = QLabel('F')
        icon.setObjectName('BrandIcon')
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon.setFixedSize(54, 54)
        card_layout.addWidget(icon, 0, Qt.AlignmentFlag.AlignLeft)

        title = QLabel('Flutter Test Studio')
        title.setObjectName('PageTitle')
        card_layout.addWidget(title)

        subtitle = QLabel(
            '选择项目目录开始工作。你可以在左侧按关键字/用例/环境/计划/报告浏览项目，'
            '在用例列表中勾选用例或选择计划后构建。'
        )
        subtitle.setObjectName('MutedLabel')
        subtitle.setWordWrap(True)
        card_layout.addWidget(subtitle)

        button = QPushButton('选择项目目录')
        button.setObjectName('PrimaryButton')
        button.clicked.connect(self.chooseProjectRequested)
        card_layout.addWidget(button, 0, Qt.AlignmentFlag.AlignLeft)

        tips = QLabel('提示：右键目录新建内容；勾选用例或选择测试计划后，右上角构建按钮才可用。')
        tips.setObjectName('MutedLabel')
        tips.setWordWrap(True)
        card_layout.addWidget(tips)

        layout.addWidget(card, 0, Qt.AlignmentFlag.AlignCenter)
        layout.addStretch(1)
