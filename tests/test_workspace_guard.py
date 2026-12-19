import asyncio
import json

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from mccode import server, store, workspace_guard


def build_output(root):
    folder=root/'McCode-build-fast'
    for name in ('backup','compile-cache','exe-release','exe-stage','release'):
        (folder/name).mkdir(parents=True,exist_ok=True)
    (folder/'README-build.txt').write_text('release output')
    return folder


def source_project(root):
    folder=root/'McCode'
    (folder/'mccode').mkdir(parents=True,exist_ok=True)
    (folder/'mccode'/'__init__.py').write_text('')
    (folder/'tests').mkdir()
    (folder/'pyproject.toml').write_text('[project]\nname="fixture"\n')
    return folder


def test_detects_build_output_and_only_offers_verified_sibling_source(tmp_path):
    source=source_project(tmp_path)
    build=build_output(tmp_path)
    result=workspace_guard.inspect(build)
    assert result['kind']=='build-output'
    assert result['paired_source']=={'path':str(source),'name':'McCode'}


def test_does_not_classify_source_tree_as_build_output(tmp_path):
    source=source_project(tmp_path)
    for name in ('release','dist','backup'):(source/name).mkdir()
    assert workspace_guard.inspect(source)['kind']=='source'


def test_unverified_build_folder_has_no_paired_source(tmp_path):
    build=build_output(tmp_path)
    assert workspace_guard.inspect(build)['paired_source'] is None


def test_run_api_preflight_rejects_build_output_before_creating_a_run(tmp_path,monkeypatch):
    build=build_output(tmp_path)
    cfg=store.DEFAULT|{'workspace':str(build),
        'harness2':{'mode':'parallel','k':3,'max_rounds':24,
                    'stage_timeout':300,'run_timeout':480}}
    monkeypatch.setattr(server,'config',lambda:cfg)
    payload=json.dumps({'message':'edit the app'}).encode()
    async def receive():return {'type':'http.request','body':payload,'more_body':False}
    request=Request({'type':'http','method':'POST','path':'/api/run',
                     'headers':[],'query_string':b''},receive)
    with pytest.raises(HTTPException) as error:
        asyncio.run(server.start(request))
    assert error.value.status_code==409
    assert error.value.detail['code']=='build_output_workspace'


def test_goal_resume_requires_approval_for_build_output(tmp_path):
    build=build_output(tmp_path)
    payload=b'{}'
    async def receive():return {'type':'http.request','body':payload,'more_body':False}
    request=Request({'type':'http','method':'POST','path':'/api/runs/run/goal/resume',
                     'headers':[],'query_string':b''},receive)
    async def check():
        task=asyncio.create_task(asyncio.sleep(30))
        server.RUNS['workspace-guard-test']={'task':task,'goal':'continue','workspace':str(build)}
        try:
            with pytest.raises(HTTPException) as error:
                await server.run_goal_action('workspace-guard-test','resume',request)
            assert error.value.status_code==409
            assert error.value.detail['code']=='build_output_workspace'
        finally:
            task.cancel()
            server.RUNS.pop('workspace-guard-test',None)
    asyncio.run(check())


def test_project_picker_rebinds_existing_chat_and_its_next_run(tmp_path,monkeypatch):
    previous=tmp_path/'Previous project'
    previous.mkdir()
    source=source_project(tmp_path)
    data=tmp_path/'settings'
    data.mkdir()
    monkeypatch.setattr(store,'DATA',data)
    store.save_config(store.DEFAULT|{'workspace':str(previous),'h2_enabled':False,
        'providers':[{'id':'test','base_url':'http://localhost'}],
        'profiles':[{'id':'test','provider':'test','model':'test'}],
        'default_profile':'test'})
    chat_id='project-switch-test'
    history=[{'role':'user','content':'Original request'}]
    store.save_chat(chat_id,'Existing conversation',history,str(previous))
    workspaces=[]
    async def run_agent(cfg,messages,emit,**kwargs):
        workspaces.append(cfg['workspace'])
        return 'Done'
    monkeypatch.setattr(server,'run_agent',run_agent)
    async def check():
        payload=json.dumps({'workspace':str(source),'chat_id':chat_id}).encode()
        async def receive():return {'type':'http.request','body':payload,'more_body':False}
        request=Request({'type':'http','method':'POST','path':'/api/workspace/select',
                         'headers':[],'query_string':b''},receive)
        result=await server.select_workspace(request)
        assert result['workspace']==str(source.resolve())
        assert store.config()['workspace']==result['workspace']
        rebound=store.get_chat(chat_id)
        assert rebound['workspace']==result['workspace'] and rebound['messages']==history
        store.save_config(store.config()|{'workspace':str(previous)})
        run=await server.launch_run({'chat_id':chat_id,'message':'Continue here','profile':'test'})
        try:
            await server.RUNS[run['run_id']]['task']
        finally:
            server.RUNS.pop(run['run_id'],None)
        assert workspaces==[result['workspace']]
    asyncio.run(check())



def test_scratch_workspace_uses_machine_independent_service_path(tmp_path,monkeypatch):
    scratch=tmp_path/'scratch project'
    data=tmp_path/'settings'
    data.mkdir()
    monkeypatch.setattr(store,'DATA',data)
    monkeypatch.setenv('MCCODE_SCRATCH_WORKSPACE',str(scratch))
    store.save_config(store.DEFAULT|{'workspace':str(tmp_path),'h2_enabled':False})
    result=asyncio.run(server.select_scratch_workspace())
    assert result['workspace']==str(scratch.resolve())
    assert scratch.is_dir()
    assert store.config()['workspace']==result['workspace']
