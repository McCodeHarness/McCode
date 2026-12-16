import asyncio,json
import httpx
import pytest
from mccode import agent,store

def configured(tmp_path):
    return store.DEFAULT|{'workspace':str(tmp_path),'providers':[{'id':'test','base_url':'http://test','api_key':'test-key'}],'profiles':[{'id':'main','provider':'test','model':'main-model'},{'id':'worker','provider':'test','model':'worker-model'},{'id':'jev','name':'JEV','provider':'test','model':'worker-model'}],'default_profile':'main'}


@pytest.mark.parametrize('message,model,compact', [
    ('hello', 'sc117-qwen4-35b-a3b:ud-q3-k-xl', True),
    ('hello, inspect my project', 'sc117-qwen4-35b-a3b:ud-q3-k-xl', False),
    ('hello', 'another-model', False),
])
def test_local_qwen_greeting_and_request_estimate(tmp_path, monkeypatch, message, model, compact):
    events = []
    calls = []
    (tmp_path / 'AGENTS.md').write_text('Preserve workspace guidance.', encoding='utf-8')
    async def complete(cfg, profile, messages, tools=None, **kwargs):
        assert any(event.get('phase') == 'model_request_start' for event in events)
        calls.append((messages, tools))
        return {'role': 'assistant', 'content': 'Hello!'}, {}
    monkeypatch.setattr(agent, 'completion', complete)
    cfg = configured(tmp_path) | {
        'providers': [{'id': 'ollama-local', 'base_url': 'http://127.0.0.1:11434/v1'}],
        'profiles': [{'id': 'local', 'provider': 'ollama-local', 'model': model, 'context_tokens': 16384}],
        'default_profile': 'local', '_todos': [], 'mcp_servers': {},
    }
    async def run():
        async def emit(event):
            events.append(event)
        return await agent.run_agent(cfg, [{'role': 'user', 'content': message}], emit)
    assert asyncio.run(run()) == 'Hello!'
    sent_messages, sent_tools = calls[0]
    assert sent_messages[-1]['content'] == message
    if compact:
        assert sent_tools == []
        assert len(sent_messages) == 2
        assert 'Preserve workspace guidance.' in sent_messages[0]['content']
        assert 'Tor Browser' in sent_messages[0]['content']
    else:
        assert sent_tools
    start = next(event for event in events if event.get('phase') == 'model_request_start')
    assert start['input_chars'] > 0
    assert start['tools_schema_chars'] == len(json.dumps(sent_tools))


def test_tool_instructions_are_loaded_on_demand(tmp_path, monkeypatch):
    calls = []
    async def complete(cfg, profile, messages, tools=None, **kwargs):
        calls.append((list(messages), tools))
        if len(calls) == 1:
            return {'role': 'assistant', 'tool_calls': [{'id': 'info', 'type': 'function',
                    'function': {'name': 'tool_instructions', 'arguments': '{"name":"read_file"}'}}]}, {}
        return {'role': 'assistant', 'content': 'Ready'}, {}
    monkeypatch.setattr(agent, 'completion', complete)
    cfg = configured(tmp_path) | {'_todos': [], 'mcp_servers': {}}
    async def run():
        async def emit(event):
            pass
        return await agent.run_agent(cfg, [{'role': 'user', 'content': 'Inspect my file'}], emit)
    assert asyncio.run(run()) == 'Ready'
    first_tools = calls[0][1]
    read_schema = next(item for item in first_tools if item['function']['name'] == 'read_file')
    assert 'description' not in read_schema['function']['parameters']['properties']['path']
    assert 'path' in read_schema['function']['parameters']['required']
    result = next(message for message in calls[1][0] if message.get('tool_call_id') == 'info')
    full = json.loads(result['content'])
    assert full['schema']['function']['name'] == 'read_file'
    assert full['schema']['function']['parameters']['properties']['path']['description']


