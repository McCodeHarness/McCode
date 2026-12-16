from tools.file_crawler.sheets import SheetsSink
from tools.file_crawler.server import create_app
from fastapi.testclient import TestClient

SETTINGS={'spreadsheet_url':'https://docs.google.com/spreadsheets/d/fixture-sheet-id','worksheet':'Crawler results'}
def row(name):return {'search_term':'fixture','file_url':'https://example.com/'+name+'.pdf'}

def test_purge_is_durable_and_new_results_still_queue(tmp_path):
    path=tmp_path/'outbox.sqlite'
    sink=SheetsSink(SETTINGS,path);target='fixture-sheet-id\0Crawler results'
    sink._queue(target,[row('old')]);assert sink._count(target)==1
    result=sink.purge([row('old'),row('not-yet-queued')])
    assert result['purged']==1 and sink._count(target)==0
    reopened=SheetsSink(SETTINGS,path)
    reopened._queue(target,[row('old'),row('not-yet-queued'),row('new')])
    assert reopened._count(target)==1
    assert reopened._pending(target)[0][1][3].endswith('/new.pdf')
    other='other-sheet-id\0Crawler results'
    reopened._queue(other,[row('old')]);assert reopened._count(other)==1

def test_purge_endpoint_keeps_local_results_and_requires_post_header(tmp_path):
    app=create_app(tmp_path);m=app.state.manager;m.config.update(SETTINGS)
    m.store.add_result(row('saved'))
    client=TestClient(app,base_url='http://127.0.0.1:5127')
    assert client.post('/api/sheets/purge',json={}).status_code==403
    r=client.post('/api/sheets/purge',json={},headers={'X-File-Scout':'1'})
    assert r.status_code==200 and r.json()['sheets']['queued']==0
    assert len(m.store.results())==1
    sink=SheetsSink(SETTINGS,tmp_path/'sheets-outbox.sqlite3');target='fixture-sheet-id\0Crawler results'
    sink._queue(target,m.store.results());assert sink._count(target)==0


def test_purge_matches_clears_local_and_pending_only(tmp_path):
    app=create_app(tmp_path);m=app.state.manager;m.config.update(SETTINGS)
    m.store.add_result(row('saved'))
    sink=SheetsSink(SETTINGS,tmp_path/'sheets-outbox.sqlite3');target='fixture-sheet-id\0Crawler results'
    sink._queue(target,m.store.results())
    client=TestClient(app,base_url='http://127.0.0.1:5127')
    response=client.post('/api/results/purge',json={},headers={'X-File-Scout':'1'})
    assert response.status_code==200
    assert response.json()['purged_matches']==1 and response.json()['results']==[]
    assert m.store.results()==[] and sink._count(target)==0
    m.store.add_result(row('new'));assert len(m.store.results())==1
