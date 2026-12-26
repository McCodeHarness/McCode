"""Per-run tool discovery. Keep manuals and unselected schemas out of prompts."""
import re
from .store import ROOT
from . import mcp_knowledge

GUIDES = ROOT / 'mccode' / 'guides'
DISCOVERY = {'type':'function','function':{
    'name':'tool_instructions',
    'description':'Request an integration or tool by name to load its ToolUse.md and actions. Use catalog to list names.',
    'parameters':{'type':'object','properties':{'name':{'type':'string'}},'required':['name']}}}

def desktop_task(text):
    return bool(re.search(
        r'\b(?:computer[-_ ]use|control (?:my |the )?(?:computer|pc)|phone link|'
        r'(?:click|type|scroll|inspect|open|use|check|show|take|capture|look at|read)\b'
        r'.{0,80}\b(?:screen|desktop|window|screenshot|taskbar|start menu|windows settings|settings app|notepad|calculator|file explorer|excel|outlook))\b',
        str(text),re.I))

def read_guide(feature):
    if not re.fullmatch(r'[a-zA-Z0-9_-]+', feature):
        return ''
    path=GUIDES / feature / 'ToolUse.md'
    return path.read_text('utf-8-sig')[:5000] if path.is_file() else ''

def server_guide(server, cfg):
    description, guidance=mcp_knowledge.server_card(server,cfg)
    guide=read_guide('mcp_'+server)
    if not guide or cfg.get('description') or cfg.get('guidance'):
        guide=description+'\n'+guidance
    return {'source':'ToolUse.md','server':server,'instructions':guide+'\n'+read_guide('mcp')}

class Directory:
    def __init__(self, schemas, servers, text, *, restricted=False, coding=False, research=False):
        self.schemas={t['function']['name']:t for t in schemas}
        self.servers=[n for n,c in servers.items() if not c.get('disabled')]
        self.restricted=restricted
        self.selected=set()
        available=set(self.schemas)
        if restricted or research or len(available)<=3:
            self.selected.update(available)
        if coding:
            self.selected.update(('python','terminal','read_file','write_file','edit_file','list_files','search_text','subagent'))
        elif re.search(r'\b(?:files?|folder|workspace|project|directory|codebase|repo)\b',text,re.I):
            self.selected.update(('read_file','list_files','search_text'))
        if re.search(r'\b(?:delegate|subagent|parallel)\b',text,re.I):
            self.selected.add('subagent')
        if 'goal_done' in available:
            self.selected.update(('goal_done','persistent_rest'))
        self.selected.intersection_update(available)
        self.inspected=self.reminded=False
        self.desktop=desktop_task(text) and ('computer' in available or 'computer-use' in self.servers)

    def index(self):
        names=','.join(self.schemas)
        if self.servers:names+=' | MCP servers: '+','.join(self.servers)
        return names

    def hint(self):
        if not self.schemas:return ''
        hint='\nTools (names only): '+self.index()+'. Request tool_instructions(name) to see actions before using an integration. Use only listed tools.'
        if self.servers:
            hint+=' Request a server by its exact name to connect and list actions. Then use mcp_schema and mcp_call.'
        if self.desktop:
            target='computer' if 'computer' in self.schemas else 'computer-use'
            hint+=f'\nWindows UI task: first request tool_instructions(name="{target}"). Inspect, act and verify through computer use. Release when finished.'
        if 'open_panel' in self.schemas:hint+=' open_panel selects McCode features, including PGP, File Scout and settings.'
        if not self.restricted:
            hint+=' UI guides via tool_instructions(name): workbench (project and chat tools), innovations (creation, evidence and design), desktop_features (PC Assist, PID, persist, bots and device setup), cybersecurity (authorized security review). For a task-specific feature guide, request its exact id such as budget-1 or innovation-1. Harness method guides are context-1..context-40, execution-1..execution-40, observability-1..observability-40, orchestration-1..orchestration-40, and verification-1..verification-40.'
        return hint

    def select(self,name):
        if name=='catalog':return {'tools':list(self.schemas),'servers':self.servers}
        if name=='computer-use' and 'computer' in self.schemas:name='computer'
        if not self.restricted and (name in ('desktop_features','workbench','innovations','cybersecurity') or name.startswith(('wb_','hub_')) or re.fullmatch(r'[a-z]+(?:-[a-z]+)*-\d+',name)):
            guide=read_guide(name)
            if guide:
                result={'guide':name,'source':'ToolUse.md','instructions':guide}
                prefix=name.rsplit('-',1)[0]
                runtime={'context':'context_engine','execution':'execution_guard','observability':'observability','orchestration':'orchestration','verification':'verification_lab'}.get(prefix)
                if runtime in self.schemas:
                    self.selected.add(runtime)
                    result['runtime_tool']=runtime
                    result['schema']=self.schemas[runtime]
                return result
        schema=self.schemas.get(name)
        if not schema:return {'error':f'Tool {name!r} is not available in this session.'}
        self.selected.add(name)
        if name.startswith('mcp_'):self.selected.update(n for n in self.schemas if n.startswith('mcp_'))
        guide=read_guide('restricted' if self.restricted else name)
        return {'tool':name,'schema':schema,'source':'ToolUse.md','instructions':guide}

    def active(self):
        return [schema for name,schema in self.schemas.items() if name in self.selected]

def trim_reference_results(messages, local=False):
    """Keep full evidence on disk. Retire manuals after their first use in a turn."""
    ids=set()
    recent_request=max((i for i,m in enumerate(messages) if m.get('role')=='assistant'),default=0)
    output=[]
    last_user=max((n for n,m in enumerate(messages) if m.get('role')=='user' and isinstance(m.get('content'),str)),default=0)
    for i,m in enumerate(messages):
        if m.get('role')=='assistant':
            for call in m.get('tool_calls') or []:
                if call.get('function',{}).get('name') in {'tool_instructions','mcp_enable','mcp_schema','mcp_catalog'}:
                    ids.add(call.get('id'))
            if local and i<last_user:
                m={k:v for k,v in m.items() if k not in ('reasoning','reasoning_content')}
        if m.get('role')=='tool' and m.get('tool_call_id') in ids and (i<last_user or (local and i<recent_request-3)):
            m={**m,'content':'[Prior tool reference omitted. Request again if needed.]'}
        output.append(m)
    return output
