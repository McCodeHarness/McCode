"""Three-level undo backups for files the harness writes.

Every `write_file` edit first saves the file's previous content under the
workspace's `backup/` directory, mirroring the relative path:

    src/app.py  ->  backup/src/app.py.bak1   (newest pre-edit copy)
                ->  backup/src/app.py.bak2
                ->  backup/src/app.py.bak3   (oldest kept copy)

undo() restores .bak1 one step and shifts the remaining levels up, so a file
can be reverted up to three times. Only write_file edits are tracked; changes
made by terminal/python commands or other apps are outside this system.
Files inside any backup/ directory are never backed up themselves.
"""
import difflib,hashlib,json,os,shutil,time
from datetime import datetime
from pathlib import Path

LEVELS = 3
DIR = 'backup'


def _slot(base, i):
    return base.with_name(base.name + f'.bak{i}')


def _layout(workspace, target):
    """(backup_root, backup_base) for target, or None when target is inside backup/."""
    workspace = Path(workspace).resolve()
    target = Path(target).resolve()
    try:
        rel = target.relative_to(workspace)
        root = workspace / DIR
    except ValueError:
        # Absolute path outside the workspace: keep the backup beside the file.
        rel = Path(target.name)
        root = target.parent / DIR
    if DIR in rel.parts:
        return None
    return root, root / rel


def rotate(workspace, target):
    """Before overwriting target, save its current bytes as the newest backup.

    Returns the .bak1 path, or None for a brand-new file or a file inside backup/.
    """
    found = _layout(workspace, target)
    if found is None:
        return None
    _, base = found
    target = Path(target)
    if not target.is_file():
        return None
    base.parent.mkdir(parents=True, exist_ok=True)
    for i in range(LEVELS, 1, -1):
        older = _slot(base, i - 1)
        if older.exists():
            older.replace(_slot(base, i))
    newest = _slot(base, 1)
    shutil.copy2(target, newest)
    return newest


def undo(workspace, target):
    """Restore target from its newest backup; return remaining undo levels."""
    found = _layout(workspace, target)
    if found is None:
        raise ValueError(f'Files inside {DIR}/ are not backed up: {target}')
    _, base = found
    target = Path(target)
    newest = _slot(base, 1)
    if not newest.is_file():
        raise ValueError(f'No backups recorded for {target.name} — it was never '
                         'edited via write_file, or all backup levels were already undone.')
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(newest, target)
    newest.unlink()
    remaining = 0
    for i in range(1, LEVELS):
        nxt = _slot(base, i + 1)
        if nxt.exists():
            nxt.replace(_slot(base, i))
            remaining += 1
    return remaining


# ---------------------------------------------------------------------------
# Versioned history: content-addressed snapshots under backup/, one per run.
#
#     backup/objects/<2>/<sha256>     deduplicated file blobs
#     backup/versions/0001.json       manifest: {n, ts, label, files:{rel:{sha,size,mtime}}}
#     backup/index.json               {versions:[{n,ts,label,files,changed}]}
# ---------------------------------------------------------------------------

OBJECTS = 'objects'
VERSIONS = 'versions'
INDEX = 'index.json'
VERSION_LIMIT = 50
_EXCLUDE = {'.git', '.venv', 'venv', 'node_modules', '__pycache__', 'dist',
            'build', 'data', '.pytest_cache', 'reference', '.mccode', DIR}
# Bursts of run_agent completions (subagents, Harness² sessions) share a
# workspace — collapse their end-of-run snapshots instead of rescanning each.
_SNAPSHOT_GAP = 15
_last_snapshot = {}


def _obj(ws, sha):
    return ws / DIR / OBJECTS / sha[:2] / sha


def _manifest_path(ws, n):
    return ws / DIR / VERSIONS / f'{n:04d}.json'


def _index(ws):
    try:
        return json.loads((ws / DIR / INDEX).read_text('utf-8'))
    except (OSError, ValueError):
        return {'versions': []}


def _manifest_files(ws, n):
    try:
        return json.loads(_manifest_path(ws, n).read_text('utf-8'))['files']
    except (OSError, ValueError, KeyError):
        raise ValueError(f'No version {n} recorded')


def _scan(ws, prev=None):
    """Map relpath -> {sha,size,mtime} for live files, storing new blobs."""
    prev = prev or {}
    files = {}
    for root, dirs, names in os.walk(ws):
        dirs[:] = [d for d in dirs if d not in _EXCLUDE]
        for fn in names:
            p = Path(root) / fn
            try:
                st = p.stat()
            except OSError:
                continue
            if not p.is_file():
                continue
            rel = p.relative_to(ws).as_posix()
            prior = prev.get(rel)
            if prior and prior.get('size') == st.st_size and prior.get('mtime') == st.st_mtime_ns:
                files[rel] = prior
                continue
            try:
                data = p.read_bytes()
            except OSError:
                continue
            sha = hashlib.sha256(data).hexdigest()
            files[rel] = {'sha': sha, 'size': st.st_size, 'mtime': st.st_mtime_ns}
            if prior and prior.get('sha') == sha:
                continue
            obj = _obj(ws, sha)
            if not obj.exists():
                obj.parent.mkdir(parents=True, exist_ok=True)
                try:
                    obj.write_bytes(data)
                except OSError:
                    pass
    return files


