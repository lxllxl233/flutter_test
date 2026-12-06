"""DSL 用例的中间表示（IR）。

DSL 文本先由 ``parser`` 解析成这里的节点，再由 ``runtime`` 执行，
``compiler`` 负责把节点包装成 pytest 用例。
"""
from __future__ import annotations

import ast
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Meta:
    """基本信息：用例 id、名称、标签、作者。"""

    case_ids: list[str]
    name: str
    tags: list[str]
    author: str | None = None


@dataclass
class FixtureBinding:
    """前后置绑定：DSL 中的局部变量名 -> 已注册的夹具名。"""

    local_name: str
    fixture_name: str
    line: int


@dataclass
class Unit:
    """步骤里的一条指令：赋值语句或表达式（关键字调用、输出、断言）。

    ``target`` 不为空表示这是一条赋值，例如 ``a=关键字1(...)``；
    ``target`` 为空表示这是普通表达式，例如 ``输出("...")``。
    """

    expr: ast.Expression
    source: str
    line: int
    target: str | None = None


@dataclass
class Step:
    """一个步骤。"""

    description: str
    line: int
    units: list[Unit] = field(default_factory=list)


@dataclass
class CaseDef:
    """一条 DSL 用例。"""

    meta: Meta
    fixtures: list[FixtureBinding]
    steps: list[Step]
    path: Path
    line: int
