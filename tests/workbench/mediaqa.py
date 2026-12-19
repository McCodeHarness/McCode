import sys,os,tempfile,subprocess,threading,socket,json,zipfile
from pathlib import Path
from playwright.sync_api import sync_playwright
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
import uvicorn
root=Path(__file__).resolve().parent
base=root/'staged'
if not base.is_dir():base=root.parents[1]
sys.path.insert(0,str(base))
tmp=Path(tempfile.mkdtemp(prefix='mediaqa-'))
print(tmp,flush=True)
os.environ['MCCODE_ROOT']=str(tmp)
from mccode import presenter as m
app=FastAPI()
app.include_router(m.router)
app.mount('/static',StaticFiles(directory=base/'web'))
sock=socket.socket();sock.bind(('127.0.0.1',0))
url='http://127.0.0.1:'+str(sock.getsockname()[1])
server=uvicorn.Server(uvicorn.Config(app,log_level='error'))
threading.Thread(target=server.run,kwargs={'sockets':[sock]},daemon=True).start()
def ff(*args):subprocess.run([m.director.binary('ffmpeg'),'-loglevel','error',*args],check=True,cwd=tmp)
ff('-f','lavfi','-i','testsrc2=size=540x960:rate=24','-f','lavfi','-i','sine=frequency=440','-t','3','-threads','2','clip.mp4')
ff('-i','clip.mp4','-frames:v','1','sample.png')
ff('-i','clip.mp4','sample.wav')
errors=[]
with sync_playwright() as pw:
 b=pw.chromium.launch(channel='chrome')
 p=b.new_page()
 p.on('pageerror',lambda e:errors.append(str(e)))
 p.set_default_timeout(4500)
 if 'gpu' in sys.argv:
  p.goto(url+'/static/lab/gpu.html')
  p.set_input_files('#portraitInput',tmp/'sample.png');p.set_input_files('#audioInput',tmp/'sample.wav')
  p.check('#rightsInput')
  p.wait_for_timeout(500)
  print(p.inner_text('#issueList'),errors)
  with p.expect_download() as f:p.click('#exportBtn')
  f.value.save_as(tmp/'kit.zip')
  with zipfile.ZipFile(tmp/'kit.zip') as z:
   assert not z.testzip()
   print(z.namelist())
   assert all((tmp/name).resolve().is_relative_to(tmp.resolve()) for name in z.namelist())
   z.extractall(tmp)
  assert (tmp/'render.py').read_bytes()==(base/'web/lab/render.py').read_bytes()
 else:
  p.goto(url+'/static/lab/presenter.html')
  for k in ('presenter','cutaway','endcard'):
   with p.expect_response(lambda r:r.request.method=='POST') as res:p.set_input_files('#'+k+'File',tmp/('clip.mp4' if k=='presenter' else 'sample.png'))
   assert res.value.ok,res.value.text()
  p.check('#consent')
  for k,v in dict(end='3',cutawayStart='1',cutawaySeconds='1',endcard='2',cues='0 | 1 | Local test').items():p.fill('#'+k,v)
  print(p.inner_text('#hint'),errors)
  p.click('#renderBtn')
  for i in range(80):
   p.wait_for_timeout(500)
   if p.is_enabled('#downloadBtn') or 'fail' in p.inner_text('#jobState').lower():break
  print(p.inner_text('#jobDetail'),errors)
  assert p.is_enabled('#downloadBtn')
  file=next(tmp.rglob('presenter.mp4'))
  data=json.loads(subprocess.check_output([m.director.binary('ffprobe'),'-v','error','-show_streams','-of','json',file]))
  v,a=data['streams']
  print(v['width'],v['height'],v['nb_frames'],v['duration'],a['duration'])
  assert (v['width'],v['height'],int(v['nb_frames']))==(1080,1920,120) and abs(float(a['duration'])-5)<.06
 assert not errors
 b.close()
server.should_exit=True

