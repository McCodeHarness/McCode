from playwright.sync_api import sync_playwright
from pathlib import Path
import sys,re,json
def run(web):
 config=dict(workspace='C:/fixture',providers=[dict(id='p',name='Example',base_url='https://example.invalid/')],profiles=[dict(id='a',name='Test',model='x',provider='p')],default_profile='a',mcp_servers={},context_chars=80000,max_tokens=1000)
 def route(r):
  url=r.request.url.split('?')[0].split('127.0.0.1:48991/')[-1]
  if url.startswith('api/'):
   if url=='api/config/harness2':config['h2_enabled']=r.request.post_data_json['enabled']
   return r.fulfill(json={'api/config':config,'api/runs':[],'api/chats':[],'api/mcp/status':{'servers':{}},'api/missions':[],'api/bot-roster':{'bots':[dict(id=str(i),name='Bot '+str(i),role='developer',instructions='demo',model_profile_id='a',allowed_builtin_tools=['bot_computer'],allowed_mcp_servers=[],is_manager=False) for i in range(3)],'assignments':[dict(id='test'+str(i),bot_id='0',bot_name='Bot 0',chat_id='fixture',task='Run frontend tests in widget.py',result='Tests passed' if i%2 else 'Test failure',status='completed' if i%2 else 'failed',created_at='2026-12-01T14:00:00Z',updated_at='2026-12-01T14:01:00Z') for i in range(4)]},'api/skills':[],'api/profiles/health':{'profiles':{}},'api/files':{'entries':[]},'api/mobile/devices':[],'api/terminal/state':{'events':[]}}.get(url,{}))
  file=web/(url.removeprefix('static/') or 'index.html')
  if file.is_file() and file.resolve().is_relative_to(web.resolve()):return r.fulfill(path=file,content_type={'.js':'application/javascript; charset=utf-8','.css':'text/css','.html':'text/html; charset=utf-8'}.get(file.suffix))
  r.abort()
 p=browser.new_page(viewport={'width':1366,'height':820})
 errors=[];p.on('pageerror',lambda err:errors.append(str(err)[:180]));p.on('console',lambda msg:errors.append(msg.text[:180]) if msg.type=='error' and 'Failed to load' not in msg.text else None)
 p.route('**/*',route)
 p.goto('http://127.0.0.1:48991/')
 p.wait_for_function("document.querySelector('#profile').value==='a'")
 p.set_default_timeout(4000)
 p.click('#mcWorkbench')
 p.wait_for_selector('dialog[open] .tile')
 tools=p.evaluate('McLab.list()')
 Path('tools.json').write_text(json.dumps(tools),'utf8');print('Found',len(tools),'errors',errors)
 assert len(tools)==len({t['id'] for t in tools})
 out=Path.cwd()
 print(p.locator('dialog[open] .tile').first.evaluate('e=>[e.getRootNode().styleSheets.length,getComputedStyle(e).position,e.getRootNode().constructor.name]'));p.screenshot(path=out/'overview.png')
 p.evaluate("""()=>{chatId='fixture';const fallback=api;api=async(path,...args)=>path==='/chats/fixture'?{id:'fixture',title:'project A',messages:[{role:'user',content:'Never change widget.py. What is its value?'},{role:'assistant',content:'I will inspect widget.py.'},{role:'user',content:'Always change widget.py and add a test.'}],events:[{type:'tool',tool:'read_file',arguments:{path:'widget.py'}}]}:fallback(path,...args)}""")
 results={}
 for t in tools:
  id=t['id']
  if len(sys.argv)>1 and not any(id.startswith(k) for k in sys.argv[1:]):continue
  errors.clear()
  p.evaluate("id=>McLab.open(id)",id)
  p.wait_for_timeout(30)
  root=p.locator('dialog[open] .tool')
  if id=='training-3':root.locator('select').first.select_option(index=1)
  data=root.evaluate("""r=>({buttons:[...r.querySelectorAll('button')].map(b=>b.textContent.trim()).slice(0,30),inputs:r.querySelectorAll('input,textarea,select').length,overflow:r.scrollWidth-r.clientWidth})""")
  samples=root.get_by_role('button',name=re.compile('demo|example|sample',re.I))
  if samples.count():
   samples.first.evaluate('b=>b.click()')
   p.wait_for_timeout(30)
   data['demo']=True
  actions=root.get_by_role('button')
  data['afterButtons']=actions.all_text_contents()[:14]
  safe=re.compile('^(assign sprint|prioritize|design wiring|search donor|analy[sz]e|compare|run(?!pod)|scan|calculate|estimate|create packets|pack messages|plan capacity|distill|build |infer|simulate|generate|detect|compute|evaluate|trace|visuali[sz]e|parse|validate|preview|measure|resolve graph|refresh analysis|reconcile|project |find |score|cluster|render|check |forecast|explore|group |rank|inspect|profile|map |calculate)',re.I)
  for b in actions.all()[:15]:
   if b.count() and safe.match(b.inner_text().strip()) and b.is_enabled():
    data['action']=b.inner_text().strip()
    b.evaluate('b=>b.click()')
    p.wait_for_timeout(60)
    break
  data['output']=root.evaluate("""r=>[r.innerText.slice(-250),[...r.querySelectorAll('textarea[readonly]')].map(a=>a.value.slice(0,120)),r.scrollWidth-r.clientWidth]""")
  data['text']=root.inner_text()[:260]
  data['errors']=list(errors)
  results[id]=data
  if errors or 'Unable to open tool.' in data['text'] or not data['buttons']:print(id,data)
  if len(sys.argv)>1:p.screenshot(path=out/(id+'.png'))
 (out/'smoke.json').write_text(json.dumps(results,indent=2),'utf8')
 assert all(not v['errors'] and 'Unable to open tool.' not in v['text'] and v['buttons'] for v in results.values())
 p.evaluate("""()=>{const fallback=api;window.reads=[];api=async(path,...args)=>{
 if(path.startsWith('/files?'))return {path:'C:/fixture',parent:'C:/',entries:[{name:'safe.py',path:'C:/fixture/safe.py',directory:false}]};
 if(path.startsWith('/file?')){reads.push(path);return {content:'print(3)'}}
 return fallback(path,...args)}}""")
 d=p.locator('dialog[open]')
 d.get_by_role('button',name='Project files',exact=True).click()
 d.get_by_text('safe.py',exact=True).first.click()
 d.get_by_role('button',name='Done',exact=True).click()
 assert p.evaluate('reads.length')==0
 p.evaluate("""()=>{McLab.register({id:'fixture',title:'Mock',tools:[{id:'pick',title:'pick',description:'mock',mount:async(root,c)=>{window.selected=await c.files();window.fixture=c;root.textContent='fixture loaded'}}]});McLab.open('pick')}""")
 p.wait_for_function('window.fixture!==undefined')
 assert p.evaluate('selected')==[dict(path='safe.py',content='print(3)')]
 p.evaluate("()=>{chatId='different';fixture.put('wrong destination')}")
 assert not p.locator('#prompt').input_value()
 p.evaluate("()=>{chatId='fixture';document.querySelector('#prompt').value='start';fixture.put('good')}")
 assert p.locator('#prompt').input_value()=='start\n\ngood'
 assert not p.locator('#mcWorkbench').is_hidden()
 p.click('#mcWorkbench')
 assert d.get_by_role('button',name='Project files',exact=True).count()==1
 d.get_by_role('searchbox').fill('fault lines')
 assert d.locator('.tile').count()==1
 d.locator('.tile .star').click()
 d.get_by_role('button',name='★  Pinned').click()
 assert d.locator('.tile').count()==1
 d.locator('.tile button').first.click()
 d.get_by_role('button',name='Load example').click()
 d.get_by_role('button',name='Keep later').first.click()
 d.get_by_role('button',name='Send to composer').click()
 assert p.locator('#prompt').input_value().startswith('start\n\ngood\n\n')
 assert not p.evaluate("busy")
 p.keyboard.press('Control+k')
 p.locator('#commandSearch').fill('fault lines')
 p.locator('#commandResults .command-option').filter(has_text='Fault lines').first.click()
 d.locator('.tool').wait_for()
 p.keyboard.press('Escape')
 assert not d.count()
 print('PASS selection, destination guard, draft append, pins, search, palette, Escape')


 p.close()
with sync_playwright() as api:
 browser=api.chromium.launch(channel='chrome',headless=True)
 run(Path(__file__).resolve().parents[2]/'web')
 browser.close()








