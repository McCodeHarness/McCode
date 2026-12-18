"""Native VoiceStudio REST adapter. Audio stays on disk, never inline in context."""
import asyncio
import math
import mimetypes
import os
import subprocess
import threading
import time
from pathlib import Path
from uuid import uuid4

import httpx

DEFAULT_URL = 'http://127.0.0.1:3900'
DEFAULT_EXE = str(Path(os.getenv('LOCALAPPDATA', Path.home())) / 'Programs/VoiceStudio/VoiceStudio.exe')
INSTALL_COMMAND = 'powershell -ep bypass -c "irm https://voicestudio.sh/install.ps1|iex"'
# A first launch can install/update the local runtime and speech dependencies.
# Keep McCode's panel in a clear starting state for the full startup window.
START_TIMEOUT = 600
# Verified against installed resources/backend/api/routers/openai_compat.py:
# SpeechRequest defaults model=omnivoice, voice=default, speed=1, format=mp3.
# McCode deliberately requests wav instead, avoiding an ffmpeg dependency.
SPEECH_TYPES = {
    'wav': {'audio/wav', 'audio/x-wav', 'audio/wave'},
    'mp3': {'audio/mpeg', 'audio/mp3'},
    'opus': {'audio/ogg', 'audio/opus'},
    'aac': {'audio/aac'},
    'flac': {'audio/flac', 'audio/x-flac'},
    'pcm': {'audio/pcm'},
}
TRANSCRIPT_FORMATS = {'json', 'verbose_json', 'text', 'srt', 'vtt'}


def _settings(cfg):
    settings = cfg.get('voicestudio') or {}
    if not isinstance(settings, dict):
        raise ValueError('voicestudio configuration must be an object with url/exe fields')
    return settings


def _base(cfg):
    value = _settings(cfg).get('url') or DEFAULT_URL
    if not isinstance(value, str):
        raise ValueError('voicestudio.url must be an HTTP(S) URL')
    url = httpx.URL(value)
    if url.scheme not in ('http', 'https') or not url.host or url.query or url.fragment:
        raise ValueError('voicestudio.url must be an HTTP(S) base URL without query or fragment')
    return str(url).rstrip('/')


def _exe(cfg):
    value = _settings(cfg).get('exe') or DEFAULT_EXE
    if not isinstance(value, str) or not value.strip():
        raise ValueError('voicestudio.exe must be the path to VoiceStudio.exe')
    return value


_install_lock = threading.Lock()


def _ensure_installed(cfg):
    # A custom path or remote backend belongs to its operator.
    if _settings(cfg).get('exe') or _base(cfg).rstrip('/') != DEFAULT_URL:
        return
    from . import first_use
    with _install_lock:
        if not Path(_exe(cfg)).is_file():
            first_use.install('VoiceStudio')


def launch_app(cfg):
    """Launch/focus Electron without waiting. Shared by the tool and Qt toolbar."""
    exe = Path(_exe(cfg))
    if not exe.is_file():
        raise FileNotFoundError(
            f'VoiceStudio is not installed at {exe}. Set voicestudio.exe or reinstall with:\n{INSTALL_COMMAND}')
    subprocess.Popen(
        [str(exe)], cwd=str(exe.parent),
        creationflags=subprocess.DETACHED_PROCESS if os.name == 'nt' else 0,
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _content_type(response):
    return response.headers.get('content-type', '').split(';', 1)[0].strip().lower()


def _json(response):
    if _content_type(response) != 'application/json':
        raise ValueError('Expected application/json from VoiceStudio; check voicestudio.url')
    try:
        value = response.json()
    except ValueError as exc:
        raise ValueError('VoiceStudio returned invalid JSON; check the backend logs') from exc
    if not isinstance(value, (dict, list)):
        raise ValueError('VoiceStudio returned an unexpected JSON value')
    return value


async def healthy(url):
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            response = await client.get(url.rstrip('/') + '/health')
            if response.status_code != 200:
                return False
            body = _json(response)
            return isinstance(body, dict) and body.get('status') == 'ok'
    except (httpx.HTTPError, OSError, ValueError):
        return False


async def status(cfg):
    try:
        url, exe = _base(cfg), _exe(cfg)
        running = await healthy(url)
        result = {'running': running, 'url': url, 'exe_installed': Path(exe).is_file(), 'exe': exe}
        if not running:
            result['message'] = 'Backend unavailable or still starting. Use voice start and check voicestudio.url.'
        return result
    except (ValueError, OSError, httpx.InvalidURL) as exc:
        return {'error': f'VoiceStudio configuration error: {exc}'}


async def start(cfg):
    """Launch once, then poll asynchronously; never block the event loop with sleep."""
    try:
        url = _base(cfg)
        if await healthy(url):
            return {'running': True, 'url': url, 'message': 'Already running'}
        # Process creation itself can be slow on Windows; keep it off the async loop.
        if _base(cfg).rstrip('/') != DEFAULT_URL and not _settings(cfg).get('exe'):
            return {'running': False, 'error': 'Configured VoiceStudio service is offline. Check voicestudio.url.'}
        await asyncio.to_thread(_ensure_installed, cfg)
        await asyncio.to_thread(launch_app, cfg)
        deadline = time.monotonic() + START_TIMEOUT
        while time.monotonic() < deadline:
            if await healthy(url):
                return {'running': True, 'url': url, 'message': 'Started'}
            await asyncio.sleep(2)
        return {'running': False, 'url': url, 'error':
                f'VoiceStudio launched but /health was not ready within {START_TIMEOUT}s. '
                f'Check the app startup screen/logs and voicestudio.url ({url}), then retry status.'}
    except (OSError, RuntimeError, subprocess.SubprocessError, ValueError, httpx.InvalidURL) as exc:
        return {'running': False, 'error':
                f'Cannot start VoiceStudio: {exc}. Check voicestudio.exe and the app installation.'}


async def _ensure(cfg):
    if await healthy(_base(cfg)):
        return None
    started = await start(cfg)
    return None if started.get('running') else started


def _text(a, key, required=False, limit=None):
    value = a.get(key)
    if value is None and not required:
        return None
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f'{key} must be a non-empty string')
    if limit is not None and len(value) > limit:
        raise ValueError(f'{key} must be at most {limit} characters')
    return value