def _gc(ws, idx):
    """Drop object blobs no manifest still references."""
    keep = set()
    for e in idx['versions']:
        try:
            keep.update(f['sha'] for f in
                        json.loads(_manifest_path(ws, e['n']).read_text('utf-8'))['files'].values())
        except (OSError, ValueError, KeyError):
            pass
    objs = ws / DIR / OBJECTS
    if not objs.is_dir():
        return
    for f in objs.glob('*/*'):
        if f.is_file() and f.name not in keep:
            try:
                f.unlink()
            except OSError:
                pass


def snapshot(workspace, label='', limit=VERSION_LIMIT, min_gap=0):
    """Record the workspace's current state as a new version; returns the index
    entry, or None when skipped by min_gap (seconds since the last snapshot)."""
    ws = Path(workspace).resolve()
    if min_gap and time.monotonic() - _last_snapshot.get(str(ws), -1e9) < min_gap:
        return None
    _last_snapshot[str(ws)] = time.monotonic()
    idx = _index(ws)
    last = idx['versions'][-1] if idx['versions'] else None
    prev = _manifest_files(ws, last['n']) if last else {}
    files = _scan(ws, prev)
    n = (last['n'] if last else 0) + 1
    changed = (sum(1 for r in files if prev.get(r, {}).get('sha') != files[r]['sha'])
               + sum(1 for r in prev if r not in files))
    entry = {'n': n, 'ts': datetime.now().isoformat(timespec='seconds'),
             'label': str(label)[:100], 'files': len(files), 'changed': changed}
    (ws / DIR / VERSIONS).mkdir(parents=True, exist_ok=True)
    _manifest_path(ws, n).write_text(
        json.dumps({'n': n, 'ts': entry['ts'], 'label': entry['label'], 'files': files}), 'utf-8')
    idx['versions'].append(entry)
    while limit and len(idx['versions']) > limit:
        old = idx['versions'].pop(0)
        try:
            _manifest_path(ws, old['n']).unlink()
        except OSError:
            pass
    _gc(ws, idx)
    index_file = ws / DIR / INDEX
    tmp = index_file.with_suffix('.tmp')
    tmp.write_text(json.dumps(idx), 'utf-8')
    os.replace(tmp, index_file)
    return entry


def _blob(ws, sha):
    return _obj(ws, sha).read_bytes()


def _restore(ws, n, args):
    files = _manifest_files(ws, n)
    rel = args.get('path')
    if rel and rel not in files:
        raise ValueError(f'{rel} is not in version {n}')
    rels = [rel] if rel else sorted(files)
    restored = []
    for r in rels:
        target = ws / r
        rotate(ws, target)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(_blob(ws, files[r]['sha']))
        restored.append(r)
    pruned = []
    if args.get('prune') and not rel:
        for r in _scan(ws, files):
            if r not in files:
                try:
                    (ws / r).unlink()
                    pruned.append(r)
                except OSError:
                    pass
    return {'version': n, 'restored': restored, 'pruned': pruned}


def command(workspace, args):
    """history tool dispatch."""
    ws = Path(workspace).resolve()
    act = args.get('action')
    if act == 'list':
        lim = int(args.get('limit') or 10)
        return {'versions': _index(ws)['versions'][-lim:][::-1], 'dir': str(ws / DIR)}
    if act == 'snapshot':
        return snapshot(ws, args.get('label') or 'manual')
    n = int(args.get('version') or 0)
    if act == 'diff':
        base = _manifest_files(ws, n)
        other = _manifest_files(ws, int(args['version2'])) if args.get('version2') else _scan(ws, base)
        out = {'added': sorted(r for r in other if r not in base),
               'removed': sorted(r for r in base if r not in other),
               'modified': sorted(r for r in base
                                  if r in other and base[r]['sha'] != other[r]['sha'])}
        rel = args.get('path')
        if rel:
            a = _blob(ws, base[rel]['sha']).decode('utf-8', errors='replace') if rel in base else ''
            b = _blob(ws, other[rel]['sha']).decode('utf-8', errors='replace') if rel in other else ''
            out['diff'] = ''.join(difflib.unified_diff(
                a.splitlines(True), b.splitlines(True),
                f'version {n}/{rel}', f'other/{rel}'))
        return out
    if act == 'show':
        files = _manifest_files(ws, n)
        rel = args.get('path')
        if not rel or rel not in files:
            raise ValueError(f'{rel} is not in version {n}')
        return {'path': rel, 'content': _blob(ws, files[rel]['sha']).decode('utf-8', errors='replace')}
    if act == 'restore':
        return _restore(ws, n, args)
    raise ValueError(f'Unknown history action {act!r} — use list, snapshot, diff, show or restore')
