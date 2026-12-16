import json
import sqlite3

import pytest

from mccode import store


def test_db_context_closes_and_rolls_back(tmp_path, monkeypatch):
    monkeypatch.setattr(store, 'DATA', tmp_path)
    with pytest.raises(RuntimeError):
        with store.db() as connection:
            connection.execute("INSERT INTO memory VALUES ('discarded', 'value')")
            raise RuntimeError('rollback')
    with store.db() as connection:
        assert connection.execute("SELECT value FROM memory WHERE key='discarded'").fetchone() is None
    with pytest.raises(sqlite3.ProgrammingError):
        connection.execute('SELECT 1')


def test_event_timestamp_does_not_mutate_input_and_history_index_exists(tmp_path, monkeypatch):
    monkeypatch.setattr(store, 'DATA', tmp_path)
    source = {'type': 'status'}
    store.log_event('chat', 'run', source)
    assert source == {'type': 'status'}
    stored = store.chat_events('chat')
    assert stored[0]['type'] == 'status'
    assert stored[0]['timestamp'].endswith('+00:00')
    with store.db() as connection:
        indexes = {row['name'] for row in connection.execute("PRAGMA index_list('events')")}
    assert 'events_chat_id_id' in indexes

def test_chat_revision_detects_same_second_remote_changes(tmp_path,monkeypatch):
    monkeypatch.setattr(store,'DATA',tmp_path)
    store.save_chat('one','Remote chat',[{'role':'user','content':'First'}])
    first=store.chats()[0]
    store.log_event('one','run',{'type':'message','content':'Reply'})
    second=store.chats()[0]
    assert second['updated']==first['updated']
    assert second['revision']>first['revision']
    store.log_event('one','run',{'type':'done'})
    assert store.chats()[0]['revision']>second['revision']


def test_instruction_origin_survives_reply_and_tool_updates(tmp_path,monkeypatch):
    monkeypatch.setattr(store,'DATA',tmp_path)
    store.save_chat('one','Phone chat',[])
    store.log_event('one','run',{'type':'instruction_received','source':'phone','client_id':'phone-tab'})
    instruction=store.chats()[0]['instruction']
    assert instruction['source']=='phone' and instruction['client_id']=='phone-tab'
    store.log_event('one','run',{'type':'tool_result','content':'working'})
    store.log_event('one','run',{'type':'done'})
    assert store.chats()[0]['instruction']==instruction
