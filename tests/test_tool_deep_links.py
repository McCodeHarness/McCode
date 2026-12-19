"""Static integrity checks for the unified tool workspace deep links."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LAB = (ROOT / 'web' / 'lab' / 'lab.js').read_text(encoding='utf-8')
HUB = (ROOT / 'web' / 'innovations.html').read_text(encoding='utf-8')


def _object_entries(name):
    match = re.search(r'const\s+' + re.escape(name) + r'=\{(.*?)\};', LAB, re.S)
    assert match, name + ' object missing'
    return {int(n): value for n, value in re.findall(r'(\d+):\s*[\'"]([^\'"]+)[\'"]', match.group(1))}


def _tab_sections():
    sections = {}
    for match in re.finditer(r'<section\s+id="tab-([^"]+)"[^>]*>(.*?)(?=<section\s+id="tab-|</main>)', HUB, re.S):
        sections[match.group(1)] = match.group(2)
    return sections


def test_every_embedded_capability_has_an_existing_target_control():
    targets = _object_entries('innovationTargets')
    assert set(targets) == set(range(1, 101))
    html_ids = set(re.findall(r'\bid="([^"]+)"', HUB))
    missing = {n: target for n, target in targets.items() if target not in html_ids}
    assert not missing


def test_every_target_control_is_inside_the_deep_linked_tab():
    targets = _object_entries('innovationTargets')
    overrides = _object_entries('innovationTabOverrides')
    sections = _tab_sections()
    expected_tabs = {
        **{n: surface for n, surface in enumerate(
            (surface for surface in ['capsules', 'studio', 'localization', 'agentos', 'egm', 'color', 'time', 'cognition', 'evolution', 'release'] for _ in range(10)),
            start=1,
        )},
        **overrides,
    }
    wrong = []
    for n, target in targets.items():
        tab = expected_tabs[n]
        if f'id="{target}"' not in sections.get(tab, ''):
            wrong.append((n, target, tab))
    assert not wrong
