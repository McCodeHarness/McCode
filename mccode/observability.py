"""Local tracing, telemetry, audit, checkpoint, and recovery methods."""
from __future__ import annotations

import difflib, json, os, re, shutil, sqlite3, threading, time
from pathlib import Path

from .upgrade_utils import append_jsonl, atomic_write, bounded_text, compact_ws, file_sha256, percentile, read_json, read_jsonl, relpath, safe_name, sha256_text, stable_json, uid, utc_now, within, write_json
from .harness_upgrades import family_actions
from .execution_guard import secret_redact

_DB_LOCK = threading.RLock()
ROOT = Path(__file__).resolve().parent.parent


def _workspace(cfg, args=None):
    args = args or {}
    return str(Path(str(args.get('workspace') or cfg.get('workspace') or '')).resolve())


def _home(cfg, args=None):
    override = (args or {}).get('state_home') or cfg.get('_observability_home') or os.environ.get('MCCODE_OBSERVABILITY_HOME')
    path = Path(override).resolve() if override else ROOT / 'data' / 'observability'
    path.mkdir(parents=True, exist_ok=True)
    return path


def _dbpath(cfg, args):
    return _home(cfg, args) / 'harness-observability.sqlite'


def _db(cfg, args):
    conn = sqlite3.connect(_dbpath(cfg, args), timeout=20)
    conn.row_factory = sqlite3.Row
    conn.executescript('''
CREATE TABLE IF NOT EXISTS traces(id TEXT PRIMARY KEY,parent_id TEXT,session_id TEXT,agent TEXT,kind TEXT,workspace TEXT,status TEXT,start REAL,end REAL,metadata TEXT,error_class TEXT);
CREATE TABLE IF NOT EXISTS spans(id TEXT PRIMARY KEY,trace_id TEXT,parent_id TEXT,name TEXT,kind TEXT,status TEXT,start REAL,end REAL,attributes TEXT,error TEXT);
CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY,span_id TEXT,time REAL,name TEXT,payload TEXT);
CREATE TABLE IF NOT EXISTS metrics(id TEXT PRIMARY KEY,time REAL,trace_id TEXT,name TEXT,value REAL,dimensions TEXT);
CREATE TABLE IF NOT EXISTS effects(effect_id TEXT PRIMARY KEY,idempotency_key TEXT,operation TEXT,state TEXT,payload TEXT,created REAL,updated REAL,resolution TEXT);
CREATE TABLE IF NOT EXISTS checkpoints(id TEXT PRIMARY KEY,trace_id TEXT,time REAL,label TEXT,path TEXT,metadata TEXT);
CREATE TABLE IF NOT EXISTS audit(seq INTEGER PRIMARY KEY AUTOINCREMENT,id TEXT,time REAL,kind TEXT,payload TEXT,hash TEXT,prev_hash TEXT);
CREATE INDEX IF NOT EXISTS idx_spans_trace ON spans(trace_id);
CREATE INDEX IF NOT EXISTS idx_metrics_name ON metrics(name,time);
''')
    return conn


def _row(row):
    out = dict(row)
    for key in ('metadata', 'attributes', 'payload', 'dimensions', 'resolution'):
        if isinstance(out.get(key), str):
            try: out[key] = json.loads(out[key])
            except Exception: pass
    return out


def trace_start(cfg, args):
    trace = {'id': args.get('id') or uid('trace'), 'parent_id': args.get('parent_id') or '', 'session_id': args.get('session_id') or cfg.get('_browser_session') or '', 'agent': args.get('agent') or cfg.get('_agent_name') or 'main', 'kind': args.get('kind') or 'run', 'workspace': _workspace(cfg, args), 'status': 'running', 'start': time.time(), 'end': None, 'metadata': json.dumps(args.get('metadata') or {}, ensure_ascii=False), 'error_class': ''}
    with _db_lock_write(cfg, args) as conn:
        conn.execute('INSERT INTO traces VALUES(?,?,?,?,?,?,?,?,?,?,?)', tuple(trace[k] for k in ('id','parent_id','session_id','agent','kind','workspace','status','start','end','metadata','error_class')))
    audit_append(cfg, {'kind': 'trace_start', 'payload': {'trace_id': trace['id'], 'workspace': trace['workspace']}, 'workspace': args.get('workspace') or cfg.get('workspace')})
    return trace_get(cfg, {'id': trace['id'], 'workspace': args.get('workspace') or cfg.get('workspace'), 'state_home': args.get('state_home')})


def _db_lock_write(cfg, args):
    return _DBContext(cfg, args)


class _DBContext:
    def __init__(self, cfg, args):
        self.cfg, self.args = cfg, args
    def __enter__(self):
        _DB_LOCK.acquire()
        self.conn = _db(self.cfg, self.args)
        return self.conn
    def __exit__(self, exc_type, exc, tb):
        try:
            if exc_type is None: self.conn.commit()
            else: self.conn.rollback()
        finally:
            self.conn.close(); _DB_LOCK.release()


