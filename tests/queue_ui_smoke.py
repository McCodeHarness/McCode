import asyncio
from pathlib import Path
from playwright.async_api import async_playwright

async def main():
    source=Path('web/app.js').read_text('utf-8')
    styles=Path('web/style.css').read_text('utf-8')
    queue=source[source.index('let queueSnapshot='):source.index("$('#steer').onclick=()=>submitFollowup('steer');")+len("$('#steer').onclick=()=>submitFollowup('steer');")]
    setup="""
const $=s=>document.querySelector(s),el=(tag,text,cls)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e};
let chatId='fixture',busy=true,kaggleBusy=false;const isKaggleSelected=()=>false;const toast=msg=>{window.error=msg},status=msg=>{window.statusText=msg};
window.backend={paused:false,items:[{id:1,message:'A',kind:'queue',profile:'main'},{id:2,message:'B',kind:'queue',profile:'worker'}]};window.calls=[];
async function api(url,v){if(!v)return structuredClone(window.backend);window.calls.push(v);if(v.action==='merge'){const src=backend.items.find(x=>x.id===v.source_id),dst=backend.items.find(x=>x.id===v.target_id);dst.message=v.target_message+'\\n\\n'+v.source_message;backend.items=backend.items.filter(x=>x!==src)}if(v.action==='pause')backend.paused=true;if(v.action==='resume')backend.paused=false;if(v.action==='steer_next')backend.items.find(x=>x.id===v.id).kind='steer';return structuredClone(backend)}
"""
    async with async_playwright() as p:
        b=await p.chromium.launch(channel='chrome',headless=True);page=await b.new_page(viewport={'width':360,'height':800})
        await page.set_content('<div style="max-width:420px;margin:18px auto"><div id="chatQueue"></div><textarea id="prompt"></textarea><button id="steer">Steer</button></div>')
        await page.add_style_tag(content=styles)
        await page.add_style_tag(content='body{display:block;padding:12px;background:#110e13} #chatQueue{width:100%;box-sizing:border-box}')
        await page.add_script_tag(content=setup+queue)
        backend=await page.evaluate('''()=>window.backend={paused:true,items:[{id:1,message:'Refactor model recovery so a failed request can be retried without losing its draft.',kind:'queue',profile:'main'},{id:2,message:'Add a clear summary of tool activity and files changed before the agent finishes.',kind:'queue',profile:'worker'}]}''')
        await page.evaluate('renderQueue(structuredClone(backend))')
        assert await page.locator('.queue-message-preview').count()==2
        assert await page.locator('.queue-message-preview').first.is_visible()
        assert await page.locator('.queue-kind').all_text_contents()==['Queued next','Queued next']
        assert await page.locator('#chatQueue').evaluate('(e)=>e.scrollWidth<=e.clientWidth')
        assert await page.locator('#chatQueue').evaluate('(e)=>e.scrollHeight<=e.clientHeight')
        for card in await page.locator('.queue-item').all():
            box=await card.bounding_box();assert box['x']>=0 and box['x']+box['width']<=360
        Path('temp').mkdir(exist_ok=True)
        await page.screenshot(path='temp/queue-deck-mobile.png')
        await page.locator('#chatQueue .queue-header button').click()
        await page.wait_for_function("backend.paused===false")
        assert await page.locator('.queue-header').inner_text()== 'UP NEXT\nReady · 2 messages\nPause queue'
        assert await page.locator('.queue-message-preview').all_text_contents()==['Refactor model recovery so a failed request can be retried without losing its draft.','Add a clear summary of tool activity and files changed before the agent finishes.']
        assert not await page.locator('#chatQueue textarea[data-queue-id]').first.is_visible()
        for index,value in enumerate(('Edited A','Edited B')):
            editor=page.locator('.queue-item').nth(index).locator('.queue-item-editor')
            await editor.locator('summary').click()
            await editor.locator('textarea').fill(value)
            await editor.locator('summary').click()
        await page.locator('#chatQueue').evaluate('(e)=>e.scrollTop=0')
        await page.locator('.queue-drag-handle').first.drag_to(page.locator('.queue-item').nth(1))
        await page.wait_for_function('backend.items.length===1',timeout=3000)
        assert await page.locator('.queue-message-preview').text_content()=='Edited B\n\nEdited A'
        await page.locator('#steer').click();await page.wait_for_function("backend.items[0].kind==='steer'")
        assert await page.locator('#chatQueue').is_hidden()
        assert await page.evaluate("calls.find(call=>call.action==='steer_next').id")==2
        await b.close()
        print('Browser queue check passed: real drag/drop combines target then source, unsaved edits survive, empty Steer promotes that message.')
asyncio.run(main())
