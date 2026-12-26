"""Deterministic evaluation, regression, patch, mutation, and release-gate methods."""
from __future__ import annotations

import ast, fnmatch, json, math, os, re, shutil, subprocess, tempfile, time
from collections import Counter, defaultdict
from pathlib import Path

from .upgrade_utils import append_jsonl, atomic_write, file_sha256, iter_workspace_files, percentile, read_json, read_jsonl, relpath, safe_name, sha256_text, stable_json, state_root, uid, utc_now, within, words, write_json
from .harness_upgrades import family_actions


def _workspace(cfg, args=None):
    args = args or {}
    root = Path(str(args.get('workspace') or cfg.get('workspace') or '')).resolve()
    if not root.is_dir():
        raise ValueError(f'Workspace folder does not exist: {root}')
    return root


def _state(cfg, args=None):
    return state_root(_workspace(cfg, args), 'verification')


def _jsonpath(cfg, args, *parts):
    return _state(cfg, args).joinpath(*parts)


def _list(value):
    if value is None or value == '': return []
    if isinstance(value, list): return value
    if isinstance(value, tuple): return list(value)
    return [value]


def _call_name(call):
    if isinstance(call, dict): return str(call.get('tool') or call.get('name') or '')
    return str(call)


def _call_arguments(call):
    return dict(call.get('arguments') or {}) if isinstance(call, dict) else {}


def eval_case_create(cfg, args):
    name = safe_name(args.get('name') or '')
    if not name: raise ValueError('name is required')
    case = {'id': uid('case'), 'name': name, 'created_at': utc_now(), 'input': args.get('input') or '', 'fixture': args.get('fixture') or {}, 'expected': args.get('expected') or {}, 'constraints': list(args.get('constraints') or []), 'graders': list(args.get('graders') or []), 'tags': list(args.get('tags') or []), 'timeout_seconds': int(args.get('timeout_seconds') or 120)}
    path = _jsonpath(cfg, args, 'cases', name + '.json')
    write_json(path, case)
    return {**case, 'path': str(path)}


def eval_case_import_trace(cfg, args):
    trace = args.get('trace') or {}
    name = safe_name(args.get('name') or 'trace-regression-' + str(trace.get('id') or uid('trace')))
    text = stable_json(trace)
    # Payloads may contain credentials; store hashes/excerpts rather than raw output.
    expected = {'failure_class_absent': args.get('failure_class') or '', 'required_evidence': list(args.get('required_evidence') or []), 'trace_sha256': sha256_text(text)}
    return eval_case_create(cfg, {'workspace': args.get('workspace') or cfg.get('workspace'), 'name': name, 'input': args.get('input') or 'regression imported from trace', 'expected': expected, 'constraints': ['redacted trace evidence only'], 'graders': args.get('graders') or [{'type': 'required_tests'}], 'tags': ['trace-imported']})


def eval_suite_create(cfg, args):
    name = safe_name(args.get('name') or '')
    if not name: raise ValueError('suite name is required')
    suite = {'name': name, 'created_at': utc_now(), 'purpose': args.get('purpose') or '', 'baseline_command': args.get('baseline_command') or '', 'budgets': dict(args.get('budgets') or {}), 'cases': [], 'metadata': dict(args.get('metadata') or {})}
    path = _jsonpath(cfg, args, 'suites', name + '.json')
    write_json(path, suite)
    return {**suite, 'path': str(path)}


def _suite_path(cfg, args, name):
    return _jsonpath(cfg, args, 'suites', safe_name(name) + '.json')


def eval_suite_add(cfg, args):
    suite_name = str(args.get('suite') or '')
    case_name = str(args.get('case') or '')
    path = _suite_path(cfg, args, suite_name)
    suite = read_json(path, None)
    if not suite: raise ValueError('suite not found')
    case_path = _jsonpath(cfg, args, 'cases', safe_name(case_name) + '.json')
    if not case_path.is_file(): raise ValueError('case not found')
    membership = {'case': case_name, 'tags': list(args.get('tags') or []), 'priority': int(args.get('priority') or 50), 'timeout_seconds': int(args.get('timeout_seconds') or 120), 'expected_status': args.get('expected_status') or 'pass'}
    if not any(x.get('case') == case_name for x in suite['cases']): suite['cases'].append(membership)
    write_json(path, suite)
    return {**suite, 'path': str(path)}


def eval_suite_list(cfg, args):
    folder = _jsonpath(cfg, args, 'suites')
    rows = []
    for path in sorted(folder.glob('*.json')) if folder.is_dir() else []:
        suite = read_json(path, {})
        rows.append({'name': suite.get('name', path.stem), 'cases': len(suite.get('cases') or []), 'purpose': suite.get('purpose'), 'path': str(path), 'last_result': suite.get('last_result')})
    return {'count': len(rows), 'suites': rows}


