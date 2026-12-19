"""Install only the component whose entry point the user invoked."""
from pathlib import Path
import os, shutil, subprocess, sys, threading

_ssh_lock=threading.Lock()
_browser_lock=threading.Lock()
_python_lock=threading.Lock()
_HIDDEN=getattr(subprocess,'CREATE_NO_WINDOW',0)

def _run(command,timeout=900,env=None):
    proc=subprocess.run(command, shell=False, check=False, timeout=timeout,
                        stdin=subprocess.DEVNULL, capture_output=True,
                        creationflags=_HIDDEN, env=env)
    if proc.returncode:
        raise RuntimeError(f'{Path(command[0]).name} setup returned {proc.returncode}. Check connectivity and available storage, then retry.')

def ssh_client():
    """Enable the Windows client capability only. No server, ports or credentials."""
    if sys.platform!='win32':raise RuntimeError('The Windows OpenSSH client is unavailable.')
    with _ssh_lock:
        base=Path(os.environ['SystemRoot'])/'System32'
        def ready():
            return all((base/'OpenSSH'/(x+'.exe')).is_file() for x in ('ssh','ssh-keygen'))
        if ready():return
        _run([str(base/'WindowsPowerShell/v1.0/powershell.exe'),'-NoProfile','-NonInteractive','-Command',
              "$ErrorActionPreference='Stop'; Add-WindowsCapability -Online -Name OpenSSH.Client~~~~0.0.1.0 | Out-Null"])
        if not ready():raise RuntimeError('Windows OpenSSH client is unavailable after setup. Restart Windows and try again.')

def preview_browser():
    """Use the Playwright driver that ships with this build to select its own matching browser."""
    import playwright
    if sys.platform!='win32':raise RuntimeError('Install Chromium with Playwright before opening the preview.')
    driver=Path(playwright.__file__).parent/'driver'
    with _browser_lock:
        cmd=[str(driver/'node.exe'),str(driver/'package/cli.js'),'install','--only-shell','chromium']
        _run(cmd)

_MODULES={'httpx':'httpx','fastapi':'fastapi','uvicorn':'uvicorn','websockets':'websockets',
          'playwright':'playwright','bs4':'beautifulsoup4','mcp':'mcp'}
def python_tool(required,root):
    """Use a dedicated venv for optional app workers, leaving project environments alone."""
    from .windows_tools import ensure
    if sys.platform!='win32' or set(required)-_MODULES.keys():
        raise RuntimeError('Python runtime not found. Set MCCODE_PYTHON or restore the McCode .venv runtime.')
    with _python_lock:
        env=Path(os.environ['LOCALAPPDATA'])/'McCode'/'worker-python'
        python=env/'Scripts/python.exe'
        if not python.is_file():
            base=ensure('python')
            _run([base,'-I','-m','venv',str(env)])
        if required:
            versions={}
            for line in (root/'requirements-lock.txt').read_text('utf-8-sig').splitlines():
                name,sep,version=line.partition('==')
                if sep and name in _MODULES.values() and all(p.isdecimal() for p in version.split('.')):
                    versions[name]=name+'=='+version
            packages=[versions[_MODULES[m]] for m in required]
            _run([str(python),'-I','-m','pip','--isolated','install','--disable-pip-version-check',
                  '--only-binary=:all:','--no-input',*packages])
        _run([str(python),'-I','-c','import sys'+''.join(';import '+m for m in required)],timeout=30)
        return str(python)

