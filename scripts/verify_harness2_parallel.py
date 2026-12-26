"""Live three-trial smoke test in an isolated project; no service deployment."""
import asyncio
import json
import sys
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mccode.store import config, DATA
from mccode.harness2.engine import run_task


async def main():
    work = DATA / 'harness2/validation' / ('parallel-' + uuid.uuid4().hex[:8])
    source = work / 'project'
    source.mkdir(parents=True)
    (source / 'calc.py').write_text('def total(a, b):\n    return a - b\n')
    cfg = config() | {'workspace': str(source), 'mcp_servers': {},
        'harness2': {'mode': 'parallel', 'k': 3, 'max_rounds': 8,
                     'stage_timeout': 120, 'run_timeout': 200}}
    # This fixture only needs a tiny response; leave the user's profiles intact.
    cfg['profiles'] = [p | {'max_tokens': 1024} for p in cfg['profiles']]
    began = time.perf_counter()
    events = []

    async def emit(event):
        events.append(event | {'elapsed': round(time.perf_counter() - began, 3)})
        if event.get('type') in ('status', 'tool_start', 'agent_done', 'provider_error'):
            print(json.dumps({k: event.get(k) for k in ('type', 'agent', 'message', 'tool')})[:1000], flush=True)

    reply = await run_task(cfg,
        'Fix calc.py so total(7,5) equals 12. Read the file, make the minimal change, '
        'then use the python tool to execute an assertion that total(7,5)==12. '
        'Do not delegate this tiny task. Do not use terminal, network, installs, '
        'background processes, or files outside your trial workspace. Reply briefly.', emit)
    adopted = next((e for e in events if e['type'] == 'harness2_done'), {})
    verified = {}
    exec((source / 'calc.py').read_text(), verified)
    ok = adopted.get('adopted') and verified['total'](7, 5) == 12
    report = {'ok': bool(ok), 'wall_s': round(time.perf_counter() - began, 3),
              'first_progress_s': events[0]['elapsed'] if events else None,
              'record': adopted.get('record'), 'reply': reply, 'events': events}
    (work / 'result.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps({k: v for k, v in report.items() if k not in ('events', 'reply')}), flush=True)
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(asyncio.run(main()))
