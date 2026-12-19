"""Translation and localization: source-string discovery, translation memory and catalogs."""
from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import shutil
import time
from pathlib import Path

from bs4 import BeautifulSoup

SOURCE_EXTENSIONS = {'.py', '.js', '.jsx', '.ts', '.tsx', '.html', '.htm', '.cs', '.java', '.kt', '.swift', '.dart'}
SKIP_DIRS = {'.git', 'node_modules', '.venv', 'venv', '__pycache__', 'dist', 'build', 'backup', '.mccode', 'locales'}
QUOTE_RE = re.compile(r'(?P<quote>[\'"`])(?P<body>(?:\\.|(?!\1).)*?)(?P=quote)', re.S)
JSX_TEXT_RE = re.compile(r'>\s*([^<>{}\n][^<>{}]*?)\s*<')
PLACEHOLDER_RE = re.compile(r'(\{[A-Za-z_][\w.]*\}|\$\{[^}]+\}|%[sdif]|%\([^)]+\)[sdif]|\{\d+\})')
IDENTIFIER_RE = re.compile(r'^[A-Za-z_$][\w$]*(?:[./:-][A-Za-z_$][\w$]*)*$')


def slug(text, limit=34):
    value = re.sub(r'[^a-z0-9]+', '-', text.lower()).strip('-')
    return (value[:limit].strip('-') or 'copy')


def line_offsets(text):
    offsets = [0]
    for match in re.finditer('\n', text):
        offsets.append(match.end())
    return offsets


def offset_at(offsets, line, col):
    if line - 1 >= len(offsets):
        return None
    return offsets[line - 1] + col


def translatability(text):
    value = ' '.join(str(text or '').split())
    reasons = []
    if len(value) < 2:
        return False, 0, ['too short']
    if not re.search(r'[A-Za-zÀ-ÿ]', value):
        return False, 0, ['no letters']
    if re.match(r'^(?:https?://|mailto:|/|\./|\.\./|[A-Za-z]:\\)', value):
        return False, 0, ['url or path']
    if re.fullmatch(r'#[0-9a-fA-F]{3,8}', value):
        return False, 0, ['color literal']
    if re.fullmatch(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}', value, re.I):
        return False, 0, ['uuid']
    if IDENTIFIER_RE.fullmatch(value) and ' ' not in value:
        return False, 0, ['identifier-like']
    if re.fullmatch(r'[a-z0-9]+(?:[.-][a-z0-9-]+)+\.[0-9a-f]{8}', value):
        return False, 0, ['generated localization key']
    if re.fullmatch(r'[A-Z0-9_./:-]+', value) and len(value) < 42:
        return False, 0, ['constant-like']
    letters = sum(c.isalpha() for c in value)
    if letters / max(1, len(value)) < .34:
        reasons.append('low letter density')
    if ' ' in value or re.search(r'[.!?,:;]', value):
        confidence = .92
    elif len(value.split()) == 1 and len(value) < 24:
        confidence = .62
        reasons.append('single-word copy needs review')
    else:
        confidence = .74
    if reasons:
        confidence -= .12 * len(reasons)
    return confidence >= .5, round(max(.1, confidence), 2), reasons or ['natural-language shape']


def stable_key(file_rel, text):
    stem = slug(Path(file_rel).stem, 22) or 'app'
    words = ' '.join(re.findall(r'[A-Za-z0-9]+', text.lower())[:5])
    digest = hashlib.sha256((file_rel + '\0' + text).encode('utf-8')).hexdigest()[:8]
    return f'{stem}.{slug(words, 28)}.{digest}'


def _record(records, *, file_rel, text, line, start=None, end=None, context=''):
    original = str(text)
    value = original.strip()
    ok, confidence, reasons = translatability(value)
    if not ok:
        return
    records.append({
        'id': hashlib.sha256(f'{file_rel}:{line}:{start}:{value}'.encode()).hexdigest()[:16],
        'key': stable_key(file_rel, value), 'text': value, 'file': file_rel, 'line': line,
        'start': start, 'end': end, 'confidence': confidence, 'reasons': reasons,
        'placeholders': sorted(set(PLACEHOLDER_RE.findall(value))), 'context': context[:120],
    })


