from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser=p.chromium.launch()
    page=browser.new_page(viewport={'width':1100,'height':850})
    page.goto('http://127.0.0.1:5123/')
    page.wait_for_function('window.mcWorkspaceReady === true')
    text='## Inspect\n\nRead the project.\n\n## Implement\n\n```python\nprint("ready")\n```\n\n### Verify\n\nRun focused checks.'
    page.evaluate('(text)=>{message("assistant",text).id="outlineFixture";message("assistant","## Short answer\\nNo outline needed.").id="shortFixture"}',text)
    root=page.locator('#outlineFixture')
    root.locator('.answer-navigator').wait_for()
    assert root.locator('.answer-section-link').count()==3
    assert page.locator('#shortFixture .answer-navigator').count()==0
    assert root.locator('.body .answer-navigator').count()==0
    assert root.locator('.body .code-block code').inner_text()=='print("ready")\n'
    root.locator('.answer-navigator summary').click()
    root.locator('.answer-section-link').last.click()
    assert page.evaluate('document.activeElement.textContent')=='Verify'
    assert root.locator('[aria-current=location]').count()==1
    page.evaluate('document.querySelector("#outlineFixture .body h3").textContent="Verify again"')
    page.wait_for_function('document.querySelectorAll("#outlineFixture .answer-section-link")[2].textContent.includes("Verify again")')
    assert root.locator('.answer-navigator').count()==1
    browser.close()
print('Answer navigator passed: heading index, precise jump/focus, short-answer omission, body and code preservation, index refresh without duplication.')
