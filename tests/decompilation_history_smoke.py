"""Read-only browser smoke with all analysis API calls intercepted."""
import json
from playwright.sync_api import sync_playwright


with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={'width': 480, 'height': 850})
    errors, writes = [], []
    state = {'workspace': 'C:/FixtureProject', 'missing': False, 'polls': 0}
    job = {'id': 'fixture-analysis', 'binary': 'C:/FixtureProject/example.apk', 'tool': 'apktool', 'status': 'analyzing', 'started_at': '2026-11-01T12:00:00Z'}
    page.on('pageerror', lambda error: errors.append(str(error)))
    def route(r):
        path = r.request.url
        if r.request.method != 'GET':
            writes.append(path)
            return r.abort()
        if '/files?' in path:
            return r.fulfill(json={'workspace': state['workspace'], 'path': state['workspace'], 'parent': '', 'items': []})
        if '/jobs/' in path:
            state['polls'] += 1
            if state['missing']:
                return r.fulfill(status=404, json={'detail': 'Job not found'})
            return r.fulfill(json={**job, 'status': 'complete', 'source': 'AndroidManifest.xml', 'log': 'fixture'})
        return r.fulfill(json={'ready': True, 'apk_tool': {'ready': True, 'gui': True}})
    page.route('**/api/decompilation/**', route)
    page.goto('http://127.0.0.1:5123/static/decompilation.html')
    page.wait_for_function("workspaceRoot === 'C:/FixtureProject'")
    page.evaluate('(job)=>{rememberAnalysis(job);restoreAnalysisHistory()}', job)
    page.wait_for_function("document.querySelector('#source').textContent === 'AndroidManifest.xml'")
    assert page.locator('#analysisHistory button').count() == 1
    assert 'apktool' in page.locator('#analysisHistory').inner_text()
    assert page.locator('#apktoolGui').is_visible()
    page.reload()
    page.locator('#analysisHistory button').wait_for()
    page.locator('#analysisHistory button').click()
    page.wait_for_function("document.querySelector('#source').textContent === 'AndroidManifest.xml'")
    assert page.locator('#download').is_hidden()
    state['missing'] = True
    page.locator('#analysisHistory button').click()
    page.wait_for_function("document.querySelector('#jobStatus').textContent.includes('no longer retained')")
    count = state['polls']
    page.wait_for_timeout(2200)
    assert state['polls'] == count
    state['workspace'] = 'C:/AnotherFixtureProject'
    page.reload()
    page.wait_for_function("workspaceRoot === 'C:/AnotherFixtureProject'")
    assert page.locator('#analysisHistory').is_hidden()
    assert errors == [] and writes == [], (errors, writes)
    browser.close()
print('Analysis history passed: reconnect, reload, APK preservation, expired job recovery, project isolation, no analysis writes.')
