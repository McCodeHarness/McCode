"""Manual end-to-end check against the running native McCode browser.

Uses an isolated local form and fake in-memory credentials. No model calls,
production vault writes, or settings changes. Closes its own test tab.
"""
import asyncio, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch
import httpx
from mccode import desktop_state
from mccode.browser_control import EmbeddedBrowser

class Form(BaseHTTPRequestHandler):
    def do_GET(self):
        html=b'''<!doctype html><title>McCode browser verification</title>
        <h1>McCode local test form</h1>
        <label>Username <input autocomplete="username"></label>
        <label>Password <input type="password"></label>
        <label>Card <input autocomplete="cc-number"></label>
        <label>Name <input autocomplete="name"></label>
        <button onclick="document.querySelector('h1').textContent='Click verified'">Test button</button>'''
        self.send_response(200);self.send_header('Content-Type','text/html');self.end_headers();self.wfile.write(html)
    def log_message(self,*args):pass

async def main():
    local=ThreadingHTTPServer(('127.0.0.1',0),Form)
    threading.Thread(target=local.serve_forever,daemon=True).start()
    url=f'http://127.0.0.1:{local.server_port}'
    browser=EmbeddedBrowser()
    async with httpx.AsyncClient(base_url='http://127.0.0.1:5123',headers={'X-McCode':'1'},timeout=40) as client:
        async def action(**payload):
            response=await client.post('/api/browser/action',json=payload)
            response.raise_for_status();return response.json()
        original=(await client.get('/api/browser/status')).json()['active_target']
        opened=False
        try:
            result=await action(action='new_tab',url=url);opened=True
            assert result['title']=='McCode browser verification',result
            desktop_state.STATE.update((await client.get('/api/browser/status')).json())
            page=await browser.page()
            login={'kind':'password','label':'Test only','url':url,'username':'fixture-user','password':'fixture-secret'}
            with patch('mccode.vault.get',return_value=login):
                filled=await browser.autofill('test-only')
                assert filled['filled']==['password','username'],filled
                assert await page.locator('input[type=password]').input_value()=='fixture-secret'
            card={'kind':'card','label':'Dummy card','number':'4242424242424242','exp_month':'12','exp_year':'2030'}
            with patch('mccode.vault.get',return_value=card):
                assert 'number' in (await browser.autofill('test-only'))['filled']
            with patch('mccode.vault.get',return_value={'kind':'address','label':'Dummy address','name':'Fixture Person'}):
                assert 'name' in (await browser.autofill('test-only'))['filled']
            login['url']='https://example.org'
            with patch('mccode.vault.get',return_value=login):
                try:await browser.autofill('test-only');raise AssertionError('Origin mismatch was accepted')
                except ValueError:pass
            result=await action(action='click',selector='button')
            assert 'Click verified' in result['content']
            screenshot=await action(action='screenshot')
            assert screenshot['image_url'].startswith('data:image/png;base64,')
            print('PASS: native Chromium tab, snapshot, click, screenshot, password/card/address autofill, origin check.')
        finally:
            await browser.close()
            if opened:await action(action='close_tab')
            if original:await action(action='switch_tab',target=original)
            local.shutdown()

if __name__=='__main__':asyncio.run(main())
