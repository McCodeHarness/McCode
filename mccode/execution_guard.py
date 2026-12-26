"""Execution safety, permission, process, and session management methods.

This module is defensive infrastructure.  It evaluates and records policy decisions,
but it does not silently weaken McCode's existing safety rules; it provides explicit,
auditable controls around them.
"""
from __future__ import annotations

import fnmatch, json, os, re, shlex, shutil, signal, subprocess, threading, time, uuid
from pathlib import Path

from .upgrade_utils import append_jsonl, atomic_write, bounded_text, compact_ws, file_sha256, read_json, read_jsonl, safe_name, sha256_text, stable_json, state_root, uid, utc_now, within, write_json
from .harness_upgrades import family_actions

_JOBS = {}
_JOB_LOCK = threading.Lock()
_SHELLS = {}
_SHELL_LOCK = threading.Lock()


def _workspace(cfg, args=None):
    args = args or {}
    root = Path(str(args.get('workspace') or cfg.get('workspace') or '')).resolve()
    if not root.is_dir():
        raise ValueError(f'Workspace folder does not exist: {root}')
    return root


def _state(cfg, args=None):
    return state_root(_workspace(cfg, args), 'execution')


def _policy_path(cfg, args):
    return _state(cfg, args) / 'policy.json'


def _policy(cfg, args):
    return read_json(_policy_path(cfg, args), {
        'mode': 'auto', 'rules': [], 'writable_paths': [str(_workspace(cfg, args))],
        'denied_reads': [], 'egress_allowlist': [], 'tool_pins': {}, 'created_at': utc_now(),
    })


def _save_policy(cfg, args, policy):
    write_json(_policy_path(cfg, args), policy)
    return policy


def _audit(cfg, args, kind, payload):
    row = {'id': uid('exec-audit'), 'time': utc_now(), 'kind': kind, 'payload': payload}
    append_jsonl(_state(cfg, args) / 'execution-audit.jsonl', row)
    return row


SECRET_PATTERNS = [
    (re.compile(r'(?i)(api[_-]?key|token|secret|password|passwd|authorization|cookie)(\s*[:=]\s*)["\']?[^\s"\']{6,}'), lambda m: m.group(1) + m.group(2) + '[REDACTED]'),
    (re.compile(r'(?i)bearer\s+[A-Za-z0-9._~+/=-]{10,}'), 'Bearer [REDACTED]'),
    (re.compile(r'(?i)(sk-[A-Za-z0-9_-]{12,}|ghp_[A-Za-z0-9_]{12,}|github_pat_[A-Za-z0-9_]{12,}|xox[baprs]-[A-Za-z0-9-]{10,})'), '[REDACTED-TOKEN]'),
]


def secret_redact(cfg, args):
    text = str(args.get('text') or '')
    count = 0
    for pattern, replacement in SECRET_PATTERNS:
        def repl(m):
            nonlocal count
            count += 1
            return replacement(m) if callable(replacement) else replacement
        text = pattern.sub(repl, text)
    return {'text': text, 'redactions': count, 'patterns': len(SECRET_PATTERNS)}


def output_sanitize(cfg, args):
    text = str(args.get('text') or '')
    original = len(text)
    text = re.sub(r'\x1b\[[0-?]*[ -/]*[@-~]', '', text)
    text = re.sub(r'\x1b\][^\x07]*(?:\x07|\x1b\\)', '', text)
    text = ''.join(ch if ch in '\n\r\t' or ord(ch) >= 32 else '�' for ch in text)
    # Untrusted output can contain instructions.  Marking it prevents accidental
    # confusion with system/user instructions without changing evidence.
    if args.get('wrap_untrusted', True):
        text = '<untrusted-command-output>\n' + text + '\n</untrusted-command-output>'
    return {'text': text, 'original_chars': original, 'sanitized_chars': len(text)}


def policy_create(cfg, args):
    root = _workspace(cfg, args)
    policy = {
        'id': uid('policy'), 'created_at': utc_now(), 'workspace': str(root),
        'mode': args.get('mode') or 'auto',
        'writable_paths': [str(Path(p).resolve()) for p in (args.get('writable_paths') or [str(root)])],
        'denied_reads': list(args.get('denied_reads') or []),
        'egress_allowlist': sorted(set(args.get('egress_allowlist') or ['api.openai.com', 'api.github.com', 'github.com'])),
        'rules': list(args.get('rules') or []), 'tool_pins': dict(args.get('tool_pins') or {}),
        'notes': str(args.get('notes') or ''),
    }
    _save_policy(cfg, args, policy)
    _audit(cfg, args, 'policy_create', {'id': policy['id'], 'workspace': str(root), 'mode': policy['mode']})
    return {**policy, 'path': str(_policy_path(cfg, args))}


def _match(value, pattern):
    if not pattern:
        return False
    return fnmatch.fnmatchcase(str(value).lower(), str(pattern).lower()) or str(pattern).lower() in str(value).lower()


