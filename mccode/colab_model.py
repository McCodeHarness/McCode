"""Colab-hosted LLM as a first-class, selectable model profile.

Runs Ollama (OpenAI-compatible /v1) on the authenticated Colab GPU runtime
behind a named Cloudflare tunnel (quick tunnels are edge-blocked from Colab
IPs). The provider base_url in config stays fixed at
http://127.0.0.1:5123/colab/v1; this module stores the live tunnel URL in
data/colab-model.json and the server proxies requests through.
Bring-up is automatic on first use of a colab-provider profile.
"""
import asyncio
import base64
import json
import re
import time
from contextlib import suppress

import httpx

from . import mcp_client, store

STATE = 'colab-model.json'
SESSION = 'mccode-llm'
MODEL = 'qwen3:8b'
GPUS = ['L4', 'T4']
BUDGET = 900
import os
TUNNEL_HOST = os.getenv('MCCODE_TUNNEL_HOST', '')
TUNNEL_ID = os.getenv('MCCODE_TUNNEL_ID', '')
TUNNEL_CREDS = 'colab-tunnel.json'
_task = None


def _path():
    return store.DATA / STATE


def state():
    if _path().exists():
        with suppress(Exception):
            data = json.loads(_path().read_text('utf-8-sig'))
            data['starting'] = bool(_task and not _task.done())
            return data
    return {'state': 'off', 'starting': bool(_task and not _task.done())}


def _save(**fields):
    current = state()
    current.update(fields)
    _path().write_text(json.dumps(current, indent=2), 'utf-8')


def tunnel_url():
    if state().get('state') == 'ready':
        return state().get('tunnel_url')
    return None


def _text(result):
    parts = [block.get('text', '') for block in result.get('content', []) if block.get('type') == 'text']
    return '\n'.join(parts)


def _blocks(result):
    out = []
    for block in result.get('content', []):
        if block.get('type') != 'text':
            continue
        text = (block.get('text') or '').strip()
        if text.startswith('{'):
            with suppress(Exception):
                out.append(json.loads(text))
    return out


def _pid(text):
    match = re.search(r'process_id"?\s*[:=]\s*"?([A-Za-z0-9_-]+)', text)
    return match.group(1) if match else None


async def _alive(url):
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(8)) as c:
            resp = await c.get(url.rstrip('/') + '/v1/models')
            return resp.status_code == 200
    except Exception:
        return False


async def _raw(mcp, name, **args):
    alias = next(a for a, (_, tool) in mcp.routes.items() if tool == name)
    return await mcp.call(alias, args)


async def _call(mcp, name, **args):
    text = _text(await _raw(mcp, name, **args))
    if 'Error executing tool' in text or 'Unknown session' in text:
        raise ValueError(f'{name}: {text[:400]}')
    return text


async def _jcall(mcp, name, **args):
    result = await _raw(mcp, name, **args)
    text = _text(result)
    if 'Error executing tool' in text:
        raise ValueError(f'{name}: {text[:400]}')
    return _blocks(result), text


async def _run(mcp, argv, session=SESSION):
    """colab_run_command returning the parsed envelope; raises on failure."""
    data, _ = await _jcall(mcp, 'colab_run_command', argv=argv, session=session)
    env = data[0] if data else {}
    if env.get('status') != 'exited' and env.get('process_id'):
        env = await _wait_exit(mcp, env['process_id'], 600, session=session)
    if env.get('status') not in ('exited',) or env.get('exit_code') not in (0, None):
        raise ValueError(f"remote {argv[-1][:80]!r} failed: {(env.get('stderr') or env.get('stdout') or str(env))[:300]}")
    return env


async def _run_ok(mcp, argv, session=SESSION):
    """Like _run but returns a bool instead of raising."""
    data, _ = await _jcall(mcp, 'colab_run_command', argv=argv, session=session)
    env = data[0] if data else {}
    if env.get('status') != 'exited' and env.get('process_id'):
        env = await _wait_exit(mcp, env['process_id'], 600, session=session)
    return env.get('status') == 'exited' and env.get('exit_code') in (0, None)


