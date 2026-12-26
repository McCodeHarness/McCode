"""Exercise live progress rendering and reload using synthetic provider events."""
import json
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
URL = 'http://127.0.0.1:5139'


def main():
    with socket.socket() as probe:
        probe.bind(('127.0.0.1', 5139))
    proc = subprocess.Popen(
        [sys.executable, '-m', 'uvicorn', 'mccode.server:app', '--port', '5139', '--lifespan', 'off'],
        cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    events = []
    chat = {'id': 'progress-ui-check', 'title': 'Progress check', 'messages': [],
            'events': events, 'queue': {'items': []}}
    try:
        for _ in range(100):
            try:
                if httpx.get(URL, timeout=1).is_success:
                    break
            except httpx.HTTPError:
                pass
            time.sleep(.1)
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={'width': 1100, 'height': 850})
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))

            def api(route):
                path = route.request.url.split('/api', 1)[1]
                value = {'/config': {'profiles': [], 'workspace': 'Fixture'}, '/runs': [],
                         '/chats': [chat | {'revision': 1}], '/chats/progress-ui-check': chat}.get(path, {})
                route.fulfill(json=value)

            page.route('**/api/**', api)
            page.add_init_script("localStorage.setItem('mccode-chat','progress-ui-check');localStorage.removeItem('mccode-run');")
            page.goto(URL)
            page.wait_for_function("typeof progressEvent==='function'")
            agent = 'h2:qa:baseline'
            def send(event):
                event = {'agent': agent} | event
                events.append(event)
                page.evaluate('(e)=>progressEvent(e)', event)

            send({'type': 'delta', 'id': 'm1', 'content': 'Checking '})
            send({'type': 'delta', 'id': 'm1', 'content': 'go '})
            send({'type': 'delta', 'id': 'm1', 'content': 'go '})
            assert page.locator('.progress-text').inner_text() == 'Checking go go '
            send({'type': 'message', 'id': 'm1', 'content': 'Checking the files.'})
            send({'type': 'tool_start', 'id': 't1', 'tool': 'read_file', 'arguments': json.dumps({'path': 'src/game.js'})})
            send({'type': 'tool_result', 'id': 't1', 'tool': 'read_file', 'result': {'content': 'File contents checked'}})
            send({'type': 'message', 'id': 'm2', 'content': 'The file is valid.'})
            assert page.locator('.progress-text').count() == 2
            assert 'src/game.js' in page.locator('.progress-tool summary').inner_text()
            page.locator('.progress-tool summary').click()
            assert 'File contents checked' in page.locator('.progress-tool pre').nth(1).inner_text()
            before = page.locator('.progress-card').count()
            page.evaluate("progressEvent({agent:'McCode',type:'message',content:'main'});progressEvent({agent:'h2',type:'usage'});")
            assert page.locator('.progress-card').count() == before
            page.reload()
            page.locator('.progress-text').first.wait_for()
            assert page.locator('.progress-text').all_inner_texts() == ['Checking the files.', 'The file is valid.']
            assert 'src/game.js' in page.locator('.progress-tool summary').inner_text()
            assert not errors, errors
            output = ROOT / 'data/harness2/validation/live-progress.png'
            output.parent.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(output))
            print(json.dumps({'ok': True, 'screenshot': str(output), 'checks': [
                'repeated streaming chunks', 'separate messages', 'tool path and result',
                'main message deduplication', 'reload persistence', 'no browser errors']}))
            browser.close()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


if __name__ == '__main__':
    main()
