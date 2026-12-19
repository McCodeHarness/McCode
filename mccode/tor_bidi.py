"""Structured access to the McCode-owned Tor Browser WebDriver session."""
import json
import threading
import time
from contextlib import ExitStack
from .store import DATA

ENDPOINT_FILE = DATA / 'tor-bidi-endpoint.json'
_LOCK = threading.Lock()


def record_endpoint(process, stream):
    """Record Firefox's loopback endpoint without storing browser output."""
    import re
    try:
        for line in iter(stream.readline, b''):
            match = re.search(rb'WebDriver BiDi listening on ws://(?:localhost|127\.0\.0\.1|\[::1\]):(\d+)', line)
            if not match:
                continue
            port = int(match.group(1))
            temporary = ENDPOINT_FILE.with_suffix('.tmp')
            temporary.write_text(json.dumps({'port': port, 'launcher_pid': process.pid}), encoding='utf-8')
            temporary.replace(ENDPOINT_FILE)
    finally:
        stream.close()


def _endpoint():
    try:
        data = json.loads(ENDPOINT_FILE.read_text(encoding='utf-8'))
        port = data['port']
        if type(port) is not int or not 1 <= port <= 65535:
            raise ValueError('Invalid debugger port')
        return f'ws://127.0.0.1:{port}/session'
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise RuntimeError('Structured access needs a Tor Browser launched by McCode with its debugger enabled. Close Tor Browser when convenient and reopen its McCode tab.') from exc


def inspect(executable, window, action, selector=None, context=None, text=None):
    """Run a single structured action and close its session."""
    browser = TorSession()
    try:
        return browser.inspect(executable, window, action, selector, context, text)
    finally:
        browser.close()


class TorSession:
    """Keep Firefox tab IDs stable across chats until the browser restarts."""

    def __init__(self):
        self._connection = ExitStack()
        self._socket = None
        self._owner = None
        self._counter = 0

    def _request(self, method, params, timeout=30):
        self._counter += 1
        request_id = self._counter
        self._socket.send(json.dumps({'id': request_id, 'method': method, 'params': params}))
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(f'Tor Browser did not respond to {method}.')
            result = json.loads(self._socket.recv(timeout=remaining))
            if result.get('id') != request_id:
                continue
            if result.get('type') == 'error':
                raise RuntimeError(f"Tor Browser {method}: {result.get('message', result.get('error'))}")
            return result['result']

    def _connect(self, endpoint, expected_pid):
        from websockets.sync.client import connect

        if self._owner == (endpoint, expected_pid):
            return
        self._disconnect()
        self._socket = self._connection.enter_context(
            connect(endpoint, proxy=None, open_timeout=10, close_timeout=3, max_size=4 * 1024 * 1024))
        try:
            session = self._request('session.new', {'capabilities': {}})
            actual_pid = session.get('capabilities', {}).get('moz:processID')
            if actual_pid != expected_pid:
                raise RuntimeError('The debugging endpoint does not belong to the embedded Tor Browser window.')
            self._owner = (endpoint, expected_pid)
        except Exception:
            self._disconnect()
            raise

    def _disconnect(self):
        from websockets.exceptions import ConnectionClosed

        try:
            if self._socket is not None:
                self._request('session.end', {}, timeout=3)
        except (ConnectionClosed, OSError, RuntimeError, TimeoutError, ValueError):
            pass
        finally:
            self._socket = None
            self._owner = None
            self._counter = 0
            self._connection.close()

    def close(self):
        with _LOCK:
            self._disconnect()

    def inspect(self, executable, window, action, selector=None, context=None, text=None):
        import win32process
        from websockets.exceptions import ConnectionClosed
        from .tor_window import valid_embedded_window

        if not valid_embedded_window(window, executable):
            self.close()
            raise RuntimeError('Open the embedded Tor Browser tab in McCode.')
        _, expected_pid = win32process.GetWindowThreadProcessId(window)
        if action not in ('tabs', 'inspect', 'click_selector', 'type_selector'):
            raise ValueError('Unsupported structured Tor action.')
        if action != 'tabs' and (not isinstance(selector, str) or not selector.strip() or len(selector) > 2048):
            raise ValueError('Provide a CSS selector of at most 2048 characters.')
        if action == 'type_selector' and (not isinstance(text, str) or len(text) > 8192):
            raise ValueError('Provide text of at most 8192 characters.')
        with _LOCK:
            try:
                self._connect(_endpoint(), expected_pid)
                return self._act(action, selector, context, text)
            except (ConnectionClosed, TimeoutError, OSError) as exc:
                self._disconnect()
                raise RuntimeError('Tor Browser’s connection was interrupted. Call tabs to reconnect and get current tab IDs.') from exc

    def _act(self, action, selector, context, text):
        contexts = self._request('browsingContext.getTree', {}).get('contexts', [])
        if action == 'tabs':
            return {'tabs': [{'context': item['context'], 'url': item.get('url', '')} for item in contexts]}
        if context is None:
            if len(contexts) != 1:
                raise ValueError('Call the tabs action and provide the desired context when multiple tabs are open.')
            context = contexts[0]['context']
        if context not in {item['context'] for item in contexts}:
            raise ValueError('The requested tab is no longer available.')
        located = self._request('browsingContext.locateNodes', {
            'context': context, 'locator': {'type': 'css', 'value': selector},
            'maxNodeCount': 25, 'serializationOptions': {'maxDomDepth': 4},
        })
        nodes = located.get('nodes', [])
        if action == 'inspect':
            return {'context': context, 'nodes': nodes}
        if len(nodes) != 1:
            raise ValueError(f'The selector must match exactly one element; matched {len(nodes)}.')
        node = nodes[0]['sharedId']
        pointer = {'type': 'pointer', 'id': 'mouse', 'parameters': {'pointerType': 'mouse'},
                   'actions': [{'type': 'pointerMove', 'x': 0, 'y': 0, 'origin': {'type': 'element', 'element': {'sharedId': node}}},
                               {'type': 'pointerDown', 'button': 0}, {'type': 'pointerUp', 'button': 0}]}
        self._request('input.performActions', {'context': context, 'actions': [pointer]})
        if action == 'type_selector' and text:
            keys = []
            for character in text:
                keys.extend([{'type': 'keyDown', 'value': character}, {'type': 'keyUp', 'value': character}])
            self._request('input.performActions', {'context': context, 'actions': [{'type': 'key', 'id': 'keyboard', 'actions': keys}]})
        return {'context': context, 'matched': 1, 'action': action}


# Firefox accepts one active session. Its lock serializes requests and
# _connect validates the endpoint and PID on each use.
SHARED_SESSION = TorSession()