def test_tool_instructions_respect_restricted_tool_access(tmp_path, monkeypatch):
    calls = []
    async def complete(cfg, profile, messages, tools=None, **kwargs):
        calls.append((list(messages), tools))
        if len(calls) == 1:
            return {'role': 'assistant', 'tool_calls': [{'id': 'info', 'type': 'function',
                    'function': {'name': 'tool_instructions', 'arguments': '{"name":"terminal"}'}}]}, {}
        return {'role': 'assistant', 'content': 'Ready'}, {}
    monkeypatch.setattr(agent, 'completion', complete)
    cfg = configured(tmp_path) | {'_todos': [], 'mcp_servers': {}, '_h2_restricted': {'writable': []}}
    async def run():
        async def emit(event):
            pass
        return await agent.run_agent(cfg, [{'role': 'user', 'content': 'Inspect the workspace'}], emit)
    assert asyncio.run(run()) == 'Ready'
    assert not any(item['function']['name'] == 'terminal' for item in calls[0][1])
    result = next(message for message in calls[1][0] if message.get('tool_call_id') == 'info')
    assert 'not available' in json.loads(result['content'])['error']


def test_compact_tool_schemas_preserves_argument_names_and_literal_values():
    parameters = {
        'type': 'object', 'description': 'Detailed tool guidance',
        'required': ['description', 'examples', 'nested'],
        'properties': {
            'description': {'type': 'string', 'description': 'Argument guidance'},
            'examples': {'type': 'array', 'items': {'$ref': '#/$defs/description'}},
            'nested': {'type': 'object', 'properties': {
                'description': {'const': {'description': 'literal', 'examples': ['value']},
                                'default': {'description': 'default'},
                                'enum': [{'description': 'allowed'}],
                                'description': 'Nested guidance'},
            }},
        },
        '$defs': {'description': {'type': 'string', 'description': 'Definition guidance'}},
    }
    schema = {'type': 'function', 'function': {'name': 'example', 'description': 'Brief. Detailed.', 'parameters': parameters}}
    compact = agent.compact_tool_schemas([schema])[0]['function']['parameters']
    assert set(compact['properties']) == {'description', 'examples', 'nested'}
    assert compact['required'] == ['description', 'examples', 'nested']
    assert compact['properties']['examples']['items']['$ref'] == '#/$defs/description'
    assert compact['$defs']['description'] == {'type': 'string'}
    nested = compact['properties']['nested']['properties']['description']
    assert nested['const'] == {'description': 'literal', 'examples': ['value']}
    assert nested['default'] == {'description': 'default'}
    assert nested['enum'] == [{'description': 'allowed'}]
    assert 'description' not in nested
    assert parameters['properties']['description']['description'] == 'Argument guidance'


def test_provider_error_event_survives_successful_retry(tmp_path,monkeypatch):
    attempts=[];events=[]
    def respond(request):
        attempts.append(True)
        if len(attempts)==1:return httpx.Response(503,text='Lab temporarily unavailable')
        return httpx.Response(200,json={'choices':[{'message':{'role':'assistant','content':'Recovered'}}]})
    client=httpx.AsyncClient
    monkeypatch.setattr(agent.httpx,'AsyncClient',lambda **kw:client(transport=httpx.MockTransport(respond)))
    async def work():
        async def emit(e):events.append(e)
        cfg=configured(tmp_path)|{'_h2_restricted':{'writable':[]}}
        assert await agent.run_agent(cfg,[{'role':'user','content':'hi'}],emit)=='Recovered'
    asyncio.run(work())
    errors=[e for e in events if e['type']=='provider_error']
    assert len(errors)==1
    assert errors[0]['status']==503 and errors[0]['profile']=='main'
    assert 'Lab temporarily unavailable' in errors[0]['message']