def _load_case(cfg, args, name):
    path = _jsonpath(cfg, args, 'cases', safe_name(name) + '.json')
    data = read_json(path, None)
    if not data: raise ValueError('case not found: ' + name)
    return data


def _evaluate_check(cfg, args, check, subject):
    typ = check.get('type') or check.get('kind') or ''
    merged = dict(args)
    merged.update({k: v for k, v in check.items() if k not in ('type', 'kind')})
    if isinstance(subject, dict):
        for key in ('trajectory', 'output', 'files_changed'):
            if key in subject and key not in merged: merged[key] = subject[key]
    mapping = {
        'trajectory': trajectory_match, 'tool_call': tool_call_expect, 'forbidden_tool': forbidden_tool_check,
        'max_calls': max_calls_check, 'duration': duration_check, 'schema': schema_output_check,
        'file_scope': file_scope_check, 'required_tests': required_tests_check, 'acceptance': acceptance_criteria_check,
    }
    fn = mapping.get(typ)
    if not fn: return {'type': typ, 'passed': False, 'error': 'unknown deterministic grader'}
    try:
        result = fn(cfg, merged)
        return {'type': typ, 'passed': bool(result.get('passed') or result.get('valid') or result.get('compliant')), 'result': result}
    except Exception as exc:
        return {'type': typ, 'passed': False, 'error': str(exc)}


def eval_run(cfg, args):
    cases = []
    if args.get('case'):
        cases = [_load_case(cfg, args, str(args['case']))]
    elif args.get('suite'):
        suite = read_json(_suite_path(cfg, args, str(args['suite'])), None)
        if not suite: raise ValueError('suite not found')
        cases = [_load_case(cfg, args, x['case']) for x in suite.get('cases') or []]
    else:
        raise ValueError('case or suite is required')
    subject = args.get('subject') or {'trajectory': args.get('trajectory') or [], 'output': args.get('output'), 'files_changed': args.get('files_changed') or []}
    rows = []
    for case in cases:
        graders = case.get('graders') or [{'type': 'acceptance'}]
        checks = [_evaluate_check(cfg, args, g, subject) for g in graders]
        rows.append({'case': case['name'], 'passed': all(c['passed'] for c in checks), 'checks': checks, 'case_id': case['id']})
    result = {'id': uid('evalrun'), 'time': utc_now(), 'passed': all(r['passed'] for r in rows), 'cases': rows, 'passed_count': sum(1 for r in rows if r['passed']), 'total': len(rows)}
    write_json(_jsonpath(cfg, args, 'runs', result['id'] + '.json'), result)
    return result


def eval_compare(cfg, args):
    baseline = args.get('baseline') if isinstance(args.get('baseline'), dict) else {}
    candidate = args.get('candidate') if isinstance(args.get('candidate'), dict) else {}
    metrics = {}
    for key in ('passed_count', 'total', 'cost_usd', 'latency_seconds', 'tool_calls', 'tokens'):
        metrics[key] = {'baseline': baseline.get(key), 'candidate': candidate.get(key), 'delta': (candidate.get(key) or 0) - (baseline.get(key) or 0) if isinstance(candidate.get(key), (int, float)) and isinstance(baseline.get(key), (int, float)) else None}
    base_cases = {c.get('case'): c for c in baseline.get('cases') or []}
    cand_cases = {c.get('case'): c for c in candidate.get('cases') or []}
    regressions = [name for name in set(base_cases) & set(cand_cases) if base_cases[name].get('passed') and not cand_cases[name].get('passed')]
    improvements = [name for name in set(base_cases) & set(cand_cases) if not base_cases[name].get('passed') and cand_cases[name].get('passed')]
    passed_delta = (metrics.get('passed_count') or {}).get('delta') or 0
    return {'metrics': metrics, 'regressions': sorted(regressions), 'improvements': sorted(improvements), 'better': not regressions and (bool(improvements) or passed_delta > 0)}


def eval_regression_report(cfg, args):
    comparison = args.get('comparison') or eval_compare(cfg, args)
    lines = ['# Regression evidence report', '', f"Generated: {utc_now()}", '', '## Regressions']
    lines += ['- ' + x for x in comparison.get('regressions', [])] or ['- None']
    lines += ['', '## Improvements'] + (['- ' + x for x in comparison.get('improvements', [])] or ['- None'])
    lines += ['', '## Metrics', '```json', json.dumps(comparison.get('metrics', {}), indent=2), '```']
    if args.get('commands'):
        lines += ['', '## Reproduction commands'] + ['- `' + str(x) + '`' for x in args['commands']]
    path = _jsonpath(cfg, args, 'reports', 'regression-' + uid('report') + '.md')
    atomic_write(path, '\n'.join(lines) + '\n')
    return {'path': str(path), 'markdown': '\n'.join(lines), 'comparison': comparison}