def trace_end(cfg, args):
    ident = str(args.get('id') or args.get('trace_id') or '')
    if not ident: raise ValueError('trace id is required')
    status = args.get('status') or 'completed'
    with _db_lock_write(cfg, args) as conn:
        conn.execute('UPDATE traces SET status=?,end=?,error_class=?,metadata=? WHERE id=?', (status, time.time(), args.get('error_class') or '', json.dumps(args.get('metadata') or _trace_metadata(conn, ident), ensure_ascii=False), ident))
    audit_append(cfg, {'kind': 'trace_end', 'payload': {'trace_id': ident, 'status': status}, 'workspace': args.get('workspace') or cfg.get('workspace')})
    return trace_get(cfg, {'id': ident, 'workspace': args.get('workspace') or cfg.get('workspace'), 'state_home': args.get('state_home')})


def trace_batch(cfg, args):
    """Apply automatic instrumentation rows in one transaction.

    This internal fast path keeps ordinary tool latency independent of SQLite or
    network-filesystem cost. Manual observability actions still use their public
    methods and immediate durability semantics.
    """
    operations = list(args.get('operations') or [])
    applied = 0; errors = []
    with _db_lock_write(cfg, args) as conn:
        for index, op in enumerate(operations):
            try:
                action = op.get('action')
                if action == 'trace_start':
                    metadata = json.dumps(op.get('metadata') or {}, ensure_ascii=False)
                    conn.execute('INSERT OR REPLACE INTO traces VALUES(?,?,?,?,?,?,?,?,?,?,?)', (
                        op.get('id') or op.get('trace_id') or uid('trace'), op.get('parent_id') or '', op.get('session_id') or cfg.get('_browser_session') or '',
                        op.get('agent') or cfg.get('_agent_name') or 'main', op.get('kind') or 'run', _workspace(cfg, op), op.get('status') or 'running',
                        float(op.get('start') or time.time()), op.get('end'), metadata, op.get('error_class') or ''))
                    prev = conn.execute('SELECT hash FROM audit ORDER BY seq DESC LIMIT 1').fetchone()
                    prev_hash = prev['hash'] if prev else ''
                    payload = secret_redact(cfg, {'text': stable_json({'trace_id': op.get('id') or op.get('trace_id'), 'workspace': _workspace(cfg, op)})})['text']
                    base = {'id': uid('audit'), 'time': time.time(), 'kind': 'trace_start', 'payload': payload, 'prev_hash': prev_hash}
                    conn.execute('INSERT INTO audit(id,time,kind,payload,hash,prev_hash) VALUES(?,?,?,?,?,?)', (base['id'], base['time'], 'trace_start', payload, sha256_text(stable_json(base)), prev_hash))
                elif action == 'span_start':
                    conn.execute('INSERT OR REPLACE INTO spans VALUES(?,?,?,?,?,?,?,?,?,?)', (
                        op.get('span_id') or op.get('id') or uid('span'), op.get('trace_id') or '', op.get('parent_id') or '', op.get('name') or op.get('tool') or 'span',
                        op.get('kind') or 'step', op.get('status') or 'running', float(op.get('start') or time.time()), op.get('end'),
                        json.dumps(op.get('attributes') or {}, ensure_ascii=False), op.get('error') or ''))
                elif action == 'span_end':
                    ident = op.get('span_id') or op.get('id')
                    existing = conn.execute('SELECT attributes FROM spans WHERE id=?', (ident,)).fetchone()
                    try: old = json.loads(existing['attributes'] or '{}') if existing else {}
                    except Exception: old = {}
                    attrs = dict(op.get('attributes') or {})
                    if op.get('output') is not None:
                        attrs['output_digest'] = sha256_text(str(op.get('output')))
                        attrs['output_excerpt'] = bounded_text(str(op.get('output')), 1000)
                    old.update(attrs)
                    conn.execute('UPDATE spans SET status=?,end=?,attributes=?,error=? WHERE id=?', (
                        op.get('status') or 'ok', float(op.get('end') or time.time()), json.dumps(old, ensure_ascii=False), op.get('error') or '', ident))
                elif action == 'trace_end':
                    ident = op.get('id') or op.get('trace_id')
                    metadata = json.dumps(op.get('metadata') or _trace_metadata(conn, ident), ensure_ascii=False)
                    conn.execute('UPDATE traces SET status=?,end=?,error_class=?,metadata=? WHERE id=?', (
                        op.get('status') or 'completed', float(op.get('end') or time.time()), op.get('error_class') or '', metadata, ident))
                    prev = conn.execute('SELECT hash FROM audit ORDER BY seq DESC LIMIT 1').fetchone()
                    prev_hash = prev['hash'] if prev else ''
                    payload = secret_redact(cfg, {'text': stable_json({'trace_id': ident, 'status': op.get('status') or 'completed'})})['text']
                    base = {'id': uid('audit'), 'time': time.time(), 'kind': 'trace_end', 'payload': payload, 'prev_hash': prev_hash}
                    conn.execute('INSERT INTO audit(id,time,kind,payload,hash,prev_hash) VALUES(?,?,?,?,?,?)', (base['id'], base['time'], 'trace_end', payload, sha256_text(stable_json(base)), prev_hash))
                else:
                    raise ValueError('unsupported batch action '+str(action))
                applied += 1
            except Exception as exc:
                errors.append({'index': index, 'action': op.get('action'), 'error': str(exc) or type(exc).__name__})
    return {'applied': applied, 'errors': errors, 'count': len(operations)}