def _path(cfg, value):
    path = Path(value)
    if not path.is_absolute():
        workspace = cfg.get('workspace')
        if not isinstance(workspace, str) or not workspace:
            raise ValueError('Set workspace to resolve relative audio paths')
        path = Path(workspace) / path
    return path.resolve()


def _speech(cfg, a):
    body = {'model': _text(a, 'model') or 'omnivoice',
            'input': _text(a, 'text', required=True, limit=4096),
            'voice': _text(a, 'voice') or 'default',
            'response_format': _text(a, 'format') or 'wav'}
    fmt = body['response_format']
    if fmt not in SPEECH_TYPES:
        raise ValueError('format must be wav, mp3, opus, aac, flac or pcm')
    for key in ('instructions', 'language'):
        value = _text(a, key, limit=4096 if key == 'instructions' else None)
        if value is not None:
            body[key] = value
    if a.get('speed') is not None:
        speed = a['speed']
        if isinstance(speed, bool) or not isinstance(speed, (float, int)) or not math.isfinite(speed) or not 0.25 <= speed <= 4:
            raise ValueError('speed must be a number between 0.25 and 4.0')
        body['speed'] = speed
    output = _text(a, 'output') or f'voice/{uuid4()}.{fmt}'
    path = _path(cfg, output)
    if path.suffix.lower() != '.' + fmt:
        raise ValueError(f'output must have the .{fmt} extension to match format')
    if path.exists() and not path.is_file():
        raise ValueError(f'Output is not a file: {path}')
    return body, path


def _check_response(response):
    if not response.is_success:
        # Cap server diagnostics; never include successful audio in the result.
        raise ValueError(
            f'VoiceStudio HTTP {response.status_code}: {response.text[:2000]}. '
            'Check the app/backend logs; verify the requested model/voice with voice voices.')


async def run(cfg, a):
    try:
        if not isinstance(a, dict):
            raise ValueError('voice arguments must be an object')
        action = a.get('action')
        if action == 'status':
            return await status(cfg)
        if action == 'start':
            return await start(cfg)
        if action not in ('speak', 'transcribe', 'voices'):
            raise ValueError('Unknown voice action; use status, start, speak, transcribe or voices')
        url = _base(cfg)
        # Validate before auto-starting the app (bad inputs must have no side effects).
        if action == 'speak':
            body, output = _speech(cfg, a)
        elif action == 'transcribe':
            file_path = _path(cfg, _text(a, 'file', required=True))
            if not file_path.is_file():
                raise ValueError(f'No such audio file: {file_path}')
            if file_path.stat().st_size == 0:
                raise ValueError(f'Audio file is empty: {file_path}')
            data = {'response_format': _text(a, 'response_format') or 'json'}
            if data['response_format'] not in TRANSCRIPT_FORMATS:
                raise ValueError('response_format must be json, verbose_json, text, srt or vtt')
            for key in ('model', 'language'):
                value = _text(a, key)
                if value is not None:
                    data[key] = value
        error = await _ensure(cfg)
        if error:
            return error
        async with httpx.AsyncClient(timeout=600) as client:
            if action == 'voices':
                response = await client.get(url + '/v1/audio/voices')
                _check_response(response)
                return _json(response)
            if action == 'speak':
                response = await client.post(url + '/v1/audio/speech', json=body)
                _check_response(response)
                if _content_type(response) not in SPEECH_TYPES[body['response_format']]:
                    raise ValueError('VoiceStudio returned an unexpected audio Content-Type; no file written. Check voicestudio.url.')
                if not response.content:
                    raise ValueError('VoiceStudio returned empty audio; no file written. Check the app/backend logs.')
                output.parent.mkdir(parents=True, exist_ok=True)
                output.write_bytes(response.content)
                return {'path': str(output), 'bytes': len(response.content),
                        'audio_id': response.headers.get('x-audio-id')}
            with file_path.open('rb') as audio:
                response = await client.post(
                    url + '/v1/audio/transcriptions', data=data,
                    files={'file': (file_path.name, audio, mimetypes.guess_type(file_path.name)[0] or 'application/octet-stream')})
            _check_response(response)
            if data['response_format'] in ('json', 'verbose_json'):
                return _json(response)
            if _content_type(response) not in ('text/plain', 'text/vtt', 'application/x-subrip'):
                raise ValueError('VoiceStudio returned an unexpected transcript Content-Type; check voicestudio.url')
            return {'text': response.text[:60000]}
    except httpx.HTTPError as exc:
        return {'error': f'VoiceStudio request failed: {exc}. Check voice status, start the app, and verify voicestudio.url.'}
    except (ValueError, OSError, httpx.InvalidURL) as exc:
        return {'error': f'VoiceStudio: {exc}'}
