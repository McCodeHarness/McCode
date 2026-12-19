"""End-to-end Workbench Show Me recorder journey using a loopback backend."""
from __future__ import annotations

import asyncio
import importlib.util
import json
import shutil
import socket
import sys
import tempfile
import threading
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
from contextlib import asynccontextmanager
from pathlib import Path

from playwright.sync_api import sync_playwright

FAKE_ORIGIN = 'http://127.0.0.1:48991'
FAKE_HOST = '127.0.0.1:48991'
CONTENT_TYPES = {
    '.js': 'application/javascript; charset=utf-8',
    '.mjs': 'application/javascript; charset=utf-8',
    '.css': 'text/css; charset=utf-8',
    '.html': 'text/html; charset=utf-8',
    '.json': 'application/json; charset=utf-8',
    '.map': 'application/json; charset=utf-8',
    '.svg': 'image/svg+xml',
    '.png': 'image/png',
    '.jpg': 'image/jpeg',
    '.jpeg': 'image/jpeg',
    '.webp': 'image/webp',
    '.ico': 'image/x-icon',
    '.txt': 'text/plain; charset=utf-8',
    '.woff': 'font/woff',
    '.woff2': 'font/woff2',
}
ADD_TARGET_CANDIDATES = (
    (0.21, 0.45), (0.22, 0.48), (0.20, 0.43), (0.24, 0.46),
    (0.18, 0.47), (0.27, 0.44), (0.22, 0.51), (0.16, 0.45),
)
NAME_TARGET_CANDIDATES = (
    (0.25, 0.45), (0.22, 0.48), (0.28, 0.44), (0.20, 0.46),
    (0.32, 0.45), (0.24, 0.50), (0.18, 0.43), (0.35, 0.48),
)
CONFIRM_TARGET_CANDIDATES = (
    (0.47, 0.45), (0.51, 0.48), (0.43, 0.44), (0.55, 0.46),
    (0.50, 0.42), (0.40, 0.48), (0.60, 0.45), (0.47, 0.51),
)


class JourneyFailure(Exception):
    pass


class Artifacts:
    def __init__(self):
        self.dir = Path(tempfile.mkdtemp(prefix='journeyqa-'))
        self.keep = False

    def cleanup(self):
        if not self.keep:
            shutil.rmtree(self.dir, ignore_errors=True)


class BackendServer:
    def __init__(self, app, uvicorn, port):
        self.port = port
        self.url = f'http://127.0.0.1:{port}'
        config = uvicorn.Config(
            app,
            host='127.0.0.1',
            port=port,
            log_level='error',
            access_log=False,
        )
        self.server = uvicorn.Server(config)
        self.ready = threading.Event()
        self.error = None
        self.thread = threading.Thread(target=self._run, name='journeyqa-uvicorn', daemon=True)

    def _run(self):
        try:
            asyncio.run(self._serve())
        except BaseException:
            self.error = traceback.format_exc()
        finally:
            self.ready.set()

    async def _serve(self):
        serve_task = asyncio.create_task(self.server.serve())
        while not self.server.started:
            if serve_task.done():
                exc = serve_task.exception()
                if exc is not None:
                    raise exc
                raise RuntimeError('uvicorn exited before startup completed')
            await asyncio.sleep(0.02)
        self.ready.set()
        await serve_task

    def start(self, timeout=8):
        self.thread.start()
        if not self.ready.wait(timeout):
            self.server.should_exit = True
            self.server.force_exit = True
            self.thread.join(1)
            raise TimeoutError(f'uvicorn did not open {self.url} within {timeout}s')
        if self.error:
            raise RuntimeError(f'uvicorn failed to start on {self.url}\n{self.error[-2500:]}')

    def stop(self, timeout=8):
        if not self.thread.is_alive():
            return
        self.server.should_exit = True
        self.thread.join(timeout)
        if self.thread.is_alive():
            self.server.force_exit = True
            self.thread.join(2)
        if self.thread.is_alive():
            raise RuntimeError(f'uvicorn did not stop within {timeout + 2}s')


def unused_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


