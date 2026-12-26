"""UI regression against the isolated fixture server; no model/API calls."""
import asyncio,json
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(headless=True)
        context=await b.new_context(viewport={'width':1600,'height':900})
        page=await context.new_page()
        await page.goto('http://127.0.0.1:5125/')
        await page.wait_for_function('window.mcWorkspaceReady===true && !!window.mcSessionArtifacts')
        desktop_chat=await context.new_page()
        await desktop_chat.goto('http://127.0.0.1:5125/?desktop=1')
        await desktop_chat.wait_for_function('!!window.mcSessionArtifacts')
        assert not await desktop_chat.locator('#activity').is_visible()
        assert not await desktop_chat.locator('#activityExpand').is_visible()
        changes_page=await context.new_page()
        await changes_page.goto('http://127.0.0.1:5125/?desktop=1&right=changes')
        await changes_page.wait_for_function('!!window.mcSessionArtifacts && !!document.querySelector("#activity")')
        assert not await changes_page.locator('aside').is_visible()
        assert await changes_page.locator('#activity').is_visible()
        prompt=page.locator('#prompt')
        await prompt.fill('One line')
        one=(await prompt.bounding_box())['height']
        await prompt.fill('One\nTwo\nThree\nFour')
        four=(await prompt.bounding_box())['height']
        await prompt.fill('One\nTwo\nThree\nFour\nFive\nSix')
        six=(await prompt.bounding_box())['height']
        assert four>one and abs(six-four)<2
        assert await prompt.evaluate('(e)=>getComputedStyle(e).overflowY')=='auto'
        await prompt.fill('')
        assert abs((await prompt.bounding_box())['height']-one)<2
        await page.evaluate('''()=>{
            mcCrossDeviceSync.stop();document.body.classList.remove('activity-collapsed');
            mcSessionArtifacts.reset('artifact-qa');
            mcSessionArtifacts.event({type:'tool_start',id:'write',tool:'write_file',arguments:{path:'C:/fixture/qa/edited.py'}});
            mcSessionArtifacts.event({type:'tool_result',id:'write',tool:'write_file',result:{written:'C:/fixture/qa/edited.py'}});
            mcSessionArtifacts.event({type:'tool_result',tool:'terminal',result:{modified_files:['C:/fixture/qa/terminal-edit.txt'],output:'SECRET_TERMINAL_TRANSCRIPT'}});
            mcSessionArtifacts.event({type:'tool_result',tool:'read_file',result:{path:'C:/fixture/qa/only-read.txt'}});
            mcSessionArtifacts.event({type:'tool_start',id:'failed',tool:'write_file',arguments:{path:'C:/fixture/qa/failed.txt'}});
            mcSessionArtifacts.event({type:'tool_result',id:'failed',tool:'write_file',result:{error:'failed'}});
            mcSessionArtifacts.load('artifact-qa',[],[]);
            mcSessionArtifacts.event({type:'source_access',tool:'read_file',arguments:{path:'C:/fixture/qa/source.py'}});
            mcSessionArtifacts.event({type:'agent_start',child:'artifact-audit'});
            mcSessionArtifacts.event({type:'agent_done',child:'artifact-audit',state:'completed'});
            mcSessionArtifacts.message('assistant',Array.from({length:40},(_,i)=>'https://example.test/session/'+i).join(String.fromCharCode(10)));
            mcSessionArtifacts.message('user',[{type:'image_url',image_url:{url:'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jVZkAAAAASUVORK5CYII='}}]);
        }''')
        await page.wait_for_timeout(300)
        await page.wait_for_function('document.querySelectorAll("#events .artifact-link").length===43',timeout=2000)
        await changes_page.wait_for_function('document.querySelectorAll("#events .artifact-link").length===43',timeout=2000)
        assert await changes_page.locator('.artifact-file .artifact-item').count()==2
        assert 'artifact-audit done' in await changes_page.locator('.change-agents').inner_text()
        assert 'source.py' in await changes_page.locator('.change-sources').inner_text()
        assert await page.locator('.artifact-file .artifact-item').count()==2
        assert await page.locator('.artifact-image img').count()==1
        assert await page.locator('.change-count').inner_text()=='1 done'
        assert 'artifact-audit done' in await page.locator('.change-agents').inner_text()
        assert 'source.py' in await page.locator('.change-sources').inner_text()
        assert await page.locator('.artifact-source').count()==1
        assert await page.locator('.artifact-agents').count()==1
        assert 'SECRET_TERMINAL_TRANSCRIPT' not in await page.locator('#activity').inner_text()
        assert 'only-read.txt' not in await page.locator('#activity').inner_text()
        assert 'failed.txt' not in await page.locator('#activity').inner_text()
        await desktop_chat.evaluate("mcSessionArtifacts.event({type:'source_access',tool:'read_file',arguments:{path:'C:/fixture/qa/live-desktop-source.py'}})")
        await changes_page.wait_for_function("document.querySelector('#activity').innerText.includes('live-desktop-source.py')")
        await desktop_chat.evaluate("window.__openedArtifact='';window.editFile=path=>{window.__openedArtifact=path}")
        await changes_page.locator('.artifact-file .artifact-link').filter(has_text='edited.py').click()
        await desktop_chat.wait_for_function("window.__openedArtifact==='C:/fixture/qa/edited.py'")
        await page.locator('#events').evaluate('(e)=>e.scrollTop=e.scrollHeight')
        await page.locator('#activityTop').wait_for(state='visible')
        rect=await page.locator('#activityCollapse').bounding_box()
        assert rect and 0<=rect['y']<900
        await page.locator('#activityTop').click()
        assert await page.locator('#events').evaluate('(e)=>e.scrollTop')==0
        await page.locator('.change-sources-title').click()
        await page.wait_for_function("Math.abs(document.querySelector('.artifact-source').getBoundingClientRect().top-document.querySelector('#events').getBoundingClientRect().top)<3")
        await page.locator('.change-subagents').click()
        await page.wait_for_function("()=>{const list=document.querySelector('#events').getBoundingClientRect(),section=document.querySelector('.artifact-agents').getBoundingClientRect();return section.bottom>list.top&&section.top<list.bottom}")
        await page.locator('#activityTop').click()
        assert await page.locator('#events').evaluate('(e)=>e.scrollTop')==0
        await page.evaluate("mcSessionArtifacts.message('assistant','https://example.test/late-arrival')")
        await page.wait_for_timeout(100)
        assert await page.locator('#events').evaluate('(e)=>e.scrollTop')==0
        expanded_width=await page.locator('#activity').evaluate('(e)=>e.getBoundingClientRect().width')
        await page.locator('#activityCollapse').click()
        assert await page.locator('#activity').is_visible()
        collapsed_width=await page.locator('#activity').evaluate('(e)=>e.getBoundingClientRect().width')
        assert 0<collapsed_width<=60 and collapsed_width<expanded_width/2
        assert await page.locator('#activityCollapse').get_attribute('aria-label')=='Expand right column'
        assert await page.locator('#activityExpand').count()==0
        await page.locator('#activityCollapse').click()
        assert await page.locator('#activity').is_visible()
        restored_width=await page.locator('#activity').evaluate('(e)=>e.getBoundingClientRect().width')
        assert abs(restored_width-expanded_width)<3
        await page.screenshot(path='data/session-artifacts-controls-qa.png')
        await page.evaluate("mcSessionArtifacts.reset('different-chat')")
        assert await page.locator('.artifact-item').count()==0
        await changes_page.wait_for_function('document.querySelectorAll(".artifact-item").length===0')
        print(json.dumps({'ok':True,'checks':['edited files only','terminal edits included without transcript','links and images','subagent and source summaries','live artifact sync into the shared desktop Changes tab','Changed files open in the main editor through the shared panel','summary controls jump to matching details','same-chat load retains files','session isolation','pinned collapse control','Top remains at top during updates','collapse and reopen']}))
        await b.close()

if __name__=='__main__':asyncio.run(main())