def scan_python(text, file_rel):
    records = []
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return records
    offsets = line_offsets(text)
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if node.lineno != getattr(node, 'end_lineno', node.lineno):
                start = end = None
            else:
                start = offset_at(offsets, node.lineno, node.col_offset)
                end = offset_at(offsets, node.end_lineno, node.end_col_offset)
            line_text = text.splitlines()[node.lineno - 1] if node.lineno - 1 < len(text.splitlines()) else ''
            _record(records, file_rel=file_rel, text=node.value, line=node.lineno, start=start, end=end, context=line_text.strip())
    return records


def scan_script_text(text, file_rel):
    records = []
    for match in QUOTE_RE.finditer(text):
        body = match.group('body')
        if '\n' in body or len(body) > 500:
            continue
        line = text.count('\n', 0, match.start()) + 1
        line_text = text.splitlines()[line - 1] if line - 1 < len(text.splitlines()) else ''
        _record(records, file_rel=file_rel, text=body, line=line, start=match.start(), end=match.end(), context=line_text.strip())
    if file_rel.endswith(('.jsx', '.tsx')):
        for match in JSX_TEXT_RE.finditer(text):
            body = match.group(1)
            line = text.count('\n', 0, match.start(1)) + 1
            _record(records, file_rel=file_rel, text=body, line=line, context='JSX text')
    return records


def scan_html(text, file_rel):
    records = []
    soup = BeautifulSoup(text, 'html.parser')
    for node in soup.find_all(string=True):
        if node.parent and node.parent.name in ('script', 'style', 'noscript'):
            continue
        body = ' '.join(str(node).split())
        position = text.find(str(node))
        line = text.count('\n', 0, position) + 1 if position >= 0 else 1
        _record(records, file_rel=file_rel, text=body, line=line, context='html text')
    return records


def scan_file(path, root):
    try:
        text = path.read_text('utf-8-sig', errors='ignore')
    except (OSError, UnicodeError):
        return []
    rel = path.relative_to(root).as_posix()
    suffix = path.suffix.lower()
    if suffix == '.py':
        records = scan_python(text, rel)
    elif suffix in ('.html', '.htm'):
        records = scan_html(text, rel)
    else:
        records = scan_script_text(text, rel)
    fingerprint = hashlib.sha256(text.encode('utf-8')).hexdigest()
    for row in records:
        row['file_sha256'] = fingerprint
    return records


def scan_workspace(workspace, max_files=800):
    root = Path(workspace).resolve()
    records = []
    scanned = 0
    for path in sorted(root.rglob('*')):
        if len(records) >= 5000 or scanned >= max_files:
            break
        if path.is_dir() or path.suffix.lower() not in SOURCE_EXTENSIONS or any(part in SKIP_DIRS for part in path.parts):
            continue
        scanned += 1
        records.extend(scan_file(path, root))
    deduped = []
    seen = set()
    for row in records:
        marker = (row['file'], row['line'], row['text'])
        if marker in seen:
            continue
        seen.add(marker)
        deduped.append(row)
    return {'workspace': str(root), 'files_scanned': scanned, 'count': len(deduped), 'items': deduped}


def memory_path(workspace):
    return Path(workspace) / '.mccode' / 'i18n' / 'translation-memory.json'


def global_memory_path():
    override = os.environ.get('MCCODE_TRANSLATION_MEMORY')
    if override:
        return Path(override)
    from .store import DATA
    return DATA / 'translation-memory.json'


def _read_memory_file(path):
    try:
        value = json.loads(Path(path).read_text('utf-8'))
        return value if isinstance(value, dict) else {}
    except Exception:
        return {}


def load_memory(workspace):
    # Project-local entries win; the global file lets approved translations transfer
    # across workspaces instead of repeatedly spending model credits for the same copy.
    memory = _read_memory_file(global_memory_path())
    memory.update(_read_memory_file(memory_path(workspace)))
    return memory


def save_memory(workspace, memory):
    path = memory_path(workspace)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(memory, ensure_ascii=False, indent=2), 'utf-8')
    tmp.replace(path)
    global_path = global_memory_path()
    global_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = global_path.with_suffix('.tmp')
    tmp.write_text(json.dumps(memory, ensure_ascii=False, indent=2), 'utf-8')
    tmp.replace(global_path)


ACCENTS = str.maketrans({'a': 'á', 'e': 'ë', 'i': 'ï', 'o': 'ö', 'u': 'ü', 'A': 'Á', 'E': 'Ë', 'I': 'Ï', 'O': 'Ö', 'U': 'Ü'})
RTL_LANGS = {'ar', 'he', 'fa', 'ur'}


