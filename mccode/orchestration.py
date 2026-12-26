"""Planning, delegation, multi-agent coordination, memory, and routing methods."""
from __future__ import annotations

import json, os, re, shutil, time
from collections import defaultdict, deque
from pathlib import Path

from .upgrade_utils import append_jsonl, atomic_write, bounded_text, compact_ws, file_sha256, iter_workspace_files, read_json, read_jsonl, relpath, safe_name, sha256_text, stable_json, state_root, uid, utc_now, within, words, write_json
from .harness_upgrades import family_actions


def _workspace(cfg, args=None):
    args = args or {}
    root = Path(str(args.get('workspace') or cfg.get('workspace') or '')).resolve()
    if not root.is_dir():
        raise ValueError(f'Workspace folder does not exist: {root}')
    return root


def _state(cfg, args=None):
    return state_root(_workspace(cfg, args), 'orchestration')


def _write(cfg, args, name, value):
    return write_json(_state(cfg, args) / name, value)


def _read(cfg, args, name, default):
    return read_json(_state(cfg, args) / name, default)


def task_packet_create(cfg, args):
    objective = str(args.get('objective') or args.get('task') or '').strip()
    if not objective: raise ValueError('objective is required')
    packet = {
        'id': uid('task'), 'created_at': utc_now(), 'objective': objective,
        'allowed_files': list(args.get('allowed_files') or []), 'forbidden_files': list(args.get('forbidden_files') or []),
        'forbidden_actions': list(args.get('forbidden_actions') or ['git push', 'external publication', 'destructive cleanup']),
        'acceptance_criteria': list(args.get('acceptance') or args.get('acceptance_criteria') or []),
        'verification': list(args.get('verification') or []), 'required_artifacts': list(args.get('artifacts') or []),
        'context_refs': list(args.get('context_refs') or []), 'budget': dict(args.get('budget') or {}),
        'provenance': {'created_by': args.get('created_by') or 'orchestrator', 'parent': args.get('parent') or ''},
    }
    path = _state(cfg, args) / 'task-packets' / (packet['id'] + '.json')
    write_json(path, packet)
    return {**packet, 'path': str(path)}


def task_packet_validate(cfg, args):
    packet = args.get('packet') if isinstance(args.get('packet'), dict) else read_json(Path(str(args.get('path') or '')), None)
    if not packet: raise ValueError('packet or path is required')
    errors = []; warnings = []
    if not packet.get('objective'): errors.append('missing objective')
    if not packet.get('acceptance_criteria'): errors.append('missing acceptance criteria')
    if not packet.get('verification'): warnings.append('no verification commands declared')
    overlap = set(packet.get('allowed_files') or []) & set(packet.get('forbidden_files') or [])
    if overlap: errors.append('allowed and forbidden files overlap: ' + ', '.join(sorted(overlap)))
    if packet.get('allowed_files') and any(x.startswith('/') or re.match(r'^[A-Za-z]:', x) for x in packet['allowed_files']): warnings.append('absolute allowed paths weaken portability')
    if not packet.get('budget'): warnings.append('no cost/time/turn budget declared')
    return {'valid': not errors, 'errors': errors, 'warnings': warnings, 'packet_id': packet.get('id')}


def role_template_list(cfg, args):
    return {'roles': list(ROLE_TEMPLATES.values())}


ROLE_TEMPLATES = {
    'planner': {'name': 'planner', 'authority': ['read', 'analyze', 'plan'], 'denied': ['edit files', 'execute destructive commands'], 'output': 'bounded task packets with dependencies and acceptance criteria'},
    'implementer': {'name': 'implementer', 'authority': ['read owned files', 'edit owned files', 'run scoped checks'], 'denied': ['unowned files', 'external publication'], 'output': 'patch summary plus verification evidence'},
    'test-designer': {'name': 'test-designer', 'authority': ['read code', 'write tests in owned test paths'], 'denied': ['implementation changes unless assigned'], 'output': 'failing tests and rationale'},
    'runner': {'name': 'runner', 'authority': ['execute declared verification commands'], 'denied': ['edit source'], 'output': 'commands, exit codes, evidence'},
    'reviewer': {'name': 'reviewer', 'authority': ['read diff/evidence', 'write review findings'], 'denied': ['fix implementation directly'], 'output': 'severity-ranked findings'},
    'recovery-supervisor': {'name': 'recovery-supervisor', 'authority': ['inspect effects/checkpoints', 'recommend probe/resume/compensate'], 'denied': ['blind retry'], 'output': 'recovery decision'},
    'researcher': {'name': 'researcher', 'authority': ['web research', 'summarize sources'], 'denied': ['project edits'], 'output': 'cited findings and applicability'},
}


