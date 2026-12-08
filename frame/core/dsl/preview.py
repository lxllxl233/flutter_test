"""把 DSL 用例渲染成等价的 pytest 写法，供客户端「预览 pytest」使用。

这份渲染结果只用于对照阅读：真正执行时，DSL 由 :func:`runtime.run_case`
统一调度节点，不会执行这里生成的源码。因此渲染目标不是「可运行」，而是
「一眼能看懂 pytest 长什么样」：

* 用例信息 -> ``@frame_case(...)`` 装饰器；
* ``前后置`` -> pytest fixture 形参 + 局部变量绑定；
* ``步骤`` -> ``with allure.step("...")``；
* ``输出`` -> ``logger.info(...)``，``断言`` -> ``assert ...``。
"""
from __future__ import annotations

import ast
from typing import Iterable, Mapping, Sequence

from frame.core.dsl.naming import case_function_name
from frame.core.dsl.nodes import CaseDef, Step, Unit

_INDENT = '    '
_BODY_INDENT = _INDENT * 2
_OUTPUT = '输出'
_ASSERT = '断言'
_LINE_WIDTH = 88


def render_pytest_preview(
    cases: Sequence[CaseDef],
    *,
    source_name: str | None = None,
    keyword_modules: Mapping[str, str] | None = None,
) -> str:
    """把用例节点渲染成 pytest 源码文本。

    :param cases: ``parse_text`` / ``parse_file`` 解析出来的用例节点。
    :param source_name: 展示在文件头的来源名称，通常是 .dsl 的相对路径。
    :param keyword_modules: 关键字名 -> 模块路径；传了才能生成 import 行。
    """
    if not cases:
        return '"""这个文件里没有可转译的 DSL 用例。"""\n'

    source = source_name or str(cases[0].path)
    used_keywords = _used_keywords(cases)
    needs_logger = any(
        _is_builtin_call(unit, _OUTPUT) for case in cases for unit in _units(case)
    )
    keyword_imports, keyword_hint = _keyword_import_lines(
        used_keywords, keyword_modules
    )

    lines = [
        f'# 由「{source}」转译的 pytest 写法预览。',
        '# 说明：等价写法，便于对照阅读；实际执行仍由 frame.core.dsl.runtime 调度 DSL 节点。',
        '',
        'import allure',
        '',
    ]
    if needs_logger:
        lines.append('from frame.core.frame_log import get_logger')
    lines.append('from frame.utils.common_utils import frame_case')
    lines.extend(keyword_imports)
    if keyword_hint:
        lines.append(keyword_hint)
    if needs_logger:
        lines.append('')
        lines.append('logger = get_logger()')

    for case in cases:
        lines.append('')
        lines.append('')
        lines.extend(_render_case(case))

    return '\n'.join(lines).rstrip() + '\n'


# --------------------------------------------------------------------- 用例
def _render_case(case: CaseDef) -> list[str]:
    lines = _decorator_lines(case) + [_signature(case)]
    lines.append(f'{_INDENT}{_docstring(case)}')
    for binding in case.fixtures:
        if binding.local_name != binding.fixture_name:
            lines.append(f'{_INDENT}{binding.local_name} = {binding.fixture_name}')
    for step in case.steps:
        lines.append('')
        lines.extend(_render_step(step))
    return lines


def _decorator_lines(case: CaseDef) -> list[str]:
    meta = case.meta
    args = [
        f'case_id={list(meta.case_ids)!r}',
        f'case_name={meta.name!r}',
        f'case_tags={list(meta.tags)!r}',
    ]
    if meta.author:
        args.append(f'case_author={meta.author!r}')
    single = f'@frame_case({", ".join(args)})'
    if len(single) <= _LINE_WIDTH:
        return [single]
    return ['@frame_case('] + [f'{_INDENT}{arg},' for arg in args] + [')']


def _signature(case: CaseDef) -> str:
    params: list[str] = []
    for binding in case.fixtures:
        if binding.fixture_name not in params:
            params.append(binding.fixture_name)
    name = case_function_name(case.meta.name)
    single = f'def {name}({", ".join(params)}):'
    if len(single) <= _LINE_WIDTH:
        return single
    lines = [f'def {name}(']
    lines.extend(f'{_INDENT}{param},' for param in params)
    lines.append('):')
    return '\n'.join(lines)