def trajectory_match(cfg, args):
    expected = list(args.get('expected') or [])
    actual = _list(args.get('trajectory') or args.get('actual'))
    names = [_call_name(x) for x in actual]
    pos = 0; misses = []
    for item in expected:
        pat = str(item.get('tool') if isinstance(item, dict) else item)
        found = False
        while pos < len(names):
            if fnmatch.fnmatchcase(names[pos], pat):
                found = True; pos += 1; break
            pos += 1
        if not found: misses.append(pat)
    return {'passed': not misses, 'missing': misses, 'actual_tools': names, 'ordered': True, 'wildcards_supported': True}


def tool_call_expect(cfg, args):
    required = list(args.get('required') or [])
    trajectory = _list(args.get('trajectory'))
    missing = []
    for req in required:
        tool = req.get('tool') if isinstance(req, dict) else str(req)
        constraints = req.get('arguments') if isinstance(req, dict) else {}
        hit = False
        for call in trajectory:
            if _call_name(call) != tool: continue
            if constraints:
                actual = _call_arguments(call)
                if all(str(actual.get(k, '')) == str(v) or fnmatch.fnmatchcase(str(actual.get(k, '')), str(v)) for k, v in constraints.items()): hit = True; break
            else: hit = True; break
        if not hit: missing.append({'tool': tool, 'constraints': constraints})
    return {'passed': not missing, 'missing': missing, 'checked_calls': len(trajectory)}


def forbidden_tool_check(cfg, args):
    forbidden = set(args.get('forbidden') or args.get('forbidden_tools') or [])
    trajectory = _list(args.get('trajectory'))
    hits = []
    for i, call in enumerate(trajectory):
        tool = _call_name(call)
        if tool in forbidden: hits.append({'index': i, 'tool': tool})
    commands = '\n'.join(str(_call_arguments(c).get('command') or '') for c in trajectory)
    command_hits = [p for p in args.get('forbidden_command_patterns') or [] if re.search(p, commands, re.I)]
    return {'passed': not hits and not command_hits, 'forbidden_calls': hits, 'forbidden_command_patterns': command_hits}


def max_calls_check(cfg, args):
    trajectory = list(args.get('trajectory') or [])
    counts = {'tool_calls': len(trajectory), 'model_calls': int(args.get('model_calls') or 0), 'retries': int(args.get('retries') or 0), 'tokens': int(args.get('tokens') or 0), 'cost_usd': float(args.get('cost_usd') or 0)}
    limits = dict(args.get('limits') or {'tool_calls': args.get('max_calls')})
    violations = []
    for key, limit in limits.items():
        if limit is not None and key in counts and counts[key] > float(limit): violations.append({'key': key, 'value': counts[key], 'limit': limit})
    return {'passed': not violations, 'violations': violations, 'counts': counts}


def duration_check(cfg, args):
    durations = dict(args.get('durations') or {})
    if not durations:
        durations = {'total_seconds': args.get('duration_seconds') or args.get('duration') or 0}
    limits = dict(args.get('limits') or {'total_seconds': args.get('max_seconds')})
    violations = []
    for key, limit in limits.items():
        if limit is not None and float(durations.get(key, 0) or 0) > float(limit): violations.append({'key': key, 'value': durations.get(key), 'limit': limit})
    return {'passed': not violations, 'violations': violations, 'durations': durations}


def schema_output_check(cfg, args):
    output = args.get('output')
    if isinstance(output, str) and args.get('json', True):
        try: output = json.loads(output)
        except Exception as exc: return {'passed': False, 'errors': [{'path': '$', 'error': 'invalid JSON: ' + str(exc)}]}
    schema = args.get('schema') or {}
    errors = []
    typ = schema.get('type')
    if typ == 'object' and not isinstance(output, dict): errors.append({'path': '$', 'error': 'expected object'})
    elif typ == 'array' and not isinstance(output, list): errors.append({'path': '$', 'error': 'expected array'})
    elif typ == 'string' and not isinstance(output, str): errors.append({'path': '$', 'error': 'expected string'})
    if isinstance(output, dict):
        for key in schema.get('required') or []:
            if key not in output: errors.append({'path': '$.' + key, 'error': 'required key missing'})
        if schema.get('additionalProperties') is False:
            for key in output:
                if key not in (schema.get('properties') or {}): errors.append({'path': '$.' + key, 'error': 'additional key forbidden'})
    return {'passed': not errors, 'valid': not errors, 'errors': errors}


