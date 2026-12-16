"""No real sockets, GUI, subprocesses or model downloads in these tests."""
import asyncio
import json
import subprocess
from pathlib import Path
from uuid import UUID

import httpx
import pytest

from mccode import voicestudio


@pytest.fixture
def cfg(tmp_path):
    return {'workspace': str(tmp_path), 'voicestudio': {'exe': str(tmp_path / 'VoiceStudio.exe')}}


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    original_client = httpx.AsyncClient

    def unavailable(request):
        raise httpx.ConnectError('fixture: connection refused', request=request)

    def install(handler):
        monkeypatch.setattr(voicestudio.httpx, 'AsyncClient',
                            lambda **kw: original_client(**kw, transport=httpx.MockTransport(handler)))

    install(unavailable)
    monkeypatch.setattr(voicestudio.subprocess, 'Popen',
                        lambda *a, **kw: pytest.fail('Real process launch forbidden'))
    return install


def run(cfg, **args):
    return asyncio.run(voicestudio.run(cfg, args))


def ready(handler):
    def route(request):
        if request.url.path.endswith('/health'):
            return httpx.Response(200, json={'status': 'ok'})
        return handler(request)
    return route


def audio_response(content=b'RIFF-audio', content_type='audio/wav'):
    return httpx.Response(200, content=content,
                          headers={'content-type': content_type, 'X-Audio-Id': 'aud-1'})


def test_status_unavailable(cfg):
    result = run(cfg, action='status')
    assert result['running'] is False
    assert result['exe_installed'] is False
    assert result['url'] == 'http://127.0.0.1:3900'
    assert 'voice start' in result['message']


def test_status_custom_config(cfg, isolated):
    Path(cfg['voicestudio']['exe']).touch()
    cfg['voicestudio']['url'] = 'http://localhost:4900/proxy/'
    requests = []
    def handler(request):
        requests.append(str(request.url))
        return httpx.Response(200, json={'status': 'ok'})
    isolated(handler)
    result = run(cfg, action='status')
    assert result['running'] and result['exe_installed']
    assert requests == ['http://localhost:4900/proxy/health']


@pytest.mark.parametrize('response', [
    httpx.Response(503, json={'status': 'starting'}),
    httpx.Response(200, text='<html>wrong service</html>'),
    httpx.Response(200, json={'status': 'starting'}),
    httpx.Response(200, json=[]),
    httpx.Response(200, content=b'broken', headers={'content-type': 'application/json'}),
])
def test_health_requires_ready_json(cfg, isolated, response):
    isolated(lambda request: response)
    assert not run(cfg, action='status')['running']


@pytest.mark.parametrize('url', ['file:///tmp/a', 'not-a-url', 'http://localhost:3900/?q=x', 123])
def test_bad_url(cfg, url):
    cfg['voicestudio']['url'] = url
    assert 'error' in run(cfg, action='status')


def test_start_missing_exe(cfg):
    result = run(cfg, action='start')
    assert not result['running']
    assert voicestudio.INSTALL_COMMAND in result['error']
    assert cfg['voicestudio']['exe'] in result['error']


def test_start_already_running(cfg, isolated):
    isolated(ready(lambda request: pytest.fail('Unexpected request')))
    assert run(cfg, action='start')['message'] == 'Already running'


def test_start_launches_and_polls_asynchronously(cfg, isolated, monkeypatch):
    exe = Path(cfg['voicestudio']['exe'])
    exe.touch()
    launches, sleeps, requests = [], [], []
    monkeypatch.setattr(subprocess, 'Popen', lambda *a, **kw: launches.append((a, kw)))
    async def sleep(seconds):
        sleeps.append(seconds)
    monkeypatch.setattr(voicestudio.asyncio, 'sleep', sleep)
    def handler(request):
        requests.append(request.url.path)
        return httpx.Response(200 if len(requests) >= 3 else 503,
                              json={'status': 'ok' if len(requests) >= 3 else 'starting'})
    isolated(handler)
    result = run(cfg, action='start')
    assert result['running'] and result['message'] == 'Started'
    assert len(launches) == 1 and sleeps == [2]
    args, kwargs = launches[0]
    assert args == ([str(exe)],)
    assert kwargs['cwd'] == str(exe.parent)
    assert kwargs['stdin'] == subprocess.DEVNULL
    assert not kwargs.get('shell')


def test_start_launch_error(cfg, monkeypatch):
    Path(cfg['voicestudio']['exe']).touch()
    def fail(*args, **kwargs):
        raise PermissionError('fixture: access denied')
    monkeypatch.setattr(subprocess, 'Popen', fail)
    result = run(cfg, action='start')
    assert not result['running'] and 'access denied' in result['error']