def _docstring(case: CaseDef) -> str:
    text = f'DSL 用例：{case.meta.name}（{case.path.as_posix()}:{case.line}）'
    escaped = text.replace('\\', '\\\\').replace('"""', '\\"\\"\\"')
    return f'"""{escaped}"""'


# --------------------------------------------------------------------- 步骤
def _render_step(step: Step) -> list[str]:
    lines = [f'{_INDENT}with allure.step({_format_literal(step.description)}):']
    for unit in step.units:
        lines.extend(_render_unit(unit))
    return lines


def _render_unit(unit: Unit) -> list[str]:
    node = unit.expr.body
    if _is_builtin_call(unit, _OUTPUT):
        call = node
        rendered = f'logger.info({_output_argument(call)})'
        if unit.target:
            rendered = f'{unit.target} = {rendered}'
        return [f'{_BODY_INDENT}{rendered}']
    if _is_builtin_call(unit, _ASSERT):
        return [f'{_BODY_INDENT}assert {_assert_expression(node)}']
    expression = ast.unparse(node)
    if unit.target:
        expression = f'{unit.target} = {expression}'
    return [f'{_BODY_INDENT}{expression}']


def _output_argument(call: ast.Call) -> str:
    argument = call.args[0] if call.args else None
    if argument is None:
        for keyword in call.keywords:
            if keyword.arg == 'content':
                argument = keyword.value
                break
    if argument is None:
        return "''"
    if isinstance(argument, ast.Constant) and isinstance(argument.value, str):
        return _format_literal(argument.value)
    return ast.unparse(argument)


def _assert_expression(call: ast.Call) -> str:
    condition = ast.unparse(call.args[0]) if call.args else 'True'
    message = None
    for keyword in call.keywords:
        if keyword.arg == '失败提示':
            message = keyword.value
            break
    if message is None and len(call.args) > 2:
        message = call.args[2]
    if message is None:
        return condition
    if isinstance(message, ast.Constant) and isinstance(message.value, str):
        return f'{condition}, {message.value!r}'
    return f'{condition}, {ast.unparse(message)}'


# --------------------------------------------------------------------- 工具
def _format_literal(value: str) -> str:
    """DSL 的 ``{变量}`` 占位符渲染成 f-string，转不了就退回普通字符串。"""
    if '{' not in value and '}' not in value:
        return repr(value)
    candidate = 'f' + repr(value)
    try:
        ast.parse(candidate, mode='eval')
    except SyntaxError:
        return repr(value)
    return candidate


def _is_builtin_call(unit: Unit, name: str) -> bool:
    node = unit.expr.body
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == name
    )


def _units(case: CaseDef) -> Iterable[Unit]:
    for step in case.steps:
        yield from step.units


def _used_keywords(cases: Sequence[CaseDef]) -> set[str]:
    names: set[str] = set()
    for case in cases:
        for unit in _units(case):
            for node in ast.walk(unit.expr):
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Name)
                    and node.func.id not in {_OUTPUT, _ASSERT}
                ):
                    names.add(node.func.id)
    return names


def _keyword_import_lines(
    names: Iterable[str],
    modules: Mapping[str, str] | None,
) -> tuple[list[str], str | None]:
    names = sorted(names)
    if not names:
        return [], None
    if not modules:
        return [], _keyword_hint(names)

    grouped: dict[str, list[str]] = {}
    missing: list[str] = []
    for name in names:
        module = modules.get(name)
        if not module:
            missing.append(name)
            continue
        grouped.setdefault(module, []).append(name)

    lines = [
        f'from {module} import {", ".join(sorted(grouped[module]))}'
        for module in sorted(grouped)
    ]
    if missing:
        return lines, _keyword_hint(missing)
    return lines, None


def _keyword_hint(names: Iterable[str]) -> str:
    joined = '、'.join(sorted(names))
    return f'# 找不到归属模块的关键字：{joined}（运行时由 case_lib 自动加载）'
