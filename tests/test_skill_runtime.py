"""Runtime coverage only: all native input/capture and model/network calls are stubbed."""
import asyncio
import base64
import json
import sys
import threading
from types import SimpleNamespace

import httpx
import pytest

from mccode import agent
from mccode.skill_runtime import DesktopOwnership, SkillCatalog
from mccode.tools import ToolRuntime
from test_agent import configured

IMAGE = 'data:image/png;base64,' + base64.b64encode(b'\x89PNG\r\n\x1a\nstub').decode()


def call(name, args, identity='tool'):
    return {'id': identity, 'type': 'function',
            'function': {'name': name, 'arguments': json.dumps(args)}}


def response(*calls):
    return {'role': 'assistant', 'tool_calls': list(calls)}, {}


async def quiet(event):
    pass


def test_skill_catalog_merges_grounded_sources_and_rejects_traversal(tmp_path):
    cfg = configured(tmp_path) | {'_harness': {'tree': {
        'skills/computer-use/SKILL.md': 'description: adapted GUI\nAdapted instructions',
        'skills/custom/SKILL.md': 'description: custom task\nCustom instructions',
        'skills/../../outside/SKILL.md': 'not a skill',
    }}}
    catalog = SkillCatalog(cfg)
    listing = {row['name']: row for row in catalog.listing()}
    assert {'computer-use', 'coding', 'custom'} <= listing.keys()
    assert listing['computer-use']['source'] == 'harness:skills/computer-use/SKILL.md'
    assert catalog.read('computer-use').endswith('Adapted instructions')
    assert listing['coding']['source'].endswith('SKILL.md')
    with pytest.raises(ValueError, match='Available skills'):
        catalog.read('../../outside')

    async def work():
        rt = ToolRuntime(cfg, quiet, None)
        assert await rt.run('skills', {}) == catalog.listing()
        assert await rt.run('skills', {'name': 'custom'}) == catalog.read('custom')
        await rt.close()
    asyncio.run(work())


@pytest.mark.parametrize('adapted', [False, True])
@pytest.mark.parametrize('gui_tool', ['computer', 'browser'])
def test_on_demand_skill_loading_parent_and_real_child_before_gui(tmp_path, monkeypatch, adapted, gui_tool):
    cfg = configured(tmp_path)
    marker = 'inspect → act → verify'
    if adapted:
        marker = 'Adapted grounded GUI instructions'
        cfg['_harness'] = {'tree': {'system_prompt.md': 'Adapted system',
                                   'skills/computer-use/SKILL.md': marker}}
    seen = []
    events = []
    native = []

    def computer(self, args):
        native.append((self.identity, args))
        return {'image_url': IMAGE, 'width': 800, 'height': 600}

    async def browser(self, args):
        native.append(('browser', args))
        return {'image_url': IMAGE}

    async def complete(cfg, profile, messages, tools=None, **kwargs):
        prompt = messages[0]['content']
        assert 'Automatically loaded skill: computer-use' not in prompt
        assert marker not in prompt
        assert 'tool_instructions' in {s['function']['name'] for s in tools}
        seen.append(cfg['_agent_identity'])
        if profile is None:
            if not any(m['role'] == 'tool' for m in messages):
                return response(call('subagent', {'name': 'gui', 'task': 'Inspect only', 'profile': 'worker'}))
            return {'content': 'Parent done'}, {}
        if not any(m['role'] == 'tool' for m in messages):
            return response(call('tool_instructions', {'name':gui_tool}, 'learn'))
        if messages[-1].get('tool_call_id')=='learn':
            guide=json.loads(messages[-1]['content'])
            assert guide['source']=='ToolUse.md'
            if gui_tool=='computer':assert marker in guide['skill']
            else:assert 'skill' not in guide
            assert gui_tool in {s['function']['name'] for s in tools}
            return response(call(gui_tool, {'action': 'screenshot'}))
        assert messages[-1]['content'][1]['image_url']['url'] == IMAGE
        return {'content': 'Child inspected'}, {}

    monkeypatch.setattr(ToolRuntime, 'computer', computer)
    monkeypatch.setattr('mccode.browser_control.EmbeddedBrowser.act', browser)
    monkeypatch.setattr(agent, 'completion', complete)

    async def work():
        async def emit(event):
            events.append(event)
        assert await agent.run_agent(cfg, [{'role': 'user', 'content': 'Delegate inspection'}], emit) == 'Parent done'
    asyncio.run(work())
    assert len(native) == 1
    assert native[0][0] == 'browser' if gui_tool == 'browser' else native[0][0].startswith('gui-')
    assert len([e for e in events if e['type']=='skill_loaded' and not e['automatic']]) == int(gui_tool=='computer')
    assert '_desktop_ownership' not in cfg


