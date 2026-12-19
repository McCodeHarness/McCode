import asyncio
from pathlib import Path
from unittest.mock import Mock, AsyncMock
import pytest
from mccode import runtime_setup as setup, bot_runtime as guest, windows_tools, showme

def test_windows_client_not_server(tmp_path,monkeypatch):
    monkeypatch.setattr(setup.sys,'platform','win32')
    monkeypatch.setenv('SystemRoot',str(tmp_path))
    calls=[]
    def install(command):
        calls.append(command)
        folder=tmp_path/'System32/OpenSSH'
        folder.mkdir(parents=True)
        for name in ['ssh.exe','ssh-keygen.exe']:(folder/name).touch()
    monkeypatch.setattr(setup,'_run',install)
    setup.ssh_client()
    setup.ssh_client()
    assert len(calls)==1 and 'OpenSSH.Client' in calls[0][-1] and 'Server' not in calls[0][-1]

def test_missing_client_installed_only_on_start(monkeypatch):
    installed=[]
    monkeypatch.setattr(guest,'configured',lambda:True)
    monkeypatch.setattr(guest,'_ssh_executable',lambda:'ssh' if installed else None)
    monkeypatch.setattr(guest,'_install_client',lambda:installed.append(True))
    monkeypatch.setattr(guest,'_running',AsyncMock(return_value=True))
    monkeypatch.setattr(guest,'_ssh',AsyncMock(return_value=(0,'','')))
    monkeypatch.setattr(guest,'status',AsyncMock(return_value={'state':'running'}))
    for _ in range(2):assert asyncio.run(guest.start())['state']=='running'
    assert installed==[True]

def test_preview_installer_uses_bundled_driver(monkeypatch):
    monkeypatch.setattr(setup.sys,'platform','win32')
    run=Mock()
    monkeypatch.setattr(setup,'_run',run)
    setup.preview_browser()
    command=run.call_args.args[0]
    assert Path(command[0]).name=='node.exe' and Path(command[1]).name=='cli.js'
    assert command[2:]==['install','--only-shell','chromium']

def test_worker_does_not_install_into_user_project(tmp_path,monkeypatch):
    monkeypatch.setattr(setup.sys,'platform','win32')
    monkeypatch.setenv('LOCALAPPDATA',str(tmp_path))
    monkeypatch.setattr(windows_tools,'ensure',lambda _:str(tmp_path/'python.exe'))
    run=Mock()
    monkeypatch.setattr(setup,'_run',run)
    project=tmp_path/'project'
    project.mkdir()
    (project/'requirements-lock.txt').write_text('beautifulsoup4==4.15.0\nmcp==2.3.0\n')
    exe=setup.python_tool(('bs4',),project)
    assert Path(exe).is_relative_to(tmp_path/'McCode/worker-python')
    assert len(run.call_args_list)==3
    args=run.call_args_list[1].args[0]
    assert args[0]==exe and args[-1]=='beautifulsoup4==4.15.0' and 'mcp==2.3.0' not in args
    with pytest.raises(RuntimeError):setup.python_tool(('some-unknown-package',),project)

def test_preview_retry_after_missing_browsers(monkeypatch):
    import playwright.async_api as api
    pw=Mock()
    pw.stop=AsyncMock()
    browser=Mock()
    class ReachedContext(Exception):pass
    browser.new_context=AsyncMock(side_effect=ReachedContext())
    pw.chromium.launch=AsyncMock(side_effect=[RuntimeError('missing')]*3+[browser])
    monkeypatch.setattr(api,'async_playwright',lambda:Mock(start=AsyncMock(return_value=pw)))
    install=Mock()
    monkeypatch.setattr(setup,'preview_browser',install)
    with pytest.raises(ReachedContext):
        asyncio.run(showme.Preview().open(showme.DEMO,1024))
    install.assert_called_once()
    assert pw.chromium.launch.await_count==4
    assert pw.chromium.launch.await_args.kwargs['chromium_sandbox'] is True

