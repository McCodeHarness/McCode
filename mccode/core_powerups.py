"""Release and core powerups: usage, context, memory, resilience and packaging."""
from __future__ import annotations

import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import time
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

CORE_DIR = '.mccode/core'


def core_root(workspace):
    return Path(workspace) / CORE_DIR


def _usage_numbers(usage):
    usage = usage or {}
    prompt = int(usage.get('prompt_tokens') or usage.get('input_tokens') or 0)
    completion = int(usage.get('completion_tokens') or usage.get('output_tokens') or 0)
    total = int(usage.get('total_tokens') or prompt + completion)
    return prompt, completion, total


def _profile_prices(cfg):
    prices = {}
    for profile in cfg.get('profiles', []):
        provider = next((x for x in cfg.get('providers', []) if x.get('id') == profile.get('provider')), {})
        def number(*keys, default=0.0):
            for source in (profile, provider):
                for key in keys:
                    try:
                        value = float(source.get(key))
                        if value >= 0:
                            return value
                    except (TypeError, ValueError):
                        pass
            return default
        prices[profile.get('id', '')] = {
            'input': number('input_price_per_million', 'prompt_price_per_million'),
            'output': number('output_price_per_million', 'completion_price_per_million'),
            'currency': profile.get('price_currency') or provider.get('price_currency') or 'USD',
        }
    return prices


def usage_meter(cfg=None, *, limit=50000):
    """Aggregate durable usage events by chat/profile/model/feature.

    Cost is reported only when the user configured per-million token prices;
    otherwise it is null rather than a fabricated estimate.
    """
    from .store import db, config
    cfg = cfg or config()
    prices = _profile_prices(cfg)
    groups = {}
    scanned = 0
    with db() as conn:
        rows = conn.execute('SELECT chat_id,event FROM events ORDER BY id DESC LIMIT ?', (max(100, int(limit)),)).fetchall()
        chats = {row['id']: row['title'] for row in conn.execute('SELECT id,title FROM chats')}
    for row in rows:
        try:
            event = json.loads(row['event'])
        except Exception:
            continue
        if event.get('type') != 'usage':
            continue
        scanned += 1
        prompt, completion, total = _usage_numbers(event.get('usage'))
        profile = event.get('profile') or 'unknown'
        key = (profile, event.get('model') or 'unknown', row['chat_id'] or '')
        item = groups.setdefault(key, {'profile': profile, 'model': event.get('model') or 'unknown', 'chat_id': row['chat_id'],
                                       'chat_title': chats.get(row['chat_id'], ''), 'requests': 0,
                                       'prompt_tokens': 0, 'completion_tokens': 0, 'total_tokens': 0, 'cost': 0.0, 'cost_known': False})
        item['requests'] += 1
        item['prompt_tokens'] += prompt
        item['completion_tokens'] += completion
        item['total_tokens'] += total
        price = prices.get(profile) or {}
        if price.get('input') or price.get('output'):
            item['cost_known'] = True
            item['cost'] += prompt * price.get('input', 0) / 1_000_000 + completion * price.get('output', 0) / 1_000_000
    rows = list(groups.values())
    rows.sort(key=lambda x: x['total_tokens'], reverse=True)
    totals = {'requests': sum(x['requests'] for x in rows), 'prompt_tokens': sum(x['prompt_tokens'] for x in rows),
              'completion_tokens': sum(x['completion_tokens'] for x in rows), 'total_tokens': sum(x['total_tokens'] for x in rows),
              'cost': round(sum(x['cost'] for x in rows if x['cost_known']), 6),
              'cost_known': any(x['cost_known'] for x in rows)}
    return {'groups': rows, 'totals': totals, 'events_scanned': scanned,
            'pricing_note': 'Configure input/output_price_per_million on profiles or providers for cost values; token totals are provider-reported when available.'}


def message_text(content):
    if isinstance(content, list):
        return ' '.join(str(p.get('text', '')) for p in content if isinstance(p, dict) and p.get('type') == 'text')
    return str(content or '')


