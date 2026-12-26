import re
from pathlib import Path

from mccode.tool_directory import Directory

ROOT=Path(__file__).parents[1]/'mccode'/'guides'
WORKBENCH_PREFIXES='thread budget delivery contract resonance logs testing design missions routing protocol training recovery recorder playable proofcode storymap scenepatch fabric remix'.split()
WORKBENCH_IDS=[f'{prefix}-{n}' for prefix in WORKBENCH_PREFIXES for n in range(1,6)]
INNOVATION_IDS=[f'innovation-{n}' for n in range(1,101)]
METHOD_PREFIXES='context execution observability orchestration verification'.split()
METHOD_IDS=[f'{prefix}-{n}' for prefix in METHOD_PREFIXES for n in range(1,41)]
LEGACY_FEATURE_IDS=WORKBENCH_IDS+INNOVATION_IDS
ALL_FEATURE_IDS=LEGACY_FEATURE_IDS+METHOD_IDS


def area_guide(tool_id):
    if tool_id.startswith('innovation-'):
        # Individual innovation guides link to their surface-level guide in their own content.
        return None
    return 'wb_'+tool_id.rsplit('-',1)[0]


def test_every_catalogued_feature_has_a_comprehensive_manual():
    assert len(WORKBENCH_IDS)==100
    assert len(INNOVATION_IDS)==100
    for tool_id in LEGACY_FEATURE_IDS:
        path=ROOT/tool_id/'ToolUse.md'
        assert path.is_file(),tool_id
        text=path.read_text(encoding='utf-8')
        assert len(text)>900,tool_id
        assert f'**Tool id:** `{tool_id}`' in text
        assert '## Open it' in text
        assert '## Use it' in text
        assert '## Verify before reporting success' in text
        assert 'Open **Tools** next to the message box' in text
        assert 'tool_instructions(name="' in text
        assert 'Innovation Hub' not in text
        assert 'development preview' not in text.lower()


def test_every_runtime_method_has_an_executable_manual():
    assert len(METHOD_IDS)==200
    runtimes={'context':'context_engine','execution':'execution_guard','observability':'observability','orchestration':'orchestration','verification':'verification_lab'}
    for tool_id in METHOD_IDS:
        path=ROOT/tool_id/'ToolUse.md'
        assert path.is_file(),tool_id
        text=path.read_text(encoding='utf-8')
        prefix=tool_id.rsplit('-',1)[0]
        assert len(text)>900,tool_id
        assert f'**Manual id:** `{tool_id}`' in text
        assert f'**Runtime tool:** `{runtimes[prefix]}`' in text
        assert '**Action:** `' in text
        assert '## How to call it' in text
        assert '## Cleanup and completion protocol' in text
        assert 'tool_instructions(name="' in text


def test_area_guides_point_to_exact_feature_manuals():
    for prefix in WORKBENCH_PREFIXES:
        area=(ROOT/f'wb_{prefix}'/'ToolUse.md').read_text(encoding='utf-8')
        for n in range(1,6):
            assert f'Guide id: `{prefix}-{n}`' in area
    surface_names='capsules studio localization agentos egm color time cognition evolution release'.split()
    surface_ranges={name:range(index*10+1,index*10+11) for index,name in enumerate(surface_names)}
    for surface,numbers in surface_ranges.items():
        area=(ROOT/f'hub_{surface}'/'ToolUse.md').read_text(encoding='utf-8')
        for n in numbers:
            assert f'Guide id: `innovation-{n}`' in area


def test_tool_instructions_can_load_exact_feature_manuals():
    directory=Directory({}, {}, 'Hello')
    for tool_id in ['thread-1','budget-5','proofcode-3','recorder-1','remix-5','innovation-1','innovation-31','innovation-51','innovation-100','context-1','execution-40','observability-20','orchestration-20','verification-40']:
        row=directory.select(tool_id)
        assert row.get('guide')==tool_id
        assert row['source']=='ToolUse.md'
        assert len(row['instructions'])>900
    assert 'error' in directory.select('innovation-101')
    assert 'error' in directory.select('../innovation-1')


def test_no_unknown_numeric_feature_manuals():
    numeric={p.parent.name for p in ROOT.glob('*-*/ToolUse.md') if re.fullmatch(r'[a-z]+(?:-[a-z]+)*-\d+',p.parent.name)}
    assert numeric==set(ALL_FEATURE_IDS)

def test_method_index_matches_runtime_catalog():
    from mccode.harness_upgrades import METHODS
    text=(Path(__file__).parents[1]/'docs'/'METHODS.md').read_text(encoding='utf-8')
    documented=re.findall(r'\(`([^`]+)`, manual `([^`]+)`\)',text)
    assert documented==[(row.action,row.id) for row in METHODS]
