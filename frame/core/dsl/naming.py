"""用例名 -> pytest 函数名：编译器和预览共用，保证两边命名一致。"""
from __future__ import annotations

import re


def case_name_suffix(name: str) -> str:
    """把用例名转成可以用作函数名后缀的片段。"""
    suffix = re.sub(r'\W', '_', name, flags=re.UNICODE).strip('_')
    if not suffix:
        return 'case'
    if suffix[0].isdigit():
        suffix = f'case_{suffix}'
    return suffix


def case_function_name(case_name: str) -> str:
    """用例名 -> pytest 用例函数名。"""
    return f'test_{case_name_suffix(case_name)}'