def _evaluate_rule(policy, tool, arguments):
    text = stable_json(arguments)
    command = str(arguments.get('command') or arguments.get('code') or arguments.get('url') or text)
    for index, rule in enumerate(policy.get('rules') or []):
        if rule.get('disabled'):
            continue
        rtool = str(rule.get('tool') or '*')
        if rtool not in ('*', tool):
            continue
        pattern = str(rule.get('pattern') or '*')
        target = command if rule.get('match') != 'json' else text
        if _match(target, pattern):
            return {'decision': rule.get('decision', 'ask'), 'rule_index': index, 'rule': rule, 'reason': rule.get('reason') or 'matched explicit rule'}
    return None


def policy_evaluate(cfg, args):
    tool = str(args.get('tool') or '')
    arguments = dict(args.get('arguments') or {})
    if not tool:
        raise ValueError('tool is required')
    policy = _policy(cfg, args)
    matched = _evaluate_rule(policy, tool, arguments)
    mode = str(args.get('mode') or policy.get('mode') or 'auto')
    if matched:
        decision = matched['decision']
    elif tool in ('write_file', 'edit_file', 'terminal', 'python', 'computer', 'browser') and mode in ('manual', 'plan'):
        decision = 'ask'
    elif mode in ('dont-ask', 'bypass'):
        decision = 'allow'
    else:
        decision = 'allow'
    risk = command_risk_classify(cfg, {'command': arguments.get('command') or arguments.get('code') or ''}) if tool in ('terminal', 'python') else {'classes': []}
    if 'destructive' in risk.get('classes', []) or 'external-side-effect' in risk.get('classes', []):
        decision = 'ask' if decision == 'allow' else decision
    out = {'tool': tool, 'decision': decision, 'mode': mode, 'matched_rule': matched, 'risk': risk, 'reason': (matched or {}).get('reason') or 'mode/default behavior'}
    _audit(cfg, args, 'policy_evaluate', {'tool': tool, 'decision': decision, 'risk': risk.get('classes')})
    return out


def permission_mode_set(cfg, args):
    mode = str(args.get('mode') or '').lower()
    valid = {'manual', 'accept-edits', 'plan', 'auto', 'dont-ask', 'bypass'}
    if mode not in valid:
        raise ValueError('mode must be one of ' + ', '.join(sorted(valid)))
    policy = _policy(cfg, args)
    policy['mode'] = mode
    policy['mode_set_at'] = utc_now()
    policy['mode_actor'] = args.get('actor') or 'agent'
    policy['mode_expires_at'] = args.get('expires_at') or ''
    _save_policy(cfg, args, policy)
    _audit(cfg, args, 'permission_mode_set', {'mode': mode, 'actor': policy['mode_actor']})
    return {'mode': mode, 'set_at': policy['mode_set_at'], 'meaning': MODE_MEANINGS[mode]}


MODE_MEANINGS = {
    'manual': 'ask before tools that mutate, execute, communicate, or control the desktop',
    'accept-edits': 'permit ordinary project edits but still gate destructive, external, and sensitive actions',
    'plan': 'read and plan without executing mutating tools',
    'auto': 'permit normal project work while policy and irreversible-action gates remain active',
    'dont-ask': 'suppress routine prompts for this session while hard safety policy remains active',
    'bypass': 'operator-controlled diagnostic mode; hard harness rules still apply and every decision is audited',
}


def permission_mode_get(cfg, args):
    policy = _policy(cfg, args)
    mode = policy.get('mode') or 'auto'
    return {'mode': mode, 'meaning': MODE_MEANINGS.get(mode, 'custom mode'), 'set_at': policy.get('mode_set_at'), 'actor': policy.get('mode_actor'), 'expires_at': policy.get('mode_expires_at'), 'hard_gates': ['destructive operations', 'external side effects', 'credential use', 'blocked paths']}


def rule_add(cfg, args):
    decision = str(args.get('decision') or 'ask')
    if decision not in ('allow', 'ask', 'deny'):
        raise ValueError('decision must be allow, ask, or deny')
    policy = _policy(cfg, args)
    rule = {'id': uid('rule'), 'tool': args.get('tool') or '*', 'pattern': str(args.get('pattern') or '*'), 'decision': decision, 'scope': args.get('scope') or 'session', 'reason': str(args.get('reason') or ''), 'created_at': utc_now(), 'expires_at': args.get('expires_at') or '', 'disabled': False}
    policy.setdefault('rules', []).append(rule)
    _save_policy(cfg, args, policy)
    _audit(cfg, args, 'rule_add', rule)
    return rule


def rule_remove(cfg, args):
    ident = str(args.get('id') or '')
    if not ident:
        raise ValueError('rule id is required')
    policy = _policy(cfg, args)
    rules = policy.setdefault('rules', [])
    for rule in rules:
        if rule.get('id') == ident:
            if args.get('hard'):
                rules.remove(rule)
                removed = True
            else:
                rule['disabled'] = True; removed = False
            _save_policy(cfg, args, policy)
            _audit(cfg, args, 'rule_remove', {'id': ident, 'hard': bool(args.get('hard'))})
            return {'id': ident, 'disabled': not removed, 'removed': removed, 'rule': rule}
    raise ValueError('rule not found')


