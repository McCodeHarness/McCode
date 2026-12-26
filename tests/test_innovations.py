"""Focused offline tests for the McCode² innovation modules."""
import json
from pathlib import Path

import pytest

from mccode import capsules, colorlab, localization, agent_docs, collaboration, evolution, creative_studio, insights, egm_rea, improvements, core_powerups


def test_capsule_chain_export_and_rollback_plan(tmp_path):
    (tmp_path / 'app.txt').write_text('before', 'utf-8')
    store = capsules.store_for(tmp_path)
    cap = store.start('test work', capture=True)
    (tmp_path / 'app.txt').write_text('after', 'utf-8')
    store.capture_pre_edit(cap['id'], tmp_path / 'app.txt')  # captures current bytes when called after the fact in this unit test
    store.record_check(cap['id'], {'tool': 'terminal', 'command': 'echo ok', 'exit_code': 0, 'output': 'ok'})
    finished = store.finish(cap['id'], result='done')
    assert finished['chain_valid'] is True
    assert finished['trust']['score'] > 40
    verification = store.verify(cap['id'])
    assert verification['valid'] and verification['entries'] >= 3
    html_report = tmp_path / '.mccode' / 'capsules' / cap['id'] / 'proof-report.html'
    assert html_report.is_file() and 'Evidence ledger timeline' in html_report.read_text('utf-8')
    exported = store.export(cap['id'])
    assert Path(exported['path']).stat().st_size > 500
    assert exported['sha256'] and Path(exported['manifest']).is_file()
    manifest = json.loads(Path(exported['manifest']).read_text('utf-8'))
    assert manifest['sha256'] == exported['sha256'] and manifest['chain_tip'] == exported['chain_tip']
    plan = store.rollback(cap['id'], dry_run=True)
    assert plan['dry_run'] is True and 'actions' in plan


def test_capsule_tamper_detection(tmp_path):
    store = capsules.store_for(tmp_path)
    cap = store.start('tamper test', capture=False)
    ledger = tmp_path / '.mccode' / 'capsules' / cap['id'] / 'ledger.jsonl'
    lines = ledger.read_text('utf-8').splitlines()
    row = json.loads(lines[0])
    row['payload']['task'] = 'changed later'
    lines[0] = json.dumps(row)
    ledger.write_text('\n'.join(lines) + '\n', 'utf-8')
    assert store.verify(cap['id'])['valid'] is False


def test_localization_scan_translate_memory_and_rewrite(tmp_path, monkeypatch):
    monkeypatch.setenv('MCCODE_TRANSLATION_MEMORY', str(tmp_path / 'global-translation-memory.json'))
    source = tmp_path / 'app.js'
    source.write_text('const label = "Hello world";\nconsole.log(label);\n', 'utf-8')
    scan = localization.scan_workspace(tmp_path)
    assert scan['count'] == 1
    item = scan['items'][0]
    result = localization.translate_items(tmp_path, [item], ['es', 'ar'])
    assert result['translations']['es'][item['key']].startswith('⟦es⟧')
    assert (tmp_path / '.mccode' / 'i18n' / 'translation-memory.json').is_file()
    report = localization.apply_localization(tmp_path, scan, result['translations'], rewrite=True)
    assert report['rewrites'] and 't(' in source.read_text('utf-8')
    assert (tmp_path / '.mccode' / 'i18n' / 'backups' / 'app.js').is_file()


def test_color_conversion_palette_theme_and_drift(tmp_path):
    converted = colorlab.convert('#8b5cf6')
    assert converted['rgb'] == {'r': 139, 'g': 92, 'b': 246, 'a': 255}
    assert colorlab.contrast('#fff', '#000')['ratio'] == 21.0
    css = tmp_path / 'style.css'
    css.write_text('a{color:#8b5cf6}b{color:#8a5df7;background:#fff}', 'utf-8')
    drift = colorlab.scan_css_drift(tmp_path, threshold=18)
    assert drift['uses'] >= 3
    theme = colorlab.simulate_theme(['#8b5cf6', '#22d3ee'], tmp_path)
    assert Path(theme['preview_path']).is_file()
    assert theme['contrast']['dark']