def role_prompt_build(cfg, args):
    name = str(args.get('role') or '')
    role = ROLE_TEMPLATES.get(name)
    if not role: raise ValueError('unknown role; use role_template_list')
    packet = args.get('packet') or {}
    lines = [f"You are the {role['name']} for a bounded assignment.", f"Authority: {', '.join(role['authority'])}.", f"Do not: {', '.join(role['denied'])}.", f"Required output: {role['output']}."]
    if packet:
        lines += ['Assignment objective: ' + str(packet.get('objective', '')), 'Acceptance criteria: ' + json.dumps(packet.get('acceptance_criteria', []), ensure_ascii=False), 'Verification: ' + json.dumps(packet.get('verification', []), ensure_ascii=False)]
    return {'role': name, 'prompt': '\n'.join(lines), 'template': role}


def delegator_plan(cfg, args):
    goal = str(args.get('goal') or '')
    if not goal: raise ValueError('goal is required')
    units = list(args.get('units') or [])
    if not units:
        units = [{'id': 'u1', 'title': goal, 'depends_on': []}]
    normalized = []
    for i, unit in enumerate(units, 1):
        if isinstance(unit, str): unit = {'title': unit}
        normalized.append({'id': str(unit.get('id') or f'u{i}'), 'title': unit.get('title') or unit.get('objective') or f'Unit {i}', 'depends_on': list(unit.get('depends_on') or []), 'owner_files': list(unit.get('owner_files') or unit.get('allowed_files') or []), 'acceptance': list(unit.get('acceptance') or []), 'verification': list(unit.get('verification') or []), 'escalation': unit.get('escalation') or 'stop after two failed materially different attempts'})
    plan = {'id': uid('plan'), 'time': utc_now(), 'goal': goal, 'units': normalized}
    _write(cfg, args, 'delegator-plan.json', plan)
    graph = todo_dependency_graph(cfg, {'workspace': args.get('workspace') or cfg.get('workspace'), 'tasks': normalized})
    return {**plan, 'dependency_analysis': graph}


def worker_assignment(cfg, args):
    packet = args.get('packet') or task_packet_create(cfg, args)
    validation = task_packet_validate(cfg, {'workspace': args.get('workspace') or cfg.get('workspace'), 'packet': packet})
    role = str(args.get('role') or 'implementer')
    prompt = role_prompt_build(cfg, {'workspace': args.get('workspace') or cfg.get('workspace'), 'role': role, 'packet': packet})
    return {'packet': packet, 'validation': validation, 'role_prompt': prompt['prompt'], 'context_policy': 'include packet and referenced artifacts only; omit orchestrator debugging noise'}


def handoff_contract(cfg, args):
    contract = {'id': uid('contract'), 'time': utc_now(), 'from_role': args.get('from_role') or '', 'to_role': args.get('to_role') or '', 'artifacts': list(args.get('artifacts') or []), 'evidence': list(args.get('evidence') or []), 'open_questions': list(args.get('open_questions') or []), 'constraints': list(args.get('constraints') or []), 'acceptance_checks': list(args.get('acceptance_checks') or [])}
    path = _state(cfg, args) / 'handoff-contracts' / (contract['id'] + '.json')
    write_json(path, contract)
    return {**contract, 'path': str(path)}


def fresh_context_filter(cfg, args):
    source = str(args.get('text') or '')
    facts = list(args.get('facts') or [])
    if not facts and source:
        for line in source.splitlines():
            low = line.lower()
            if any(k in low for k in ('decision', 'must', 'acceptance', 'failed because', 'verified', 'important file')):
                facts.append(compact_ws(line)[:300])
    exclusions = ['abandoned hypothesis', 'stale stack trace', 'repeated successful output', 'casual discussion']
    return {'facts': facts[-int(args.get('limit') or 20):], 'excluded_classes': exclusions, 'estimated_chars': sum(len(x) for x in facts)}


