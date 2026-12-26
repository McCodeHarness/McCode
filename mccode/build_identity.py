"""Build/source identity used to compare desktop installations across devices."""
import hashlib
import json
import socket
import sys
from datetime import datetime, timezone
from pathlib import Path

from .store import ROOT, DATA


def _sha256(path):
    digest = hashlib.sha256()
    with path.open('rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest().upper()


def _inputs(root):
    paths = []
    mccode = root / 'mccode'
    web = root / 'web'
    if mccode.is_dir():
        paths.extend(path for path in mccode.rglob('*.py') if path.is_file())
        paths.extend(path for path in (mccode/'guides').glob('*/ToolUse.md') if path.is_file())
    if web.is_dir():
        paths.extend(path for path in web.rglob('*') if path.is_file())
    file_crawler = root / 'tools' / 'file_crawler'
    if file_crawler.is_dir():
        paths.extend(path for path in file_crawler.rglob('*')
                     if path.is_file() and '__pycache__' not in path.parts and path.suffix != '.pyc')
    for name in ('McCodeApp.spec', 'Resolve-McCodePython.ps1', 'Start-File-Scout.ps1', 'requirements.txt'):
        path = root / name
        if path.is_file():
            paths.append(path)
    return sorted(paths, key=lambda path: str(path).upper())


def source_fingerprint(root=ROOT):
    """Match Build-McCode.ps1's path+hash fingerprint exactly."""
    root_text = str(root)
    return '\n'.join(
        str(path)[len(root_text):] + ':' + _sha256(path)
        for path in _inputs(root)
    )


_SOURCE_SHA256_CACHE = {}


def source_sha256(root=ROOT):
    key = str(Path(root).resolve())
    if key not in _SOURCE_SHA256_CACHE:
        _SOURCE_SHA256_CACHE[key] = hashlib.sha256(source_fingerprint(root).encode('utf-8')).hexdigest().upper()
    return _SOURCE_SHA256_CACHE[key]


def _manifest(root=ROOT):
    """Release metadata written by Build-McCode.ps1 next to the source it packaged."""
    try:
        data = json.loads((Path(root) / 'mccode' / 'build_manifest.json').read_text('utf-8-sig'))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _history_path():
    return Path(DATA) / 'build-history.json'


def history():
    """Builds this installation has reported, oldest first."""
    try:
        data = json.loads(_history_path().read_text('utf-8'))
        entries = data.get('builds', []) if isinstance(data, dict) else []
        return [e for e in entries if isinstance(e, dict)]
    except Exception:
        return []


def _record_sighting(result):
    entries = history()
    key = (result['source_sha256'], result['executable_sha256'])
    if any((e.get('source_sha256'), e.get('executable_sha256')) == key for e in entries):
        return
    entries.append({
        'application_version': result['application_version'],
        'release': result['release'],
        'built_at': result['built_at'],
        'built_by': result['built_by'],
        'source_sha256': result['source_sha256'],
        'executable_sha256': result['executable_sha256'],
        'host': result['host'],
        'first_seen': datetime.now(timezone.utc).isoformat(timespec='seconds'),
    })
    _history_path().write_text(json.dumps({'builds': entries}, indent=2), 'utf-8')


_seen = set()


def info():
    executable = Path(sys.executable).resolve() if getattr(sys, 'frozen', False) else None
    source_hash = source_sha256()
    manifest = _manifest()
    result = {
        'host': socket.gethostname(),
        'frozen': bool(getattr(sys, 'frozen', False)),
        'source_sha256': source_hash,
        'application_version': 'source-' + source_hash[:12].lower(),
        'release': str(manifest.get('release') or 'dev'),
        'built_at': str(manifest.get('built_at') or ''),
        'built_by': str(manifest.get('built_by') or ''),
        'executable': str(executable) if executable else '',
        'executable_sha256': _sha256(executable) if executable and executable.is_file() else '',
    }
    key = (result['source_sha256'], result['executable_sha256'])
    if key not in _seen:
        try:
            _record_sighting(result)
        except Exception:
            pass
        _seen.add(key)
    return result
