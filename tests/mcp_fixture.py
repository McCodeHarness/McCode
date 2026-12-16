from mcp.server import MCPServer
server=MCPServer('McCode test server')

@server.tool()
def add(a:int,b:int)->int:
    return a+b

if __name__=='__main__':
    import sys
    if len(sys.argv)>1:server.run(transport='streamable-http',host='127.0.0.1',port=int(sys.argv[1]))
    else:server.run()