def load_showme(staged):
    module_path = staged / 'mccode' / 'showme.py'
    if module_path.is_file():
        spec = importlib.util.spec_from_file_location('journeyqa_showme', module_path)
        if spec is None or spec.loader is None:
            raise RuntimeError(f'Could not load backend module spec for {module_path}')
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        try:
            spec.loader.exec_module(module)
        except Exception as exc:
            sys.modules.pop(spec.name, None)
            raise RuntimeError(f'Could not import {module_path}: {exc}') from exc
        return module
    try:
        import showme
        return showme
    except Exception as exc:
        raise RuntimeError(f'Could not import the staged showme backend: {exc}') from exc


def start_backend(showme):
    if not hasattr(showme, 'router') or not hasattr(showme, 'shutdown'):
        raise RuntimeError('The staged showme module does not expose router and shutdown.')
    try:
        import uvicorn
        from fastapi import FastAPI
    except ImportError as exc:
        raise RuntimeError(f'FastAPI and uvicorn must already be installed: {exc}') from exc

    @asynccontextmanager
    async def lifespan(_app):
        try:
            yield
        finally:
            await showme.shutdown()

    app = FastAPI(lifespan=lifespan)
    app.include_router(showme.router)
    server = BackendServer(app, uvicorn, unused_port())
    server.start()
    return server


def remember(items, text, limit=30):
    if len(items) < limit:
        items.append(text)


def smoke_config():
    return dict(
        workspace='C:/fixture',
        providers=[dict(id='p', name='Example', base_url='https://example.invalid/')],
        profiles=[dict(id='a', name='Test', model='x', provider='p')],
        default_profile='a',
        mcp_servers={},
        context_chars=80000,
        max_tokens=1000,
    )


def smoke_payloads(config):
    return {
        'api/config': config,
        'api/runs': [],
        'api/chats': [],
        'api/mcp/status': {'servers': {}},
        'api/missions': [],
        'api/bot-roster': {
            'bots': [
                dict(
                    id=str(i),
                    name='Bot ' + str(i),
                    role='developer',
                    instructions='demo',
                    model_profile_id='a',
                    allowed_builtin_tools=['bot_computer'],
                    allowed_mcp_servers=[],
                    is_manager=False,
                )
                for i in range(3)
            ],
            'assignments': [
                dict(
                    id='test' + str(i),
                    bot_id='0',
                    bot_name='Bot 0',
                    chat_id='fixture',
                    task='Run frontend tests in widget.py',
                    result='Tests passed' if i % 2 else 'Test failure',
                    status='completed' if i % 2 else 'failed',
                    created_at='2026-12-01T14:00:00Z',
                    updated_at='2026-12-01T14:01:00Z',
                )
                for i in range(4)
            ],
        },
        'api/skills': [],
        'api/profiles/health': {'profiles': {}},
        'api/files': {'entries': []},
        'api/mobile/devices': [],
        'api/terminal/state': {'events': []},
    }


def fulfill_show_me(route, backend_url, preview_log, opener):
    body = route.request.post_data or '{}'
    action = 'unknown'
    try:
        action = str(json.loads(body).get('action', 'unknown'))
    except Exception:
        pass
    request = urllib.request.Request(
        backend_url + '/api/show-me',
        data=body.encode('utf-8'),
        headers={'Content-Type': 'application/json'},
        method='POST',
    )
    try:
        with opener.open(request, timeout=15) as response:
            status = response.getcode()
            payload = response.read()
            content_type = response.headers.get_content_type()
    except urllib.error.HTTPError as exc:
        status = exc.code
        payload = exc.read()
        content_type = exc.headers.get_content_type() if exc.headers else 'application/json'
    except Exception as exc:
        status = 502
        content_type = 'application/json'
        payload = json.dumps({
            'detail': 'journeyqa could not reach the loopback show-me backend: ' + str(exc)
        }).encode('utf-8')

    entry = {'action': action, 'status': status}
    try:
        decoded = json.loads(payload.decode('utf-8'))
        if isinstance(decoded, dict):
            for key in ('id', 'seq', 'path', 'detail', 'closed', 'kind', 'label', 'selector'):
                if key in decoded:
                    value = decoded[key]
                    entry[key] = value[:180] if isinstance(value, str) else value
    except Exception:
        entry['body'] = payload[:180].decode('utf-8', 'replace')
    preview_log.append(entry)
    route.fulfill(status=status, body=payload, content_type=content_type)