async def _start(mcp, argv, session=SESSION):
    data, _ = await _jcall(mcp, 'colab_process_start', argv=argv, session=session)
    env = data[0] if data else {}
    pid = env.get('process_id') or _pid(str(env))
    if not pid:
        raise ValueError(f'process start returned no id: {str(env)[:300]}')
    return pid


async def _wait_exit(mcp, pid, timeout, session=SESSION):
    deadline = time.time() + timeout
    while time.time() < deadline:
        data, _ = await _jcall(mcp, 'colab_process_status', process_id=pid, session=session)
        env = data[0] if data else {}
        if env.get('status') == 'exited':
            if env.get('exit_code') not in (0, None):
                out, _ = await _jcall(mcp, 'colab_process_output', process_id=pid, session=session, stream='stderr')
                tail = (out[0].get('data') or out[0].get('stderr') or '')[-400:] if out else ''
                raise ValueError(f'remote process {pid[:8]} exited {env.get("exit_code")}: {tail}')
            return env
        await asyncio.sleep(8)
    raise ValueError(f'remote process {pid[:8]} did not finish within {timeout}s')


async def _output(mcp, pid, stream='stderr', session=SESSION):
    data, _ = await _jcall(mcp, 'colab_process_output', process_id=pid, session=session, stream=stream)
    if not data:
        return ''
    env = data[0]
    return env.get('data') or env.get(stream) or env.get('output') or ''


