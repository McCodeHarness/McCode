"""Browser-backed fetching for File Scout site archives.

The archive deliberately uses McCode's real integrated browsers.  Clearnet
pages are fetched inside the embedded Chromium browser; .onion pages are
fetched inside the McCode-owned Tor Browser WebDriver session.
"""
import asyncio
import base64
import json
import os
import time
from pathlib import Path
from urllib.parse import urlsplit

import httpx


DEFAULT_CHROMIUM_CDP = 'http://127.0.0.1:9223'


class BrowserFetchError(ValueError):
    """A browser network request failed in a way that belongs in the manifest."""


def is_onion_url(url):
    try:
        host = (urlsplit(str(url)).hostname or '').rstrip('.').casefold()
    except ValueError:
        return False
    return host.endswith('.onion')


def archive_browser_kind(url):
    return 'tor' if is_onion_url(url) else 'chromium'


FETCH_FUNCTION = r'''
async function mccodeArchiveFetch(url, cap, timeoutMs) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  const finish = value => { clearTimeout(timer); return value; };
  try {
    const response = await fetch(url, {
      credentials: 'omit', redirect: 'follow', cache: 'no-store', mode: 'cors',
      referrerPolicy: 'no-referrer', signal: controller.signal
    });
    const headers = {};
    response.headers.forEach((value, key) => { headers[key] = value; });
    const base = {
      status: response.status,
      statusText: response.statusText,
      headers,
      finalUrl: response.url,
      redirected: response.redirected === true
    };
    const chunks = [];
    let total = 0;
    let tooLarge = false;
    if (response.body) {
      const reader = response.body.getReader();
      while (true) {
        const part = await reader.read();
        if (part.done) break;
        total += part.value.byteLength;
        if (total > cap) {
          tooLarge = true;
          try { await reader.cancel(); } catch (_) {}
          break;
        }
        chunks.push(part.value);
      }
    } else {
      const buffer = await response.arrayBuffer();
      total = buffer.byteLength;
      tooLarge = total > cap;
      if (!tooLarge) chunks.push(new Uint8Array(buffer));
    }
    if (tooLarge) return finish(Object.assign(base, {size: total, error: 'File exceeds size limit'}));
    const bytes = new Uint8Array(total);
    let offset = 0;
    for (const chunk of chunks) {
      bytes.set(chunk, offset);
      offset += chunk.byteLength;
    }
    let binary = '';
    const step = 0x8000;
    for (let index = 0; index < bytes.length; index += step) {
      binary += String.fromCharCode.apply(null, bytes.subarray(index, index + step));
    }
    return finish(Object.assign(base, {size: total, encoding: 'base64', body: btoa(binary)}));
  } catch (error) {
    return finish({error: String(error && error.message || error)});
  }
}
'''

NAVIGATION_FETCH_FUNCTION = r'''
function mccodeArchiveNavigationPayload(cap) {
  const navigation = performance.getEntriesByType('navigation')[0] || {};
  const contentType = document.contentType || navigation.contentType || '';
  const plain = contentType.split(';')[0].trim().toLowerCase() === 'text/plain';
  const raw = plain && document.body
    ? document.body.innerText
    : (document.documentElement ? document.documentElement.outerHTML : '');
  const bytes = new TextEncoder().encode(raw);
  const base = {
    status: navigation.responseStatus || 0,
    headers: contentType ? {'content-type': contentType} : {},
    finalUrl: location.href,
    redirected: (navigation.redirectCount || 0) > 0,
    size: bytes.byteLength
  };
  if (!base.status && !location.href.startsWith('about:')) base.status = 200;
  if (bytes.byteLength > cap) {
    return Object.assign(base, {error: 'File exceeds size limit'});
  }
  let binary = '';
  const step = 0x8000;
  for (let index = 0; index < bytes.length; index += step) {
    binary += String.fromCharCode.apply(null, bytes.subarray(index, index + step));
  }
  return Object.assign(base, {encoding: 'base64', body: btoa(binary)});
}
'''


