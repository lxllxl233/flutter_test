"""测试上下文：持有当前用例独立的一套假后端数据。"""
from __future__ import annotations

from .backend import FakeBackend


class TestContext:
    """一条用例的执行上下文。"""

    def __init__(self) -> None:
        self.backend = FakeBackend()


_context: TestContext | None = None


def reset_context() -> TestContext:
    """为当前用例创建全新的上下文，保证用例之间的数据互不影响。"""
    global _context
    _context = TestContext()
    return _context


def get_context() -> TestContext:
    if _context is None:
        raise RuntimeError(
            '测试上下文还没有初始化，请检查 cases/conftest.py 里的「测试上下文」公共前后置'
        )
    return _context
