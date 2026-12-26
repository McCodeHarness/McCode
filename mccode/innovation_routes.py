"""FastAPI routes for the McCode² innovation surfaces."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request, UploadFile, File, Form

from .store import config, save_config, get_chat

router = APIRouter(prefix='/api/innovations', tags=['innovations'])


def workspace(value=''):
    path = Path(str(value or config().get('workspace') or '')).resolve()
    if not path.is_dir():
        raise HTTPException(400, 'Workspace folder does not exist')
    return path


def request_workspace(request: Request, data=None):
    data = data if isinstance(data, dict) else {}
    return workspace(data.get('workspace') or request.query_params.get('workspace') or '')


async def body(request: Request):
    try:
        value = await request.json()
    except Exception:
        return {}
    if not isinstance(value, dict):
        raise HTTPException(400, 'Request body must be a JSON object')
    return value


def clean_error(exc):
    if isinstance(exc, HTTPException):
        return exc
    return HTTPException(400, str(exc))


def call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except (ValueError, KeyError, TypeError, OSError) as exc:
        raise clean_error(exc)


def public_job(job):
    return {k: v for k, v in dict(job or {}).items() if k != 'task'}


@router.get('/catalog')
async def catalog():
    from .improvements import catalog, grouped, validate
    return {'items': catalog(), 'groups': grouped(), 'validation': validate(), 'count': 100, 'novel_count': 35}


@router.get('/methods')
async def method_catalog():
    from .harness_upgrades import summary, methods
    return {**summary(), 'items': methods()}


@router.get('/methods/{family}')
async def method_family(family: str):
    from .harness_upgrades import methods, summary
    if family not in summary()['families']:
        raise HTTPException(404, 'Unknown method family')
    return {'family': family, 'items': methods(family), 'count': len(methods(family))}


@router.post('/methods/{family}/{action}')
async def method_execute(family: str, action: str, request: Request):
    from . import context_engine, execution_guard, observability, orchestration, verification_lab
    modules = {'context': context_engine, 'execution': execution_guard, 'observability': observability, 'orchestration': orchestration, 'verification': verification_lab}
    module = modules.get(family)
    if module is None:
        raise HTTPException(404, 'Unknown method family')
    a = await body(request)
    a['action'] = action
    cfg = {'workspace': str(request_workspace(request, a)), '_browser_session': str(a.get('chat_id') or '')}
    nested = a.pop('args', None)
    if isinstance(nested, dict):
        a = {**nested, **a}
    return await asyncio.to_thread(call, module.run, cfg, a)


@router.get('/operations')
async def operations_summary(request: Request):
    from . import execution_guard, observability, orchestration
    ws = request_workspace(request)
    cfg = {'workspace': str(ws)}
    return await asyncio.to_thread(lambda: {
        'execution': execution_guard.run(cfg, {'action': 'job_list'}),
        'observability': observability.run(cfg, {'action': 'dashboard_summary'}),
        'orchestration': orchestration.run(cfg, {'action': 'orchestration_state'}),
    })


# Proof capsules ---------------------------------------------------------
@router.get('/capsules')
async def capsule_list(request: Request):
    from .capsules import store_for
    return {'capsules': store_for(request_workspace(request)).list()}


@router.post('/capsules/start')
async def capsule_start(request: Request):
    from .capsules import store_for
    a = await body(request)
    ws = workspace(a.get('workspace'))
    return await asyncio.to_thread(store_for(ws).start, str(a.get('task') or 'Manual capsule'), chat_id=str(a.get('chat_id') or ''), run_id=str(a.get('run_id') or ''), capture=bool(a.get('capture', True)))


@router.get('/capsules/{capsule_id}')
async def capsule_get(capsule_id: str, request: Request):
    from .capsules import store_for
    return call(store_for(request_workspace(request)).get, capsule_id)


@router.post('/capsules/{capsule_id}/event')
async def capsule_event(capsule_id: str, request: Request):
    from .capsules import store_for
    a = await body(request)
    return call(store_for(request_workspace(request, a)).event, capsule_id, str(a.get('kind') or 'note'), a.get('payload'))


@router.post('/capsules/{capsule_id}/check')
async def capsule_check(capsule_id: str, request: Request):
    from .capsules import store_for
    a = await body(request)
    return call(store_for(request_workspace(request, a)).record_check, capsule_id, a)


@router.post('/capsules/{capsule_id}/visual')
async def capsule_visual(capsule_id: str, request: Request, file: UploadFile = File(...), label: str = Form('evidence')):
    from .capsules import store_for
    ws = request_workspace(request)
    incoming = ws / '.mccode' / 'incoming-visuals'
    incoming.mkdir(parents=True, exist_ok=True)
    target = incoming / (capsule_id + '-' + Path(file.filename or 'evidence.png').name)
    target.write_bytes(await file.read())
    return call(store_for(ws).attach_visual, capsule_id, target, label)


@router.post('/capsules/{capsule_id}/finish')
async def capsule_finish(capsule_id: str, request: Request):
    from .capsules import store_for
    a = await body(request)
    return await asyncio.to_thread(store_for(request_workspace(request, a)).finish, capsule_id, result=str(a.get('result') or ''), status=str(a.get('status') or 'completed'), checks=list(a.get('checks') or []))


@router.get('/capsules/{capsule_id}/report')
async def capsule_report(capsule_id: str, request: Request):
    from .capsules import store_for
    store = store_for(request_workspace(request))
    meta = call(store.get, capsule_id)
    path = store._dir(capsule_id) / 'proof-report.md'
    if not path.is_file():
        if meta.get('status') == 'active':
            raise HTTPException(409, 'Finish the capsule before reading its proof report')
        path = call(store.write_report, capsule_id)
    return {'path': str(path), 'markdown': path.read_text('utf-8', errors='replace'), 'trust': meta.get('trust')}


@router.get('/capsules/{capsule_id}/proof-html')
async def capsule_proof_html(capsule_id: str, request: Request):
    from .capsules import store_for
    store = store_for(request_workspace(request))
    meta = call(store.get, capsule_id)
    path = store._dir(capsule_id) / 'proof-report.html'
    if not path.is_file():
        if meta.get('status') == 'active':
            raise HTTPException(409, 'Finish the capsule before opening its visual proof report')
        path = call(store.write_html_report, capsule_id)
    return {'path': str(path), 'bytes': path.stat().st_size, 'html_document': path.read_text('utf-8', errors='replace')}


@router.post('/capsules/{capsule_id}/verify')
async def capsule_verify(capsule_id: str, request: Request):
    from .capsules import store_for
    return call(store_for(request_workspace(request)).verify, capsule_id)


@router.post('/capsules/{capsule_id}/export')
async def capsule_export(capsule_id: str, request: Request):
    from .capsules import store_for
    return call(store_for(request_workspace(request)).export, capsule_id)


@router.post('/capsules/{capsule_id}/rollback')
async def capsule_rollback(capsule_id: str, request: Request):
    from .capsules import store_for
    a = await body(request)
    return call(store_for(request_workspace(request, a)).rollback, capsule_id, dry_run=bool(a.get('dry_run', True)))


# Video and launch studio ---------------------------------------------------
@router.get('/studio/projects')
async def studio_projects(request: Request):
    from .creative_studio import list_projects
    return {'projects': list_projects(request_workspace(request))}


@router.post('/studio/brand-kit')
async def studio_brand_kit(request: Request):
    from .creative_studio import discover_brand_kit
    a = await body(request)
    return call(discover_brand_kit, workspace(a.get('workspace')))


@router.post('/studio/projects')
async def studio_create(request: Request):
    from .creative_studio import create_project
    a = await body(request)
    return call(create_project, workspace(a.get('workspace')), a.get('brief'), kind=a.get('kind', 'promo'), product=a.get('product', ''),
                audience=a.get('audience', ''), style=a.get('style', 'bold'), aspect=a.get('aspect', '9:16'),
                duration=float(a.get('duration') or 15), language=a.get('language', 'en'), assets=list(a.get('assets') or []))


@router.get('/studio/jobs')
async def studio_jobs():
    from .creative_studio import job_status
    return {'jobs': [public_job(x) for x in job_status()]}


@router.get('/studio/jobs/{job_id}')
async def studio_job(job_id: str):
    from .creative_studio import job_status
    return public_job(job_status(job_id))


@router.get('/studio/visual-backends')
async def studio_visual_backends():
    from .creative_studio import probe_visual_backends
    return await probe_visual_backends()


@router.post('/studio/projects/{project_id}/visualize')
async def studio_visualize(project_id: str, request: Request):
    from .creative_studio import generate_scene_visuals
    a = await body(request)
    try:
        return await generate_scene_visuals(config(), workspace(a.get('workspace')), project_id, backend=a.get('backend', 'auto'),
                                            profile=a.get('profile') or None, overwrite=bool(a.get('overwrite')))
    except (ValueError, KeyError, TypeError, OSError) as exc:
        raise clean_error(exc)


@router.post('/studio/projects/{project_id}/render')
async def studio_render(project_id: str, request: Request):
    from .creative_studio import render_job
    a = await body(request)
    try:
        job = await render_job(config(), workspace(a.get('workspace')), project_id, aspects=list(a.get('aspects') or []), voice=bool(a.get('voice')),
                               fps=int(a.get('fps') or 12), max_frames=int(a['max_frames']) if a.get('max_frames') else None)
        return public_job(job)
    except (ValueError, KeyError, TypeError, OSError) as exc:
        raise clean_error(exc)


@router.post('/studio/jobs/{job_id}/{action}')
async def studio_job_control(job_id: str, action: str):
    from .creative_studio import cancel_job, pause_job, resume_job
    if action == 'cancel':
        return public_job(cancel_job(job_id))
    if action == 'pause':
        return public_job(pause_job(job_id))
    if action == 'resume':
        return public_job(resume_job(job_id))
    raise HTTPException(400, 'Use cancel, pause or resume')


# Translation and localization ----------------------------------------------------------
@router.post('/localization/scan')
async def localization_scan(request: Request):
    from .localization import scan_workspace
    a = await body(request)
    return await asyncio.to_thread(scan_workspace, workspace(a.get('workspace')))


@router.post('/localization/translate')
async def localization_translate(request: Request):
    from .localization import translate_items, translate_with_model, write_catalogs
    a = await body(request)
    ws = workspace(a.get('workspace'))
    items = list(a.get('items') or [])
    languages = list(a.get('languages') or [])
    mode = str(a.get('mode') or 'pseudo')
    if mode == 'model':
        scoped = dict(config())
        scoped['workspace'] = str(ws)
        result = await translate_with_model(scoped, a.get('profile') or config().get('default_profile'), items, languages, glossary=a.get('glossary'))
    else:
        result = translate_items(ws, items, languages, glossary=a.get('glossary'), mode='pseudo')
    if a.get('write_catalogs', True):
        result['catalogs'] = write_catalogs(ws, result['translations'])
    return result


@router.post('/localization/apply')
async def localization_apply(request: Request):
    from .localization import apply_localization
    a = await body(request)
    return await asyncio.to_thread(apply_localization, workspace(a.get('workspace')), a.get('scan') or {}, a.get('translations') or {}, rewrite=bool(a.get('rewrite')))


@router.post('/localization/rtl-report')
async def localization_rtl(request: Request):
    from .localization import rtl_layout_report
    a = await body(request)
    return await asyncio.to_thread(rtl_layout_report, workspace(a.get('workspace')))


@router.post('/localization/drift')
async def localization_drift(request: Request):
    from .localization import drift_report
    a = await body(request)
    return await asyncio.to_thread(drift_report, workspace(a.get('workspace')), list(a.get('languages') or []))


@router.post('/localization/store-listings')
async def localization_store(request: Request):
    from .localization import write_store_listings
    a = await body(request)
    return call(write_store_listings, workspace(a.get('workspace')), list(a.get('languages') or []), app_name=a.get('app_name', ''),
                subtitle=a.get('subtitle', ''), description=a.get('description', ''), features=list(a.get('features') or []), mode=a.get('mode', 'pseudo'))


# Agent instructions ---------------------------------------------------------
@router.get('/agent-os/presets')
async def agent_os_presets():
    from .agent_docs import PERSONAS, SCENARIO_LIBRARY
    return {'personas': PERSONAS, 'scenarios': SCENARIO_LIBRARY}


@router.post('/agent-os/analyze')
async def agent_os_analyze(request: Request):
    from .agent_docs import analyze_workspace
    a = await body(request)
    return analyze_workspace(workspace(a.get('workspace')))


@router.post('/agent-os/build')
async def agent_os_build(request: Request):
    from .agent_docs import build_system
    a = await body(request)
    return call(build_system, workspace(a.get('workspace')), personas=list(a.get('personas') or ['maintainer']), scenarios=list(a.get('scenarios') or []) or None,
                extra_rules=list(a.get('extra_rules') or []), budget_chars=int(a.get('budget_chars') or 7000), write=bool(a.get('write')))


@router.post('/agent-os/lint')
async def agent_os_lint(request: Request):
    from .agent_docs import lint_markdown
    a = await body(request)
    return lint_markdown(str(a.get('text') or ''), workspace(a.get('workspace')))


@router.post('/agent-os/evals')
async def agent_os_evals(request: Request):
    from .agent_docs import behavioral_evals
    a = await body(request)
    return behavioral_evals(str(a.get('text') or ''), int(a.get('limit') or 12))


@router.post('/agent-os/compile')
async def agent_os_compile(request: Request):
    from .agent_docs import compile_cross_harness
    a = await body(request)
    return compile_cross_harness(workspace(a.get('workspace')), str(a.get('text') or ''), write=bool(a.get('write')))


@router.post('/agent-os/audit')
async def agent_os_audit(request: Request):
    from .agent_docs import freshness_audit
    a = await body(request)
    return freshness_audit(workspace(a.get('workspace')))


@router.get('/agent-os/telemetry')
async def agent_os_telemetry():
    from .agent_docs import telemetry
    return telemetry(workspace())


# EGM and REA ---------------------------------------------------------------
@router.get('/egm/projects')
async def egm_projects(request: Request):
    from .egm_rea import list_projects
    ws = request_workspace(request)
    rows = list_projects(ws)
    for row in rows:
        row['workspace'] = str(ws)
    return {'projects': rows}


@router.post('/egm/brainstorm')
async def egm_brainstorm(request: Request):
    from .egm_rea import start_brainstorm
    from .agent_docs import analyze_workspace
    a = await body(request)
    ws = workspace(a.get('workspace'))
    return call(start_brainstorm, ws, a.get('idea'), analysis=analyze_workspace(ws))


@router.post('/egm/{project_id}/draft')
async def egm_draft(project_id: str, request: Request):
    from .egm_rea import draft_spec
    a = await body(request)
    return call(draft_spec, request_workspace(request, a), project_id)


@router.post('/egm/{project_id}/review')
async def egm_review(project_id: str, request: Request):
    from .egm_rea import review_document
    a = await body(request)
    try:
        return await review_document(workspace(a.get('workspace')), project_id, a.get('document_path', ''), cfg=config(),
                                     profile=a.get('profile') or config().get('default_profile'), lenses=list(a.get('lenses') or []),
                                     use_model=bool(a.get('use_model')))
    except (ValueError, KeyError, TypeError, OSError) as exc:
        raise clean_error(exc)


@router.get('/egm/{project_id}/findings')
async def egm_findings(project_id: str, request: Request):
    from .egm_rea import findings
    return {'findings': call(findings, request_workspace(request), project_id)}


@router.post('/egm/{project_id}/findings/{finding_id}')
async def egm_update_finding(project_id: str, finding_id: str, request: Request):
    from .egm_rea import update_finding
    a = await body(request)
    return call(update_finding, request_workspace(request, a), project_id, finding_id, status=a.get('status'), owner=a.get('owner'), resolution=a.get('resolution'))


@router.post('/egm/{project_id}/handoff')
async def egm_handoff(project_id: str, request: Request):
    from .egm_rea import implementation_handoff
    a = await body(request)
    return call(implementation_handoff, request_workspace(request, a), project_id)


@router.get('/rea/status')
async def rea_status_route():
    from .egm_rea import rea_status
    return rea_status()


@router.post('/rea/plan')
async def rea_plan(request: Request):
    from .egm_rea import create_investigation
    a = await body(request)
    return call(create_investigation, workspace(a.get('workspace')), a.get('question'), a.get('target', ''))


@router.get('/rea/investigations')
async def rea_investigations(request: Request):
    from .egm_rea import list_investigations
    return {'investigations': list_investigations(request_workspace(request))}


@router.get('/rea/investigations/{investigation_id}')
async def rea_investigation(investigation_id: str, request: Request):
    from .egm_rea import get_investigation
    return call(get_investigation, request_workspace(request), investigation_id)


@router.post('/rea/investigations/{investigation_id}/brief')
async def rea_regenerate_brief(investigation_id: str, request: Request):
    from .egm_rea import get_investigation, reimagine_brief, rea_root
    record = call(get_investigation, request_workspace(request), investigation_id)
    record['brief'] = reimagine_brief(record.get('plan') or {}, record.get('receipts') or [])
    folder = rea_root(request_workspace(request)) / investigation_id
    (folder / 'investigation.json').write_text(json.dumps(record, ensure_ascii=False, indent=2), 'utf-8')
    (folder / 'clean-room-brief.md').write_text(record['brief'], 'utf-8')
    return {'brief': record['brief'], 'path': str(folder / 'clean-room-brief.md'), 'receipts': len(record.get('receipts') or [])}


@router.post('/rea/investigations/{investigation_id}/receipts')
async def rea_add_receipt(investigation_id: str, request: Request):
    from .egm_rea import add_investigation_receipt
    a = await body(request)
    return call(add_investigation_receipt, request_workspace(request, a), investigation_id, a.get('kind', 'observation'), a.get('source', 'operator'), a.get('observation'),
                confidence=a.get('confidence', 'medium'), limitations=a.get('limitations', ''), data=a.get('data'))


# Color and design ------------------------------------------------------
@router.post('/color/convert')
async def color_convert(request: Request):
    from .colorlab import convert
    return call(convert, (await body(request)).get('color'))


@router.post('/color/contrast')
async def color_contrast(request: Request):
    from .colorlab import contrast
    a = await body(request)
    return call(contrast, a.get('foreground'), a.get('background'))


@router.post('/color/scale')
async def color_scale(request: Request):
    from .colorlab import scale, gradient
    a = await body(request)
    return {'scale': call(scale, a.get('color'), int(a.get('steps') or 9)), 'gradient': call(gradient, a.get('color'), int(a.get('steps') or 7), a.get('target', '#000000'))}


@router.post('/color/palette')
async def color_palette(file: UploadFile = File(...), count: int = Form(6)):
    from .colorlab import extract_palette
    ws = workspace()
    incoming = ws / '.mccode' / 'color-uploads'
    incoming.mkdir(parents=True, exist_ok=True)
    target = incoming / Path(file.filename or 'image.png').name
    target.write_bytes(await file.read())
    return call(extract_palette, target, count)


@router.post('/color/tokens')
async def color_tokens(request: Request):
    from .colorlab import export_tokens
    a = await body(request)
    return {'text': call(export_tokens, list(a.get('colors') or []), a.get('format', 'css'), a.get('prefix', 'mc'))}


@router.post('/color/theme-simulation')
async def color_theme_simulation(request: Request):
    from .colorlab import simulate_theme
    a = await body(request)
    return call(simulate_theme, list(a.get('colors') or []), workspace(a.get('workspace')), name=a.get('name', 'theme'))


@router.post('/color/drift')
async def color_drift(request: Request):
    from .colorlab import scan_css_drift
    a = await body(request)
    return await asyncio.to_thread(scan_css_drift, workspace(a.get('workspace')), int(a.get('threshold') or 18))


@router.get('/color/history')
async def color_history_route(request: Request):
    from .colorlab import color_history
    return {'history': color_history(request_workspace(request))}


@router.post('/color/remember')
async def color_remember(request: Request):
    from .colorlab import remember_color
    a = await body(request)
    return {'history': call(remember_color, workspace(a.get('workspace')), a.get('color'), a.get('source', 'manual'))}


@router.post('/color/desktop-pixel')
async def color_desktop_pixel(request: Request):
    from .colorlab import grab_pixel, remember_color
    a = await body(request)
    result = call(grab_pixel, a.get('x'), a.get('y'))
    remember_color(workspace(a.get('workspace')), result['hex'], 'desktop-pixel')
    return result


@router.post('/color/cursor-pixel')
async def color_cursor_pixel(request: Request):
    from .colorlab import grab_cursor_pixel, remember_color
    a = await body(request)
    result = await asyncio.to_thread(grab_cursor_pixel)
    remember_color(workspace(a.get('workspace')), result['hex'], 'cursor-eyedropper')
    return result


@router.post('/color/magnifier')
async def color_magnifier(request: Request):
    from .colorlab import magnifier_payload
    a = await body(request)
    if a.get('cursor'):
        from .colorlab import cursor_position
        x, y = await asyncio.to_thread(cursor_position)
    else:
        x, y = a.get('x'), a.get('y')
    return await asyncio.to_thread(magnifier_payload, x, y, int(a.get('radius') or 12), int(a.get('scale') or 10))


# Project history and code intelligence ----------------------------------------
@router.get('/insights/timeline')
async def insights_timeline(request: Request):
    from .insights import semantic_timeline
    return call(semantic_timeline, request_workspace(request))


@router.post('/insights/autopsy')
async def insights_autopsy(request: Request):
    from .insights import change_autopsy
    a = await body(request)
    return await asyncio.to_thread(change_autopsy, workspace(a.get('workspace')), a.get('question'), limit=int(a.get('limit') or 30))


@router.post('/insights/bisect')
async def insights_bisect(request: Request):
    from .insights import bisect_checkpoints
    a = await body(request)
    versions = []
    for value in list(a.get('versions') or []):
        try:
            versions.append(int(value))
        except (TypeError, ValueError):
            pass
    return await asyncio.to_thread(bisect_checkpoints, workspace(a.get('workspace')), a.get('command'), versions=versions, timeout=int(a.get('timeout') or 60))


@router.get('/insights/heatmap')
async def insights_heatmap(request: Request):
    from .insights import provenance_heatmap
    return await asyncio.to_thread(provenance_heatmap, request_workspace(request))


@router.get('/insights/risk')
async def insights_risk(request: Request):
    from .insights import risk_radar
    return await asyncio.to_thread(risk_radar, request_workspace(request))


@router.get('/insights/architecture')
async def insights_architecture(request: Request):
    from .insights import architecture_graph
    return await asyncio.to_thread(architecture_graph, request_workspace(request))


@router.get('/insights/dead-code')
async def insights_dead_code(request: Request):
    from .insights import dead_code_report
    return await asyncio.to_thread(dead_code_report, request_workspace(request))


@router.get('/insights/dependencies')
async def insights_dependencies(request: Request):
    from .insights import dependency_scan
    return dependency_scan(request_workspace(request))


@router.post('/insights/impact')
async def insights_impact(request: Request):
    from .insights import refactor_impact
    a = await body(request)
    return await asyncio.to_thread(refactor_impact, workspace(a.get('workspace')), a.get('symbol'))


@router.get('/insights/test-gaps')
async def insights_test_gaps(request: Request):
    from .insights import test_gap_report
    return await asyncio.to_thread(test_gap_report, request_workspace(request))


# Intent and collaboration ------------------------------------------------------
@router.post('/collaboration/crystallize')
async def collaboration_crystallize(request: Request):
    from .collaboration import crystallize_prompt
    a = await body(request)
    return call(crystallize_prompt, a.get('prompt'), workspace_context=str(workspace(a.get('workspace'))))


@router.get('/collaboration/assumptions')
async def collaboration_assumptions(request: Request):
    from .collaboration import assumption_ledger
    return assumption_ledger(request_workspace(request))


@router.post('/collaboration/assumptions')
async def collaboration_add_assumption(request: Request):
    from .collaboration import add_assumption
    a = await body(request)
    return call(add_assumption, workspace(a.get('workspace')), a.get('text'), blast_radius=a.get('blast_radius', 'medium'), source=a.get('source', 'user'), test=a.get('test', ''), question=a.get('question', ''))


@router.post('/collaboration/assumptions/{assumption_id}')
async def collaboration_update_assumption(assumption_id: str, request: Request):
    from .collaboration import update_assumption
    a = await body(request)
    return call(update_assumption, workspace(a.get('workspace')), assumption_id, status=a.get('status'), evidence=a.get('evidence', ''))


@router.get('/collaboration/taste')
async def collaboration_taste(request: Request):
    from .collaboration import taste_memory
    return taste_memory(request_workspace(request))


@router.post('/collaboration/taste')
async def collaboration_learn_taste(request: Request):
    from .collaboration import learn_taste
    a = await body(request)
    return call(learn_taste, workspace(a.get('workspace')), a.get('domain'), positive=a.get('positive', ''), negative=a.get('negative', ''), principle=a.get('principle', ''), source=a.get('source', 'explicit'))


@router.post('/collaboration/taste/recommend')
async def collaboration_taste_recommend(request: Request):
    from .collaboration import taste_recommendations
    a = await body(request)
    return taste_recommendations(workspace(a.get('workspace')), a.get('context', ''))


@router.post('/collaboration/plan-diff')
async def collaboration_plan_diff(request: Request):
    from .collaboration import diff_plans
    a = await body(request)
    return diff_plans(a.get('old', ''), a.get('new', ''))


@router.post('/collaboration/plan-approval')
async def collaboration_record_plan(request: Request):
    from .collaboration import record_plan_diff
    a = await body(request)
    return call(record_plan_diff, request_workspace(request, a), a.get('old', ''), a.get('new', ''), title=a.get('title', 'plan revision'))


@router.get('/collaboration/plan-approvals')
async def collaboration_plan_approvals(request: Request):
    from .collaboration import plan_approvals
    return plan_approvals(request_workspace(request))


@router.post('/collaboration/plan-approvals/{approval_id}')
async def collaboration_decide_plan(approval_id: str, request: Request):
    from .collaboration import decide_plan_diff
    a = await body(request)
    return call(decide_plan_diff, request_workspace(request, a), approval_id, a.get('decision'), comment=a.get('comment', ''))


@router.post('/collaboration/arena')
async def collaboration_arena(request: Request):
    from .collaboration import model_vote_arena
    a = await body(request)
    try:
        return await model_vote_arena(config(), str(a.get('prompt') or ''), list(a.get('profiles') or []), max_tokens=int(a.get('max_tokens') or 1800))
    except (ValueError, KeyError, TypeError) as exc:
        raise clean_error(exc)


@router.post('/collaboration/capture')
async def collaboration_capture(request: Request):
    from .collaboration import capture_task, sketch_summary
    a = await body(request)
    row = capture_task(workspace(a.get('workspace')), text=a.get('text', ''), image_path=a.get('image_path', ''), audio_transcript=a.get('audio_transcript', ''), source=a.get('source', 'manual'))
    if a.get('image_path'):
        row['image_summary'] = sketch_summary(a['image_path'])
    return row


@router.post('/collaboration/capture-sketch')
async def collaboration_capture_sketch(request: Request, file: UploadFile = File(...), text: str = Form(''), source: str = Form('sketch')):
    from .collaboration import capture_task, sketch_summary
    ws = request_workspace(request)
    incoming = ws / '.mccode' / 'collaboration' / 'incoming'
    incoming.mkdir(parents=True, exist_ok=True)
    safe = ''.join(c if c.isalnum() or c in '.-_ ' else '-' for c in (file.filename or 'sketch.png'))[:160]
    if Path(safe).suffix.lower() not in {'.png', '.jpg', '.jpeg', '.webp', '.gif', '.bmp'}:
        raise HTTPException(400, 'Sketch capture requires a PNG, JPEG, WebP, GIF or BMP image')
    payload = await file.read()
    target = incoming / safe
    target.write_bytes(payload)
    try:
        from PIL import Image
        with Image.open(target) as image:
            image.verify()
    except Exception:
        try:
            target.unlink()
        except OSError:
            pass
        raise HTTPException(400, 'Uploaded sketch is not a readable image')
    row = capture_task(ws, text=text, image_path=str(target), source=source)
    row['image_summary'] = sketch_summary(target)
    return row


@router.post('/collaboration/transcribe-local')
async def collaboration_transcribe_local(request: Request, audio: UploadFile = File(...), language: str = Form('')):
    """Transcribe a voice note through the local VoiceStudio backend without a paid transcription API."""
    from . import voicestudio
    ws = request_workspace(request)
    incoming = ws / '.mccode' / 'collaboration' / 'incoming'
    incoming.mkdir(parents=True, exist_ok=True)
    safe = ''.join(c if c.isalnum() or c in '.-_ ' else '-' for c in (audio.filename or 'voice.wav'))[:160]
    if Path(safe).suffix.lower() not in {'.wav', '.mp3', '.m4a', '.ogg', '.opus', '.flac', '.aac', '.webm'}:
        raise HTTPException(400, 'Voice transcription requires a WAV, MP3, M4A, OGG/Opus, FLAC, AAC or WebM audio file')
    payload = await audio.read()
    if not payload:
        raise HTTPException(400, 'Audio file is empty')
    if len(payload) > 64 * 1024 * 1024:
        raise HTTPException(400, 'Voice notes are limited to 64 MB for the local transcription queue')
    target = incoming / safe
    target.write_bytes(payload)
    args = {'action': 'transcribe', 'file': str(target), 'response_format': 'json'}
    if language.strip():
        args['language'] = language.strip()[:32]
    result = await voicestudio.run(config() | {'workspace': str(ws)}, args)
    if result.get('error'):
        raise HTTPException(502, result['error'])
    text = result.get('text') or ''
    if isinstance(result.get('segments'), list) and not text:
        text = ' '.join(str(x.get('text', '')) for x in result['segments'] if isinstance(x, dict)).strip()
    return {'text': text, 'file': str(target), 'backend': 'local-voicestudio', 'raw_keys': sorted(result.keys())}


@router.post('/collaboration/captures/{capture_id}/vision')
async def collaboration_capture_vision(capture_id: str, request: Request):
    from .collaboration import analyze_capture_sketch_with_vision
    a = await body(request)
    try:
        return await analyze_capture_sketch_with_vision(config(), workspace(a.get('workspace')), capture_id, profile=a.get('profile') or None)
    except (ValueError, KeyError, TypeError, OSError, RuntimeError) as exc:
        raise clean_error(exc)


@router.get('/collaboration/delegation')
async def collaboration_delegation():
    from .collaboration import delegation_board
    return delegation_board(workspace())


@router.post('/collaboration/calibrate')
async def collaboration_calibrate(request: Request):
    from .collaboration import calibrate_response
    a = await body(request)
    return calibrate_response(a.get('text', ''), list(a.get('evidence_events') or []))


@router.get('/collaboration/boundaries')
async def collaboration_boundaries():
    from .collaboration import boundaries_from_config
    return boundaries_from_config(config())


@router.post('/collaboration/boundaries')
async def collaboration_set_boundaries(request: Request):
    from .collaboration import normalize_boundaries
    a = await body(request)
    cfg = config()
    cfg['autopilot_boundaries'] = normalize_boundaries(a)
    save_config(cfg)
    return cfg['autopilot_boundaries']


@router.get('/collaboration/offline-queue')
async def collaboration_offline_queue(request: Request):
    from .collaboration import offline_queue
    return offline_queue(request_workspace(request))


@router.post('/collaboration/offline-queue')
async def collaboration_queue_offline(request: Request):
    from .collaboration import queue_offline_prompt
    a = await body(request)
    row = call(queue_offline_prompt, workspace(a.get('workspace')), a.get('prompt'), chat_id=a.get('chat_id', ''), profile=a.get('profile', ''), activate_when=a.get('activate_when', 'manual'))
    if a.get('auto_launch'):
        from .collaboration import set_offline_auto_launch
        row = call(set_offline_auto_launch, workspace(a.get('workspace')), row.get('id'), True)
    return row


@router.post('/collaboration/offline-queue/activate-due')
async def collaboration_activate_due(request: Request):
    from .collaboration import activate_due_offline
    a = await body(request)
    try:
        return await activate_due_offline(config(), force=bool(a.get('force')), launch=True)
    except (ValueError, KeyError, TypeError) as exc:
        raise clean_error(exc)


@router.post('/collaboration/offline-queue/{item_id}/activate')
async def collaboration_activate_offline(item_id: str, request: Request):
    from .collaboration import launch_offline_item
    a = await body(request)
    try:
        return await launch_offline_item(config(), request_workspace(request, a), item_id)
    except (ValueError, KeyError, TypeError) as exc:
        raise clean_error(exc)


# Harness improvement gym ---------------------------------------------------
@router.get('/evolution/benchmarks')
async def evolution_benchmarks():
    from .evolution import BENCHMARKS, OPERATORS
    return {'benchmarks': BENCHMARKS, 'operators': OPERATORS}


@router.post('/evolution/base')
async def evolution_base():
    from .evolution import base_genome
    return await asyncio.to_thread(base_genome)


@router.post('/evolution/mutate')
async def evolution_mutate(request: Request):
    from .evolution import mutate
    a = await body(request)
    return call(mutate, a.get('genome'), a.get('operator'), component=a.get('component', 'tool_guidance.md'), seed_text=a.get('seed_text', ''), budget=int(a.get('budget') or 6000))


@router.post('/evolution/validate')
async def evolution_validate(request: Request):
    from .evolution import validate_genome, hash_genome
    a = await body(request)
    return {'errors': validate_genome(a.get('genome')), 'sha256': hash_genome(a.get('genome') or {})}


@router.post('/evolution/evaluate-static')
async def evolution_eval_static(request: Request):
    from .evolution import evaluate_static, record_lineage
    a = await body(request)
    result = evaluate_static(a.get('genome'), a.get('benchmarks'))
    if a.get('record', True):
        record_lineage(workspace(a.get('workspace')), a.get('genome') or {}, result)
    return result


@router.post('/evolution/evaluate-trials')
async def evolution_eval_trials(request: Request):
    from .evolution import evaluate_trials, record_lineage
    a = await body(request)
    try:
        result = await evaluate_trials(config(), a.get('genome'), a.get('benchmarks'), solver_profile=a.get('profile'), concurrency=int(a.get('concurrency') or 1))
    except (ValueError, KeyError, TypeError) as exc:
        raise clean_error(exc)
    if a.get('record', True):
        record_lineage(workspace(a.get('workspace')), a.get('genome') or {}, result)
    return result


@router.get('/evolution/lineage')
async def evolution_lineage(request: Request):
    from .evolution import lineage
    return {'records': lineage(request_workspace(request))}


@router.get('/evolution/landscape')
async def evolution_landscape(request: Request):
    from .evolution import landscape
    return landscape(request_workspace(request))


@router.post('/evolution/transfer')
async def evolution_transfer(request: Request):
    from .evolution import transfer_evaluation, lineage
    a = await body(request)
    evaluations = a.get('evaluations')
    if not evaluations:
        evaluations = []
        for record in lineage(request_workspace(request, a)):
            evaluation = dict(record.get('evaluation') or {})
            evaluation.setdefault('genome', (record.get('genome') or {}).get('id'))
            if evaluation.get('results'):
                evaluations.append(evaluation)
    return transfer_evaluation(evaluations)


@router.post('/evolution/promotion-check')
async def evolution_promotion_check(request: Request):
    from .evolution import promotion_decision
    a = await body(request)
    return promotion_decision(a.get('challenger') or {}, a.get('champion'), regression_margin=float(a.get('regression_margin') or 5))


@router.post('/evolution/promote')
async def evolution_promote(request: Request):
    from .evolution import promote_config, record_lineage, promotion_decision, lineage
    a = await body(request)
    evaluation = a.get('evaluation')
    explicit_force = bool(a.get('force')) and bool(str(a.get('force_reason') or '').strip())
    if not evaluation and not explicit_force:
        raise HTTPException(409, {'detail': 'Promotion requires a real trial evaluation or an explicit force reason', 'decision': {'allowed': False, 'reasons': ['missing evaluation evidence']}})
    decision = None
    if evaluation:
        champion = a.get('champion')
        if not champion:
            promoted_rows = [row for row in lineage(request_workspace(request, a)) if row.get('promoted') and (row.get('evaluation') or {}).get('results')]
            if promoted_rows:
                champion = promoted_rows[-1].get('evaluation')
        decision = promotion_decision(evaluation, champion, regression_margin=float(a.get('regression_margin') or 5))
        if not decision.get('allowed') and not explicit_force:
            raise HTTPException(409, {'detail': 'Promotion blocked by regression guardrails', 'decision': decision})
    cfg = config()
    try:
        updated = promote_config(cfg, a.get('genome'))
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    save_config(updated)
    if evaluation:
        evaluation = dict(evaluation)
        if a.get('force'):
            evaluation['forced_promotion_reason'] = str(a.get('force_reason'))[:500]
        record_lineage(workspace(a.get('workspace')), a.get('genome') or {}, evaluation, promoted=True)
    return {'promoted': True, 'genome_id': (a.get('genome') or {}).get('id'), 'decision': decision,
            'forced': bool(a.get('force')), 'rollback': 'previous_genome is preserved in harness2 config'}


@router.post('/evolution/rollback')
async def evolution_rollback():
    from .evolution import rollback_config
    try:
        updated = rollback_config(config())
    except ValueError as exc:
        raise HTTPException(409, str(exc))
    save_config(updated)
    return {'rolled_back': True, 'active_genome': (updated.get('harness2') or {}).get('active_genome')}


@router.post('/evolution/schedule')
async def evolution_schedule(request: Request):
    from .evolution import schedule_experiment
    a = await body(request)
    try:
        return await schedule_experiment(workspace(a.get('workspace')), a.get('schedule') or {})
    except (ValueError, KeyError, TypeError) as exc:
        raise clean_error(exc)


# Health and release operations --------------------------------------------------
@router.get('/core/usage')
async def core_usage():
    from .core_powerups import usage_meter
    return usage_meter(config())


@router.get('/core/context/{chat_id}')
async def core_context(chat_id: str):
    from .core_powerups import context_heatmap
    chat = get_chat(chat_id)
    if not chat:
        raise HTTPException(404, 'Chat not found')
    return context_heatmap(chat)


@router.get('/core/bookmarks')
async def core_bookmarks(query: str = '', chat_id: str = ''):
    from .core_powerups import search_bookmarks
    return {'bookmarks': search_bookmarks(query, chat_id)}


@router.post('/core/bookmarks')
async def core_add_bookmark(request: Request):
    from .core_powerups import add_bookmark
    a = await body(request)
    return call(add_bookmark, a.get('chat_id'), a.get('text'), kind=a.get('kind', 'decision'), artifact=a.get('artifact', ''), message_index=a.get('message_index'))


@router.get('/core/memory-cards')
async def core_memory_cards():
    from .core_powerups import memory_cards
    return memory_cards()


@router.post('/core/memory-cards')
async def core_save_memory_card(request: Request):
    from .core_powerups import save_memory_card
    a = await body(request)
    value = a.get('value', a.get('text'))
    key = a.get('key') or ('card-' + __import__('hashlib').sha256(str(value).encode('utf-8')).hexdigest()[:10])
    return save_memory_card(key, value)


@router.post('/core/runbook')
async def core_runbook(request: Request):
    from .core_powerups import generate_runbook
    a = await body(request)
    return generate_runbook(workspace(a.get('workspace')), write=bool(a.get('write', True)))


@router.get('/core/resilience')
async def core_resilience():
    from .core_powerups import resilience_center
    from . import server
    return resilience_center(config(), server.RUNS)


@router.get('/core/health')
async def core_health(request: Request):
    from .core_powerups import workspace_health
    return await asyncio.to_thread(workspace_health, request_workspace(request))


@router.post('/core/package-release')
async def core_package_release(request: Request):
    from .core_powerups import package_release
    a = await body(request)
    return await asyncio.to_thread(package_release, workspace(a.get('workspace')), version=a.get('version', ''), notes=a.get('notes', ''), include_capsules=bool(a.get('include_capsules', True)))


@router.post('/core/generate-skill')
async def core_generate_skill(request: Request):
    from .core_powerups import generate_skill
    a = await body(request)
    return call(generate_skill, workspace(a.get('workspace')), a.get('name'), a.get('description', ''), a.get('workflow', ''), trigger=a.get('trigger', ''))
