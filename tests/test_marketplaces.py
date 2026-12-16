import pytest
from mccode.marketplaces import CATALOGS,normalize

def test_five_marketplace_adapters_and_manifest_conversion():
    assert len(CATALOGS)>=5 and len({c['id'] for c in CATALOGS})==len(CATALOGS)
    assert normalize({'name':'test','remotes':[{'type':'streamable-http','url':'https://example.com/mcp'}]})=={'test':{'url':'https://example.com/mcp','headers':{}}}
    local=normalize({'name':'test','packages':[{'registryType':'npm','identifier':'@example/server','version':'1.2.3','packageArguments':[{'type':'positional','value':'C:/files'}]}]})
    assert local['test']['command']=='npx.cmd' and local['test']['args']==['-y','@example/server@1.2.3','C:/files']
    assert normalize({'mcpServers':{'a':{'command':'node','args':['server.js']}}})['a']['command']=='node'

def test_missing_required_arguments_are_not_silently_lost():
    with pytest.raises(ValueError,match='requires argument'):
        normalize({'packages':[{'registryType':'npm','identifier':'@example/server','packageArguments':[{'type':'positional','name':'folder','isRequired':True}]}]})
