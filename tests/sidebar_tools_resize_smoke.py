import asyncio
from pathlib import Path
from playwright.async_api import async_playwright


async def main():
    source = Path('web/app.js').read_text('utf-8')
    start = source.index('(function initSidebarToolsResize(){')
    end = source.index('\nasync function refreshChats()', start)
    resize_script = source[start:end]
    styles = Path('web/style.css').read_text('utf-8')
    html = '''<aside style="height:720px;width:245px;padding:14px 18px;display:flex;flex-direction:column">
      <div style="height:52px;flex:none"></div><div style="height:70px;flex:none"></div>
      <div style="height:120px;flex:none"></div><div style="height:36px;flex:none"></div>
      <div style="height:86px;flex:none"></div>
      <div id="sidebarToolsResize" class="sidebar-tools-resize" role="separator" aria-orientation="horizontal" aria-label="Resize tools section below Paid Model" aria-valuemin="96" aria-valuemax="520" aria-valuenow="220" tabindex="0"></div>
      <div id="sidebarTools" class="sidebar-bottom"><div style="height:600px">Scrollable tools list</div></div>
    </aside>'''
    async with async_playwright() as p:
        browser = await p.chromium.launch(channel='chrome', headless=True)
        page = await browser.new_page(viewport={'width': 800, 'height': 720})
        # Start from a document with no app globals; set_content keeps the
        # current JavaScript realm and would otherwise redeclare app's `$`.
        await page.goto('http://127.0.0.1:5123/api/health')
        await page.set_content(html)
        await page.add_style_tag(content=styles)
        await page.add_script_tag(content="const $=s=>document.querySelector(s);" + resize_script)
        await page.wait_for_timeout(30)
        handle = page.locator('#sidebarToolsResize')
        tools = page.locator('#sidebarTools')
        initial = await tools.evaluate('(e)=>e.getBoundingClientRect().height')
        assert initial >= 96
        handle_box = await handle.bounding_box()
        x = handle_box['x'] + handle_box['width'] / 2
        y = handle_box['y'] + handle_box['height'] / 2
        await page.mouse.move(x, y)
        await page.mouse.down()
        await page.mouse.move(x, y - 72, steps=6)
        await page.mouse.up()
        enlarged = await tools.evaluate('(e)=>e.getBoundingClientRect().height')
        assert enlarged >= initial + 50, (initial, enlarged)
        assert await handle.get_attribute('aria-valuenow') == str(round(enlarged))
        saved = await page.evaluate("localStorage.getItem('mccode-sidebar-tools-height-v1')")
        assert saved == str(round(enlarged))
        await handle.focus()
        await page.keyboard.press('ArrowDown')
        reduced = await tools.evaluate('(e)=>e.getBoundingClientRect().height')
        assert reduced < enlarged
        await handle.dblclick()
        reset = await tools.evaluate('(e)=>e.getBoundingClientRect().height')
        assert reset >= 200
        assert await handle.get_attribute('aria-valuetext') == f'{round(reset)} pixels of tools visible'
        await browser.close()
        print('Sidebar tools resize check passed: drag upward/downward, keyboard resizing, live ARIA values, saved preference, and double-click reset.')


asyncio.run(main())
