"""把 DSL 用例编译成 pytest 用例。

每条 DSL 用例编译成一个普通可调用对象，由 ``plugin`` 包装成
``pytest.Function``；标记（case_info、allure、用例标签）沿用框架
现有的 ``frame_case`` 装饰器，因此 ``-m`` 过滤、报告、日志都和
普通 pytest 用例一致。
"""
from __future__ import annotations

import re

from frame.core.dsl.nodes import CaseDef
from frame.core.dsl.runtime import run_case
from frame.utils.common_utils import frame_case


def _case_name_suffix(name: str) -> str:
    suffix = re.sub(r'\W', '_', name, flags=re.UNICODE).strip('_')
    if not suffix:
        return 'case'
    if suffix[0].isdigit():
        suffix = f'case_{suffix}'
    return suffix


def build_test_case(case: CaseDef):
    """生成一个 pytest 可收集的测试函数（带 case_info / allure 标记）。"""

    def _run(request):
        run_case(case, request=request)

    _run.__name__ = f'test_{_case_name_suffix(case.meta.name)}'
    _run.__qualname__ = _run.__name__
    _run.__doc__ = f'DSL 用例：{case.meta.name}（{case.path}:{case.line}）'

    return frame_case(
        case_id=case.meta.case_ids,
        case_name=case.meta.name,
        case_tags=case.meta.tags,
        case_author=case.meta.author,
    )(_run)
