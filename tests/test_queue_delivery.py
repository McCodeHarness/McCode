import pytest
from mccode import store,chat_queue

def test_empty_composer_steer_promotes_next_and_preserves_order(tmp_path,monkeypatch):
 monkeypatch.setattr(store,'DATA',tmp_path)
 a=chat_queue.enqueue('chat','first','main');b=chat_queue.enqueue('chat','second','worker')
 chat_queue.pause('chat');chat_queue.steer_next('chat',a,'first draft')
 item=chat_queue.take('chat','steer')
 assert item['id']==a and item['message']=='first draft' and item['profile']=='main'
 assert chat_queue.listing('chat')['items'][0]['id']==b
 with pytest.raises(ValueError):chat_queue.steer_next('chat',a)

def test_merge_is_target_then_source_and_keeps_target_metadata(tmp_path,monkeypatch):
 monkeypatch.setattr(store,'DATA',tmp_path)
 a=chat_queue.enqueue('chat','A','main');b=chat_queue.enqueue('chat','B','worker')
 chat_queue.merge('chat',a,b,'edited A','edited B')
 items=chat_queue.listing('chat')['items'];assert len(items)==1
 assert items[0]['id']==b and items[0]['message']=='edited B\n\nedited A' and items[0]['profile']=='worker'
 assert chat_queue.take('chat')['message']=='edited B\n\nedited A'
 with pytest.raises(ValueError):chat_queue.merge('chat',a,b)

def test_merge_rejects_cross_chat_and_self_without_changes(tmp_path,monkeypatch):
 monkeypatch.setattr(store,'DATA',tmp_path)
 a=chat_queue.enqueue('chat','A');b=chat_queue.enqueue('other','B')
 with pytest.raises(ValueError):chat_queue.merge('chat',a,b)
 with pytest.raises(ValueError):chat_queue.merge('chat',a,a)
 assert chat_queue.listing('chat')['items'][0]['message']=='A'

def test_steer_next_endpoint_wakes_active_run(tmp_path,monkeypatch):
 from fastapi.testclient import TestClient
 from mccode import server
 monkeypatch.setattr(store,'DATA',tmp_path)
 events=[]
 class Control:
  signalled=False
  def signal(self):self.signalled=True
 control=Control()
 async def emit(event):events.append(event)
 monkeypatch.setattr(server,'active_chat_run',lambda id:('fixture',{'control':control,'emit':emit}))
 first=chat_queue.enqueue('chat','first');chat_queue.enqueue('chat','second')
 client=TestClient(server.app)
 r=client.post('/api/chats/chat/queue',headers={'X-McCode':'1'},json={'action':'steer_next','id':first})
 assert r.status_code==200 and control.signalled
 assert r.json()['items'][0]['kind']=='steer'
 assert events[0]['type']=='queue_state'

@pytest.mark.parametrize('mode', [None, 'steer', 'queue'])
def test_only_explicit_queue_defers_active_message(tmp_path, monkeypatch, mode):
 from fastapi.testclient import TestClient
 from mccode import server
 monkeypatch.setattr(store,'DATA',tmp_path)
 monkeypatch.setattr(server,'get_chat',lambda _: {'workspace':str(tmp_path)})
 events=[]
 control=chat_queue.Steering('chat')
 async def emit(event):events.append(event)
 monkeypatch.setattr(server,'active_chat_run',lambda _:('fixture',{'control':control,'emit':emit}))
 chat_queue.pause('chat',True)
 payload={'message':'adjust now'}
 if mode:payload['mode']=mode
 r=TestClient(server.app).post('/api/chats/chat/messages',headers={'X-McCode':'1'},json=payload)
 assert r.status_code==200,r.text
 assert r.json()['queued'] is (mode=='queue')
 assert control.changed.is_set() is (mode!='queue')
 assert chat_queue.listing('chat')['items'][0]['kind']==(mode or 'steer')
 if mode!='queue':
  assert [item['message'] for item in control.drain()]==['adjust now']
  assert not chat_queue.listing('chat')['items']
