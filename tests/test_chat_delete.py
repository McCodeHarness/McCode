import asyncio
import pytest
from fastapi import HTTPException
from mccode import chat_queue,server,store

def test_delete_chat_is_scoped_and_protects_work(monkeypatch,tmp_path):
    monkeypatch.setattr(store,'DATA',tmp_path)
    monkeypatch.setattr(server,'GOALS_FILE',tmp_path/'goals.json')
    for key in ['delete','keep']:
        store.save_chat(key,key,[],str(tmp_path))
        store.log_event(key,'run',{'type':'test'})
        server.goals_save(key,{'text':'goal'})
    chat_queue.enqueue('delete','next')
    with pytest.raises(HTTPException) as exc:
        asyncio.run(server.delete_chat('delete'))
    assert exc.value.status_code==409
    chat_queue.remove('delete',chat_queue.listing('delete')['items'][0]['id'])
    asyncio.run(server.delete_chat('delete'))
    assert not store.get_chat('delete') and not store.chat_events('delete')
    assert store.get_chat('keep') and store.chat_events('keep')
    assert list(server.goals_load())==['keep']
    with pytest.raises(HTTPException) as exc:
        asyncio.run(server.delete_chat('delete'))
    assert exc.value.status_code==404

@pytest.mark.parametrize('text',['Use Browser','Tor Browser tabs','switch to Tor','Resume the previous tab','read this abc.onion'])
def test_live_browser_routing(text):
    assert server.needs_live_browser(text)
    assert server.needs_live_browser('Click the first link',[{'role':'user','content':text}])
    assert not server.needs_live_browser('Run the project tests')