def pseudo_translate(text, language):
    placeholders = []

    def protect(match):
        placeholders.append(match.group(0))
        return f'\x01{len(placeholders)-1}\x02'

    protected = PLACEHOLDER_RE.sub(protect, text)
    translated = protected.translate(ACCENTS)
    expansion = ' ~~~' if len(text) > 12 else ''
    if language in RTL_LANGS:
        translated = '\u202e' + translated + '\u202c'
    translated = f'⟦{language}⟧ ' + translated + expansion
    for index, token in enumerate(placeholders):
        translated = translated.replace(f'\x01{index}\x02', token)
    return translated


def validate_translation(source, translated):
    missing = [token for token in sorted(set(PLACEHOLDER_RE.findall(source))) if token not in translated]
    return {'ok': not missing, 'missing_placeholders': missing}


def translate_items(workspace, items, languages, *, glossary=None, mode='pseudo', existing=None):
    """Translate with memory and deterministic pseudo output.

    Model-backed translation is layered on by ``translate_with_model`` below;
    this function is the no-credit path and validation/memory layer.
    """
    languages = [str(x).strip().lower() for x in languages if str(x).strip()]
    if not languages:
        raise ValueError('Choose at least one language')
    glossary = {str(k).lower(): str(v) for k, v in (glossary or {}).items()}
    memory = existing if existing is not None else load_memory(workspace)
    result = {language: {} for language in languages}
    validation = []
    hits = 0
    for language in languages:
        for item in items:
            source = item['text'] if isinstance(item, dict) else str(item)
            key = item.get('key', stable_key('text', source)) if isinstance(item, dict) else stable_key('text', source)
            mem_key = hashlib.sha256((language + '\0' + source).encode('utf-8')).hexdigest()
            if mem_key in memory:
                translated = memory[mem_key]['translation']
                hits += 1
            else:
                translated = pseudo_translate(source, language) if mode == 'pseudo' else source
                for term, replacement in glossary.items():
                    translated = re.sub(re.escape(term), replacement, translated, flags=re.I)
                memory[mem_key] = {'source': source, 'language': language, 'translation': translated,
                                   'engine': mode, 'updated': time.time()}
            result[language][key] = translated
            check = validate_translation(source, translated)
            if not check['ok']:
                validation.append({'language': language, 'key': key, **check})
    save_memory(workspace, memory)
    return {'translations': result, 'memory_hits': hits, 'validation': validation, 'mode': mode}


