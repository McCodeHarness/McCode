from urllib.parse import quote
import httpx
from .store import config,save_config

CATALOGS=[
 {'id':'official','name':'Official MCP Registry','url':'https://registry.modelcontextprotocol.io/','mode':'Public catalog API','description':'Search published server manifests and add remote or package-based servers.'},
 {'id':'smithery','name':'Smithery','url':'https://smithery.ai/servers','mode':'Embedded catalog browser','description':'Discover hosted and local MCP servers. Import a server URL or client configuration.'},
 {'id':'glama','name':'Glama','url':'https://glama.ai/mcp/servers','mode':'Catalog browser + optional API key','description':'Search open-source servers and remote connectors. Optional Glama API access.'},
 {'id':'pulsemcp','name':'PulseMCP','url':'https://www.pulsemcp.com/servers','mode':'Embedded catalog browser','description':'Browse the directory, open server listings, and import their server.json or client configuration.'},
 {'id':'mcpso','name':'MCP.so','url':'https://mcp.so/servers','mode':'Embedded catalog browser','description':'Browse community tools and import their MCP client configuration.'},
]

async def search(catalog,query):
    entry=next((x for x in CATALOGS if x['id']==catalog),None)
    if not entry:raise ValueError('Unknown marketplace')
    if catalog=='official':
        async with httpx.AsyncClient(timeout=40,follow_redirects=True) as c:
            r=await c.get(entry['url']+'v0.1/servers',params={'search':query,'limit':30,'version':'latest'});r.raise_for_status()
            return {'results':[{'name':x['server'].get('title') or x['server']['name'],'description':x['server'].get('description',''),'url':x['server'].get('websiteUrl') or entry['url'],'manifest':x['server']} for x in r.json()['servers']]}
    if catalog=='glama' and config().get('marketplace_keys',{}).get('glama'):
        key=config()['marketplace_keys']['glama']
        async with httpx.AsyncClient(timeout=40) as c:
            r=await c.get('https://glama.ai/api/mcp/v1/servers',params={'query':query,'first':30},headers={'Authorization':'Bearer '+key});r.raise_for_status()
            data=r.json();return {'results':[{'name':x.get('name') or x.get('slug'),'description':x.get('description',''),'url':x['url'],'manifest':x} for x in data.get('servers',[])],'attribution':'Powered by Glama'}
    url=entry['url']
    if catalog=='smithery' and query:url+='?q='+quote(query)
    return {'browse_url':url,'message':'This catalog is available in the embedded browser. Open a listing, then import its MCP configuration or server.json.'}

def normalize(payload,name=None):
    """Accept client configs, registry server.json manifests, or one raw server."""
    if 'mcpServers' in payload:return payload['mcpServers']
    if 'mcp_servers' in payload:return payload['mcp_servers']
    server=payload.get('server',payload)
    if server.get('command') or server.get('url'):return {name or server.get('name','imported-server'):{k:v for k,v in server.items() if k in ('command','args','env','cwd','url','headers','disabled')}}
    server_name=name or server.get('name','imported-server')
    for remote in server.get('remotes',[]):
        if remote.get('type') in ('streamable-http','streamable_http','http'):
            if '{' in remote['url']:raise ValueError('This endpoint has template variables. Replace them with your account values in the configuration editor.')
            return {server_name:{'url':remote['url'],'headers':{h['name']:h.get('value') or h.get('default','') for h in remote.get('headers',[])}}}
    for package in server.get('packages',[]):
        registry=package.get('registryType');identifier=package.get('identifier');version=package.get('version')
        if registry not in ('npm','pypi'):continue
        spec=identifier+('@'+version if registry=='npm' and version else '=='+version if version else '')
        result={'command':'npx.cmd' if registry=='npm' else 'uvx','args':['-y',spec] if registry=='npm' else [spec]}
        for arg in package.get('packageArguments',[]):
            if arg.get('name') and arg.get('type')=='named':result['args'].append(arg['name'])
            if arg.get('value') is not None:result['args'].append(str(arg['value']))
            elif arg.get('default') is not None:result['args'].append(str(arg['default']))
            elif arg.get('isRequired'):raise ValueError('Server requires argument '+str(arg.get('name','value'))+'. Fill it in the configuration editor.')
        result['env']={e['name']:e.get('value') or e.get('default','') for e in package.get('environmentVariables',[])}
        return {server_name:result}
    raise ValueError('No supported command, streamable HTTP endpoint, npm package, or PyPI package found. Paste the server’s MCP client configuration.')

def install(payload,name=None):
    servers=normalize(payload,name)
    for key,value in servers.items():
        if not isinstance(value,dict) or not (value.get('command') or value.get('url')):raise ValueError('Invalid MCP server configuration: '+key)
    cfg=config();cfg['mcp_servers']|=servers;save_config(cfg)
    return {'installed':list(servers),'message':'Available to the next agent run.'}
