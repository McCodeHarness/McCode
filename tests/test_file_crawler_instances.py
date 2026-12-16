import asyncio,json
from fastapi.testclient import TestClient
from tools.file_crawler.server import create_app
from tools.file_crawler import server

HEADERS={'X-File-Scout':'1'}

def test_new_instances_saved_first_blank_others_and_one_profile(tmp_path):
 app=create_app(tmp_path)
 with TestClient(app,base_url='http://127.0.0.1:5127') as c:
  saved=app.state.manager.config|{'terms':['saved query'],'file_name':'report','extensions':['pdf']}
  assert c.post('/api/settings/save',headers=HEADERS,json=saved).status_code==200
  first=c.get('/new');assert first.url.path=='/bots/main/'
  second=c.get('/new');path=second.url.path;assert path!='/bots/main/'
  state=c.get(path+'api/state').json()
  for key,value in state['config'].items():
   if key!='timezone':assert value in ('',[]), (key,value)
  assert c.get('/bots/main/api/state').json()['config']['terms']==['saved query']
  updated=state['config']|{'terms':['different query'],'repeat_seconds':60}
  assert c.post(path+'api/settings',headers=HEADERS,json=updated).status_code==200
  assert json.loads((tmp_path/'saved-settings.json').read_text())['terms']==['saved query']
  assert c.post(path+'api/settings/save',headers=HEADERS,json=updated).status_code==200
  assert json.loads((tmp_path/'saved-settings.json').read_text())['terms']==['different query']
  assert c.get('/bots/main/api/state').json()['config']['terms']==['saved query']
  ident=state['instance_id'];assert app.state.bots[ident].store.get_config()=={}
  assert len(list(tmp_path.rglob('saved-settings.json')))==1


def test_concurrent_bots_stop_and_purge_are_isolated(tmp_path,monkeypatch):
 class FakeCrawler:
  def __init__(self,store,config):self.status={};self.config=config
  async def run(self,stop):await stop.wait()
 monkeypatch.setattr(server,'Crawler',FakeCrawler)
 app=create_app(tmp_path)
 with TestClient(app,base_url='http://127.0.0.1:5127') as c:
  a=c.post('/api/instances',headers=HEADERS,json={}).json()
  b=c.post('/api/instances',headers=HEADERS,json={}).json()
  ua=a['dashboard_url'];ub=b['dashboard_url']
  assert ua!=ub
  for url,term in ((ua,'alpha'),(ub,'beta')):
   r=c.post(url+'api/start',headers=HEADERS,json={'terms':[term],'extensions':[],'repeat_seconds':60});assert r.status_code==200,r.text
  assert c.get(ua+'api/state').json()['status']['running'] and c.get(ub+'api/state').json()['status']['running']
  for item in (a,b):app.state.bots[item['instance_id']].store.add_result({'search_term':'fixture','file_url':'https://example.com/test.pdf'})
  assert c.post(ua+'api/results/purge',headers=HEADERS,json={}).json()['results']==[]
  assert len(c.get(ub+'api/state').json()['results'])==1
  c.post(ua+'api/stop',headers=HEADERS,json={})
  assert not c.get(ua+'api/state').json()['status']['running']
  assert c.get(ub+'api/state').json()['status']['running']
  assert c.get(ub+'api/state').json()['config']['terms']==['beta']


def test_scoped_oauth_callback_does_not_cross_instances(tmp_path,monkeypatch):
 from tools.file_crawler.google_connect import GoogleConnect
 origins=[]
 monkeypatch.setattr(GoogleConnect,'begin',lambda self,origin:origins.append(origin) or {'authorization_url':'https://example.com/consent'})
 app=create_app(tmp_path)
 with TestClient(app,base_url='http://127.0.0.1:5127') as c:
  c.get('/new');url=c.get('/new').url.path
  assert c.post(url+'api/google/connect',headers=HEADERS,json={}).status_code==200
  assert origins==['http://127.0.0.1:5127'+url.rstrip('/')]