def progressledger_update(cfg, args):
    row = {'id': uid('ledger-event'), 'time': utc_now(), 'actor': args.get('actor') or 'agent', 'completed': list(args.get('completed') or []), 'current_state': args.get('current_state') or '', 'blockers': list(args.get('blockers') or []), 'evidence': list(args.get('evidence') or []), 'next_actions': list(args.get('next_actions') or [])}
    append_jsonl(_state(cfg, args) / 'progress-ledger.jsonl', row)
    return row


def progressledger_read(cfg, args):
    rows = read_jsonl(_state(cfg, args) / 'progress-ledger.jsonl', int(args.get('limit') or 30))
    latest = rows[-1] if rows else {}
    return {'events': rows, 'count': len(rows), 'latest': latest, 'compact': {'current_state': latest.get('current_state', ''), 'blockers': latest.get('blockers', []), 'next_actions': latest.get('next_actions', [])}}


def _graph_tasks(tasks):
    normalized = []
    for i, task in enumerate(tasks):
        if isinstance(task, dict):
            normalized.append(dict(task))
        else:
            normalized.append({'id': f't{i+1}', 'title': str(task), 'depends_on': []})
    nodes = {str(t.get('id') or f't{i+1}'): dict(t, id=str(t.get('id') or f't{i+1}')) for i, t in enumerate(normalized)}
    edges = {n: set(map(str, task.get('depends_on') or task.get('dependencies') or [])) for n, task in nodes.items()}
    return nodes, edges


def todo_dependency_graph(cfg, args):
    tasks = list(args.get('tasks') or [])
    if not tasks: raise ValueError('tasks are required')
    nodes, deps = _graph_tasks(tasks)
    unknown = {n: sorted(set(d) - set(nodes)) for n, d in deps.items() if set(d) - set(nodes)}
    indegree = {n: 0 for n in nodes}
    children = defaultdict(set)
    for n, ds in deps.items():
        for d in ds:
            if d in nodes:
                indegree[n] += 1; children[d].add(n)
    q = deque([n for n, degree in indegree.items() if degree == 0]); order = []
    while q:
        n = q.popleft(); order.append(n)
        for child in children[n]:
            indegree[child] -= 1
            if indegree[child] == 0: q.append(child)
    cyclic = [n for n in nodes if n not in order]
    depth = {n: 0 for n in order}
    for n in order:
        depth[n] = 1 + max([depth.get(d, 0) for d in deps[n] if d in depth] or [-1])
    critical = max(depth.values(), default=0) + 1
    return {'nodes': list(nodes.values()), 'dependencies': {k: sorted(v) for k, v in deps.items()}, 'unknown_dependencies': unknown, 'topological_order': order, 'cyclic_nodes': cyclic, 'critical_path_length': critical, 'parallelizable_roots': [n for n, d in deps.items() if not d]}


def wave_schedule(cfg, args):
    graph = todo_dependency_graph(cfg, args)
    deps = {k: set(v) for k, v in graph['dependencies'].items()}
    remaining = set(deps); waves = []
    width = int(args.get('width') or 4)
    while remaining:
        ready = sorted(n for n in remaining if not (deps[n] & remaining))[:width]
        if not ready:
            return {**graph, 'waves': [], 'error': 'dependency cycle prevents scheduling'}
        waves.append(ready)
        remaining -= set(ready)
    return {'waves': [{'wave': i + 1, 'tasks': wave} for i, wave in enumerate(waves)], 'width': width, 'dependency_analysis': graph}


def parallel_plan(cfg, args):
    candidates = list(args.get('candidates') or args.get('variants') or [])
    if not candidates: raise ValueError('candidates are required')
    trials = []
    for i, candidate in enumerate(candidates, 1):
        trials.append({'trial': i, 'label': str(candidate if isinstance(candidate, str) else candidate.get('label') or f'candidate-{i}'), 'workspace_strategy': 'isolated-copy', 'budget': dict(args.get('budget') or {}), 'selection': args.get('selection') or 'highest verified quality, then lower cost', 'merge_path': 'review diff in trial workspace before applying'})
    return {'trials': trials, 'parallelism': min(int(args.get('parallelism') or 4), len(trials)), 'isolation_required': True}