def _panel_html(title, inner, subtitle=''):
    return ('<!doctype html><meta charset="utf-8"><title>' + html.escape(title) + '</title>'
            '<style>body{margin:0;background:#0b1020;color:#e5edff;font:13px system-ui;padding:18px}h1{font-size:22px;margin:0 0 4px}p{color:#9aa8c7}.row{margin:10px 0}.bar{height:12px;background:#1f2a44;border-radius:99px;overflow:hidden}.bar i{display:block;height:100%;background:linear-gradient(90deg,#7c3aed,#22d3ee)}code{color:#c4b5fd}.card{border:1px solid #2a3655;border-radius:10px;padding:10px;margin:8px 0;background:#101827}.ok{color:#6ee7b7}.warn{color:#fcd34d}.info{color:#93c5fd}</style>'
            '<h1>' + html.escape(title) + '</h1>' + ('<p>' + html.escape(subtitle) + '</p>' if subtitle else '') + inner)


def context_html(data):
    total = max(1, int(data.get('total_chars') or 1))
    rows = []
    for row in data.get('largest', [])[:20]:
        pct = min(100, row.get('chars', 0) * 100 / total)
        rows.append('<div class="row"><b>#' + str(row.get('index')) + ' ' + html.escape(str(row.get('role'))) + '</b> · ' + str(row.get('chars', 0)) + ' chars / ~' + str(row.get('estimated_tokens', 0)) + ' tokens<div class="bar"><i style="width:' + format(pct, '.1f') + '%"></i></div><p>' + html.escape(row.get('preview', '')) + '</p></div>')
    roles = ''.join('<div class="card"><b>' + html.escape(str(role)) + '</b><br>' + str(chars) + ' chars</div>' for role, chars in sorted((data.get('by_role') or {}).items()))
    return _panel_html('Conversation context heatmap', '<div class="grid">' + roles + '</div>' + ''.join(rows), data.get('recommendation', ''))


def context_heatmap(chat):
    messages = chat.get('messages', []) if isinstance(chat, dict) else []
    rows = []
    total = 0
    for index, message in enumerate(messages):
        text = message_text(message.get('content'))
        tool_chars = len(json.dumps(message.get('tool_calls') or [], ensure_ascii=False))
        chars = len(text) + tool_chars
        total += chars
        rows.append({'index': index, 'role': message.get('role'), 'chars': chars, 'estimated_tokens': chars // 4,
                     'preview': re.sub(r'\s+', ' ', text)[:160], 'tool_calls': len(message.get('tool_calls') or [])})
    rows.sort(key=lambda x: x['chars'], reverse=True)
    buckets = Counter()
    for row in rows:
        buckets[row['role'] or 'unknown'] += row['chars']
    result = {'total_chars': total, 'estimated_tokens': total // 4, 'largest': rows[:30], 'by_role': dict(buckets),
            'recommendation': 'Compact or branch when the largest old tool outputs are no longer needed; screenshots are represented as compact placeholders in model context.'}
    result['html_document'] = context_html(result)
    return result


def bookmarks_path():
    from .store import DATA
    return DATA / 'semantic-bookmarks.json'


def _load_bookmarks():
    try:
        return json.loads(bookmarks_path().read_text('utf-8'))
    except Exception:
        return {'bookmarks': []}


def _save_bookmarks(data):
    path = bookmarks_path()
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), 'utf-8')
    tmp.replace(path)


def add_bookmark(chat_id, text, *, kind='decision', artifact='', message_index=None):
    text = ' '.join(str(text or '').split())
    if not text:
        raise ValueError('Bookmark text is required')
    data = _load_bookmarks()
    row = {'id': hashlib.sha256((str(time.time()) + text).encode()).hexdigest()[:12], 'chat_id': str(chat_id), 'text': text[:2000],
           'kind': str(kind)[:60], 'artifact': str(artifact)[:1000], 'message_index': message_index, 'created_at': time.time()}
    data['bookmarks'].insert(0, row)
    data['bookmarks'] = data['bookmarks'][:1000]
    _save_bookmarks(data)
    return row


def search_bookmarks(query='', chat_id=''):
    query = str(query or '').lower()
    rows = []
    for row in _load_bookmarks()['bookmarks']:
        if chat_id and row.get('chat_id') != chat_id:
            continue
        hay = (row.get('text', '') + ' ' + row.get('artifact', '') + ' ' + row.get('kind', '')).lower()
        score = sum(1 for term in re.findall(r'\w{3,}', query) if term in hay) if query else 1
        if score:
            rows.append(row | {'score': score})
    rows.sort(key=lambda x: (x['score'], x['created_at']), reverse=True)
    return rows


