"""Small, content-free diagnostics for model transport requests."""
import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from . import store

_LOCK = threading.Lock()
_MAX_BYTES = 1_000_000
_ROTATIONS = 3


def request_metrics(body, messages, tools):
    """Return only shape and size metadata; never include message content."""
    try:
        payload_bytes = len(json.dumps(body, ensure_ascii=True, separators=(',', ':')).encode('utf-8'))
    except (TypeError, ValueError, UnicodeError):
        payload_bytes = None
    if isinstance(tools, dict):
        tool_count = len(tools.get('tools', []))
    elif isinstance(tools, list):
        tool_count = len(tools)
    else:
        tool_count = 0
    return {
        'payload_bytes': payload_bytes,
        'message_count': len(messages or []),
        'tool_count': tool_count,
    }


def exception_details(exc):
    """Summarize the exception chain without preserving arbitrary exception text."""
    chain = []
    ssl_reason = None
    seen = set()
    current = exc
    while current is not None and id(current) not in seen and len(chain) < 8:
        seen.add(id(current))
        chain.append(f'{current.__class__.__module__}.{current.__class__.__name__}')
        reason = getattr(current, 'reason', None)
        if reason and ('ssl' in current.__class__.__name__.lower() or 'ssl' in str(reason.__class__.__name__).lower()):
            ssl_reason = str(reason)[:180]
        if ssl_reason is None and current.__class__.__name__ == 'SSLError':
            ssl_reason = str(current)[:180]
        current = current.__cause__ or current.__context__
    return {'exception_chain': chain, **({'ssl_reason': ssl_reason} if ssl_reason else {})}


def is_tls_transport_error(exc):
    details = exception_details(exc)
    return any('ssl' in item.lower() or 'tls' in item.lower() for item in details['exception_chain'])


def _path():
    return Path(store.DATA) / 'logs' / 'model-requests.jsonl'


def _rotate(path):
    if not path.exists() or path.stat().st_size < _MAX_BYTES:
        return
    for index in range(_ROTATIONS - 1, 0, -1):
        source = path.with_name(f'{path.name}.{index}')
        target = path.with_name(f'{path.name}.{index + 1}')
        if source.exists():
            os.replace(source, target)
    os.replace(path, path.with_name(f'{path.name}.1'))


def log_model_request(**record):
    """Append a bounded JSONL record. Diagnostic failure must never break a run."""
    try:
        path = _path()
        path.parent.mkdir(parents=True, exist_ok=True)
        record['utc'] = datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')
        if record.get('endpoint'):
            record['endpoint_host'] = urlparse(record.pop('endpoint')).hostname or ''
        line = json.dumps(record, ensure_ascii=True, separators=(',', ':')) + '\n'
        with _LOCK:
            _rotate(path)
            with path.open('a', encoding='utf-8', newline='\n') as handle:
                handle.write(line)
    except (OSError, TypeError, ValueError, UnicodeError):
        pass