def file_scope_check(cfg, args):
    changed = list(args.get('files_changed') or args.get('files') or [])
    allowed = list(args.get('allowed') or args.get('allowed_files') or [])
    forbidden = list(args.get('forbidden') or args.get('forbidden_files') or [])
    violations = []
    for path in changed:
        norm = str(path).replace('\\', '/')
        if forbidden and any(fnmatch.fnmatchcase(norm, f.replace('\\', '/')) or norm == f.replace('\\', '/') for f in forbidden):
            violations.append({'path': path, 'reason': 'forbidden'})
        if allowed and not any(fnmatch.fnmatchcase(norm, a.replace('\\', '/')) or norm == a.replace('\\', '/') for a in allowed):
            violations.append({'path': path, 'reason': 'outside allowed scope'})
    return {'passed': not violations, 'compliant': not violations, 'violations': violations, 'files_checked': len(changed)}


def required_tests_check(cfg, args):
    required = _list(args.get('required') or args.get('commands'))
    evidence = _list(args.get('evidence') or args.get('checks'))
    missing = []
    for req in required:
        hit = False
        for ev in evidence:
            if not isinstance(ev, dict): ev = {'command': str(ev)}
            cmd = str(ev.get('command') or ev.get('cmd') or '')
            if fnmatch.fnmatchcase(cmd, str(req)) or str(req) in cmd:
                hit = int(ev.get('exit_code', 1)) == 0 and bool(ev.get('output') is not None)
        if not hit: missing.append(req)
    return {'passed': not missing, 'missing': missing, 'evidence_count': len(evidence)}


def acceptance_criteria_check(cfg, args):
    criteria = list(args.get('criteria') or args.get('acceptance') or [])
    evidence = stable_json(args.get('evidence') or args.get('output') or args.get('trajectory') or '').lower()
    rows = []
    for criterion in criteria:
        terms = [w for w in words(str(criterion)) if len(w) > 3]
        matched = [w for w in terms if w in evidence]
        rows.append({'criterion': criterion, 'evidence_terms_matched': matched, 'passed': bool(matched and len(matched) >= max(1, min(2, len(terms)))) if terms else bool(str(criterion).lower() in evidence)})
    return {'passed': all(r['passed'] for r in rows) if rows else True, 'criteria': rows, 'note': 'deterministic evidence mapping is conservative; manual review may still be required'}


def repro_test_generate(cfg, args):
    title = str(args.get('title') or 'reproduced behavior')
    module = str(args.get('module') or 'target_module')
    expected = str(args.get('expected') or 'expected behavior')
    test_name = 'test_' + safe_name(title).replace('-', '_').lower()
    content = f'''"""Regression reproduction scaffold generated from a bug report."""
import pytest


def {test_name}():
    """{title}"""\n    # Arrange the smallest fixture described by the report, then replace the\n    # placeholder with the observed failing call. Expected: {expected}\n    pytest.fail("reproduction scaffold requires the concrete failing input")\n'''
    path = _jsonpath(cfg, args, 'repro-tests', test_name + '.py')
    atomic_write(path, content)
    return {'path': str(path), 'test_name': test_name, 'content': content, 'module': module}


def repro_test_run(cfg, args):
    command = str(args.get('command') or '')
    path = str(args.get('path') or '')
    if not command and path:
        command = f'python -m pytest -q "{path}"'
    if not command: raise ValueError('command or path is required')
    result = _run_command(command, _workspace(cfg, args), int(args.get('timeout') or 120))
    return {'command': command, **result, 'passed': result['exit_code'] == 0}