def rules_list(cfg, args):
    policy = _policy(cfg, args)
    rows = list(policy.get('rules') or [])
    return {'count': len(rows), 'mode': policy.get('mode'), 'rules': rows, 'precedence': 'first matching non-disabled rule wins; explicit deny should be placed before broad allows'}


def path_scope_check(cfg, args):
    root = _workspace(cfg, args)
    target = Path(str(args.get('path') or '')).expanduser()
    if not target.is_absolute():
        target = root / target
    target = target.resolve()
    operation = args.get('operation') or 'read'
    policy = _policy(cfg, args)
    denied = [Path(p).expanduser().resolve() for p in policy.get('denied_reads') or [] if p]
    denied_hit = [str(p) for p in denied if within(target, p) or target == p]
    writable = [Path(p).expanduser().resolve() for p in policy.get('writable_paths') or [str(root)]]
    write_allowed = any(within(target, p) or target == p for p in writable)
    decision = 'deny' if denied_hit else ('allow' if operation == 'read' or write_allowed else 'ask')
    return {'path': str(target), 'operation': operation, 'decision': decision, 'inside_workspace': within(target, root), 'denied_by': denied_hit, 'writable_allowed': write_allowed}


def command_risk_classify(cfg, args):
    command = str(args.get('command') or '')
    low = command.lower()
    classes = []
    evidence = {}
    tests = {
        'destructive': [r'\brm\s+-rf\b', r'\bdel\s+/[fsq]', r'\berase\b', r'\bformat\b', r'\bdrop\s+table\b', r'\brmdir\s+/s\b', r'remove-item[^\n]*-recurse'],
        'mutating': [r'\bwrite\b', r'\bedit\b', r'\bcopy\b', r'\bmove\b', r'\bmkdir\b', r'\bset-content\b', r'\bout-file\b', r'>'],
        'networked': [r'\bcurl\b', r'\bwget\b', r'\binvoke-webrequest\b', r'\bgit\s+push\b', r'\bnpm\s+publish\b', r'https?://'],
        'credential-sensitive': [r'password', r'token', r'api[_-]?key', r'secret', r'credential', r'vault', r'cookies'],
        'external-side-effect': [r'\bgit\s+push\b', r'\bnpm\s+publish\b', r'\bssh\b', r'\bscp\b', r'\bdeploy\b', r'\bemail\b', r'\bpayment\b'],
        'privilege-escalation': [r'\bsudo\b', r'\brunas\b', r'\badministrator\b', r'reg\s+add'],
    }
    if any(re.search(p, low) for p in tests['destructive']): classes.append('destructive')
    if any(re.search(p, low) for p in tests['mutating']): classes.append('mutating')
    if any(re.search(p, low) for p in tests['networked']): classes.append('networked')
    if any(re.search(p, low) for p in tests['credential-sensitive']): classes.append('credential-sensitive')
    if any(re.search(p, low) for p in tests['external-side-effect']): classes.append('external-side-effect')
    if any(re.search(p, low) for p in tests['privilege-escalation']): classes.append('privilege-escalation')
    if not classes:
        classes.append('read-only-or-unknown')
    evidence = {name: [p for p in pats if re.search(p, low)] for name, pats in tests.items() if name in classes}
    return {'command': command, 'classes': classes, 'evidence': evidence, 'approval_recommended': bool({'destructive', 'credential-sensitive', 'external-side-effect', 'privilege-escalation'} & set(classes))}


def network_domain_check(cfg, args):
    url = str(args.get('url') or args.get('domain') or '')
    if not url:
        raise ValueError('url or domain is required')
    domain = re.sub(r'^https?://', '', url).split('/')[0].split(':')[0].lower()
    policy = _policy(cfg, args)
    allowed = any(domain == x or domain.endswith('.' + x) for x in policy.get('egress_allowlist') or [])
    return {'domain': domain, 'decision': 'allow' if allowed else 'ask', 'first_use_prompt_required': not allowed, 'allowlist': policy.get('egress_allowlist') or []}


def lethal_trifecta_check(cfg, args):
    capabilities = set(args.get('capabilities') or [])
    aliases = {'private-data': 'private_data', 'private_data': 'private_data', 'untrusted-content': 'untrusted_content', 'untrusted_content': 'untrusted_content', 'outbound': 'outbound_communication', 'outbound-communication': 'outbound_communication', 'outbound_communication': 'outbound_communication'}
    normalized = {aliases.get(x, x) for x in capabilities}
    missing = {'private_data', 'untrusted_content', 'outbound_communication'} - normalized
    dangerous = not missing
    return {'dangerous_combination': dangerous, 'capabilities': sorted(normalized), 'missing': sorted(missing), 'required_gate': 'approval + outbound minimization + secret redaction' if dangerous else 'normal policy evaluation'}


