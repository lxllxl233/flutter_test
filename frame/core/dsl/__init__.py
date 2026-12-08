"""DSL 用例框架：把 .dsl 文本用例转换成 pytest 用例再运行。

对外主要暴露：

* ``frame_keyword``：关键字装饰器，写在 ``case_lib`` 下，映射名称与参数，
  默认 ``is_retry=True``，自动套用框架的重试装饰器；
* ``frame_fixure``：前后置装饰器，同时是 pytest fixture，写在
  ``cases/conftest.py``（公共）、``cases/<模块>/conftest.py``（模块）或
  更深层的子模块 conftest 里；``auto_use=True`` 时自动生效；
* ``parse_file`` / ``parse_text``：把 DSL 解析成用例节点；
* ``render_pytest_preview``：把用例节点渲染成等价的 pytest 写法（客户端「预览 pytest」用）；
* ``run_case``：执行一条解析后的用例；
* ``DSLError``：DSL 解析/执行错误。

这里的导出按需导入（PEP 562）：只做解析或预览时不会连带加载 pytest、
allure 等运行期依赖，桌面客户端可以直接复用同一套解析器和转译器。
"""
from __future__ import annotations

import importlib
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:  # 只给类型检查/IDE 看，运行期按需导入
    from frame.core.dsl.errors import DSLError
    from frame.core.dsl.registry import FixtureSpec, KeywordSpec
    from frame.core.dsl.runtime import run_case

__all__ = [
    'DSLError',
    'FixtureSpec',
    'KeywordSpec',
    'fixture_names',
    'frame_fixure',
    'frame_keyword',
    'keyword_names',
    'parse_file',
    'parse_text',
    'render_pytest_preview',
    'run_case',
]

_EXPORTS = {
    'DSLError': 'frame.core.dsl.errors',
    'FixtureSpec': 'frame.core.dsl.registry',
    'KeywordSpec': 'frame.core.dsl.registry',
    'fixture_names': 'frame.core.dsl.registry',
    'frame_fixure': 'frame.core.dsl.registry',
    'frame_keyword': 'frame.core.dsl.registry',
    'keyword_names': 'frame.core.dsl.registry',
    'parse_file': 'frame.core.dsl.parser',
    'parse_text': 'frame.core.dsl.parser',
    'render_pytest_preview': 'frame.core.dsl.preview',
    'run_case': 'frame.core.dsl.runtime',
}


def __getattr__(name: str) -> Any:
    module_name = _EXPORTS.get(name)
    if module_name is None:
        raise AttributeError(f'module {__name__!r} has no attribute {name!r}')
    value = getattr(importlib.import_module(module_name), name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted(__all__)