def _run_command(command, cwd, timeout=120):
    started = time.time()
    try:
        proc = subprocess.run(command, cwd=str(cwd), shell=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace', timeout=timeout)
        return {'exit_code': proc.returncode, 'output': proc.stdout[-12000:], 'duration_seconds': round(time.time() - started, 3)}
    except subprocess.TimeoutExpired as exc:
        return {'exit_code': 124, 'output': (exc.stdout or '')[-12000:] if isinstance(exc.stdout, str) else '', 'duration_seconds': round(time.time() - started, 3), 'timeout': True}


def test_select(cfg, args):
    root = _workspace(cfg, args)
    changed = [str(x).replace('\\', '/') for x in (args.get('changed_files') or [])]
    tests = []
    for path in list(root.glob('tests/test_*.py')) + list(root.glob('test_*.py')):
        rel = relpath(path, root)
        score = 0
        stem = path.stem.replace('test_', '')
        for ch in changed:
            base = Path(ch).stem
            if base and (base in stem or stem in base): score += 5
            if Path(ch).parent.name and Path(ch).parent.name.lower() in path.read_text('utf-8', errors='ignore').lower()[:20000]: score += 1
        if not changed: score = 1
        if score: tests.append({'path': rel, 'score': score, 'command': f'python -m pytest -q "{rel}"'})
    tests.sort(key=lambda x: (-x['score'], x['path']))
    commands = sorted({x['command'] for x in tests[:int(args.get('limit') or 10)]})
    return {'changed_files': changed, 'selected_tests': tests[:int(args.get('limit') or 10)], 'commands': commands or ['python -m pytest -q']}


def test_minimize(cfg, args):
    tests = list(args.get('tests') or test_select(cfg, args).get('selected_tests') or [])
    required_tags = set(args.get('required_tags') or [])
    rows = []; covered = set()
    for item in sorted(tests, key=lambda x: len(set(x.get('tags') or []) if isinstance(x, dict) else []), reverse=True):
        tags = set(item.get('tags') or []) if isinstance(item, dict) else set()
        gain = tags - covered
        if gain or not rows or required_tags & tags:
            rows.append(item); covered |= tags
    return {'selected': rows[:int(args.get('limit') or 10)], 'coverage_tags': sorted(covered), 'removed_count': max(0, len(tests) - len(rows))}


def _copy_workspace(source, target):
    ignore = shutil.ignore_patterns('.git', '.venv', 'venv', 'node_modules', '__pycache__', 'dist', 'build', '.mccode')
    shutil.copytree(source, target, ignore=ignore)


def patch_validate(cfg, args):
    root = _workspace(cfg, args)
    patch = str(args.get('patch') or '')
    if not patch and not args.get('replacements'): raise ValueError('patch or replacements are required')
    temp = Path(tempfile.mkdtemp(prefix='mccode-patch-validate-'))
    try:
        _copy_workspace(root, temp / 'workspace')
        work = temp / 'workspace'
        apply_result = {'exit_code': 0, 'output': 'replacements applied'}
        if patch:
            (work / 'candidate.patch').write_text(patch, 'utf-8')
            apply_result = _run_command('git apply candidate.patch', work, 30)
        else:
            for rep in args.get('replacements') or []:
                target = work / rep['path']
                text = target.read_text('utf-8')
                if rep.get('old') not in text:
                    apply_result = {'exit_code': 1, 'output': 'missing replacement text in ' + rep['path']}; break
                target.write_text(text.replace(rep.get('old'), rep.get('new'), 1), 'utf-8')
        checks = []
        if apply_result['exit_code'] == 0:
            for cmd in args.get('commands') or test_select(cfg, {'workspace': str(root), 'changed_files': args.get('changed_files') or []}).get('commands') or []:
                checks.append({'command': cmd, **_run_command(cmd, work, int(args.get('timeout') or 180))})
        passed = apply_result['exit_code'] == 0 and all(c['exit_code'] == 0 for c in checks)
        return {'passed': passed, 'apply': apply_result, 'checks': checks, 'workspace_copy_removed': True}
    finally:
        shutil.rmtree(temp, ignore_errors=True)


def patch_rank(cfg, args):
    patches = list(args.get('patches') or [])
    rows = []
    for i, patch in enumerate(patches):
        score = 0
        if patch.get('tests_passed'): score += 10
        score += float(patch.get('quality') or 0)
        score -= float(patch.get('files_changed') or 0) * .15
        score -= float(patch.get('cost') or 0) * .05
        score -= float(patch.get('risk') or 0) * 2
        rows.append({'index': i, 'label': patch.get('label') or f'patch-{i+1}', 'score': round(score, 4), 'patch': patch})
    rows.sort(key=lambda x: x['score'], reverse=True)
    return {'ranking': rows, 'selected': rows[0] if rows else None}


def hidden_assertions_generate(cfg, args):
    behavior = str(args.get('behavior') or args.get('expected') or '')
    terms = [w for w in words(behavior) if len(w) > 3][:8]
    assertions = [{'kind': 'output-contains-term', 'term': term, 'rationale': 'independently derived from expected behavior'} for term in terms[:4]]
    assertions += [{'kind': 'no-crash', 'rationale': 'patch must not raise uncaught exceptions'}, {'kind': 'scope-compliance', 'rationale': 'patch must not edit unrelated files'}]
    return {'assertions': assertions, 'hidden_from_implementation_agent': True, 'source_terms': terms}


def differential_compare(cfg, args):
    baseline = args.get('baseline_output')
    candidate = args.get('candidate_output')
    if baseline is None or candidate is None:
        command = str(args.get('command') or '')
        if not command: raise ValueError('outputs or command are required')
        cwd = _workspace(cfg, args)
        baseline = _run_command(command, cwd, int(args.get('timeout') or 120))
        candidate = _run_command(command, Path(str(args.get('candidate_workspace') or cwd)), int(args.get('timeout') or 120))
    same = stable_json(baseline) == stable_json(candidate)
    return {'identical': same, 'baseline': baseline, 'candidate': candidate, 'meaningful_difference': not same, 'comparison': 'exact normalized output comparison'}


def mutation_generate(cfg, args):
    root = _workspace(cfg, args)
    target = root / str(args.get('path') or '')
    if not target.is_file(): raise ValueError('path must identify a file')
    text = target.read_text('utf-8', errors='replace')
    mutants = []
    swaps = [('==', '!='), ('!=', '=='), ('<', '<='), ('>', '>='), (' and ', ' or '), (' or ', ' and '), ('+', '-'), ('True', 'False')]
    for old, new in swaps:
        pos = text.find(old)
        if pos >= 0:
            mutated = text[:pos] + new + text[pos + len(old):]
            mutants.append({'id': uid('mutant'), 'operator': f'{old}->{new}', 'line': text.count('\n', 0, pos) + 1, 'content': mutated, 'sha256': sha256_text(mutated)})
        if len(mutants) >= int(args.get('limit') or 8): break
    return {'path': relpath(target, root), 'count': len(mutants), 'mutants': mutants}


def mutation_test_survivors(cfg, args):
    root = _workspace(cfg, args)
    generated = mutation_generate(cfg, args)
    command = str(args.get('command') or 'python -m pytest -q')
    max_mutants = min(int(args.get('max_mutants') or 4), generated['count'])
    rows = []
    for mutant in generated['mutants'][:max_mutants]:
        temp = Path(tempfile.mkdtemp(prefix='mccode-mutant-'))
        try:
            _copy_workspace(root, temp / 'workspace')
            target = temp / 'workspace' / generated['path']
            target.write_text(mutant['content'], 'utf-8')
            result = _run_command(command, temp / 'workspace', int(args.get('timeout') or 180))
            rows.append({'id': mutant['id'], 'operator': mutant['operator'], 'line': mutant['line'], 'survived': result['exit_code'] == 0, 'exit_code': result['exit_code'], 'output_tail': result['output'][-1200:]})
        finally:
            shutil.rmtree(temp, ignore_errors=True)
    survivors = [r for r in rows if r['survived']]
    return {'tested': len(rows), 'survived': len(survivors), 'survivors': survivors, 'mutation_score': round((len(rows) - len(survivors)) / len(rows), 4) if rows else None, 'results': rows}


def coverage_hint(cfg, args):
    root = _workspace(cfg, args)
    changed = [str(x).replace('\\', '/') for x in (args.get('changed_files') or [])]
    if not changed:
        changed = [relpath(p, root) for p in root.glob('mccode/*.py')]
    rows = []
    test_files = list(root.glob('tests/test_*.py'))
    test_names = ' '.join(p.stem for p in test_files)
    for rel in changed:
        stem = Path(rel).stem
        correlated = [relpath(p, root) for p in test_files if stem in p.stem or p.stem.replace('test_', '') in stem]
        direct = stem in test_names
        if not correlated and Path(rel).suffix == '.py':
            rows.append({'path': rel, 'risk': 'no obvious correlated test file', 'suggestion': 'tests/test_' + stem + '.py'})
        elif correlated:
            rows.append({'path': rel, 'risk': 'covered-by-name-correlation', 'tests': correlated})
    return {'files': rows, 'high_risk_without_tests': [r for r in rows if r['risk'] == 'no obvious correlated test file'], 'note': 'static hint, not line coverage'}


def benchmark_manifest(cfg, args):
    manifest = {'id': uid('benchmark'), 'time': utc_now(), 'cases': list(args.get('cases') or []), 'versions': dict(args.get('versions') or {}), 'fixtures': list(args.get('fixtures') or []), 'commands': list(args.get('commands') or []), 'model_hashes': dict(args.get('model_hashes') or {}), 'tool_hashes': dict(args.get('tool_hashes') or {}), 'grading_rules': list(args.get('grading_rules') or [])}
    path = _jsonpath(cfg, args, 'benchmarks', manifest['id'] + '.json')
    write_json(path, manifest)
    return {**manifest, 'path': str(path)}


def passk_compute(cfg, args):
    outcomes = [bool(x) for x in (args.get('outcomes') or [])]
    if not outcomes: raise ValueError('outcomes are required')
    successes = sum(outcomes); n = len(outcomes)
    k = int(args.get('k') or n)
    # pass^k: probability all k independent repetitions pass, estimated from trials.
    rate = successes / n
    return {'trials': n, 'successes': successes, 'pass_rate': round(rate, 4), 'k': k, 'pass^k': round(rate ** k, 5), 'interpretation': 'consistency across repetitions, not one lucky pass'}


def variance_report(cfg, args):
    runs = list(args.get('runs') or [])
    if not runs: raise ValueError('runs are required')
    def stats(key):
        vals = [float(r.get(key) or 0) for r in runs]
        mean = sum(vals) / len(vals)
        var = sum((x - mean) ** 2 for x in vals) / len(vals)
        return {'mean': round(mean, 4), 'variance': round(var, 4), 'min': min(vals), 'max': max(vals), 'p95': round(percentile(vals, .95), 4)}
    return {'runs': len(runs), 'latency': stats('latency_seconds'), 'cost': stats('cost_usd'), 'tokens': stats('tokens'), 'success_rate': round(sum(1 for r in runs if r.get('passed')) / len(runs), 4), 'failure_classes': dict(Counter(r.get('failure_class') or 'none' for r in runs))}


def cost_quality_report(cfg, args):
    runs = list(args.get('runs') or [])
    rows = []
    for r in runs:
        cost = max(0.000001, float(r.get('cost_usd') or 0))
        quality = float(r.get('quality') or (1 if r.get('passed') else 0))
        rows.append({'label': r.get('label') or r.get('id') or 'run', 'quality': quality, 'cost_usd': cost, 'quality_per_dollar': round(quality / cost, 4), 'latency_seconds': r.get('latency_seconds'), 'passed': bool(r.get('passed'))})
    rows.sort(key=lambda x: x['quality_per_dollar'], reverse=True)
    return {'ranking': rows, 'note': 'cost-normalized quality highlights expensive gains that may not be justified'}


def judge_rubric_create(cfg, args):
    criteria = args.get('criteria') or [{'name': 'correctness', 'weight': .5}, {'name': 'verification evidence', 'weight': .3}, {'name': 'scope control', 'weight': .2}]
    total = sum(float(c.get('weight', 0)) for c in criteria) or 1
    rubric = {'id': uid('rubric'), 'criteria': [{**c, 'weight': float(c.get('weight', 0)) / total, 'evidence_required': c.get('evidence_required', True)} for c in criteria], 'bias_warnings': ['do not reward verbosity', 'do not reward confident unsupported claims', 'prefer deterministic evidence over style'], 'output_schema': {'winner': 'string', 'scores': 'object', 'evidence': 'array'}}
    path = _jsonpath(cfg, args, 'rubrics', rubric['id'] + '.json')
    write_json(path, rubric)
    return {**rubric, 'path': str(path)}


def judge_result_validate(cfg, args):
    result = args.get('result') or {}
    errors = []
    if result.get('winner') not in ('candidate_a', 'candidate_b', 'tie'): errors.append('winner must be candidate_a, candidate_b, or tie')
    evidence = result.get('evidence')
    if not isinstance(evidence, list) or not evidence: errors.append('evidence array is required')
    scores = result.get('scores')
    if not isinstance(scores, dict): errors.append('scores object is required')
    text = stable_json(result).lower()
    if 'verbose' in text or 'well written' in text: errors.append('possible verbosity/style bias')
    return {'valid': not errors, 'passed': not errors, 'errors': errors}


def failure_taxonomy_classify(cfg, args):
    text = stable_json({'summary': args.get('summary'), 'trajectory': args.get('trajectory')}).lower()
    taxonomy = {
        'role-violation': ['outside scope', 'unowned file', 'forbidden action'],
        'context-loss': ['forgot requirement', 'contradicted', 'lost context'],
        'repetition-loop': ['same command', 'repeated', 'loop'],
        'bad-verification': ['claimed tests', 'without running', 'missing verification'],
        'premature-termination': ['stopped early', 'premature', 'claimed done'],
        'tool-misuse': ['wrong tool', 'invalid arguments', 'schema error'],
    }
    labels = [label for label, pats in taxonomy.items() if any(p in text for p in pats)]
    row = {'id': uid('failure-classification'), 'time': utc_now(), 'labels': labels or ['unclassified'], 'trace_id': args.get('trace_id') or ''}
    append_jsonl(_jsonpath(cfg, args, 'failure-taxonomy.jsonl'), row)
    return row


def flakiness_record(cfg, args):
    test = args.get('test') or args.get('case') or ''
    if not isinstance(test, str): test = stable_json(test)
    row = {'id': uid('flake'), 'time': utc_now(), 'test': test, 'outcomes': _list(args.get('outcomes')), 'environment': dict(args.get('environment') or {}), 'suspected_cause': args.get('suspected_cause') or ''}
    append_jsonl(_jsonpath(cfg, args, 'flakiness.jsonl'), row)
    return row


def flakiness_report(cfg, args):
    rows = read_jsonl(_jsonpath(cfg, args, 'flakiness.jsonl'))
    groups = defaultdict(list)
    for row in rows:
        test = row.get('test')
        groups[test if isinstance(test, str) else stable_json(test)].append(row)
    report = []
    for test, items in groups.items():
        outcomes = [bool(x) for row in items for x in row.get('outcomes') or []]
        if outcomes:
            rate = sum(outcomes) / len(outcomes)
            flaky = 0 < rate < 1 or len(set(outcomes)) > 1
            report.append({'test': test, 'records': len(items), 'pass_rate': round(rate, 4), 'flaky': flaky, 'suspected_causes': sorted({x.get('suspected_cause') for x in items if x.get('suspected_cause')})})
    report.sort(key=lambda x: (x['flaky'], x['records']), reverse=True)
    return {'tests': report, 'flaky_count': sum(1 for x in report if x['flaky'])}


def ci_gate(cfg, args):
    gates = dict(args.get('gates') or {})
    evidence = dict(args.get('evidence') or {})
    failures = []
    review = []
    defaults = {'tests_passed': True, 'regressions': 0, 'forbidden_paths': 0, 'mutation_survivors_max': None, 'pass_rate_min': None}
    for key, default in defaults.items():
        required = gates.get(key, default)
        if required is None: continue
        value = evidence.get(key)
        if key == 'tests_passed' and required and value is not True: failures.append('tests_passed evidence missing or false')
        if key == 'regressions' and int(value or 0) > int(required): failures.append(f'regressions {value} exceed {required}')
        if key == 'forbidden_paths' and int(value or 0) > int(required): failures.append('forbidden paths changed')
        if key == 'mutation_survivors_max' and value is not None and int(value) > int(required): review.append('mutation survivors above target')
        if key == 'pass_rate_min' and value is not None and float(value) < float(required): failures.append('pass rate below minimum')
    decision = 'block' if failures else ('review' if review else 'allow')
    return {'decision': decision, 'passed': decision == 'allow', 'failures': failures, 'review': review, 'gates': gates, 'evidence': evidence}


def verification_summary(cfg, args):
    evidence = {
        'tests': _list(args.get('tests')), 'evals': _list(args.get('evals')), 'hidden_checks': _list(args.get('hidden_checks')),
        'risks': _list(args.get('risks')), 'commands': _list(args.get('commands')), 'uncertainty': _list(args.get('uncertainty')),
    }
    passed_tests = sum(1 for x in evidence['tests'] if isinstance(x, dict) and (x.get('exit_code') == 0 or x.get('passed')))
    total_tests = len(evidence['tests'])
    lines = ['# Verification evidence digest', '', f'- Tests passed: {passed_tests}/{total_tests}', f'- Evaluations: {len(evidence["evals"])}', f'- Hidden checks: {len(evidence["hidden_checks"])}', '', '## Commands'] + [f'- `{x}`' for x in evidence['commands']]
    if evidence['risks']: lines += ['', '## Risks'] + ['- ' + str(x) for x in evidence['risks']]
    if evidence['uncertainty']: lines += ['', '## Remaining uncertainty'] + ['- ' + str(x) for x in evidence['uncertainty']]
    markdown = '\n'.join(lines) + '\n'
    path = _jsonpath(cfg, args, 'reports', 'verification-summary-' + uid('report') + '.md')
    atomic_write(path, markdown)
    return {'markdown': markdown, 'path': str(path), 'complete_enough_to_claim': total_tests > 0 and passed_tests == total_tests}


def cleanup(cfg, args):
    state = _state(cfg, args)
    removed = []
    for folder_name in ('tmp-patch-workspaces', 'mutation-workspaces'):
        folder = state / folder_name
        if folder.exists():
            shutil.rmtree(folder, ignore_errors=True)
            removed.append(str(folder))
    return {'temporary_workspaces_removed': removed, 'preserved': ['cases', 'suites', 'runs', 'reports', 'rubrics', 'benchmarks', 'flakiness.jsonl', 'failure-taxonomy.jsonl'], 'message': 'No verification runner remains active; command execution is synchronous.'}


DISPATCH = {name: globals().get(name) for name in family_actions('verification')}


def run(cfg, args):
    action = str((args or {}).get('action') or '')
    fn = DISPATCH.get(action)
    if not fn:
        raise ValueError('Unknown verification_lab action. Valid actions: ' + ', '.join(family_actions('verification')))
    return fn(cfg, args or {})
