from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser=p.chromium.launch()
    page=browser.new_page(viewport={'width':1100,'height':850})
    errors=[]
    page.on('pageerror',lambda error:errors.append(str(error)))
    page.goto('http://127.0.0.1:5123/')
    page.wait_for_function('window.mcWorkspaceReady === true')
    page.locator('#prompt').fill('Preserve my existing task')
    page.locator('#skillsBtn').click()
    page.locator('.skill-library-card').first.wait_for()
    assert page.locator('.skill-library-card').count()>20
    page.locator('[data-group=seo]').click()
    assert page.locator('.skill-library-card h3').filter(has_text='seo-audit').count()==1
    page.locator('[aria-label="Search installed skills"]').fill('not-a-real-skill-9376')
    assert page.locator('.skill-library-card').count()==0
    page.locator('[data-group=all]').click()
    page.locator('[aria-label="Search installed skills"]').fill('impeccable')
    page.locator('.skill-library-card',has=page.locator('h3',has_text='impeccable')).first.locator('button').click()
    assert 'Preserve my existing task' in page.locator('#prompt').input_value()
    assert 'Use the impeccable skill' in page.locator('#prompt').input_value()
    assert page.locator('#library').get_attribute('open') is None
    assert errors==[],errors
    browser.close()
print('Skill library passed: real installed catalog, category and text filters, empty results, skill request preparation, existing draft preserved.')
