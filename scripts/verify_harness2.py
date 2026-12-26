r"""Live, isolated Harness² smoke test using a configured model profile.

Run from McCode: .venv\Scripts\python scripts\verify_harness2.py --mode seq
No project files are submitted: the workspace contains a synthetic fixture only.
"""
import argparse
import asyncio
import json
import sys
import uuid
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from mccode.store import config,DATA
from mccode.harness2 import engine,library


async def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode',choices=('seq','agg'),default='seq')
    parser.add_argument('--profile',default=None)
    args=parser.parse_args()
    root=DATA/'harness2'/'validation'/uuid.uuid4().hex[:10]
    workspace=root/'workspace';workspace.mkdir(parents=True)
    (workspace/'input.txt').write_text('alpha=7\nbeta=5\n',encoding='utf-8')
    # Keep synthetic lessons out of the production experience library.
    engine.DATA=root/'data';library.DATA=root/'data'
    cfg=config()|{'workspace':str(workspace),'auto_fallback':False,
                  'harness2':{'k':1,'mode':args.mode,'classify':False,
                              'reflect':False,'max_rounds':24,
                              'stage_timeout':600,'run_timeout':1800}}
    events=[]
    async def emit(event):
        events.append(event)
        if event.get('type')=='status':print(event.get('message',''),flush=True)
    result={'mode':args.mode,'profile':args.profile or cfg['default_profile'],
            'workspace':str(workspace),'ok':False}
    try:
        reply=await engine.run_task(cfg,
            'Read input.txt. Create answer.json containing exactly the JSON object '
            '{"sum":12,"product":35}, computed from alpha and beta. '
            'Do not modify input.txt. Briefly report the file you created.',
            emit,profile=args.profile)
        answer=json.loads((workspace/'answer.json').read_text('utf-8'))
        summaries=list((root/'data'/'harness2'/'runs').glob('*/summary.json'))
        summary=json.loads(summaries[0].read_text('utf-8'))
        result.update(reply=reply,answer=answer,record=str(summaries[0]),
                      ok=answer=={'sum':12,'product':35}
                         and (workspace/'input.txt').read_text()=='alpha=7\nbeta=5\n'
                         and summary['selection']['ok']
                         and not any(s['fell_back'] for s in summary['stages']))
    except Exception as exc:
        result['error']=f'{type(exc).__name__}: {exc}'
    finally:
        (root/'events.json').write_text(json.dumps(events,indent=2),encoding='utf-8')
        report=root/'result.json'
        report.write_text(json.dumps(result,indent=2),encoding='utf-8')
        print(json.dumps(result,indent=2),flush=True)
        print(f'Report: {report}',flush=True)
    return 0 if result['ok'] else 1


if __name__=='__main__':
    sys.exit(asyncio.run(main()))
