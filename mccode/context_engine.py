"""Context engineering and repository intelligence methods.

The module is deliberately local-first: it builds deterministic indexes and artifacts
without sending source code to a remote service.  Actions are small composable
methods exposed through the ``context_engine`` tool.
"""
from __future__ import annotations

import ast, json, math, os, re, shutil, sqlite3, time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .upgrade_utils import (
    append_jsonl, atomic_write, bounded_text, compact_ws, estimate_tokens, file_sha256,
    iter_workspace_files, read_json, read_jsonl, read_source, relpath, safe_name,
    sha256_text, stable_json, state_root, tokenize, trim_middle, uid, utc_now, within, words, write_json
)
from .harness_upgrades import family_actions


def _workspace(cfg, args=None):
    args = args or {}
    root = Path(str(args.get('workspace') or cfg.get('workspace') or '')).resolve()
    if not root.is_dir():
        raise ValueError(f'Workspace folder does not exist: {root}')
    return root


def _state(cfg, args=None):
    return state_root(_workspace(cfg, args), 'context')


def _json_state(cfg, args, name, default):
    return read_json(_state(cfg, args) / name, default)


def _write_state(cfg, args, name, value):
    return write_json(_state(cfg, args) / name, value)


def _sections(args):
    value = args.get('sections')
    if isinstance(value, dict) and value:
        return {str(k): str(v) for k, v in value.items()}
    # Accept a single prompt as the dynamic request section.
    text = str(args.get('text') or args.get('prompt') or '')
    return {'request': text} if text else {}


def budget_create(cfg, args):
    total = int(args.get('total_tokens') or args.get('tokens') or 32000)
    if total < 100:
        raise ValueError('total_tokens must be at least 100')
    weights = {
        'system': 0.12, 'repo_map': 0.18, 'memory': 0.08, 'retrieval': 0.20,
        'tool_results': 0.14, 'history': 0.18, 'request': 0.10,
    }
    for key, value in dict(args.get('weights') or {}).items():
        if key in weights and isinstance(value, (int, float)) and value >= 0:
            weights[key] = float(value)
    scale = sum(weights.values()) or 1
    budgets = {k: max(16, int(total * v / scale)) for k, v in weights.items()}
    reserve = max(0, total - sum(budgets.values()))
    budgets['response_reserve'] = reserve
    return {'total_tokens': total, 'budgets': budgets, 'policy': 'instructions and the active request are trimmed last; stale tool output is trimmed first'}


def _fit_text(text, tokens, preserve='edges'):
    text = str(text or '')
    if estimate_tokens(text) <= tokens:
        return text, False
    chars = max(80, int(tokens * 3.7))
    if preserve == 'head':
        return text[:chars] + '\n…[trimmed to budget]…', True
    if preserve == 'tail':
        return '…[trimmed to budget]…\n' + text[-chars:], True
    return trim_middle(text, chars, 'trimmed to budget'), True


def budget_apply(cfg, args):
    sections = _sections(args)
    if not sections:
        raise ValueError('sections are required')
    budget = args.get('budgets') or budget_create(cfg, args).get('budgets')
    priority = args.get('priority') or ['system', 'request', 'history', 'memory', 'retrieval', 'repo_map', 'tool_results']
    fitted = {}
    report = []
    for name, text in sections.items():
        limit = int(budget.get(name, budget.get('retrieval', 4000)))
        preserve = 'tail' if name in ('history', 'tool_results') else 'edges'
        value, trimmed = _fit_text(text, limit, preserve)
        fitted[name] = value
        report.append({'section': name, 'before_tokens': estimate_tokens(text), 'after_tokens': estimate_tokens(value), 'budget': limit, 'trimmed': trimmed, 'priority': priority.index(name) if name in priority else len(priority)})
    return {'sections': fitted, 'report': report, 'total_tokens': sum(row['after_tokens'] for row in report)}


def _python_symbols(path, text):
    rows = []
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return rows
    imports = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imports.append((node.module or '') + ':' + ','.join(alias.name for alias in node.names))
    def endline(node):
        return getattr(node, 'end_lineno', getattr(node, 'lineno', 1))
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            kind = 'class' if isinstance(node, ast.ClassDef) else 'function'
            parent = ''
            for outer in ast.walk(tree):
                if outer is node or not isinstance(outer, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    continue
                if getattr(outer, 'lineno', 0) < getattr(node, 'lineno', 0) <= endline(outer):
                    if not parent or getattr(outer, 'lineno', 0) > getattr(parent, 'lineno', 0):
                        parent = outer
            args = ''
            if hasattr(node, 'args'):
                args = ','.join(a.arg for a in node.args.args)
            rows.append({
                'name': node.name, 'kind': kind, 'line': node.lineno, 'end_line': endline(node),
                'signature': f"{node.name}({args})" if kind == 'function' else node.name,
                'parent': getattr(parent, 'name', ''), 'imports': imports,
                'doc': ast.get_docstring(node) or '',
                'calls': sorted({getattr(x.func, 'id', getattr(getattr(x.func, 'attr', ''), 'strip', lambda: '')()) for x in ast.walk(node) if isinstance(x, ast.Call)} - {''}) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) else [],
            })
    return rows


def _javascript_symbols(path, text):
    rows = []
    patterns = [
        ('function', re.compile(r'^\s*(?:export\s+)?(?:async\s+)?function\s+([A-Za-z_$][\w$]*)\s*\(([^)]*)\)', re.M)),
        ('function', re.compile(r'^\s*(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?\(([^)]*)\)\s*=>', re.M)),
        ('class', re.compile(r'^\s*(?:export\s+)?class\s+([A-Za-z_$][\w$]*)', re.M)),
    ]
    for kind, pattern in patterns:
        for match in pattern.finditer(text):
            rows.append({'name': match.group(1), 'kind': kind, 'line': text.count('\n', 0, match.start()) + 1,
                         'end_line': text.count('\n', 0, match.end()) + 1, 'signature': match.group(1) + '(' + (match.group(2) if kind == 'function' else '') + ')',
                         'parent': '', 'imports': re.findall(r'^\s*import\s+.*?from\s+["\']([^"\']+)', text, re.M), 'doc': '', 'calls': []})
    return rows


def _symbols(path, text):
    suffix = path.suffix.lower()
    if suffix == '.py':
        return _python_symbols(path, text)
    if suffix in ('.js', '.jsx', '.ts', '.tsx', '.mjs', '.cjs'):
        return _javascript_symbols(path, text)
    return []