def test_start_timeout(cfg, monkeypatch):
    Path(cfg['voicestudio']['exe']).touch()
    monkeypatch.setattr(subprocess, 'Popen', lambda *a, **kw: None)
    monkeypatch.setattr(voicestudio, 'START_TIMEOUT', 0)
    result = run(cfg, action='start')
    assert not result['running'] and 'voicestudio.url' in result['error']
    assert '/health' in result['error']


def test_speak_defaults_and_unique_files(cfg, isolated):
    bodies = []
    def handler(request):
        assert request.url.path == '/v1/audio/speech'
        bodies.append(json.loads(request.content))
        return audio_response()
    isolated(ready(handler))
    first = run(cfg, action='speak', text='hello world')
    second = run(cfg, action='speak', text='hello world')
    assert first['path'] != second['path']
    for result in (first, second):
        assert set(result) == {'path', 'bytes', 'audio_id'}
        assert result['audio_id'] == 'aud-1' and result['bytes'] == 10
        output = Path(result['path'])
        assert output.read_bytes() == b'RIFF-audio'
        assert output.parent == Path(cfg['workspace']) / 'voice'
        UUID(output.stem)
    assert bodies == [{'input': 'hello world', 'model': 'omnivoice',
                       'voice': 'default', 'response_format': 'wav'}] * 2


def test_speak_options(cfg, isolated):
    def handler(request):
        assert json.loads(request.content) == {
            'input': 'Bonjour', 'model': 'voxcpm2', 'voice': 'profile-id',
            'response_format': 'mp3', 'instructions': 'warm', 'speed': 0.75, 'language': 'fr'}
        return audio_response(b'mp3-bytes', 'audio/mpeg; charset=binary')
    isolated(ready(handler))
    result = run(cfg, action='speak', text='Bonjour', model='voxcpm2', voice='profile-id',
                 instructions='warm', speed=0.75, language='fr', format='mp3', output='nested/test.mp3')
    assert Path(result['path']) == Path(cfg['workspace']) / 'nested' / 'test.mp3'
    assert result['bytes'] == 9


@pytest.mark.parametrize('args, message', [
    ({'action': 'invalid'}, 'Unknown voice action'),
    ({'action': 'speak'}, 'text'),
    ({'action': 'speak', 'text': '  '}, 'text'),
    ({'action': 'speak', 'text': 'x' * 4097}, '4096'),
    ({'action': 'speak', 'text': 'x', 'speed': True}, 'speed'),
    ({'action': 'speak', 'text': 'x', 'speed': float('nan')}, 'speed'),
    ({'action': 'speak', 'text': 'x', 'speed': 5}, 'speed'),
    ({'action': 'speak', 'text': 'x', 'format': 'html'}, 'format'),
    ({'action': 'speak', 'text': 'x', 'output': 'wrong.mp3'}, '.wav'),
    ({'action': 'speak', 'text': 'x', 'voice': {}}, 'voice'),
    ({'action': 'speak', 'text': 'x', 'instructions': 'a' * 4097}, '4096'),
    ({'action': 'transcribe'}, 'file'),
    ({'action': 'transcribe', 'file': 'absent.wav'}, 'No such audio file'),
])
def test_invalid_input_before_network(cfg, isolated, args, message):
    isolated(lambda request: pytest.fail('Validation must precede network/start'))
    assert message in run(cfg, **args)['error']


@pytest.mark.parametrize('response, message', [
    (httpx.Response(422, json={'detail': 'invalid model'}), 'HTTP 422'),
    (httpx.Response(302, headers={'location': '/login'}), 'HTTP 302'),
    (httpx.Response(200, json={'audio': 'not audio bytes'}), 'Content-Type'),
    (audio_response(content_type='audio/mpeg'), 'Content-Type'),
    (audio_response(b''), 'empty audio'),
])
def test_speech_failures_do_not_write(cfg, isolated, response, message):
    isolated(ready(lambda request: response))
    assert message in run(cfg, action='speak', text='hello')['error']
    assert not (Path(cfg['workspace']) / 'voice').exists()


def test_write_error_is_actionable(cfg, isolated, monkeypatch):
    isolated(ready(lambda request: audio_response()))
    def fail(*a, **kw):
        raise PermissionError('fixture: disk is read-only')
    monkeypatch.setattr(Path, 'write_bytes', fail)
    assert 'disk is read-only' in run(cfg, action='speak', text='hello')['error']