def test_screenshot_is_image_in_actual_next_provider_request(tmp_path, monkeypatch):
    requests = []

    def respond(request):
        requests.append(json.loads(request.content))
        if len(requests) == 1:
            delta = {'tool_calls': [{'index': 0, **call('computer', {'action': 'screenshot'})}]}
        else:
            delta = {'content': 'Image received'}
        text = 'data: ' + json.dumps({'choices': [{'delta': delta}]}) + '\n\ndata: [DONE]\n\n'
        return httpx.Response(200, text=text, headers={'content-type': 'text/event-stream'})

    client = httpx.AsyncClient
    monkeypatch.setattr(agent.httpx, 'AsyncClient', lambda **kw: client(transport=httpx.MockTransport(respond)))
    monkeypatch.setattr(ToolRuntime, 'computer', lambda self, a: {'image_url': IMAGE, 'width': 800, 'height': 600})
    asyncio.run(agent.run_agent(configured(tmp_path), [{'role': 'user', 'content': 'Inspect'}], quiet))
    assert len(requests) == 2
    image_parts = [p for m in requests[1]['messages'] if isinstance(m.get('content'), list)
                   for p in m['content'] if p['type'] == 'image_url']
    assert image_parts == [{'type': 'image_url', 'image_url': {'url': IMAGE}}]
    tool_text = next(m['content'] for m in requests[1]['messages'] if m['role'] == 'tool')
    assert '"width": 800' in tool_text and 'vision support is not guaranteed' in tool_text


@pytest.mark.parametrize('result', [{'error': 'Capture failed', 'image_url': IMAGE}, 'Done',
                                  {'image_url': 'not-an-image'}])
def test_capture_errors_never_report_success_or_attach_image(tmp_path, monkeypatch, result):
    requests = []
    monkeypatch.setattr(ToolRuntime, 'computer', lambda self, a: result)

    async def complete(cfg, profile, messages, tools=None, **kwargs):
        requests.append(json.loads(json.dumps(messages)))
        if len(requests) == 1:
            return response(call('computer', {'action': 'screenshot'}))
        return {'content': 'Reported actual failure'}, {}
    monkeypatch.setattr(agent, 'completion', complete)
    asyncio.run(agent.run_agent(configured(tmp_path), [{'role': 'user', 'content': 'Inspect'}], quiet))
    assert not any(isinstance(m.get('content'), list) for m in requests[-1])
    tool = next(m for m in requests[-1] if m['role'] == 'tool')
    assert 'error' in json.loads(tool['content'])
    assert 'Screenshot captured' not in tool['content'] and IMAGE not in tool['content']


def test_image_rejection_does_not_switch_unverified_profiles(tmp_path, monkeypatch):
    profiles = []
    monkeypatch.setattr(ToolRuntime, 'computer', lambda self, a: {'image_url': IMAGE})

    async def complete(cfg, profile, messages, tools=None, **kwargs):
        profiles.append(profile)
        if len(profiles) == 1:
            return response(call('computer', {'action': 'screenshot'}))
        raise RuntimeError('403 images unsupported')
    monkeypatch.setattr(agent, 'completion', complete)
    with pytest.raises(RuntimeError, match='No provider was switched automatically'):
        asyncio.run(agent.run_agent(configured(tmp_path) | {'auto_fallback': True},
                                    [{'role': 'user', 'content': 'Inspect'}], quiet))
    assert profiles == [None, None]