def _scan_symbols(root, max_files=5000):
    files = []
    all_symbols = []
    imports = {}
    for path in iter_workspace_files(root, max_files=max_files):
        text = read_source(path)
        rel = relpath(path, root)
        syms = _symbols(path, text)
        files.append({'path': rel, 'bytes': path.stat().st_size, 'sha256': file_sha256(path), 'symbols': len(syms), 'lines': text.count('\n') + 1})
        imports[rel] = sorted({imp.split(':', 1)[0] for sym in syms for imp in sym.get('imports', [])})
        for sym in syms:
            sym = dict(sym)
            sym['path'] = rel
            all_symbols.append(sym)
    return files, all_symbols, imports


def _pagerank(nodes, edges, iterations=12):
    if not nodes:
        return {}
    score = {n: 1.0 / len(nodes) for n in nodes}
    outgoing = defaultdict(list)
    for a, b in edges:
        if a in nodes and b in nodes:
            outgoing[a].append(b)
    for _ in range(iterations):
        nxt = {n: 0.15 / len(nodes) for n in nodes}
        for a in nodes:
            outs = outgoing.get(a) or []
            share = score[a] * 0.85 / (len(outs) or len(nodes))
            targets = outs or list(nodes)
            for b in targets:
                nxt[b] += share
        score = nxt
    return score


def repomap_build(cfg, args):
    root = _workspace(cfg, args)
    files, symbols, imports = _scan_symbols(root, int(args.get('max_files') or 5000))
    edges = []
    py_files = {row['path'] for row in files if row['path'].endswith('.py')}
    for path, imps in imports.items():
        stem = path.rsplit('/', 1)[-1].rsplit('.', 1)[0]
        for imp in imps:
            tail = imp.split('.')[-1]
            for target in py_files:
                if target.rsplit('/', 1)[-1].rsplit('.', 1)[0] == tail and target != path:
                    edges.append((path, target))
    ranks = _pagerank([row['path'] for row in files], edges)
    for sym in symbols:
        sym['rank'] = ranks.get(sym['path'], 0)
    data = {'created_at': utc_now(), 'root': str(root), 'files': files, 'symbols': symbols, 'import_edges': edges, 'file_rank': ranks, 'sha256': sha256_text(stable_json([files, symbols]))}
    _write_state(cfg, args, 'repomap.json', data)
    return {'files': len(files), 'symbols': len(symbols), 'edges': len(edges), 'path': str(_state(cfg, args) / 'repomap.json'), 'sha256': data['sha256']}


def _load_repomap(cfg, args):
    data = _json_state(cfg, args, 'repomap.json', None)
    if not data:
        data = repomap_build(cfg, args)
        data = _json_state(cfg, args, 'repomap.json', {})
    return data


def repomap_render(cfg, args):
    data = _load_repomap(cfg, args)
    budget = int(args.get('token_budget') or args.get('tokens') or 1800)
    symbols = sorted(data.get('symbols', []), key=lambda x: (x.get('rank', 0), -x.get('line', 0)), reverse=True)
    lines = []
    used = 0
    omitted = 0
    for sym in symbols:
        parent = (sym.get('parent') or '')
        sig = sym.get('signature') or sym['name']
        line = f"{sym['path']}:{sym['line']} {sym['kind']} {parent + '.' if parent else ''}{sig}"
        cost = estimate_tokens(line) + 2
        if used + cost > budget and lines:
            omitted += 1
            continue
        lines.append(line)
        used += cost
    text = '# Repository map\n' + '\n'.join(lines)
    if omitted:
        text += f'\n… {omitted} lower-ranked symbols omitted for budget …'
    return {'text': text, 'estimated_tokens': estimate_tokens(text), 'included': len(lines), 'omitted': omitted + max(0, len(symbols) - len(lines) - omitted), 'map_sha256': data.get('sha256')}


def manifest_build(cfg, args):
    root = _workspace(cfg, args)
    rows = []
    for path in iter_workspace_files(root, max_files=int(args.get('max_files') or 30000)):
        st = path.stat()
        rows.append({'path': relpath(path, root), 'sha256': file_sha256(path), 'bytes': st.st_size, 'mtime': st.st_mtime})
    name = safe_name(args.get('name') or 'current')
    data = {'name': name, 'created_at': utc_now(), 'root': str(root), 'files': sorted(rows, key=lambda x: x['path'])}
    data['sha256'] = sha256_text(stable_json(data['files']))
    path = _state(cfg, args) / 'manifests' / (name + '.json')
    write_json(path, data)
    return {'name': name, 'files': len(rows), 'sha256': data['sha256'], 'path': str(path)}


def manifest_diff(cfg, args):
    root = _workspace(cfg, args)
    name = safe_name(args.get('name') or 'current')
    old = read_json(_state(cfg, args) / 'manifests' / (name + '.json'), None)
    if not old:
        raise ValueError(f'Manifest {name!r} does not exist; run manifest_build first')
    current_rows = []
    for path in iter_workspace_files(root, max_files=int(args.get('max_files') or 30000)):
        st = path.stat()
        current_rows.append({'path': relpath(path, root), 'sha256': file_sha256(path), 'bytes': st.st_size, 'mtime': st.st_mtime})
    before = {x['path']: x for x in old.get('files', [])}
    now = {x['path']: x for x in current_rows}
    added = sorted(set(now) - set(before))
    removed = sorted(set(before) - set(now))
    modified = sorted(p for p in set(now) & set(before) if now[p]['sha256'] != before[p]['sha256'])
    return {'manifest': name, 'added': added, 'removed': removed, 'modified': modified, 'unchanged': len(set(now) & set(before)) - len(modified), 'current_files': len(now)}


def _bm25_data(root, max_files=10000):
    docs = []
    for path in iter_workspace_files(root, max_files=max_files):
        text = read_source(path)
        rel = relpath(path, root)
        toks = tokenize(text)
        counts = Counter(toks)
        docs.append({'path': rel, 'length': len(toks), 'counts': counts, 'text': text, 'sha256': file_sha256(path)})
    df = Counter()
    for doc in docs:
        df.update(doc['counts'].keys())
    avg = sum(d['length'] for d in docs) / max(1, len(docs))
    return docs, df, avg


