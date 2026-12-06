"""Material 3 风格主题。"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QApplication

ASSET_DIR = Path(__file__).resolve().parent.parent / 'assets'


def asset_url(name: str) -> str:
    return str(ASSET_DIR / name).replace('\\', '/')

# Material 3 调色板（浅色）
PRIMARY = '#6750A4'
ON_PRIMARY = '#FFFFFF'
PRIMARY_CONTAINER = '#EADDFF'
ON_PRIMARY_CONTAINER = '#21005D'
SECONDARY_CONTAINER = '#E8DEF8'
ON_SECONDARY_CONTAINER = '#1D192B'
SURFACE = '#FFFFFF'
SURFACE_CONTAINER = '#F3EDF7'
SURFACE_CONTAINER_HIGH = '#ECE6F0'
BACKGROUND = '#F7F2FA'
OUTLINE = '#CAC4D0'
OUTLINE_VARIANT = '#E7E0EC'
ON_SURFACE = '#1D1B20'
ON_SURFACE_VARIANT = '#49454F'
MUTED = '#79747E'
ERROR = '#B3261E'
ERROR_CONTAINER = '#F9DEDC'
SUCCESS = '#2E7D32'
SUCCESS_CONTAINER = '#D7F3D9'
WARNING = '#8A5A00'
WARNING_CONTAINER = '#FFE0A3'
CODE_GREEN = '#2E7D32'
CODE_ORANGE = '#B26A00'
CODE_BLUE = '#1565C0'

FONT_FAMILY = '"Microsoft YaHei UI", "Segoe UI", "PingFang SC", sans-serif'
MONO_FAMILY = '"Cascadia Mono", "Consolas", "JetBrains Mono", monospace'


def make_app_icon() -> QIcon:
    """用品牌色绘制一个简单的应用图标。"""
    pixmap = QPixmap(128, 128)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor(PRIMARY))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawRoundedRect(QRectF(4, 4, 120, 120), 30, 30)
    painter.setPen(QColor(ON_PRIMARY))
    font = QFont('Segoe UI')
    font.setPointSize(56)
    font.setWeight(QFont.Weight.Bold)
    painter.setFont(font)
    painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, 'F')
    painter.end()
    return QIcon(pixmap)


def apply_theme(app: QApplication) -> None:
    """应用 Fusion 基础样式 + Material 3 QSS。"""
    app.setStyle('Fusion')
    font = QFont('Microsoft YaHei UI')
    if not font.exactMatch():
        font = QFont('Segoe UI')
    font.setPointSize(10)
    app.setFont(font)
    app.setWindowIcon(make_app_icon())
    app.setStyleSheet(STYLESHEET)


STYLESHEET = f"""
* {{
    font-family: {FONT_FAMILY};
    font-size: 10pt;
    color: {ON_SURFACE};
}}
QMainWindow, QWidget#AppRoot {{
    background: {BACKGROUND};
}}
QDialog {{
    background: {BACKGROUND};
}}
QWidget#Card, QFrame#Card {{
    background: {SURFACE};
    border: 1px solid {OUTLINE_VARIANT};
    border-radius: 16px;
}}
QFrame#TopBar {{
    background: {SURFACE};
    border: none;
    border-bottom: 1px solid {OUTLINE_VARIANT};
}}
QFrame#LeftPanel {{
    background: {SURFACE};
    border: 1px solid {OUTLINE_VARIANT};
    border-radius: 16px;
}}
QFrame#BuildPanel {{
    background: {SURFACE};
    border: 1px solid {OUTLINE_VARIANT};
    border-radius: 16px;
}}
QFrame#HintBar {{
    background: {PRIMARY_CONTAINER};
    border: none;
    border-radius: 10px;
}}
QFrame#Divider {{
    background: {OUTLINE_VARIANT};
    max-height: 1px;
    border: none;
}}
QLabel {{
    background: transparent;
}}
QLabel#BrandIcon {{
    background: {PRIMARY};
    color: {ON_PRIMARY};
    border-radius: 12px;
    font-size: 17pt;
    font-weight: 800;
}}
QLabel#BrandTitle {{
    font-size: 14pt;
    font-weight: 700;
    color: {ON_SURFACE};
}}
QLabel#BrandSubtitle {{
    font-size: 8.5pt;
    color: {MUTED};
}}
QLabel#PageTitle {{
    font-size: 20pt;
    font-weight: 700;
    color: {ON_SURFACE};
}}
QLabel#SectionTitle {{
    font-size: 12pt;
    font-weight: 650;
    color: {ON_SURFACE};
}}
QLabel#MutedLabel {{
    color: {MUTED};
}}
QLabel#Breadcrumb {{
    color: {MUTED};
    font-size: 9pt;
}}
QLabel#Chip {{
    background: {SURFACE_CONTAINER};
    color: {ON_SURFACE_VARIANT};
    border-radius: 9px;
    padding: 2px 8px;
    font-size: 8.5pt;
}}
QLabel#CaseIdChip {{
    background: {PRIMARY_CONTAINER};
    color: {ON_PRIMARY_CONTAINER};
    border-radius: 9px;
    padding: 2px 9px;
    font-size: 8.5pt;
    font-weight: 650;
}}
QLabel#TagChip {{
    background: {SECONDARY_CONTAINER};
    color: {ON_SECONDARY_CONTAINER};
    border-radius: 8px;
    padding: 1px 7px;
    font-size: 8pt;
}}
QLabel#StatusChip {{
    background: {SURFACE_CONTAINER_HIGH};
    color: {ON_SURFACE_VARIANT};
    border-radius: 9px;
    padding: 3px 10px;
    font-size: 8.5pt;
    font-weight: 600;
}}
QPushButton {{
    background: {SURFACE_CONTAINER};
    border: 1px solid transparent;
    border-radius: 18px;
    padding: 7px 15px;
    color: {ON_SURFACE};
    min-height: 20px;
}}
QPushButton:hover {{
    background: {PRIMARY_CONTAINER};
}}
QPushButton:pressed {{
    background: #D0BCFF;
}}
QPushButton:disabled {{
    color: #B9B4BE;
    background: {SURFACE_CONTAINER};
}}
QPushButton#PrimaryButton {{
    background: {PRIMARY};
    color: {ON_PRIMARY};
    font-weight: 650;
    padding: 8px 20px;
    border-radius: 20px;
}}
QPushButton#PrimaryButton:hover {{
    background: #7A62B8;
}}
QPushButton#PrimaryButton:pressed {{
    background: #57408F;
}}
QPushButton#PrimaryButton:disabled {{
    background: #D5CBE9;
    color: #FFFFFF;
}}
QPushButton#TonalButton {{
    background: {SECONDARY_CONTAINER};
    color: {ON_SECONDARY_CONTAINER};
    font-weight: 600;
}}
QPushButton#TonalButton:hover {{
    background: #DCCBF5;
}}
QPushButton#TextButton {{
    background: transparent;
    color: {PRIMARY};
    padding: 5px 10px;
}}
QPushButton#TextButton:hover {{
    background: {PRIMARY_CONTAINER};
}}
QPushButton#IconButton {{
    background: transparent;
    border-radius: 16px;
    padding: 4px 8px;
    min-width: 24px;
}}
QPushButton#IconButton:hover {{
    background: {SURFACE_CONTAINER_HIGH};
}}
QPushButton#DangerButton {{
    background: {ERROR_CONTAINER};
    color: {ERROR};
}}
QComboBox {{
    background: {SURFACE_CONTAINER};
    border: 1px solid {OUTLINE_VARIANT};
    border-radius: 10px;
    padding: 6px 12px;
    min-height: 22px;
    color: {ON_SURFACE};
}}
QComboBox:hover {{
    border-color: {PRIMARY};
}}
QComboBox::drop-down {{
    border: none;
    width: 22px;
}}
QComboBox QAbstractItemView {{
    background: {SURFACE};
    border: 1px solid {OUTLINE_VARIANT};
    border-radius: 10px;
    selection-background-color: {PRIMARY_CONTAINER};
    selection-color: {ON_PRIMARY_CONTAINER};
    padding: 4px;
    outline: 0;
}}
QLineEdit {{
    background: {SURFACE_CONTAINER};
    border: 1px solid {OUTLINE_VARIANT};
    border-radius: 10px;
    padding: 7px 12px;
    selection-background-color: {PRIMARY_CONTAINER};
    selection-color: {ON_PRIMARY_CONTAINER};
}}
QLineEdit:focus {{
    border: 1.5px solid {PRIMARY};
}}
QTreeView {{
    background: transparent;
    border: none;
    outline: 0;
    show-decoration-selected: 1;
    selection-background-color: #D0BCFF;
    selection-color: {ON_PRIMARY_CONTAINER};
}}
QTreeView::item {{
    height: 32px;
    border-radius: 8px;
    padding-left: 3px;
    color: {ON_SURFACE};
}}
QTreeView::item:hover {{
    background: {SURFACE_CONTAINER};
}}
QTreeView::item:selected {{
    background: #D0BCFF;
    color: {ON_PRIMARY_CONTAINER};
    font-weight: 600;
}}
QTreeView::item:selected:!active {{
    background: #D0BCFF;
    color: {ON_PRIMARY_CONTAINER};
}}
QTreeView::branch {{
    background: transparent;
    width: 18px;
}}
QTreeView::branch:has-children:closed {{
    image: url("{asset_url('chevron-right.svg')}");
}}
QTreeView::branch:has-children:open {{
    image: url("{asset_url('chevron-down.svg')}");
}}
QTreeView::branch:!has-children {{
    image: none;
}}
QTableWidget {{
    background: {SURFACE};
    border: 1px solid {OUTLINE_VARIANT};
    border-radius: 12px;
    gridline-color: {OUTLINE_VARIANT};
    outline: 0;
    selection-background-color: #D0BCFF;
    selection-color: {ON_PRIMARY_CONTAINER};
    alternate-background-color: {SURFACE};
}}
QTableWidget::item {{
    padding: 7px 8px;
    border-bottom: 1px solid #F1EBF5;
    color: {ON_SURFACE};
}}
QTableWidget::item:hover {{
    background: transparent;
}}
QTableWidget::item:selected {{
    background: #D0BCFF;
    color: {ON_PRIMARY_CONTAINER};
}}
QTableWidget::item:selected:!active {{
    background: #D0BCFF;
    color: {ON_PRIMARY_CONTAINER};
}}
QHeaderView::section {{
    background: {SURFACE_CONTAINER};
    border: none;
    border-bottom: 1px solid {OUTLINE_VARIANT};
    color: {ON_SURFACE_VARIANT};
    padding: 7px 8px;
    font-size: 8.8pt;
    font-weight: 600;
}}
QTableCornerButton::section {{
    background: {SURFACE_CONTAINER};
    border: none;
}}
QCheckBox {{
    spacing: 7px;
    color: {ON_SURFACE_VARIANT};
}}
QCheckBox::indicator {{
    width: 16px;
    height: 16px;
    border: 1.5px solid {OUTLINE};
    border-radius: 4px;
    background: {SURFACE};
}}
QCheckBox::indicator:hover {{
    border-color: {PRIMARY};
}}
QCheckBox::indicator:checked {{
    background: {PRIMARY};
    border-color: {PRIMARY};
    image: url("{asset_url('check.svg')}");
}}
QCheckBox::indicator:disabled {{
    background: {SURFACE_CONTAINER};
    border-color: {OUTLINE_VARIANT};
}}
QTableWidget::indicator, QTableView::indicator {{
    width: 16px;
    height: 16px;
    border: 1.5px solid {OUTLINE};
    border-radius: 4px;
    background: {SURFACE};
}}
QTableWidget::indicator:hover, QTableView::indicator:hover {{
    border-color: {PRIMARY};
}}
QTableWidget::indicator:checked, QTableView::indicator:checked {{
    background: {PRIMARY};
    border-color: {PRIMARY};
    image: url("{asset_url('check.svg')}");
}}
QPlainTextEdit#Editor {{
    background: {SURFACE};
    border: none;
    selection-background-color: {PRIMARY_CONTAINER};
    selection-color: {ON_PRIMARY_CONTAINER};
    padding: 10px 8px;
}}
QPlainTextEdit#Console {{
    background: #17121F;
    color: #E6E0E9;
    border: none;
    border-radius: 12px;
    padding: 10px;
    font-family: {MONO_FAMILY};
    font-size: 9pt;
    selection-background-color: #4F378B;
    selection-color: #FFFFFF;
}}
QTextBrowser#MarkdownView {{
    background: {SURFACE};
    border: none;
    padding: 10px 8px;
}}
QScrollArea {{
    background: transparent;
    border: none;
}}
QScrollArea > QWidget > QWidget {{
    background: transparent;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 10px;
    margin: 2px;
}}
QScrollBar::handle:vertical {{
    background: #D5CBE9;
    border-radius: 4px;
    min-height: 28px;
}}
QScrollBar::handle:vertical:hover {{
    background: #B9A8D9;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0;
}}
QScrollBar:horizontal {{
    background: transparent;
    height: 10px;
    margin: 2px;
}}
QScrollBar::handle:horizontal {{
    background: #D5CBE9;
    border-radius: 4px;
    min-width: 28px;
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0;
}}
QSplitter::handle {{
    background: transparent;
}}
QSplitter::handle:hover {{
    background: {PRIMARY_CONTAINER};
}}
QStatusBar {{
    background: {BACKGROUND};
    color: {MUTED};
    border-top: 1px solid {OUTLINE_VARIANT};
    font-size: 8.5pt;
}}
QStatusBar::item {{
    border: none;
}}
QMenu {{
    background: {SURFACE};
    border: 1px solid {OUTLINE_VARIANT};
    border-radius: 12px;
    padding: 6px;
}}
QMenu::item {{
    padding: 7px 22px 7px 12px;
    border-radius: 8px;
}}
QMenu::item:selected {{
    background: {PRIMARY_CONTAINER};
    color: {ON_PRIMARY_CONTAINER};
}}
QMenu::separator {{
    height: 1px;
    background: {OUTLINE_VARIANT};
    margin: 5px 8px;
}}
QToolTip {{
    background: {ON_SURFACE};
    color: #FFFFFF;
    border: none;
    border-radius: 6px;
    padding: 5px 8px;
}}
QMessageBox {{
    background: {SURFACE};
}}
QListWidget {{
    background: {SURFACE};
    border: 1px solid {OUTLINE_VARIANT};
    border-radius: 12px;
    padding: 6px;
    outline: 0;
}}
QListWidget::item {{
    padding: 9px 10px;
    border-radius: 8px;
}}
QListWidget::item:selected {{
    background: {PRIMARY_CONTAINER};
    color: {ON_PRIMARY_CONTAINER};
}}
QFrame#CaseCard {{
    background: {SURFACE};
    border: 1px solid {OUTLINE_VARIANT};
    border-radius: 14px;
}}
QFrame#CaseCard:hover {{
    border-color: {PRIMARY};
    background: #FDFBFF;
}}
"""
