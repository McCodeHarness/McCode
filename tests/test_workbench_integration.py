import os
from mccode.harness2.history_budget import trial_prompt


def test_trial_history_reserves_room():
    cfg={'profiles':[dict(provider='test',id='test',context_tokens=128000,max_tokens=128000)],'providers':[dict(id='test')]}
    records=[dict(role='user',content='Keep filenames stable'),dict(role='tool',content='historical output '*120000),dict(role='assistant',content='Ready to proceed')]
    prompt,clipped=trial_prompt(cfg,'test','Repair the report',records)
    assert clipped and prompt.startswith('Repair the report')
    assert prompt.count('Repair the report')==1 and 'Keep filenames stable' in prompt
    assert 'Ready to proceed' in prompt and len(prompt.encode())<56000
    assert len(records[1]['content'])==2160000


def test_tiny_context_never_removes_request():
    cfg={'profiles':[dict(provider='test',id='test',context_tokens=8000)],'providers':[dict(id='test')]}
    assert trial_prompt(cfg,'test','current request',[dict(role='user',content='past')])==('current request',True)


def test_taskbar_suffix_and_group_matching():
    from mccode.taskbar_pid import match_buttons
    rows=[dict(hwnd=21,pid=93,title='Window A',exe='chrome.exe'),dict(hwnd=44,pid=93,title='Window B',exe='chrome.exe')]
    buttons=[('Google Chrome - 2 running windows',0,0,50,40),('Window A - 1 running window',50,0,100,40)]
    assert [ids for _,ids in match_buttons(buttons,rows)]==[[21,44],[21]]


def test_badges_are_opt_in_and_validate_clicks(monkeypatch):
    from mccode import pid_overlay as pid,taskbar_pid
    monkeypatch.setenv('QT_QPA_PLATFORM','offscreen')
    from PySide6.QtWidgets import QApplication
    app=QApplication.instance() or QApplication([])
    row=dict(pid=128,hwnd=129,title='Synthetic item',exe='test.exe',badge=(350,100,475,123))
    monkeypatch.setattr(pid,'identify',lambda handle:row)
    monkeypatch.setattr(pid,'snapshot',lambda:[row.copy()])
    monkeypatch.setattr(pid.gui,'SetWindowPos',lambda *args:None)
    monkeypatch.setattr(taskbar_pid,'taskbar_buttons',lambda:[('Synthetic item',20,1000,70,1040)])
    sent=[]
    ctl=pid.IdentifyPID(app,sent.append)
    assert not ctl.timer.isActive() and not ctl.labels
    try:
        ctl.toggle(True)
        ctl.future.result(timeout=2)
        ctl.refresh()
        assert len(ctl.labels)==2
        ctl.labels['task',20,1000].click()
        assert len(sent)==1 and 'PID 128' in sent[0]
        row['pid']=444
        ctl.last=0
        ctl.labels['top',129].click()
        assert sent[-1] is None
    finally:
        ctl.toggle(False)
        assert not ctl.labels and not ctl.timer.isActive()

