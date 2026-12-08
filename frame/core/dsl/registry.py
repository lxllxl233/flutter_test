"""关键字 / 前后置（夹具）注册表与装饰器。

关键字：写在 ``case_lib`` 目录下，仍然是普通 Python 函数，只是加
``@frame_keyword()`` 把函数名（或 name 指定的中文名）和参数映射给 DSL：

    @frame_keyword(name='点击', params={'定位': 'locator', '超时': 'timeout'})
    def click(locator, timeout=10):
        ...

* DSL 里 ``点击(定位=..., 超时=...)`` 会被映射成 ``click(locator=..., timeout=...)``；
* 没传的参数按原函数默认值处理；
* 原函数里没有默认值的参数如果 DSL 没传，会在调用前直接报错；
* 关键字默认 ``is_retry=True``，自动套框架的 retry 装饰器，
  因此 DSL 里可以用 等待次数/等待间隔/等待条件。

前后置：装饰器是 ``@frame_fixure``，它同时是一个 pytest fixture，
放在 ``cases/conftest.py``（公共）或 ``cases/<特性>/conftest.py``（特性）里，
pytest 会按目录层级注入；DSL 里按 name 指定的名字引用。

    @frame_fixure(name='登录')
    def login():
        token = do_login()
        yield token
        do_logout(token)
"""
from __future__ import annotations

import inspect
from dataclasses import dataclass
from typing import Any, Callable, Iterator

import pytest

from frame.core.frame_visualization import step_logged_fixture
from frame.utils.common_utils import retry


@dataclass(frozen=True)
class KeywordSpec:
    """已注册的关键字。"""

    name: str
    func: Callable[..., Any]
    source: Callable[..., Any]
    is_retry: bool
    params: dict[str, str]
    signature: inspect.Signature


@dataclass(frozen=True)
class FixtureSpec:
    """已注册的前后置（夹具）。"""

    name: str
    func: Callable[..., Any]


_KEYWORDS: dict[str, KeywordSpec] = {}
_FIXTURES: dict[str, FixtureSpec] = {}


def frame_keyword(func=None, *, name: str | None = None,
                  params: dict[str, str] | None = None,
                  is_retry: bool = True):
    """关键字装饰器。

    支持三种写法::

        @frame_keyword
        @frame_keyword(name='点击', params={'定位': 'locator'})
        @frame_keyword('点击')

    :param func: 直接装饰时传入的函数。
    :param name: DSL 里使用的名称，默认用函数名。
    :param params: DSL 参数名 -> Python 形参名 的映射；
                   没在映射里的参数按同名处理。
    :param is_retry: 是否套用框架的重试装饰器，默认开启。
    """
    if isinstance(func, str) and name is None:
        name, func = func, None

    def decorate(fn: Callable[..., Any]) -> Callable[..., Any]:
        if not callable(fn):
            raise TypeError('frame_keyword 只能用来装饰函数')
        signature = inspect.signature(fn)
        mapping = dict(params or {})
        for dsl_name, py_name in mapping.items():
            if not isinstance(dsl_name, str) or not isinstance(py_name, str):
                raise TypeError('frame_keyword 的 params 键和值都必须是字符串')
            if py_name not in signature.parameters:
                raise TypeError(
                    f'frame_keyword 的参数映射指向了不存在的形参：'
                    f'{dsl_name!r} -> {py_name!r}'
                )
        runnable = retry(fn) if is_retry else fn
        reg_name = name or fn.__name__
        spec = KeywordSpec(
            name=reg_name,
            func=runnable,
            source=fn,
            is_retry=is_retry,
            params=mapping,
            signature=signature,
        )
        _KEYWORDS[reg_name] = spec
        setattr(runnable, '__dsl_keyword__', spec)
        return runnable

    if func is not None:
        return decorate(func)
    return decorate


def frame_fixure(func=None, *, name: str | None = None,
                 scope: str = 'function', auto_use: bool = False):
    """前后置（夹具）装饰器，产出一个 pytest fixture。

    支持两种写法::

        @frame_fixure(name='登录')
        @frame_fixure('登录')

    夹具函数如果是生成器（含 yield），yield 之前是前置、yield 之后是后置；
    否则函数返回值直接作为前置结果。

    :param name: DSL / pytest 里使用的名称，默认用函数名（支持中文）。
    :param scope: pytest fixture 作用域，默认 function。
    :param auto_use: 是否自动生效，默认 False；为 True 时用例不用在
                     ``前后置`` 里绑定也会自动执行（pytest autouse）。
    """
    if isinstance(func, str) and name is None:
        name, func = func, None

    def decorate(fn: Callable[..., Any]):
        if not callable(fn):
            raise TypeError('frame_fixure 只能用来装饰函数')
        reg_name = name or fn.__name__
        spec = FixtureSpec(name=reg_name, func=fn)
        _FIXTURES[reg_name] = spec
        setattr(fn, '__dsl_fixture__', spec)
        # 同时注册成 pytest fixture，conftest 里声明后按目录层级生效；
        # 套一层日志窗口，让前置/后置的 logger 输出跟着 Set up / Tear down 步骤进报告
        return pytest.fixture(
            scope=scope, name=reg_name, autouse=auto_use
        )(step_logged_fixture(fn, reg_name))

    if func is not None:
        return decorate(func)
    return decorate


def get_keyword(name: str) -> KeywordSpec | None:
    return _KEYWORDS.get(name)


def get_fixture(name: str) -> FixtureSpec | None:
    return _FIXTURES.get(name)


def iter_keywords() -> Iterator[KeywordSpec]:
    return iter(list(_KEYWORDS.values()))


def iter_fixtures() -> Iterator[FixtureSpec]:
    return iter(list(_FIXTURES.values()))


def keyword_names() -> list[str]:
    return sorted(_KEYWORDS)


def fixture_names() -> list[str]:
    return sorted(_FIXTURES)


def clear_registry() -> None:
    """清空注册表（主要给框架自身的单元测试用）。"""
    _KEYWORDS.clear()
    _FIXTURES.clear()
