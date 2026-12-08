"""Flutter Test Studio 桌面客户端入口。

运行：
    cd flutter_test_client
    pip install -r requirements.txt
    python main.py
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication

from app.client_log import configure_logging
from app.main_window import MainWindow
from app.theme import apply_theme
from app.widgets.dialogs import ProjectPickerDialog


def _suggested_projects() -> list[str]:
    candidates = [
        Path.cwd() / 'simple_project',
        Path.cwd().parent / 'simple_project',
    ]
    return [str(path.resolve()) for path in candidates if path.is_dir()]


def _recent_projects(settings: QSettings) -> list[str]:
    value = settings.value('recent_projects', [])
    if isinstance(value, str):
        recent = [value]
    else:
        recent = [str(item) for item in (value or [])]
    for candidate in _suggested_projects():
        if candidate not in recent:
            recent.append(candidate)
    return [item for item in recent if Path(item).is_dir()]


def main() -> int:
    configure_logging()
    parser = argparse.ArgumentParser(description='Flutter Test Studio')
    parser.add_argument(
        '--project',
        help='直接打开项目目录；不传时启动项目选择窗口',
    )
    args, qt_args = parser.parse_known_args()

    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv[:1] + qt_args)
    app.setApplicationName('Flutter Test Studio')
    app.setOrganizationName('FlutterTest')
    app.setApplicationDisplayName('Flutter Test Studio')
    apply_theme(app)

    settings = QSettings('FlutterTest', 'Studio')
    project: Path | None = None
    if args.project:
        candidate = Path(args.project).expanduser()
        if candidate.is_dir():
            project = candidate.resolve()
    else:
        dialog = ProjectPickerDialog(_recent_projects(settings))
        if dialog.exec() != ProjectPickerDialog.DialogCode.Accepted:
            return 0
        if dialog.selected_path:
            project = Path(dialog.selected_path)

    if project is None:
        dialog = ProjectPickerDialog(_recent_projects(settings))
        if dialog.exec() != ProjectPickerDialog.DialogCode.Accepted or not dialog.selected_path:
            return 0
        project = Path(dialog.selected_path)

    window = MainWindow(project)
    window.show()
    return app.exec()


if __name__ == '__main__':
    raise SystemExit(main())