def navigation_fetch_expression(cap):
    return '(' + NAVIGATION_FETCH_FUNCTION + ')(' + str(int(cap)) + ')'


def fetch_expression(url, cap, timeout_ms=25000):
    return ('(' + FETCH_FUNCTION + ')(' + json.dumps(str(url)) + ',' +
            str(int(cap)) + ',' + str(int(timeout_ms)) + ')')


def remote_value_to_python(value):
    if not isinstance(value, dict):
        return value
    kind = value.get('type')
    if kind in ('undefined', 'null'):
        return None
    if kind in ('string', 'boolean'):
        return value.get('value')
    if kind == 'number':
        raw = value.get('value')
        if isinstance(raw, (int, float)):
            return raw
        try:
            return float(raw)
        except (TypeError, ValueError):
            return None
    if kind in ('array', 'set', 'nodelist', 'htmlcollection'):
        return [remote_value_to_python(item) for item in value.get('value') or []]
    if kind in ('object', 'map'):
        output = {}
        for entry in value.get('value') or []:
            if not isinstance(entry, list) or len(entry) != 2:
                continue
            key, item = entry
            if not isinstance(key, str):
                key = str(remote_value_to_python(key))
            output[key] = remote_value_to_python(item)
        return output
    return value.get('value')


def unpack_fetch_result(result):
    if not isinstance(result, dict):
        raise BrowserFetchError('The browser returned an unreadable archive response.')
    if result.get('error'):
        raise BrowserFetchError(str(result['error']))
    try:
        status = int(result.get('status') or 0)
        body = base64.b64decode(result.get('body') or '', validate=True)
    except (TypeError, ValueError) as exc:
        raise BrowserFetchError('The browser returned a malformed archive response.') from exc
    if not status:
        raise BrowserFetchError('The browser did not expose a response status for this URL.')
    return status, dict(result.get('headers') or {}), body, result.get('finalUrl') or '', bool(result.get('redirected'))


class ChromiumArchiveClient:
    """One temporary page in the integrated Chromium browser."""

    def __init__(self, seed):
        self.seed = seed
        self.pw = None
        self.browser = None
        self.page = None
        self.visible_tab = False
        self.final_url = seed

    async def _page_for_target(self, target):
        for context in self.browser.contexts:
            for page in context.pages:
                session = await context.new_cdp_session(page)
                try:
                    info = await session.send('Target.getTargetInfo')
                finally:
                    await session.detach()
                if info.get('targetInfo', {}).get('targetId') == target:
                    return page
        return None

    async def _open_visible_seed_tab(self):
        server = os.environ.get('MCCODE_SERVER_URL', 'http://127.0.0.1:5123')
        try:
            async with httpx.AsyncClient(base_url=server, timeout=30, trust_env=False) as client:
                response = await client.post('/api/browser/open', json={'new_tab': True, 'url': self.seed},
                                             headers={'X-McCode': '1'})
                if response.is_error:
                    return None
                target = response.json().get('target')
                if not target:
                    return None
                deadline = time.monotonic() + 8
                while time.monotonic() < deadline:
                    page = await self._page_for_target(target)
                    if page is not None:
                        return page
                    await asyncio.sleep(0.2)
                return None
        except (httpx.HTTPError, KeyError, TypeError, ValueError):
            return None

    async def open(self):
        from playwright.async_api import async_playwright, Error as PlaywrightError

        endpoint = os.environ.get('MCCODE_CHROMIUM_CDP', DEFAULT_CHROMIUM_CDP)
        try:
            self.pw = await async_playwright().start()
            self.browser = await self.pw.chromium.connect_over_cdp(endpoint, no_defaults=True, timeout=10000)
            if not self.browser.contexts:
                raise RuntimeError('McCode’s integrated Chromium browser has no automation context.')
            self.page = await self._open_visible_seed_tab()
            self.visible_tab = self.page is not None
            if self.page is None:
                self.page = await self.browser.contexts[0].new_page()
                await self.page.goto(self.seed, wait_until='domcontentloaded', timeout=45000)
            else:
                try:
                    await self.page.wait_for_load_state('domcontentloaded', timeout=15000)
                except Exception:
                    pass
            self.final_url = self.page.url or self.seed
        except Exception as exc:
            await self.close()
            if isinstance(exc, PlaywrightError):
                raise RuntimeError('Open McCode’s integrated Chromium browser before archiving clearnet websites.') from exc
            raise
        return self

    async def fetch(self, url, cap):
        if self.page is None:
            raise BrowserFetchError('The Chromium archive tab is not open.')
        try:
            result = await self.page.evaluate(fetch_expression(url, cap))
        except Exception as exc:
            raise BrowserFetchError(type(exc).__name__) from exc
        return unpack_fetch_result(result)

    async def close(self):
        if self.page is not None and not self.visible_tab:
            try:
                await self.page.close()
            except Exception:
                pass
        self.page = None
        # EmbeddedBrowser uses the same deliberate pattern: stopping the
        # Playwright driver disconnects without closing the user's browser.
        self.browser = None
        if self.pw is not None:
            try:
                await self.pw.stop()
            except Exception:
                pass
        self.pw = None

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        await self.close()