def trial_workspace_create(cfg, args):
    source = _workspace(cfg, args)
    label = safe_name(args.get('label') or uid('trial'))
    target = _state(cfg, args) / 'trial-workspaces' / label
    if target.exists() and args.get('replace'):
        shutil.rmtree(target)
    if target.exists():
        raise ValueError('trial workspace already exists')
    ignore = shutil.ignore_patterns('.git', '.venv', 'venv', 'node_modules', '__pycache__', 'dist', 'build', '.mccode')
    shutil.copytree(source, target, ignore=ignore)
    write_json(target / '.trial-provenance.json', {'source': str(source), 'created_at': utc_now(), 'label': label, 'copy_exclusions': ['.git', 'virtualenvs', 'node_modules', 'dist/build', '.mccode']})
    return {'id': label, 'path': str(target), 'source': str(source)}


def _hash_tree(root):
    rows = {}
    for path in iter_workspace_files(root, max_files=20000):
        rows[relpath(path, root)] = {'sha256': file_sha256(path), 'bytes': path.stat().st_size}
    return rows


def trial_workspace_merge(cfg, args):
    source = _workspace(cfg, args)
    trial = Path(str(args.get('trial') or args.get('path') or '')).resolve()
    if not trial.is_dir(): raise ValueError('trial workspace path is required')
    left = _hash_tree(source); right = _hash_tree(trial)
    changed = sorted(p for p in set(left) & set(right) if left[p]['sha256'] != right[p]['sha256'])
    added = sorted(set(right) - set(left) - {'.trial-provenance.json'})
    removed = sorted(set(left) - set(right))
    conflicts = []
    base_manifest = read_json(_state(cfg, args) / 'merge-base.json', {})
    base = base_manifest.get('files') or {}
    for p in changed:
        if p in base and base[p].get('sha256') != left[p]['sha256']:
            conflicts.append({'path': p, 'reason': 'both trial and source changed since recorded merge base'})
    return {'trial': str(trial), 'changed': changed, 'added': added, 'removed': removed, 'conflicts': conflicts, 'merge_plan': ['review changed files', 'run selected verification in trial or patched copy', 'apply reviewed diff to source', 'rerun verification'], 'auto_applied': False}


def trajectory_summary(cfg, args):
    events = list(args.get('events') or [])
    if not events and args.get('text'):
        events = [{'summary': line} for line in str(args['text']).splitlines() if line.strip()]
    actions = len(events)
    failures = [e for e in events if re.search(r'fail|error|exception', stable_json(e), re.I)]
    files = sorted(set(re.findall(r'[\w./\\-]+\.(?:py|js|ts|md|json|css|html|ps1)', stable_json(events))))[:50]
    lessons = list(args.get('lessons') or [])
    summary = {'actions': actions, 'failures': len(failures), 'files': files, 'cost': args.get('cost') or {}, 'hypotheses': list(args.get('hypotheses') or []), 'lessons': lessons, 'compact_text': bounded_text(args.get('summary') or '', 1500)}
    return summary


def tournament_compare(cfg, args):
    left = args.get('left') or {}; right = args.get('right') or {}
    criteria = list(args.get('criteria') or ['correctness', 'verification', 'scope control', 'cost', 'risk'])
    scores = {}
    for label, obj in [('left', left), ('right', right)]:
        score = 0
        detail = {}
        for c in criteria:
            value = float((obj.get('scores') or {}).get(c, obj.get(c, 0)) or 0)
            detail[c] = value; score += value
        if obj.get('tests_passed') is True: score += 2; detail['test_bonus'] = 2
        if obj.get('tests_passed') is False: score -= 3; detail['test_penalty'] = -3
        scores[label] = {'total': score, 'detail': detail}
    winner = 'tie' if scores['left']['total'] == scores['right']['total'] else ('left' if scores['left']['total'] > scores['right']['total'] else 'right')
    return {'winner': winner, 'scores': scores, 'evidence_required': 'scores are meaningful only when tied to test/diff evidence'}