async def translate_with_model(cfg, profile, items, languages, *, glossary=None, batch_size=16):
    """Use an OpenAI-compatible configured profile for contextual translation.

    Translation memory is consulted before every batch; newly validated model
    translations are saved locally so repeated localizations do not spend
    credits again. Placeholder mismatches fall back to the source string and
    are reported instead of being silently trusted.
    """
    from .agent import completion
    languages = [str(x).strip().lower() for x in languages if str(x).strip()]
    memory = load_memory(cfg.get('workspace', '.'))
    outputs = {language: {} for language in languages}
    errors = []
    validation = []
    hits = 0

    def mem_key(language, source):
        return hashlib.sha256((language + '\0' + source).encode('utf-8')).hexdigest()

    for language in languages:
        pending = []
        for item in items:
            source = item['text']
            key = mem_key(language, source)
            if key in memory:
                outputs[language][item['key']] = memory[key]['translation']
                hits += 1
            else:
                pending.append(item)
        for offset in range(0, len(pending), batch_size):
            batch = pending[offset:offset + batch_size]
            payload = [{'key': item['key'], 'text': item['text'], 'context': item.get('context', '')} for item in batch]
            instructions = {
                'target_language': language,
                'glossary': glossary or {},
                'strings': payload,
                'requirements': 'Return only a JSON object mapping each key to its translation. Preserve every placeholder exactly, preserve leading/trailing punctuation meaning, and do not translate brand names in the glossary.',
            }
            messages = [
                {'role': 'system', 'content': 'You are a meticulous software localization engine. Return strict JSON only.'},
                {'role': 'user', 'content': json.dumps(instructions, ensure_ascii=False)}]
            values = {}
            try:
                message, _usage = await completion(cfg, profile, messages)
                text = str(message.get('content') or '').strip()
                if text.startswith('```'):
                    text = re.sub(r'^```(?:json)?\s*|\s*```$', '', text, flags=re.S).strip()
                parsed = json.loads(text)
                if not isinstance(parsed, dict):
                    raise ValueError('model did not return an object')
                values = {str(k): str(v) for k, v in parsed.items()}
            except Exception as exc:
                errors.append({'language': language, 'batch': offset // batch_size, 'error': str(exc)[:1000]})
            for item in batch:
                translated = str(values.get(item['key']) or item['text'])
                check = validate_translation(item['text'], translated)
                if not check['ok']:
                    validation.append({'language': language, 'key': item['key'], **check})
                    translated = item['text']
                outputs[language][item['key']] = translated
                key = mem_key(language, item['text'])
                memory[key] = {'source': item['text'], 'language': language, 'translation': translated,
                               'engine': 'model', 'validated': check['ok'], 'updated': time.time()}
    workspace = cfg.get('workspace')
    if workspace:
        save_memory(workspace, memory)
    return {'translations': outputs, 'errors': errors, 'validation': validation, 'memory_hits': hits, 'mode': 'model'}


def write_catalogs(workspace, translations, *, metadata=None):
    root = Path(workspace)
    target = root / 'locales'
    target.mkdir(exist_ok=True)
    written = []
    for language, values in translations.items():
        path = target / f'{language}.json'
        body = {'language': language, 'generated_at': time.time(), 'metadata': metadata or {}, 'strings': values}
        path.write_text(json.dumps(body, ensure_ascii=False, indent=2), 'utf-8')
        written.append(str(path))
    # Optional runtime scaffolds. Rewritten source falls back to original text
    # when these are not wired in, so generation never makes a project depend on them.
    js = """// McCode Translation and localization optional runtime.
// Load once with `await loadMcCodeI18n('en')` before rendering localized UI.
let mcI18nCatalog = {};
async function loadMcCodeI18n(language) {
  const response = await fetch(`locales/${language}.json`);
  const data = await response.json();
  mcI18nCatalog = data.strings || {};
  document.documentElement.lang = language;
  return mcI18nCatalog;
}
globalThis.loadMcCodeI18n = loadMcCodeI18n;
globalThis.t = key => mcI18nCatalog[key] || key;
"""
    py = """\"\"\"Optional McCode localization runtime.\"\"\"
import json
from pathlib import Path

_CATALOG = {}

def load_language(language, root=Path(__file__).parent):
    global _CATALOG
    path = Path(root) / f\"{language}.json\"
    _CATALOG = json.loads(path.read_text(\"utf-8\")).get(\"strings\", {})
    return _CATALOG

def t(key):
    return _CATALOG.get(key, key)
"""
    for name, content in [('i18n-runtime.js', js), ('i18n_runtime.py', py)]:
        path = target / name
        path.write_text(content, 'utf-8')
        written.append(str(path))
    return written


def write_store_listings(workspace, languages, *, app_name='', subtitle='', description='', features=None, mode='pseudo'):
    root = Path(workspace) / 'store-listings'
    root.mkdir(exist_ok=True)
    written = []
    base = {
        'title': app_name or 'Application',
        'subtitle': subtitle or 'Built with McCode²',
        'description': description or ((features or []) and '.\n'.join(features) or 'A carefully crafted application.'),
    }
    for language in languages:
        folder = root / language
        folder.mkdir(exist_ok=True)
        for field, text in base.items():
            value = pseudo_translate(text, language) if mode == 'pseudo' and language != 'en' else text
            path = folder / f'{field}.txt'
            path.write_text(value, 'utf-8')
            written.append(str(path))
    return written


def rtl_layout_report(workspace):
    root = Path(workspace)
    findings = []
    for path in root.rglob('*'):
        if path.is_dir() or any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.suffix.lower() not in SOURCE_EXTENSIONS and path.suffix.lower() not in ('.css', '.scss'):
            continue
        try:
            text = path.read_text('utf-8', errors='ignore')
        except OSError:
            continue
        rel = path.relative_to(root).as_posix()
        for number, line in enumerate(text.splitlines(), 1):
            if re.search(r'\b(?:width|min-width|max-width)\s*:\s*\d+(?:px|rem)', line):
                findings.append({'file': rel, 'line': number, 'risk': 'fixed width may truncate expanded translations', 'text': line.strip()[:180]})
            if re.search(r'\b(?:margin|padding|left|right|float)\s*:|\b(?:margin|padding)-(?:left|right)\s*:', line):
                findings.append({'file': rel, 'line': number, 'risk': 'physical direction property; prefer logical CSS properties', 'text': line.strip()[:180]})
            if re.search(r'["\']\s*\+\s*|\+\s*["\']', line) and re.search(r'[A-Za-z]{3,}', line):
                findings.append({'file': rel, 'line': number, 'risk': 'string concatenation can break language word order', 'text': line.strip()[:180]})
        if len(findings) >= 500:
            break
    return {'count': len(findings), 'findings': findings}


def apply_localization(workspace, scan_result, translations, *, rewrite=False):
    root = Path(workspace)
    written = write_catalogs(root, translations, metadata={'source_count': scan_result.get('count', 0)})
    report = {'catalogs': written, 'rewrites': [], 'skipped': [], 'backup_dir': str(root / '.mccode' / 'i18n' / 'backups')}
    if not rewrite:
        report['skipped'] = [{'key': item['key'], 'file': item['file'], 'reason': 'rewrite disabled'} for item in scan_result.get('items', [])]
    else:
        by_file = {}
        for item in scan_result.get('items', []):
            if item.get('start') is None or item.get('end') is None or item['start'] == item['end']:
                report['skipped'].append({'key': item['key'], 'file': item['file'], 'reason': 'multiline or generated text has no safe source span'})
                continue
            by_file.setdefault(item['file'], []).append(item)
        backup_root = root / '.mccode' / 'i18n' / 'backups'
        for rel, items in by_file.items():
            path = root / rel
            try:
                text = path.read_text('utf-8-sig')
            except OSError as exc:
                report['skipped'].extend({'key': item['key'], 'file': rel, 'reason': str(exc)} for item in items)
                continue
            backup = backup_root / rel
            backup.parent.mkdir(parents=True, exist_ok=True)
            if not backup.exists():
                shutil.copy2(path, backup)
            current_fingerprint = hashlib.sha256(text.encode('utf-8')).hexdigest()
            expected_fingerprints = {item.get('file_sha256') for item in items if item.get('file_sha256')}
            if expected_fingerprints and current_fingerprint not in expected_fingerprints:
                report['skipped'].extend({'key': item['key'], 'file': rel, 'reason': 'file changed since scan; rescan before rewriting'} for item in items)
                continue
            changed = False
            for item in sorted(items, key=lambda x: x['start'], reverse=True):
                original_span = text[item['start']:item['end']]
                key_json = json.dumps(item['key'], ensure_ascii=False)
                fallback_json = json.dumps(item['text'], ensure_ascii=False)
                if path.suffix.lower() == '.py':
                    replacement = f'(t({key_json}) if "t" in globals() else {fallback_json})'
                else:
                    replacement = f'(globalThis.t ? globalThis.t({key_json}) : {fallback_json})'
                if item['text'] not in original_span:
                    report['skipped'].append({'key': item['key'], 'file': rel, 'reason': 'source span no longer matches scanned text'})
                    continue
                text = text[:item['start']] + replacement + text[item['end']:]
                changed = True
                report['rewrites'].append({'key': item['key'], 'file': rel, 'original_span': original_span[:160]})
            if changed:
                path.write_text(text, 'utf-8')
    report_path = root / '.mccode' / 'i18n' / 'localization-report.json'
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), 'utf-8')
    report['report'] = str(report_path)
    return report


def drift_report(workspace, languages):
    scan = scan_workspace(workspace)
    root = Path(workspace)
    rows = []
    for language in languages:
        path = root / 'locales' / f'{language}.json'
        missing = []
        try:
            catalog = json.loads(path.read_text('utf-8')).get('strings', {})
        except Exception:
            catalog = {}
        for item in scan['items']:
            if item['key'] not in catalog or not catalog.get(item['key']):
                missing.append({'key': item['key'], 'text': item['text'], 'file': item['file'], 'line': item['line']})
        rows.append({'language': language, 'missing_count': len(missing), 'missing': missing[:200],
                     'coverage': round(1 - len(missing) / max(1, scan['count']), 4)})
    return {'source_count': scan['count'], 'languages': rows}
