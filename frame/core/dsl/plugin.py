"""pytest 插件：把 .dsl 文件收集成 pytest 用例。

在根目录 conftest.py 里通过::

    pytest_plugins = ["frame.core.dsl.plugin"]

注册后，pytest 会自动收集 ``cases`` 下的 ``*.dsl`` 文件；每条 DSL 用例
生成一个 pytest 用例（带 case_info 标记），因此可以直接用 ``-m`` 过滤、
出 allure 报告、走框架现有的日志和钩子。
"""
from __future__ import annotations

import importlib
import sys
from pathlib import Path

import pytest

from frame.core.dsl.compiler import build_test_case
from frame.core.dsl.errors import DSLError
from frame.core.dsl.parser import parse_file

DSL_SUFFIX = '.dsl'

_LIBRARIES_LOADED = False


def pytest_configure(config):
    _load_libraries()


def pytest_collect_file(file_path, parent):
    if file_path.suffix.lower() != DSL_SUFFIX:
        return None
    return DSLFile.from_parent(parent, path=file_path)


def _load_libraries() -> None:
    """导入关键字/夹具库，让装饰器完成注册。"""
    global _LIBRARIES_LOADED
    if _LIBRARIES_LOADED:
        return
    _LIBRARIES_LOADED = True
    for module in _library_modules():
        try:
            importlib.import_module(module)
        except Exception as exc:  # noqa: BLE001 - 统一转成 pytest 的配置错误
            raise pytest.UsageError(
                f'加载 DSL 关键字/夹具库失败：{module}（{exc!r}）'
            ) from exc


def _library_modules() -> list[str]:
    """确定要导入的关键字/夹具库模块。

    优先读项目配置 ``DSL_LIB_MODULES``；没配置时递归导入
    ``<PROJECT_NAME>/case_lib`` 下的所有模块，支持按业务嵌套子目录。
    """
    try:
        from frame.core.frame_config import ConfigManager
    except Exception:  # noqa: BLE001 - 没有初始化配置时不影响普通 pytest 用例
        return []

    try:
        configured = ConfigManager.get('DSL_LIB_MODULES')
    except KeyError:
        configured = None
    if configured:
        return [str(module) for module in configured]

    try:
        project = ConfigManager.get('PROJECT_NAME')
        root = Path(ConfigManager.get('PROJECT_ROOT'))
    except KeyError:
        return []

    if str(root) not in sys.path:
        sys.path.insert(0, str(root))

    lib_dir = root / project / 'case_lib'
    if not lib_dir.is_dir():
        return []

    modules: list[str] = []
    for file in sorted(lib_dir.rglob('*.py')):
        relative = file.relative_to(lib_dir).with_suffix('')
        if any(part.startswith('_') for part in relative.parts):
            continue
        modules.append('.'.join((project, 'case_lib', *relative.parts)))
    return modules


class DSLFile(pytest.File):
    """一个 .dsl 文件，包含零到多条用例。"""

    def collect(self):
        try:
            cases = parse_file(self.path)
        except DSLError as exc:
            raise self.CollectError(str(exc)) from exc
        if not cases:
            raise self.CollectError(
                f'{self.path} 中没有找到用例，用例应以「用例.基本信息(...)」开头'
            )

        counters: dict[str, int] = {}
        for case in cases:
            function = build_test_case(case)
            base_name = function.__name__
            counters[base_name] = counters.get(base_name, 0) + 1
            node_name = (
                base_name
                if counters[base_name] == 1
                else f'{base_name}_{counters[base_name]}'
            )
            item = pytest.Function.from_parent(self, name=node_name, callobj=function)
            yield item
