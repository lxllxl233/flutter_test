"""DSL 解析器：把 .dsl 文本解析成 nodes 里的用例节点。

语法示例::

    用例.基本信息(
        用例id=["TC001"],
        用例名称="用例 1",
        用例标签=["TC001", "标签1"],
        用例作者="lxl",
    ).前后置(
        凭据=用户凭据,
    ).步骤(
        "步骤1的描述",
        token=登录(用户名=凭据["username"], 密码=凭据["password"]),
        输出("输出内容: {token}"),
        断言(token.startswith("token-"), 成功提示="成功", 失败提示="失败"),
    )

为了方便手写，解析器做了这些兼容：

* 参数之间可以用逗号、换行分隔，逗号也可以省略（跨行时）；
* 中文全角标点（，（）【】：“”等）会自动转成半角；
* 支持 ``#`` 行注释；
* 段落名支持中英文别名：基本信息/base_info、前后置/fixture/fixure、步骤/step；
* 字段名支持中英文别名：用例id/case_id、用例名称/case_name 等。
"""
from __future__ import annotations

import ast
from dataclasses import dataclass
from pathlib import Path

from frame.core.dsl.errors import DSLError
from frame.core.dsl.nodes import CaseDef, FixtureBinding, Meta, Step, Unit

_SECTION_ALIASES = {
    '基本信息': 'meta',
    'base_info': 'meta',
    'basics': 'meta',
    '前后置': 'fixtures',
    'fixture': 'fixtures',
    'fixure': 'fixtures',
    'fixtures': 'fixtures',
    '步骤': 'step',
    'step': 'step',
    'steps': 'step',
}

_META_ALIASES = {
    '用例id': 'case_ids',
    '用例ID': 'case_ids',
    'case_id': 'case_ids',
    'case_ids': 'case_ids',
    'id': 'case_ids',
    '用例名称': 'case_name',
    'case_name': 'case_name',
    '名称': 'case_name',
    '用例标签': 'case_tags',
    'case_tags': 'case_tags',
    '标签': 'case_tags',
    '用例作者': 'case_author',
    'case_author': 'case_author',
    '作者': 'case_author',
}

_DESCRIPTION_KEYS = {'描述', 'description'}

_FULLWIDTH_MAP = {
    '，': ',', '（': '(', '）': ')', '【': '[', '】': ']',
    '：': ':', '＝': '=', '；': ';', '　': ' ',
    '“': '"', '”': '"', '‘': "'", '’': "'",
}

_OPEN_BRACKETS = '([{'
_CLOSE_BRACKETS = ')]}'


@dataclass
class _Entry:
    """一个「字段名=值」或裸表达式参数。"""

    key: str | None
    source: str
    line: int


def normalize_source(text: str) -> str:
    """把全角标点转成半角，字符串内部保持原样。"""
    text = text.lstrip('\ufeff')
    out: list[str] = []
    quote: str | None = None
    index = 0
    while index < len(text):
        char = text[index]
        if quote is not None:
            if char == '\\' and index + 1 < len(text):
                out.append(char)
                out.append(text[index + 1])
                index += 2
                continue
            if char == quote:
                quote = None
                out.append(char)
            elif char == '”' and quote == '"':
                quote = None
                out.append('"')
            elif char == '’' and quote == "'":
                quote = None
                out.append("'")
            else:
                out.append(char)
            index += 1
            continue
        if char in '"\'':
            quote = char
            out.append(char)
        elif char == '“':
            quote = '"'
            out.append('"')
        elif char == '‘':
            quote = "'"
            out.append("'")
        else:
            out.append(_FULLWIDTH_MAP.get(char, char))
        index += 1
    return ''.join(out)