def bm25_index(cfg, args):
    root = _workspace(cfg, args)
    docs, df, avg = _bm25_data(root, int(args.get('max_files') or 10000))
    data = {
        'created_at': utc_now(), 'root': str(root), 'avg_length': avg,
        'documents': [{**d, 'counts': dict(d['counts']), 'text': ''} for d in docs],
        'document_frequency': dict(df), 'sha256': sha256_text(stable_json([d['path'] + d['sha256'] for d in docs])),
    }
    _write_state(cfg, args, 'bm25-index.json', data)
    return {'documents': len(docs), 'terms': len(df), 'avg_length': round(avg, 1), 'sha256': data['sha256']}


def _bm25_saved_data(cfg, args):
    data = _json_state(cfg, args, 'bm25-index.json', None)
    if not data:
        return None
    docs = []
    for row in data.get('documents') or []:
        docs.append({'path': row.get('path', ''), 'length': int(row.get('length') or 0), 'counts': Counter(row.get('counts') or {}), 'text': '', 'sha256': row.get('sha256', '')})
    return docs, Counter(data.get('document_frequency') or {}), float(data.get('avg_length') or 1)


def _bm25_score(query, max_results=20, cfg=None, args=None):
    root = _workspace(cfg, args)
    saved = None if (args or {}).get('refresh') else _bm25_saved_data(cfg, args)
    index_state = 'saved'
    if saved:
        docs, df, avg = saved
    else:
        docs, df, avg = _bm25_data(root)
        index_state = 'live-scan'
    q = [t for t in tokenize(query) if re.match(r'[a-z0-9_]+$', t)]
    if not q:
        raise ValueError('query must contain letters or digits')
    k1, b = 1.5, 0.75
    rows = []
    n_docs = max(1, len(docs))
    for doc in docs:
        score = 0.0
        for term in set(q):
            freq = doc['counts'].get(term, 0)
            if not freq:
                continue
            idf = math.log(1 + (n_docs - df.get(term, 0) + 0.5) / (df.get(term, 0) + 0.5))
            score += idf * (freq * (k1 + 1)) / (freq + k1 * (1 - b + b * doc['length'] / max(1, avg)))
        if score:
            rows.append({'path': doc['path'], 'score': round(score, 4), 'snippet': compact_ws(doc.get('text', '')[:300]), 'sha256': doc['sha256']})
    rows = sorted(rows, key=lambda x: x['score'], reverse=True)[:max_results]
    for row in rows:
        if row['snippet']:
            continue
        text = read_source(root / row['path'], 200_000)
        pos = text.lower().find(q[0])
        row['snippet'] = compact_ws(text[max(0, pos - 120):pos + 300] if pos >= 0 else text[:300])
    for row in rows:
        row['index_state'] = index_state
    return rows


def bm25_search(cfg, args):
    rows = _bm25_score(str(args.get('query') or ''), int(args.get('limit') or 20), cfg, args)
    return {'query': args.get('query') or '', 'count': len(rows), 'results': rows, 'index_state': rows[0].get('index_state') if rows else ('saved' if _bm25_saved_data(cfg, args) and not args.get('refresh') else 'live-scan')}


def _chunks(root, max_files=5000):
    rows = []
    for path in iter_workspace_files(root, max_files=max_files):
        text = read_source(path)
        rel = relpath(path, root)
        lines = text.splitlines()
        syms = _symbols(path, text)
        if syms:
            for sym in syms:
                start = max(0, sym['line'] - 1)
                end = min(len(lines), max(sym.get('end_line') or sym['line'], sym['line']) + 80)
                body = '\n'.join(lines[start:end])
                rows.append({'id': f"{rel}:{sym['line']}:{sym['name']}", 'path': rel, 'name': sym['name'], 'kind': sym['kind'], 'line': sym['line'], 'text': body, 'tokens': tokenize(body)})
        elif path.suffix.lower() in ('.md', '.txt'):
            rows.append({'id': rel, 'path': rel, 'name': path.name, 'kind': 'document', 'line': 1, 'text': text[:12000], 'tokens': tokenize(text[:12000])})
    return rows


def _token_counts(tokens, limit=1000):
    counts = Counter(tokens)
    return {term: counts[term] for term in list(dict.fromkeys(tokens))[:limit]}


def chunk_index(cfg, args):
    root = _workspace(cfg, args)
    rows = _chunks(root, int(args.get('max_files') or 5000))
    data = {'created_at': utc_now(), 'chunks': [{**r, 'tokens': _token_counts(r['tokens'])} for r in rows], 'sha256': sha256_text(stable_json([r['id'] for r in rows]))}
    _write_state(cfg, args, 'chunk-index.json', data)
    return {'chunks': len(rows), 'sha256': data['sha256']}


def _saved_chunks(cfg, args):
    data = _json_state(cfg, args, 'chunk-index.json', None)
    if not data:
        return None
    rows = []
    for row in data.get('chunks') or []:
        tokens = row.get('tokens') or {}
        rows.append({**row, 'tokens': dict(tokens) if isinstance(tokens, dict) else list(tokens)})
    return rows


def chunk_search(cfg, args):
    root = _workspace(cfg, args)
    query = words(str(args.get('query') or ''))
    if not query:
        raise ValueError('query is required')
    saved = None if args.get('refresh') else _saved_chunks(cfg, args)
    chunks = saved if saved is not None else _chunks(root, int(args.get('max_files') or 3000))
    index_state = 'saved' if saved is not None else 'live-scan'
    rows = []
    for chunk in chunks:
        tokens = Counter(chunk['tokens'])
        overlap = sum(min(tokens.get(t, 0), 3) for t in query)
        phrase_bonus = 4 if str(args.get('query') or '').lower() in chunk['text'].lower() else 0
        name_bonus = sum(2 for t in query if t in chunk['name'].lower())
        if overlap or phrase_bonus or name_bonus:
            rows.append({'id': chunk['id'], 'path': chunk['path'], 'line': chunk['line'], 'name': chunk['name'], 'kind': chunk['kind'], 'score': overlap + phrase_bonus + name_bonus, 'text': trim_middle(chunk['text'], int(args.get('chars') or 2500)), 'index_state': index_state})
    rows.sort(key=lambda x: (x['score'], -x['line']), reverse=True)
    rows = rows[:int(args.get('limit') or 12)]
    return {'query': args.get('query') or '', 'count': len(rows), 'results': rows, 'index_state': index_state}


