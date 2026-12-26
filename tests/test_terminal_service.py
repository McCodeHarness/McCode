import asyncio,os
import pytest
from mccode.terminal_service import Terminal

pytestmark=pytest.mark.skipif(os.name!='nt',reason='Windows terminal')

def test_powershell_session_state_and_live_transcript(tmp_path):
    async def work():
        t=Terminal()
        try:
            first=await t.execute({'command':'$mcPersistent=41;Write-Output ($mcPersistent+1)','cwd':str(tmp_path),'timeout':10})
            assert first['exit_code']==0 and '42' in first['output']
            second=await t.execute({'command':'Write-Host ($mcPersistent+2)','timeout':10})
            assert '43' in second['output']
            assert any(e['type']=='command' for e in t.state()['events'])
            assert any('43' in e.get('text','') for e in t.state()['events'])
        finally:await t.kill()
    asyncio.run(work())

def test_combined_kill_and_relaunch_interrupts_command_and_resets_shell(tmp_path):
    async def work():
        t=Terminal()
        try:
            await t.execute({'command':'$mcPersistent=41','cwd':str(tmp_path),'timeout':10})
            old_pid=t.process.pid
            running=asyncio.create_task(t.execute({'command':'Start-Sleep 30','timeout':40}))
            await asyncio.sleep(.3)
            await t.relaunch()
            result=await asyncio.gather(running,return_exceptions=True)
            assert isinstance(result[0],RuntimeError)
            assert t.process.pid!=old_pid
            fresh=await t.execute({'command':'Test-Path variable:mcPersistent','timeout':10})
            assert 'False' in fresh['output']
        finally:await t.kill()
    asyncio.run(work())

def test_cmd_and_nonzero_exit_are_captured(tmp_path):
    async def work():
        t=Terminal()
        try:
            result=await t.execute({'command':'echo CMD_CAPTURED & exit /b 7','shell':'cmd','cwd':str(tmp_path),'timeout':10})
            assert result['exit_code']==7 and 'CMD_CAPTURED' in result['output']
        finally:await t.kill()
    asyncio.run(work())

def test_terminal_reports_files_written_but_not_files_only_read(tmp_path):
    async def work():
        t=Terminal()
        try:
            result=await t.execute({'command':"Set-Content -LiteralPath 'session-edit.txt' -Value 'edited'",'cwd':str(tmp_path),'timeout':10})
            assert os.path.normcase(str(tmp_path/'session-edit.txt')) in map(os.path.normcase,result['modified_files'])
            read=await t.execute({'command':"Get-Content -LiteralPath 'session-edit.txt'",'cwd':str(tmp_path),'timeout':10})
            assert read['modified_files']==[]
        finally:await t.kill()
    asyncio.run(work())

def test_python_tool_reports_actual_written_files(tmp_path):
    from mccode.tools import ToolRuntime
    from mccode.store import DEFAULT
    async def work():
        events=[]
        async def emit(event):events.append(event)
        rt=ToolRuntime(DEFAULT|{'workspace':str(tmp_path)},emit,None)
        result=await rt.run('python',{'code':"from pathlib import Path;Path('python-edit.txt').write_text('edited')",'timeout':10})
        assert os.path.normcase(str(tmp_path/'python-edit.txt')) in map(os.path.normcase,result['modified_files'])
        assert events[-1]['type']=='files_changed'
    asyncio.run(work())
