"""Project history and code intelligence for McCode² workspaces."""
from __future__ import annotations

import ast
import html
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import time
from collections import Counter, defaultdict
from pathlib import Path

from . import backups

SKIP_DIRS = {'.git', '.venv', 'venv', 'node_modules', '__pycache__', '.pytest_cache', 'dist', 'build', 'backup', '.mccode', 'reference'}
SOURCE_EXTS = {'.py', '.js', '.jsx', '.ts', '.tsx', '.css', '.html', '.json', '.md', '.toml', '.yaml', '.yml'}


def workspace_root(workspace):
    root = Path(workspace).resolve()
    if not root.is_dir():
        raise ValueError('Workspace does not exist')
    return root


def iter_files(root, exts=None, limit=5000):
    count = 0
    for folder, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in names:
            path = Path(folder) / name
            if exts and path.suffix.lower() not in exts:
                continue
            count += 1
            if count > limit:
                return
            yield path


def semantic_timeline(workspace, limit=50):
    root = workspace_root(workspace)
    data = backups.command(root, {'action': 'list', 'limit': max(1, min(200, int(limit)))})
    rows = []
    for entry in data.get('versions', []):
        label = entry.get('label') or ''
        kind = 'verification' if re.search(r'test|verify|check', label, re.I) else 'agent-run' if re.search(r'agent|run|harness', label, re.I) else 'manual'
        rows.append(entry | {'kind': kind, 'summary': f"{entry.get('changed', 0)} changed / {entry.get('files', 0)} tracked"})
    return {'workspace': str(root), 'count': len(rows), 'versions': rows, 'backup_dir': data.get('dir')}


def _version_diff(root, older, newer=None, path=None):
    args = {'action': 'diff', 'version': int(older)}
    if newer:
        args['version2'] = int(newer)
    if path:
        args['path'] = path
    return backups.command(root, args)


def change_autopsy(workspace, question, *, limit=30):
    """Answer 'when did X change?' using checkpoint diffs and content evidence."""
    root = workspace_root(workspace)
    query = str(question or '').strip().lower()
    if not query:
        raise ValueError('A question or search phrase is required')
    terms = [x for x in re.findall(r'[a-z0-9_./-]{3,}', query) if x not in {'when', 'did', 'the', 'this', 'that', 'break', 'change', 'why', 'what'}]
    if not terms:
        terms = [query]
    listing = backups.command(root, {'action': 'list', 'limit': max(2, min(100, int(limit)))}).get('versions', [])
    listing = list(reversed(listing))  # oldest -> newest
    evidence = []
    previous = None
    for entry in listing:
        if previous is None:
            previous = entry
            continue
        try:
            diff = _version_diff(root, previous['n'], entry['n'])
        except Exception as exc:
            evidence.append({'checkpoint': entry['n'], 'error': str(exc)})
            previous = entry
            continue
        paths = diff.get('added', []) + diff.get('removed', []) + diff.get('modified', [])
        scored = []
        for rel in paths:
            score = sum(1 for term in terms if term in rel.lower())
            detail = ''
            if len(terms) > 0 and score == 0:
                try:
                    d = _version_diff(root, previous['n'], entry['n'], rel).get('diff', '')[:200000]
                    score = sum(2 for term in terms if term in d.lower())
                    if score:
                        lines = [line for line in d.splitlines() if any(term in line.lower() for term in terms)]
                        detail = '\n'.join(lines[:8])[:2000]
                except Exception:
                    pass
            if score:
                scored.append({'path': rel, 'score': score, 'detail': detail})
        if scored:
            evidence.append({'from': previous['n'], 'to': entry['n'], 'time': entry.get('ts'), 'label': entry.get('label'),
                             'matches': sorted(scored, key=lambda x: x['score'], reverse=True)[:20]})
        previous = entry
    evidence.reverse()
    return {'question': question, 'terms': terms, 'matches': evidence,
            'answer': (f"Most recent matching checkpoint transition: {evidence[0]['from']} → {evidence[0]['to']} ({evidence[0]['time']})." if evidence else 'No checkpoint transition matched the question terms.')}


def materialize_version(workspace, version, destination):
    root = workspace_root(workspace)
    dest = Path(destination)
    files = backups._manifest_files(root, int(version))  # internal but same application boundary
    for rel, meta in files.items():
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(backups._blob(root, meta['sha']))
    return {'version': int(version), 'files': len(files), 'destination': str(dest)}