def fusion_rank(cfg, args):
    rankings = args.get('rankings')
    if not isinstance(rankings, list) or not rankings:
        raise ValueError('rankings must be a list of result lists')
    k = float(args.get('k') or 60)
    scores = defaultdict(float)
    evidence = defaultdict(dict)
    for source_index, rows in enumerate(rankings):
        source = str((rows or [{}])[0].get('source', f'view{source_index + 1}')) if isinstance(rows, list) and rows else f'view{source_index + 1}'
        for rank, row in enumerate(rows or [], 1):
            key = row.get('path') or row.get('id') or row.get('name') or json.dumps(row, sort_keys=True)[:100]
            scores[key] += 1 / (k + rank)
            evidence[key].setdefault('views', []).append({'source': source, 'rank': rank, 'score': row.get('score')})
            evidence[key].setdefault('row', row)
    merged = [{'key': key, 'score': round(score, 6), **evidence[key]} for key, score in scores.items()]
    merged.sort(key=lambda x: x['score'], reverse=True)
    return {'count': len(merged), 'results': merged[:int(args.get('limit') or 30)], 'k': k}


def recency_boost(cfg, args):
    rows = list(args.get('results') or [])
    if not rows:
        rows = bm25_search(cfg, args).get('results', [])
    half_life = float(args.get('half_life_days') or 14)
    root = _workspace(cfg, args)
    now = time.time()
    out = []
    for row in rows:
        path = root / str(row.get('path', ''))
        try:
            age_days = max(0, (now - path.stat().st_mtime) / 86400)
        except OSError:
            age_days = 999
        boost = math.exp(-age_days / max(1, half_life))
        out.append({**row, 'recency_boost': round(boost, 4), 'boosted_score': round(float(row.get('score') or 1) * (0.7 + boost), 4), 'age_days': round(age_days, 2)})
    out.sort(key=lambda x: x['boosted_score'], reverse=True)
    return {'results': out, 'half_life_days': half_life}


def agreement_check(cfg, args):
    rankings = args.get('rankings') or []
    if len(rankings) < 2:
        raise ValueError('at least two rankings are required')
    top = []
    for rows in rankings:
        keys = [str((row or {}).get('path') or (row or {}).get('id') or row) for row in (rows or [])[:int(args.get('top') or 3)]]
        top.append(keys)
    first = set(top[0])
    shared = [key for key in top[0] if all(key in set(keys) for keys in top[1:])]
    exact_order = all(keys == top[0] for keys in top[1:])
    confidence = 'high' if exact_order and first else 'medium' if shared else 'low'
    return {'agreement': bool(shared), 'exact_order': exact_order, 'shared_keys': shared, 'confidence': confidence, 'skip_expanded_search': confidence == 'high' and bool(args.get('allow_skip', True))}


def mmr_select(cfg, args):
    rows = list(args.get('results') or [])
    if not rows:
        rows = chunk_search(cfg, args).get('results', [])
    query_words = set(words(str(args.get('query') or '')))
    limit = int(args.get('limit') or 8)
    lambda_relevance = float(args.get('lambda') or 0.72)
    remaining = rows[:]
    selected = []
    while remaining and len(selected) < limit:
        best = None; best_score = -1e9
        for row in remaining:
            text = str(row.get('text') or row.get('snippet') or row.get('path') or '')
            toks = set(words(text))
            relevance = float(row.get('score') or 1) + len(query_words & toks)
            redundancy = 0
            for old in selected:
                old_tokens = set(words(str(old.get('text') or old.get('snippet') or old.get('path') or '')))
                union = len(toks | old_tokens) or 1
                redundancy = max(redundancy, len(toks & old_tokens) / union)
            score = lambda_relevance * relevance - (1 - lambda_relevance) * redundancy * 10
            if score > best_score:
                best_score = score; best = row
        selected.append(best)
        remaining.remove(best)
    return {'selected': selected, 'count': len(selected), 'lambda': lambda_relevance}


def rerank_keywords(cfg, args):
    rows = list(args.get('results') or [])
    query = str(args.get('query') or '')
    qwords = words(query)
    if not rows:
        rows = chunk_search(cfg, args).get('results', [])
    out = []
    for row in rows:
        hay = ' '.join(str(row.get(k) or '') for k in ('name', 'path', 'text', 'snippet')).lower()
        features = {
            'exact_phrase': 4 if query.lower() and query.lower() in hay else 0,
            'identifier_overlap': sum(2 for w in qwords if w in re.findall(r'[a-z_][a-z0-9_]*', hay)),
            'path_match': sum(1.5 for w in qwords if w in str(row.get('path', '')).lower()),
            'symbol_match': sum(2.5 for w in qwords if w in str(row.get('name', '')).lower()),
        }
        score = float(row.get('score') or 0) + sum(features.values())
        out.append({**row, 'rerank_score': round(score, 4), 'rerank_features': features})
    out.sort(key=lambda x: x['rerank_score'], reverse=True)
    return {'results': out, 'count': len(out)}


def symbol_graph_build(cfg, args):
    root = _workspace(cfg, args)
    state = _state(cfg, args)
    dbpath = state / 'symbol-graph.sqlite'
    if dbpath.exists():
        dbpath.unlink()
    conn = sqlite3.connect(dbpath)
    conn.execute('CREATE TABLE nodes(id TEXT PRIMARY KEY,name TEXT,kind TEXT,path TEXT,line INTEGER,signature TEXT,parent TEXT)')
    conn.execute('CREATE TABLE edges(source TEXT,target TEXT,kind TEXT,evidence TEXT)')
    files, symbols, imports = _scan_symbols(root, int(args.get('max_files') or 5000))
    node_ids = {}
    for sym in symbols:
        node_id = f"{sym['path']}:{sym['line']}:{sym['name']}"
        node_ids[(sym['path'], sym['name'])] = node_id
        conn.execute('INSERT OR REPLACE INTO nodes VALUES(?,?,?,?,?,?,?)', (node_id, sym['name'], sym['kind'], sym['path'], sym['line'], sym.get('signature', ''), sym.get('parent', '')))
    by_name = defaultdict(list)
    for (path, name), node_id in node_ids.items():
        by_name[name].append(node_id)
    edge_count = 0
    for sym in symbols:
        source = node_ids[(sym['path'], sym['name'])]
        if sym.get('parent'):
            for parent_id in by_name.get(sym['parent'], []):
                if parent_id.startswith(sym['path'] + ':'):
                    conn.execute('INSERT INTO edges VALUES(?,?,?,?)', (parent_id, source, 'CONTAINS', 'scope'))
                    edge_count += 1
        for call in sym.get('calls') or []:
            for target in by_name.get(call, []):
                conn.execute('INSERT INTO edges VALUES(?,?,?,?)', (source, target, 'CALLS', 'static call reference'))
                edge_count += 1
    conn.commit(); conn.close()
    return {'nodes': len(symbols), 'edges': edge_count, 'path': str(dbpath)}


