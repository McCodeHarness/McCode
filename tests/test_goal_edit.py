import json

import pytest
from fastapi import HTTPException

from mccode import server


def test_saved_goal_edit_survives_without_a_live_run(tmp_path, monkeypatch):
    goals_file = tmp_path / 'goals.json'
    monkeypatch.setattr(server, 'GOALS_FILE', goals_file)
    goals_file.write_text(json.dumps({'chat-1': {'text': 'Old goal', 'started': 123, 'paused': True}}), 'utf-8')

    updated = server.update_saved_goal('chat-1', '  Updated goal  ')

    assert updated == {'text': 'Updated goal', 'started': 123, 'paused': True}
    assert json.loads(goals_file.read_text('utf-8'))['chat-1']['text'] == 'Updated goal'


def test_saved_goal_edit_rejects_blank_and_missing_goals(tmp_path, monkeypatch):
    monkeypatch.setattr(server, 'GOALS_FILE', tmp_path / 'goals.json')
    server.GOALS_FILE.write_text('{}', 'utf-8')

    with pytest.raises(HTTPException) as blank:
        server.update_saved_goal('chat-1', '  ')
    assert blank.value.status_code == 400
    with pytest.raises(HTTPException) as missing:
        server.update_saved_goal('chat-1', 'New goal')
    assert missing.value.status_code == 404
