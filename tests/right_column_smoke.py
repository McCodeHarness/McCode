"""Verify native right-column chat list ordering and cross-view selection."""
import asyncio
from playwright.async_api import async_playwright

BASE='http://127.0.0.1:5125'

async def main():
    async with async_playwright() as p:
        browser=await p.chromium.launch(headless=True)
        context=await browser.new_context(viewport={'width':1500,'height':900})
        workspace=await context.new_page()
        await workspace.goto(BASE+'/?desktop=1')
        await workspace.wait_for_function('window.mcWorkspaceReady===true')
        async def create(title):
            return await workspace.evaluate('''async title=>{const r=await fetch('/api/run',{method:'POST',headers:{'Content-Type':'application/json','X-McCode':'1'},body:JSON.stringify({message:title,profile:'fixture'})});if(!r.ok)throw Error(await r.text());return r.json()}''',title)
        first=await create('Right column chat A')
        second=await create('Right column chat B')
        await workspace.evaluate('id=>{localStorage.setItem("mccode-chat",id);window.dispatchEvent(new StorageEvent("storage",{key:"mccode-chat",newValue:id}))}',first['chat_id'])
        await workspace.wait_for_function("document.querySelector('#title').textContent==='Right column chat A'")
        chats=await context.new_page()
        await chats.goto(BASE+'/?desktop=1&right=chats')
        await chats.wait_for_function('document.querySelectorAll(".right-chat-item").length>=2')
        assert await chats.locator('html').evaluate("e=>e.classList.contains('right-rail-mode')")
        assert (await chats.locator('.right-chat-item').first.get_attribute('data-chat-id'))==second['chat_id']
        await chats.locator('.right-chat-item').first.click()
        await workspace.wait_for_function("document.querySelector('#title').textContent==='Right column chat B'")
        slow_request_started=asyncio.Event()
        async def delay_first_chat(route):
            if route.request.url.endswith('/api/chats/'+first['chat_id']):
                slow_request_started.set()
                await asyncio.sleep(.5)
            await route.continue_()
        await workspace.route('**/api/chats/*',delay_first_chat)
        await chats.locator(f'.right-chat-item[data-chat-id="{first["chat_id"]}"]').click()
        await asyncio.wait_for(slow_request_started.wait(),timeout=2)
        await chats.locator(f'.right-chat-item[data-chat-id="{second["chat_id"]}"]').click()
        await workspace.wait_for_function("document.querySelector('#title').textContent==='Right column chat B'")
        await asyncio.sleep(.6)
        assert await workspace.locator('#title').text_content()=='Right column chat B'
        third=await create('Right column chat C')
        await workspace.evaluate("()=>localStorage.setItem('mccode-chat-list-updated',String(Date.now()))")
        await chats.wait_for_function('id=>!!document.querySelector(`[data-chat-id="${id}"]`)',arg=third['chat_id'])
        assert (await chats.locator('.right-chat-item').first.get_attribute('data-chat-id'))==third['chat_id']
        print('Right-column smoke passed: activity ordering, cross-view selection, latest-click wins, and live list refresh.')
        await browser.close()

if __name__=='__main__':asyncio.run(main())