def pairwise_judge_input(cfg, args):
    left = args.get('left') or {}; right = args.get('right') or {}
    # Stable but anonymous labels reduce model/name bias in manual or model judging.
    key = sha256_text(stable_json({'l': left, 'r': right}))
    swap = int(key[:2], 16) % 2 == 1
    candidates = {'candidate_a': right if swap else left, 'candidate_b': left if swap else right}
    return {'assignment': {'candidate_a': 'right' if swap else 'left', 'candidate_b': 'left' if swap else 'right'}, 'packet': {'candidates': candidates, 'task': args.get('task') or '', 'criteria': list(args.get('criteria') or []), 'instructions': 'judge only evidence and task constraints; do not reward verbosity or confidence', 'output_schema': {'winner': 'candidate_a|candidate_b|tie', 'evidence': 'array'}}}


def best_of_n_select(cfg, args):
    candidates = list(args.get('candidates') or [])
    if not candidates: raise ValueError('candidates are required')
    rows = []
    for i, c in enumerate(candidates):
        quality = float(c.get('quality') or c.get('score') or 0)
        cost = max(0.000001, float(c.get('cost') or 1))
        verified = bool(c.get('verified') or c.get('tests_passed'))
        value = quality + (2 if verified else 0) - float(args.get('cost_weight') or .1) * cost
        rows.append({'index': i, 'label': c.get('label') or f'candidate-{i+1}', 'quality': quality, 'cost': cost, 'verified': verified, 'selection_score': round(value, 5), 'raw': c})
    rows.sort(key=lambda x: x['selection_score'], reverse=True)
    tie = len(rows) > 1 and abs(rows[0]['selection_score'] - rows[1]['selection_score']) < float(args.get('tie_epsilon') or .001)
    return {'selected': rows[0], 'ranking': rows, 'tie': tie, 'confidence': 'low-tie-break-required' if tie else 'evidence-based ranking'}


def reflection_write(cfg, args):
    text = str(args.get('text') or args.get('reflection') or '').strip()
    if not text: raise ValueError('reflection text is required')
    row = {'id': uid('reflection'), 'time': utc_now(), 'text': bounded_text(text, 2000), 'scope': args.get('scope') or 'workspace', 'trigger': list(args.get('trigger') or words(text)[:8]), 'evidence': list(args.get('evidence') or []), 'outcome': args.get('outcome') or 'unknown'}
    append_jsonl(_state(cfg, args) / 'reflections.jsonl', row)
    return row


def reflection_retrieve(cfg, args):
    query = set(words(str(args.get('query') or '')))
    rows = read_jsonl(_state(cfg, args) / 'reflections.jsonl')
    scored = []
    for row in rows:
        hay = set(words(row.get('text', ''))) | set(row.get('trigger') or [])
        score = len(query & hay)
        if score or not query: scored.append({**row, 'score': score})
    scored.sort(key=lambda x: (x['score'], x['time']), reverse=True)
    return {'count': len(scored), 'reflections': scored[:int(args.get('limit') or 5)]}


def behavior_rule_add(cfg, args):
    text = str(args.get('text') or args.get('rule') or '').strip()
    if not text: raise ValueError('rule text is required')
    row = {'id': uid('rule'), 'time': utc_now(), 'text': bounded_text(text, 1200), 'scope': args.get('scope') or 'workspace', 'examples': list(args.get('examples') or []), 'validation': args.get('validation') or '', 'version': 1, 'active': True}
    append_jsonl(_state(cfg, args) / 'behavior-rules.jsonl', row)
    return row


def behavior_rules_relevant(cfg, args):
    query = set(words(str(args.get('query') or '')))
    rows = [r for r in read_jsonl(_state(cfg, args) / 'behavior-rules.jsonl') if r.get('active', True)]
    scored = []
    for row in rows:
        score = len(query & set(words(row.get('text', ''))))
        if score or not query: scored.append({**row, 'score': score})
    scored.sort(key=lambda x: (x['score'], x['time']), reverse=True)
    return {'rules': scored[:int(args.get('limit') or 8)], 'count': len(scored), 'prompt_block': '\n'.join('- ' + r['text'] for r in scored[:int(args.get('limit') or 8)])}


