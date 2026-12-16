import json

from mccode import server


def test_restarting_goal_keeps_its_original_start_timestamp(tmp_path, monkeypatch):
    path = tmp_path / 'goals.json'
    monkeypatch.setattr(server, 'GOALS_FILE', path)
    monkeypatch.setattr(server.time, 'time', lambda: 900.0)
    path.write_text(json.dumps({'chat-1': {
        'text': 'Continue the project', 'max': 0, 'started': 123.5, 'paused': True,
    }}), 'utf-8')

    record = server.begin_goal('chat-1', 'Continue the project', 0)

    assert record['started'] == 123.5
    assert record['paused'] is False
    assert record['elapsed_ms'] == 776500
    assert record['running_since'] == 900.0
    assert json.loads(path.read_text('utf-8'))['chat-1']['started'] == 123.5


def test_new_goal_records_one_persistent_start_time(tmp_path, monkeypatch):
    path = tmp_path / 'goals.json'
    monkeypatch.setattr(server, 'GOALS_FILE', path)
    monkeypatch.setattr(server.time, 'time', lambda: 900.0)

    record = server.begin_goal('chat-new', 'Build the project', 20)

    assert record == {'text': 'Build the project', 'max': 20, 'started': 900.0, 'paused': False,
                      'elapsed_ms': 0, 'running_since': 900.0}


def test_goal_pause_persists_active_elapsed_but_excludes_paused_time(tmp_path, monkeypatch):
    path = tmp_path / 'goals.json'
    monkeypatch.setattr(server, 'GOALS_FILE', path)
    path.write_text(json.dumps({'chat-1': {
        'text': 'Continue the project', 'max': 0, 'started': 100.0, 'paused': False,
        'elapsed_ms': 2500, 'running_since': 200.0,
    }}), 'utf-8')

    paused = server.set_goal_paused('chat-1', True, now=212.25)
    assert paused['elapsed_ms'] == 14750
    assert paused['running_since'] is None
    assert paused['paused'] is True

    monkeypatch.setattr(server.time, 'time', lambda: 900.0)
    resumed = server.begin_goal('chat-1', 'Continue the project', 0)
    assert resumed['started'] == 100.0
    assert resumed['elapsed_ms'] == 14750
    assert resumed['running_since'] == 900.0
    assert server.goal_elapsed_ms(resumed, now=903.5) == 18250


def test_ui_uses_server_timestamp_without_restarting_timer_on_send():
    app_js = (server.ROOT / 'web' / 'app.js').read_text('utf-8')

    assert "if(r.goal){r.goal_started=Date.now()" not in app_js
    assert 'goal_elapsed_ms:c.goal.elapsed_ms' in app_js
    assert 'goal_running_since:c.goal.running_since' in app_js
    assert 'r.goal_elapsed_ms??r.elapsed_ms' in app_js

