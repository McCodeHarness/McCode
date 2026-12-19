import asyncio
import sys
from types import SimpleNamespace
import pytest
from mccode import pc_assist, store, tools, server

@pytest.mark.parametrize('mode',['guide','act'])
def test_assist_desktop(mode,tmp_path,monkeypatch):
    from PIL import Image
    from PySide6.QtCore import Qt, QPoint
    from PySide6.QtWidgets import QApplication,QPushButton
    from PySide6.QtTest import QTest
    monkeypatch.setenv('QT_QPA_PLATFORM','offscreen')
    app=QApplication.instance() or QApplication([])
    btn=QPushButton('Test action')
    btn.resize(240,100);btn.show()
    btn.clicked.connect(lambda:btn.setText('Verified'))
    observed=[]
    events=[]
    # Replace the final OS boundary with a private virtual screen. No desktop input.
    virtual=SimpleNamespace(size=lambda:(240,100),screenshot=lambda:Image.new('RGB',(240,100)),click=lambda x,y:observed.append((x,y)))
    monkeypatch.setitem(sys.modules,'pyautogui',virtual)
    async def emit(e):events.append(e)
    cfg=pc_assist.configure(store.DEFAULT|dict(workspace=str(tmp_path)),dict(pc_assist=mode),False)
    runtime=tools.ToolRuntime(cfg,emit,None)
    async def run():
        try:
            schemas=pc_assist.schemas(runtime.schemas(),mode)
            assert [s['function']['name'] for s in schemas]==['computer']
            with pytest.raises(ValueError):await runtime.run('terminal',{'command':'echo test'})
            with pytest.raises(ValueError):await runtime.run('computer',dict(action='click',x=70,y=45))
            shot=await runtime.run('computer',dict(action='screenshot'))
            assert shot['width']==240 and shot['height']==100
            if mode=='guide':
                await runtime.run('computer',dict(action='point',x=70,y=45))
                assert events[-1]==dict(type='assist_pointer',x=70,y=45)
                for action in ('click','hotkey','type','press','move','drag','scroll'):
                    with pytest.raises(ValueError):await runtime.run('computer',dict(action=action,x=70,y=45))
                assert not observed
            else:
                await runtime.run('computer',dict(action='click',x=70,y=45))
                assert observed==[(70,45)]
                QTest.mouseClick(btn,Qt.LeftButton,pos=QPoint(*observed[0]))
                assert btn.text()=='Verified'
        finally:await runtime.close()
    try:asyncio.run(run())
    finally:btn.close()


def test_persist_command():
    for cmd in ('/persist','/persistent'):
        req=server.persistent_request(dict(message=cmd+' finish',harness2=True))
        assert req['persistent'] and req['goal'] and not req['harness2'] and req['message']=='finish'
    assert server.persistent_request(dict(message='/persistent-file'))=={'message':'/persistent-file'}

