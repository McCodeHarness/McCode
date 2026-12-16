from pathlib import Path

import pytest

from mccode.terminal_service import windows_shell


def test_windows_shell_resolves_systemroot_executables_despite_broken_environment(
    tmp_path, monkeypatch
):
    cmd = tmp_path / "System32" / "cmd.exe"
    powershell = tmp_path / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    cmd.parent.mkdir(parents=True)
    powershell.parent.mkdir(parents=True)
    cmd.touch()
    powershell.touch()
    monkeypatch.setenv("SystemRoot", str(tmp_path))
    monkeypatch.setenv("ComSpec", r"Z:\\missing\\cmd.exe")
    monkeypatch.setenv("PATH", r"Z:\\missing")

    assert windows_shell("cmd") == str(cmd)
    assert windows_shell("powershell") == str(powershell)


def test_windows_shell_rejects_unknown_shell():
    with pytest.raises(ValueError, match="powershell or cmd"):
        windows_shell("bash")
