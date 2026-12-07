"""项目索引：环境、DSL 用例、模块文档、关键字与新建文件模板。"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

DSL_SUFFIX = '.dsl'

CATEGORY_LABELS = {
    'case_lib': '关键字',
    'cases': '用例',
    'config': '环境',
    'task': '测试计划',
    'report': '报告',
}
CATEGORY_ORDER = ('case_lib', 'cases', 'config', 'task', 'report')

IGNORED_DIRS = {
    '.git', '.idea', '.venv', 'venv', '__pycache__', '.pytest_cache',
    '.mypy_cache', '.ruff_cache', 'node_modules', 'case_log',
    'dist', 'build', '.tox',
}
IGNORED_SUFFIXES = {'.pyc', '.pyo', '.pyd'}

README_CANDIDATES = (
    'README.md', 'readme.md', 'Readme.md', 'README.MD',
    'index.md', 'INDEX.md', '模块说明.md', '说明.md',
)

_CASE_BLOCK_RE = re.compile(
    r'用例\s*\.\s*基本信息\s*\((.*?)\)\s*\.\s*前后置',
    re.S,
)
_CASE_ID_RE = re.compile(r'(?:用例id|case_id)\s*=\s*\[(.*?)\]', re.S | re.I)
_CASE_NAME_RE = re.compile(r'(?:用例名称|case_name)\s*=\s*["\'](.*?)["\']', re.S | re.I)
_CASE_TAGS_RE = re.compile(r'(?:用例标签|case_tags)\s*=\s*\[(.*?)\]', re.S | re.I)
_CASE_AUTHOR_RE = re.compile(r'(?:用例作者|case_author)\s*=\s*["\'](.*?)["\']', re.S | re.I)
_QUOTED_RE = re.compile(r'["\']([^"\']+)["\']')
_KEYWORD_DECORATOR_RE = re.compile(
    r'@frame_keyword\s*(?:\((.*?)\))?\s*\n\s*def\s+([A-Za-z_]\w*)\s*\(',
    re.S,
)
_KEYWORD_NAME_RE = re.compile(r'name\s*=\s*["\']([^"\']+)["\']')

BUILTIN_KEYWORDS = ('用例', '输出', '断言', '基本信息', '前后置', '步骤')
SYNTAX_HINTS = (
    '用例.基本信息', '前后置', '步骤', '输出()', '断言()',
    '等待次数=', '等待间隔=', '等待条件=',
)


@dataclass(frozen=True)
class EnvInfo:
    """config 目录下的一个环境。"""

    stem: str
    name: str
    path: Path


@dataclass(frozen=True)
class CaseEntry:
    """一条 DSL 用例的摘要。"""

    file: Path
    case_id: str
    name: str
    tags: tuple[str, ...] = field(default_factory=tuple)
    author: str = ''
    line: int = 1

    @property
    def display_id(self) -> str:
        return self.case_id or '未命名'

    @property
    def key(self) -> str:
        return f'{self.file}:{self.line}'

    @property
    def module(self) -> str:
        return self.file.parent.name


@dataclass(frozen=True)
class KeywordEntry:
    """一个 @frame_keyword 关键字的摘要。"""

    name: str
    file: Path | None
    line: int
    module: str
    builtin: bool = False


@dataclass(frozen=True)
class PlanEntry:
    """测试计划（task 下的 JSON）。"""

    file: Path
    name: str
    case_ids: tuple[str, ...]
    updated: float = 0.0


@dataclass(frozen=True)
class ReportRecord:
    """report 目录下的一次构建记录。"""

    path: Path
    name: str
    total: int = 0
    passed: int = 0
    failed: int = 0
    skipped: int = 0
    has_report: bool = False
    updated: float = 0.0

    @property
    def report_index(self) -> Path:
        return self.path / 'report' / 'index.html'

    @property
    def has_results(self) -> bool:
        """是否有可供 Allure 处理的 pytest 原始结果。"""
        return self.total > 0


def is_ignored_name(name: str) -> bool:
    if name in IGNORED_DIRS:
        return True
    return Path(name).suffix.lower() in IGNORED_SUFFIXES


def category_label(name: str) -> str:
    return CATEGORY_LABELS.get(name, name)


def top_category(project: Path, path: Path) -> str:
    """返回项目相对路径的第一段，例如 cases / config / task。"""
    try:
        relative = path.resolve().relative_to(project.resolve())
    except (OSError, ValueError):
        return ''
    return relative.parts[0] if relative.parts else ''


def in_category(project: Path, path: Path, category: str) -> bool:
    return top_category(project, path) == category


def category_root(project: Path, category: str) -> Path:
    return project / category


def display_relative(project: Path, path: Path) -> str:
    """项目内相对路径，顶层目录使用中文语义名。"""
    try:
        relative = path.relative_to(project)
    except ValueError:
        return str(path)
    if not relative.parts:
        return project.name
    parts = list(relative.parts)
    parts[0] = category_label(parts[0])
    return Path(*parts).as_posix()


def display_path(project: Path, path: Path) -> str:
    relative = display_relative(project, path)
    return project.name if relative == project.name else f'{project.name} / {relative}'


def json_payload(path: Path) -> dict:
    try:
        payload = json.loads(path.read_text(encoding='utf-8-sig'))
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def env_display_name(path: Path) -> str:
    payload = json_payload(path)
    name = payload.get('env_name')
    return str(name) if name else path.stem


def plan_display_name(path: Path) -> str:
    payload = json_payload(path)
    name = payload.get('plan_name')
    return str(name) if name else path.stem


def display_name(project: Path, path: Path) -> str:
    """文件树上的语义名称：顶层分类 + 环境 / 测试计划文件名。"""
    try:
        relative = path.resolve().relative_to(project.resolve())
    except (OSError, ValueError):
        return path.name
    if not relative.parts:
        return project.name
    if len(relative.parts) == 1 and path.is_dir():
        return category_label(relative.parts[0])
    category = relative.parts[0]
    if path.is_file() and path.suffix.lower() == '.json':
        if category == 'config':
            return env_display_name(path)
        if category == 'task':
            return plan_display_name(path)
    return path.name


def read_text(path: Path) -> str:
    """按 UTF-8 读取文本，兼容 GB18030 老文件。"""
    data = path.read_bytes()
    for encoding in ('utf-8-sig', 'gb18030'):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode('utf-8', errors='replace')


def write_text(path: Path, text: str) -> None:
    path.write_text(text, encoding='utf-8', newline='\n')


def discover_envs(project: Path) -> list[EnvInfo]:
    """读取 <project>/config 下的环境 JSON，展示 env_name。"""
    config_dir = project / 'config'
    if not config_dir.is_dir():
        return []
    envs: list[EnvInfo] = []
    for file in sorted(config_dir.rglob('*.json')):
        if not file.is_file():
            continue
        try:
            relative = file.relative_to(config_dir)
        except ValueError:
            relative = Path(file.name)
        if any(is_ignored_name(part) for part in relative.parts):
            continue
        display = env_display_name(file)
        stem = relative.with_suffix('').as_posix()
        envs.append(EnvInfo(stem=stem, name=display, path=file))
    return envs


def find_module_readme(directory: Path) -> Path | None:
    for name in README_CANDIDATES:
        candidate = directory / name
        if candidate.is_file():
            return candidate
    return None


def scan_cases(directory: Path, recursive: bool = True) -> list[CaseEntry]:
    """扫描目录下的 DSL 用例，按文件与出现顺序排序。"""
    if not directory.is_dir():
        return []
    pattern = '**/*.dsl' if recursive else '*.dsl'
    entries: list[CaseEntry] = []
    for file in sorted(directory.glob(pattern)):
        if not file.is_file():
            continue
        try:
            relative = file.relative_to(directory)
        except ValueError:
            relative = Path(file.name)
        if any(is_ignored_name(part) for part in relative.parts):
            continue
        entries.extend(parse_case_file(file))
    entries.sort(key=lambda item: (str(item.file).lower(), item.line))
    return entries


def parse_case_file(file: Path) -> list[CaseEntry]:
    try:
        text = read_text(file)
    except OSError:
        return []
    entries: list[CaseEntry] = []
    for match in _CASE_BLOCK_RE.finditer(text):
        block = match.group(1)
        ids = _QUOTED_RE.findall(_extract(_CASE_ID_RE, block))
        tags = tuple(_QUOTED_RE.findall(_extract(_CASE_TAGS_RE, block)))
        name = _extract(_CASE_NAME_RE, block).strip() or file.stem
        author = _extract(_CASE_AUTHOR_RE, block).strip()
        line = text.count('\n', 0, match.start()) + 1
        entries.append(CaseEntry(
            file=file,
            case_id=ids[0] if ids else '',
            name=name,
            tags=tags,
            author=author,
            line=line,
        ))
    return entries


def _extract(pattern: re.Pattern[str], block: str) -> str:
    match = pattern.search(block)
    return match.group(1) if match else ''


def case_lib_dirs(project: Path) -> list[Path]:
    direct = project / 'case_lib'
    if direct.is_dir():
        return [direct]
    dirs: list[Path] = []
    for child in sorted(project.glob('*/case_lib')):
        if child.is_dir():
            dirs.append(child)
    return dirs


def keyword_names(project: Path) -> list[str]:
    """从 case_lib 的 Python 文件里提取 @frame_keyword 名称。"""
    return sorted({entry.name for entry in scan_keywords(project)})


def scan_keywords(project: Path, directory: Path | None = None) -> list[KeywordEntry]:
    """扫描 case_lib，返回关键字和内置关键字。"""
    entries: list[KeywordEntry] = [
        KeywordEntry(name=name, file=None, line=0, module='内置', builtin=True)
        for name in BUILTIN_KEYWORDS
    ]
    lib_dir = project / 'case_lib'
    if not lib_dir.is_dir():
        return entries
    for file in sorted(lib_dir.rglob('*.py')):
        if not file.is_file():
            continue
        if directory is not None and directory != lib_dir:
            try:
                file.relative_to(directory)
            except ValueError:
                continue
        try:
            relative = file.relative_to(lib_dir)
        except ValueError:
            relative = Path(file.name)
        if any(is_ignored_name(part) for part in relative.parts):
            continue
        try:
            text = read_text(file)
        except OSError:
            continue
        module = relative.parent.as_posix()
        if module == '.':
            module = '根模块'
        for match in _KEYWORD_DECORATOR_RE.finditer(text):
            args, func_name = match.group(1) or '', match.group(2)
            named = _KEYWORD_NAME_RE.search(args)
            entries.append(KeywordEntry(
                name=named.group(1) if named else func_name,
                file=file,
                line=text.count('\n', 0, match.start()) + 1,
                module=module,
            ))
    entries.sort(key=lambda item: (item.builtin, item.name.lower(), str(item.file or '')))
    return entries


def scan_plans(project: Path, directory: Path | None = None) -> list[PlanEntry]:
    """扫描 task 下的测试计划文件。"""
    task_dir = project / 'task'
    if not task_dir.is_dir():
        return []
    entries: list[PlanEntry] = []
    for file in sorted(task_dir.rglob('*.json')):
        if not file.is_file():
            continue
        if directory is not None and directory != task_dir:
            try:
                file.relative_to(directory)
            except ValueError:
                continue
        payload = json_payload(file)
        raw_ids = payload.get('case_ids', [])
        case_ids = tuple(str(item).strip() for item in raw_ids if str(item).strip())
        try:
            updated = file.stat().st_mtime
        except OSError:
            updated = 0.0
        entries.append(PlanEntry(
            file=file,
            name=plan_display_name(file),
            case_ids=case_ids,
            updated=updated,
        ))
    entries.sort(key=lambda item: item.name.lower())
    return entries


def _report_time_name(path: Path) -> str:
    name = path.name
    try:
        moment = datetime.strptime(name, '%Y_%m_%d_%H_%M_%S')
        return moment.strftime('%Y-%m-%d %H:%M:%S')
    except ValueError:
        return name


def scan_reports(project: Path, directory: Path | None = None) -> list[ReportRecord]:
    """扫描 report 目录下的构建记录。"""
    report_root = project / 'report'
    if not report_root.is_dir():
        return []
    base = report_root
    if directory is not None and directory != report_root:
        base = directory
    records: list[ReportRecord] = []
    if not base.is_dir():
        return records
    for path in sorted(base.iterdir(), reverse=True):
        if not path.is_dir() or is_ignored_name(path.name):
            continue
        results = list(path.glob('*-result.json'))
        passed = failed = skipped = 0
        for result in results:
            payload = json_payload(result)
            status = str(payload.get('status', '')).lower()
            if status == 'passed':
                passed += 1
            elif status in {'failed', 'broken'}:
                failed += 1
            elif status == 'skipped':
                skipped += 1
        report_index = path / 'report' / 'index.html'
        try:
            updated = path.stat().st_mtime
        except OSError:
            updated = 0.0
        records.append(ReportRecord(
            path=path,
            name=_report_time_name(path),
            total=len(results),
            passed=passed,
            failed=failed,
            skipped=skipped,
            has_report=report_index.is_file(),
            updated=updated,
        ))
    records.sort(key=lambda item: item.path.name, reverse=True)
    return records


def relative_display(project: Path, path: Path) -> str:
    try:
        return path.relative_to(project).as_posix()
    except ValueError:
        return str(path)


def is_image(path: Path) -> bool:
    return path.suffix.lower() in {'.png', '.jpg', '.jpeg', '.gif', '.bmp', '.webp', '.svg'}


def is_text(path: Path) -> bool:
    suffix = path.suffix.lower()
    if suffix in {'.dsl', '.py', '.json', '.md', '.markdown', '.txt', '.yaml',
                  '.yml', '.toml', '.ini', '.cfg', '.conf', '.xml', '.html',
                  '.css', '.js', '.ts', '.sh', '.bat'}:
        return True
    try:
        chunk = path.read_bytes()[:4096]
    except OSError:
        return False
    return b'\x00' not in chunk


def language_of(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == '.dsl':
        return 'dsl'
    if suffix == '.py':
        return 'python'
    if suffix == '.json':
        return 'json'
    if suffix in {'.md', '.markdown'}:
        return 'markdown'
    return 'text'


def format_size(size: int) -> str:
    if size < 1024:
        return f'{size} B'
    if size < 1024 * 1024:
        return f'{size / 1024:.1f} KB'
    return f'{size / 1024 / 1024:.1f} MB'


def validate_entry_name(name: str) -> str | None:
    name = name.strip()
    if not name:
        return '名称不能为空'
    if name in {'.', '..'}:
        return '名称不合法'
    if any(char in name for char in '<>:"/\\|?*'):
        return '名称不能包含 < > : " / \\ | ? *'
    if name.endswith((' ', '.')):
        return '名称不能以空格或点结尾'
    return None


def new_file_template(path: Path) -> str:
    suffix = path.suffix.lower()
    stem = path.stem
    if suffix == '.dsl':
        case_id = f'TC{datetime.now():%m%d%H%M%S}'
        return (
            '# 模块说明\n'
            '用例.基本信息(\n'
            f'    用例id=["{case_id}"],\n'
            f'    用例名称="{stem}",\n'
            f'    用例标签=["{stem}"],\n'
            '    用例作者="",\n'
            ').前后置(\n'
            ').步骤(\n'
            '    "步骤描述",\n'
            '    输出("hello"),\n'
            ')\n'
        )
    if suffix == '.py':
        func_name = re.sub(r'\W', '_', stem) or 'new_keyword'
        if func_name[0].isdigit():
            func_name = f'keyword_{func_name}'
        return (
            '"""模块关键字。"""\n'
            'from frame.core.dsl import frame_keyword\n'
            'from frame.core.frame_log import get_logger\n'
            '\n'
            'logger = get_logger()\n'
            '\n'
            '\n'
            f"@frame_keyword(name='{stem}')\n"
            f'def {func_name}():\n'
            f"    logger.info('关键字 {stem} 执行')\n"
        )
    if suffix in {'.md', '.markdown'}:
        return (
            f'# {stem}\n'
            '\n'
            '## 模块说明\n'
            '\n'
            '在这里补充模块背景、测试范围和注意事项。\n'
            '\n'
            '## 子用例\n'
            '\n'
            '- 待补充\n'
        )
    if suffix == '.json':
        return '{}\n'
    return ''


def new_env_payload(name: str, remote_ip: str = '127.0.0.1') -> dict:
    return {
        'env_name': name,
        'remote_ip': remote_ip,
        'user_list': [1, 2, 3, 4],
    }


def new_plan_payload(name: str, case_ids: list[str]) -> dict:
    return {
        'plan_name': name,
        'case_ids': list(dict.fromkeys(case_ids)),
    }


def write_json(path: Path, payload: dict) -> None:
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + '\n',
        encoding='utf-8',
        newline='\n',
    )


def build_description(project: Path) -> str:
    """给设置页展示的构建入口说明。"""
    if (project / 'main.py').is_file():
        return str(project / 'main.py')
    if (project.parent / 'main.py').is_file():
        return str(project.parent / 'main.py')
    if (project / 'cases').is_dir():
        return f'pytest {project / "cases"}'
    return '未找到构建入口（main.py 或 cases 目录）'


def project_title(project: Path) -> str:
    return project.name or str(project)


def human_path(path: Path) -> str:
    return os.path.normpath(str(path))
