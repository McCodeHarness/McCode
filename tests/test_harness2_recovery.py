import asyncio
from pathlib import Path
import pytest
from mccode import store
from mccode.harness2 import engine
from mccode.tools import ToolRuntime


def test_placeholder_never_runs_or_writes(tmp_path,monkeypatch):
    empty=tmp_path/'placeholder';empty.mkdir()
    monkeypatch.setattr(store,'SCRATCH',str(empty))
    async def forbidden(*a,**kw):raise AssertionError('No cycle before selecting a project')
    monkeypatch.setattr(engine,'_run_task',forbidden)
    async def emit(e):pass
    reply=asyncio.run(engine.run_task({'workspace':str(empty)},'Build a game',emit))
    assert 'project directory' in reply and not list(empty.iterdir())
    rt=ToolRuntime({'workspace':str(empty)},None,None)
    async def blocked():
        try:
            for name,args in [('write_file',{'path':'x','content':'bad'}),('python',{'code':'print(1)'}),('terminal',{'command':'echo bad'})]:
                with pytest.raises(ValueError,match='project directory'):await rt.run(name,args)
        finally:await rt.close()
    asyncio.run(blocked())
    assert not list(empty.iterdir())


def test_history_and_goal_reach_cycle(tmp_path,monkeypatch):
    seen={};history=[{'role':'user','content':'earlier fact'},{'role':'assistant','content':'remembered'},{'role':'user','content':'Continue'}]
    async def cycle(cfg,text,emit,**kw):seen.update(cfg=cfg,text=text);return 'done'
    monkeypatch.setattr(engine,'_run_task',cycle)
    async def emit(e):pass
    goal={'text':'finish','max':2}
    assert asyncio.run(engine.run_task({'workspace':str(tmp_path)},'Continue',emit,history=history,goal=goal))=='done'
    assert 'earlier fact' in seen['text'] and 'Continue' in seen['text']
    assert seen['cfg']['_h2_goal']==goal


@pytest.mark.parametrize('value',[True,'wrong',4])
def test_invalid_settings_object_fails_clearly(value):
    with pytest.raises(ValueError,match='object'):engine.settings({'harness2':value})