def _graph(cfg, args):
    dbpath = _state(cfg, args) / 'symbol-graph.sqlite'
    if not dbpath.is_file():
        symbol_graph_build(cfg, args)
    conn = sqlite3.connect(dbpath)
    conn.row_factory = sqlite3.Row
    return conn


def symbol_refs(cfg, args):
    name = str(args.get('symbol') or args.get('name') or '')
    if not name:
        raise ValueError('symbol is required')
    conn = _graph(cfg, args)
    rows = [dict(x) for x in conn.execute('SELECT source AS node,evidence FROM edges WHERE target IN (SELECT id FROM nodes WHERE name=?) AND kind=?', (name, 'CALLS')).fetchall()]
    resolved = []
    for row in rows:
        node = conn.execute('SELECT * FROM nodes WHERE id=?', (row['node'],)).fetchone()
        if node:
            resolved.append({'path': node['path'], 'line': node['line'], 'name': node['name'], 'kind': node['kind'], 'evidence': row['evidence']})
    conn.close()
    return {'symbol': name, 'count': len(resolved), 'references': resolved}


def symbol_defs(cfg, args):
    name = str(args.get('symbol') or args.get('name') or '')
    if not name:
        raise ValueError('symbol is required')
    conn = _graph(cfg, args)
    rows = [dict(x) for x in conn.execute('SELECT * FROM nodes WHERE name=? ORDER BY path,line', (name,)).fetchall()]
    conn.close()
    return {'symbol': name, 'count': len(rows), 'definitions': rows}


def impact_radius(cfg, args):
    target = str(args.get('path') or args.get('symbol') or '')
    if not target:
        raise ValueError('path or symbol is required')
    conn = _graph(cfg, args)
    nodes = [dict(x) for x in conn.execute('SELECT * FROM nodes WHERE path LIKE ? OR name=?', ('%' + target.strip('/') + '%', target)).fetchall()]
    impacted = {}
    for node in nodes:
        for edge in conn.execute('SELECT * FROM edges WHERE target=? OR source=?', (node['id'], node['id'])).fetchall():
            other = edge['source'] if edge['target'] == node['id'] else edge['target']
            ref = conn.execute('SELECT * FROM nodes WHERE id=?', (other,)).fetchone()
            if ref:
                impacted[ref['path']] = {'path': ref['path'], 'symbols': impacted.get(ref['path'], {}).get('symbols', set())}
                impacted[ref['path']]['symbols'].add(ref['name'])
    conn.close()
    rows = []
    for path, row in impacted.items():
        rows.append({'path': path, 'symbols': sorted(row['symbols']), 'risk': 'direct dependency'})
    return {'target': target, 'matched_nodes': len(nodes), 'impacted_files': rows, 'test_candidates': sorted({'tests/test_' + Path(p['path']).stem + '.py' for p in rows if not p['path'].startswith('tests/')})}


def context_compose(cfg, args):
    sections = _sections(args)
    if not sections:
        raise ValueError('sections are required')
    stable_order = ['system', 'tools', 'instructions', 'repo_map', 'memory', 'retrieval']
    dynamic_order = ['history', 'tool_results', 'handoff', 'request']
    ordered = []
    for name in stable_order + dynamic_order:
        if name in sections:
            ordered.append((name, sections[name]))
    for name, value in sections.items():
        if name not in [x[0] for x in ordered]:
            ordered.append((name, value))
    blocks = []
    boundaries = []
    pos = 0
    for name, text in ordered:
        block = f'<context-section name="{name}">\n{text}\n</context-section>'
        blocks.append(block)
        boundaries.append({'section': name, 'start': pos, 'tokens': estimate_tokens(block), 'cache_class': 'stable' if name in stable_order else 'volatile'})
        pos += len(block)
    return {'prompt': '\n\n'.join(blocks), 'boundaries': boundaries, 'estimated_tokens': sum(x['tokens'] for x in boundaries), 'cache_strategy': 'stable sections precede volatile sections'}


def cache_breakpoints(cfg, args):
    compose = context_compose(cfg, args) if args.get('sections') else {'boundaries': args.get('boundaries') or []}
    points = []
    stable_run = 0
    for row in compose['boundaries']:
        if row['cache_class'] == 'stable':
            stable_run += row['tokens']
        elif stable_run >= int(args.get('minimum_tokens') or 1024):
            points.append({'after_section': row['section'], 'stable_prefix_tokens': stable_run, 'recommended_ttl': args.get('ttl') or '1h'})
            stable_run = 0
    return {'breakpoints': points, 'rationale': 'place breakpoints only after large stable prefixes; volatile content belongs after them'}


def cache_health(cfg, args):
    state = _state(cfg, args)
    ledger = read_jsonl(state / 'cache-health.jsonl', 100)
    current = {'time': utc_now(), 'stable_prefix_hash': sha256_text(str(args.get('stable_prefix') or args.get('prefix') or '')), 'stable_tokens': int(args.get('stable_tokens') or 0), 'total_tokens': int(args.get('total_tokens') or 0), 'cache_read_tokens': int(args.get('cache_read_tokens') or 0)}
    if args.get('record', True):
        append_jsonl(state / 'cache-health.jsonl', current)
    hit_rate = current['cache_read_tokens'] / current['total_tokens'] if current['total_tokens'] else 0
    changed = bool(ledger and ledger[-1].get('stable_prefix_hash') != current['stable_prefix_hash'])
    return {'cache_hit_rate': round(hit_rate, 4), 'healthy': hit_rate >= float(args.get('target') or 0.8), 'prefix_changed_since_last': changed, 'recommendations': ['keep stable instructions before volatile content' if changed else 'prefix stable', 'avoid changing tool definitions every turn' if changed else 'continue monitoring']}