def _trace_metadata(conn, ident):
    row = conn.execute('SELECT metadata FROM traces WHERE id=?', (ident,)).fetchone()
    if not row: return {}
    try: return json.loads(row['metadata'] or '{}')
    except Exception: return {}


def span_start(cfg, args):
    trace_id = str(args.get('trace_id') or args.get('id') or '')
    if not trace_id: raise ValueError('trace_id is required')
    row = {'id': args.get('span_id') or uid('span'), 'trace_id': trace_id, 'parent_id': args.get('parent_id') or '', 'name': args.get('name') or args.get('tool') or 'span', 'kind': args.get('kind') or 'step', 'status': 'running', 'start': time.time(), 'end': None, 'attributes': json.dumps(args.get('attributes') or {}, ensure_ascii=False), 'error': ''}
    with _db_lock_write(cfg, args) as conn:
        conn.execute('INSERT INTO spans VALUES(?,?,?,?,?,?,?,?,?,?)', tuple(row[k] for k in ('id','trace_id','parent_id','name','kind','status','start','end','attributes','error')))
    return {k: (json.loads(v) if k == 'attributes' else v) for k, v in row.items()}


def span_end(cfg, args):
    ident = str(args.get('span_id') or args.get('id') or '')
    if not ident: raise ValueError('span id is required')
    attrs = dict(args.get('attributes') or {})
    if args.get('output') is not None:
        attrs['output_digest'] = sha256_text(str(args.get('output')))
        attrs['output_excerpt'] = bounded_text(str(args.get('output')), 1000)
    with _db_lock_write(cfg, args) as conn:
        existing = conn.execute('SELECT attributes FROM spans WHERE id=?', (ident,)).fetchone()
        try: old = json.loads(existing['attributes'] or '{}') if existing else {}
        except Exception: old = {}
        old.update(attrs)
        conn.execute('UPDATE spans SET status=?,end=?,attributes=?,error=? WHERE id=?', (args.get('status') or 'ok', time.time(), json.dumps(old, ensure_ascii=False), args.get('error') or '', ident))
    return {'span_id': ident, 'status': args.get('status') or 'ok', 'attributes': old}


def span_event(cfg, args):
    span = str(args.get('span_id') or '')
    if not span: raise ValueError('span_id is required')
    row = {'id': uid('event'), 'span_id': span, 'time': time.time(), 'name': args.get('name') or 'event', 'payload': json.dumps(args.get('payload') or {}, ensure_ascii=False)}
    with _db_lock_write(cfg, args) as conn:
        conn.execute('INSERT INTO events VALUES(?,?,?,?,?)', tuple(row[k] for k in ('id','span_id','time','name','payload')))
    return _row(row)


def trace_get(cfg, args):
    ident = str(args.get('id') or args.get('trace_id') or '')
    if not ident: raise ValueError('trace id is required')
    conn = _db(cfg, args)
    trace = conn.execute('SELECT * FROM traces WHERE id=?', (ident,)).fetchone()
    if not trace:
        conn.close(); raise ValueError('trace not found')
    spans = [_row(r) for r in conn.execute('SELECT * FROM spans WHERE trace_id=? ORDER BY start', (ident,)).fetchall()]
    ids = [s['id'] for s in spans]
    events = []
    if ids:
        events = [_row(r) for r in conn.execute('SELECT * FROM events WHERE span_id IN (%s) ORDER BY time' % ','.join('?' * len(ids)), ids).fetchall()]
    metrics = [_row(r) for r in conn.execute('SELECT * FROM metrics WHERE trace_id=? ORDER BY time', (ident,)).fetchall()]
    conn.close()
    return {'trace': _row(trace), 'spans': spans, 'events': events, 'metrics': metrics}


def trace_tree(cfg, args):
    data = trace_get(cfg, args)
    spans = data['spans']
    by_parent = {}
    for s in spans: by_parent.setdefault(s.get('parent_id') or '', []).append(s)
    lines = []
    def walk(parent, depth):
        for s in sorted(by_parent.get(parent, []), key=lambda x: x['start']):
            dur = round((s.get('end') or time.time()) - s['start'], 3)
            lines.append('  ' * depth + f"{s['kind']}:{s['name']} [{s['status']}] {dur}s")
            walk(s['id'], depth + 1)
    walk('', 0)
    return {'trace_id': data['trace']['id'], 'tree': '\n'.join(lines), 'spans': len(spans), 'status': data['trace']['status']}


def trace_search(cfg, args):
    conn = _db(cfg, args)
    clauses = []; params = []
    for col, key in [('session_id','session_id'),('agent','agent'),('workspace','workspace'),('status','status'),('error_class','error_class'),('kind','kind')]:
        if args.get(key): clauses.append(col + '=?'); params.append(str(args[key]))
    if args.get('since'): clauses.append('start>=?'); params.append(float(args['since']))
    sql = 'SELECT * FROM traces' + (' WHERE ' + ' AND '.join(clauses) if clauses else '') + ' ORDER BY start DESC LIMIT ?'
    params.append(int(args.get('limit') or 50))
    rows = [_row(r) for r in conn.execute(sql, params).fetchall()]
    if args.get('tool'):
        tool = str(args['tool'])
        rows = [r for r in rows if conn.execute('SELECT 1 FROM spans WHERE trace_id=? AND (name=? OR kind=?) LIMIT 1', (r['id'], tool, tool)).fetchone()]
    conn.close()
    return {'count': len(rows), 'traces': rows}