def bisect_checkpoints(workspace, command, *, versions=None, timeout=60, max_trials=8):
    """Run a check against materialized checkpoint copies and narrow a regression.

    This is intentionally copy-based: the live workspace is never restored or
    mutated. Dependency directories excluded from snapshots may make some project
    commands non-representative; the result reports that limitation honestly.
    """
    root = workspace_root(workspace)
    command = str(command or '').strip()
    if not command:
        raise ValueError('A test command is required')
    listing = backups.command(root, {'action': 'list', 'limit': 100}).get('versions', [])
    candidates = sorted((int(v['n']) for v in listing if not versions or int(v['n']) in versions))
    if len(candidates) < 2:
        raise ValueError('At least two checkpoints are required for bisect')
    results = {}

    def run_version(version):
        if version in results:
            return results[version]
        with tempfile.TemporaryDirectory(prefix='mccode-bisect-') as temp:
            materialize_version(root, version, temp)
            started = time.perf_counter()
            try:
                proc = subprocess.run(command, shell=True, cwd=temp, text=True, stdout=subprocess.PIPE,
                                      stderr=subprocess.STDOUT, timeout=max(5, int(timeout)))
                row = {'version': version, 'exit_code': proc.returncode, 'passed': proc.returncode == 0,
                       'output': proc.stdout[-4000:], 'duration_ms': round((time.perf_counter() - started) * 1000, 1)}
            except subprocess.TimeoutExpired as exc:
                row = {'version': version, 'exit_code': None, 'passed': False, 'output': str(exc), 'duration_ms': timeout * 1000}
        results[version] = row
        return row

    trials = []
    low, high = candidates[0], candidates[-1]
    trials.append(run_version(low))
    trials.append(run_version(high))
    if results[low]['passed'] == results[high]['passed']:
        return {'conclusive': False, 'reason': 'oldest and newest checkpoints have the same result; bisect cannot isolate a regression transition',
                'trials': trials, 'limitation': 'Snapshots omit dependency/build directories, so copied checks may not represent the original environment.'}
    while len(trials) < max_trials:
        unknown = [v for v in candidates if low < v < high and v not in results]
        if not unknown:
            break
        mid = unknown[len(unknown) // 2]
        row = run_version(mid)
        trials.append(row)
        if row['passed'] == results[low]['passed']:
            low = mid
        else:
            high = mid
    transition = {'pass': low, 'fail': high} if results[low]['passed'] and not results[high]['passed'] else {'pass': high, 'fail': low}
    return {'conclusive': abs(high - low) <= 1, 'transition': transition, 'trials': trials,
            'limitation': 'Snapshots omit dependency/build directories, so copied checks may not represent the original environment.'}


def git_churn(workspace, limit=500):
    root = workspace_root(workspace)
    try:
        proc = subprocess.run(['git', 'log', '--numstat', '--format=commit:%H', '--', '.'], cwd=root,
                              text=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=15)
    except (OSError, subprocess.SubprocessError):
        return {}
    if proc.returncode != 0:
        return {}
    churn = Counter()
    for line in proc.stdout.splitlines()[:20000]:
        parts = line.split('\t')
        if len(parts) == 3 and parts[0].isdigit() and not parts[2].startswith('backup/'):
            churn[parts[2]] += int(parts[0]) + int(parts[1] or 0)
    return dict(churn.most_common(limit))


def classify_checkpoint_label(label):
    label = str(label or '')
    run = re.search(r'\brun-([0-9a-f]{6,12})\b', label, re.I)
    if run:
        return {'origin': 'agent', 'run_id': run.group(1), 'label': label}
    if re.search(r'\b(?:agent|harness|subagent)\b', label, re.I):
        return {'origin': 'agent', 'run_id': '', 'label': label}
    if re.search(r'\b(?:manual|user|human)\b', label, re.I):
        return {'origin': 'user/manual', 'run_id': '', 'label': label}
    return {'origin': 'local/unknown', 'run_id': '', 'label': label}


def checkpoint_provenance_map(root, versions, *, max_versions=35):
    """Map files to the latest checkpoint transition and the actor encoded in its label."""
    ordered = list(reversed(list(versions or [])))[-max(2, int(max_versions)):]
    latest = {}
    previous = {}
    for entry in ordered:
        try:
            files = backups._manifest_files(root, int(entry['n']))
        except Exception:
            previous = {}
            continue
        for rel in set(files) | set(previous):
            old = (previous.get(rel) or {}).get('sha')
            new = (files.get(rel) or {}).get('sha')
            if old != new:
                change = {'version': entry.get('n'), 'time': entry.get('ts'), 'state': 'removed' if new is None else 'added' if old is None else 'modified'}
                change.update(classify_checkpoint_label(entry.get('label')))
                latest[rel] = change
        previous = files
    return latest


def provenance_heatmap(workspace, path=''):
    root = workspace_root(workspace)
    churn = git_churn(root)
    rows = []
    targets = [root / path] if path else list(iter_files(root, {'.py', '.js', '.ts', '.tsx', '.jsx'}, 1200))
    versions = backups.command(root, {'action': 'list', 'limit': 50}).get('versions', [])
    total_checkpoints = max(1, len(versions))
    checkpoint_actors = checkpoint_provenance_map(root, versions)
    for target in targets:
        if target.is_dir() or not target.is_file():
            continue
        try:
            rel = target.relative_to(root).as_posix()
            text = target.read_text('utf-8', errors='ignore')
        except (OSError, ValueError):
            continue
        lines = text.splitlines()
        max_len = max((len(x) for x in lines), default=0)
        long_lines = sum(1 for x in lines if len(x) > 140)
        change = checkpoint_actors.get(rel) or {}
        provenance = change.get('origin') or ('git-history' if rel in churn else 'untracked/local')
        rows.append({'file': rel, 'lines': len(lines), 'bytes': target.stat().st_size, 'churn': churn.get(rel, 0),
                     'long_lines': long_lines, 'max_line': max_len, 'checkpoint_coverage': min(1, total_checkpoints / 10),
                     'provenance': provenance, 'latest_checkpoint_change': change})
    rows.sort(key=lambda x: (x['churn'], x['lines']), reverse=True)
    report = {'count': len(rows), 'files': rows[:300], 'legend': 'churn is added+deleted lines from git history; provenance combines git history with the latest McCode checkpoint label (agent run id when available); unknown labels are not treated as human or agent evidence'}
    if path and (root / path).is_file():
        report['line_detail'] = git_line_provenance(root, Path(path).as_posix())
    try:
        report['html'] = write_provenance_html(root, report)
        report['html_document'] = Path(report['html']).read_text('utf-8', errors='ignore')[-900000:]
    except Exception as exc:
        report['html_error'] = str(exc)[:500]
    return report


def python_imports(root):
    graph = defaultdict(set)
    for path in iter_files(root, {'.py'}, 1500):
        try:
            rel = path.relative_to(root).as_posix()
            tree = ast.parse(path.read_text('utf-8', errors='ignore'))
        except Exception:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    graph[rel].add(alias.name.split('.')[0])
            elif isinstance(node, ast.ImportFrom) and node.module:
                graph[rel].add(('.' * node.level + node.module).split('.')[0] or node.module.split('.')[0])
    return graph


def js_imports(root):
    graph = defaultdict(set)
    pattern = re.compile(r'(?:import\s+(?:[^\'\"]+from\s+)?|require\()\s*[\'\"]([^\'\"]+)')
    for path in iter_files(root, {'.js', '.jsx', '.ts', '.tsx'}, 1500):
        try:
            rel = path.relative_to(root).as_posix()
            text = path.read_text('utf-8', errors='ignore')
        except (OSError, ValueError):
            continue
        for match in pattern.finditer(text):
            graph[rel].add(match.group(1))
    return graph


def architecture_graph(workspace, *, write=True):
    root = workspace_root(workspace)
    py = python_imports(root)
    js = js_imports(root)
    edges = []
    nodes = set()
    for source, targets in list(py.items()) + list(js.items()):
        nodes.add(source)
        for target in sorted(targets):
            if not target or target in {'os', 'sys', 'json', 're', 'time', 'pathlib', 'react'}:
                continue
            nodes.add(target)
            edges.append((source, target))
    mermaid = ['graph LR']
    for source, target in edges[:250]:
        a = re.sub(r'\W+', '_', source)[:40]
        b = re.sub(r'\W+', '_', target)[:40]
        mermaid.append(f'  {a}["{source}"] --> {b}["{target}"]')
    data = {'nodes': sorted(nodes), 'edges': [{'source': a, 'target': b} for a, b in edges], 'mermaid': '\n'.join(mermaid)}
    if write:
        outdir = root / '.mccode' / 'insights'
        outdir.mkdir(parents=True, exist_ok=True)
        body = _architecture_html(data)
        path = outdir / 'architecture.html'
        path.write_text(body, 'utf-8')
        data['html'] = str(path)
    return data


def dead_code_report(workspace):
    root = workspace_root(workspace)
    definitions = []
    for path in iter_files(root, {'.py'}, 1200):
        try:
            rel = path.relative_to(root).as_posix()
            text = path.read_text('utf-8', errors='ignore')
            tree = ast.parse(text)
        except Exception:
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and not node.name.startswith('_'):
                definitions.append({'type': type(node).__name__, 'name': node.name, 'file': rel, 'line': node.lineno})
    export_pattern = re.compile(r'\bexport\s+(?:async\s+)?(?:function|class|const|let|var)\s+([A-Za-z_$][\w$]*)')
    for path in iter_files(root, {'.js', '.jsx', '.ts', '.tsx'}, 1200):
        try:
            rel = path.relative_to(root).as_posix()
            lines = path.read_text('utf-8', errors='ignore').splitlines()
        except Exception:
            continue
        for number, line in enumerate(lines, 1):
            match = export_pattern.search(line)
            if match:
                definitions.append({'type': 'JSExport', 'name': match.group(1), 'file': rel, 'line': number})
    corpus = {}
    for path in iter_files(root, SOURCE_EXTS, 2500):
        try:
            corpus[path.relative_to(root).as_posix()] = path.read_text('utf-8', errors='ignore')
        except Exception:
            pass
    rows = []
    for item in definitions:
        uses = []
        pattern = re.compile(r'\b' + re.escape(item['name']) + r'\b')
        for rel, text in corpus.items():
            for match in pattern.finditer(text):
                line = text.count('\n', 0, match.start()) + 1
                if rel == item['file'] and line == item['line']:
                    continue
                uses.append({'file': rel, 'line': line})
                break
        if not uses:
            confidence = 'low' if item['file'].startswith(('tests/', 'test_')) or item['name'] in ('main', 'run') else 'medium'
            rows.append(item | {'uses': 0, 'confidence': confidence, 'evidence': 'no textual references outside its definition; dynamic/framework references may still exist'})
    return {'definitions': len(definitions), 'candidates': rows[:300], 'count': len(rows),
            'warning': 'Conservative static analysis only; reflection, entry points, plugin registries and external callers can make results false positives.'}


def dependency_scan(workspace):
    root = workspace_root(workspace)
    rows = []
    warnings = []
    package = root / 'package.json'
    if package.is_file():
        try:
            data = json.loads(package.read_text('utf-8'))
            for section in ('dependencies', 'devDependencies'):
                for name, version in (data.get(section) or {}).items():
                    risk = 'floating' if str(version) in ('*', 'latest') or str(version).startswith(('>=', '^', '~')) else 'pinned-range'
                    rows.append({'ecosystem': 'npm', 'section': section, 'name': name, 'spec': version, 'risk': risk, 'age': 'unknown-offline'})
            if not (root / 'package-lock.json').exists() and not (root / 'pnpm-lock.yaml').exists():
                warnings.append({'severity': 'major', 'message': 'package.json exists but no npm/pnpm lockfile was found'})
        except Exception as exc:
            warnings.append({'severity': 'major', 'message': 'Cannot parse package.json: ' + str(exc)})
    for rel in ('requirements.txt', 'requirements-lock.txt', 'requirements-build.txt'):
        path = root / rel
        if path.is_file():
            for line in path.read_text('utf-8', errors='ignore').splitlines():
                line = line.strip()
                if not line or line.startswith('#'):
                    continue
                match = re.match(r'([A-Za-z0-9_.-]+)\s*([<>=!~].*)?', line)
                if match:
                    spec = match.group(2) or ''
                    rows.append({'ecosystem': 'pip', 'file': rel, 'name': match.group(1), 'spec': spec,
                                 'risk': 'unpinned' if not spec.startswith('==') else 'pinned', 'age': 'unknown-offline'})
    if (root / 'requirements.txt').is_file() and not (root / 'requirements-lock.txt').is_file():
        warnings.append({'severity': 'minor', 'message': 'requirements.txt has no companion requirements-lock.txt in this workspace'})
    return {'dependencies': rows, 'count': len(rows), 'warnings': warnings,
            'note': 'Version age and vulnerability lookup require network services; offline output is manifest/lock hygiene only.'}


def refactor_impact(workspace, symbol):
    root = workspace_root(workspace)
    symbol = str(symbol or '').strip()
    if not symbol:
        raise ValueError('A symbol, route or filename is required')
    escaped_symbol = re.escape(symbol)
    if re.fullmatch(r'[A-Za-z_$][\w$]*', symbol):
        escaped_symbol = '\\b' + escaped_symbol + '\\b'
    pattern = re.compile(escaped_symbol, re.I if len(symbol) > 3 else 0)
    rows = []
    for path in iter_files(root, SOURCE_EXTS, 2500):
        try:
            rel = path.relative_to(root).as_posix()
            text = path.read_text('utf-8', errors='ignore')
        except Exception:
            continue
        matches = []
        for number, line in enumerate(text.splitlines(), 1):
            if pattern.search(line):
                matches.append({'line': number, 'text': line.strip()[:220]})
                if len(matches) >= 12:
                    break
        if matches:
            kind = 'test' if 'test' in rel.lower() else 'documentation' if rel.lower().endswith(('.md', '.rst')) else 'ui' if rel.startswith('web/') else 'source'
            rows.append({'file': rel, 'kind': kind, 'matches': matches, 'count': len(matches)})
    rows.sort(key=lambda x: ({'test': 0, 'source': 1, 'ui': 2, 'documentation': 3}.get(x['kind'], 4), x['file']))
    return {'symbol': symbol, 'files': rows, 'count': len(rows), 'tests': [x for x in rows if x['kind'] == 'test'],
            'recommendation': 'Inspect tests and import sites before editing; add a characterization test when no test reference exists.'}


def test_gap_report(workspace):
    root = workspace_root(workspace)
    impact = architecture_graph(workspace, write=False)
    churn = git_churn(root)
    test_files = [p for p in iter_files(root, {'.py', '.js', '.ts', '.jsx', '.tsx'}, 2000) if 'test' in p.name.lower() or 'tests' in p.parts]
    test_text = ''
    for path in test_files[:200]:
        try:
            test_text += path.read_text('utf-8', errors='ignore') + '\n'
        except OSError:
            pass
    rows = []
    for path in iter_files(root, {'.py', '.js', '.ts', '.jsx', '.tsx'}, 1500):
        try:
            rel = path.relative_to(root).as_posix()
        except ValueError:
            continue
        if 'test' in rel.lower() or rel.startswith(('web/vendor/', 'skills/')):
            continue
        stem = path.stem
        referenced = stem in test_text or rel in test_text
        incoming = sum(1 for edge in impact['edges'] if stem and stem in edge['target'])
        score = churn.get(rel, 0) + incoming * 8 + (0 if referenced else 25)
        if score >= 25:
            rows.append({'file': rel, 'score': score, 'churn': churn.get(rel, 0), 'incoming_references': incoming,
                         'test_reference': referenced, 'suggested_test': 'tests/test_' + stem + '.py' if path.suffix == '.py' else stem + '.test.js'})
    rows.sort(key=lambda x: x['score'], reverse=True)
    return {'count': len(rows), 'gaps': rows[:200], 'test_files': len(test_files)}


def risk_radar(workspace):
    heat = provenance_heatmap(workspace)
    gaps = {row['file']: row for row in test_gap_report(workspace)['gaps']}
    deps = dependency_scan(workspace)
    rows = []
    for file in heat['files'][:300]:
        gap = gaps.get(file['file'])
        score = min(100, int(file['churn'] * 1.5 + file['long_lines'] * 2 + (gap['score'] if gap else 0) * .45))
        rows.append({'file': file['file'], 'score': score, 'churn': file['churn'], 'long_lines': file['long_lines'],
                     'test_gap': bool(gap), 'reasons': ([f"churn {file['churn']}"] if file['churn'] else []) + (['no nearby test reference'] if gap else []) + ([f"{file['long_lines']} long lines"] if file['long_lines'] else [])})
    rows.sort(key=lambda x: x['score'], reverse=True)
    return {'files': rows[:200], 'dependency_warnings': deps['warnings'], 'method': 'heuristic churn + centrality/test-gap + maintainability signals; not a prediction of failure'}


def _architecture_html(data):
    """Standalone interactive SVG architecture explorer (no network dependency)."""
    edges = data.get('edges', [])[:500]
    nodes = sorted({x for edge in edges for x in (edge['source'], edge['target'])})
    count = max(1, len(nodes))
    width = height = 980
    positions = {}
    for index, node in enumerate(nodes):
        angle = math.tau * index / count
        ring = 330 + (index % 5) * 22
        positions[node] = {'x': round(width / 2 + math.cos(angle) * ring, 1), 'y': round(height / 2 + math.sin(angle) * ring, 1)}
    node_data = json.dumps(positions, ensure_ascii=False)
    edge_data = json.dumps(edges, ensure_ascii=False)
    return f'''<!doctype html><meta charset="utf-8"><title>McCode architecture graph</title>
<style>body{{margin:0;background:#080b14;color:#dbeafe;font-family:Inter,Segoe UI,sans-serif}}header{{padding:14px 18px;border-bottom:1px solid #1e3a5f;display:flex;gap:12px;align-items:center;flex-wrap:wrap}}input{{background:#07101e;color:#dbeafe;border:1px solid #1e3a5f;border-radius:8px;padding:8px 10px;min-width:280px}}svg{{width:100vw;height:calc(100vh - 64px);display:block;cursor:grab}}.edge{{stroke:#31557d;stroke-width:1.1;opacity:.38}}.edge.hot{{stroke:#38bdf8;opacity:1;stroke-width:2.4}}.node circle{{fill:#2563eb;stroke:#93c5fd;stroke-width:1}}.node text{{fill:#dbeafe;font:10px sans-serif;paint-order:stroke;stroke:#080b14;stroke-width:3px}}.node.hot circle{{fill:#f0abfc}}.dim{{opacity:.08}}</style>
<header><strong>Interactive architecture graph</strong><span>{len(nodes)} nodes · {len(edges)} edges</span><input id="filter" placeholder="Filter node or dependency…"><span>Drag to pan · wheel to zoom · click a node</span></header>
<svg id="canvas" viewBox="0 0 {width} {height}" role="img" aria-label="Interactive project dependency graph"><g id="world"><g id="edges"></g><g id="nodes"></g></g></svg>
<script>
const positions={node_data},edges={edge_data};
const edgeLayer=document.getElementById('edges'),nodeLayer=document.getElementById('nodes'),world=document.getElementById('world'),svg=document.getElementById('canvas');
const edgeNodes=edges.map(edge=>{{const line=document.createElementNS('http://www.w3.org/2000/svg','line');line.setAttribute('x1',positions[edge.source].x);line.setAttribute('y1',positions[edge.source].y);line.setAttribute('x2',positions[edge.target].x);line.setAttribute('y2',positions[edge.target].y);line.classList.add('edge');line.dataset.source=edge.source;line.dataset.target=edge.target;edgeLayer.append(line);return line}});
const nodeNodes=Object.entries(positions).map(([name,pos])=>{{const g=document.createElementNS('http://www.w3.org/2000/svg','g');g.classList.add('node');g.dataset.name=name;g.setAttribute('transform',`translate(${{pos.x}},${{pos.y}})`);const c=document.createElementNS('http://www.w3.org/2000/svg','circle');c.r.baseVal.value=6;const t=document.createElementNS('http://www.w3.org/2000/svg','text');t.x=9;t.y=3;t.textContent=name.length>42?name.slice(0,39)+'…':name;g.append(c,t);g.onclick=()=>select(name);nodeLayer.append(g);return g}});
function select(name){{nodeNodes.forEach(n=>{{const hot=n.dataset.name===name;n.classList.toggle('hot',hot);n.classList.toggle('dim',!!name&&!hot&&!edges.some(e=>(e.source===name&&e.target===n.dataset.name)||(e.target===name&&e.source===n.dataset.name)))}});edgeNodes.forEach(e=>{{const hot=e.dataset.source===name||e.dataset.target===name;e.classList.toggle('hot',hot);e.classList.toggle('dim',!!name&&!hot)}})}}
document.getElementById('filter').oninput=event=>{{const q=event.target.value.toLowerCase();nodeNodes.forEach(n=>n.classList.toggle('dim',q&&!n.dataset.name.toLowerCase().includes(q)));if(!q)select('')}};
let view={{x:0,y:0,w:{width},h:{height}}},drag=null;function apply(){{svg.setAttribute('viewBox',`${{view.x}} ${{view.y}} ${{view.w}} ${{view.h}}`)}}
svg.onwheel=e=>{{e.preventDefault();const scale=e.deltaY>0?1.12:.89;view.x+=view.w*(1-scale)/2;view.y+=view.h*(1-scale)/2;view.w*=scale;view.h*=scale;apply()}};
svg.onmousedown=e=>{{drag={{x:e.clientX,y:e.clientY,vx:view.x,vy:view.y}};svg.style.cursor='grabbing'}};window.onmouseup=()=>{{drag=null;svg.style.cursor='grab'}};window.onmousemove=e=>{{if(!drag)return;view.x=drag.vx-(e.clientX-drag.x)*view.w/svg.clientWidth;view.y=drag.vy-(e.clientY-drag.y)*view.h/svg.clientHeight;apply()}};
</script>'''


def git_line_provenance(root, rel, *, max_lines=1200):
    """Best-effort per-line git blame provenance for one text file."""
    try:
        proc = subprocess.run(['git', 'blame', '--line-porcelain', '--', rel], cwd=root, text=True,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=15)
    except (OSError, subprocess.SubprocessError):
        return []
    if proc.returncode != 0:
        return []
    rows = []
    commit = ''
    author = ''
    author_time = 0
    final_line = 0
    for raw in proc.stdout.splitlines():
        header = re.match(r'^([0-9a-f]{8,40})\s+\d+\s+(\d+)', raw)
        if header:
            commit = header.group(1)
            final_line = int(header.group(2))
            author = ''
            author_time = 0
        elif raw.startswith('author '):
            author = raw[len('author '):][:120]
        elif raw.startswith('author-time '):
            try:
                author_time = int(raw.split()[1])
            except (ValueError, IndexError):
                author_time = 0
        elif raw.startswith('\t') and final_line:
            age_days = max(0, (time.time() - author_time) / 86400) if author_time else 9999
            heat = min(1, age_days / 180)  # newer lines are cooler; old stable lines are hot in risk view
            rows.append({'line': final_line, 'commit': commit[:10], 'author': author, 'age_days': round(age_days, 1), 'heat': round(heat, 3),
                         'text': raw[1:][:220]})
            if len(rows) >= max_lines:
                break
    return rows


def write_provenance_html(workspace, report):
    root = workspace_root(workspace)
    rows = []
    max_churn = max([x.get('churn', 0) for x in report.get('files', [])] or [1])
    for row in report.get('files', [])[:250]:
        intensity = min(1, (row.get('churn', 0) / max_churn) if max_churn else 0)
        color = f'rgba(239,68,68,{0.08 + intensity * .55:.2f})'
        change = row.get('latest_checkpoint_change') or {}
        actor = row['provenance'] + ((' · run ' + change.get('run_id')) if change.get('run_id') else '') + ((' · v' + str(change.get('version'))) if change.get('version') else '')
        rows.append(f'<tr style="background:{color}"><td>{html.escape(row["file"])}</td><td>{row["lines"]}</td><td>{row["churn"]}</td><td>{html.escape(actor)}</td></tr>')
    line_section = ''
    if report.get('line_detail'):
        lines = []
        for row in report['line_detail']:
            color = f'rgba(240,171,252,{0.08 + row["heat"] * .42:.2f})'
            lines.append(f'<tr style="background:{color}"><td>{row["line"]}</td><td>{html.escape(row["commit"])}</td><td>{html.escape(row.get("author", ""))}</td><td>{row["age_days"]}</td><td><code>{html.escape(row["text"])}</code></td></tr>')
        line_section = '<h2>Line provenance</h2><table><thead><tr><th>Line</th><th>Commit</th><th>Author</th><th>Age days</th><th>Text</th></tr></thead>' + ''.join(lines) + '</table>'
    body = ('<!doctype html><meta charset="utf-8"><title>McCode provenance heatmap</title>'
            '<style>body{background:#0b1020;color:#dbeafe;font-family:system-ui;padding:24px}table{width:100%;border-collapse:collapse;font-size:12px}td,th{padding:6px;border-bottom:1px solid #243147;text-align:left}code{white-space:pre-wrap}</style>'
            '<h1>Provenance heatmap</h1><p>Red file rows indicate higher churn; magenta line rows indicate older stable blame regions. Use as review guidance, not blame.</p>'
            '<table><thead><tr><th>File</th><th>Lines</th><th>Churn</th><th>Provenance</th></tr></thead>' + ''.join(rows) + '</table>' + line_section)
    out = root / '.mccode' / 'insights' / 'provenance-heatmap.html'
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(body, 'utf-8')
    return str(out)
