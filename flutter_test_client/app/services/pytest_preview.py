"""把编辑器里的 DSL 转译成 pytest 预览代码。

解析和渲染复用框架里的同一套实现（``frame.core.dsl``），避免客户端再写一份
DSL 语法；只导入解析器和转译器，不会连带加载 pytest / allure 等运行期依赖。
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

from app.services.project import scan_keywords

_FRAMEWORK_MARKER = Path('frame') / 'core' / 'dsl' / 'preview.py'


class PreviewError(RuntimeError):
    """转译失败：DSL 语法错误，或者找不到框架解析器。"""


@dataclass(frozen=True)
class PreviewResult:
    """一次预览的结果。"""

    code: str
    case_count: int
    source_name: str


def framework_root(project: Path | None) -> Path | None:
    """找到 ``frame`` 包所在的仓库根目录。"""
    if project is None:
        return None
    for candidate in (project, project.parent):
        if (candidate / _FRAMEWORK_MARKER).is_file():
            return candidate
    return None


def keyword_module_map(project: Path) -> dict[str, str]:
    """关键字名 -> 模块路径，用来在预览里生成 import 行。"""
    if not project.name.isidentifier():
        return {}
    modules: dict[str, str] = {}
    for entry in scan_keywords(project):
        if entry.builtin or entry.file is None:
            continue
        try:
            relative = entry.file.relative_to(project)
        except ValueError:
            continue
        parts = (project.name, *relative.with_suffix('').parts)
        modules.setdefault(entry.name, '.'.join(parts))
    return modules


def build_preview(project: Path, path: Path | None, text: str) -> PreviewResult:
    """解析 DSL 文本并返回 pytest 预览代码。

    :param project: 当前打开的项目目录。
    :param path: 当前文件，可为空（例如还没保存的新文件）。
    :param text: 编辑器里的内容，含未保存的修改。
    """
    root = framework_root(project)
    if root is None:
        raise PreviewError('没有找到 frame 框架目录，无法解析 DSL。')
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    try:
        from frame.core.dsl.errors import DSLError
        from frame.core.dsl.parser import parse_text
        from frame.core.dsl.preview import render_pytest_preview
    except ImportError as exc:  # 框架依赖缺失时给出可操作的提示
        raise PreviewError(
            f'无法导入框架解析器：{exc}。请用装了框架依赖的 Python 启动客户端，'
            '例如仓库根目录的 .venv。'
        ) from exc

    source_name = _source_name(root, path)
    try:
        cases = parse_text(text, path=source_name)
    except DSLError as exc:
        raise PreviewError(str(exc)) from exc
    if not cases:
        raise PreviewError('当前文件里没有可转译的 DSL 用例。')
    code = render_pytest_preview(
        cases,
        source_name=source_name,
        keyword_modules=keyword_module_map(project),
    )
    return PreviewResult(code=code, case_count=len(cases), source_name=source_name)


def _source_name(root: Path, path: Path | None) -> str:
    if path is None:
        return '当前编辑内容'
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except (OSError, ValueError):
        return path.name