class _Parser:
    def __init__(self, text: str, path: str | None = None) -> None:
        self.text = text
        self.path = path
        self.pos = 0
        self.line = 1
        self.col = 1

    # ------------------------------------------------------------------ 游标
    def _peek(self, offset: int = 0) -> str:
        index = self.pos + offset
        if index >= len(self.text):
            return ''
        return self.text[index]

    def _advance(self, count: int = 1) -> None:
        for _ in range(count):
            if self.pos >= len(self.text):
                return
            if self.text[self.pos] == '\n':
                self.line += 1
                self.col = 1
            else:
                self.col += 1
            self.pos += 1

    def _state(self) -> tuple[int, int, int]:
        return self.pos, self.line, self.col

    def _restore(self, state: tuple[int, int, int]) -> None:
        self.pos, self.line, self.col = state

    def _error(self, message: str, line: int | None = None,
               col: int | None = None) -> None:
        raise DSLError(
            message,
            path=self.path,
            line=self.line if line is None else line,
            col=self.col if col is None else col,
        )

    def _skip_inline(self) -> None:
        while self._peek() in (' ', '\t', '\r', '\f'):
            self._advance()

    def _skip_comment(self) -> None:
        while self._peek() not in ('', '\n'):
            self._advance()

    def _skip_all(self) -> None:
        while True:
            char = self._peek()
            if char and char in ' \t\r\n\f':
                self._advance()
            elif char == '#':
                self._skip_comment()
            else:
                return

    def _read_ident(self) -> str:
        char = self._peek()
        if not (char.isalpha() or char == '_'):
            self._error('这里需要标识符（中文或英文字母开头）')
        start = self.pos
        self._advance()
        while True:
            char = self._peek()
            if char.isalnum() or char == '_':
                self._advance()
            else:
                break
        return self.text[start:self.pos]

    # ------------------------------------------------------------ 表达式捕获
    def _capture_expr(self) -> str:
        """从当前位置捕获一个参数表达式，停在括号外的逗号/换行/右括号。"""
        start = self.pos
        depth = 0
        quote: str | None = None
        while True:
            char = self._peek()
            if char == '':
                if depth > 0:
                    self._error('括号没有闭合，缺少右括号「)」')
                break
            if quote is not None:
                if char == '\\':
                    self._advance()
                    if self._peek():
                        self._advance()
                    continue
                if char == quote:
                    quote = None
                self._advance()
                continue
            if char in '"\'':
                quote = char
                self._advance()
                continue
            if char == '#':
                while self._peek() not in ('', '\n'):
                    self._advance()
                if depth == 0:
                    break
                continue
            if char in _OPEN_BRACKETS:
                depth += 1
                self._advance()
                continue
            if char in _CLOSE_BRACKETS:
                if depth == 0:
                    break
                depth -= 1
                self._advance()
                continue
            if depth == 0 and char in ',\n':
                break
            self._advance()
        return self.text[start:self.pos]

    # -------------------------------------------------------------- 参数列表
    def _parse_entries(self) -> list[_Entry]:
        entries: list[_Entry] = []
        while True:
            self._skip_all()
            char = self._peek()
            if char == '':
                self._error('缺少右括号「)」')
            if char == ')':
                self._advance()
                return entries

            entry_line = self.line
            state = self._state()
            key: str | None = None
            if char.isalpha() or char == '_':
                ident = self._read_ident()
                self._skip_inline()
                if self._peek() == '=' and self._peek(1) != '=':
                    key = ident
                    self._advance()
                    self._skip_inline()
                else:
                    self._restore(state)
            source = self._capture_expr().strip()
            if not source:
                self._error('参数不能为空', line=entry_line)
            entries.append(_Entry(key=key, source=source, line=entry_line))

            self._skip_inline()
            if self._peek() == '#':
                self._skip_comment()
                continue
            if self._peek() == ',':
                self._advance()
                continue
            if self._peek() in ('', '\n', ')'):
                continue
            self._error('参数之间需要用逗号或换行分隔')

    # ---------------------------------------------------------------- 用例结构
    def parse_case(self) -> CaseDef:
        self._skip_all()
        case_line = self.line
        root = self._read_ident()
        if root not in ('用例', 'case'):
            self._error(
                f'用例需要以「用例.基本信息(...)」开头，当前读到的是「{root}」',
                line=case_line,
            )

        sections: list[tuple[str, list[_Entry], int]] = []
        while True:
            self._skip_all()
            if self._peek() != '.':
                break
            self._advance()
            self._skip_all()
            section_line = self.line
            name = self._read_ident()
            self._skip_all()
            if self._peek() != '(':
                self._error(f'「{name}」后面需要括号，例如 .{name}(...)')
            self._advance()
            sections.append((name, self._parse_entries(), section_line))
            self._skip_all()

        if not sections:
            self._error('用例缺少段落，至少要写 .基本信息(...) 和 .步骤(...)', line=case_line)

        canonical = self._normalize_sections(sections)
        meta_entries = next(entries for kind, entries, _ in canonical if kind == 'meta')
        fixture_entries: list[_Entry] = []
        step_groups: list[tuple[list[_Entry], int]] = []
        for kind, entries, line in canonical:
            if kind == 'fixtures':
                fixture_entries = entries
            elif kind == 'step':
                step_groups.append((entries, line))

        meta = self._build_meta(meta_entries)
        fixtures = self._build_bindings(fixture_entries)
        steps = [
            self._build_step(index, entries, line)
            for index, (entries, line) in enumerate(step_groups, start=1)
        ]
        return CaseDef(
            meta=meta,
            fixtures=fixtures,
            steps=steps,
            path=Path(self.path) if self.path else Path('<dsl>'),
            line=case_line,
        )

    def _normalize_sections(
        self, sections: list[tuple[str, list[_Entry], int]]
    ) -> list[tuple[str, list[_Entry], int]]:
        result: list[tuple[str, list[_Entry], int]] = []
        state = 'start'
        seen_meta = False
        for name, entries, line in sections:
            kind = _SECTION_ALIASES.get(name)
            if kind is None:
                self._error(
                    f'未知的段落「{name}」，支持：基本信息 / 前后置 / 步骤',
                    line=line,
                )
            if kind == 'meta':
                if seen_meta:
                    self._error('基本信息 只能出现一次', line=line)
                if state != 'start':
                    self._error('基本信息 必须放在最前面', line=line)
                seen_meta = True
                state = 'meta'
            elif kind == 'fixtures':
                if state == 'start':
                    self._error('前后置 前面需要先写 基本信息', line=line)
                if state != 'meta':
                    self._error('前后置 只能出现一次，并且要写在 步骤 之前', line=line)
                state = 'fixtures'
            else:
                if state == 'start':
                    self._error('步骤 前面需要先写 基本信息', line=line)
                state = 'step'
            result.append((kind, entries, line))
        if not seen_meta:
            self._error('用例缺少 基本信息')
        if not any(kind == 'step' for kind, _, _ in result):
            self._error('用例至少要有一个 步骤')
        return result

    def _build_meta(self, entries: list[_Entry]) -> Meta:
        raw: dict[str, object] = {}
        meta_line = entries[0].line if entries else self.line
        for entry in entries:
            if not entry.key:
                self._error('基本信息 需要写成「字段名=值」，例如 用例id=["TC001"]', line=entry.line)
            field = _META_ALIASES.get(entry.key)
            if field is None:
                self._error(
                    f'未知的基本信息字段「{entry.key}」，支持：用例id / 用例名称 / 用例标签 / 用例作者',
                    line=entry.line,
                )
            if field in raw:
                self._error(f'基本信息字段「{entry.key}」重复', line=entry.line)
            raw[field] = self._literal(entry.source, entry.line)

        case_ids = self._coerce_str_list(raw.get('case_ids'), '用例id', True, meta_line)
        name = raw.get('case_name', case_ids[0])
        if not isinstance(name, str) or not name:
            self._error('用例名称 必须是非空字符串', line=meta_line)
        tags = self._coerce_str_list(raw.get('case_tags'), '用例标签', False, meta_line)
        for case_id in case_ids:
            if case_id not in tags:
                tags.append(case_id)
        author = raw.get('case_author')
        if author is not None and (not isinstance(author, str) or not author):
            self._error('用例作者 必须是非空字符串', line=meta_line)
        return Meta(case_ids=case_ids, name=name, tags=tags, author=author)

    def _coerce_str_list(self, value, field: str, required: bool, line: int) -> list[str]:
        if value is None:
            if required:
                self._error(f'基本信息缺少「{field}」', line=line)
            return []
        if isinstance(value, str):
            return [value]
        if isinstance(value, (list, tuple)) and value and all(
            isinstance(item, str) and item for item in value
        ):
            return list(value)
        self._error(f'「{field}」必须是字符串或非空的字符串列表', line=line)
        raise AssertionError('unreachable')

    def _literal(self, source: str, line: int):
        try:
            node = ast.parse(source, mode='eval')
        except SyntaxError as exc:
            self._error(
                f'值语法错误：{source!r}（{exc.msg}）',
                line=line + (exc.lineno or 1) - 1,
            )
        try:
            return ast.literal_eval(node)
        except (ValueError, SyntaxError):
            self._error(f'基本信息只支持字面量（字符串/数字/列表）：{source!r}', line=line)
            raise AssertionError('unreachable')

    def _build_bindings(self, entries: list[_Entry]) -> list[FixtureBinding]:
        bindings: list[FixtureBinding] = []
        seen: set[str] = set()
        for entry in entries:
            if not entry.key:
                self._error('前后置 需要写成「变量名=夹具名」', line=entry.line)
            if not entry.source.isidentifier():
                self._error(
                    f'前后置「{entry.key}」的值必须是夹具名，当前是 {entry.source!r}',
                    line=entry.line,
                )
            if entry.key in seen:
                self._error(f'前后置变量「{entry.key}」重复', line=entry.line)
            seen.add(entry.key)
            bindings.append(
                FixtureBinding(
                    local_name=entry.key,
                    fixture_name=entry.source,
                    line=entry.line,
                )
            )
        return bindings

    def _build_step(self, index: int, entries: list[_Entry], line: int) -> Step:
        description: str | None = None
        description_line = line
        units: list[Unit] = []
        for position, entry in enumerate(entries):
            node = self._expr(entry.source, entry.line)
            is_string = isinstance(node.body, ast.Constant) and isinstance(node.body.value, str)
            if is_string and entry.key in _DESCRIPTION_KEYS:
                if description is not None:
                    self._error('步骤描述重复', line=entry.line)
                description = node.body.value
                description_line = entry.line
                continue
            if entry.key:
                units.append(Unit(expr=node, source=entry.source, line=entry.line, target=entry.key))
                continue
            if position == 0 and is_string and description is None:
                description = node.body.value
                description_line = entry.line
                continue
            units.append(Unit(expr=node, source=entry.source, line=entry.line))
        if not units:
            self._error(f'第 {index} 个步骤没有任何指令', line=line)
        return Step(
            description=description if description is not None else f'步骤{index}',
            line=description_line,
            units=units,
        )

    def _expr(self, source: str, line: int) -> ast.Expression:
        try:
            return ast.parse(source, mode='eval')
        except SyntaxError as exc:
            self._error(
                f'表达式语法错误：{source!r}（{exc.msg}）',
                line=line + (exc.lineno or 1) - 1,
            )
            raise AssertionError('unreachable')


def parse_text(text: str, path: str | None = None) -> list[CaseDef]:
    """解析一段 DSL 文本，返回用例列表。"""
    parser = _Parser(normalize_source(text), path)
    cases: list[CaseDef] = []
    while True:
        parser._skip_all()
        if parser._peek() == '':
            break
        cases.append(parser.parse_case())
    return cases


def parse_file(path: str | Path) -> list[CaseDef]:
    """解析 .dsl 文件。"""
    file_path = Path(path)
    return parse_text(file_path.read_text(encoding='utf-8'), str(file_path))
