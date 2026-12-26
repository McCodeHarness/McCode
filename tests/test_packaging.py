import os,types

from mccode import tools


def fake_successful_probe(monkeypatch):
    monkeypatch.setattr(tools, '_PYTHON_CANDIDATES', {})
    monkeypatch.setattr(tools.subprocess, 'run', lambda *args, **kwargs: types.SimpleNamespace(returncode=0))

def test_frozen_python_tool_uses_real_interpreter(tmp_path,monkeypatch):
    interpreter=tmp_path/'.venv'/'Scripts'/'python.exe'
    interpreter.parent.mkdir(parents=True);interpreter.touch()
    monkeypatch.setattr(tools,'ROOT',tmp_path)
    monkeypatch.setattr(tools.sys,'frozen',True,raising=False)
    monkeypatch.setattr(tools.sys,'executable',str(tmp_path/'McCodeApp.exe'))
    monkeypatch.delenv('MCCODE_PYTHON',raising=False)
    monkeypatch.setenv('LOCALAPPDATA',str(tmp_path/'missing-local'))
    monkeypatch.setenv('PATH','')
    fake_successful_probe(monkeypatch)
    assert os.path.normcase(tools.python_executable())==os.path.normcase(str(interpreter))

def test_explicit_frozen_python_runtime(tmp_path,monkeypatch):
    interpreter=tmp_path/'python.exe';interpreter.touch()
    monkeypatch.setattr(tools.sys,'frozen',True,raising=False)
    monkeypatch.setenv('MCCODE_PYTHON',str(interpreter))
    fake_successful_probe(monkeypatch)
    assert os.path.normcase(tools.python_executable())==os.path.normcase(str(interpreter))


def test_required_runtime_modules_join_the_interpreter_probe(tmp_path, monkeypatch):
    interpreter = tmp_path / 'python.exe'
    interpreter.touch()
    calls = []

    def run(*args, **kwargs):
        calls.append(args[0])
        return types.SimpleNamespace(returncode=0)

    monkeypatch.setattr(tools, '_PYTHON_CANDIDATES', {})
    monkeypatch.setattr(tools.sys, 'frozen', True, raising=False)
    monkeypatch.setattr(tools.subprocess, 'run', run)
    monkeypatch.setenv('MCCODE_PYTHON', str(interpreter))
    assert os.path.normcase(tools.python_executable(('websockets', 'bs4'))) == os.path.normcase(str(interpreter))
    assert ';import websockets;import bs4' in calls[0][2]
