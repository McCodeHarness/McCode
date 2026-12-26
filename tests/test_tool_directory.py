import asyncio
import json
import sys
from pathlib import Path
from mccode import agent, mcp_client, tool_directory, tools, server
from test_agent import configured


def tool(name, args):
    return {"role":"assistant","tool_calls":[{"id":"id-"+name, "type":"function",
        "function":{"name":name,"arguments":json.dumps(args)}}]}, {}


async def silent(event):
    pass


def test_available_tools_have_manuals_and_schemas():
    schemas=tools.TOOLS+agent.MCP_GATEWAY+[agent.GOAL_TOOL]
    menu=tool_directory.Directory(schemas, {}, "Hello")
    for item in schemas:
        name=item['function']['name']
        result=menu.select(name)
        assert result['schema']==item
        assert len(result['instructions'])>40, name
    assert menu.select('../vault').get('error')
    assert 'open_panel' in menu.index()


def test_live_computer_on_demand(tmp_path,monkeypatch):
    cfg=configured(tmp_path)
    calls=[]
    def act(self,args):
        calls.append(args)
        return {'error':'Test display intentionally unavailable.'}
    monkeypatch.setattr(tools.ToolRuntime,'computer',act)
    async def model(cfg,profile,messages,tools=None,**kwargs):
        names={item['function']['name'] for item in tools}
        if not any(m['role']=='tool' for m in messages):
            assert names=={'tool_instructions'}
            assert 'inspect → act → verify' not in messages[0]['content']
            return tool('tool_instructions',{'name':'computer'})
        if messages[-1].get('tool_call_id')=='id-tool_instructions':
            guide=json.loads(messages[-1]['content'])
            assert 'inspect → act → verify' in guide['skill']
            assert guide['source']=='ToolUse.md'
            assert 'computer' in names
            return tool('computer',{'action':'screenshot'})
        return {'role':'assistant','content':'No display available.'},{}
    monkeypatch.setattr(agent,'completion',model)
    text='Inspect my desktop'
    assert server.needs_live_browser(text)
    asyncio.run(agent.run_agent(cfg,[{'role':'user','content':text}],silent))
    assert calls==[{'action':'screenshot'}]


def test_real_mcp_starts_only_after_request_and_closes(tmp_path,monkeypatch):
    fixture={'command':sys.executable,'args':[str(Path(__file__).parent/'mcp_fixture.py')]}
    servers={'arithmetic':fixture,'computer-use':{'command':'should-not-start'},'blocked':{'disabled':True}}
    cfg=configured(tmp_path)|{'mcp_servers':servers}
    monkeypatch.setattr(agent,'WANTED',set())
    calls=[]
    async def model(cfg,profile,messages,tools=None,**kwargs):
        names={item['function']['name'] for item in tools}
        calls.append(names)
        if len(calls)==1:
            assert 'arithmetic' in messages[0]['content'] and 'blocked' not in messages[0]['content']
            assert names=={'tool_instructions'}
            assert not mcp_client.ACTIVE[-1].sessions
            return tool('tool_instructions',{'name':'arithmetic'})
        result=json.loads(messages[-1]['content'])
        if len(calls)==2:
            assert set(mcp_client.ACTIVE[-1].sessions)=={'arithmetic'}
            assert result['tools'][0]['tool']=='add' and result['source']=='ToolUse.md'
            assert 'mcp_call' in names
            return tool('mcp_schema',{'tools':['arithmetic.add']})
        if len(calls)==3:
            assert result['tools'][0]['function']['parameters']['required']==['a','b']
            return tool('mcp_call',{'tool':'arithmetic.add','arguments':{'a':19,'b':23}})
        assert '42' in str(result)
        return {'role':'assistant','content':'42'},{}
    monkeypatch.setattr(agent,'completion',model)
    assert asyncio.run(agent.run_agent(cfg,[{'role':'user','content':'Use arithmetic'}],silent))=='42'
    assert not agent.WANTED and not mcp_client.ACTIVE
    assert mcp_client.STATUS['arithmetic']['state']=='off'


def test_previous_guide_removed_without_mutating_history():
    history=[tool('tool_instructions',{'name':'voice'})[0],
             {'role':'tool','tool_call_id':'id-tool_instructions','content':'PRIVATE_GUIDE_TEXT'},
             {'role':'user','content':'Another subject'}]
    assert 'PRIVATE_GUIDE_TEXT' not in str(tool_directory.trim_reference_results(history,True))
    assert history[1]['content']=='PRIVATE_GUIDE_TEXT'


def test_qwen_schema_budget_and_discovery(tmp_path,monkeypatch):
    cfg=configured(tmp_path)
    cfg['profiles'][0].update(model='sc117-qwen4-35b-a3b:ud-q3-k-xl',provider='ollama-local',context_tokens=16384)
    cfg['providers'][0]['id']='ollama-local'
    async def model(cfg,profile,messages,tools=None,**kwargs):
        assert len(json.dumps(tools))<1600
        assert 'read_file' in messages[0]['content']
        assert 'Automatically loaded skill' not in str(messages)
        return {'role':'assistant','content':'OK'},{}
    monkeypatch.setattr(agent,'completion',model)
    asyncio.run(agent.run_agent(cfg,[{'role':'user','content':'Inspect the project files'}],silent))


def test_every_native_feature_guide_is_directly_discoverable():
    menu=tool_directory.Directory([],{},'')
    names=['innovation-'+str(i) for i in range(1,101)]
    for prefix in ['thread','budget','delivery','contract','resonance','logs','testing','design','missions','routing','protocol','training','recovery','recorder','playable','proofcode','storymap','scenepatch','fabric','remix']:
        names += [prefix+'-'+str(i) for i in range(1,6)]
    assert len(names)==200
    for name in names:
        result=menu.select(name)
        assert result.get('guide')==name,name
        assert len(result.get('instructions',''))>100,name

def test_cybersecurity_workbench_guide_is_directly_discoverable():
    result=tool_directory.Directory([],{},'').select('cybersecurity')
    assert result.get('guide')=='cybersecurity'
    instructions=result.get('instructions','')
    assert 'CyberSecurity workbench' in instructions
    assert 'open_panel' in instructions
    assert 'authorized' in instructions.lower()
    assert len(instructions)>1000
