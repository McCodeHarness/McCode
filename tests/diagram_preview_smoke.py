from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser=p.chromium.launch()
    page=browser.new_page(viewport={'width':1200,'height':900})
    errors=[]
    page.on('pageerror',lambda error:errors.append(str(error)))
    page.route('**/diagram-fixture',lambda route:route.fulfill(content_type='text/html',body='<div id="conversation"><div class="code-block"><div class="code-block-head"><span class="code-block-lang">mermaid</span></div><pre><code></code></pre></div></div>'))
    page.goto('http://127.0.0.1:5123/diagram-fixture')
    page.locator('code').evaluate('(node)=>node.textContent="flowchart LR\\nA[Draft] --> B[Review] --> C[Send]"')
    page.add_style_tag(url='http://127.0.0.1:5123/static/diagram-preview.css')
    page.add_script_tag(url='http://127.0.0.1:5123/static/diagram-preview.js')
    page.locator('.diagram-preview-button').click()
    page.frame_locator('.diagram-preview iframe').locator('svg').wait_for()
    assert page.locator('.diagram-preview iframe').get_attribute('sandbox')==''
    assert 'Review' in page.frame_locator('.diagram-preview iframe').locator('body').inner_text()
    assert 'flowchart LR' in page.locator('.code-block code').inner_text()
    page.evaluate("document.querySelector('.code-block code').textContent='not a valid diagram'")
    page.locator('.diagram-preview-button').click()
    page.wait_for_function("document.querySelector('.diagram-preview').textContent.includes('Preview unavailable')")
    assert page.locator('.code-block code').inner_text()=='not a valid diagram'
    assert errors==[],errors
    browser.close()
print('Diagram preview passed: local Mermaid SVG rendering, sandbox isolation, preserved source, malformed diagram recovery.')