def run_manifest_create(cfg, args):
    root = Path(str(args.get('workspace') or cfg.get('workspace') or '')).resolve()
    manifest = {'id': uid('run'), 'time': utc_now(), 'workspace': str(root), 'repository': {'head': args.get('head') or '', 'dirty': args.get('dirty')}, 'python': {'version': os.sys.version.split()[0], 'executable': os.sys.executable}, 'model': args.get('model') or '', 'profile': args.get('profile') or '', 'prompt_hashes': args.get('prompt_hashes') or {}, 'tool_hashes': args.get('tool_hashes') or {}, 'settings_class': args.get('settings_class') or 'unspecified', 'environment': {'platform': os.name, 'machine': os.environ.get('COMPUTERNAME', ''), 'pid': os.getpid()}, 'status': 'running'}
    path = _home(cfg, args) / 'run-manifests' / (manifest['id'] + '.json')
    write_json(path, manifest)
    return {**manifest, 'path': str(path)}


def run_manifest_finish(cfg, args):
    ident = str(args.get('id') or '')
    path = _home(cfg, args) / 'run-manifests' / (ident + '.json')
    data = read_json(path, None)
    if not data: raise ValueError('run manifest not found')
    data.update({'status': args.get('status') or 'completed', 'finished_at': utc_now(), 'outcome': args.get('outcome') or '', 'verification': list(args.get('verification') or []), 'cost': args.get('cost') or {}, 'latency_seconds': args.get('latency_seconds'), 'files_changed': list(args.get('files_changed') or []), 'evidence': list(args.get('evidence') or [])})
    write_json(path, data)
    return {**data, 'path': str(path)}


def run_manifest_get(cfg, args):
    ident = str(args.get('id') or '')
    path = _home(cfg, args) / 'run-manifests' / (ident + '.json')
    data = read_json(path, None)
    if not data: raise ValueError('run manifest not found')
    return data


def run_list(cfg, args):
    traces = trace_search(cfg, args).get('traces', [])
    folder = _home(cfg, args) / 'run-manifests'
    manifests = [read_json(p, {}) for p in sorted(folder.glob('run-*.json'), key=lambda p: p.stat().st_mtime, reverse=True)[:int(args.get('limit') or 50)]] if folder.is_dir() else []
    return {'traces': traces, 'manifests': manifests, 'count': len(traces) + len(manifests)}


def metric_record(cfg, args):
    name = str(args.get('name') or '')
    if not name: raise ValueError('metric name is required')
    row = {'id': uid('metric'), 'time': time.time(), 'trace_id': args.get('trace_id') or '', 'name': name, 'value': float(args.get('value') or 0), 'dimensions': json.dumps(args.get('dimensions') or {}, ensure_ascii=False)}
    with _db_lock_write(cfg, args) as conn:
        conn.execute('INSERT INTO metrics VALUES(?,?,?,?,?,?)', tuple(row[k] for k in ('id','time','trace_id','name','value','dimensions')))
    return _row(row)


def metrics_summary(cfg, args):
    conn = _db(cfg, args)
    since = float(args.get('since') or 0)
    rows = [_row(r) for r in conn.execute('SELECT * FROM metrics WHERE time>=? ORDER BY time', (since,)).fetchall()]
    conn.close()
    groups = {}
    for row in rows:
        dims = row.get('dimensions') or {}
        key = (row['name'], dims.get('model', ''), dims.get('tool', ''), dims.get('workspace', ''))
        groups.setdefault(key, []).append(row['value'])
    out = []
    for (name, model, tool, workspace), vals in groups.items():
        out.append({'name': name, 'model': model, 'tool': tool, 'workspace': workspace, 'count': len(vals), 'sum': round(sum(vals), 4), 'avg': round(sum(vals) / len(vals), 4), 'p95': round(percentile(vals, .95), 4)})
    return {'groups': out, 'metrics': len(rows)}


def token_usage_record(cfg, args):
    prompt = int(args.get('prompt_tokens') or 0); completion = int(args.get('completion_tokens') or 0); cached = int(args.get('cached_tokens') or args.get('cache_read_tokens') or 0)
    total = prompt + completion
    dims = {'model': args.get('model') or '', 'profile': args.get('profile') or '', 'workspace': _workspace(cfg, args), 'feature': args.get('feature') or ''}
    rows = []
    for name, value in [('tokens.prompt', prompt), ('tokens.completion', completion), ('tokens.cached', cached), ('tokens.total', total)]:
        rows.append(metric_record(cfg, {'workspace': args.get('workspace') or cfg.get('workspace'), 'state_home': args.get('state_home'), 'trace_id': args.get('trace_id') or '', 'name': name, 'value': value, 'dimensions': dims}))
    return {'recorded': len(rows), 'cache_hit_rate': round(cached / prompt, 4) if prompt else 0, 'total_tokens': total}


