"""Proof capsules: tamper-evident proof packages for agent work.

A capsule is deliberately local and inspectable.  It does not claim perfect
non-repudiation; it proves what this harness observed, detects later edits to
its ledger, preserves pre-edit evidence when McCode performs the edit, and
packages executable checks so another person can independently replay them.
"""
from __future__ import annotations

import base64
import hashlib
import html
import json
import os
import shutil
import threading
import time
import re
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

EXCLUDED_DIRS = {'.git', '.hg', '.svn', 'node_modules', '.venv', 'venv', '__pycache__',
                 '.pytest_cache', 'dist', 'build', 'backup', '.mccode', '.idea', '.vscode'}
MAX_FILES = 5000
MAX_FILE_BYTES = 12 * 1024 * 1024
MAX_SCAN_BYTES = 250 * 1024 * 1024
_LOCK = threading.RLock()


def utcnow():
    return datetime.now(timezone.utc).isoformat()


def canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def file_hash(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def _safe_rel(workspace: Path, path: str | Path) -> str:
    p = Path(path)
    if p.is_absolute():
        rel = p.resolve().relative_to(workspace.resolve())
    else:
        rel = p
    if any(part in ('', '.') for part in rel.parts) or '..' in rel.parts:
        raise ValueError('Capsule paths must stay inside the workspace')
    return rel.as_posix()


def scan_manifest(workspace: str | Path, *, max_files=MAX_FILES, max_bytes=MAX_SCAN_BYTES):
    """Return a bounded file hash manifest and honest coverage statistics."""
    root = Path(workspace).resolve()
    files = {}
    skipped = []
    scanned_bytes = 0
    scanned_files = 0
    started = time.perf_counter()
    for folder, dirs, names in os.walk(root, followlinks=False):
        dirs[:] = [d for d in dirs if d not in EXCLUDED_DIRS and not d.startswith('.git')]
        for name in names:
            path = Path(folder) / name
            try:
                rel = path.relative_to(root).as_posix()
                stat = path.stat()
            except (OSError, ValueError):
                continue
            if scanned_files >= max_files or scanned_bytes + stat.st_size > max_bytes:
                skipped.append({'path': rel, 'reason': 'scan budget reached', 'size': stat.st_size})
                continue
            if stat.st_size > MAX_FILE_BYTES:
                skipped.append({'path': rel, 'reason': 'file exceeds hash size limit', 'size': stat.st_size})
                continue
            try:
                digest = file_hash(path)
            except OSError as exc:
                skipped.append({'path': rel, 'reason': str(exc), 'size': stat.st_size})
                continue
            files[rel] = {'sha256': digest, 'size': stat.st_size, 'mtime': int(stat.st_mtime)}
            scanned_files += 1
            scanned_bytes += stat.st_size
    coverage = {'files': scanned_files, 'bytes': scanned_bytes, 'skipped': skipped[:200],
                'skipped_count': len(skipped), 'duration_ms': round((time.perf_counter() - started) * 1000, 1),
                'excluded_directories': sorted(EXCLUDED_DIRS)}
    return files, coverage


def diff_manifests(before, after):
    before = before or {}
    after = after or {}
    added = sorted(path for path in after if path not in before)
    removed = sorted(path for path in before if path not in after)
    modified = sorted(path for path in after if path in before and after[path].get('sha256') != before[path].get('sha256'))
    return {'added': added, 'removed': removed, 'modified': modified,
            'count': len(added) + len(removed) + len(modified)}


class CapsuleStore:
    def __init__(self, workspace: str | Path):
        self.workspace = Path(workspace).resolve()
        self.root = self.workspace / '.mccode' / 'capsules'

    def _dir(self, capsule_id: str) -> Path:
        if not isinstance(capsule_id, str) or not capsule_id or any(c not in '0123456789abcdef-' for c in capsule_id):
            raise ValueError('Invalid capsule id')
        path = self.root / capsule_id
        if not path.is_dir():
            raise KeyError('Capsule not found: ' + capsule_id)
        return path

    def _meta_path(self, capsule_id):
        return self._dir(capsule_id) / 'capsule.json'

    def _load(self, capsule_id):
        return json.loads(self._meta_path(capsule_id).read_text('utf-8'))

    def _save(self, capsule_id, meta):
        path = self._meta_path(capsule_id)
        tmp = path.with_suffix('.tmp')
        tmp.write_text(json.dumps(meta, ensure_ascii=False, indent=2), 'utf-8')
        tmp.replace(path)

    def list(self):
        rows = []
        if not self.root.is_dir():
            return rows
        for path in sorted(self.root.iterdir(), reverse=True):
            meta = path / 'capsule.json'
            if not meta.is_file():
                continue
            try:
                value = json.loads(meta.read_text('utf-8'))
            except (OSError, ValueError):
                continue
            value['dir'] = str(path)
            rows.append(value)
        return rows

    def start(self, task: str, *, chat_id='', run_id='', capture=True):
        if not self.workspace.is_dir():
            raise ValueError('Capsule workspace does not exist')
        capsule_id = datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S') + '-' + hashlib.sha256(os.urandom(16)).hexdigest()[:10]
        path = self.root / capsule_id
        path.mkdir(parents=True, exist_ok=False)
        before, coverage = scan_manifest(self.workspace) if capture else ({}, {'files': 0, 'bytes': 0, 'skipped': [], 'skipped_count': 0, 'duration_ms': 0})
        meta = {
            'id': capsule_id, 'version': 1, 'task': task[:4000], 'status': 'active',
            'created_at': utcnow(), 'workspace': str(self.workspace), 'chat_id': chat_id, 'run_id': run_id,
            'before': before, 'coverage_before': coverage, 'events': 0,
        }
        (path / 'capsule.json').write_text(json.dumps(meta, ensure_ascii=False, indent=2), 'utf-8')
        (path / 'ledger.jsonl').write_text('', 'utf-8')
        (path / 'preedit').mkdir()
        (path / 'visual').mkdir()
        (path / 'README.md').write_text('''# Reality Capsule

This directory/export is a local evidence package. `ledger.jsonl` is hash-chained; `proof-report.md` summarizes the evidence; `replay.py` contains recorded executable checks for human review before any rerun.

Verification procedure:

1. Do not trust the summary alone. Inspect `proof-report.md`, changed-file evidence and executable checks.
2. Run capsule verification in McCode² or recompute the chain: each ledger row hash covers the previous hash, event type and canonical payload.
3. Review `replay.py` before running it. It replays shell/Python checks in the original workspace context and is not a sandbox.
4. A valid chain proves what this machine recorded, not that external services stayed unchanged or that the work is correct in every environment.
''', 'utf-8')
        self.event(capsule_id, 'capsule_started', {'task': task[:500], 'coverage': coverage}, meta=meta)
        return self.get(capsule_id)

    def get(self, capsule_id):
        meta = self._load(capsule_id)
        verification = self.verify(capsule_id, quick=True)
        meta['chain_valid'] = verification['valid']
        meta['chain_errors'] = verification['errors']
        meta['path'] = str(self._dir(capsule_id))
        return meta

    def event(self, capsule_id, kind: str, payload=None, *, meta=None):
        payload = payload if isinstance(payload, (dict, list, str, int, float, bool)) or payload is None else {'text': str(payload)}
        with _LOCK:
            meta = meta or self._load(capsule_id)
            directory = self._dir(capsule_id)
            ledger = directory / 'ledger.jsonl'
            lines = ledger.read_text('utf-8').splitlines() if ledger.is_file() else []
            previous = ''
            if lines:
                try:
                    previous = json.loads(lines[-1]).get('hash', '')
                except ValueError:
                    previous = ''
            entry = {'seq': len(lines) + 1, 'time': utcnow(), 'type': str(kind)[:120],
                     'payload': payload, 'prev': previous}
            entry['hash'] = sha256_bytes(canonical(entry))
            with ledger.open('a', encoding='utf-8') as out:
                out.write(json.dumps(entry, ensure_ascii=False, separators=(',', ':')) + '\n')
            meta['events'] = len(lines) + 1
            meta['updated_at'] = utcnow()
            self._save(capsule_id, meta)
            return entry

    def capture_pre_edit(self, capsule_id, path):
        """Preserve a file once, immediately before McCode edits it."""
        rel = _safe_rel(self.workspace, path)
        directory = self._dir(capsule_id)
        key = hashlib.sha256(rel.encode('utf-8')).hexdigest()
        target = directory / 'preedit' / key
        if target.exists():
            return {'path': rel, 'captured': False, 'reason': 'already captured'}
        source = self.workspace / rel
        if not source.is_file():
            (directory / 'preedit' / (key + '.missing')).write_text('', 'utf-8')
            state = 'missing'
        elif source.stat().st_size <= MAX_FILE_BYTES:
            shutil.copy2(source, target)
            state = 'captured'
        else:
            (directory / 'preedit' / (key + '.too-large')).write_text(str(source.stat().st_size), 'utf-8')
            state = 'too-large'
        self.event(capsule_id, 'preedit_capture', {'path': rel, 'state': state})
        return {'path': rel, 'captured': state == 'captured', 'state': state}

    def attach_visual(self, capsule_id, image_path, label='evidence'):
        source = Path(image_path)
        if not source.is_file():
            raise ValueError('Visual evidence file does not exist')
        if source.suffix.lower() not in ('.png', '.jpg', '.jpeg', '.webp', '.gif'):
            raise ValueError('Visual evidence must be png, jpeg, webp or gif')
        directory = self._dir(capsule_id)
        safe_label = ''.join(c if c.isalnum() or c in '-_' else '-' for c in label)[:60] or 'evidence'
        target = directory / 'visual' / (safe_label + source.suffix.lower())
        shutil.copy2(source, target)
        self.event(capsule_id, 'visual_evidence', {'label': label, 'file': target.name, 'bytes': target.stat().st_size})
        return {'attached': str(target)}

    def attach_visual_data_url(self, capsule_id, data_url, label='agent-screenshot'):
        """Attach a data-url screenshot produced by an agent GUI/browser tool."""
        match = re.fullmatch(r'data:image/(png|jpeg|webp|gif);base64,([A-Za-z0-9+/=]+)', str(data_url or ''), re.I)
        if not match:
            raise ValueError('Visual data URL must be png, jpeg, webp or gif base64')
        raw = base64.b64decode(re.sub(r'\s+', '', match.group(2)), validate=True)
        if not raw or len(raw) > 24 * 1024 * 1024:
            raise ValueError('Visual evidence must be between 1 byte and 24 MB')
        directory = self._dir(capsule_id) / 'visual'
        existing = len(list(directory.glob(label + '-*')))
        suffix = '.jpg' if match.group(1).lower() == 'jpeg' else '.' + match.group(1).lower()
        target = directory / f'{label}-{existing + 1:03d}{suffix}'
        target.write_bytes(raw)
        self.event(capsule_id, 'visual_evidence', {'label': label, 'file': target.name, 'bytes': len(raw), 'origin': 'agent-tool'})
        return {'attached': str(target), 'bytes': len(raw)}

    def record_check(self, capsule_id, check):
        if not isinstance(check, dict):
            raise ValueError('Check evidence must be an object')
        allowed = {'tool', 'command', 'arguments', 'exit_code', 'output', 'duration_ms', 'passed', 'error'}
        clean = {key: check.get(key) for key in allowed if key in check}
        if 'output' in clean:
            clean['output'] = str(clean['output'])[-12000:]
        return self.event(capsule_id, 'executable_check', clean)

    def finish(self, capsule_id, *, result='', status='completed', checks=None):
        after, coverage = scan_manifest(self.workspace)
        meta = self._load(capsule_id)
        diff = diff_manifests(meta.get('before') or {}, after)
        checks = list(checks or [])
        for check in checks:
            self.record_check(capsule_id, check)
            meta = self._load(capsule_id)
        meta.update({'status': status, 'finished_at': utcnow(), 'after': after,
                     'coverage_after': coverage, 'diff': diff, 'result': str(result)[-12000:]})
        meta['trust'] = self.trust_score(capsule_id, meta=meta)
        self._save(capsule_id, meta)
        self.event(capsule_id, 'capsule_finished', {'status': status, 'diff': diff, 'trust': meta['trust']})
        self.write_report(capsule_id)
        self.write_html_report(capsule_id)
        self.write_replay(capsule_id)
        return self.get(capsule_id)

    def _entries(self, capsule_id):
        ledger = self._dir(capsule_id) / 'ledger.jsonl'
        rows = []
        if ledger.is_file():
            for line in ledger.read_text('utf-8').splitlines():
                if line.strip():
                    rows.append(json.loads(line))
        return rows

    def verify(self, capsule_id, *, quick=False):
        try:
            entries = self._entries(capsule_id)
        except (KeyError, OSError, ValueError) as exc:
            return {'valid': False, 'errors': [str(exc)], 'entries': 0}
        errors = []
        previous = ''
        for expected, entry in enumerate(entries, 1):
            if entry.get('seq') != expected:
                errors.append(f'ledger sequence gap at {expected}')
            if entry.get('prev') != previous:
                errors.append(f'ledger chain break at {expected}')
            clone = dict(entry)
            digest = clone.pop('hash', None)
            if sha256_bytes(canonical(clone)) != digest:
                errors.append(f'ledger hash mismatch at {expected}')
            previous = str(digest or '')
        if not entries:
            errors.append('ledger is empty')
        if not quick:
            try:
                meta = self._load(capsule_id)
                if meta.get('status') != 'active' and not (self._dir(capsule_id) / 'proof-report.md').is_file():
                    errors.append('proof report missing')
                    # proof report is generated after the final event; absence is evidence damage, not chain damage.
            except Exception as exc:
                errors.append(str(exc))
        return {'valid': not errors, 'errors': errors, 'entries': len(entries), 'tip': previous}

    def trust_score(self, capsule_id, *, meta=None):
        meta = meta or self._load(capsule_id)
        verification = self.verify(capsule_id, quick=True)
        entries = self._entries(capsule_id)
        checks = [e.get('payload') for e in entries if e.get('type') == 'executable_check']
        check_points = 0
        if checks:
            passed = sum(1 for c in checks if c.get('passed') is True or c.get('exit_code') == 0)
            check_points = round(25 * passed / len(checks))
        diff = meta.get('diff') or {}
        file_points = 15 if diff.get('count') or meta.get('status') == 'completed' else 5
        preedit_points = 10 if any(e.get('type') == 'preedit_capture' for e in entries) or not diff.get('modified') else 4
        visual_points = 10 if any(e.get('type') == 'visual_evidence' for e in entries) else 0
        replay_points = 10 if checks else 4
        score = (30 if verification['valid'] else 0) + check_points + file_points + preedit_points + visual_points + replay_points
        return {'score': min(100, int(score)), 'chain_points': 30 if verification['valid'] else 0,
                'check_points': check_points, 'file_points': file_points,
                'preedit_points': preedit_points, 'visual_points': visual_points,
                'replay_points': replay_points, 'checks': len(checks)}

    def write_report(self, capsule_id):
        meta = self._load(capsule_id)
        entries = self._entries(capsule_id)
        verification = self.verify(capsule_id, quick=True)
        trust = meta.get('trust') or self.trust_score(capsule_id, meta=meta)
        checks = [e['payload'] for e in entries if e.get('type') == 'executable_check']
        usage_events = [e.get('payload') or {} for e in entries if e.get('type') == 'agent_usage']
        prompt_tokens = sum(int((x.get('usage') or {}).get('prompt_tokens') or 0) for x in usage_events)
        completion_tokens = sum(int((x.get('usage') or {}).get('completion_tokens') or 0) for x in usage_events)
        total_tokens = sum(int((x.get('usage') or {}).get('total_tokens') or 0) for x in usage_events) or prompt_tokens + completion_tokens
        estimated_cost = sum(float(x.get('estimated_cost_usd') or 0) for x in usage_events)
        visuals = [(e.get('payload') or {}) for e in entries if e.get('type') == 'visual_evidence']
        lines = [
            f"# Reality Capsule {capsule_id}", '',
            f"- Task: {meta.get('task', '')}",
            f"- Status: {meta.get('status', '')}",
            f"- Started: {meta.get('created_at', '')}",
            f"- Finished: {meta.get('finished_at', 'active')}",
            f"- Evidence chain: {'valid' if verification['valid'] else 'INVALID'} ({verification['entries']} events)",
            f"- Chain tip: `{verification.get('tip', '')}`",
            f"- Trust score: {trust.get('score', 0)}/100", '',
            '## Trust breakdown', '',
            f"- Hash-chain integrity: {trust.get('chain_points', 0)}/30",
            f"- Executable check evidence: {trust.get('check_points', 0)}/25 across {trust.get('checks', 0)} check(s)",
            f"- Workspace diff evidence: {trust.get('file_points', 0)}/15",
            f"- Pre-edit capture evidence: {trust.get('preedit_points', 0)}/10",
            f"- Visual evidence: {trust.get('visual_points', 0)}/10",
            f"- Replayability evidence: {trust.get('replay_points', 0)}/10", '',
            '## Model usage recorded in capsule', '',
            f"- Tokens: {total_tokens:,} total ({prompt_tokens:,} prompt / {completion_tokens:,} completion)",
            f"- Estimated provider cost: ${estimated_cost:.6f}" if estimated_cost else '- Estimated provider cost: unavailable for at least one model event', '',
            '## File changes', '']
        diff = meta.get('diff') or {}
        for key, label in (('added', 'Added'), ('modified', 'Modified'), ('removed', 'Removed')):
            values = diff.get(key) or []
            lines.append(f'- {label}: {len(values)}' + ((' — ' + ', '.join(f'`{x}`' for x in values[:30])) if values else ''))
        lines += ['', '## Visual evidence', '']
        if visuals:
            for visual in visuals:
                lines.append(f"- `{visual.get('file', 'visual')}` — {visual.get('bytes', 0)} bytes, {visual.get('origin', 'attached')} evidence")
        else:
            lines.append('No screenshot/visual evidence was attached.')
        lines += ['', '## Result excerpt', '', str(meta.get('result') or 'No final result text was recorded.')[:2500], '']
        lines += ['', '## Executable checks', '']
        if checks:
            for check in checks:
                state = 'passed' if check.get('passed') is True or check.get('exit_code') == 0 else 'failed/unknown'
                lines.append(f"- `{check.get('command') or check.get('tool') or 'check'}` — {state}, exit `{check.get('exit_code', 'n/a')}`")
        else:
            lines.append('No executable checks were recorded. Treat completion claims as unverified.')
        coverage_before = meta.get('coverage_before') or {}
        coverage_after = meta.get('coverage_after') or {}
        lines += ['', '## Coverage and verification procedure', '',
                  f"- Before scan: {coverage_before.get('files', 0)} files / {coverage_before.get('bytes', 0)} bytes; skipped {coverage_before.get('skipped_count', 0)}",
                  f"- After scan: {coverage_after.get('files', 0)} files / {coverage_after.get('bytes', 0)} bytes; skipped {coverage_after.get('skipped_count', 0)}",
                  '- Verify the chain before trusting the report: recompute every ledger hash and compare the final tip above.',
                  "- Inspect `replay.py` before running it; recorded commands execute with the reviewer's local permissions.",
                  '', '## Limits', '',
                  'This capsule proves what McCode observed locally. It is not an operating-system sandbox, a trusted-third-party signature, a complete record of model hidden context, or proof that external services did not change. A determined local attacker can rewrite evidence; compare chain tips captured outside the workspace for stronger tamper evidence.']
        target = self._dir(capsule_id) / 'proof-report.md'
        target.write_text('\n'.join(lines), 'utf-8')
        return target

    def _visual_data_uri(self, capsule_id, name, *, max_edge=1100, max_bytes=430000):
        """Return a bounded embedded representation of visual evidence for the standalone report."""
        safe = Path(str(name or '')).name
        if not safe or safe != str(name or ''):
            return ''
        target = self._dir(capsule_id) / 'visual' / safe
        if not target.is_file() or target.suffix.lower() not in ('.png', '.jpg', '.jpeg', '.webp', '.gif'):
            return ''
        raw = target.read_bytes()
        mime = {'png': 'image/png', 'jpg': 'image/jpeg', 'jpeg': 'image/jpeg', 'webp': 'image/webp', 'gif': 'image/gif'}[target.suffix.lower().lstrip('.')]
        if len(raw) <= max_bytes:
            return 'data:' + mime + ';base64,' + base64.b64encode(raw).decode('ascii')
        try:
            import io
            from PIL import Image
            with Image.open(target) as image:
                image = image.convert('RGB')
                image.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS)
                for quality in (78, 64, 48):
                    output = io.BytesIO()
                    image.save(output, 'JPEG', quality=quality, optimize=True)
                    raw = output.getvalue()
                    if len(raw) <= max_bytes:
                        break
            return 'data:image/jpeg;base64,' + base64.b64encode(raw).decode('ascii')
        except Exception:
            return ''

    def write_html_report(self, capsule_id):
        """Write a standalone, shareable proof report with embedded visual evidence."""
        meta = self._load(capsule_id)
        entries = self._entries(capsule_id)
        verification = self.verify(capsule_id, quick=True)
        trust = meta.get('trust') or self.trust_score(capsule_id, meta=meta)
        checks = [e.get('payload') or {} for e in entries if e.get('type') == 'executable_check']
        usage_events = [e.get('payload') or {} for e in entries if e.get('type') == 'agent_usage']
        prompt_tokens = sum(int((x.get('usage') or {}).get('prompt_tokens') or 0) for x in usage_events)
        completion_tokens = sum(int((x.get('usage') or {}).get('completion_tokens') or 0) for x in usage_events)
        total_tokens = sum(int((x.get('usage') or {}).get('total_tokens') or 0) for x in usage_events) or prompt_tokens + completion_tokens
        estimated_cost = sum(float(x.get('estimated_cost_usd') or 0) for x in usage_events)
        visuals = [(e.get('payload') or {}) for e in entries if e.get('type') == 'visual_evidence']
        diff = meta.get('diff') or {}
        esc = html.escape
        status_class = 'ok' if verification['valid'] else 'bad'
        trust_rows = ''.join(
            f'<div><span>{esc(label)}</span><b>{int(trust.get(key, 0))}/{maximum}</b></div><progress max="{maximum}" value="{int(trust.get(key, 0))}"></progress>'
            for label, key, maximum in (
                ('Hash-chain integrity', 'chain_points', 30), ('Executable checks', 'check_points', 25),
                ('Workspace diff evidence', 'file_points', 15), ('Pre-edit capture evidence', 'preedit_points', 10),
                ('Visual evidence', 'visual_points', 10), ('Replayability evidence', 'replay_points', 10)))
        change_bits = []
        for key, label in (('added', 'Added'), ('modified', 'Modified'), ('removed', 'Removed')):
            values = diff.get(key) or []
            omitted = '<p>Additional paths omitted from this visual summary; inspect meta.json.</p>' if len(values) > 80 else ''
            change_bits.append(f'<section class="panel"><h3>{label} <span>{len(values)}</span></h3>' + ''.join(f'<code>{esc(str(x))}</code>' for x in values[:80]) + omitted + '</section>')
        visual_cards = []
        for index, visual in enumerate(visuals[:10], 1):
            uri = self._visual_data_uri(capsule_id, visual.get('file', ''))
            image = f'<img src="{uri}" alt="Visual evidence {index}">' if uri else '<p class="warn">Visual file unavailable or too large to embed; inspect the capsule visual directory.</p>'
            caption = esc(str(visual.get('label') or visual.get('file') or 'evidence'))
            visual_cards.append(f'<figure>{image}<figcaption>{caption} · {int(visual.get("bytes") or 0):,} bytes · {esc(str(visual.get("origin") or "attached"))}</figcaption></figure>')
        if len(visuals) > 10:
            visual_cards.append(f'<p>{len(visuals) - 10} additional visual artifact(s) are in the capsule directory.</p>')
        check_cards = []
        for index, check in enumerate(checks[:40], 1):
            passed = check.get('passed') is True or check.get('exit_code') == 0
            output = esc(str(check.get('output') or '')[:5000])
            state = 'passed' if passed else 'failed/unknown'
            command = esc(str(check.get('command') or check.get('tool') or 'check'))
            check_cards.append(f'<details class="panel check {"ok" if passed else "bad"}"><summary><b>{index}. {command}</b><span>{state} · exit {esc(str(check.get("exit_code", "n/a")))}</span></summary><pre>{output or "No output captured."}</pre></details>')
        timeline_rows = ''.join(
            f'<tr><td>{int(e.get("seq") or 0)}</td><td>{esc(str(e.get("type") or ""))}</td><td>{esc(str(e.get("time") or ""))}</td><td><code>{esc(str(e.get("hash") or "")[:20])}</code></td></tr>'
            for e in entries[-100:])
        result_text = esc(str(meta.get('result') or 'No final result text was recorded.')[:6000])
        cost_text = f'${estimated_cost:.6f}' if estimated_cost else 'unavailable for at least one model event'
        no_visual = '<p class="warn">No screenshot or visual proof was attached. Treat visual claims as unverified.</p>' if not visuals else ''
        no_checks = '<p class="warn">No executable checks were recorded. Treat completion claims as unverified.</p>' if not checks else ''
        css = ':root{color-scheme:dark;--line:#263244;--ink:#eef3ff;--muted:#96a3b8;--good:#6ee7b7;--bad:#fda4af;--accent:#a78bfa}*{box-sizing:border-box}body{margin:0;background:radial-gradient(circle at 20% 0,#211646 0,#080b12 42rem);color:var(--ink);font:15px/1.5 Inter,Segoe UI,system-ui,sans-serif}main{max-width:1180px;margin:auto;padding:34px 22px}h1{font-size:clamp(30px,5vw,58px);letter-spacing:-.05em;margin:8px 0}h2{margin-top:34px;border-top:1px solid var(--line);padding-top:24px}.kicker{color:var(--accent);font-size:12px;font-weight:800;letter-spacing:.2em}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:14px}.panel,figure{background:#0e1420ee;border:1px solid var(--line);border-radius:16px;padding:16px;box-shadow:0 14px 35px #0005}.metric b{display:block;font-size:32px}.status{display:inline-block;border-radius:999px;padding:4px 10px;font-weight:800}.ok span,.status.ok{color:var(--good)}.bad span,.status.bad{color:var(--bad)}progress{width:100%;height:8px;accent-color:var(--accent)}code{display:block;background:#060a10;border:1px solid #1d2939;border-radius:8px;padding:4px 6px;margin:4px 0;color:#c8d7ff;overflow-wrap:anywhere}figure{margin:0 0 16px;break-inside:avoid}figure img{width:100%;border-radius:10px;border:1px solid var(--line);background:#000}figcaption{color:var(--muted);font-size:12px;margin-top:8px}.masonry{columns:2 420px;column-gap:16px}details{margin-bottom:10px}summary{cursor:pointer}summary b{display:block;overflow-wrap:anywhere}summary span{font-size:12px}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#060a10;border-radius:10px;padding:12px;color:#c4d0e4}table{width:100%;border-collapse:collapse;font-size:12px}td,th{border-bottom:1px solid var(--line);padding:7px;text-align:left}td{color:var(--muted)}.warn{color:#fcd34d}.limits{border-color:#7c2d12;background:#201009}@media print{body{background:white;color:black}.panel,figure{box-shadow:none}}'
        document = f'''<!doctype html>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Reality Capsule {esc(capsule_id)}</title><style>{css}</style>
<main>
<p class="kicker">MCCODE² REALITY CAPSULE</p><h1>Proof of agent work</h1>
<p><b>Capsule:</b> <code style="display:inline">{esc(capsule_id)}</code></p>
<div class="grid">
<section class="panel metric"><span>Evidence chain</span><b class="status {status_class}">{'VALID' if verification['valid'] else 'INVALID'}</b><small>{verification['entries']} ledger events · tip <code style="display:inline">{esc(str(verification.get('tip') or '')[:24])}</code></small></section>
<section class="panel metric"><span>Trust score</span><b>{int(trust.get('score', 0))}/100</b><small>Evidence-quality score; not a cryptographic signature.</small></section>
<section class="panel metric"><span>Status</span><b>{esc(str(meta.get('status') or 'unknown'))}</b><small>{esc(str(meta.get('finished_at') or 'active'))}</small></section>
<section class="panel metric"><span>Model usage</span><b>{total_tokens:,}</b><small>{prompt_tokens:,} prompt / {completion_tokens:,} completion · cost {esc(cost_text)}</small></section>
</div>
<h2>Task</h2><p>{esc(str(meta.get('task') or ''))}</p>
<h2>Trust breakdown</h2><section class="panel">{trust_rows}</section>
<h2>File changes</h2><div class="grid">{''.join(change_bits)}</div>
<h2>Visual evidence</h2><div class="masonry">{''.join(visual_cards)}</div>{no_visual}
<h2>Executable checks</h2>{''.join(check_cards)}{no_checks}
<h2>Result excerpt</h2><pre>{result_text}</pre>
<h2>Evidence ledger timeline</h2><table><thead><tr><th>#</th><th>Event</th><th>Time</th><th>Hash</th></tr></thead><tbody>{timeline_rows}</tbody></table>
<h2>How to verify</h2><ol><li>Open <code style="display:inline">ledger.jsonl</code> in the .mcapsule archive.</li><li>Recompute each event hash over the canonical event without its hash field.</li><li>Confirm every <code style="display:inline">prev</code> equals the previous hash and the final tip matches the value above.</li><li>Review <code style="display:inline">replay.py</code> before running it; recorded commands execute with your local permissions.</li></ol>
<h2>Limits</h2><section class="panel limits">This capsule proves what McCode observed locally. It is not an operating-system sandbox, a trusted-third-party signature, a complete record of hidden model context, or proof that external services did not change. A determined local attacker can rewrite evidence; compare chain tips captured outside the workspace for stronger tamper evidence.</section>
</main>'''
        target = self._dir(capsule_id) / 'proof-report.html'
        target.write_text(document, 'utf-8')
        return target

    def write_replay(self, capsule_id):
        entries = self._entries(capsule_id)
        checks = [e.get('payload') for e in entries if e.get('type') == 'executable_check']
        script = self._dir(capsule_id) / 'replay.py'
        data = json.dumps(checks, ensure_ascii=False, indent=2)
        script.write_text('''"""Replay executable checks recorded in this Reality Capsule.\nRun from the original workspace after reviewing every command.\n"""\nimport json, subprocess, sys\nCHECKS = json.loads(r\'\'\'%s\'\'\')\n\ndef main():\n    failures = 0\n    for index, check in enumerate(CHECKS, 1):\n        command = check.get(\'command\')\n        if not command:\n            print(f\'[{index}] skipped: no replayable command\')\n            continue\n        print(f\'[{index}] {command}\')\n        result = subprocess.run(command, shell=True, text=True, capture_output=True, timeout=120)\n        print(result.stdout[-4000:])\n        print(result.stderr[-2000:], file=sys.stderr)\n        expected = check.get(\'exit_code\', 0)\n        if result.returncode != expected:\n            failures += 1\n            print(f\'[{index}] exit {result.returncode}, expected {expected}\')\n    print(f\'Replay complete: {len(CHECKS)-failures}/{len(CHECKS)} matched recorded exit codes\')\n    return 1 if failures else 0\n\nif __name__ == \'__main__\':\n    raise SystemExit(main())\n''' % data, 'utf-8')
        return script

    def export(self, capsule_id):
        meta = self.get(capsule_id)
        if meta.get('status') == 'active':
            raise ValueError('Finish the capsule before exporting it')
        target = self.root / (capsule_id + '.mcapsule')
        if target.exists():
            target.unlink()
        with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as archive:
            for path in sorted(self._dir(capsule_id).rglob('*')):
                if path.is_file():
                    archive.write(path, path.relative_to(self._dir(capsule_id)).as_posix())
        archive_bytes = target.stat().st_size
        archive_sha = hashlib.sha256(target.read_bytes()).hexdigest()
        event = self.event(capsule_id, 'capsule_exported', {'file': target.name, 'bytes': archive_bytes, 'sha256': archive_sha,
                           'note': 'This export event is outside the archive by necessity; use the sidecar manifest to bind archive hash to the live chain tip.'})
        sidecar = target.with_name(target.name + '.manifest.json')
        sidecar.write_text(json.dumps({'capsule_id': capsule_id, 'archive': target.name, 'bytes': archive_bytes,
                                       'sha256': archive_sha, 'chain_tip': event.get('hash'), 'exported_at': utcnow(),
                                       'note': 'The archive cannot contain a byte-accurate record of itself; this sidecar binds its hash to the post-export ledger tip.'}, indent=2), 'utf-8')
        return {'path': str(target), 'bytes': archive_bytes, 'sha256': archive_sha, 'manifest': str(sidecar), 'chain_tip': event.get('hash')}

    def rollback_plan(self, capsule_id):
        meta = self._load(capsule_id)
        diff = meta.get('diff') or {}
        directory = self._dir(capsule_id)
        actions = []
        unavailable = []
        for rel in diff.get('added') or []:
            actions.append({'action': 'delete', 'path': rel, 'evidence': 'file did not exist in before manifest'})
        for rel in (diff.get('modified') or []) + (diff.get('removed') or []):
            key = hashlib.sha256(rel.encode('utf-8')).hexdigest()
            capture = directory / 'preedit' / key
            if capture.is_file():
                actions.append({'action': 'restore', 'path': rel, 'evidence': 'pre-edit capture', 'capture': capture.name})
            else:
                unavailable.append({'path': rel, 'reason': 'no pre-edit capture; use workspace history review before restoring'})
        return {'capsule_id': capsule_id, 'actions': actions, 'unavailable': unavailable,
                'safe': not unavailable, 'dry_run_required': True}

    def rollback(self, capsule_id, *, dry_run=True):
        plan = self.rollback_plan(capsule_id)
        if dry_run:
            return plan | {'dry_run': True, 'changed': []}
        if plan['unavailable']:
            raise ValueError('Rollback is incomplete; inspect unavailable paths and use workspace history deliberately.')
        changed = []
        directory = self._dir(capsule_id)
        for action in plan['actions']:
            rel = action['path']
            target = self.workspace / rel
            backup = self.workspace / '.mccode' / 'rollback-backups' / capsule_id / rel
            if target.is_file():
                backup.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(target, backup)
            if action['action'] == 'delete':
                if target.is_file():
                    target.unlink()
                    changed.append(rel)
            else:
                source = directory / 'preedit' / action['capture']
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, target)
                changed.append(rel)
        self.event(capsule_id, 'capsule_rollback', {'changed': changed})
        return plan | {'dry_run': False, 'changed': changed}


def store_for(workspace):
    return CapsuleStore(workspace)
