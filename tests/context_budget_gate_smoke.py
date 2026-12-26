from playwright.sync_api import sync_playwright
from pathlib import Path
import sys,re,json
def run(web):
 config=dict(workspace='C:/fixture',providers=[dict(id='p',name='Example',base_url='https://example.invalid/')],profiles=[dict(id='a',name='Test',model='x',provider='p')],default_profile='a',mcp_servers={},context_chars=80000,max_tokens=1000)
 def route(r):
  url=r.request.url.split('?')[0].split('127.0.0.1:48991/')[-1]
  if url.startswith('api/'):
   if url=='api/config/harness2':config['h2_enabled']=r.request.post_data_json['enabled']
   return r.fulfill(json={'api/config':config,'api/runs':[],'api/chats':[],'api/mcp/status':{'servers':{}},'api/bot-roster':{'bots':[]},'api/skills':[],'api/profiles/health':{'profiles':{}},'api/files':{'entries':[]},'api/mobile/devices':[],'api/terminal/state':{'events':[]}}.get(url,{}))
  file=web/(url.removeprefix('static/') or 'index.html')
  if file.is_file() and file.resolve().is_relative_to(web.resolve()):return r.fulfill(path=file,content_type={'.js':'application/javascript; charset=utf-8','.css':'text/css','.html':'text/html; charset=utf-8'}.get(file.suffix))
  r.abort()
 p=browser.new_page()
 p.on('pageerror', lambda err:print('error',str(err)[:100]))
 p.route('**/*',route)
 p.goto('http://127.0.0.1:48991/')
 p.wait_for_function("document.querySelector('#profile').value==='a'")
 result=p.evaluate("""async()=>{
  cfg.providers=[{id:'p',base_url:'https://api.experientiallabs.ai/v1'}];
  cfg.profiles=[{id:'a',provider:'p',model:'deepseek-v4.1-flash-1214',name:'Test',max_tokens:10000000},
   {id:'b',provider:'p',model:'other',context_tokens:64000,max_tokens:1000}];
  const select=$('#profile');select.add(new Option('Smaller','b'));
  ctxChars=7400000;ctxStats.images=2;ctxRender();
  const first=$('#ctxLabel').textContent;
  select.value='b';select.dispatchEvent(new Event('change'));
  const second=$('#ctxLabel').textContent;
  select.value='a';select.dispatchEvent(new Event('change'));
  const windows=[ctxWindow(),ctxInputEstimate()];
  const sent=[];
  api=async (path,payload)=>{if(path==='/run'||path.endsWith('/messages'))sent.push(payload.mode||'send');return {queued:false,kind:'steer',chat_id:'test',run_id:'1'}};
  verifyChatWorkspace=async()=>true;workspaceTaskApproval=async()=>false;ensureRunpodReadyForRequest=async()=>true;
  connectRun=()=>{};refreshChats=async()=>{};chatId='test';
  for(let i=0;i<3;i++){running(i===2);$('#prompt').value='request '+i;await send()}
  return [first,second,windows,sent,!!$('#contextBudgetGate')]
 }""")
 print(web,result)
 assert '1.05M' in result[0] and '64k' in result[1] and result[2]==[1048576,1858192]
 assert result[3]==['send','send','steer'] and not result[4]
 p.close()
with sync_playwright() as api:
 browser=api.chromium.launch(channel='chrome',headless=True)
 run(Path(__file__).resolve().parents[1]/'web')
 browser.close()