def cost_estimate(cfg, args):
    pricing = args.get('pricing') or {}
    prompt = int(args.get('prompt_tokens') or 0); completion = int(args.get('completion_tokens') or 0); cached = int(args.get('cached_tokens') or 0)
    latency = float(args.get('latency_seconds') or 0)
    result = {'prompt_tokens': prompt, 'completion_tokens': completion, 'cached_tokens': cached, 'latency_seconds': latency, 'cost_usd': None, 'confidence': 'tokens/latency exact; cost unavailable'}
    if pricing:
        cost = (prompt - cached) / 1_000_000 * float(pricing.get('input_per_million', 0)) + cached / 1_000_000 * float(pricing.get('cached_input_per_million', pricing.get('input_per_million', 0))) + completion / 1_000_000 * float(pricing.get('output_per_million', 0))
        result.update({'cost_usd': round(cost, 8), 'confidence': 'cost uses caller-supplied pricing'})
    return result


def latency_waterfall(cfg, args):
    data = trace_get(cfg, args)
    spans = sorted(data['spans'], key=lambda s: s['start'])
    if not spans: return {'items': [], 'total_seconds': 0}
    start = min(s['start'] for s in spans); end = max((s.get('end') or time.time()) for s in spans)
    items = []
    for s in spans:
        items.append({'name': s['name'], 'kind': s['kind'], 'offset': round(s['start'] - start, 3), 'duration': round((s.get('end') or time.time()) - s['start'], 3), 'status': s['status']})
    total = end - start
    busy = sum(x['duration'] for x in items)
    return {'items': items, 'total_seconds': round(total, 3), 'measured_span_seconds': round(busy, 3), 'idle_or_unaccounted_seconds': round(max(0, total - busy), 3)}


def error_classify(cfg, args):
    text = str(args.get('error') or args.get('text') or '')
    low = text.lower()
    mapping = [
        ('timeout', ['timeout', 'timed out']), ('permission', ['permission denied', 'access is denied', 'unauthorized', 'forbidden']),
        ('missing-file', ['no such file', 'filenotfound', 'not found']), ('syntax', ['syntaxerror', 'unexpected token', 'parse error']),
        ('network', ['connection refused', 'dns', 'network', 'tls', 'ssl']), ('rate-limit', ['rate limit', '429']),
        ('test-failure', ['assertionerror', 'failed test', 'pytest']), ('dependency', ['modulenotfound', 'importerror', 'missing dependency']),
    ]
    matches = [name for name, pats in mapping if any(p in low for p in pats)]
    return {'class': matches[0] if matches else 'unknown', 'matches': matches, 'excerpt': compact_ws(text)[:500], 'action_hint': {'timeout': 'increase timeout or reduce work', 'permission': 'check scope/approvals', 'missing-file': 'verify path from workspace root', 'syntax': 'inspect exact line before retrying'}.get(matches[0] if matches else '', 'inspect evidence before repeating')}


def failure_label(cfg, args):
    text = (str(args.get('summary') or '') + '\n' + str(args.get('trajectory') or '')).lower()
    labels = []
    patterns = {'lost-context': ['forgot', 'lost context', 'contradict'], 'repeated-action': ['repeated', 'same command', 'loop'], 'ignored-evidence': ['ignored evidence', 'despite test', 'without reading'], 'missing-verification': ['no test', 'unverified', 'without verification'], 'premature-completion': ['premature', 'claimed done'], 'role-boundary-violation': ['outside scope', 'forbidden file']}
    for label, pats in patterns.items():
        if any(p in text for p in pats): labels.append(label)
    row = {'id': uid('failure'), 'time': utc_now(), 'labels': labels or ['unclassified'], 'summary': bounded_text(args.get('summary') or '', 1000), 'trace_id': args.get('trace_id') or ''}
    append_jsonl(_home(cfg, args) / 'failure-labels.jsonl', row)
    return row


def loop_detect(cfg, args):
    calls = list(args.get('calls') or [])
    if not calls:
        trace = trace_get(cfg, args)
        calls = [{'name': s['name'], 'args': (s.get('attributes') or {}).get('arguments'), 'status': s['status']} for s in trace['spans'] if s['kind'] in ('tool', 'terminal')]
    streak = 1; repeated = []
    for prev, cur in zip(calls, calls[1:]):
        if stable_json(prev) == stable_json(cur):
            streak += 1
        else:
            if streak >= int(args.get('threshold') or 3): repeated.append({'call': prev, 'streak': streak})
            streak = 1
    if streak >= int(args.get('threshold') or 3) and calls: repeated.append({'call': calls[-1], 'streak': streak})
    return {'loop_detected': bool(repeated), 'repeated': repeated, 'recommendation': 'stop, inspect changed evidence, and alter the plan before another call' if repeated else 'no repeated equivalent-call streak detected'}