def make_route_handler(web_root, backend_url, preview_log, route_errors):
    web = web_root.resolve()
    config = smoke_config()
    payloads = smoke_payloads(config)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def handle(route):
        try:
            request = route.request
            parsed = urllib.parse.urlsplit(request.url)
            if parsed.scheme != 'http' or parsed.netloc.lower() != FAKE_HOST:
                remember(route_errors, f'aborted off-origin request: {request.url[:180]}')
                route.abort()
                return
            path = urllib.parse.unquote(parsed.path.lstrip('/'))
            if path == 'api/show-me':
                fulfill_show_me(route, backend_url, preview_log, opener)
                return
            if path.startswith('api/'):
                if path == 'api/config/harness2':
                    try:
                        config['h2_enabled'] = request.post_data_json['enabled']
                    except Exception:
                        pass
                route.fulfill(json=payloads.get(path, {}))
                return
            relative = path.removeprefix('static/') or 'index.html'
            file = (web / relative).resolve()
            if file.is_file() and file.is_relative_to(web):
                route.fulfill(
                    path=file,
                    content_type=CONTENT_TYPES.get(file.suffix.lower(), 'application/octet-stream'),
                )
            else:
                remember(route_errors, f'no staged asset for /{path}')
                route.abort()
        except Exception as exc:
            remember(route_errors, f'route handler failed for {route.request.url}: {exc}')
            try:
                route.fulfill(
                    status=500,
                    body='journeyqa route error',
                    content_type='text/plain; charset=utf-8',
                )
            except Exception:
                pass

    return handle


def input_in_label(root, label):
    control = root.locator('label', has_text=label).locator('input').first
    control.wait_for(state='visible')
    return control


def wait_recorded(tool, count):
    tool.get_by_text(f'{count} recorded steps', exact=False).wait_for(state='visible', timeout=7000)


def inspect_summary(preview_log):
    rows = []
    for entry in [item for item in preview_log if item.get('action') == 'inspect'][-6:]:
        rows.append({key: entry[key] for key in ('status', 'kind', 'label', 'detail') if key in entry})
    return rows


def find_target(page, tool, preview_log, candidates, kind, label):
    image = tool.locator('img[alt="Captured viewport"]').first
    image.wait_for(state='visible', timeout=16000)
    image.evaluate("e=>e.scrollIntoView({block:'center',inline:'center'})")
    page.wait_for_timeout(30)
    box = image.bounding_box()
    if not box or box['width'] < 20 or box['height'] < 20:
        raise AssertionError('Captured preview image has no usable dimensions.')
    viewport = page.viewport_size or {'width': 1366, 'height': 820}
    for x, y in candidates:
        click_x = box['x'] + box['width'] * x
        click_y = box['y'] + box['height'] * y
        if not (0 <= click_x < viewport['width'] and 0 <= click_y < viewport['height']):
            continue
        before = len(preview_log)
        page.mouse.click(click_x, click_y)
        deadline = time.monotonic() + 1.2
        response = None
        while time.monotonic() < deadline:
            for entry in preview_log[before:]:
                if entry.get('action') == 'inspect':
                    response = entry
                    break
            if response is not None:
                break
            page.wait_for_timeout(25)
        if response is None:
            continue
        if (
            response.get('status') == 200
            and response.get('kind') == kind
            and label.lower() == str(response.get('label', '')).lower()
        ):
            perform = tool.get_by_role('button', name='Perform & record', exact=True)
            perform.wait_for(state='visible', timeout=2500)
            return perform
    raise AssertionError(
        f'Could not bind {kind} target "{label}" in the preview. Recent inspect results: '
        + json.dumps(inspect_summary(preview_log), ensure_ascii=False)
    )


