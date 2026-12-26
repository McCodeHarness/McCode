import asyncio,os,tempfile,threading,socket
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import uvicorn,httpx
from playwright.async_api import async_playwright
from tools.file_crawler.server import create_app
from tools.file_crawler import server

class FakeCrawler:
 def __init__(self,store,config):self.status={};self.config=config
 async def run(self,stop):await stop.wait()
async def main():
 with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
  app=create_app(Path(temp));app.state.manager.save(app.state.manager.config|{'terms':['saved primary query']});app.state.manager.save_profile()
  sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
  srv=uvicorn.Server(uvicorn.Config(app,log_level='error'));thread=threading.Thread(target=lambda:srv.run(sockets=[sock]),daemon=True);thread.start()
  for _ in range(100):
   if srv.started:break
   await asyncio.sleep(.05)
  async with async_playwright() as p:
   b=await p.chromium.launch(channel='chrome',headless=True)
   a=await b.new_page();await a.goto(f'http://127.0.0.1:{port}/new')
   await a.wait_for_function("document.getElementById('terms').value==='saved primary query'")
   second=await b.new_page();await second.goto(f'http://127.0.0.1:{port}/new')
   await second.wait_for_function("document.getElementById('botLabel').textContent.startsWith('Crawler ')")
   assert a.url!=second.url
   for field in ('terms','file_name','extensions','web_text','start_date','end_date','spreadsheet_url','credentials_path','google_account','repeat_seconds','search_provider','date_policy'):
    assert await second.locator('#'+field).input_value()=='',field
   await second.locator('#terms').fill('secondary query')
   await second.locator('#save').click();await second.wait_for_function("document.getElementById('notification').textContent==='Shared settings profile saved.'")
   assert await a.locator('#terms').input_value()=='saved primary query'
   assert app.state.manager.profile_path.exists()
   assert __import__('json').loads(app.state.manager.profile_path.read_text())['terms']==['secondary query']
   assert (await second.request.get(second.url+'api/export.csv')).status==200
   await b.close()
  srv.should_exit=True;await asyncio.to_thread(thread.join,10)
 print('Real browser verified: unique bot URLs, saved first form, fully blank second form, scoped API/export, and one shared profile without changing first bot.')
asyncio.run(main())