def behavior_rule_conflict(cfg, args):
    rows = [r for r in read_jsonl(_state(cfg, args) / 'behavior-rules.jsonl') if r.get('active', True)]
    findings = []
    seen = {}
    for row in rows:
        key = compact_ws(row.get('text', '')).lower()[:160]
        if key in seen: findings.append({'kind': 'duplicate', 'rules': [seen[key]['id'], row['id']]})
        seen[key] = row
        if 'always' in row.get('text', '').lower() and any('never' in other.get('text', '').lower() and len(set(words(row['text'])) & set(words(other['text']))) >= 3 for other in rows if other is not row):
            findings.append({'kind': 'possible contradiction', 'rule': row['id']})
        if not row.get('validation'): findings.append({'kind': 'unverifiable', 'rule': row['id']})
    return {'count': len(rows), 'findings': findings}


def skill_save(cfg, args):
    name = safe_name(args.get('name') or '')
    procedure = str(args.get('procedure') or args.get('text') or '').strip()
    if not name or not procedure: raise ValueError('name and procedure are required')
    row = {'id': uid('skill'), 'name': name, 'time': utc_now(), 'procedure': bounded_text(procedure, 5000), 'applicability': list(args.get('applicability') or words(procedure)[:10]), 'verification': list(args.get('verification') or []), 'cleanup': args.get('cleanup') or '', 'success_evidence': list(args.get('success_evidence') or [])}
    path = _state(cfg, args) / 'skills' / (name + '.json')
    write_json(path, row)
    return {**row, 'path': str(path)}


def skill_retrieve(cfg, args):
    query = set(words(str(args.get('query') or '')))
    folder = _state(cfg, args) / 'skills'
    rows = []
    for path in folder.glob('*.json') if folder.is_dir() else []:
        row = read_json(path, {})
        score = len(query & (set(words(row.get('procedure', ''))) | set(row.get('applicability') or []) | set(words(row.get('name', '')))))
        if score or not query: rows.append({**row, 'score': score})
    rows.sort(key=lambda x: (x['score'], len(x.get('success_evidence') or [])), reverse=True)
    return {'count': len(rows), 'skills': rows[:int(args.get('limit') or 5)]}


def capability_registry_update(cfg, args):
    name = str(args.get('name') or args.get('agent') or '')
    if not name: raise ValueError('name/agent is required')
    registry = _read(cfg, args, 'capability-registry.json', {'agents': {}})
    row = registry.setdefault('agents', {}).get(name, {'name': name, 'capabilities': {}, 'history': []})
    for cap, value in dict(args.get('capabilities') or {}).items(): row.setdefault('capabilities', {})[cap] = value
    if args.get('history'): row.setdefault('history', []).append(dict(args['history'], time=utc_now()))
    row['updated_at'] = utc_now()
    registry['agents'][name] = row
    _write(cfg, args, 'capability-registry.json', registry)
    return row


def capability_route(cfg, args):
    task = str(args.get('task') or '')
    required = set(args.get('required') or words(task))
    registry = _read(cfg, args, 'capability-registry.json', {'agents': {}})
    rows = []
    for name, agent in registry.get('agents', {}).items():
        caps = agent.get('capabilities') or {}
        coverage = len(required & set(caps)) / max(1, len(required))
        cost = float(caps.get('cost', 1) if isinstance(caps.get('cost', 1), (int, float)) else 1)
        success = sum(1 for h in agent.get('history', []) if h.get('success')) / max(1, len(agent.get('history', [])))
        rows.append({'agent': name, 'coverage': round(coverage, 3), 'success_rate': round(success, 3), 'cost': cost, 'score': round(coverage * .6 + success * .3 - min(cost, 10) * .01, 4)})
    rows.sort(key=lambda x: x['score'], reverse=True)
    return {'task': task, 'required': sorted(required), 'ranking': rows, 'selected': rows[0] if rows else None}


def model_route(cfg, args):
    task = str(args.get('task') or '')
    profiles = dict(args.get('profiles') or {'fast': {'cost': 1, 'strength': 1}, 'standard': {'cost': 2, 'strength': 2}, 'deep': {'cost': 5, 'strength': 4}})
    difficulty = 1
    if len(task) > 1000 or re.search(r'debug|architecture|security|complex|race|multi-step|root cause', task, re.I): difficulty += 2
    if re.search(r'format|summar|classif|extract|simple|rename', task, re.I): difficulty -= 1
    required = max(1, min(4, difficulty + int(args.get('risk') or 0)))
    rows = []
    for name, p in profiles.items():
        strength = float(p.get('strength', 1)); cost = float(p.get('cost', 1))
        rows.append({'profile': name, 'strength': strength, 'cost': cost, 'suitable': strength >= required, 'score': strength - cost * .1})
    suitable = [r for r in rows if r['suitable']] or rows
    selected = sorted(suitable, key=lambda x: (x['cost'], -x['strength']))[0]
    return {'task_difficulty': required, 'selected': selected, 'ranking': sorted(rows, key=lambda x: x['score'], reverse=True), 'reason': 'cheapest configured profile meeting estimated task strength'}