def stagnation_detect(cfg, args):
    metrics = args.get('metrics') or []
    if isinstance(metrics, dict): metrics = [metrics]
    elif not isinstance(metrics, (list, tuple)): metrics = []
    metrics = [m for m in metrics if isinstance(m, dict)]
    if not metrics:
        conn = _db(cfg, args)
        metrics = [_row(r) for r in conn.execute('SELECT * FROM metrics ORDER BY time DESC LIMIT 100').fetchall()]
        conn.close()
    signals = []
    if args.get('diff_unchanged'): signals.append('file diff unchanged')
    if args.get('tests_repeatedly_failing'): signals.append('same tests repeatedly failing')
    if args.get('acceptance_open'): signals.append('acceptance criteria remain open')
    token_rows = [m['value'] for m in metrics if m.get('name') == 'tokens.total'][-5:]
    if len(token_rows) >= 2 and sum(token_rows) > float(args.get('stagnant_token_threshold') or 20000) and signals:
        signals.append('token spend without corresponding verified progress')
    return {'stagnation': bool(signals), 'signals': signals, 'recommendation': 'checkpoint, reflect, delegate or change strategy instead of continuing the same loop' if signals else 'progress signals present'}


def effect_log_intent(cfg, args):
    effect = {'effect_id': args.get('effect_id') or uid('effect'), 'idempotency_key': args.get('idempotency_key') or sha256_text(stable_json({'operation': args.get('operation'), 'args': args.get('arguments')})), 'operation': args.get('operation') or 'unspecified', 'state': 'intended', 'payload': json.dumps(args.get('payload') or {}, ensure_ascii=False), 'created': time.time(), 'updated': time.time(), 'resolution': '{}'}
    with _db_lock_write(cfg, args) as conn:
        conn.execute('INSERT OR REPLACE INTO effects VALUES(?,?,?,?,?,?,?,?)', tuple(effect[k] for k in ('effect_id','idempotency_key','operation','state','payload','created','updated','resolution')))
    audit_append(cfg, {'kind': 'effect_intent', 'payload': {'effect_id': effect['effect_id'], 'operation': effect['operation']}, 'workspace': args.get('workspace') or cfg.get('workspace')})
    return _effect_get(cfg, args, effect['effect_id'])


def _effect_transition(cfg, args, state):
    ident = str(args.get('effect_id') or '')
    if not ident: raise ValueError('effect_id is required')
    payload = dict(args.get('payload') or {})
    resolution = dict(args.get('resolution') or {})
    with _db_lock_write(cfg, args) as conn:
        row = conn.execute('SELECT payload,resolution FROM effects WHERE effect_id=?', (ident,)).fetchone()
        if not row: raise ValueError('effect not found')
        try: oldp = json.loads(row['payload'] or '{}')
        except Exception: oldp = {}
        try: oldr = json.loads(row['resolution'] or '{}')
        except Exception: oldr = {}
        oldp.update(payload); oldr.update(resolution)
        conn.execute('UPDATE effects SET state=?,payload=?,resolution=?,updated=? WHERE effect_id=?', (state, json.dumps(oldp, ensure_ascii=False), json.dumps(oldr, ensure_ascii=False), time.time(), ident))
    return _effect_get(cfg, args, ident)


def _effect_get(cfg, args, ident):
    conn = _db(cfg, args)
    row = conn.execute('SELECT * FROM effects WHERE effect_id=?', (ident,)).fetchone()
    conn.close()
    if not row: raise ValueError('effect not found')
    return _row(row)


def effect_log_attempt(cfg, args): return _effect_transition(cfg, args, 'attempted')
def effect_log_observe(cfg, args): return _effect_transition(cfg, args, args.get('state') or 'observed')
def effect_log_resolve(cfg, args): return _effect_transition(cfg, args, args.get('resolution_state') or 'completed')


def effect_reconcile(cfg, args):
    conn = _db(cfg, args)
    rows = [_row(r) for r in conn.execute("SELECT * FROM effects WHERE state IN ('intended','attempted','observed','uncertain') ORDER BY updated").fetchall()]
    conn.close()
    plans = []
    for row in rows:
        state = row['state']
        action = 'probe evidence before retry' if state in ('attempted', 'uncertain') else 'either execute once with idempotency key or abandon explicitly'
        plans.append({'effect_id': row['effect_id'], 'operation': row['operation'], 'state': state, 'recommended_action': action, 'idempotency_key': row['idempotency_key']})
    return {'unresolved': len(plans), 'plans': plans, 'rule': 'never blindly retry externally visible or destructive effects'}


def checkpoint_create(cfg, args):
    trace_id = args.get('trace_id') or ''
    ident = uid('checkpoint')
    folder = _home(cfg, args) / 'checkpoints' / ident
    folder.mkdir(parents=True, exist_ok=True)
    metadata = {'label': args.get('label') or '', 'workspace': _workspace(cfg, args), 'plan_state': args.get('plan_state') or {}, 'run_state': args.get('run_state') or {}, 'file_manifest': args.get('file_manifest') or [], 'created_at': utc_now()}
    write_json(folder / 'checkpoint.json', metadata)
    with _db_lock_write(cfg, args) as conn:
        conn.execute('INSERT INTO checkpoints VALUES(?,?,?,?,?,?)', (ident, trace_id, time.time(), metadata['label'], str(folder), json.dumps(metadata, ensure_ascii=False)))
    return {'id': ident, 'path': str(folder), 'trace_id': trace_id, 'label': metadata['label']}


def checkpoint_list(cfg, args):
    conn = _db(cfg, args)
    rows = [_row(r) for r in conn.execute('SELECT * FROM checkpoints ORDER BY time DESC LIMIT ?', (int(args.get('limit') or 50),)).fetchall()]
    conn.close()
    return {'count': len(rows), 'checkpoints': rows}


