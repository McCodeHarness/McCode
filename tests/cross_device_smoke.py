"""Manual UI regression against tests.ui_fixture_server on port 5125; no paid calls."""
import asyncio,json
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser=await p.chromium.launch(headless=True)
        desktop=await browser.new_page()
        phone_context=await browser.new_context()
        await phone_context.add_cookies([{'name':'mccode_phone','value':'fixture-pairing-token','url':'http://127.0.0.1:5126'}])
        phone=await phone_context.new_page()
        errors=[]
        for page in (desktop,phone):page.on('pageerror',lambda error:errors.append(str(error)))
        await desktop.goto('http://127.0.0.1:5125/?desktop=1')
        await phone.goto('http://127.0.0.1:5126/McCode/')
        for page in (desktop,phone):await page.wait_for_function('window.mcWorkspaceReady===true')
        await desktop.evaluate('mcCrossDeviceSync.poll()')
        # Local instructions and their model/tool events must never look remote.
        await desktop.locator('#prompt').fill('slow Local instruction')
        await desktop.locator('#send').click()
        await desktop.wait_for_timeout(3500)
        assert await desktop.locator('#crossDeviceNotice').count()==0
        assert 'receiving instruction remotely from phone' not in await desktop.locator('#status span').inner_text()
        await desktop.wait_for_function('!busy',timeout=16000)
        await phone.wait_for_function('!busy && document.querySelector("#conversation").innerText.includes("Verified fixture response: slow Local instruction")',timeout=16000)
        # The actual paired gateway must deliver desktop work back to the phone.
        await phone.evaluate('mcCrossDeviceSync.stop()')
        await phone.locator('#prompt').fill('Preserve phone draft')
        await desktop.locator('#prompt').fill('PC catchup while phone is away')
        await desktop.locator('#send').click()
        await desktop.wait_for_function('!busy',timeout=16000)
        await phone.evaluate('mcCrossDeviceSync.start()')
        await phone.wait_for_function('document.querySelector("#conversation").innerText.includes("Verified fixture response: PC catchup while phone is away")',timeout=8000)
        assert await phone.locator('#prompt').input_value()=='Preserve phone draft'
        await phone.locator('#prompt').fill('')
        await phone.locator('#newBtn2').click()
        await phone.locator('#prompt').fill('slow Cross-device first message')
        await phone.locator('#send').click()
        await desktop.wait_for_function('busy && document.querySelector("#conversation").innerText.includes("Cross-device first message")',timeout=8000)
        first=await desktop.evaluate('chatId')
        assert await desktop.locator('#status span').inner_text()=='receiving instruction remotely from phone'
        await desktop.wait_for_timeout(2600)
        assert await desktop.evaluate('busy')
        assert await desktop.locator('#status span').inner_text()!='receiving instruction remotely from phone'
        assert await desktop.locator('#crossDeviceNotice').count()==0
        await desktop.wait_for_function('!busy',timeout=16000)
        await phone.wait_for_function('!busy',timeout=16000)
        assert await desktop.locator('.message.user').count()==1
        assert await desktop.locator('.message.assistant').count()==1
        await desktop.locator('#prompt').fill('Keep my local draft')
        await phone.locator('#newBtn2').click()
        await phone.locator('#prompt').fill('slow Cross-device second message')
        await phone.locator('#send').click()
        await desktop.locator('#crossDeviceNotice button').wait_for(timeout=7000)
        assert await desktop.evaluate('chatId')==first
        assert await desktop.locator('#prompt').input_value()=='Keep my local draft'
        await desktop.locator('#crossDeviceNotice button').click()
        await desktop.wait_for_function('busy && document.querySelector("#conversation").innerText.includes("Cross-device second message")',timeout=7000)
        await desktop.wait_for_function('!busy',timeout=16000)
        await phone.wait_for_function('!busy',timeout=16000)
        await desktop.evaluate('(id)=>loadChat(id)',first)
        assert await desktop.locator('#prompt').input_value()=='Keep my local draft'
        await desktop.locator('#prompt').fill('')
        # Opening the phone after PC work has finished must catch up on startup.
        await phone.evaluate('mcCrossDeviceSync.stop()')
        await desktop.locator('#prompt').fill('PC update before phone reopen')
        await desktop.locator('#send').click()
        await desktop.wait_for_function('!busy',timeout=16000)
        await phone.reload()
        await phone.wait_for_function('window.mcWorkspaceReady===true && document.querySelector("#conversation").innerText.includes("Verified fixture response: PC update before phone reopen")',timeout=8000)
        assert not errors,errors
        print(json.dumps({'ok':True,'checks':['real paired phone gateway','PC commands and replies update phone','phone catches up after idle and reopening','phone draft preserved','local instructions never show remote status or reload notices','phone status clears while model continues working','phone run automatically appears on desktop','live stream attaches without resubmission','no duplicate messages','draft protected during remote update','manual open preserves saved local draft'],'errors':errors}))
        await browser.close()

if __name__=='__main__':asyncio.run(main())