def memory_cards():
    from .store import memory
    rows = []
    for key, value in sorted(memory().items()):
        try:
            parsed = json.loads(value)
        except Exception:
            parsed = value
        rows.append({'key': key, 'value': parsed, 'chars': len(value), 'updated': None,
                     'kind': 'json' if isinstance(parsed, (dict, list)) else 'text'})
    return {'count': len(rows), 'cards': rows}


def save_memory_card(key, value):
    from .store import memory
    if not str(key).strip():
        raise ValueError('Memory key is required')
    if not isinstance(value, str):
        value = json.dumps(value, ensure_ascii=False)
    memory(str(key), value)
    return {'key': str(key), 'saved': True}


def detect_runbook_commands(workspace):
    root = Path(workspace)
    rows = []
    package = root / 'package.json'
    if package.is_file():
        try:
            scripts = (json.loads(package.read_text('utf-8')).get('scripts') or {})
            for name in ('dev', 'start', 'build', 'test', 'lint'):
                if name in scripts:
                    rows.append({'phase': name, 'command': 'npm run ' + name, 'source': 'package.json'})
        except Exception:
            pass
    if (root / 'pyproject.toml').is_file() or (root / 'pytest.ini').is_file() or (root / 'tests').is_dir():
        rows.append({'phase': 'test', 'command': '.venv\\Scripts\\python -m pytest -q' if (root / '.venv').is_dir() else 'python -m pytest -q', 'source': 'python project'})
    if (root / 'web' / 'app.js').is_file():
        rows.append({'phase': 'static-check', 'command': 'node --check web/app.js', 'source': 'McCode convention'})
    if (root / 'Build-McCode.ps1').is_file():
        rows.append({'phase': 'build', 'command': '.\\Build-McCode.ps1 -Install', 'source': 'McCode build script'})
    if not rows:
        rows.append({'phase': 'inspect', 'command': 'Read README/project manifests and identify the verification command before editing', 'source': 'fallback'})
    return rows


def generate_runbook(workspace, *, write=True):
    root = Path(workspace)
    commands = detect_runbook_commands(root)
    lines = [f'# Operational runbook — {root.name}', '', 'Generated from current project manifests. Re-run the generator after changing scripts or tooling.', '',
             '## Setup', '', '- Confirm the correct project folder and branch before work.', '- Preserve unrelated local changes.', '',
             '## Routine commands', '']
    for row in commands:
        lines.append(f"- **{row['phase']}**: `{row['command']}` _(source: {row['source']})_")
    lines += ['', '## Recovery', '',
              '- If a run is interrupted, inspect saved chat events and workspace checkpoints before retrying.',
              '- Restore one reviewed file at a time through workspace history; do not broad-restore unknown user work.',
              '- If dependencies or tools fail, capture the exact command, exit code and first error before changing versions.', '',
              '## Release evidence', '',
              '- Record version, git diff summary, tests, artifacts, screenshots/proof capsules and rollback notes.', '']
    text = '\n'.join(lines)
    path = core_root(root) / 'RUNBOOK.md'
    if write:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, 'utf-8')
    return {'path': str(path) if write else '', 'commands': commands, 'text': text}


def model_log_tail(limit=300):
    from .store import DATA
    path = DATA / 'logs' / 'model-requests.jsonl'
    rows = []
    try:
        lines = path.read_text('utf-8', errors='replace').splitlines()[-limit:]
    except OSError:
        return []
    for line in lines:
        try:
            rows.append(json.loads(line))
        except ValueError:
            pass
    return rows