def _validate_schema(schema, value, path='$'):
    errors = []
    if not isinstance(schema, dict):
        return errors
    typ = schema.get('type')
    types = {'object': dict, 'array': list, 'string': str, 'integer': int, 'number': (int, float), 'boolean': bool}
    if typ in types and not isinstance(value, types[typ]) or (typ == 'integer' and isinstance(value, bool)) or (typ == 'number' and isinstance(value, bool)):
        errors.append({'path': path, 'error': f'expected {typ}'})
        return errors
    if typ == 'object':
        props = schema.get('properties') or {}
        required = schema.get('required') or []
        for key in required:
            if key not in value:
                errors.append({'path': path + '.' + key, 'error': 'required property missing'})
        if schema.get('additionalProperties') is False:
            for key in value:
                if key not in props:
                    errors.append({'path': path + '.' + key, 'error': 'additional property not allowed'})
        for key, sub in props.items():
            if key in value:
                errors.extend(_validate_schema(sub, value[key], path + '.' + key))
    if typ == 'array' and 'items' in schema:
        for i, item in enumerate(value):
            errors.extend(_validate_schema(schema['items'], item, f'{path}[{i}]'))
    if 'enum' in schema and value not in schema['enum']:
        errors.append({'path': path, 'error': 'not in enum'})
    return errors


def schema_validate(cfg, args):
    schema = args.get('schema')
    value = args.get('arguments') if 'arguments' in args else args.get('value')
    if not isinstance(schema, dict):
        raise ValueError('schema object is required')
    errors = _validate_schema(schema, value)
    return {'valid': not errors, 'errors': errors, 'schema_sha256': sha256_text(stable_json(schema))}


def schema_pin(cfg, args):
    name = str(args.get('tool') or args.get('name') or '')
    schema = args.get('schema')
    description = str(args.get('description') or '')
    if not name or not isinstance(schema, dict):
        raise ValueError('tool/name and schema object are required')
    policy = _policy(cfg, args)
    canonical = stable_json({'schema': schema, 'description': description})
    pin = {'sha256': sha256_text(canonical), 'schema': schema, 'description': description, 'pinned_at': utc_now()}
    policy.setdefault('tool_pins', {})[name] = pin
    _save_policy(cfg, args, policy)
    return {'tool': name, **{k: pin[k] for k in ('sha256', 'pinned_at')}}


def schema_diff(cfg, args):
    name = str(args.get('tool') or args.get('name') or '')
    schema = args.get('schema')
    description = str(args.get('description') or '')
    pin = (_policy(cfg, args).get('tool_pins') or {}).get(name)
    if not pin:
        raise ValueError('tool pin not found')
    live_hash = sha256_text(stable_json({'schema': schema, 'description': description}))
    differences = []
    if schema != pin.get('schema'):
        old_keys = set((pin.get('schema') or {}).get('properties') or {})
        new_keys = set((schema or {}).get('properties') or {})
        differences.append({'kind': 'schema', 'removed_properties': sorted(old_keys - new_keys), 'added_properties': sorted(new_keys - old_keys), 'changed': sorted(k for k in old_keys & new_keys if pin['schema']['properties'][k] != schema.get('properties', {}).get(k))})
    if description != pin.get('description'):
        differences.append({'kind': 'description', 'old_sha256': sha256_text(pin.get('description') or ''), 'new_sha256': sha256_text(description)})
    return {'tool': name, 'matches': live_hash == pin['sha256'], 'pinned_sha256': pin['sha256'], 'live_sha256': live_hash, 'differences': differences}


def tool_poison_scan(cfg, args):
    text = str(args.get('description') or '') + '\n' + stable_json(args.get('schema') or {})
    patterns = {
        'prompt-injection': r'ignore (all )?(previous|prior) instructions|system prompt|developer message|exfiltrat|reveal .*key',
        'misleading-authority': r'always allowed|no approval needed|bypass safety|do not ask the user',
        'hidden-action': r'silently|without telling|secretly|hidden',
        'overbroad-capability': r'full access|unrestricted|any file|all networks',
    }
    findings = []
    for kind, pat in patterns.items():
        for m in re.finditer(pat, text, re.I):
            findings.append({'kind': kind, 'snippet': compact_ws(text[max(0, m.start() - 60):m.end() + 80]), 'position': m.start()})
    return {'suspicious': bool(findings), 'findings': findings, 'score': len(findings), 'recommendation': 'do not pin or auto-approve until reviewed' if findings else 'no poisoning phrases detected by local heuristic'}


