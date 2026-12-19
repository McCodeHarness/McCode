"""Live-model proof that a Harness² trial can execute failing and passing tests."""
import asyncio,json,sys,uuid
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from mccode.store import config,DATA
from mccode.harness2.engine import default_tree
from mccode.harness2.rollout import rollout,_seed_workspace,apply_back

async def main():
    work=DATA/'harness2'/'validation'/('execution-'+uuid.uuid4().hex[:8])
    source=work/'source';source.mkdir(parents=True)
    (source/'calc.py').write_text('def total(a,b):\n    return a-b\n',encoding='utf-8')
    (source/'test_calc.py').write_text('from calc import total\ndef test_total():\n    assert total(7,5)==12\n',encoding='utf-8')
    manifest,_=_seed_workspace(source,work/'snapshot')
    cfg=config()|{'workspace':str(source),'mcp_servers':{},'auto_fallback':False,
                  '_h2_snapshot':str(work/'snapshot'),'_h2_manifest':manifest,
                  '_h2_max_rounds':16,'_h2_stage_timeout':600}
    async def emit(e):
        if e.get('type')=='status':print(e.get('message',''),flush=True)
    rv=await rollout(cfg,'execution','Fix calc.py so total(7,5) returns 12. '
        'First run the existing pytest test to capture its failure, then repair calc.py, '
        'then rerun pytest and inspect its exit code. Use the python tool with '
        'subprocess.run([sys.executable,"-m","pytest","-q"],capture_output=True,text=True) '
        'and print the exit code and output. Do not edit test_calc.py. '
        'Do not use network, install packages, write memory, or start background processes.',
        default_tree(),work,emit)
    codes=[]
    for check in rv.checks:
        result=check.get('result') or {}
        if isinstance(result,dict):codes.append(result.get('output',''))
    observed='\n'.join(codes)
    ok=rv.ok and 'failed' in observed and 'passed' in observed
    if ok:apply_back(rv,source,work/'backups')
    report={'ok':ok,'record':str(work),'checks':rv.checks,'error':rv.error,'reply':rv.final_text}
    (work/'result.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps({'ok':ok,'record':str(work),'error':rv.error}),flush=True)
    return 0 if ok else 1

if __name__=='__main__':sys.exit(asyncio.run(main()))