def token_ledger(cfg, args):
    state = _state(cfg, args)
    sections = _sections(args)
    row = {'id': uid('ledger'), 'time': utc_now(), 'chat_id': args.get('chat_id') or cfg.get('_browser_session'), 'sections': {k: estimate_tokens(v) for k, v in sections.items()}, 'metadata': {k: v for k, v in args.items() if k in ('model', 'profile', 'feature', 'cache_read_tokens')}}
    row['total_tokens'] = sum(row['sections'].values())
    append_jsonl(state / 'token-ledger.jsonl', row)
    return row


def context_pressure(cfg, args):
    window = int(args.get('window_tokens') or args.get('context_window') or 128000)
    used = int(args.get('used_tokens') or 0)
    if not used and args.get('sections'):
        used = sum(estimate_tokens(v) for v in _sections(args).values())
    history = read_jsonl(_state(cfg, args) / 'token-ledger.jsonl', 12)
    rates = []
    for a, b in zip(history, history[1:]):
        delta = b.get('total_tokens', 0) - a.get('total_tokens', 0)
        if delta > 0: rates.append(delta)
    burn = sum(rates) / len(rates) if rates else int(args.get('burn_rate') or max(500, used * 0.08))
    remaining = max(0, window - used)
    return {'window_tokens': window, 'used_tokens': used, 'utilization': round(used / window, 4), 'remaining_tokens': remaining, 'burn_rate_per_turn': round(burn, 1), 'estimated_turns_remaining': round(remaining / max(1, burn), 1), 'action': 'compact or delegate' if used / window >= float(args.get('threshold') or 0.75) else 'continue'}


def compression_plan(cfg, args):
    pressure = context_pressure(cfg, args)
    classes = {
        'system': {'compressible': False, 'reason': 'instructions must stay exact'},
        'request': {'compressible': False, 'reason': 'user intent must stay exact'},
        'history': {'compressible': True, 'max_ratio': 0.35, 'reason': 'older turns can become structured state'},
        'tool_results': {'compressible': True, 'max_ratio': 0.2, 'reason': 'stale outputs can become placeholders'},
        'retrieval': {'compressible': True, 'max_ratio': 0.6, 'reason': 'evidence can be reranked and deduplicated'},
        'memory': {'compressible': True, 'max_ratio': 0.7, 'reason': 'only relevant notes belong in context'},
    }
    return {'pressure': pressure, 'classes': classes, 'first_actions': ['clear stale tool outputs', 'deduplicate retrieval', 'compact oldest history', 'never compress active instructions or request'] if pressure['action'] != 'continue' else ['monitor']}


def compact_history(cfg, args):
    messages = list(args.get('messages') or [])
    if not messages:
        raise ValueError('messages are required')
    keep_recent = int(args.get('keep_recent') or 8)
    threshold = int(args.get('threshold_tokens') or 12000)
    total = sum(estimate_tokens(m.get('content', '')) for m in messages)
    if total <= threshold or len(messages) <= keep_recent:
        return {'messages': messages, 'compacted': False, 'total_tokens': total}
    old = messages[:-keep_recent]
    recent = messages[-keep_recent:]
    decisions = []
    files = set()
    errors = []
    for m in old:
        text = str(m.get('content') or '')
        for match in re.findall(r'(?:decided|decision|must|important|because)[^\n.]{0,160}', text, re.I):
            decisions.append(compact_ws(match)[:220])
        files.update(re.findall(r'[\w./\\-]+\.(?:py|js|ts|md|json|css|html|ps1)', text))
        if re.search(r'error|failed|exception|traceback', text, re.I):
            errors.append(compact_ws(text)[:300])
    summary = {
        'role': 'system', 'compacted_history': True,
        'content': 'Structured compacted history:\n' + json.dumps({'turns_compacted': len(old), 'decisions': decisions[-12:], 'files_mentioned': sorted(files)[:40], 'errors_to_remember': errors[-6:]}, indent=2)
    }
    return {'messages': [summary] + recent, 'compacted': True, 'before_tokens': total, 'after_tokens': estimate_tokens(summary['content']) + sum(estimate_tokens(m.get('content', '')) for m in recent), 'summary': summary['content']}


def tool_result_clear(cfg, args):
    messages = list(args.get('messages') or [])
    keep_last = int(args.get('keep_last_tool_results') or 4)
    tool_positions = [i for i, m in enumerate(messages) if m.get('role') == 'tool']
    clear = set(tool_positions[:-keep_last]) if len(tool_positions) > keep_last else set()
    out = []
    cleared = 0
    saved = 0
    for i, m in enumerate(messages):
        if i in clear:
            content = str(m.get('content') or '')
            saved += estimate_tokens(content)
            cleared += 1
            meta = {'cleared_tokens_estimate': estimate_tokens(content), 'tool_call_id': m.get('tool_call_id'), 'can_repeat': True}
            m = {**m, 'content': '[cleared tool result: ' + json.dumps(meta, sort_keys=True) + ']'}
        out.append(m)
    return {'messages': out, 'cleared': cleared, 'estimated_tokens_saved': saved, 'kept_recent_tool_results': keep_last}


def clash_detect(cfg, args):
    texts = []
    if args.get('messages'):
        texts = [str(m.get('content') or '') for m in args['messages']]
    elif args.get('text'):
        texts = str(args['text']).splitlines()
    patterns = []
    for i, text in enumerate(texts):
        lower = text.lower()
        positive = re.findall(r'\b(?:must|always|required|only|use|do)\b[^.\n]{0,100}', lower)
        negative = re.findall(r'\b(?:never|must not|do not|forbidden|without)\b[^.\n]{0,100}', lower)
        for p in positive:
            key = re.sub(r'\W+', ' ', p)[:60]
            for n in negative:
                shared = set(words(key)) & set(words(n))
                if len(shared) >= 2:
                    patterns.append({'index': i, 'positive': p, 'negative': n, 'shared_terms': sorted(shared), 'confidence': 'review'})
    return {'clashes': patterns[:int(args.get('limit') or 20)], 'count': len(patterns), 'guidance': 'remove superseded assumptions instead of appending corrections around them'}