def cascade_decide(cfg, args):
    quality = float(args.get('quality_estimate') or 0)
    confidence = float(args.get('confidence') or 0)
    risk = float(args.get('risk') or 0)
    validators = dict(args.get('validators') or {})
    validator_fail = any(v is False for v in validators.values())
    escalate = validator_fail or confidence < float(args.get('confidence_threshold') or .72) or quality < float(args.get('quality_threshold') or .7) or risk >= float(args.get('high_risk') or .8)
    return {'escalate': escalate, 'reasons': [{'validator_failure': validator_fail, 'confidence': confidence, 'quality': quality, 'risk': risk}], 'next_model': args.get('strong_profile') if escalate else args.get('cheap_profile'), 'validator_results': validators}


def escalation_decide(cfg, args):
    failures = int(args.get('failures') or 0)
    materially_different = bool(args.get('materially_different_attempts'))
    blockers = list(args.get('blockers') or [])
    if args.get('destructive') or args.get('external'):
        action = 'ask-human'
    elif failures >= int(args.get('max_failures') or 3):
        action = 'stop-and-escalate'
    elif failures >= 2 and not materially_different:
        action = 'change-strategy-or-delegate'
    elif blockers:
        action = 'unblock-or-escalate-model'
    else:
        action = 'retry-once-with-evidence'
    return {'action': action, 'failures': failures, 'blockers': blockers, 'principle': 'do not repeat the same failed action; each retry needs different evidence or strategy'}


def budget_guard(cfg, args):
    budget = dict(args.get('budget') or {})
    usage = dict(args.get('usage') or {})
    rows = []
    breached = []
    for key, limit in budget.items():
        try: limit = float(limit); used = float(usage.get(key, 0))
        except Exception: continue
        ratio = used / limit if limit else 0
        rows.append({'key': key, 'used': used, 'limit': limit, 'ratio': round(ratio, 4)})
        if ratio >= 1: breached.append(key)
    return {'within_budget': not breached, 'breached': breached, 'warnings': [r for r in rows if r['ratio'] >= .8], 'usage': rows, 'action': 'stop or request budget decision' if breached else 'continue'}


def termination_check(cfg, args):
    acceptance = list(args.get('acceptance') or [])
    evidence = list(args.get('evidence') or [])
    unresolved = list(args.get('unresolved_effects') or [])
    approvals = list(args.get('open_approvals') or [])
    missing = []
    for item in acceptance:
        hay = stable_json(evidence).lower()
        tokens = [w for w in words(str(item)) if len(w) > 3]
        if tokens and not any(w in hay for w in tokens): missing.append(item)
    complete = not missing and not unresolved and not approvals and bool(evidence or not acceptance)
    return {'complete': complete, 'missing_acceptance_evidence': missing, 'unresolved_effects': unresolved, 'open_approvals': approvals, 'required_before_done': [] if complete else ['close evidence gaps', 'resolve effects', 'obtain or cancel approvals']}


def human_gate_needed(cfg, args):
    action = str(args.get('action') or stable_json(args.get('arguments') or {}))
    low = action.lower()
    reasons = []
    checks = {'destructive': ['delete', 'remove', 'drop', 'format', 'rm -rf'], 'external': ['push', 'publish', 'deploy', 'email', 'payment', 'post'], 'credential': ['password', 'token', 'secret', 'credential', 'vault'], 'privacy': ['upload', 'share', 'exfiltrate', 'public']}
    for kind, pats in checks.items():
        if any(p in low for p in pats): reasons.append(kind)
    return {'human_gate_needed': bool(reasons) or bool(args.get('force')), 'reasons': reasons, 'action_class': 'high-risk' if reasons else 'ordinary'}


