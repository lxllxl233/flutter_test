"""DSL 解析/执行异常。"""
from __future__ import annotations


class DSLError(Exception):
    """DSL 错误：带文件、行号、列号，方便定位到 DSL 源码。"""

    def __init__(self, message: str, *, path: str | None = None,
                 line: int | None = None, col: int | None = None) -> None:
        self.message = message
        self.path = path
        self.line = line
        self.col = col
        super().__init__(self.render())

    def render(self) -> str:
        location = ''
        if self.path is not None:
            location = str(self.path)
            if self.line is not None:
                location += f':{self.line}'
                if self.col is not None:
                    location += f':{self.col}'
            location += ': '
        return f'{location}{self.message}'