def test_stream_preserves_provider_error_body(tmp_path,monkeypatch):
    def respond(request):
        return httpx.Response(200,text='data: '+json.dumps({'error':{'message':'lab overloaded','code':'busy'}})+'\n\n',
                              headers={'content-type':'text/event-stream'})
    client=httpx.AsyncClient
    monkeypatch.setattr(agent.httpx,'AsyncClient',lambda **kw:client(transport=httpx.MockTransport(respond)))
    async def work():
        async def delta(s):pass
        with pytest.raises(RuntimeError,match='lab overloaded'):
            await agent.completion(configured(tmp_path),'main',[{'role':'user','content':'hi'}],on_delta=delta)
    asyncio.run(work())

def test_stream_fragments_and_profile_routing(tmp_path,monkeypatch):
    captured=[]
    def respond(request):
        captured.append(json.loads(request.content))
        chunks=[{'choices':[{'delta':{'tool_calls':[{'index':0,'id':'call-a','function':{'name':'python','arguments':'{"co'}}]}}]}, {'choices':[{'delta':{'tool_calls':[{'index':0,'function':{'arguments':'de":"print(42)"}'}}]}}]}]
        text=''.join('data: '+json.dumps(c)+'\n\n' for c in chunks)+'data: [DONE]\n\n'
        return httpx.Response(200,text=text,headers={'content-type':'text/event-stream'})
    client=httpx.AsyncClient
    monkeypatch.setattr(agent.httpx,'AsyncClient',lambda **kw:client(transport=httpx.MockTransport(respond)))
    async def work():
        async def delta(s):pass
        msg,_=await agent.completion(configured(tmp_path),'worker',[{'role':'user','content':'test'}],on_delta=delta)
        assert captured[0]['model']=='worker-model'
        assert captured[0]['max_tokens']==16384
        call=msg['tool_calls'][0]
        assert call['id']=='call-a' and json.loads(call['function']['arguments'])=={'code':'print(42)'}
    asyncio.run(work())

def test_subagent_uses_requested_profile(tmp_path,monkeypatch):
    profiles=[]
    async def complete(cfg,profile,messages,tools=None,**kw):
        profiles.append(profile)
        if len(profiles)==1:return {'role':'assistant','tool_calls':[{'id':'delegate','type':'function','function':{'name':'subagent','arguments':json.dumps({'task':'Calculate 6*7','profile':'worker'})}}]},{}
        return {'role':'assistant','content':'42'},{}
    monkeypatch.setattr(agent,'completion',complete)
    async def work():
        async def emit(e):pass
        assert await agent.run_agent(configured(tmp_path),[{'role':'user','content':'Delegate'}],emit)=='42'
        assert profiles==[None,'worker',None]
    asyncio.run(work())

def test_long_single_turn_compacts_complete_tool_groups(tmp_path,monkeypatch):
    captured=[];events=[]
    async def complete(cfg,profile,messages,tools=None,**kw):
        captured.append(messages)
        if tools is None:return {'role':'assistant','content':'The user requested a long task. Earlier tools completed.'},{}
        return {'role':'assistant','content':'Complete'},{}
    monkeypatch.setattr(agent,'completion',complete)
    history=[{'role':'user','content':'Complete a long task'}]
    for i in range(7):
        history.extend([{'role':'assistant','tool_calls':[{'id':str(i),'type':'function','function':{'name':'read_file','arguments':'{}'}}]}, {'role':'tool','tool_call_id':str(i),'content':'x'*500}])
    async def work():
        async def emit(e):events.append(e)
        await agent.run_agent(configured(tmp_path)|{'context_chars':1500},history,emit)
    asyncio.run(work())
    assert any(e['type']=='compaction' for e in events)
    assert 'Complete a long task' in captured[0][1]['content']
    sent=captured[1];ids={c['id'] for m in sent for c in m.get('tool_calls',[])}
    assert all(m['tool_call_id'] in ids for m in sent if m['role']=='tool')

def test_screenshots_do_not_explode_context_estimate():
    context=agent.text_context([{'role':'user','content':[{'type':'image_url','image_url':{'url':'data:image/png;base64,'+'A'*1000000}}]}])
    assert len(context)<200