def run_journey(browser, web_root, backend_url, artifacts):
    preview_log = []
    browser_errors = []
    route_errors = []
    failed_requests = []
    context = browser.new_context(
        viewport={'width': 1366, 'height': 820},
        service_workers='block',
        accept_downloads=False,
    )
    page = context.new_page()
    page.set_default_timeout(4000)

    def console(msg):
        if msg.type == 'error' and 'Failed to load' not in msg.text:
            remember(browser_errors, 'console: ' + msg.text[:240])

    def request_failed(request):
        try:
            detail = request.failure
            if callable(detail):
                detail = detail()
        except Exception as exc:
            detail = exc
        remember(failed_requests, f'{request.method} {request.url} :: {detail}'[:300])

    page.on('pageerror', lambda err: remember(browser_errors, 'pageerror: ' + str(err)[:240]))
    page.on('console', console)
    page.on('requestfailed', request_failed)
    context.route('**/*', make_route_handler(web_root, backend_url, preview_log, route_errors))

    step = 'load fake frontend'
    try:
        page.goto(FAKE_ORIGIN + '/', wait_until='domcontentloaded', timeout=6000)
        page.wait_for_function("document.querySelector('#profile').value==='a'", timeout=4000)

        step = 'open Workbench'
        page.click('#mcWorkbench')
        workbench = page.locator('dialog[open][aria-label="Workbench"]')
        workbench.locator('.tile').first.wait_for(state='visible')

        step = 'open Show Me recorder'
        workbench.get_by_role('searchbox').fill('show me recorder')
        page.wait_for_timeout(30)
        tiles = workbench.locator('.tile')
        if tiles.count() != 1:
            raise AssertionError(f'Expected exactly one Show Me recorder tile, found {tiles.count()}.')
        tiles.first.locator('button').first.click()
        tool = workbench.locator('.tool')
        tool.wait_for(state='visible')

        step = 'open synthetic DEMO preview'
        tool.get_by_role('button', name='Try sample app', exact=True).click()

        step = 'record Add teammate click'
        perform = find_target(page, tool, preview_log, ADD_TARGET_CANDIDATES, 'click', 'Add teammate')
        perform.click()
        wait_recorded(tool, 1)

        step = 'record Demo name fill'
        perform = find_target(page, tool, preview_log, NAME_TARGET_CANDIDATES, 'fill', 'Demo name')
        input_in_label(tool, 'Synthetic value').fill('Alex QA')
        perform.click()
        wait_recorded(tool, 2)

        step = 'record Send invite click'
        perform = find_target(page, tool, preview_log, CONFIRM_TARGET_CANDIDATES, 'click', 'Send invite')
        perform.click()
        wait_recorded(tool, 3)

        step = 'record Invite sent assertion'
        input_in_label(tool, 'Visible text').fill('Invite sent')
        tool.get_by_role('button', name='Verify text', exact=True).click()
        wait_recorded(tool, 4)
        tool.get_by_text('4 · assert · Invite sent', exact=True).wait_for(state='visible')

        step = 'finish take'
        tool.get_by_role('button', name='Finish take', exact=True).click()
        tool.get_by_text('Take selected.', exact=False).wait_for(state='visible', timeout=7000)

        step = 'review recording in Take editor'
        tool.get_by_role('button', name='Review recording', exact=True).click()
        for text in ('1 · click', '2 · fill', '3 · click', '4 · assert'):
            tool.get_by_text(text, exact=True).wait_for(state='visible')

        step = 'verify backend interaction sequence'
        bad = [entry for entry in preview_log if entry.get('status') != 200]
        if bad:
            raise AssertionError('show-me backend returned errors: ' + json.dumps(bad, ensure_ascii=False))
        actions = [str(entry.get('action')) for entry in preview_log]
        if (
            not actions
            or actions[0] != 'open'
            or actions[-1] != 'close'
            or actions.count('inspect') < 3
            or actions.count('click') != 2
            or actions.count('fill') != 1
            or actions.count('assert') != 1
        ):
            raise AssertionError('Unexpected show-me interaction sequence: ' + json.dumps(actions))
        if browser_errors:
            raise AssertionError('Browser errors: ' + ' | '.join(browser_errors[-5:]))
        step = 'replay a deliberately failing assertion'
        tool.get_by_label('expected',exact=True).fill('Missing state QA')
        tool.get_by_role('button',name='Save as take',exact=True).click()
        page.evaluate("McLab.open('recorder-3')")
        tool.get_by_role('button',name='Run replay',exact=True).click()
        tool.get_by_role('button',name='Draft bot repair mission',exact=True).click(timeout=18000)
        step = 'verify mission draft, no auto launch'
        fields=tool.locator('textarea')
        fields.nth(2).wait_for(timeout=5000)
        tasks=fields.evaluate_all('fields=>fields.map(f=>f.value)')
        assert len(tasks)==3 and 'Missing state QA' in tasks[0] and 'data:image' not in str(tasks)
        assert 'failedAt":4' in tasks[2], tasks[2][-300:]
        print('PASS failed assertion opened reproduce, repair and verify assignments')

        print('PASS Show Me recorder journey: synthetic DEMO click/fill/click plus visible-text assertion; take verified in editor.')
    except Exception as exc:
        artifacts.keep = True
        try:
            screenshot_path = artifacts.dir / 'failure.png'
            page.screenshot(path=screenshot_path, full_page=True, timeout=1500)
            screenshot = str(screenshot_path)
        except Exception as shot_exc:
            screenshot = f'unavailable: {shot_exc}'
        try:
            dialog_text = page.locator('dialog[open][aria-label="Workbench"]').first.inner_text(timeout=700)
        except Exception:
            dialog_text = ''
        diagnostics = {
            'stage': step,
            'error': f'{type(exc).__name__}: {exc}',
            'traceback': traceback.format_exc(),
            'backend': backend_url,
            'screenshot': screenshot,
            'preview_proxy': preview_log,
            'browser_errors': browser_errors,
            'route_errors': route_errors,
            'failed_requests': failed_requests,
            'workbench_text_tail': dialog_text[-4000:],
        }
        try:
            (artifacts.dir / 'diagnostics.json').write_text(json.dumps(diagnostics, indent=2), 'utf8')
        except Exception:
            pass
        error_text = str(exc).strip()
        if len(error_text) > 500:
            error_text = error_text[:500] + '...'
        lines = [
            f'JourneyQA failed during "{step}": {type(exc).__name__}: {error_text}',
            f'Artifacts: {artifacts.dir}',
            'show-me proxy interactions (newest last):\n' + json.dumps(preview_log[-8:], indent=2, ensure_ascii=False),
        ]
        if browser_errors:
            lines.append('Browser errors: ' + ' | '.join(browser_errors[-4:]))
        if route_errors:
            lines.append('Route errors: ' + ' | '.join(route_errors[-4:]))
        if failed_requests:
            lines.append('Failed requests: ' + ' | '.join(failed_requests[-4:]))
        if dialog_text:
            lines.append('Workbench text tail:\n' + dialog_text[-1200:])
        raise JourneyFailure('\n'.join(lines)) from exc
    finally:
        try:
            context.close()
        except Exception:
            pass


