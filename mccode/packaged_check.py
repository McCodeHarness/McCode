"""No-credit executable smoke check. Uses only an isolated temporary workspace."""
import asyncio, json, tempfile, traceback
from pathlib import Path
from .store import ROOT, DEFAULT
from .tools import ToolRuntime, python_executable

async def check():
    from . import terminal_service
    async def isolated(*a,**k):return None
    terminal_service.broker_request=isolated
    # The executable smoke check is intentionally noninteractive. Unit tests
    # cover the Windows auto-elevation path; packaged checks must not open UAC.
    terminal_service.auto_elevate_enabled=lambda:False
    with tempfile.TemporaryDirectory(prefix='mccode-exe-check-') as folder:
        runtime=ToolRuntime(DEFAULT|{'workspace':folder},None,None)
        result={}
        try:
            from PySide6.QtCore import qVersion
            from PySide6.QtWidgets import QApplication
            from PySide6.QtWebEngineCore import QWebEngineProfile
            qt=QApplication.instance() or QApplication(['McCode compiled check'])
            profile=QWebEngineProfile(qt)
            result['qt_chromium']=qVersion()
            profile.deleteLater();qt.processEvents()
            result['python_runtime']=python_executable()
            py=await runtime.run('python',{'code':'from pathlib import Path\nPath("proof.txt").write_text(str(6*7))\nprint(6*7)'})
            assert py['exit_code']==0 and Path(folder,'proof.txt').read_text()=='42',py
            result['python']='passed'
            ps=await runtime.run('terminal',{'command':'Write-Output (6 * 7)'})
            assert ps['exit_code']==0 and '42' in ps['output'],ps
            result['terminal']='passed'
            console=await runtime.run('python',{'code':'import ctypes\nprint(ctypes.windll.kernel32.GetConsoleWindow())'})
            assert console['exit_code']==0 and console['output'].strip()=='0',console
            result['hidden_console']='passed'
            from .agent import recent_prompts,normalize_message
            assert recent_prompts([{'role':'user','content':str(i)} for i in range(6)])==['2','3','4','5']
            assert normalize_message({'function_call':{'name':'python','arguments':{'code':'print(42)'}}})['tool_calls'][0]['id']
            result['context_recovery_and_tool_calls']='passed'
            from .harness2.engine import default_tree,settings
            from .harness2.surface import validate
            from .harness2.runtime import RestrictedRuntime
            from .vision import prepare_messages
            from .voicestudio import DEFAULT_EXE
            validate(default_tree())
            from . import agent_docs, capsules, collaboration, colorlab, core_powerups, creative_studio, egm_rea, evolution, improvements, innovation_routes, insights, localization
            assert not improvements.validate() and len(improvements.catalog()) == 100
            assert innovation_routes.router and capsules.EXCLUDED_DIRS and creative_studio.ASPECTS
            assert localization.SOURCE_EXTENSIONS and agent_docs.SCENARIO_LIBRARY and egm_rea.REVIEW_LENSES
            assert collaboration.default_boundaries() is not None and colorlab.convert('#8b5cf6')['rgb']['r'] == 139
            assert evolution.base_genome().get('overlays') is not None and insights.SOURCE_EXTS and core_powerups.CORE_DIR
            scoped=RestrictedRuntime({'workspace':folder,'_h2_restricted':{'writable':['.']}})
            await scoped.run('write_file',{'path':'harness-proof.txt','content':'42'})
            assert '42' in str(await scoped.run('read_file',{'path':'harness-proof.txt'}))
            try:
                await scoped.run('terminal',{'command':'echo should-not-run'})
                raise AssertionError('Trial runtime allowed a shell')
            except ValueError:pass
            assert callable(prepare_messages) and DEFAULT_EXE
            assert settings({})['k']==3 and settings({})['mode']=='parallel'
            result['harness2_vision_voicestudio_imports']='passed'
            result['innovation_module_imports']='passed'
            found=await runtime.run('search_text',{'query':'42'})
            assert any(x['path'].endswith('proof.txt') for x in found['results']),found
            cmd=await runtime.run('terminal',{'shell':'cmd','command':'echo 42'})
            assert cmd['exit_code']==0 and cmd['output'].strip()=='42',cmd
            result['discovery_and_cmd']='passed'
            shot=await runtime.run('computer',{'action':'screenshot'})
            assert shot['image_url'].startswith('data:image/png;base64,')
            result['computer_screenshot']='passed'
            from .mcp_client import MCPTools
            async with MCPTools({'fixture':{'command':python_executable(('mcp',)),'args':[str(ROOT/'tests'/'mcp_fixture.py')]}}) as mcp:
                assert not mcp.errors,mcp.errors
                assert mcp.tools,'No MCP fixture tools'
                called=await mcp.call(mcp.tools[0]['function']['name'],{'a':20,'b':22})
                assert '42' in json.dumps(called),called
            result['mcp_stdio']='passed'
            from . import vault
            payload=b'McCode encrypted-vault check'
            encrypted=vault.win32crypt.CryptProtectData(payload,'McCode check',None,None,None,0)
            assert vault.win32crypt.CryptUnprotectData(encrypted,None,None,None,0)[1]==payload
            result['vault_encryption']='passed'
        finally:
            await runtime.close()
            try:await terminal_service.terminal().kill()
            except Exception:pass
        return result

def main():
    try:result={'ok':True,'checks':asyncio.run(check())}
    except Exception:result={'ok':False,'error':traceback.format_exc()}
    (ROOT/'data'/'packaged-check.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    return 0 if result['ok'] else 1