@pytest.mark.parametrize(('name', 'args', 'error'), [
    ('computer', {'action': 'click'}, 'requires x'),
    ('computer', {'action': 'click', 'x': True, 'y': 2}, 'finite integer'),
    ('computer', {'action': 'move', 'x': float('nan'), 'y': 2}, 'finite integer'),
    ('computer', {'action': 'hotkey', 'keys': []}, 'non-empty list'),
    ('computer', {'action': 'scroll', 'amount': 1.5}, 'finite integer'),
    ('computer', {'action': 'unknown'}, 'Valid actions'),
    ('browser', {'action': 'fill', 'selector': '#field'}, 'requires text'),
    ('browser', {'action': 'click', 'selector': ''}, 'non-empty string'),
    ('browser', {'action': []}, 'Valid actions'),
])
def test_gui_validation_happens_without_touching_desktop(tmp_path, name, args, error):
    async def work():
        rt = ToolRuntime(configured(tmp_path), quiet, None)
        with pytest.raises(ValueError, match=error):
            await rt.run(name, args)
        assert rt.desktop.owner is None
        await rt.close()
    asyncio.run(work())


def test_desktop_sequence_ownership_release_and_browser_share(tmp_path, monkeypatch):
    native = []
    monkeypatch.setattr(ToolRuntime, 'computer', lambda self, a: native.append(self.identity) or {'image_url': IMAGE})

    async def work():
        lease = DesktopOwnership()
        cfg = configured(tmp_path) | {'_desktop_ownership': lease}
        first = ToolRuntime(cfg | {'_agent_identity': 'first'}, quiet, None)
        second = ToolRuntime(cfg | {'_agent_identity': 'second'}, quiet, None)
        await first.run('computer', {'action': 'screenshot'})
        # Only native desktop automation keeps its workflow lease.
        async def snapshot(args):
            return {'title':'shared browser'}
        monkeypatch.setattr(second.embedded, 'act', snapshot)
        await asyncio.sleep(0)
        assert (await second.run('browser', {'action': 'snapshot'}))['title']=='shared browser'
        assert lease.owner == 'first'
        with pytest.raises(ValueError, match='owned by first'):
            await second.run('computer', {'action': 'screenshot'})
        assert not (await second.run('computer', {'action': 'release'}))['released']
        assert (await first.run('computer', {'action': 'release'}))['released']
        await second.run('computer', {'action': 'screenshot'})
        await first.close()
        assert lease.owner == 'second'
        await second.close()
        assert lease.owner is None
    asyncio.run(work())
    assert native == ['first', 'second']


def test_native_coordinate_grounding_with_fake_pyautogui_only(tmp_path, monkeypatch):
    clicks = []

    class Image:
        size = (800, 600)
        def save(self, target, format):
            target.write(b'\x89PNG\r\n\x1a\nstub')

    fake = SimpleNamespace(screenshot=lambda: Image(), size=lambda: (800, 600),
                           KEYBOARD_KEYS=['enter'], click=lambda *a: clicks.append(a))
    monkeypatch.setitem(sys.modules, 'pyautogui', fake)
    rt = ToolRuntime(configured(tmp_path), quiet, None)
    with pytest.raises(ValueError, match='before using screen coordinates'):
        rt.computer({'action': 'click', 'x': 10, 'y': 20})
    assert rt.computer({'action': 'screenshot'})['width'] == 800
    with pytest.raises(ValueError, match='outside primary screen'):
        rt.computer({'action': 'click', 'x': 900, 'y': 20})
    with pytest.raises(ValueError, match='Unknown keyboard key'):
        rt.computer({'action': 'press', 'text': 'not-a-key'})
    rt.computer({'action': 'click', 'x': 10, 'y': 20})
    assert clicks == [(10, 20)] and fake.FAILSAFE is True


def test_cancelled_native_call_drains_before_lease_release(tmp_path, monkeypatch):
    entered = threading.Event()
    finish = threading.Event()

    def native(self, args):
        entered.set()
        assert finish.wait(3)
        return {'image_url': IMAGE}
    monkeypatch.setattr(ToolRuntime, 'computer', native)

    async def work():
        rt = ToolRuntime(configured(tmp_path), quiet, None)
        async def operation():
            try:
                await rt.run('computer', {'action': 'screenshot'})
            finally:
                await rt.close()
        task = asyncio.create_task(operation())
        try:
            assert await asyncio.to_thread(entered.wait, 2)
            task.cancel()
            await asyncio.sleep(.01)
            assert not task.done()
            assert rt.desktop.owner == rt.identity
            task.cancel()  # Repeated stop signals must not release a live native call.
            await asyncio.sleep(.01)
            assert not task.done() and rt.desktop.owner == rt.identity
        finally:
            finish.set()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(task, 2)
        assert rt.desktop.owner is None
    asyncio.run(work())