async def _bringup(cfg, note=None):
    started = time.time()

    async def tell(text):
        if note:
            with suppress(Exception):
                await note(min(time.time() - started, BUDGET), text)

    servers = cfg.get('mcp_servers', {})
    if 'colab' not in servers:
        raise ValueError('No colab MCP server is configured on this host.')
    async with mcp_client.MCPTools({'colab': servers['colab']}, wanted={'colab'}) as tools:
        await tell('Checking the Colab GPU worker')
        health = await _call(tools, 'colab_health')
        sessions, _ = await _jcall(tools, 'colab_sessions')
        tracked = {s.get('name'): s for s in sessions}
        existing = tracked.get(SESSION) or {}
        if existing.get('name') and not existing.get('active'):
            with suppress(Exception):
                await _call(tools, 'colab_stop', session=SESSION)
            existing = {}
        if not existing:
            gpu = None
            failures = []
            for candidate in GPUS + [None]:
                try:
                    await _call(tools, 'colab_start', session=SESSION, gpu=candidate)
                    gpu = candidate or 'cpu'
                    break
                except Exception as exc:
                    if 'already exists' in str(exc):
                        gpu = candidate or 'cpu'
                        break
                    failures.append(str(exc))
            if gpu is None:
                raise ValueError('No Colab runtime could be allocated: ' + failures[-1][:300])
            _save(session=SESSION, gpu=gpu, model=MODEL)
        gpu = state().get('gpu') or 'unknown'
        await tell(f'Colab {gpu} runtime ready; installing Ollama')
        with suppress(Exception):
            await _call(tools, 'colab_keepalive', session=SESSION)

        if not await _run_ok(tools, ['/bin/bash', '-lc', 'command -v ollama']):
            install_id = await _start(tools, ['/bin/bash', '-lc',
                'apt-get update -qq && apt-get install -y -qq zstd curl && '
                'curl -fsSL https://ollama.com/install.sh | sh && command -v ollama'])
            await _wait_exit(tools, install_id, 600)
        await _start(tools, ['/bin/bash', '-lc',
            'ss -tln | grep -q ":11434 " || exec ollama serve'])
        for _ in range(60):
            if await _run_ok(tools, ['/bin/bash', '-lc', 'curl -sf localhost:11434/api/version']):
                break
            await asyncio.sleep(2)
        else:
            raise ValueError('Ollama did not start on the Colab runtime.')

        if not await _run_ok(tools, ['/bin/bash', '-lc',
            f'ollama list | grep -q "^{MODEL.split(":")[0]}"']):
            await tell(f'Pulling {MODEL} on Colab (first run downloads several GB)')
            pull_id = await _start(tools, ['/bin/bash', '-lc', f'ollama pull {MODEL}'])
            await _wait_exit(tools, pull_id, 600)

        await tell('Opening the tunnel to the Colab model')
        if not TUNNEL_HOST or not TUNNEL_ID: raise ValueError('Set MCCODE_TUNNEL_HOST and MCCODE_TUNNEL_ID.')
        creds = store.DATA / TUNNEL_CREDS
        if not creds.exists():
            raise ValueError(f'{TUNNEL_CREDS} is missing from the data directory.')
        creds_b64 = base64.b64encode(creds.read_bytes()).decode()
        config_b64 = base64.b64encode((
            f'tunnel: {TUNNEL_ID}\n'
            'credentials-file: /content/mccode-tunnel.json\n'
            'ingress:\n'
            f'  - hostname: {TUNNEL_HOST}\n'
            '    service: http://localhost:11434\n'
            '    originRequest:\n'
            '      httpHostHeader: localhost:11434\n'
            '  - service: http_status:404\n').encode()).decode()
        await _run(tools, ['/bin/bash', '-lc',
            'command -v cloudflared >/dev/null || '
            '(curl -fsSL -o /usr/local/bin/cloudflared '
            'https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 '
            '&& chmod +x /usr/local/bin/cloudflared); '
            f'echo {creds_b64} | base64 -d > /content/mccode-tunnel.json; '
            f'echo {config_b64} | base64 -d > /content/mccode-tunnel.yml'])
        await _run_ok(tools, ['/bin/bash', '-lc',
            'pkill -f "cloudflared.*mccode-tunne[l]" 2>/dev/null; '
            'pkill -f "R0:localhost:1143[34]" 2>/dev/null; true'])
        await _start(tools, ['/bin/bash', '-lc',
            'exec cloudflared tunnel --config /content/mccode-tunnel.yml run'])

        url = 'https://' + TUNNEL_HOST
        await tell(f'Tunnel up at {url}; waiting for it to become reachable')
        deadline = time.time() + 180
        while time.time() < deadline:
            if await _alive(url):
                break
            await asyncio.sleep(6)
        else:
            raise ValueError(f'The Colab tunnel {url} did not answer /v1/models.')
        _save(state='ready', session=SESSION, gpu=gpu, model=MODEL,
              tunnel_url=url, error=None, started_at=time.time())
        return state()


async def ensure_started(cfg, note=None):
    """Bring the Colab model up if needed; returns the live tunnel URL."""
    global _task
    current = state()
    if current.get('state') == 'ready' and await _alive(current.get('tunnel_url', '')):
        return current['tunnel_url']
    if _task is None or _task.done():
        _save(state='starting', error=None)
        _task = asyncio.create_task(_bringup(cfg, note))
    try:
        await asyncio.wait_for(asyncio.shield(_task), timeout=BUDGET)
    except Exception as exc:
        _save(state='error', error=str(exc))
        raise ValueError(f'Colab model bring-up failed: {exc}') from exc
    return state()['tunnel_url']


async def stop(cfg):
    global _task
    servers = cfg.get('mcp_servers', {})
    if 'colab' in servers:
        async with mcp_client.MCPTools({'colab': servers['colab']}, wanted={'colab'}) as tools:
            with suppress(Exception):
                await _call(tools, 'colab_stop', session=SESSION)
    _save(state='off', tunnel_url=None)
    if _task and not _task.done():
        _task.cancel()
        with suppress(asyncio.CancelledError):
            await _task
