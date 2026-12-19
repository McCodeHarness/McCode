import io
import json
import sys
import types

import pytest

from mccode import tor_bidi, tor_window


@pytest.mark.parametrize('host', [b'localhost', b'127.0.0.1', b'[::1]'])
def test_record_endpoint_accepts_firefox_loopback_addresses(monkeypatch, tmp_path, host):
    endpoint = tmp_path / 'endpoint.json'
    monkeypatch.setattr(tor_bidi, 'ENDPOINT_FILE', endpoint)
    stream = io.BytesIO(b'noise\nWebDriver BiDi listening on ws://' + host + b':43210\n')
    tor_bidi.record_endpoint(types.SimpleNamespace(pid=123), stream)
    assert json.loads(endpoint.read_text(encoding='utf-8')) == {'port': 43210, 'launcher_pid': 123}


class FakeSocket:
    def __init__(self, pid=42, contexts=None, nodes=None):
        self.pid = pid
        self.contexts = contexts if contexts is not None else [{'context': 'tab', 'url': 'https://example.org'}]
        self.nodes = nodes if nodes is not None else [{'sharedId': 'node', 'value': {'localName': 'button'}}]
        self.requests = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def send(self, data):
        self.requests.append(json.loads(data))

    def recv(self, timeout=None):
        request = self.requests[-1]
        values = {
            'session.new': {'capabilities': {'moz:processID': self.pid}},
            'session.end': {},
            'browsingContext.getTree': {'contexts': self.contexts},
            'browsingContext.locateNodes': {'nodes': self.nodes},
            'input.performActions': {},
        }
        return json.dumps({'id': request['id'], 'type': 'success', 'result': values[request['method']]})


@pytest.fixture
def browser(monkeypatch, tmp_path):
    endpoint = tmp_path / 'endpoint.json'
    endpoint.write_text(json.dumps({'port': 43210}), encoding='utf-8')
    monkeypatch.setattr(tor_bidi, 'ENDPOINT_FILE', endpoint)
    monkeypatch.setattr(tor_window, 'valid_embedded_window', lambda window, executable: True)
    monkeypatch.setitem(sys.modules, 'win32process', types.SimpleNamespace(GetWindowThreadProcessId=lambda window: (1, 42)))
    socket = FakeSocket()
    import websockets.sync.client
    monkeypatch.setattr(websockets.sync.client, 'connect', lambda *args, **kwargs: socket)
    return socket


def test_inspect_returns_structured_nodes_without_script(browser):
    result = tor_bidi.inspect('firefox.exe', 123, 'inspect', 'button')
    assert result['nodes'][0]['value']['localName'] == 'button'
    methods = [item['method'] for item in browser.requests]
    assert 'browsingContext.locateNodes' in methods
    assert not any(method.startswith('script.') for method in methods)
    assert methods[-1] == 'session.end'


def test_typing_targets_one_node_with_keyboard_events(browser):
    result = tor_bidi.inspect('firefox.exe', 123, 'type_selector', '#name', text='Hi')
    assert result['matched'] == 1
    actions = [item for item in browser.requests if item['method'] == 'input.performActions']
    assert len(actions) == 2
    assert actions[0]['params']['actions'][0]['actions'][0]['origin']['element']['sharedId'] == 'node'
    assert [event['value'] for event in actions[1]['params']['actions'][0]['actions']] == ['H', 'H', 'i', 'i']


def test_rejects_endpoint_for_different_browser(browser):
    browser.pid = 999
    with pytest.raises(RuntimeError, match='does not belong'):
        tor_bidi.inspect('firefox.exe', 123, 'inspect', 'button')
    assert not any(item['method'] == 'browsingContext.locateNodes' for item in browser.requests)


def test_rejects_ambiguous_tab_and_element(browser):
    browser.contexts.append({'context': 'other', 'url': 'https://example.net'})
    with pytest.raises(ValueError, match='multiple tabs'):
        tor_bidi.inspect('firefox.exe', 123, 'inspect', 'button')
    browser.contexts.pop()
    browser.nodes.append({'sharedId': 'other'})
    with pytest.raises(ValueError, match='exactly one'):
        tor_bidi.inspect('firefox.exe', 123, 'click_selector', 'button')


def test_listed_tab_can_be_inspected_and_clicked_in_the_same_agent_run(browser):
    browser.contexts.append({'context': 'second-tab', 'url': 'https://example.net'})
    session = tor_bidi.TorSession()
    try:
        listed = session.inspect('firefox.exe', 123, 'tabs')['tabs']
        tab = listed[1]['context']
        assert session.inspect('firefox.exe', 123, 'inspect', 'button', context=tab)['context'] == tab
        assert session.inspect('firefox.exe', 123, 'click_selector', 'button', context=tab)['matched'] == 1
        assert sum(item['method'] == 'session.new' for item in browser.requests) == 1
        assert len([item for item in browser.requests
                    if item['method'] == 'browsingContext.locateNodes' and item['params']['context'] == tab]) == 2
    finally:
        session.close()
    assert browser.requests[-1]['method'] == 'session.end'

def test_new_chat_reuses_both_browsers_without_previous_model_release(browser, monkeypatch):
    import asyncio
    from mccode import desktop_state, tor_browser, store, agent
    from mccode.tools import ToolRuntime

    session = tor_bidi.TorSession()
    monkeypatch.setattr(tor_bidi, 'SHARED_SESSION', session)
    monkeypatch.setattr(desktop_state, 'available', lambda: True)
    monkeypatch.setattr(desktop_state, 'STATE', {'tor_window': 123, 'tabs': [{'id':'clear'}]})
    monkeypatch.setattr(tor_browser, 'find_installation', lambda cfg: {'firefox':'firefox.exe'})

    def fake_input(self, executable, window, args):
        if args['action']=='screenshot':
            self.frame = True
            return b'png', 200, 200
        if not self.frame:
            raise RuntimeError('Capture again')

    monkeypatch.setattr(tor_window.TorWindow, 'act', fake_input)

    async def work():
        def chat(name):
            return ToolRuntime({'workspace':str(store.SCRATCH), '_browser_session':name,
                                'default_profile':name},None,None)
        first, second = chat('one'), chat('two')
        try:
            assert (await first.run('browser', {'action':'tabs'})) == [{'id':'clear'}]
            assert (await second.run('browser', {'action':'tabs'})) == [{'id':'clear'}]
            with pytest.raises(ValueError, match='tor_browser'):
                await second.run('browser', {'action':'navigate','url':'https://example.onion'})
            tabs = await first.run('tor_browser', {'action':'tabs'})
            context = tabs['tabs'][0]['context']
            await first.run('tor_browser', {'action':'screenshot'})
            await second.run('tor_browser', {'action':'click_selector','context':context,'selector':'button'})
            with pytest.raises(RuntimeError, match='Capture again'):
                await first.run('tor_browser', {'action':'click','x':5,'y':4})
            assert first.desktop.owner is second.desktop.owner is None
            await first.close()
            assert await second.run('tor_browser', {'action':'tabs'}) == tabs
            assert sum(item['method']=='session.new' for item in browser.requests) == 1
        finally:
            await first.close()
            await second.close()
            session.close()

    assert not agent.is_public_web_research_task('Browse news in Tor Browser')
    asyncio.run(work())
