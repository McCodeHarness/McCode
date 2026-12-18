"""On-demand Windows dependencies. Only release-pinned artifacts may run."""
import asyncio
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit
import zipfile

OLLAMA = ('https://github.com/ollama/ollama/releases/download/v0.40.23/ollama-windows-amd64.zip',
          1819531063, 'c43626a8ce01eb4c7b87cc2feca472871ce4acf040c8a3ddccde176e02af8358')
VOICE = ('https://github.com/debpalash/VoiceStudio/releases/download/v0.6.1/VoiceStudio-0.6.1-win-x64.exe',
         174583702, '2c56871905b4a163a348ed244fc6dd0c3ba5fb8bdefc588f66d4260ae145ae8b')
GPG = ('https://gnupg.org/ftp/gcrypt/binary/gnupg-w32-2.5.24_20260923.exe',
       5804864, 'ea6f9dee2cccd83287432625b8b399173805add81d27067fcaf019c0c4da1ad8')
_ollama_lock = threading.Lock()
_local_urls = {'http://127.0.0.1:11434/v1', 'http://localhost:11434/v1'}


def _root():
    if os.name != 'nt':
        raise RuntimeError('Automatic setup requires Windows x64.')
    path = Path(os.environ['LOCALAPPDATA']) / 'McCodeHarness' / 'runtimes'
    path.mkdir(parents=True, exist_ok=True)
    return path


def download(spec, target):
    url, size, expected = spec
    digest = hashlib.sha256()
    total = 0
    request = urllib.request.Request(url, headers={'User-Agent': 'McCode-Windows-Setup'})
    with urllib.request.urlopen(request, timeout=120) as response:
        if response.status != 200 or urlsplit(response.geturl()).scheme != 'https':
            raise RuntimeError('Unexpected download response. Retry from a trusted network.')
        with target.open('xb') as output:
            while chunk := response.read(1024 * 1024):
                total += len(chunk)
                if total > size:
                    raise RuntimeError('Unexpected download size. Setup cancelled.')
                digest.update(chunk)
                output.write(chunk)
    if total != size or digest.hexdigest() != expected:
        raise RuntimeError('SHA-256 verification failed. Setup cancelled.')


def install(name):
    spec, args = {'VoiceStudio': (VOICE, ['/S']), 'GnuPG': (GPG, [])}[name]
    with tempfile.TemporaryDirectory(dir=_root(), ignore_cleanup_errors=True) as work:
        exe = Path(work) / (name + '-Setup.exe')
        download(spec, exe)
        # GnuPG uses the vendor's interactive wizard. The user chooses whether to proceed.
        process = subprocess.run([str(exe), *args], cwd=work, timeout=1200, check=False)
        if process.returncode not in (0, 3010):
            raise RuntimeError(f'{name} installation cancelled or failed ({process.returncode}).')


def is_local(provider):
    return (provider.get('id') == 'ollama-local' and
            provider.get('base_url', '').rstrip('/') in _local_urls)


def _running():
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open('http://127.0.0.1:11434/api/version', timeout=2) as response:
            if json.load(response).get('version'):
                return True
    except urllib.error.HTTPError as exc:
        raise RuntimeError('Port 11434 is occupied. Check your local Ollama service.') from exc
    except (urllib.error.URLError, OSError):
        return False
    except (ValueError, AttributeError):
        pass
    raise RuntimeError('The local service on port 11434 did not return an Ollama version.')


def _existing():
    for path in (Path(os.environ['LOCALAPPDATA']) / 'Programs/Ollama/ollama.exe',
                 _root() / 'Ollama/ollama.exe'):
        if path.is_file():
            return path
    found = shutil.which('ollama.exe')
    return Path(found) if found else None


def _portable():
    root = _root()
    dest = root / 'Ollama'
    if dest.exists():
        raise RuntimeError(f'Incomplete Ollama installation. Check {dest} and retry.')
    with tempfile.TemporaryDirectory(dir=root, ignore_cleanup_errors=True) as work:
        archive = Path(work) / 'ollama.zip'
        bundle = Path(work) / 'bundle'
        download(OLLAMA, archive)
        with zipfile.ZipFile(archive) as z:
            if 'ollama.exe' not in z.namelist():
                raise RuntimeError('Unexpected Ollama package layout.')
            if shutil.disk_usage(work).free < sum(i.file_size for i in z.infolist()):
                raise RuntimeError('Not enough free space to extract Ollama.')
            z.extractall(bundle)
        bundle.rename(dest)
    return dest / 'ollama.exe'


def _start():
    with _ollama_lock:
        if _running():
            return
        exe = _existing() or _portable()
        proc = subprocess.Popen([str(exe), 'serve'], cwd=exe.parent,
            env=dict(os.environ, OLLAMA_HOST='127.0.0.1:11434'),
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            if _running():
                return
            if proc.poll() is not None:
                break
            time.sleep(1)
        raise RuntimeError('Ollama did not start. Check port 11434 and try again.')


async def ensure_ollama(note=None):
    if await asyncio.to_thread(_running):
        return
    if note:
        await note(0, 'Preparing local Ollama. First use may download 1.82 GB')
    try:
        await asyncio.to_thread(_start)
    except (OSError, RuntimeError, zipfile.BadZipFile) as exc:
        raise RuntimeError(f'Local Ollama setup failed: {exc}. Retry or install from https://ollama.com/download/windows') from exc
