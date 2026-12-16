import asyncio
import os
from contextlib import AsyncExitStack
# Versions of the `mcp` package expose different client APIs:
#   - mcp v1 (used by the .venv runtime): top-level Client(transport) wraps a
#     transport object yielded by stdio_client/streamable_http_client.
#   - older mcp (used by the system 3.14 python): no top-level Client; use
#     ClientSession(read_stream, write_stream) with stream tuples.
# Import whichever is available so the module loads in both environments.
try:
    from mcp import Client as _MCPClient, StdioServerParameters, stdio_client
    from mcp.client.streamable_http import streamable_http_client
    _NEW_MCP = True
except ImportError:  # pragma: no cover - older mcp
    from mcp import StdioServerParameters, stdio_client
    from mcp.client.session import ClientSession as _MCPClient
    from mcp.client.streamable_http import streamable_http_client
    _NEW_MCP = False
import httpx2

STATUS={}
WANTED=set()  # servers explicitly pinned by the UI toggle (app-session scoped)
ACTIVE=[]     # live MCPTools instances (running agents)

async def set_enabled(name,on):
    """Flip a server's runtime state: record it and apply to any running agents."""
    if on:WANTED.add(name)
    else:WANTED.discard(name)
    errors=[]
    for inst in list(ACTIVE):
        if name not in inst.servers:continue
        try:
            if on:await inst.connect(name)
            else:await inst.disconnect(name)
        except Exception as e:errors.append(str(e))
    return errors

class MCPTools:
    def __init__(self,servers,wanted=None):
        self.servers=servers;self.stacks={};self.sessions={};self.tools=[];self.routes={};self.names={};self.errors=[]
        # wanted=None preserves the old eager behavior (connect everything);
        # an explicit set enables lazy per-server startup.
        self.enabled=set(servers) if wanted is None else set(wanted)
        self._owners={}
        self._locks={}
        self._closing=False

    async def __aenter__(self):
        # Only pre-enabled servers spawn — everything else connects lazily.
        for name in list(self.enabled):
            try:await self.connect(name)
            except Exception:pass
        for name,cfg in self.servers.items():
            if cfg.get('disabled'):STATUS[name]={'state':'disabled','tools':0,'error':None,'active':False}
            elif name not in self.sessions and not any(name in m.sessions for m in ACTIVE):STATUS[name]={'state':'off','tools':0,'error':STATUS.get(name,{}).get('error'),'active':False}
        ACTIVE.append(self)
        return self

    async def connect(self,name):
        # MCP stdio/HTTP contexts may hold AnyIO cancel scopes. Enter and exit
        # on the same task, including when a UI toggle arrives on another task.
        async with self._locks.setdefault(name,asyncio.Lock()):
            if self._closing:raise RuntimeError('Agent session has ended')
            if name in self.sessions:return
            ready=asyncio.get_running_loop().create_future()
            stop=asyncio.Event()
            async def own():
                try:
                    await self._open(name)
                    ready.set_result(None)
                    await stop.wait()
                except BaseException as exc:
                    if not ready.done():ready.set_exception(exc)
                    elif isinstance(exc,asyncio.CancelledError):raise
                    else:self.errors.append({'server':name,'error':str(exc)})
                finally:
                    if name in self.stacks:await self._close(name)
            task=asyncio.create_task(own(),name='mccode-mcp-'+name)
            self._owners[name]=(task,stop)
            try:
                await asyncio.wait_for(asyncio.shield(ready),timeout=60)
            except BaseException:
                stop.set()
                if not ready.done():
                    ready.cancel()
                    task.cancel()
                await asyncio.gather(task,return_exceptions=True)
                self._owners.pop(name,None)
                raise

    async def _open(self,name):
        cfg=self.servers.get(name)
        if not cfg or cfg.get('disabled'):raise ValueError(f'No MCP server named {name!r}')
        if name in self.sessions:return
        index=list(self.servers).index(name)
        STATUS[name]={'state':'connecting','tools':0,'error':None,'active':True}
        st=AsyncExitStack();await st.__aenter__()
        try:
            if cfg.get('url'):
                if _NEW_MCP:
                    http=await st.enter_async_context(httpx2.AsyncClient(headers=cfg.get('headers',{})))
                    transport=streamable_http_client(cfg['url'],http_client=http)
                    session=await st.enter_async_context(_MCPClient(transport))
                else:
                    # older mcp: streamable_http_client yields a (read, write, session_cb) tuple
                    read_stream,write_stream,_=await st.enter_async_context(
                        streamable_http_client(cfg['url'],headers=cfg.get('headers',{})))
                    session=await st.enter_async_context(_MCPClient(read_stream,write_stream))
            else:
                params=StdioServerParameters(command=cfg['command'],args=cfg.get('args',[]),env=os.environ|cfg.get('env',{}),cwd=cfg.get('cwd'))
                if _NEW_MCP:
                    session=await st.enter_async_context(_MCPClient(params))
                else:
                    read_stream,write_stream=await st.enter_async_context(stdio_client(params))
                    session=await st.enter_async_context(_MCPClient(read_stream,write_stream))
            listing=await session.list_tools()
            for i,t in enumerate(listing.tools):
                alias=f'mcp_{index}_{i}'
                self.routes[alias]=(session,t.name);self.names[alias]=name
                self.tools.append({'type':'function','function':{'name':alias,'description':f'{name}: {t.name}. {t.description or ""}','parameters':t.input_schema}})
            self.sessions[name]=session;self.stacks[name]=st
            STATUS[name]={'state':'ok','tools':len(listing.tools),'error':None,'active':True}
        except BaseException as e:
            STATUS[name]={'state':'error','tools':0,'error':str(e),'active':False}
            self.errors.append({'server':name,'error':str(e)})
            try:await st.aclose()
            except Exception:pass
            raise

    async def disconnect(self,name):
        async with self._locks.setdefault(name,asyncio.Lock()):
            pair=self._owners.pop(name,None)
            if pair:
                task,stop=pair
                stop.set()
                await asyncio.shield(task)

    async def _close(self,name):
        dead={a for a,s in self.names.items() if s==name}
        for a in dead:self.routes.pop(a,None);self.names.pop(a,None)
        self.tools=[t for t in self.tools if t['function']['name'] not in dead]
        session=self.sessions.pop(name,None)
        st=self.stacks.pop(name,None)
        if session and 'computer' in name.lower() and 'use' in name.lower():
            # A GUI control session may still hold the on-screen overlay and the
            # hidden cursor. Ask the server to end it cleanly before teardown so
            # a failed run cannot leave the user's pointer missing.
            try:
                await asyncio.wait_for(session.call_tool('end_computer_use',{}),5)
            except Exception:pass
        if st:
            try:await st.aclose()
            except Exception as e:self.errors.append({'server':name,'error':str(e)})
        if not any(name in inst.sessions for inst in ACTIVE):
            STATUS[name]={'state':'off','tools':0,'error':None,'active':False}

    async def call(self,name,args):
        session,tool=self.routes[name]
        result=await session.call_tool(tool,args)
        return result.model_dump(mode='json')

    async def __aexit__(self,*args):
        if self in ACTIVE:ACTIVE.remove(self)
        self._closing=True
        for name in list(self._owners):
            await self.disconnect(name)
        return False