def resilience_center(cfg=None, runs=None):
    from .store import config
    from . import chat_queue
    cfg = cfg or config()
    logs = model_log_tail()
    failures = [x for x in logs if x.get('status') and int(x.get('status') or 0) >= 400 or x.get('error')]
    providers = []
    for provider in cfg.get('providers', []):
        provider_logs = [x for x in logs if x.get('provider') == provider.get('id')]
        failures_for = [x for x in provider_logs if x.get('error') or int(x.get('status') or 0) >= 400]
        providers.append({'id': provider.get('id'), 'base_url_host': re.sub(r'^https?://([^/]+).*', r'\1', str(provider.get('base_url', ''))),
                          'recent_requests': len(provider_logs), 'recent_failures': len(failures_for),
                          'status': 'degraded' if failures_for else 'unknown' if not provider_logs else 'healthy'})
    active = []
    for run_id, run in (runs or {}).items():
        active.append({'run_id': run_id, 'chat_id': run.get('chat_id'), 'done': run.get('task').done() if run.get('task') else None,
                       'workspace': run.get('workspace'), 'harness2': run.get('harness2')})
    queues = []
    try:
        active_chats = {row.get('chat_id') for row in active if row.get('chat_id') and row.get('done') is False}
        with chat_queue.db() as conn:
            for row in conn.execute('SELECT chat_id, kind, COUNT(*) AS pending, MIN(position) AS oldest_position FROM pending_messages WHERE state="pending" GROUP BY chat_id, kind ORDER BY pending DESC LIMIT 100'):
                item = dict(row)
                item['state'] = 'active' if item.get('chat_id') in active_chats else 'possibly-stale-no-active-run'
                queues.append(item)
    except Exception as exc:
        queues = [{'error': str(exc)[:300]}]
    return {'providers': providers, 'recent_failures': failures[-20:], 'active_runs': active, 'pending_queues': queues,
            'offline_queue_hint': 'Use Collaboration offline queue for prompts drafted during provider outages.',
            'recovery_actions': ['test one selected profile with /api/ping before retrying a long run', 'inspect model request log for TLS/rate-limit pattern', 'resume durable chat queue after provider recovery', 'inspect possibly-stale queued messages before discarding or retrying them']}


def workspace_health(workspace):
    root = Path(workspace)
    result = {'workspace': str(root), 'exists': root.is_dir(), 'checks': [], 'large_files': [], 'git': {}, 'backups': {}}
    if not root.is_dir():
        return result
    try:
        status = subprocess.run(['git', 'status', '--short'], cwd=root, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=8)
        result['git'] = {'is_repo': status.returncode == 0, 'changed_lines': len(status.stdout.splitlines()) if status.returncode == 0 else 0,
                         'output': status.stdout[:4000]}
    except Exception as exc:
        result['git'] = {'is_repo': False, 'error': str(exc)}
    files = 0
    bytes_total = 0
    for folder, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d not in {'.git', '.venv', 'venv', 'node_modules', '__pycache__', 'dist', 'build'}]
        for name in names:
            path = Path(folder) / name
            try:
                size = path.stat().st_size
            except OSError:
                continue
            files += 1
            bytes_total += size
            if size > 50 * 1024 * 1024:
                result['large_files'].append({'path': str(path.relative_to(root)), 'bytes': size})
            if files > 30000:
                break
        if files > 30000:
            break
    backup_index = root / 'backup' / 'index.json'
    backup_age = None
    if backup_index.is_file():
        backup_age = round(time.time() - backup_index.stat().st_mtime, 1)
    result['files_scanned'] = files
    result['bytes_scanned'] = bytes_total
    result['backups'] = {'present': backup_index.is_file(), 'age_seconds': backup_age}
    dependency_info = {'count': 0, 'warnings': []}
    try:
        from .insights import dependency_scan
        scanned = dependency_scan(root)
        dependency_info = {'count': scanned.get('count', 0), 'warnings': scanned.get('warnings', [])}
    except Exception as exc:
        dependency_info['error'] = str(exc)
    result['dependencies'] = dependency_info
    result['checks'] = [
        {'name': 'git working tree', 'status': 'ok' if result['git'].get('is_repo') else 'info', 'detail': f"{result['git'].get('changed_lines', 0)} changed entries"},
        {'name': 'large files', 'status': 'warn' if result['large_files'] else 'ok', 'detail': str(len(result['large_files']))},
        {'name': 'workspace checkpoints', 'status': 'ok' if backup_index.is_file() else 'warn', 'detail': 'present' if backup_index.is_file() else 'no checkpoint index yet'},
        {'name': 'test surface', 'status': 'ok' if (root / 'tests').is_dir() or list(root.glob('test_*.py')) else 'warn', 'detail': 'tests found' if (root / 'tests').is_dir() else 'no obvious tests directory'},
        {'name': 'dependency hygiene', 'status': 'warn' if dependency_info.get('warnings') else 'ok', 'detail': f"{dependency_info.get('count', 0)} dependencies / {len(dependency_info.get('warnings') or [])} warnings"}]
    result['score'] = max(0, 100 - 12 * sum(1 for x in result['checks'] if x['status'] == 'warn'))
    cards = ''.join('<div class="card"><b class="' + html.escape(x['status']) + '">' + html.escape(x['name']) + '</b><p>' + html.escape(str(x['detail'])) + '</p></div>' for x in result['checks'])
    large = ''.join('<code>' + html.escape(x['path']) + '</code> ' + str(x['bytes']) + ' bytes<br>' for x in result.get('large_files', [])[:30])
    result['html_document'] = _panel_html('Workspace health · ' + str(result['score']) + '/100', cards + ('<h2>Large files</h2>' + large if large else ''), str(root))
    return result


