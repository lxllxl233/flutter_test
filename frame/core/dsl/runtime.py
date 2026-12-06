"""DSL 运行时：执行一条用例，负责前后置、步骤、输出和断言。"""
from __future__ import annotations

import inspect
import sys
from contextlib import nullcontext
from typing import Any

from frame.core.dsl import registry
from frame.core.dsl.errors import DSLError
from frame.core.dsl.nodes import CaseDef, FixtureBinding, Step, Unit

# DSL 里的等待参数 -> 框架 retry 装饰器的参数
_WAIT_ARG_MAP = {
    '等待次数': 'r_retry_count',
    '等待间隔': 'r_wait_time',
    '等待条件': 'r_expr',
}


def _logger():
    from frame.core.frame_log import get_logger
    return get_logger()


def _format(template: Any, env: dict[str, Any], where: str) -> str:
    text = str(template)
    try:
        return text.format_map(env)
    except KeyError as exc:
        key = exc.args[0] if exc.args else ''
        raise DSLError(
            f'{where} 里的占位符「{key}」在上下文中不存在，'
            f'当前可用：{sorted(k for k in env if not k.startswith("__"))}'
        ) from exc
    except (ValueError, IndexError) as exc:
        raise DSLError(
            f'{where} 格式化失败：{exc}（如果只是普通花括号，请写成 {{{{ 或 }}}}）'
        ) from exc


def _keyword_proxy(spec: registry.KeywordSpec):
    def call(*args, **kwargs):
        wait_kwargs: dict[str, Any] = {}
        business: dict[str, Any] = {}
        for key, value in kwargs.items():
            if key in _WAIT_ARG_MAP:
                if not spec.is_retry:
                    raise DSLError(
                        f'关键字「{spec.name}」没有开启重试（is_retry=False），'
                        f'不支持「{key}」参数'
                    )
                wait_kwargs[_WAIT_ARG_MAP[key]] = value
                continue
            py_name = spec.params.get(key, key)
            if py_name in business:
                raise DSLError(
                    f'关键字「{spec.name}」参数重复：{key!r} 和另一个参数'
                    f'都映射到了形参 {py_name!r}'
                )
            business[py_name] = value
        try:
            # 缺省参数用原函数默认值；没有默认值又缺省时这里直接报错
            spec.signature.bind(*args, **business)
        except TypeError as exc:
            raise DSLError(
                f'关键字「{spec.name}」参数不合法：{exc}；'
                f'定义：{spec.name}{spec.signature}'
            ) from exc
        return spec.func(*args, **business, **wait_kwargs)

    return call


def _output(content, env: dict[str, Any]):
    text = _format(content, env, '输出')
    _logger().info(text)
    return text


def _assert(expr, 成功提示=None, 失败提示=None):
    from frame.utils.common_utils import AssertUtil

    AssertUtil.assert_equal(
        expr,
        成功提示 if 成功提示 else '断言成功',
        失败提示 if 失败提示 else '断言失败',
    )
    return True


def _build_env() -> dict[str, Any]:
    env: dict[str, Any] = {}
    for spec in registry.iter_keywords():
        env[spec.name] = _keyword_proxy(spec)
    # DSL 内置命令，优先级高于同名的自定义关键字
    env['输出'] = lambda content: _output(content, env)
    env['断言'] = lambda expr, 成功提示=None, 失败提示=None: _assert(
        expr, 成功提示, 失败提示
    )
    return env


def _setup_fixtures(
    case: CaseDef,
    env: dict[str, Any],
    teardowns: list[tuple[str, Any]],
    request: Any,
) -> None:
    for binding in case.fixtures:
        value, teardown = _resolve_fixture(binding, request, case)
        env[binding.local_name] = value
        if teardown is not None:
            teardowns.append((binding.fixture_name, teardown))


def _resolve_fixture(binding: FixtureBinding, request: Any, case: CaseDef):
    """pytest 运行时只认当前目录可见的 pytest 夹具（conftest 里的公共/特性前后置），
    这样特性夹具不会泄漏到别的特性；没有 request 时（手工执行）才用 DSL 注册表。
    """
    if request is not None:
        try:
            return request.getfixturevalue(binding.fixture_name), None
        except LookupError as exc:
            raise DSLError(
                f'未找到前后置「{binding.fixture_name}」：它不是当前目录可见的 pytest '
                f'fixture。公共前后置要写在 cases/conftest.py，特性前后置要写在 '
                f'cases/<特性目录>/conftest.py',
                path=str(case.path),
                line=binding.line,
            ) from exc

    spec = registry.get_fixture(binding.fixture_name)
    if spec is None:
        raise DSLError(
            f'未找到前后置「{binding.fixture_name}」，'
            f'已注册的前后置：{registry.fixture_names() or "（无）"}',
            path=str(case.path),
            line=binding.line,
        )

    fn = spec.func
    if inspect.isgeneratorfunction(fn):
        generator = fn()
        try:
            value = next(generator)
        except StopIteration as exc:
            raise DSLError(
                f'前后置「{binding.fixture_name}」是生成器但没有 yield 任何值',
                path=str(case.path),
                line=binding.line,
            ) from exc

        def teardown(generator=generator):
            try:
                next(generator)
            except StopIteration:
                pass
            finally:
                generator.close()

        return value, teardown
    return fn(), None


def _teardown_fixtures(teardowns: list[tuple[str, Any]], raise_errors: bool) -> None:
    first_error: Exception | None = None
    for name, teardown in reversed(teardowns):
        try:
            teardown()
        except Exception as exc:  # noqa: BLE001 - 后置失败要记录而不是中断其它后置
            if first_error is None:
                first_error = exc
            _report_teardown_error(name, exc)
    if first_error is not None and raise_errors:
        raise first_error


def _report_teardown_error(name: str, exc: Exception) -> None:
    _logger().error(f'前后置「{name}」的后置执行失败：{exc!r}')


def _step_context(description: str):
    try:
        from frame.core.frame_visualization import frame
    except KeyError:
        return nullcontext()
    return frame.step(description)


def _run_step(case: CaseDef, step: Step, env: dict[str, Any]) -> None:
    description = _format(step.description, env, '步骤描述')
    with _step_context(description):
        for unit in step.units:
            _run_unit(case, description, unit, env)


def _run_unit(case: CaseDef, description: str, unit: Unit, env: dict[str, Any]) -> None:
    code = compile(unit.expr, f'{case.path}:{unit.line}', 'eval')
    try:
        value = eval(code, env, env)
    except NameError as exc:
        available = ', '.join(sorted(k for k in env if not k.startswith('__'))) or '（无）'
        raise DSLError(
            f'步骤「{description}」执行 {unit.source!r} 时变量不存在：{exc}；'
            f'当前可用变量：{available}',
            path=str(case.path),
            line=unit.line,
        ) from exc
    if unit.target is not None:
        env[unit.target] = value


def run_case(case: CaseDef, request: Any = None) -> None:
    """执行一条 DSL 用例。

    :param case: 解析后的用例节点。
    :param request: pytest 的 request fixture（可选）；传了之后，
                    ``前后置`` 里还能引用 pytest 原生 fixture。
    """
    env = _build_env()
    teardowns: list[tuple[str, Any]] = []
    try:
        _setup_fixtures(case, env, teardowns, request)
        for step in case.steps:
            _run_step(case, step, env)
    finally:
        had_error = sys.exc_info()[0] is not None
        _teardown_fixtures(teardowns, raise_errors=not had_error)
