import asyncio

import httpx

from mccode import agent
from mccode.skill_runtime import is_gui_tool
from mccode.tools import TOOLS, ToolRuntime


def test_web_search_is_non_gui_and_returns_source_links(tmp_path, monkeypatch):
    rss = b'''<?xml version="1.0"?><rss><channel>
      <item><title>Repo overview</title><link>https://github.com/example/tool</link><description>Agent coding tools</description></item>
      <item><title>Video list</title><link>https://youtube.com/watch?v=abc</link><description>Popular repositories</description></item>
    </channel></rss>'''
    requests = []

    class FakeClient:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url):
            requests.append(url)
            return httpx.Response(200, content=rss, request=httpx.Request('GET', url))

    monkeypatch.setattr(httpx, 'AsyncClient', FakeClient)
    runtime = ToolRuntime({'workspace': str(tmp_path)}, None, None)
    result = asyncio.run(runtime.run('web_search', {'query': 'coding agent repos', 'limit': 1}))

    assert result['provider'] == 'Bing RSS'
    assert result['count'] == 1
    assert result['results'][0]['url'] == 'https://github.com/example/tool'
    assert 'format=rss' in requests[0]
    assert not is_gui_tool('web_search')


def test_research_instructions_route_around_busy_shared_browser():
    assert 'For public web research, YouTube or GitHub discovery' in agent.SYSTEM
    assert 'Do not delegate public research to the shared desktop' in agent.SYSTEM
    browser = next(tool['function'] for tool in TOOLS if tool['function']['name'] == 'browser')
    assert 'web_search' in browser['description']


def test_public_research_tasks_get_only_internal_web_tools():
    task = 'Search YouTube for top GitHub repositories and useful add-ons'
    assert agent.is_public_web_research_task(task)
    assert not agent.is_public_web_research_task('Fix the RunPod status panel in desktop.py')
    names = [tool['function']['name'] for tool in agent.web_research_tools(TOOLS)]
    assert set(names) == {'web_search', 'web_fetch'}