def memory_write(cfg, args):
    text = str(args.get('text') or args.get('value') or '').strip()
    if not text:
        raise ValueError('text is required')
    state = _state(cfg, args)
    row = {'id': uid('mem'), 'time': utc_now(), 'text': bounded_text(text, 3000), 'tags': sorted(set(words(' '.join(args.get('tags') or [])) or words(text)[:8])), 'workspace': str(_workspace(cfg, args)), 'confidence': args.get('confidence') or 'inferred', 'source': args.get('source') or 'agent', 'review_after': args.get('review_after') or ''}
    append_jsonl(state / 'memory.jsonl', row)
    return row


def memory_search(cfg, args):
    query = words(str(args.get('query') or ''))
    rows = read_jsonl(_state(cfg, args) / 'memory.jsonl')
    out = []
    for row in rows:
        hay = set(words(row.get('text', ''))) | set(row.get('tags') or [])
        score = len(set(query) & hay)
        if not query or score:
            out.append({**row, 'score': score})
    out.sort(key=lambda x: (x['score'], x['time']), reverse=True)
    return {'count': len(out), 'memories': out[:int(args.get('limit') or 10)]}


def memory_prune(cfg, args):
    rows = read_jsonl(_state(cfg, args) / 'memory.jsonl')
    seen = {}
    duplicates = []
    stale = []
    for row in rows:
        key = compact_ws(row.get('text', '')).lower()[:180]
        if key in seen:
            duplicates.append({'keep': seen[key]['id'], 'review': row['id'], 'reason': 'duplicate text prefix'})
        else:
            seen[key] = row
        if row.get('review_after') and row['review_after'] < utc_now():
            stale.append({'id': row['id'], 'reason': 'review date passed'})
    return {'count': len(rows), 'duplicates': duplicates, 'stale': stale, 'plan': 'review before deleting; memory is evidence-bearing project state'}


_SKILL_INDEX_CACHE = {}


def _skill_index_row(base_name, child, doc):
    text = read_source(doc, 3000)
    title = next((line.strip('# ').strip() for line in text.splitlines() if line.strip()), child.name)
    return {'name': child.name, 'kind': base_name[:-1], 'title': title, 'path': str(doc), 'estimated_metadata_tokens': estimate_tokens(child.name + title)}


def skill_index(cfg, args):
    root = Path(__file__).resolve().parent.parent
    cache_key = str(root)
    cached = _SKILL_INDEX_CACHE.get(cache_key)
    if cached and not args.get('refresh') and time.time() - cached[0] < float(args.get('cache_seconds') or 60):
        rows = cached[1]
        return {'count': len(rows), 'skills': rows, 'cached': True, 'progressive_disclosure': 'load the named document only when its task appears'}
    docs = []
    for base in (root / 'skills', root / 'mccode' / 'guides'):
        if not base.is_dir():
            continue
        for child in base.iterdir():
            if not child.is_dir():
                continue
            doc = child / ('SKILL.md' if base.name == 'skills' else 'ToolUse.md')
            if doc.is_file():
                docs.append((base.name, child, doc))
    workers = min(16, max(1, len(docs)))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        rows = list(pool.map(lambda item: _skill_index_row(*item), docs))
    rows.sort(key=lambda row: (row['kind'], row['name']))
    _SKILL_INDEX_CACHE[cache_key] = (time.time(), rows)
    return {'count': len(rows), 'skills': rows, 'cached': False, 'progressive_disclosure': 'load the named document only when its task appears'}


def plan_write(cfg, args):
    title = str(args.get('title') or args.get('goal') or 'Work plan').strip()
    tasks = args.get('tasks') or []
    if isinstance(tasks, str):
        tasks = [line.strip('- []xX ') for line in tasks.splitlines() if line.strip()]
    if not tasks:
        raise ValueError('tasks are required')
    plan_id = safe_name(args.get('id') or uid('plan'))
    lines = [f'# {title}', '', f'Created: {utc_now()}', '', '## Tasks']
    for task in tasks:
        if isinstance(task, dict):
            lines.append(f"- [{'x' if task.get('status') == 'completed' else ' '}] {task.get('content') or task.get('title')}" + (f" — owner `{task.get('owner')}`" if task.get('owner') else ''))
        else:
            lines.append(f'- [ ] {task}')
    if args.get('acceptance'):
        lines += ['', '## Acceptance criteria'] + [f'- [ ] {x}' for x in (args.get('acceptance') if isinstance(args.get('acceptance'), list) else [args.get('acceptance')])]
    if args.get('risks'):
        lines += ['', '## Risks'] + [f'- {x}' for x in (args.get('risks') if isinstance(args.get('risks'), list) else [args.get('risks')])]
    path = _state(cfg, args) / 'plans' / (plan_id + '.md')
    atomic_write(path, '\n'.join(lines) + '\n')
    return {'id': plan_id, 'path': str(path), 'tasks': len(tasks)}


def plan_status(cfg, args):
    plan_id = safe_name(args.get('id') or '')
    path = _state(cfg, args) / 'plans' / (plan_id + '.md') if plan_id else Path(str(args.get('path') or ''))
    if not path.is_file():
        raise ValueError('plan not found')
    lines = path.read_text('utf-8', errors='replace').splitlines()
    rows = []
    for n, line in enumerate(lines, 1):
        m = re.match(r'- \[([ xX])\]\s+(.*)', line.strip())
        if m:
            rows.append({'line': n, 'done': m.group(1).lower() == 'x', 'text': m.group(2)})
    done = sum(1 for x in rows if x['done'])
    return {'path': str(path), 'total': len(rows), 'completed': done, 'percent': round(done / len(rows) * 100, 1) if rows else 0, 'open_items': [x for x in rows if not x['done']], 'verified': done == len(rows) and bool(rows)}


def handoff_create(cfg, args):
    handoff = {
        'id': uid('handoff'), 'time': utc_now(), 'objective': str(args.get('objective') or args.get('goal') or ''),
        'current_state': str(args.get('current_state') or ''), 'decisions': list(args.get('decisions') or []),
        'important_files': list(args.get('important_files') or []), 'commands': list(args.get('commands') or []),
        'failures': list(args.get('failures') or []), 'next_steps': list(args.get('next_steps') or []),
        'acceptance': list(args.get('acceptance') or []), 'workspace': str(_workspace(cfg, args)),
    }
    if not handoff['objective']:
        raise ValueError('objective is required')
    path = _state(cfg, args) / 'handoffs' / (handoff['id'] + '.json')
    write_json(path, handoff)
    return {**handoff, 'path': str(path)}