@pytest.mark.parametrize('fmt', ['json', 'verbose_json', 'text', 'srt', 'vtt'])
def test_transcribe_multipart(cfg, isolated, fmt):
    audio = Path(cfg['workspace']) / 'clip.wav'
    audio.write_bytes(b'RIFF-fixture')
    def handler(request):
        assert request.url.path == '/v1/audio/transcriptions'
        assert request.headers['content-type'].startswith('multipart/form-data; boundary=')
        assert b'filename="clip.wav"' in request.content and b'RIFF-fixture' in request.content
        for name, value in [('model', 'whisper-1'), ('language', 'en'), ('response_format', fmt)]:
            assert f'name="{name}"\r\n\r\n{value}'.encode() in request.content
        if fmt in ('json', 'verbose_json'):
            return httpx.Response(200, json={'text': 'hello transcript', 'segments': []})
        return httpx.Response(200, text='hello transcript')
    isolated(ready(handler))
    result = run(cfg, action='transcribe', file='clip.wav', language='en',
                 model='whisper-1', response_format=fmt)
    assert result['text'] == 'hello transcript'
    if fmt == 'verbose_json':
        assert result['segments'] == []


def test_transcribe_defaults(cfg, isolated):
    (Path(cfg['workspace']) / 'clip.wav').write_bytes(b'RIFF')
    def handler(request):
        assert b'name="response_format"\r\n\r\njson' in request.content
        assert b'name="model"' not in request.content  # backend default is whisper-1
        return httpx.Response(200, json={'text': 'hello'})
    isolated(ready(handler))
    assert run(cfg, action='transcribe', file='clip.wav') == {'text': 'hello'}


def test_transcribe_empty_and_bad_format(cfg, isolated):
    isolated(lambda request: pytest.fail('Invalid input must not reach backend'))
    audio = Path(cfg['workspace']) / 'clip.wav'
    audio.touch()
    assert 'empty' in run(cfg, action='transcribe', file='clip.wav')['error']
    audio.write_bytes(b'RIFF')
    assert 'response_format' in run(cfg, action='transcribe', file='clip.wav', response_format='xml')['error']


@pytest.mark.parametrize('fmt,response', [
    ('json', httpx.Response(200, text='unexpected transcript')),
    ('verbose_json', httpx.Response(200, content=b'invalid', headers={'content-type': 'application/json'})),
    ('text', httpx.Response(200, content=b'<html>error</html>', headers={'content-type': 'text/html'})),
    ('json', httpx.Response(500, json={'detail': 'transcription failed'})),
])
def test_transcribe_response_errors(cfg, isolated, fmt, response):
    (Path(cfg['workspace']) / 'clip.wav').write_bytes(b'RIFF')
    isolated(ready(lambda request: response))
    assert 'error' in run(cfg, action='transcribe', file='clip.wav', response_format=fmt)


def test_voices(cfg, isolated):
    payload = {'voices': [{'id': 'profile-id', 'name': 'Fixture'}]}
    def handler(request):
        assert request.url.path == '/v1/audio/voices'
        return httpx.Response(200, json=payload)
    isolated(ready(handler))
    assert run(cfg, action='voices') == payload


@pytest.mark.parametrize('response', [
    httpx.Response(200, text='not json'),
    httpx.Response(200, content=b'not json', headers={'content-type': 'application/json'}),
    httpx.Response(503, json={'detail': 'backend busy'}),
])
def test_voices_errors(cfg, isolated, response):
    isolated(ready(lambda request: response))
    assert 'error' in run(cfg, action='voices')


def test_unavailable_backend_auto_start_failure(cfg):
    result = run(cfg, action='voices')
    assert not result['running'] and 'not installed' in result['error']


def test_backend_disappears(cfg, isolated):
    def fail(request):
        raise httpx.ConnectError('fixture disconnected', request=request)
    isolated(ready(fail))
    result = run(cfg, action='speak', text='hello')
    assert 'voice status' in result['error'] and 'voicestudio.url' in result['error']


def test_auto_start_then_request(cfg, isolated, monkeypatch):
    calls = []
    async def start(config):
        calls.append('start')
        return {'running': True}
    monkeypatch.setattr(voicestudio, 'start', start)
    def handler(request):
        if request.url.path == '/health':
            return httpx.Response(503, json={'status': 'starting'})
        return httpx.Response(200, json={'voices': []})
    isolated(handler)
    assert run(cfg, action='voices') == {'voices': []}
    assert calls == ['start']