def subagent_scope(cfg, args):
    allowed_tools = list(args.get('allowed_tools') or ['read_file', 'search_text', 'list_files'])
    denied = sorted(set(['computer', 'browser', 'mcp', 'terminal']) - set(allowed_tools))
    envelope = {'id': uid('scope'), 'workspace': str(_workspace(cfg, args)), 'allowed_tools': allowed_tools, 'denied_examples': denied, 'writable_paths': list(args.get('writable_paths') or []), 'network': bool(args.get('network')), 'expires_at': args.get('expires_at') or '', 'parent_scope': args.get('parent_scope') or 'attenuated'}
    return envelope


def manager_packet(cfg, args):
    ledger = progressledger_read(cfg, args)
    plan = _read(cfg, args, 'delegator-plan.json', {})
    return {'time': utc_now(), 'goal': plan.get('goal', ''), 'units': plan.get('units', []), 'ledger': ledger['compact'], 'active_workers': list(args.get('workers') or []), 'evidence': ledger['latest'].get('evidence', []) if ledger.get('latest') else [], 'decisions_needed': list(args.get('decisions_needed') or [])}


def review_checklist(cfg, args):
    files = list(args.get('files') or [])
    risks = list(args.get('risks') or [])
    checks = ['Diff matches assigned ownership', 'No unrelated files changed', 'Required tests were run and output inspected', 'Failure modes and edge cases are addressed', 'No secrets or unrelated user data added']
    if any(str(f).endswith(('.js', '.ts', '.tsx')) for f in files): checks.append('JavaScript syntax check or relevant UI smoke test recorded')
    if any('security' in str(r).lower() or 'auth' in str(r).lower() for r in risks): checks.append('Security-sensitive behavior reviewed against threat model')
    if args.get('acceptance'): checks.extend('Evidence for: ' + str(x) for x in (args['acceptance'] if isinstance(args['acceptance'], list) else [args['acceptance']]))
    return {'checklist': checks, 'files': files, 'risks': risks}


def decision_log(cfg, args):
    row = {'id': uid('decision'), 'time': utc_now(), 'decision': args.get('decision') or '', 'alternatives': list(args.get('alternatives') or []), 'evidence': list(args.get('evidence') or []), 'confidence': args.get('confidence') or 'medium', 'revisit_if': list(args.get('revisit_if') or []), 'actor': args.get('actor') or 'agent'}
    append_jsonl(_state(cfg, args) / 'decision-log.jsonl', row)
    return row


def orchestration_state(cfg, args):
    state = _state(cfg, args)
    return {'plan': _read(cfg, args, 'delegator-plan.json', None), 'ledger': progressledger_read(cfg, args), 'capabilities': _read(cfg, args, 'capability-registry.json', {'agents': {}}), 'task_packets': len(list((state / 'task-packets').glob('*.json'))) if (state / 'task-packets').is_dir() else 0, 'trial_workspaces': [str(p) for p in (state / 'trial-workspaces').glob('*') if p.is_dir()] if (state / 'trial-workspaces').is_dir() else [], 'reflections': len(read_jsonl(state / 'reflections.jsonl')), 'behavior_rules': len(read_jsonl(state / 'behavior-rules.jsonl'))}


def cleanup(cfg, args):
    state = _state(cfg, args)
    removed = []
    if args.get('remove_trial_workspaces', True):
        folder = state / 'trial-workspaces'
        for path in folder.glob('*') if folder.is_dir() else []:
            if path.is_dir() and (path / '.trial-provenance.json').is_file():
                shutil.rmtree(path, ignore_errors=True)
                removed.append(str(path))
    return {'trial_workspaces_removed': removed, 'preserved': ['task-packets', 'handoff-contracts', 'progress-ledger.jsonl', 'reflections.jsonl', 'behavior-rules.jsonl', 'skills', 'decision-log.jsonl', 'capability-registry.json'], 'message': 'Only orchestrator-created scratch copies with provenance markers were removed.'}


DISPATCH = {name: globals().get(name) for name in family_actions('orchestration')}


def run(cfg, args):
    action = str((args or {}).get('action') or '')
    fn = DISPATCH.get(action)
    if not fn:
        raise ValueError('Unknown orchestration action. Valid actions: ' + ', '.join(family_actions('orchestration')))
    return fn(cfg, args or {})