def test_stream_allows_nullable_tool_calls_and_choices(tmp_path,monkeypatch):
    chunks=[{'choices':[{'delta':{'content':'OK','tool_calls':None}}]},{'choices':[{'delta':None}]},{'choices':None}]
    def respond(request):return httpx.Response(200,text=''.join('data: '+json.dumps(c)+'\n\n' for c in chunks)+'data: [DONE]\n\n',headers={'content-type':'text/event-stream'})
    original=httpx.AsyncClient
    monkeypatch.setattr(agent.httpx,'AsyncClient',lambda **kw:original(transport=httpx.MockTransport(respond)))
    async def run():
        parts=[]
        async def delta(s):parts.append(s)
        result,_=await agent.completion(configured(tmp_path),'main',[{'role':'user','content':'test'}],on_delta=delta)
        assert result['content']=='OK' and parts==['OK']
    asyncio.run(run())

def _call(name,args,id):
    return {'id':id,'type':'function','function':{'name':name,'arguments':json.dumps(args)}}

def test_mixed_batch_children_overlap_unique_names_and_failure_isolation(tmp_path,monkeypatch):
    (tmp_path/'proof.txt').write_text('proof')
    events=[];started=set();both=None;parent_requests=0
    async def complete(cfg,profile,messages,tools=None,**kw):
        nonlocal parent_requests
        if profile is None:
            parent_requests+=1
            if parent_requests==1:
                return {'tool_calls':[
                    _call('read_file',{'path':'proof.txt'},'before'),
                    _call('subagent',{'name':'worker','profile':'worker','task':'Fail independently'},'bad'),
                    _call('subagent',{'name':'worker','profile':'worker','task':'Succeed independently'},'good'),
                    _call('read_file',{'path':'proof.txt'},'after'),
                ]},{}
            results={m['tool_call_id']:m['content'] for m in messages if m['role']=='tool'}
            assert list(results)==['before','bad','good','after']
            assert 'failed' in results['bad'] and 'Success' in results['good']
            return {'content':'Both children accounted for'},{}
        started.add(cfg['_agent_identity'])
        if len(started)==2:both.set()
        await asyncio.wait_for(both.wait(),2)
        assert any(e['type']=='tool_result' and e['id']=='before' for e in events)
        assert not any(e['type']=='tool_start' and e['id']=='after' for e in events)
        if messages[-1]['content']=='Fail independently':raise RuntimeError('Deliberate child failure')
        return {'content':'Success'},{}
    monkeypatch.setattr(agent,'completion',complete)
    async def work():
        nonlocal both
        both=asyncio.Event()
        async def emit(e):events.append(e)
        assert await agent.run_agent(configured(tmp_path)|{'auto_fallback':False},[{'role':'user','content':'Delegate'}],emit)=='Both children accounted for'
    asyncio.run(work())
    names=[e['child'] for e in events if e['type']=='agent_start']
    assert len(names)==2 and len(set(names))==2 and all(n.startswith('worker-') for n in names)
    assert sorted(e['state'] for e in events if e['type']=='agent_done')==['completed','failed']

@pytest.mark.parametrize('invalid',['missing_provider','missing_model','bad_url'])
def test_invalid_child_profile_is_tool_error_not_run_failure(tmp_path,monkeypatch,invalid):
    cfg=configured(tmp_path);events=[];requests=0
    requested='worker'
    if invalid=='missing_provider':cfg['profiles'][1]['provider']='absent'
    elif invalid=='missing_model':cfg['profiles'][1].pop('model')
    else:cfg['providers'][0]['base_url']='invalid'
    async def complete(cfg,profile,messages,tools=None,**kw):
        nonlocal requests
        requests+=1
        assert profile is None
        if requests==1:return {'tool_calls':[_call('subagent',{'task':'Bounded work','profile':requested},'child')]},{}
        result=json.loads(messages[-1]['content'])
        assert 'Invalid subagent profile' in result['error']
        assert 'worker' in result['available_profiles']
        return {'content':'Profile error reported'},{}
    monkeypatch.setattr(agent,'completion',complete)
    async def work():
        async def emit(e):events.append(e)
        assert await agent.run_agent(cfg,[{'role':'user','content':'Delegate'}],emit)=='Profile error reported'
    asyncio.run(work())
    assert not any(e['type']=='agent_start' for e in events)

