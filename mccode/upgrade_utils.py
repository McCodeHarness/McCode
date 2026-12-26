"""Shared helpers for advanced harness method modules."""
from __future__ import annotations

import hashlib, json, os, re, tempfile, time, uuid
from pathlib import Path


def stable_json(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, default=str)


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode('utf-8', 'replace')).hexdigest()


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def file_sha256(path: Path, limit: int | None = None) -> str:
    h = hashlib.sha256()
    with open(path, 'rb') as source:
        remaining = limit
        while True:
            size = 1024 * 1024 if remaining is None else min(1024 * 1024, remaining)
            if size <= 0:
                break
            chunk = source.read(size)
            if not chunk:
                break
            h.update(chunk)
            if remaining is not None:
                remaining -= len(chunk)
    return h.hexdigest()


def estimate_tokens(text) -> int:
    """Deterministic local token estimate; intentionally conservative for code."""
    value = str(text or '')
    if not value:
        return 0
    # Words and punctuation are cheap, but dense identifiers/whitespace in code
    # often tokenize smaller than prose. 3.7 chars/token tracks common code use.
    return max(1, int(len(value) / 3.7 + 0.5))


def compact_ws(text: str) -> str:
    return ' '.join(str(text or '').split())


def tokenize(text: str) -> list[str]:
    return re.findall(r'[A-Za-z_][A-Za-z0-9_]{1,}|\d+(?:\.\d+)?|[^\sA-Za-z0-9_]', str(text or '').lower())


def words(text: str) -> list[str]:
    return re.findall(r'[A-Za-z_][A-Za-z0-9_]{1,}|\d+(?:\.\d+)?', str(text or '').lower())


def safe_name(value: str, limit: int = 80) -> str:
    text = re.sub(r'[^A-Za-z0-9_.-]+', '-', str(value or '').strip()).strip('-.')
    return (text or 'item')[:limit]


def state_root(workspace, family: str) -> Path:
    root = Path(workspace or tempfile.gettempdir()).resolve() / '.mccode' / 'upgrades' / family
    root.mkdir(parents=True, exist_ok=True)
    return root


def atomic_write(path: Path, content: str, encoding='utf-8') -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    tmp.write_text(content, encoding)
    tmp.replace(path)
    return path


def read_json(path: Path, default):
    try:
        return json.loads(path.read_text('utf-8'))
    except Exception:
        return default


def write_json(path: Path, value):
    atomic_write(path, json.dumps(value, indent=2, ensure_ascii=False, default=str))
    return path


def append_jsonl(path: Path, row):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a', encoding='utf-8') as out:
        out.write(json.dumps(row, ensure_ascii=False, default=str) + '\n')
    return row


def read_jsonl(path: Path, limit=None):
    if not path.is_file():
        return []
    rows = []
    with path.open('r', encoding='utf-8', errors='replace') as source:
        for line in source:
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    if limit is not None:
        return rows[-max(1, int(limit)):]
    return rows


def utc_now() -> str:
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())


def uid(prefix='u') -> str:
    return prefix + '-' + time.strftime('%Y%m%d-%H%M%S', time.gmtime()) + '-' + uuid.uuid4().hex[:10]


def trim_middle(text: str, max_chars: int, label='omitted') -> str:
    value = str(text or '')
    max_chars = max(20, int(max_chars))
    if len(value) <= max_chars:
        return value
    keep = max_chars - 40
    head = int(keep * 0.65)
    tail = keep - head
    return value[:head] + f"\n…[{len(value) - keep} characters {label}]…\n" + value[-tail:]


def bounded_text(text: str, max_chars=12000) -> str:
    return trim_middle(text, max_chars)


def relpath(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except Exception:
        return str(path)


def within(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except Exception:
        return False


SKIP_DIRS = {'.git', '.venv', 'venv', 'node_modules', '__pycache__', '.pytest_cache', 'dist', 'build', '.mccode-cache'}
TEXT_EXTENSIONS = {
    '.py', '.js', '.jsx', '.ts', '.tsx', '.mjs', '.cjs', '.json', '.md', '.txt', '.html', '.htm', '.css', '.scss', '.ps1', '.psm1', '.cmd', '.bat', '.sh', '.yml', '.yaml', '.toml', '.ini', '.cfg', '.xml', '.sql', '.java', '.cs', '.cpp', '.c', '.h', '.hpp', '.rs', '.go', '.php', '.rb'
}


def iter_workspace_files(root: Path, *, max_files=20000, include_hidden=False, max_size=2_000_000):
    root = Path(root).resolve()
    count = 0
    for base, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and (include_hidden or not d.startswith('.') or d == '.github')]
        for name in files:
            if not include_hidden and name.startswith('.'):
                continue
            path = Path(base) / name
            try:
                st = path.stat()
                if st.st_size > max_size or path.suffix.lower() not in TEXT_EXTENSIONS:
                    continue
            except OSError:
                continue
            yield path
            count += 1
            if count >= max_files:
                return


def read_source(path: Path, limit=2_000_000) -> str:
    try:
        data = path.read_bytes()[:limit]
        return data.decode('utf-8-sig', 'replace')
    except Exception:
        return ''


def percentile(values, q=0.95):
    rows = sorted(float(x) for x in values if x is not None)
    if not rows:
        return 0.0
    index = min(len(rows) - 1, max(0, int(round((len(rows) - 1) * q))))
    return rows[index]