def test_agent_docs_progressive_system_and_lint(tmp_path):
    built = agent_docs.build_system(tmp_path, personas=['maintainer'], scenarios=['debugging'], write=True)
    root = built['documents']['AGENTS.md']
    assert '.mccode/agent-docs/debugging.md' in root
    assert (tmp_path / '.mccode' / 'agent-docs' / 'debugging.md').is_file()
    assert built['budget']['estimated_tokens'] < 2200
    lint = agent_docs.lint_markdown(root, tmp_path)
    assert lint['score'] > 70
    evals = agent_docs.behavioral_evals(root)
    assert evals['count'] > 0


def test_evolution_genome_validation_mutation_and_static_score():
    genome = evolution.base_genome()
    assert evolution.validate_genome(genome) == []
    child = evolution.mutate(genome, 'add-verification')
    assert 'Verification contract' in child['overlays']['tool_guidance.md']
    assert child['parents'] == [genome['id']]
    assert evolution.validate_genome({'overlays': {'evil.txt': 'x'}})
    scored = evolution.evaluate_static(child)
    assert 0 <= scored['mean_fitness'] <= 100
    assert scored['results']
    assert 'context' in scored['results'][0]['components']


def test_evolution_promotion_rollback_and_duplicate_landscape_points(tmp_path):
    challenger = {'mode': 'trial', 'mean_fitness': 80, 'results': [{'benchmark': 'one', 'fitness': 80, 'components': {'safety': 90}}]}
    champion = {'mode': 'trial', 'mean_fitness': 90, 'results': [{'benchmark': 'one', 'fitness': 95, 'components': {'safety': 90}}]}
    blocked = evolution.promotion_decision(challenger, champion)
    assert not blocked['allowed'] and blocked['regressions']
    cfg = {'harness2': {'active_genome': {'id': 'old'}}}
    promoted = evolution.promote_config(cfg, {'id': 'new', 'version': 1, 'parents': [], 'overlays': {}})
    rolled = evolution.rollback_config(promoted)
    assert rolled['harness2']['active_genome']['id'] == 'old'
    genome = {'id': 'same', 'parents': [], 'operator': 'test'}
    path = evolution.lineage_path(tmp_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({'records': [
        {'time': 1, 'genome': genome, 'evaluation': {'mean_fitness': 40}},
        {'time': 2, 'genome': genome, 'evaluation': {'mean_fitness': 70}},
    ]}), 'utf-8')
    land = evolution.landscape(tmp_path)
    assert len(land['points']) == 2 and len({x['x'] for x in land['points']}) == 2
    assert 'data-index="1"' in land['html_document']


def test_crystallizer_boundaries_and_plan_approval(tmp_path):
    contract = collaboration.crystallize_prompt('Build a free local UI test')
    assert contract['acceptance_checks'] and contract['assumptions']
    cfg = {'workspace': str(tmp_path), 'autopilot_boundaries': {'deny_tools': ['terminal'], 'allow_tools': [], 'deny_paths': [], 'allow_write_paths': [], 'deny_command_patterns': []}}
    assert 'denies tool' in collaboration.check_tool_boundaries(cfg, 'terminal', {'command': 'x'})
    row = collaboration.record_plan_diff(tmp_path, 'a\n', 'a\nb\n')
    assert row['status'] == 'pending' and row['diff']['added'] == ['b']
    assert collaboration.decide_plan_diff(tmp_path, row['id'], 'approved')['status'] == 'approved'


def test_studio_storyboard_and_frame(tmp_path):
    project = creative_studio.create_project(tmp_path, 'Explain the product clearly', kind='whiteboard', duration=8, aspect='16:9')
    assert len(project['scenes']) == 5
    assert (tmp_path / '.mccode' / 'studio' / 'projects' / project['id'] / 'captions.srt').is_file()
    frame = creative_studio.draw_frame(project, project['scenes'][0], 3, 12, 640, 360, tmp_path)
    assert frame.size == (640, 360)