def test_unknown_child_profile_alias_falls_back(tmp_path,monkeypatch):
    """An unrecognized profile alias (e.g. 'fast', 'explore') must not kill the
    delegation — the child runs on the worker/default profile instead."""
    cfg=configured(tmp_path);events=[];profiles=[]
    async def complete(cfg,profile,messages,tools=None,**kw):
        profiles.append(profile)
        if len(profiles)==1:return {'tool_calls':[_call('subagent',{'task':'Bounded work','profile':'not-configured'},'child')]},{}
        if profile is None:return {'content':'Parent done'},{}
        return {'content':'Child done'},{}
    monkeypatch.setattr(agent,'completion',complete)
    async def work():
        async def emit(e):events.append(e)
        assert await agent.run_agent(cfg,[{'role':'user','content':'Delegate'}],emit)=='Parent done'
    asyncio.run(work())
    starts=[e for e in events if e['type']=='agent_start']
    assert len(starts)==1 and starts[0]['profile']=='main'
    assert profiles==[None,'main',None]

def test_parent_cancellation_stops_and_awaits_all_children(tmp_path,monkeypatch):
    events=[];started=set();stopped=set();both=None
    async def complete(cfg,profile,messages,tools=None,**kw):
        if profile is None:
            return {'tool_calls':[_call('subagent',{'name':'repeat','profile':'worker','task':'Wait'},str(i)) for i in range(2)]},{}
        identity=cfg['_agent_identity'];started.add(identity)
        if len(started)==2:both.set()
        try:await asyncio.Event().wait()
        finally:stopped.add(identity)
    monkeypatch.setattr(agent,'completion',complete)
    async def work():
        nonlocal both
        both=asyncio.Event()
        async def emit(e):events.append(e)
        task=asyncio.create_task(agent.run_agent(configured(tmp_path),[{'role':'user','content':'Delegate'}],emit))
        await asyncio.wait_for(both.wait(),2)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):await asyncio.wait_for(task,2)
        assert stopped==started and len(stopped)==2
    asyncio.run(work())
    assert [e['state'] for e in events if e['type']=='agent_done']==['stopped','stopped']

def test_parallel_gui_children_cannot_interleave_workflows(tmp_path,monkeypatch):
    from mccode.tools import ToolRuntime
    native=[];events=[];both=None
    monkeypatch.setattr(ToolRuntime,'computer',lambda self,a:native.append(self.identity) or {'image_url':'data:image/png;base64,c3R1Yg=='})
    async def complete(cfg,profile,messages,tools=None,**kw):
        tool_results=[m for m in messages if m['role']=='tool']
        if profile is None:
            if not tool_results:return {'tool_calls':[_call('subagent',{'name':'gui','profile':'worker','task':'Inspect only'},str(i)) for i in range(2)]},{}
            return {'content':'Reported busy child honestly'},{}
        if not tool_results:return {'tool_calls':[_call('computer',{'action':'screenshot'},'inspect')]},{}
        # Keep the winning owner's workflow alive until the other attempts GUI.
        await asyncio.wait_for(both.wait(),2)
        return {'content':tool_results[-1]['content']},{}
    monkeypatch.setattr(agent,'completion',complete)
    async def work():
        nonlocal both
        both=asyncio.Event()
        async def emit(e):
            events.append(e)
            if len([e for e in events if e['type']=='tool_result' and e['tool']=='computer'])==2:both.set()
        await agent.run_agent(configured(tmp_path),[{'role':'user','content':'Inspect'}],emit)
    asyncio.run(work())
    results=[e['result'] for e in events if e['type']=='tool_result' and e['tool']=='computer']
    assert len(native)==1 and len(results)==2
    assert sum('owned by' in r.get('error','') for r in results)==1
