from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser=p.chromium.launch()
    page=browser.new_page()
    page.goto('http://127.0.0.1:5123/')
    page.wait_for_function('window.mcWorkspaceReady === true')
    result=page.evaluate('''()=>{
      restoreErrors([{type:'error',message:'Workspace exceeds snapshot cap (5000 files / 314572800 bytes)',timestamp:'2026-11-01T12:55:00Z'}]);
      const saved=!document.querySelector('#labNote').classList.contains('error'),retained=document.querySelectorAll('.error-record').length===1,time=document.querySelector('.error-record time')?.dateTime;
      persistentError({type:'error',message:'Fixture newly received error',timestamp:'2026-11-01T13:30:00Z'});
      return {saved,retained,time,live:document.querySelector('#labNote').classList.contains('error')};
    }''')
    assert result=={'saved':True,'retained':True,'time':'2026-11-01T12:55:00.000Z','live':True},result
    browser.close()
print('Saved error history passed: old issues retained with timestamps without current alert; newly received failures still alert.')
