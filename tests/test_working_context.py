import asyncio
from mccode import agent,store,working_context as context
from test_agent import configured

def test_full_history_kept_one_compaction_across_replies(tmp_path,monkeypatch):
    monkeypatch.setattr(store,'DATA',tmp_path)
    cfg=configured(tmp_path)|{'_chat_id':'test-context'}
    cfg['profiles'][0]['context_tokens']=64000
    history=[{'role':r,'content':('archived '*15000 if i==0 else 'short')} for i in range(8) for r in ['user','assistant']]
    requests=[]
    async def completion(cfg,profile,messages,tools=None,**kw):
        requests.append((tools is None,len(agent.text_context(messages))))
        return {'role':'assistant','content':'brief summary' if tools is None else 'completed'},{}
    monkeypatch.setattr(agent,'completion',completion)
    async def emit(e):pass
    async def run():
        for i in range(5):
            history.append({'role':'user','content':'next task '+str(i)})
            await agent.run_agent(cfg,history,emit)
            store.save_chat('test-context','test',history)
            history[:]=store.get_chat('test-context')['messages']
            assert context.estimate('test-context',history)['chars']<5000
    asyncio.run(run())
    assert sum(flag for flag,_ in requests)==1
    assert all(size<100000 for flag,size in requests if not flag)
    assert len(history)==26 and history[0]['content'].startswith('archived')
    history[0]['content']='new branch'
    assert context.load('test-context',history) is history

def test_only_live_images_count(tmp_path,monkeypatch):
    monkeypatch.setattr(store,'DATA',tmp_path)
    h=[{'role':'user','content':[{'type':'image_url','image_url':{'url':'x'*20000}}]} for i in range(90)]
    result=context.estimate('probe',h)
    assert result['images']==1 and result['chars']<12000
    assert len(h[0]['content'][0]['image_url']['url'])==20000

def test_threshold_tracks_selected_model():
    assert context.threshold(store.DEFAULT,1048576,128000)==3145728
    assert context.threshold(store.DEFAULT,128000,16000)==384000
    assert context.threshold({'context_chars':1500},128000,16000)==1500

