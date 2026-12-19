from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser=p.chromium.launch()
    page=browser.new_page(viewport={'width':1100,'height':850})
    errors=[]
    page.on('pageerror',lambda error:errors.append(str(error)))
    page.goto('http://127.0.0.1:5123/')
    page.wait_for_function('window.mcWorkspaceReady === true')
    source='## A clear plan\n\n1. Inspect **source**\n2. Verify `result`\n\n| Item | State |\n|---|---|\n| API | Ready |\n\n```python\nprint("<literal>")\n```\n\n[Docs](https://example.com)\n\n<img src=x onerror="window.__richAttack=true"><script>window.__richAttack=true</script>[Bad](javascript:alert(1))'
    page.evaluate('(text)=>{message("assistant",text).id="richFixture";message("user","## Keep **my text** literal").id="literalFixture"}',source)
    root=page.locator('#richFixture')
    assert root.locator('h2').inner_text()=='A clear plan'
    assert root.locator('ol li').count()==2
    assert root.locator('table td').count()==2
    assert root.locator('.code-block code').inner_text()=='print("<literal>")\n'
    assert root.locator('a[href="https://example.com"]').get_attribute('rel')=='noopener noreferrer'
    assert root.locator('script,img,[onerror],a[href^="javascript:"]').count()==0
    assert page.evaluate('window.__richAttack !== true')
    assert page.locator('#literalFixture .body').inner_text()=='## Keep **my text** literal'
    assert errors==[],errors
    browser.close()
print('Rich responses passed: headings, lists, tables, literal fenced code, safe links, malicious markup removed, user text unchanged.')