class TorArchiveClient:
    """One temporary tab in the McCode-launched Tor Browser."""

    def __init__(self, seed):
        self.seed = seed
        self.socket = None
        self.context = None
        self.counter = 0
        self.expected_pid = None
        self.final_url = seed
        self.navigation_fallback = False

    @staticmethod
    def endpoint_file():
        root = Path(os.environ.get('MCCODE_ROOT', str(Path(__file__).resolve().parents[2])))
        return root / 'data' / 'tor-bidi-endpoint.json'

    async def _request(self, method, params, timeout=30):
        self.counter += 1
        request_id = self.counter
        await self.socket.send(json.dumps({'id': request_id, 'method': method, 'params': params}))
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(f'Tor Browser did not respond to {method}.')
            message = json.loads(await asyncio.wait_for(self.socket.recv(), remaining))
            if message.get('id') != request_id:
                continue
            if message.get('type') == 'error':
                raise RuntimeError(f"Tor Browser {method}: {message.get('message', message.get('error'))}")
            return message.get('result') or {}

    async def _connect(self):
        endpoint_file = self.endpoint_file()
        try:
            data = json.loads(endpoint_file.read_text(encoding='utf-8'))
            port = int(data['port'])
            if not 1 <= port <= 65535:
                raise ValueError
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise RuntimeError('Open the Tor Browser tab in McCode once so its automation endpoint is available.') from exc
        from websockets.asyncio.client import connect

        self.socket = await connect(f'ws://127.0.0.1:{port}/session', proxy=None,
                                    open_timeout=10, close_timeout=3, max_size=16 * 1024 * 1024)
        session = await self._request('session.new', {'capabilities': {}})
        actual_pid = session.get('capabilities', {}).get('moz:processID')
        if self.expected_pid is not None and actual_pid != self.expected_pid:
            raise RuntimeError('The Tor automation endpoint does not belong to the embedded Tor Browser window.')

    async def _open_integrated_window(self, install):
        server = os.environ.get('MCCODE_SERVER_URL', 'http://127.0.0.1:5123')
        try:
            from mccode import tor_window
            async with httpx.AsyncClient(base_url=server, timeout=8, trust_env=False) as client:
                response = await client.post('/api/tor/open', json={}, headers={'X-McCode': '1'})
                if response.is_error:
                    return None
                deadline = time.monotonic() + 20
                while time.monotonic() < deadline:
                    status = await client.get('/api/browser/status')
                    if status.is_success:
                        window = status.json().get('tor_window')
                        if type(window) is int and await asyncio.to_thread(
                                tor_window.valid_embedded_window, window, install['firefox']):
                            return window
                    await asyncio.sleep(0.3)
        except (httpx.HTTPError, ImportError, OSError, TypeError, ValueError):
            return None
        return None

    async def open(self):
        from mccode import tor_browser
        from mccode.store import config as load_config

        cfg = await asyncio.to_thread(load_config)
        install = await asyncio.to_thread(tor_browser.find_installation, cfg)
        if not install:
            install = await asyncio.to_thread(tor_browser.install_browser, cfg)
        window = await self._open_integrated_window(install)
        if window is not None:
            import win32process
            self.expected_pid = await asyncio.to_thread(win32process.GetWindowThreadProcessId, window)
            self.expected_pid = self.expected_pid[1]
        else:
            status = await asyncio.to_thread(tor_browser.run, cfg, {'action': 'status'})
            if not status.get('browser_running'):
                await asyncio.to_thread(tor_browser.run, cfg, {'action': 'launch'})
        deadline = time.monotonic() + 75
        connected = False
        last_error = None
        while time.monotonic() < deadline and not connected:
            try:
                if self.socket is None:
                    await self._connect()
                connected = await asyncio.to_thread(tor_browser.check_tor_route, tor_browser.DEFAULT_SOCKS_PORT, 6)
            except Exception as exc:
                last_error = exc
                await self._close_socket()
            if not connected:
                await asyncio.sleep(2)
        if not connected:
            raise RuntimeError('Tor Browser did not provide a verified Tor automation session. Complete its connection prompt; if Tor Browser was already open outside McCode, close it once and retry so McCode can enable automation.') from last_error
        try:
            created = await self._request('browsingContext.create', {'type': 'tab'}, timeout=20)
            self.context = created.get('context')
            if not self.context:
                raise RuntimeError('Tor Browser did not create an archive tab.')
            navigated = await self._request('browsingContext.navigate',
                                            {'context': self.context, 'url': self.seed, 'wait': 'interactive'},
                                            timeout=90)
            self.final_url = navigated.get('url') or self.seed
        except Exception:
            await self.close()
            raise
        return self

    async def evaluate(self, expression, timeout=35):
        result = await self._request('script.evaluate', {
            'expression': expression,
            'target': {'context': self.context},
            'awaitPromise': True,
        }, timeout=timeout)
        if result.get('type') == 'exception':
            details = result.get('exceptionDetails') or {}
            text = details.get('text') or details.get('exception', {}).get('value') or 'script failed'
            raise BrowserFetchError(str(text))
        return remote_value_to_python(result.get('result') or {})

    async def _fetch_by_navigation(self, url, cap):
        await self._request('browsingContext.navigate',
                            {'context': self.context, 'url': str(url), 'wait': 'interactive'},
                            timeout=90)
        result = await self.evaluate(navigation_fetch_expression(cap), timeout=35)
        return unpack_fetch_result(result)

    async def fetch(self, url, cap):
        if self.socket is None or not self.context:
            raise BrowserFetchError('The Tor archive tab is not open.')
        if self.navigation_fallback:
            return await self._fetch_by_navigation(url, cap)
        try:
            result = await self.evaluate(fetch_expression(url, cap), timeout=35)
            return unpack_fetch_result(result)
        except BrowserFetchError as exc:
            if 'NetworkError when attempting to fetch resource' not in str(exc):
                raise
            # A site's content-security policy can block JavaScript fetch even
            # when the browser itself is allowed to open the same public URL.
            # Continue in the visible Tor tab and serialize the rendered page.
            self.navigation_fallback = True
            return await self._fetch_by_navigation(url, cap)
        except Exception as exc:
            raise BrowserFetchError(type(exc).__name__) from exc

    async def _close_socket(self):
        if self.socket is not None:
            try:
                await self.socket.close()
            except Exception:
                pass
        self.socket = None

    async def close(self):
        if self.socket is not None:
            if self.context:
                try:
                    await self._request('browsingContext.close', {'context': self.context}, timeout=5)
                except Exception:
                    pass
            try:
                await self._request('session.end', {}, timeout=3)
            except Exception:
                pass
        self.context = None
        await self._close_socket()

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        await self.close()


async def open_archive_client(seed):
    kind = archive_browser_kind(seed)
    client = TorArchiveClient(seed) if kind == 'tor' else ChromiumArchiveClient(seed)
    return await client.open()