def handoff_resume(cfg, args):
    ident = str(args.get('id') or '')
    folder = _state(cfg, args) / 'handoffs'
    if ident:
        path = folder / (ident + '.json')
    else:
        files = sorted(folder.glob('handoff-*.json'), key=lambda p: p.stat().st_mtime, reverse=True)
        path = files[0] if files else Path('/missing')
    data = read_json(path, None)
    if not data:
        raise ValueError('handoff not found')
    checklist = ['Read important files before editing', 'Repeat only failed/unverified commands', 'Check acceptance criteria before completion'] + [str(x) for x in data.get('next_steps', [])]
    return {'handoff': data, 'resume_checklist': checklist, 'context_block': json.dumps({k: data[k] for k in ('objective', 'current_state', 'decisions', 'important_files', 'commands', 'failures', 'next_steps')}, indent=2)}


def position_order(cfg, args):
    sections = _sections(args)
    if not sections:
        raise ValueError('sections are required')
    priority = {'system': 0, 'instructions': 1, 'constraints': 2, 'repo_map': 3, 'memory': 4, 'retrieval': 5, 'history': 6, 'evidence': 7, 'request': 99}
    ordered = sorted(sections.items(), key=lambda kv: (priority.get(kv[0], 50), kv[0] == 'request'))
    explanation = [{'section': k, 'position': i + 1, 'reason': 'fresh user intent is placed near the end' if k == 'request' else 'critical instructions appear early' if i < 3 else 'supporting evidence stays middle-to-late'} for i, (k, _) in enumerate(ordered)]
    return {'ordered_sections': [k for k, _ in ordered], 'explanation': explanation, 'composed': '\n\n'.join(f'[{k}]\n{v}' for k, v in ordered)}


def retrieval_pipeline(cfg, args):
    query = str(args.get('query') or '')
    if not query:
        raise ValueError('query is required')
    lexical = bm25_search(cfg, args | {'limit': int(args.get('limit') or 20)}).get('results', [])
    chunks = chunk_search(cfg, args | {'limit': int(args.get('limit') or 20)}).get('results', [])
    fused = fusion_rank(cfg, {'rankings': [[{**x, 'source': 'lexical'} for x in lexical], [{**x, 'source': 'chunks'} for x in chunks]], 'limit': int(args.get('limit') or 20)})['results']
    reranked = rerank_keywords(cfg, {'query': query, 'results': [x.get('row') or x for x in fused]})['results']
    selected = mmr_select(cfg, {'query': query, 'results': reranked, 'limit': int(args.get('limit') or 8)})['selected']
    text = []
    for row in selected:
        text.append(f"## {row.get('path')}:{row.get('line', 1)} {row.get('name', '')}\n{trim_middle(row.get('text') or row.get('snippet') or '', int(args.get('chars_per_result') or 1800))}")
    return {'query': query, 'selected': selected, 'count': len(selected), 'context': '\n\n'.join(text), 'estimated_tokens': estimate_tokens('\n\n'.join(text)), 'views': {'lexical': len(lexical), 'chunks': len(chunks), 'fused': len(fused)}}


def context_snapshot(cfg, args):
    sections = _sections(args)
    rows = []
    for name, text in sections.items():
        rows.append({'section': name, 'chars': len(text), 'estimated_tokens': estimate_tokens(text), 'sha256': sha256_text(text), 'omitted': False})
    row = {'id': uid('ctx'), 'time': utc_now(), 'sections': rows, 'total_tokens': sum(x['estimated_tokens'] for x in rows), 'notes': str(args.get('notes') or '')}
    path = _state(cfg, args) / 'snapshots' / (row['id'] + '.json')
    write_json(path, row)
    return {**row, 'path': str(path)}


def index_freshness_check(cfg, args):
    root = _workspace(cfg, args)
    state = _state(cfg, args)
    repomap = read_json(state / 'repomap.json', {})
    rows = repomap.get('files') or []
    missing_index = not rows
    changed = []
    checked = 0
    for row in rows[:int(args.get('max_files') or 10000)]:
        path = root / row.get('path', '')
        checked += 1
        if not path.is_file():
            changed.append({'path': row.get('path'), 'state': 'removed'})
            continue
        if file_sha256(path) != row.get('sha256'):
            changed.append({'path': row.get('path'), 'state': 'modified'})
    current_paths = {relpath(p, root) for p in iter_workspace_files(root, max_files=int(args.get('max_files') or 10000))}
    indexed_paths = {row.get('path') for row in rows}
    added = sorted(current_paths - indexed_paths)
    removed = sorted(indexed_paths - current_paths)
    bm25_exists = (state / 'bm25-index.json').is_file()
    chunks_exist = (state / 'chunk-index.json').is_file()
    stale = missing_index or bool(changed or added or removed) or not bm25_exists or not chunks_exist
    return {
        'fresh': not stale, 'stale': stale, 'missing_repo_map': missing_index,
        'modified': changed[:int(args.get('limit') or 100)], 'added': added[:int(args.get('limit') or 100)],
        'removed': removed[:int(args.get('limit') or 100)], 'checked_files': checked,
        'indexes': {'repomap': bool(rows), 'bm25': bm25_exists, 'chunks': chunks_exist},
        'recommended_action': 'rebuild repo map and retrieval indexes before relying on them' if stale else 'indexes can be used',
    }


def cleanup(cfg, args):
    state = _state(cfg, args)
    scratch = state / 'scratch'
    removed = 0
    if args.get('prune_scratch', True) and scratch.exists():
        for path in scratch.glob('**/*'):
            if path.is_file():
                try: path.unlink(); removed += 1
                except OSError: pass
        try: shutil.rmtree(scratch, ignore_errors=True)
        except Exception: pass
    return {'closed_handles': 0, 'scratch_files_removed': removed, 'preserved': ['repomap.json', 'manifests', 'memory.jsonl', 'plans', 'handoffs', 'token-ledger.jsonl'], 'message': 'Context artifacts are file-backed; no background process remains owned by this module.'}


DISPATCH = {name: globals().get(name) for name in family_actions('context')}


def run(cfg, args):
    action = str((args or {}).get('action') or '')
    fn = DISPATCH.get(action)
    if not fn:
        raise ValueError('Unknown context_engine action. Valid actions: ' + ', '.join(family_actions('context')))
    return fn(cfg, args or {})
