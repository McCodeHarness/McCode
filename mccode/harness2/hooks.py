"""hooks.json engine — the harness component that acts INSIDE the tool loop.

Schema (Claude-Code style, command hooks only):

    {"hooks": {"PreToolUse":  [{"matcher": "terminal", "hooks": [{"type": "command", "command": "..."}]}],
               "PostToolUse": [{"matcher": "*",        "hooks": [{"type": "command", "command": "..."}]}]}}

Each command runs through PowerShell with the event as JSON on stdin:
{tool_name, tool_input}; PostToolUse adds tool_response. A command that prints
a JSON object with "decision": "block" and "reason" denies the call at
PreToolUse or sends the reason back to the model at PostToolUse. Hooks are
fast, non-interactive, and capped at 15 seconds.
"""
import asyncio,json,fnmatch,os
from pathlib import Path

from ..tools import hidden_process_options

TIMEOUT=15

async def _terminate(p):
    if p.returncode is not None:return
    if os.name=='nt':
        killer=await asyncio.create_subprocess_exec(
            'taskkill','/PID',str(p.pid),'/T','/F',
            stdout=asyncio.subprocess.DEVNULL,stderr=asyncio.subprocess.DEVNULL,
            **hidden_process_options())
        await killer.wait()
    else:
        import signal
        try:os.killpg(p.pid,signal.SIGKILL)
        except ProcessLookupError:pass
    if p.returncode is None:
        try:p.kill()
        except ProcessLookupError:pass
    await p.wait()

class Hooks:
    def __init__(self,harness_dir):
        self.entries={'PreToolUse':[],'PostToolUse':[]}
        self.dir=Path(harness_dir) if harness_dir else None
        doc={}
        if self.dir and (self.dir/'hooks.json').is_file():
            try:doc=json.loads((self.dir/'hooks.json').read_text('utf-8'))
            except (json.JSONDecodeError,OSError):doc={}
        hooks=doc.get('hooks') if isinstance(doc,dict) else {}
        if not isinstance(hooks,dict):hooks={}
        for event in self.entries:
            for entry in hooks.get(event) or []:
                if not isinstance(entry,dict):continue
                cmds=[h['command'] for h in entry.get('hooks') or []
                      if isinstance(h,dict) and h.get('type')=='command' and str(h.get('command','')).strip()]
                if cmds:self.entries[event].append((str(entry.get('matcher') or '*'),cmds))

    def __bool__(self):return any(self.entries.values())

    async def fire(self,event,tool_name,tool_input,tool_response=None):
        """Run matching hooks; return a list of reasons. A PreToolUse reason blocks the call."""
        payload={'tool_name':tool_name,'tool_input':tool_input}
        if tool_response is not None:payload['tool_response']=tool_response
        reasons=[]
        for matcher,cmds in self.entries[event]:
            if not fnmatch.fnmatchcase(tool_name,matcher):continue
            for cmd in cmds:
                reason=await self._run(cmd,payload)
                if reason:reasons.append(reason)
        return reasons

    async def _run(self,cmd,payload):
        try:
            p=await asyncio.create_subprocess_exec(
                'powershell','-NoProfile','-NonInteractive','-Command',cmd,
                cwd=str(self.dir) if self.dir else None,
                stdin=asyncio.subprocess.PIPE,stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
                **(hidden_process_options() if os.name=='nt' else {'start_new_session':True}))
            try:
                out,_=await asyncio.wait_for(p.communicate(json.dumps(payload).encode('utf-8')),TIMEOUT)
            except TimeoutError:
                await _terminate(p);return f'hook timed out after {TIMEOUT}s: {cmd[:80]}'
            except asyncio.CancelledError:
                await asyncio.shield(_terminate(p));raise
        except (OSError,asyncio.CancelledError) as exc:
            if isinstance(exc,asyncio.CancelledError):raise
            return f'hook failed to start: {exc}'
        text=out.decode('utf-8','replace').strip()
        if not text:return ''
        try:
            doc=json.loads(text)
            if isinstance(doc,dict) and doc.get('decision')=='block':
                return str(doc.get('reason') or 'blocked by harness hook')
            if isinstance(doc,dict) and doc.get('decision')=='continue':return ''
        except json.JSONDecodeError:pass
        # Non-JSON stdout at PostToolUse-style sites is still a useful note; at
        # PreToolUse a malformed answer never blocks.
        return ''

def for_run(cfg):
    """The hook engine for one run, or None when the active harness has no hooks.json."""
    if cfg.get('_h2_restricted') is not None:return None
    h=cfg.get('_harness') or {}
    d=h.get('dir')
    if not d or not (Path(d)/'hooks.json').is_file():return None
    return Hooks(d)