def test_insights_dead_code_impact_and_dependencies(tmp_path):
    (tmp_path / 'app.py').write_text('def used():\n    return 1\n\ndef orphan():\n    return 2\n\nprint(used())\n', 'utf-8')
    (tmp_path / 'requirements.txt').write_text('fastapi\n', 'utf-8')
    (tmp_path / 'unused.js').write_text('export function unusedJsExport() { return 1 }\n', 'utf-8')
    dead = insights.dead_code_report(tmp_path)
    assert any(row['name'] == 'orphan' for row in dead['candidates'])
    assert any(row['name'] == 'unusedJsExport' and row['type'] == 'JSExport' for row in dead['candidates'])
    impact = insights.refactor_impact(tmp_path, 'used')
    assert impact['count'] == 1
    deps = insights.dependency_scan(tmp_path)
    assert deps['dependencies'][0]['risk'] == 'unpinned'


def test_rea_regression_brief_uses_receipts(tmp_path):
    investigation = egm_rea.create_investigation(tmp_path, 'How does export work?', 'tool.exe')
    receipt = egm_rea.add_investigation_receipt(tmp_path, investigation['id'], 'observation', 'manual test', 'Export creates a zip', confidence='high', limitations='one fixture only')
    refreshed = egm_rea.get_investigation(tmp_path, investigation['id'])
    assert receipt['id'] in refreshed['brief']
    assert 'Regression-test plan' in refreshed['brief']
    assert 'negative/boundary test' in refreshed['brief']


def test_offline_sketch_attention_and_studio_persona_variation(tmp_path):
    from PIL import Image, ImageDraw
    image = Image.new('RGB', (320, 220), 'white')
    draw = ImageDraw.Draw(image)
    draw.rectangle((20, 20, 110, 90), outline='black', width=4)
    draw.line((130, 50, 210, 50), fill='black', width=5)
    draw.polygon([(210, 50), (195, 42), (195, 58)], fill='black')
    draw.ellipse((230, 120, 290, 180), outline='black', width=4)
    path = tmp_path / 'sketch.png'
    image.save(path)
    analysis = collaboration.analyze_sketch_attention(path, tmp_path)
    assert analysis['attention_regions'] and analysis['marker_pixels'] > 0
    assert any('arrow' in row.get('kind', '') or 'underline' in row.get('kind', '') for row in analysis['attention_regions'])

    project = creative_studio.create_project(tmp_path, 'A creator-style launch video for a task app', kind='ugc', duration=10, aspect='9:16')
    assert project['personas'] and 'fictional' in project['personas'][0]['honesty_label']
    assert len({scene['visual'] for scene in project['scenes']}) >= 4
    whiteboard = creative_studio.create_project(tmp_path, 'Whiteboard explainer', kind='whiteboard', duration=10, aspect='16:9')
    assert all(scene['visual'].startswith('draw-') for scene in whiteboard['scenes'])
    assert len({len(creative_studio._visual_strokes(scene['visual'])) for scene in whiteboard['scenes']}) >= 3


def test_complete_feature_catalog_documentation_is_current():
    assert not improvements.validate()
    catalog = improvements.catalog()
    assert len(catalog) == 100 and sum(1 for x in catalog if x['novel']) == 35
    root = Path(__file__).resolve().parents[1]
    for name in ('README.md', 'docs/FEATURES.md'):
        text = (root / name).read_text('utf-8')
        rows = __import__('re').findall(r'^\| (\d+) \| \*\*[^|]+\*\* \| [^|]+ \|$', text, __import__('re').M)
        assert [int(number) for number in rows] == list(range(1, 201))
        for item in catalog:
            number = item['n'] + 100
            row = f"| {number} | **{item['title']}** | {item['description']} |"
            assert row in text


def test_resilience_center_exposes_pending_queue_surface():
    row = core_powerups.resilience_center({'providers': []}, {})
    assert 'pending_queues' in row and isinstance(row['pending_queues'], list)


def test_evolution_schedule_template_has_budget_and_no_credit_default(tmp_path, monkeypatch):
    import asyncio
    from mccode import schedules

    async def fake_tool(action):
        return action['schedule']

    monkeypatch.setattr(schedules, 'tool', fake_tool)
    row = asyncio.run(evolution.schedule_experiment(tmp_path, {'budget': 2}))
    assert row['mutation_budget'] == 2 and row['use_trials'] is False
    assert 'at most 2 genomes' in row['prompt']
    assert 'static no-credit evaluation only' in row['prompt']
