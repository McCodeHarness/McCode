from playwright.sync_api import sync_playwright
from pathlib import Path
import sys,re,json,subprocess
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
 out=Path.cwd()
 def short(err):return str(err).replace('\n',' ')[:220]
 def jscheck(src):
  tmp=out/'.exportqa-check.js'
  tmp.write_text(src,encoding='utf8')
  try:
   r=subprocess.run(['node','--check',str(tmp)],capture_output=True,text=True,timeout=10)
   return '' if r.returncode==0 else short((r.stderr or r.stdout or 'node --check failed').strip())
  except Exception as e:return short(e)
  finally:
   try:tmp.unlink()
   except OSError:pass
 def inspect(file,text):
  if file.endswith('.js'):parts=[('download',text)]
  elif file.endswith('.html'):
   if not re.search(r'<!doctype\s+html',text,re.I):return 'missing HTML doctype'
   if re.search(r'<script\b[^>]*\bsrc\s*=',text,re.I):return 'external script reference'
   parts=[('inline script '+str(i+1),m.group(1)) for i,m in enumerate(re.finditer(r'<script\b[^>]*>(.*?)</script\s*>',text,re.I|re.S))]
   if not parts and tool=='playable-5' and '<img' in text and 'data:image/' in text:return ''
   if not parts:return 'no inline scripts found'
  else:return 'not a standalone HTML/JS export'
  for label,src in parts:
   if not src.strip():return label+' is empty'
   err=jscheck(src)
   if err:return label+': '+err
  return ''
 def hit(root,label):
  q=root.get_by_role('button',name=label,exact=True)
  if not q.count():return 'missing button'
  try:
   q.first.click();p.wait_for_timeout(50);return ''
  except Exception as e:return short(e)
 def grab(root,label):
  q=root.get_by_role('button',name=label,exact=True)
  if not q.count():return None,'missing button'
  try:
   with p.expect_download(timeout=3000) as waiting:q.first.click()
   d=waiting.value;failure=d.failure()
   if failure:return None,short(failure)
   art=dict(file=d.suggested_filename,text=Path(d.path()).read_text(encoding='utf8',errors='replace'))
   p.wait_for_timeout(20)
   return art,''
  except Exception as e:return None,short(e)
 cases=[
  ('playable-1',['Load example'],['Export standalone HTML']),
  ('playable-2',['Load example'],['Export standalone HTML']),
  ('playable-3',['Load example branches'],['Export branching HTML']),
  ('playable-4',['Load example'],['Export self-playing HTML']),
  ('playable-5',['Load example'],['Export printable HTML']),
  ('fabric-1',['Load example'],['Download reducer.js','Download reducer.test.js']),
  ('fabric-2',['Load example'],['Download single-file HTML form']),
  ('fabric-5',['Load example'],['Download chat prototype HTML']),
  ('remix-1',['Load example'],['Export standalone HTML']),
  ('remix-2',['Load example'],['Export participant kit']),
  ('remix-3',['Load example'],['Export offline challenge']),
  ('remix-4',['Load example'],['Export release page']),
  ('remix-5',['Load example'],['Export presentation']),
  ('storymap-4',['Load example demonstrations','Extract repeated motifs','Generate Playwright page object'],['Download journey-primitives.js'])]
 results=[]
 def record(tool,button,file,error):
  row=dict(tool=tool,button=button,file=file,error=error);results.append(row)
  if error:print('FAIL',tool,'|',button,'|',error)
 for tool,setup,exports in cases:
  errors.clear()
  try:
   p.evaluate("id=>McLab.open(id)",tool)
   p.wait_for_selector('dialog[open] .tool')
   p.wait_for_timeout(60)
  except Exception as e:
   record(tool,'open','',short(e));continue
  root=p.locator('dialog[open] .tool')
  for label in setup:
   err=hit(root,label)
   if err:record(tool,label,'',err)
  for label in exports:
   art,err=grab(root,label)
   if art and not err:err=inspect(art['file'],art['text'])
   record(tool,label,art['file'] if art else '',err)
  if errors:record(tool,'page','','; '.join(errors))
 (out/'exportqa.json').write_text(json.dumps(results,indent=2),'utf8')
 bad=[r for r in results if r['error']]
 print('Checked',sum(1 for r in results if r['file'] and not r['error']),'exports; failures',len(bad))
 assert not bad
 print('PASS standalone HTML/JS export syntax')
 p.close()
with sync_playwright() as api:
 browser=api.chromium.launch(channel='chrome',headless=True)
 run(Path(__file__).resolve().parents[2]/'web')
 browser.close()


