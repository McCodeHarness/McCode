from mccode import tools

def test_frozen_python_tool_uses_real_interpreter(tmp_path,monkeypatch):
    interpreter=tmp_path/'.venv'/'Scripts'/'python.exe'
    interpreter.parent.mkdir(parents=True);interpreter.touch()
    monkeypatch.setattr(tools,'ROOT',tmp_path)
    monkeypatch.setattr(tools.sys,'frozen',True,raising=False)
    monkeypatch.setattr(tools.sys,'executable',str(tmp_path/'McCodeApp.exe'))
    monkeypatch.delenv('MCCODE_PYTHON',raising=False)
    assert tools.python_executable()==str(interpreter)

def test_explicit_frozen_python_runtime(tmp_path,monkeypatch):
    interpreter=tmp_path/'python.exe';interpreter.touch()
    monkeypatch.setattr(tools.sys,'frozen',True,raising=False)
    monkeypatch.setenv('MCCODE_PYTHON',str(interpreter))
    assert tools.python_executable()==str(interpreter)
