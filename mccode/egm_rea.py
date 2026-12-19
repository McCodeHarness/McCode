"""EGM and REA workbench.

EGM (Elephant-Goldfish Model) is implemented natively: the Elephant context is a
durable project artifact, while Goldfish reviews are fresh model calls containing
only a reviewer persona, the document and cited source material. REA planning is
a clean-room/evidence workflow layered over McCode's local Ghidra/apktool tools.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import re
import time
import uuid
from pathlib import Path

EGM_DIR = '.mccode/egm'
REVIEW_LENSES = ('design_critic', 'zoom_out', 'comprehension', 'implementation_readiness', 'structural', 'codebase_details', 'style')
REQUIRED_SPEC_SECTIONS = ('problem', 'goals', 'non-goals', 'design', 'alternatives', 'verification', 'rollout', 'open questions')


def root(workspace):
    return Path(workspace) / EGM_DIR


def _safe_name(value):
    value = re.sub(r'[^a-z0-9]+', '-', str(value).lower()).strip('-')
    return value[:64] or 'untitled'


def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, 'utf-8')
    return str(path)


def _read_persona(workspace, lens):
    # The upstream EGM checkout bundled with McCode provides the canonical lens.
    candidates = [
        Path(workspace).parent / 'tools' / 'egm' / 'agents' / f'{lens}.md',
        Path(__file__).resolve().parent.parent / 'tools' / 'egm' / 'agents' / f'{lens}.md',
    ]
    for path in candidates:
        try:
            if path.is_file():
                return path.read_text('utf-8', errors='replace')[:20000]
        except OSError:
            pass
    return f'You are the {lens.replace("_", " ")} Goldfish reviewer. Evaluate only the supplied document and evidence with zero conversational history. Report concrete assumptions, ambiguity, missing evidence and implementation risk. Use severity blocker, major or nit.'


def concept_brief_text(idea, analysis=None):
    idea = str(idea or '').strip()
    if not idea:
        raise ValueError('A bounded feature idea is required')
    title = idea.strip().splitlines()[0][:90]
    analysis = analysis or {}
    return f'''# Concept brief — {title}

## Idea
{idea}

## Problem shape
The user needs a outcome-oriented change, not a collection of loosely related edits. The Elephant phase must preserve context, expose trade-offs and convert vague desire into a reviewable specification.

## Users and use cases
- Primary user: the project owner or maintainer requesting this work.
- Secondary user: future agents/operators who need the decision record after the original conversation is gone.

## Proposed direction
1. Bound the observable outcome and non-goals.
2. Inspect existing architecture before choosing implementation mechanics.
3. Prefer reversible, verifiable increments over speculative rewrites.
4. Preserve an evidence trail that a zero-context reviewer can audit.

## Decision matrix
| Option | Benefit | Cost | Evidence needed | Decision |
| --- | --- | --- | --- | --- |
| Minimal extension of current architecture | Lowest regression risk | May not solve the whole ambition | Existing seams and test coverage | Default |
| New subsystem or workflow | Cleaner separation for a major capability | More integration and migration cost | Proof current seams cannot support it | Consider |
| External service/dependency | Faster initial capability | Operational, privacy and cost coupling | Local/offline alternatives and failure mode | Requires explicit approval |

## Open questions
- What exact user-visible outcome proves this idea succeeded?
- Which existing workflows must remain unchanged?
- What is explicitly out of scope for the first implementation?
- What evidence would make a skeptical reviewer confident?

## Risks and blind spots
- Hidden coupling to existing conversations or undocumented behavior.
- Overfitting the design to the first idea rather than the underlying user need.
- Verification that demonstrates activity rather than outcome.

## Workspace observations
{json.dumps(analysis or {'note': 'No automated workspace analysis supplied'}, indent=2)[:4000]}

## Next step
Run an Elephant draft, then review the draft with zero-context Goldfish lenses before implementation.
'''


def start_brainstorm(workspace, idea, *, analysis=None):
    workspace = Path(workspace)
    stamp = time.strftime('%Y%m%d-%H%M%S')
    slug = _safe_name(str(idea).splitlines()[0] if idea else 'idea')
    folder = root(workspace) / f'{stamp}-{slug}'
    folder.mkdir(parents=True, exist_ok=False)
    brief = concept_brief_text(idea, analysis)
    path = _write(folder / 'concepts_brief.md', brief)
    meta = {'id': folder.name, 'idea': idea, 'created_at': time.time(), 'brief': path, 'status': 'brainstormed', 'workspace': str(workspace)}
    _write(folder / 'egm.json', json.dumps(meta, indent=2))
    return meta | {'text': brief}


def load_project(workspace, project_id):
    folder = root(workspace) / str(project_id or '')
    try:
        folder = folder.resolve()
        folder.relative_to(root(workspace).resolve())
    except Exception as exc:
        raise ValueError('Invalid EGM project id') from exc
    meta_path = folder / 'egm.json'
    if not meta_path.is_file():
        raise KeyError('EGM project not found')
    return json.loads(meta_path.read_text('utf-8')) | {'dir': str(folder), 'workspace': str(workspace)}


def list_projects(workspace):
    base = root(workspace)
    rows = []
    if base.is_dir():
        for folder in sorted(base.iterdir(), reverse=True):
            meta = folder / 'egm.json'
            if meta.is_file():
                try:
                    rows.append(json.loads(meta.read_text('utf-8')) | {'id': folder.name, 'workspace': str(workspace)})
                except Exception:
                    pass
    return rows


def spec_text(project):
    idea = project.get('idea', '')
    title = str(idea).strip().splitlines()[0][:90] or 'Untitled feature'
    return f'''# Design specification — {title}

## Problem
{idea}

The design must solve this problem in a way a future maintainer can understand without the original drafting conversation.

## Goals
- Deliver the bounded user-visible outcome described in the concept brief.
- Preserve existing user data, workflows and unrelated behavior.
- Produce executable verification evidence.
- Keep implementation ownership and integration points explicit.

## Non-goals
- Rewriting unrelated architecture.
- External publication, deployment or account actions unless separately approved.
- Claiming model-generated output is correct without inspection or tests.

## Current-context synthesis
The Elephant phase carries forward the concept brief, project constraints and observed architecture. Implementation should begin by validating those observations against the current repository because repositories drift.

## Design
1. Create a narrow vertical slice behind the existing application boundary.
2. Add a durable data/artifact format before adding presentation polish.
3. Expose controls through the local API and UI with explicit error, empty and loading states.
4. Verify behavior through focused tests and a runtime smoke check.

## Alternatives considered
| Alternative | Why not chosen now |
| --- | --- |
| Implementing everything in one monolithic agent turn | Hides assumptions and prevents zero-context review |
| Delegating design entirely to a model | Removes user control over trade-offs |
| Skipping durable artifacts | Future agents cannot reconstruct decisions |

## Data and artifact plan
- `concepts_brief.md`: agreed direction and unresolved questions.
- `design_draft.md`: reviewable implementation specification.
- `reviews/`: zero-context findings and resolution state.
- `implementation-brief.md`: approved handoff with acceptance checks.

## Verification plan
- Focused unit/module tests for deterministic behavior.
- API-level smoke tests for every new mutation route.
- Runtime evidence for at least one end-to-end happy path.
- Explicit report of untested or externally dependent behavior.

## Rollout and rollback
Roll out locally first. Preserve backups of overwritten instructions or source files. Rollback means restoring those preserved artifacts and rerunning the verification plan.

## Open questions
- Which trade-offs require the user's decision?
- Which model/profile or external service, if any, is allowed to spend credits?
- What acceptance evidence is mandatory before implementation?

## Decision record
The design is not approved until the user or an explicitly authorized operator marks blocking findings resolved.
'''


def decision_matrix(project):
    """Structured weighted design decision matrix for the Elephant phase."""
    criteria = [
        {'name': 'user value', 'weight': 0.30},
        {'name': 'implementation cost', 'weight': 0.20},
        {'name': 'verification strength', 'weight': 0.20},
        {'name': 'reversibility', 'weight': 0.15},
        {'name': 'local/offline control', 'weight': 0.15},
    ]
    alternatives = [
        {'name': 'Narrow vertical slice', 'scores': {'user value': 5, 'implementation cost': 4, 'verification strength': 5, 'reversibility': 5, 'local/offline control': 5},
         'rationale': 'delivers a usable outcome with inspectable evidence before expanding scope'},
        {'name': 'Complete platform first', 'scores': {'user value': 4, 'implementation cost': 1, 'verification strength': 2, 'reversibility': 2, 'local/offline control': 4},
         'rationale': 'broad but delays evidence and hides integration risk'},
        {'name': 'Prototype outside the harness', 'scores': {'user value': 2, 'implementation cost': 4, 'verification strength': 2, 'reversibility': 4, 'local/offline control': 2},
         'rationale': 'quick to discard but weakly integrated and easy to abandon'},
    ]
    for alternative in alternatives:
        total = sum(criterion['weight'] * alternative['scores'][criterion['name']] for criterion in criteria)
        alternative['weighted_score'] = round(total * 20, 1)
    winner = max(alternatives, key=lambda x: x['weighted_score'])
    return {'criteria': criteria, 'alternatives': alternatives, 'winner': winner['name'],
            'note': 'Scores are explicit design heuristics for review, not objective measurements.'}


def decision_matrix_markdown(matrix):
    criteria = matrix['criteria']
    lines = ['| Alternative | ' + ' | '.join(x['name'] for x in criteria) + ' | Weighted | Rationale |',
             '| --- | ' + ' | '.join('---' for _ in criteria) + ' | --- | --- |']
    for alternative in matrix['alternatives']:
        lines.append('| ' + alternative['name'] + ' | ' + ' | '.join(str(alternative['scores'][x['name']]) for x in criteria) + f" | {alternative['weighted_score']} | {alternative['rationale']} |")
    return '\n'.join(lines)


def draft_spec(workspace, project_id):
    project = load_project(workspace, project_id)
    folder = Path(project['dir'])
    matrix = decision_matrix(project)
    text = spec_text(project) + '\n\n## Weighted decision matrix\n\n' + decision_matrix_markdown(matrix) + '\n'
    path = _write(folder / 'design_draft.md', text)
    _write(folder / 'decision-matrix.json', json.dumps(matrix, indent=2))
    project['spec'] = path
    project['decision_matrix'] = 'decision-matrix.json'
    project['status'] = 'drafted'
    _write(folder / 'egm.json', json.dumps({k: v for k, v in project.items() if k != 'dir'}, indent=2))
    return project | {'text': text, 'matrix': matrix}


def _static_findings(document):
    findings = []
    lower = document.lower()
    for section in REQUIRED_SPEC_SECTIONS:
        if re.search(r'^##\s+' + re.escape(section), lower, re.M) is None:
            findings.append({'lens': 'static-structure', 'severity': 'major', 'title': f'Missing {section} section', 'detail': 'The document does not contain a clearly marked section that lets a fresh reviewer evaluate this dimension.', 'status': 'open'})
    vague = re.findall(r'\b(?:appropriate|properly|best practices|etc\.|somehow|as needed)\b', document, re.I)
    if vague:
        findings.append({'lens': 'static-clarity', 'severity': 'nit', 'title': 'Vague implementation language', 'detail': 'Terms such as ' + ', '.join(sorted(set(vague))[:6]) + ' need concrete criteria.', 'status': 'open'})
    if 'test' not in lower and 'verif' not in lower:
        findings.append({'lens': 'static-verification', 'severity': 'blocker', 'title': 'No verification plan', 'detail': 'A zero-context reader cannot tell how implementation success will be proven.', 'status': 'open'})
    return findings


async def _model_lens(cfg, profile, lens, persona, document, evidence=''):
    from .agent import completion
    prompt = {
        'reviewer_lens': lens,
        'document': document[:45000],
        'cited_evidence': evidence[:20000],
        'output_contract': 'Return strict JSON: {"findings":[{"severity":"blocker|major|nit","title":"short","detail":"specific actionable issue","evidence":"quote or location"}],"summary":"one sentence"}. Do not use conversation history; none exists.',
    }
    message, usage = await completion(cfg, profile, [
        {'role': 'system', 'content': persona[:16000]},
        {'role': 'user', 'content': json.dumps(prompt, ensure_ascii=False)}])
    text = str(message.get('content') or '').strip()
    try:
        if text.startswith('```'):
            text = re.sub(r'^```(?:json)?\s*|\s*```$', '', text, flags=re.S).strip()
        parsed = json.loads(text)
        rows = parsed.get('findings') if isinstance(parsed, dict) else []
        if not isinstance(rows, list):
            rows = []
    except Exception:
        rows = [{'severity': 'major', 'title': 'Reviewer returned unstructured output', 'detail': text[:1200], 'evidence': 'model output'}]
    out = []
    for row in rows[:20]:
        out.append({'lens': lens, 'severity': str(row.get('severity') or 'major').lower(), 'title': str(row.get('title') or 'Untitled finding')[:180],
                    'detail': str(row.get('detail') or '')[:3000], 'evidence': str(row.get('evidence') or '')[:1200], 'status': 'open', 'usage': usage})
    return out


async def review_document(workspace, project_id, document_path='', *, cfg=None, profile='', lenses=None, use_model=False):
    project = load_project(workspace, project_id)
    folder = Path(project['dir'])
    doc_path = Path(document_path) if document_path else folder / 'design_draft.md'
    if not doc_path.is_absolute():
        doc_path = Path(workspace) / doc_path
    if not doc_path.is_file():
        raise ValueError('Review document does not exist')
    document = doc_path.read_text('utf-8', errors='replace')
    lenses = list(lenses or REVIEW_LENSES[:5])
    invalid = [x for x in lenses if x not in REVIEW_LENSES]
    if invalid:
        raise ValueError('Unknown review lens: ' + ', '.join(invalid))
    rows = _static_findings(document)
    model_errors = []
    if use_model:
        if cfg is None:
            raise ValueError('A configuration is required for model-backed Goldfish review')
        async def one(lens):
            try:
                return await _model_lens(cfg, profile, lens, _read_persona(workspace, lens), document)
            except Exception as exc:
                model_errors.append({'lens': lens, 'error': str(exc)[:1000]})
                return []
        batches = await asyncio.gather(*(one(lens) for lens in lenses))
        for batch in batches:
            rows.extend(batch)
    review_id = time.strftime('%Y%m%d-%H%M%S') + '-' + uuid.uuid4().hex[:6]
    for index, row in enumerate(rows, 1):
        row['id'] = hashlib.sha256(f'{review_id}:{index}:{row.get("title")}'.encode()).hexdigest()[:12]
        row.setdefault('owner', '')
        row.setdefault('resolution', '')
    severity_order = {'blocker': 0, 'major': 1, 'nit': 2}
    rows.sort(key=lambda x: (severity_order.get(x.get('severity'), 3), x.get('lens', '')))
    report_lines = [f'# Goldfish review — {doc_path.name}', '', f'Review id: `{review_id}`', f'Model-backed: {"yes" if use_model else "no (static/offline)"}', '']
    for row in rows:
        report_lines += [f"## {row['severity'].upper()} · {row['title']}", f"- Lens: `{row['lens']}`", f"- Finding id: `{row['id']}`", '', row.get('detail', ''), '']
    if model_errors:
        report_lines += ['## Reviewer errors', ''] + [f"- `{x['lens']}`: {x['error']}" for x in model_errors]
    review_dir = folder / 'reviews' / review_id
    json_path = _write(review_dir / 'findings.json', json.dumps({'id': review_id, 'document': str(doc_path), 'findings': rows, 'model_errors': model_errors}, ensure_ascii=False, indent=2))
    md_path = _write(review_dir / 'review.md', '\n'.join(report_lines))
    reviews = project.setdefault('reviews', [])
    reviews.append({'id': review_id, 'findings': len(rows), 'json': json_path, 'markdown': md_path, 'created_at': time.time(), 'model': bool(use_model)})
    project['status'] = 'reviewed'
    _write(folder / 'egm.json', json.dumps({k: v for k, v in project.items() if k != 'dir'}, indent=2))
    return {'id': review_id, 'findings': rows, 'count': len(rows), 'json': json_path, 'markdown': md_path, 'model_errors': model_errors}


def findings(workspace, project_id):
    project = load_project(workspace, project_id)
    rows = []
    for review in project.get('reviews', []):
        try:
            data = json.loads(Path(review['json']).read_text('utf-8'))
            for row in data.get('findings', []):
                rows.append(row | {'review_id': review['id']})
        except Exception:
            pass
    return rows


def update_finding(workspace, project_id, finding_id, *, status=None, owner=None, resolution=None):
    project = load_project(workspace, project_id)
    changed = None
    for review in project.get('reviews', []):
        path = Path(review['json'])
        try:
            data = json.loads(path.read_text('utf-8'))
        except Exception:
            continue
        dirty = False
        for row in data.get('findings', []):
            if row.get('id') == finding_id:
                if status is not None:
                    if status not in ('open', 'accepted', 'resolved', 'rejected'):
                        raise ValueError('status must be open, accepted, resolved or rejected')
                    row['status'] = status
                if owner is not None:
                    row['owner'] = str(owner)[:120]
                if resolution is not None:
                    row['resolution'] = str(resolution)[:4000]
                row['updated_at'] = time.time()
                changed = dict(row)
                dirty = True
        if dirty:
            path.write_text(json.dumps(data, ensure_ascii=False, indent=2), 'utf-8')
    if not changed:
        raise KeyError('Finding not found')
    return changed


def implementation_handoff(workspace, project_id):
    project = load_project(workspace, project_id)
    unresolved = [x for x in findings(workspace, project_id) if x.get('status', 'open') in ('open', 'accepted') and x.get('severity') == 'blocker']
    text = ['# Implementation handoff', '', f"Project: `{project_id}`", f"Source idea: {project.get('idea', '')}", '']
    if unresolved:
        text += ['## Approval status', '', f'BLOCKED: {len(unresolved)} blocker finding(s) are still open or accepted without resolution.', '']
    else:
        text += ['## Approval status', '', 'No unresolved blocker is recorded. Confirm user approval before implementation if this design affects external systems or destructive operations.', '']
    text += ['## Implementation checklist', '',
             '- [ ] Re-read the concept brief and design draft in the current repository state.',
             '- [ ] Identify exact files/components owned by the implementation.',
             '- [ ] Write or update the narrowest failing/characterization test first when infrastructure exists.',
             '- [ ] Implement the smallest vertical slice.',
             '- [ ] Run focused verification and then broader project checks.',
             '- [ ] Preserve artifacts and produce a final evidence report.', '',
             '## Acceptance checks', '',
             '- The user-visible outcome in the concept brief works end-to-end locally.',
             '- New/changed behavior has deterministic offline tests where feasible.',
             '- External services are optional or fail with explicit actionable errors.',
             '- Final response separates verified facts from remaining uncertainty.']
    path = _write(Path(project['dir']) / 'implementation-brief.md', '\n'.join(text))
    project['handoff'] = path
    _write(Path(project['dir']) / 'egm.json', json.dumps({k: v for k, v in project.items() if k != 'dir'}, indent=2))
    return {'path': path, 'blocked': bool(unresolved), 'blockers': unresolved, 'text': '\n'.join(text)}


def rea_status():
    from . import decompilation
    ghidra = decompilation.installation()
    return {'connector': 'native-mccode-rea-workbench', 'ghidra': ghidra,
            'apktool': ghidra.get('apk_tool', {}), 'evidence_model': 'receipted observations with confidence, source and limitations'}


def evidence_receipt(kind, source, observation, *, confidence='medium', limitations='', data=None):
    if confidence not in ('low', 'medium', 'high'):
        raise ValueError('confidence must be low, medium or high')
    return {'id': uuid.uuid4().hex[:12], 'kind': str(kind)[:80], 'source': str(source)[:500], 'observation': str(observation)[:4000],
            'confidence': confidence, 'limitations': str(limitations)[:1200], 'data': data or {}, 'created_at': time.time()}


def investigation_plan(question, target=''):
    question = str(question or '').strip()
    if not question:
        raise ValueError('An investigation question is required')
    target_text = str(target or 'the selected binary/application')
    steps = [
        {'phase': 'Scope', 'action': 'Confirm ownership/authorization, exact feature question, version and forbidden actions.', 'output': 'bounded investigation charter'},
        {'phase': 'Static evidence', 'action': f'Inventory {target_text}, imports, strings, resources, symbols and file format without executing unknown code.', 'output': 'evidence receipts'},
        {'phase': 'Decompilation', 'action': 'Run local Ghidra/apktool analysis when the file type is supported; retain logs and exported source paths.', 'output': 'decompiled evidence bundle'},
        {'phase': 'Behavioral inference', 'action': 'Map relevant functions/classes and separate direct observations from inference.', 'output': 'confidence-labeled feature model'},
        {'phase': 'Clean-room handoff', 'action': 'Write implementation requirements from behavior/evidence, not copied protected expression; include regression tests.', 'output': 'implementation brief'}]
    return {'question': question, 'target': target, 'steps': steps, 'receipts': [evidence_receipt('charter', 'planner', 'Investigation bounded before analysis', confidence='high', data={'question': question[:500]})]}


def regression_test_plan(receipts):
    rows = []
    high = [x for x in receipts if x.get('confidence') == 'high']
    medium = [x for x in receipts if x.get('confidence') == 'medium']
    if high:
        rows.append('- Create characterization tests first for high-confidence observable behavior: ' + ', '.join('`' + x.get('id', '') + '`' for x in high[:8]))
    if medium:
        rows.append('- Mark medium-confidence behavior as hypothesis tests until independently reproduced: ' + ', '.join('`' + x.get('id', '') + '`' for x in medium[:8]))
    rows += [
        '- Build fixtures from independently controlled inputs/outputs rather than copied implementation code.',
        '- Include at least one negative/boundary test for each receipt that names a limitation, parser constraint or malformed input.',
        '- Add a golden regression test for the final user-visible behavior in the user\'s own project.',
        '- Record the exact command and exit code used to run these tests in the implementation evidence capsule.',
    ]
    if not receipts:
        rows.insert(0, '- No receipts yet: collect observable evidence before writing behavior assertions.')
    return rows


def reimagine_brief(plan, receipts=None):
    receipts = list(receipts or plan.get('receipts') or [])
    lines = ['# Clean-room reimplementation brief', '', f"Question: {plan.get('question', '')}", '',
             '## Rules', '',
             '- Implement behavior in the user\'s own project from requirements and independently verified observations.',
             '- Do not copy decompiled protected expression verbatim into the new implementation.',
             '- Mark every behavioral claim with confidence and evidence.',
             '- Use regression tests derived from observable inputs/outputs where lawful and authorized.', '',
             '## Evidence receipts', '']
    for receipt in receipts:
        lines.append(f"- `{receipt.get('id')}` **{receipt.get('confidence')}** — {receipt.get('observation')} _(source: {receipt.get('source')}; limits: {receipt.get('limitations') or 'none recorded'})_")
    lines += ['', '## Regression-test plan', ''] + regression_test_plan(receipts)
    lines += ['', '## Implementation plan', '']
    for step in plan.get('steps', []):
        lines.append(f"1. **{step['phase']}** — {step['action']} Expected output: {step['output']}.")
    return '\n'.join(lines)


def rea_root(workspace):
    return Path(workspace) / '.mccode' / 'rea'


def create_investigation(workspace, question, target=''):
    plan = investigation_plan(question, target)
    investigation_id = time.strftime('%Y%m%d-%H%M%S') + '-' + uuid.uuid4().hex[:8]
    brief = reimagine_brief(plan)
    record = {'id': investigation_id, 'question': plan['question'], 'target': target, 'created_at': time.time(), 'workspace': str(workspace),
              'plan': plan, 'brief': brief, 'receipts': plan.get('receipts', []), 'status': 'planned'}
    folder = rea_root(workspace) / investigation_id
    folder.mkdir(parents=True, exist_ok=False)
    (folder / 'investigation.json').write_text(json.dumps(record, ensure_ascii=False, indent=2), 'utf-8')
    (folder / 'clean-room-brief.md').write_text(brief, 'utf-8')
    return record


def list_investigations(workspace):
    base = rea_root(workspace)
    rows = []
    if base.is_dir():
        for folder in sorted(base.iterdir(), reverse=True):
            path = folder / 'investigation.json'
            if path.is_file():
                try:
                    rows.append(json.loads(path.read_text('utf-8')))
                except Exception:
                    pass
    return rows


def get_investigation(workspace, investigation_id):
    if not re.fullmatch(r'[0-9a-f-]{8,80}', str(investigation_id or '')):
        raise ValueError('Invalid investigation id')
    path = rea_root(workspace) / investigation_id / 'investigation.json'
    if not path.is_file():
        raise KeyError('Investigation not found')
    return json.loads(path.read_text('utf-8'))


def add_investigation_receipt(workspace, investigation_id, kind, source, observation, *, confidence='medium', limitations='', data=None):
    record = get_investigation(workspace, investigation_id)
    receipt = evidence_receipt(kind, source, observation, confidence=confidence, limitations=limitations, data=data)
    record.setdefault('receipts', []).append(receipt)
    record['updated_at'] = time.time()
    record['brief'] = reimagine_brief(record['plan'], record['receipts'])
    folder = rea_root(workspace) / investigation_id
    (folder / 'investigation.json').write_text(json.dumps(record, ensure_ascii=False, indent=2), 'utf-8')
    (folder / 'clean-room-brief.md').write_text(record['brief'], 'utf-8')
    return receipt
