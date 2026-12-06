"""DSL 用例框架：把 .dsl 文本用例转换成 pytest 用例再运行。

对外主要暴露：

* ``frame_keyword``：关键字装饰器，写在 ``case_lib`` 下，映射名称与参数，
  默认 ``is_retry=True``，自动套用框架的重试装饰器；
* ``frame_fixure``：前后置装饰器，同时是 pytest fixture，写在
  ``cases/conftest.py``（公共）、``cases/<模块>/conftest.py``（模块）或
  更深层的子模块 conftest 里；``auto_use=True`` 时自动生效；
* ``parse_file`` / ``parse_text``：把 DSL 解析成用例节点；
* ``run_case``：执行一条解析后的用例；
* ``DSLError``：DSL 解析/执行错误。
"""
from frame.core.dsl.errors import DSLError
from frame.core.dsl.parser import parse_file, parse_text
from frame.core.dsl.registry import (
    FixtureSpec,
    KeywordSpec,
    frame_fixure,
    frame_keyword,
    fixture_names,
    keyword_names,
)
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
    'run_case',
]