def checkpoint_restore(cfg, args):
    ident = str(args.get('id') or '')
    conn = _db(cfg, args)
    row = conn.execute('SELECT * FROM checkpoints WHERE id=?', (ident,)).fetchone()
    conn.close()
    if not row: raise ValueError('checkpoint not found')
    data = read_json(Path(row['path']) / 'checkpoint.json', {})
    return {'id': ident, 'restored_state': {'plan_state': data.get('plan_state'), 'run_state': data.get('run_state')}, 'file_manifest_entries': len(data.get('file_manifest') or []), 'note': 'non-destructive workflow state restored; file rollback remains a separate previewed operation'}


def checkpoint_fork(cfg, args):
    ident = str(args.get('id') or '')
    conn = _db(cfg, args)
    row = conn.execute('SELECT * FROM checkpoints WHERE id=?', (ident,)).fetchone()
    conn.close()
    if not row: raise ValueError('checkpoint not found')
    source = Path(row['path']); fork = checkpoint_create(cfg, {'workspace': args.get('workspace') or cfg.get('workspace'), 'state_home': args.get('state_home'), 'trace_id': args.get('trace_id') or row['trace_id'], 'label': (args.get('label') or row['label'] + ' fork'), 'plan_state': (read_json(source / 'checkpoint.json', {}) or {}).get('plan_state'), 'run_state': (read_json(source / 'checkpoint.json', {}) or {}).get('run_state')})
    return {'source': ident, 'fork': fork}


def replay_record(cfg, args):
    row = {'id': uid('replay'), 'time': utc_now(), 'trace_id': args.get('trace_id') or '', 'inputs': args.get('inputs') or [], 'responses': args.get('responses') or [], 'metadata': args.get('metadata') or {}}
    path = _home(cfg, args) / 'replays' / (row['id'] + '.json')
    write_json(path, row)
    return {**row, 'path': str(path), 'inputs': len(row['inputs']), 'responses': len(row['responses'])}


def _load_replay(cfg, args, ident):
    return read_json(_home(cfg, args) / 'replays' / (safe_name(ident) + '.json'), None)


def replay_compare(cfg, args):
    a = args.get('left') if isinstance(args.get('left'), dict) else _load_replay(cfg, args, str(args.get('left') or ''))
    b = args.get('right') if isinstance(args.get('right'), dict) else _load_replay(cfg, args, str(args.get('right') or ''))
    if not a or not b: raise ValueError('two replay objects or ids are required')
    ar = [stable_json(x) for x in a.get('responses') or []]
    br = [stable_json(x) for x in b.get('responses') or []]
    divergence = None
    for i, (x, y) in enumerate(zip(ar, br)):
        if x != y:
            divergence = {'index': i, 'left': x[:500], 'right': y[:500]}; break
    if divergence is None and len(ar) != len(br): divergence = {'index': min(len(ar), len(br)), 'reason': 'response count differs'}
    return {'same_length': len(ar) == len(br), 'responses_left': len(ar), 'responses_right': len(br), 'first_divergence': divergence, 'unified_diff_excerpt': '\n'.join(list(difflib.unified_diff(ar, br, lineterm=''))[:80])}


def audit_append(cfg, args):
    kind = args.get('kind') or args.get('action') or 'audit'
    payload = secret_redact(cfg, {'text': stable_json(args.get('payload') or {})})['text']
    with _db_lock_write(cfg, args) as conn:
        prev = conn.execute('SELECT hash FROM audit ORDER BY seq DESC LIMIT 1').fetchone()
        prev_hash = prev['hash'] if prev else ''
        base = {'id': uid('audit'), 'time': time.time(), 'kind': kind, 'payload': payload, 'prev_hash': prev_hash}
        digest = sha256_text(stable_json(base))
        conn.execute('INSERT INTO audit(id,time,kind,payload,hash,prev_hash) VALUES(?,?,?,?,?,?)', (base['id'], base['time'], kind, payload, digest, prev_hash))
    return {**base, 'hash': digest}


def audit_verify(cfg, args):
    conn = _db(cfg, args)
    rows = [dict(r) for r in conn.execute('SELECT * FROM audit ORDER BY seq').fetchall()]
    conn.close()
    errors = []; prev = ''
    for row in rows:
        base = {'id': row['id'], 'time': row['time'], 'kind': row['kind'], 'payload': row['payload'], 'prev_hash': row['prev_hash']}
        if row['prev_hash'] != prev: errors.append({'seq': row['seq'], 'error': 'previous hash mismatch'})
        if sha256_text(stable_json(base)) != row['hash']: errors.append({'seq': row['seq'], 'error': 'hash mismatch'})
        prev = row['hash']
    return {'valid': not errors, 'events': len(rows), 'errors': errors, 'head': prev}


def audit_export(cfg, args):
    verify = audit_verify(cfg, args)
    ident = uid('audit-export')
    folder = _home(cfg, args) / 'audit-exports' / ident
    folder.mkdir(parents=True, exist_ok=True)
    conn = _db(cfg, args)
    rows = [dict(r) for r in conn.execute('SELECT * FROM audit ORDER BY seq').fetchall()]
    conn.close()
    write_json(folder / 'audit-log.json', {'verification': verify, 'events': rows})
    (folder / 'verify.py').write_text('import json,hashlib\ndata=json.load(open("audit-log.json"))\nprint(data["verification"])\n', 'utf-8')
    return {'id': ident, 'path': str(folder), 'events': len(rows), 'valid': verify['valid'], 'head': verify['head']}