def main():
    artifacts = Artifacts()
    server = None
    result = 0
    try:
        root = Path(__file__).resolve().parent
        staged = root.parents[1]
        web_root = staged / 'web'
        if str(staged) not in sys.path:
            sys.path.insert(0, str(staged))
        if not (web_root / 'index.html').is_file():
            raise RuntimeError(
                f'Expected staged web root at {web_root} with index.html; '
                'run journeyqa.py next to smoke.py in the release staging layout.'
            )
        showme = load_showme(staged)
        server = start_backend(showme)
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(channel='chrome', headless=True, timeout=15000)
            except Exception as exc:
                raise RuntimeError(
                    'Could not launch headless Chrome with channel="chrome". '
                    'Chrome must already be installed. Cause: ' + str(exc)
                ) from exc
            try:
                run_journey(browser, web_root, server.url, artifacts)
            finally:
                try:
                    browser.close()
                except Exception:
                    pass
    except JourneyFailure as exc:
        print(exc, file=sys.stderr)
        result = 1
    except Exception as exc:
        artifacts.keep = True
        try:
            (artifacts.dir / 'journeyqa-error.txt').write_text(traceback.format_exc(), 'utf8')
        except Exception:
            pass
        print(
            f'JourneyQA setup failed: {type(exc).__name__}: {exc}\nArtifacts: {artifacts.dir}',
            file=sys.stderr,
        )
        result = 1
    if server is not None:
        try:
            server.stop()
        except Exception as exc:
            print(f'JourneyQA backend cleanup failed: {exc}', file=sys.stderr)
            result = 1
    artifacts.cleanup()
    return result


if __name__ == '__main__':
    raise SystemExit(main())



