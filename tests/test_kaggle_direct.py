import asyncio
import json
import pytest
from fastapi import HTTPException
from mccode import server, store, kaggle_chat as kg
from test_team_activation import synthetic, payload, start_and_finish

def test_explicit_message_only(synthetic,monkeypatch):
    monkeypatch.setattr(kg,'installed',lambda:True)
    sent=[]
    async def fake(text,emit,chat_id):
        sent.append(text)
        return 'Kaggle answer'
    monkeypatch.setattr(kg,'reply',fake)
    start_and_finish(payload(synthetic,message='old private prompt'))
    assert not sent
    synthetic.cfg['h2_enabled']=True
    async def run():
        r=await server.launch_run(payload(synthetic,profile=kg.PROFILE,message='literal @thread:12345678'),direct=True)
        assert r['kaggle'] and not r['harness2']
        await server.RUNS[r['run_id']]['task']
        assert store.get_chat(r['chat_id'])['messages'][-1]['content']=='Kaggle answer'
    asyncio.run(run())
    assert sent==['literal @thread:12345678']
    assert len(synthetic.harness.agent_calls)==1 and not synthetic.harness.h2_calls

def test_no_implicit_runs(synthetic,monkeypatch):
    monkeypatch.setattr(kg,'installed',lambda:True)
    p=payload(synthetic,profile=kg.PROFILE)
    for args,direct in [(p,False),(payload(synthetic),True),(p|{'goal':True},True),(p|{'team':True},True),(p|{'message':'X'*14001},True)]:
        with pytest.raises(HTTPException):
            asyncio.run(server.launch_run(args,direct=direct))
    assert not server.RUNS

def test_worker_pipe(tmp_path,monkeypatch):
    import sys
    worker=tmp_path/'worker.py'
    worker.write_text("import json,sys\nmsg=json.load(sys.stdin)\nassert set(msg)=={'text','thread'} and len(msg['thread'])==64\nprint(json.dumps({'status':'test'}))\nprint(json.dumps({'answer':msg['text']}))")
    monkeypatch.setattr(kg,'ROOT',tmp_path)
    monkeypatch.setattr(kg,'PYTHON',sys.executable)
    monkeypatch.setattr(kg,'WORKER',worker)
    seen=[]
    async def emit(evt):seen.append(evt)
    assert asyncio.run(kg.reply('Unicode ✓',emit))=='Unicode ✓'
    assert seen[0]['message']=='test'