def otel_export(cfg, args):
    data = trace_get(cfg, args)
    trace_id = data['trace']['id'].replace('-', '')[:32].ljust(32, '0')
    spans = []
    for s in data['spans']:
        spans.append({'traceId': trace_id, 'spanId': s['id'].replace('-', '')[:16].ljust(16, '0'), 'parentSpanId': (s.get('parent_id') or '').replace('-', '')[:16].ljust(16, '0') if s.get('parent_id') else '', 'name': s['name'], 'kind': 'INTERNAL', 'startTimeUnixNano': int(s['start'] * 1e9), 'endTimeUnixNano': int((s.get('end') or time.time()) * 1e9), 'attributes': [{'key': k, 'value': {'stringValue': str(v)}} for k, v in (s.get('attributes') or {}).items()], 'status': {'code': 'STATUS_CODE_OK' if s['status'] in ('ok', 'completed') else 'STATUS_CODE_ERROR' if s['status'] == 'error' else 'STATUS_CODE_UNSET'}})
    doc = {'resourceSpans': [{'resource': {'attributes': [{'key': 'service.name', 'value': {'stringValue': 'mccode'}}]}, 'scopeSpans': [{'scope': {'name': 'mccode.observability'}, 'spans': spans}]}]}
    ident = uid('otel')
    path = _home(cfg, args) / 'otel' / (ident + '.json')
    write_json(path, doc)
    return {'path': str(path), 'spans': len(spans), 'document': doc if args.get('include_document') else None}


def trace_anonymize(cfg, args):
    data = trace_get(cfg, args)
    text = json.dumps(data, ensure_ascii=False, default=str)
    redacted = secret_redact(cfg, {'text': text})['text']
    redacted = re.sub(r'[A-Za-z]:\\\\Users\\\\[^\\\s"]+', '[USER-PATH]', redacted)
    redacted = re.sub(r'[A-Za-z]:/Users/[^/\s"]+', '[USER-PATH]', redacted)
    ident = uid('anon-trace')
    path = _home(cfg, args) / 'anonymous-traces' / (ident + '.json')
    atomic_write(path, redacted)
    return {'id': ident, 'path': str(path), 'bytes': path.stat().st_size, 'redactions_applied': redacted != text}


def session_link(cfg, args):
    ids = list(args.get('ids') or [])
    if len(ids) < 2: raise ValueError('at least two ids are required')
    row = {'id': uid('link'), 'time': utc_now(), 'ids': ids, 'relationship': args.get('relationship') or 'causal', 'metadata': args.get('metadata') or {}}
    append_jsonl(_home(cfg, args) / 'session-links.jsonl', row)
    return row


def dashboard_summary(cfg, args):
    conn = _db(cfg, args)
    traces = [_row(r) for r in conn.execute('SELECT * FROM traces ORDER BY start DESC LIMIT 200').fetchall()]
    metrics = [_row(r) for r in conn.execute('SELECT * FROM metrics WHERE time>=? ORDER BY time', (time.time() - float(args.get('window_hours') or 24) * 3600,)).fetchall()]
    effects = [_row(r) for r in conn.execute("SELECT state,count(*) count FROM effects GROUP BY state").fetchall()]
    checkpoints = conn.execute('SELECT count(*) count FROM checkpoints').fetchone()['count']
    conn.close()
    failures = CounterFailure = {}
    for t in traces:
        if t.get('error_class'): failures[t['error_class']] = failures.get(t['error_class'], 0) + 1
    tokens = sum(m['value'] for m in metrics if m['name'] == 'tokens.total')
    return {'active_traces': sum(1 for t in traces if t['status'] == 'running'), 'recent_traces': len(traces), 'failure_classes': failures, 'tokens_24h': tokens, 'effects_by_state': effects, 'checkpoints': checkpoints, 'workspace': _workspace(cfg, args)}


def cleanup(cfg, args):
    home = _home(cfg, args)
    exported = None
    if args.get('export_first'):
        exported = audit_export(cfg, args)
    pruned = 0
    if args.get('prune_transient'):
        cutoff = time.time() - float(args.get('transient_days') or 30) * 86400
        with _db_lock_write(cfg, args) as conn:
            cur = conn.execute("DELETE FROM spans WHERE end IS NOT NULL AND end<? AND trace_id IN (SELECT id FROM traces WHERE status!='running')", (cutoff,))
            pruned = cur.rowcount
    return {'database': str(_dbpath(cfg, args)), 'transient_spans_pruned': pruned, 'audit_export': exported, 'preserved': ['audit chain', 'effects ledger', 'checkpoints', 'run manifests'], 'database_handles': 'opened per operation and closed'}


DISPATCH = {name: globals().get(name) for name in family_actions('observability')}


def run(cfg, args):
    action = str((args or {}).get('action') or '')
    fn = DISPATCH.get(action)
    if not fn:
        raise ValueError('Unknown observability action. Valid actions: ' + ', '.join(family_actions('observability')))
    return fn(cfg, args or {})