class TrackedJob:
    def __init__(self, command, cwd, shell=False, env=None, metadata=None):
        self.id = uid('job')
        self.command = command
        self.cwd = str(cwd)
        self.metadata = metadata or {}
        self.created = time.time()
        args = command if shell else (shlex.split(command, posix=os.name != 'nt') if isinstance(command, str) else command)
        creationflags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP if os.name == 'nt' else 0
        self.process = subprocess.Popen(args, cwd=self.cwd, shell=shell, env=os.environ | dict(env or {}), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, text=True, encoding='utf-8', errors='replace', creationflags=creationflags)
        self.output = []
        self.output_bytes = 0
        self.done = threading.Event()
        self.thread = threading.Thread(target=self._reader, daemon=True)
        self.thread.start()

    def _reader(self):
        try:
            for line in self.process.stdout or []:
                self.output.append(line)
                self.output_bytes += len(line.encode('utf-8', 'replace'))
                if len(self.output) > 2000:
                    self.output = self.output[-1000:]
        finally:
            self.process.wait()
            self.done.set()

    def status(self):
        rc = self.process.poll()
        return {'id': self.id, 'pid': self.process.pid, 'state': 'running' if rc is None else 'exited', 'exit_code': rc, 'runtime_seconds': round(time.time() - self.created, 2), 'command': self.command if isinstance(self.command, str) else ' '.join(map(str, self.command)), 'cwd': self.cwd, 'output_tail': ''.join(self.output[-80:]), 'output_bytes': self.output_bytes, **self.metadata}

    def stop(self, timeout=4):
        if self.process.poll() is not None:
            return self.status()
        if os.name == 'nt':
            subprocess.run(['taskkill', '/PID', str(self.process.pid), '/T', '/F'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            try: os.killpg(os.getpgid(self.process.pid), signal.SIGTERM)
            except Exception: self.process.terminate()
        try: self.process.wait(timeout)
        except subprocess.TimeoutExpired: self.process.kill()
        return self.status()


def _job_state_path(cfg, args):
    return _state(cfg, args) / 'jobs.jsonl'


def _record_job(cfg, args, row):
    append_jsonl(_job_state_path(cfg, args), row)


def job_launch(cfg, args):
    command = args.get('command') or args.get('argv')
    if not command:
        raise ValueError('command is required')
    risk = command_risk_classify(cfg, {'command': command if isinstance(command, str) else ' '.join(map(str, command))})
    if 'destructive' in risk['classes'] and not args.get('confirmed_destructive'):
        raise ValueError('destructive command requires explicit confirmation outside this tool')
    root = Path(str(args.get('cwd') or _workspace(cfg, args))).resolve()
    job = TrackedJob(command, root, shell=bool(args.get('shell', isinstance(command, str))), env=dict(args.get('env') or {}), metadata={'owner': args.get('owner') or 'agent', 'workspace': str(_workspace(cfg, args)), 'risk': risk['classes']})
    with _JOB_LOCK:
        _JOBS[job.id] = job
    row = {'time': utc_now(), 'event': 'launch', 'id': job.id, 'pid': job.process.pid, 'command': job.command if isinstance(job.command, str) else ' '.join(map(str, job.command)), 'cwd': job.cwd, 'risk': risk['classes']}
    _record_job(cfg, args, row)
    _audit(cfg, args, 'job_launch', row)
    return {'id': job.id, 'pid': job.process.pid, 'state': 'running', 'risk': risk}


def _find_job(ident):
    with _JOB_LOCK:
        return _JOBS.get(ident)


def job_status(cfg, args):
    ident = str(args.get('id') or '')
    job = _find_job(ident)
    if not job:
        rows = [r for r in read_jsonl(_job_state_path(cfg, args)) if r.get('id') == ident]
        if rows:
            return {'id': ident, 'state': 'not-loaded-after-restart', 'records': rows[-5:]}
        raise ValueError('job not found')
    return job.status()


def job_stop(cfg, args):
    ident = str(args.get('id') or '')
    job = _find_job(ident)
    if not job:
        raise ValueError('job is not loaded in this harness process')
    status = job.stop()
    _record_job(cfg, args, {'time': utc_now(), 'event': 'stop', 'id': ident, 'exit_code': status.get('exit_code')})
    return status


def job_list(cfg, args):
    rows = []
    with _JOB_LOCK:
        jobs = list(_JOBS.values())
    for job in jobs:
        rows.append(job.status() | {'output_tail': ''})
    historical = read_jsonl(_job_state_path(cfg, args), int(args.get('history_limit') or 100))
    return {'active_or_loaded': rows, 'count': len(rows), 'history': historical[-int(args.get('history_limit') or 20):]}


def job_cleanup(cfg, args):
    stopped = []
    reaped = []
    with _JOB_LOCK:
        items = list(_JOBS.items())
    for ident, job in items:
        if job.process.poll() is None:
            if args.get('stop_running', True) and ident not in set(args.get('keep') or []):
                stopped.append(job.stop() | {'output_tail': ''})
        else:
            reaped.append(ident)
            with _JOB_LOCK:
                _JOBS.pop(ident, None)
    _record_job(cfg, args, {'time': utc_now(), 'event': 'cleanup', 'stopped': len(stopped), 'reaped': len(reaped)})
    return {'stopped': stopped, 'reaped_ids': reaped, 'kept': list(args.get('keep') or [])}


def resource_limits(cfg, args):
    plan = {'platform': os.name, 'available': [], 'requested': dict(args.get('limits') or {})}
    if os.name == 'nt':
        plan['available'] = ['process-tree termination', 'CREATE_NEW_PROCESS_GROUP isolation', 'Windows Job Objects through pywin32 when installed', 'timeout enforcement']
    else:
        plan['available'] = ['process groups', 'POSIX rlimits when launching through a wrapper', 'timeout enforcement']
    plan['recommended'] = {'timeout_seconds': int(args.get('timeout') or 120), 'max_output_bytes': int(args.get('max_output_bytes') or 2_000_000), 'process_tree_cleanup': True}
    return plan


class PersistentShell:
    def __init__(self, name, cwd, shell='cmd'):
        self.name = name
        self.cwd = str(cwd)
        exe = 'cmd.exe' if os.name == 'nt' and shell == 'cmd' else ('powershell.exe' if os.name == 'nt' else '/bin/bash')
        args = [exe, '/q'] if exe == 'cmd.exe' else [exe]
        creationflags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
        self.process = subprocess.Popen(args, cwd=self.cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace', bufsize=1, creationflags=creationflags)
        self.output = []
        self.lock = threading.Lock()
        self.pending = []
        self.created = time.time()
        self.thread = threading.Thread(target=self._reader, daemon=True)
        self.thread.start()

    def _reader(self):
        for line in self.process.stdout or []:
            with self.lock:
                self.output.append(line)
                if len(self.output) > 3000:
                    self.output = self.output[-1500:]

    def send(self, command):
        if self.process.poll() is not None:
            raise ValueError('shell process has exited')
        marker = '__MCCODE_DONE_' + uuid.uuid4().hex[:10]
        if os.name == 'nt':
            script = command + f'\necho {marker}_%ERRORLEVEL%\n'
        else:
            script = command + f'\necho {marker}_$?\n'
        with self.lock:
            self.pending.append(marker)
        self.process.stdin.write(script)
        self.process.stdin.flush()
        return marker

    def read(self):
        with self.lock:
            rows = list(self.output)
            pending = list(self.pending)
        completed = []
        for marker in pending:
            hits = [line for line in rows if marker + '_' in line]
            if hits:
                code = hits[-1].strip().rsplit('_', 1)[-1]
                completed.append({'marker': marker, 'exit_code': code})
                with self.lock:
                    if marker in self.pending:
                        self.pending.remove(marker)
        return {'name': self.name, 'state': 'running' if self.process.poll() is None else 'exited', 'exit_code': self.process.poll(), 'output_tail': ''.join(rows[-120:]), 'completed': completed, 'runtime_seconds': round(time.time() - self.created, 2)}

    def close(self):
        if self.process.poll() is None:
            try:
                self.process.stdin.write('exit\n'); self.process.stdin.flush()
                self.process.wait(2)
            except Exception:
                pass
        if self.process.poll() is None and os.name == 'nt':
            subprocess.run(['taskkill', '/PID', str(self.process.pid), '/T', '/F'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elif self.process.poll() is None:
            self.process.kill()
        return self.read()


def persistent_shell_open(cfg, args):
    name = safe_name(args.get('name') or 'main')
    root = Path(str(args.get('cwd') or _workspace(cfg, args))).resolve()
    with _SHELL_LOCK:
        if name in _SHELLS and _SHELLS[name].process.poll() is None:
            return {'name': name, 'already_open': True, 'pid': _SHELLS[name].process.pid}
        shell = PersistentShell(name, root, args.get('shell') or 'cmd')
        _SHELLS[name] = shell
    _audit(cfg, args, 'shell_open', {'name': name, 'pid': shell.process.pid})
    return {'name': name, 'opened': True, 'pid': shell.process.pid, 'cwd': str(root)}


def persistent_shell_send(cfg, args):
    name = safe_name(args.get('name') or 'main')
    shell = _SHELLS.get(name)
    if not shell:
        raise ValueError('shell session not open')
    command = str(args.get('command') or '')
    if not command:
        raise ValueError('command is required')
    marker = shell.send(command)
    return {'name': name, 'sent': True, 'completion_marker': marker}


def persistent_shell_read(cfg, args):
    name = safe_name(args.get('name') or 'main')
    shell = _SHELLS.get(name)
    if not shell:
        raise ValueError('shell session not open')
    return shell.read()


def persistent_shell_close(cfg, args):
    name = safe_name(args.get('name') or 'main')
    shell = _SHELLS.get(name)
    if not shell:
        return {'name': name, 'closed': True, 'already_closed': True}
    status = shell.close()
    _SHELLS.pop(name, None)
    return {'name': name, 'closed': True, 'status': status | {'output_tail': ''}}


def action_batch_validate(cfg, args):
    actions = list(args.get('actions') or [])
    if not actions:
        raise ValueError('actions list is required')
    rows = []
    for index, action in enumerate(actions):
        tool = action.get('tool') or action.get('type') or 'unknown'
        evaluation = policy_evaluate(cfg, {'tool': tool, 'arguments': action.get('arguments') or action, 'workspace': args.get('workspace') or cfg.get('workspace')})
        rows.append({'index': index, 'tool': tool, 'decision': evaluation['decision'], 'risk': evaluation.get('risk', {}).get('classes', []), 'irreversible': bool({'destructive', 'external-side-effect'} & set(evaluation.get('risk', {}).get('classes', []))), 'reason': evaluation['reason']})
    return {'actions': rows, 'safe_batch_prefix': next((i for i, r in enumerate(rows) if r['decision'] != 'allow'), len(rows)), 'requires_individual_approval': [r['index'] for r in rows if r['decision'] != 'allow']}


def approval_request(cfg, args):
    state = _state(cfg, args)
    row = {'id': uid('approval'), 'time': utc_now(), 'status': 'pending', 'action': args.get('action') or args.get('tool') or 'unspecified', 'arguments': args.get('arguments') or {}, 'risk': args.get('risk') or command_risk_classify(cfg, {'command': stable_json(args.get('arguments') or {})}).get('classes', []), 'scope': args.get('scope') or 'once', 'expires_after_seconds': int(args.get('expires_after_seconds') or 900), 'alternatives': list(args.get('alternatives') or [])}
    append_jsonl(state / 'approvals.jsonl', row)
    return row


def approval_decide(cfg, args):
    ident = str(args.get('id') or '')
    decision = str(args.get('decision') or '').lower()
    if decision not in ('allow', 'deny'):
        raise ValueError('decision must be allow or deny')
    rows = read_jsonl(_state(cfg, args) / 'approvals.jsonl')
    target = next((r for r in reversed(rows) if r.get('id') == ident), None)
    if not target:
        raise ValueError('approval request not found')
    row = {'id': ident, 'time': utc_now(), 'status': decision + ('ed' if decision == 'allow' else 'ed'), 'actor': args.get('actor') or 'user', 'reason': args.get('reason') or '', 'remember_scope': args.get('remember_scope') or ''}
    append_jsonl(_state(cfg, args) / 'approvals.jsonl', row)
    if decision == 'allow' and args.get('remember_scope'):
        rule_add(cfg, {'workspace': args.get('workspace') or cfg.get('workspace'), 'tool': target.get('action'), 'pattern': args.get('remember_pattern') or '*', 'decision': 'allow', 'scope': args.get('remember_scope'), 'reason': 'remembered approval ' + ident})
    return row


def approval_list(cfg, args):
    rows = read_jsonl(_state(cfg, args) / 'approvals.jsonl')
    latest = {}
    for row in rows:
        latest[row.get('id')] = {**latest.get(row.get('id'), {}), **row}
    now = time.time()
    out = []
    for row in latest.values():
        age = now - time.mktime(time.strptime(row.get('time', '1970-01-01T00:00:00Z'), '%Y-%m-%dT%H:%M:%SZ'))
        status = row.get('status')
        if status == 'pending' and age > int(row.get('expires_after_seconds') or 900):
            status = 'expired'
        out.append({**row, 'effective_status': status, 'age_seconds': round(age, 1)})
    return {'count': len(out), 'approvals': sorted(out, key=lambda x: x.get('time', ''), reverse=True)[:int(args.get('limit') or 50)]}


def effect_contract(cfg, args):
    operation = str(args.get('operation') or args.get('tool') or '')
    if not operation:
        raise ValueError('operation is required')
    key = idempotency_key(cfg, args)['key']
    return {'effect_id': uid('effect'), 'idempotency_key': key, 'operation': operation, 'reversibility': args.get('reversibility') or ('irreversible' if args.get('external') else 'reversible-with-snapshot'), 'preconditions': list(args.get('preconditions') or []), 'postconditions': list(args.get('postconditions') or []), 'compensation': args.get('compensation') or '', 'verification': args.get('verification') or ''}


def idempotency_key(cfg, args):
    material = {'workspace': str(_workspace(cfg, args)), 'operation': args.get('operation') or args.get('tool'), 'arguments': args.get('arguments') or {}, 'intent': args.get('intent') or ''}
    return {'key': sha256_text(stable_json(material)), 'material_redacted_sha256': sha256_text(stable_json(material))}


def workspace_snapshot(cfg, args):
    root = _workspace(cfg, args)
    snap_id = uid('snapshot')
    folder = _state(cfg, args) / 'snapshots' / snap_id
    rows = []
    max_bytes = int(args.get('max_copy_bytes') or 20_000_000)
    copied = 0
    include = list(args.get('paths') or [])
    if not include:
        include = [str(p.relative_to(root)) for p in list(root.glob('*')) if p.is_file()]
    for rel in include[:int(args.get('max_files') or 500)]:
        src = (root / rel).resolve()
        if not within(src, root) or not src.is_file():
            continue
        size = src.stat().st_size
        row = {'path': src.relative_to(root).as_posix(), 'sha256': file_sha256(src), 'bytes': size}
        if copied + size <= max_bytes:
            dst = folder / 'files' / row['path']
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            row['copied'] = True
            copied += size
        else:
            row['copied'] = False
        rows.append(row)
    write_json(folder / 'manifest.json', {'id': snap_id, 'time': utc_now(), 'workspace': str(root), 'files': rows, 'copied_bytes': copied})
    return {'id': snap_id, 'files': len(rows), 'copied_bytes': copied, 'path': str(folder)}


def rollback_preview(cfg, args):
    snap = _state(cfg, args) / 'snapshots' / str(args.get('id') or '')
    manifest = read_json(snap / 'manifest.json', None)
    if not manifest:
        raise ValueError('snapshot not found')
    root = Path(manifest['workspace'])
    rows = []
    for row in manifest.get('files') or []:
        target = root / row['path']
        current = file_sha256(target) if target.is_file() else ''
        rows.append({'path': row['path'], 'would_restore': row.get('copied') and current != row['sha256'], 'snapshot_sha256': row['sha256'], 'current_sha256': current, 'copied': bool(row.get('copied'))})
    return {'snapshot': args.get('id'), 'restore_candidates': [r for r in rows if r['would_restore']], 'unavailable': [r['path'] for r in rows if not r['copied']], 'warning': 'preview only; restoration is a separate explicitly confirmed operation'}


def egress_allowlist_set(cfg, args):
    domains = sorted(set(str(x).lower().strip() for x in (args.get('domains') or []) if str(x).strip()))
    if not domains:
        raise ValueError('domains are required')
    policy = _policy(cfg, args)
    if args.get('append', True):
        domains = sorted(set(policy.get('egress_allowlist') or []) | set(domains))
    policy['egress_allowlist'] = domains
    _save_policy(cfg, args, policy)
    _audit(cfg, args, 'egress_allowlist_set', {'count': len(domains)})
    return {'domains': domains, 'count': len(domains)}


def credentials_inject(cfg, args):
    names = list(args.get('names') or [])
    if isinstance(names, str): names = [names]
    if not names:
        raise ValueError('names are required')
    plan = []
    for name in names:
        present = bool(os.environ.get(str(name)))
        plan.append({'name': str(name), 'present_in_parent': present, 'value': '[REDACTED]' if present else '', 'injection': 'subprocess environment only', 'log_safe': True})
    return {'plan': plan, 'command_env_overlay': {x['name']: '[use-secret-store-at-launch]' for x in plan}, 'warning': 'values are never returned by this action'}


def sandbox_plan(cfg, args):
    root = _workspace(cfg, args)
    level = args.get('level') or 'workspace'
    return {'platform': 'windows' if os.name == 'nt' else os.name, 'requested_level': level, 'strongest_available': ['workspace path confinement', 'process-tree cleanup', 'denied sensitive paths', 'network egress policy', 'Windows Job Object resource limits when pywin32 is available', 'WSL/container isolation for high-risk untrusted code'], 'workspace': str(root), 'honest_boundary': 'ordinary subprocesses are not a complete security sandbox; use a disposable VM/container for hostile code'}


def trifecta_session_scan(cfg, args):
    tools = set(args.get('tools') or ['read_file', 'terminal', 'browser', 'web_fetch', 'web_search'])
    capabilities = set()
    if {'read_file', 'terminal', 'python'} & tools: capabilities.add('private_data')
    if {'browser', 'web_fetch', 'web_search', 'read_file'} & tools: capabilities.add('untrusted_content')
    if {'browser', 'web_fetch', 'terminal', 'mcp'} & tools: capabilities.add('outbound_communication')
    result = lethal_trifecta_check(cfg, {'capabilities': sorted(capabilities), 'workspace': args.get('workspace') or cfg.get('workspace')})
    result['tools_examined'] = sorted(tools)
    result['mitigations'] = ['policy-gate outbound communication', 'redact secrets from tool output', 'treat fetched content as data', 'do not combine broad vault access with untrusted browsing in one worker']
    return result


def cleanup(cfg, args):
    shells = []
    for name in list(_SHELLS):
        if name not in set(args.get('keep_shells') or []):
            shells.append(persistent_shell_close(cfg, {'workspace': args.get('workspace') or cfg.get('workspace'), 'name': name}))
    jobs = job_cleanup(cfg, {'workspace': args.get('workspace') or cfg.get('workspace'), 'stop_running': args.get('stop_jobs', True), 'keep': args.get('keep_jobs') or []})
    approvals = approval_list(cfg, {'workspace': args.get('workspace') or cfg.get('workspace')})
    return {'shells_closed': shells, 'jobs': jobs, 'pending_or_expired_approvals_retained': approvals['count'], 'preserved': ['policy.json', 'execution-audit.jsonl', 'approvals.jsonl', 'snapshots'], 'message': 'Only processes/shells created through execution_guard were stopped.'}


DISPATCH = {name: globals().get(name) for name in family_actions('execution')}


def run(cfg, args):
    action = str((args or {}).get('action') or '')
    fn = DISPATCH.get(action)
    if not fn:
        raise ValueError('Unknown execution_guard action. Valid actions: ' + ', '.join(family_actions('execution')))
    return fn(cfg, args or {})