def package_release(workspace, *, version='', notes='', include_capsules=True):
    root = Path(workspace)
    version = re.sub(r'[^A-Za-z0-9_.-]+', '-', version or time.strftime('%Y%m%d-%H%M%S'))
    outdir = core_root(root) / 'release-packages' / version
    outdir.mkdir(parents=True, exist_ok=True)
    runbook = generate_runbook(root)
    release_notes = ['# Release ' + version, '', notes or 'Fill in user-facing notes before publication.', '', '## Verification checklist', '',
                     '- [ ] Tests/build commands run and outputs attached', '- [ ] Git diff reviewed', '- [ ] Artifacts scanned for unintended credentials', '- [ ] Rollback plan written', '']
    (outdir / 'RELEASE_NOTES.md').write_text('\n'.join(release_notes), 'utf-8')
    health = workspace_health(root)
    (outdir / 'workspace-health.json').write_text(json.dumps(health, indent=2), 'utf-8')
    capsule_files = []
    if include_capsules:
        caproot = root / '.mccode' / 'capsules'
        for path in caproot.glob('*.mcapsule') if caproot.is_dir() else []:
            target = outdir / path.name
            shutil.copy2(path, target)
            capsule_files.append(str(target))
    zip_path = outdir.with_suffix('.zip')
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as archive:
        for path in outdir.rglob('*'):
            if path.is_file():
                archive.write(path, path.relative_to(outdir).as_posix())
    return {'directory': str(outdir), 'archive': str(zip_path), 'bytes': zip_path.stat().st_size,
            'capsules': capsule_files, 'runbook': runbook['path'], 'checklist': 'Review notes and verification before any publication; packaging is not publishing.'}


def generate_skill(workspace, name, description, workflow, *, trigger=''):
    """Generate a versioned reusable McCode skill package."""
    slug = re.sub(r'[^a-z0-9]+', '-', str(name).lower()).strip('-')
    if not slug:
        raise ValueError('Skill name is required')
    root = core_root(workspace) / 'generated-skills' / slug
    root.mkdir(parents=True, exist_ok=True)
    trigger_line = trigger or f'when the user asks for {name}'
    skill = f'''---
name: {slug}
description: {description or 'Reusable workflow generated by McCode'}
---

# {name}

Use this skill {trigger_line}.

## Workflow

{workflow or '1. Inspect the current project state.\n2. Perform the bounded workflow.\n3. Verify with concrete evidence.'}

## Verification

- The workflow names its inputs, outputs and verification evidence.
- Stop and report when required local tools or files are absent.
'''
    test = f'''# Test expectations for {slug}

- Trigger phrase routes to this skill.
- Workflow contains explicit verification.
- No credentials or machine-local absolute paths are embedded.
'''
    (root / 'SKILL.md').write_text(skill, 'utf-8')
    (root / 'TEST.md').write_text(test, 'utf-8')
    (root / 'skill.json').write_text(json.dumps({'name': slug, 'version': 1, 'created_at': time.time(), 'description': description}, indent=2), 'utf-8')
    return {'path': str(root), 'files': [str(root / 'SKILL.md'), str(root / 'TEST.md'), str(root / 'skill.json')],
            'install_note': 'Review the generated skill, then copy it into the active skills library when satisfied.'}
