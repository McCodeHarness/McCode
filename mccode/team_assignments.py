"""Persistent manager-to-bot assignments stored in a caller-supplied SQLite connection.

The event stream already records live activity inside one chat. This ledger keeps
the roster-level record durable enough for the Bots panel and future manager
turns to answer "who was assigned what, and what happened?" after a restart.
"""

import json
import sqlite3
from datetime import datetime, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS bot_assignments (
    id TEXT PRIMARY KEY,
    chat_id TEXT NOT NULL,
    task TEXT NOT NULL,
    manager_id TEXT,
    manager_name TEXT,
    bot_id TEXT NOT NULL,
    bot_name TEXT NOT NULL,
    profile_id TEXT,
    harness2 INTEGER NOT NULL DEFAULT 0,
    harness2_trials INTEGER,
    status TEXT NOT NULL CHECK(status IN ('queued','running','completed','failed','stopped')),
    result TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    finished_at TEXT
);
CREATE INDEX IF NOT EXISTS bot_assignments_chat ON bot_assignments(chat_id, updated_at);
CREATE INDEX IF NOT EXISTS bot_assignments_bot ON bot_assignments(bot_id, updated_at);
CREATE INDEX IF NOT EXISTS bot_assignments_status ON bot_assignments(status, updated_at);
"""

ACTIVE = ('queued', 'running')
FINISHED = ('completed', 'failed', 'stopped')
_RESULT_LIMIT = 30000


def _now():
    return datetime.now(timezone.utc).isoformat()


def init_schema(conn):
    conn.executescript(SCHEMA)
    conn.commit()
    return conn


def _clean_text(value, field, *, required=False, limit=None):
    value = '' if value is None else str(value)
    value = value.strip() if required else value
    if required and not value:
        raise ValueError(f'{field} must be non-empty')
    return value[:limit] if limit else value


def _row(row):
    return {
        'id': row['id'], 'chat_id': row['chat_id'], 'task': row['task'],
        'manager_id': row['manager_id'], 'manager_name': row['manager_name'],
        'bot_id': row['bot_id'], 'bot_name': row['bot_name'],
        'profile_id': row['profile_id'], 'harness2': bool(row['harness2']),
        'harness2_trials': row['harness2_trials'], 'status': row['status'],
        'result': row['result'], 'created_at': row['created_at'],
        'updated_at': row['updated_at'], 'finished_at': row['finished_at'],
    }


def create(conn, assignment_id, chat_id, task, *, bot, manager=None, profile_id=None,
           harness2=False, harness2_trials=None):
    assignment_id = _clean_text(assignment_id, 'assignment_id', required=True, limit=200)
    chat_id = _clean_text(chat_id, 'chat_id', required=True, limit=200)
    task = _clean_text(task, 'task', required=True, limit=20000)
    bot_id = _clean_text((bot or {}).get('id'), 'bot id', required=True, limit=200)
    bot_name = _clean_text((bot or {}).get('name'), 'bot name', required=True, limit=200)
    manager = manager or {}
    now = _now()
    conn.execute(
        """INSERT INTO bot_assignments
           (id, chat_id, task, manager_id, manager_name, bot_id, bot_name,
            profile_id, harness2, harness2_trials, status, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'running', ?, ?)""",
        (assignment_id, chat_id, task,
         _clean_text(manager.get('id'), 'manager id', limit=200),
         _clean_text(manager.get('name'), 'manager name', limit=200),
         bot_id, bot_name,
         _clean_text(profile_id, 'profile id', limit=200),
         1 if harness2 else 0,
         int(harness2_trials) if harness2_trials is not None else None,
         now, now),
    )
    conn.commit()
    return get(conn, assignment_id)


def finish(conn, assignment_id, status, result=''):
    assignment_id = _clean_text(assignment_id, 'assignment_id', required=True, limit=200)
    if status not in FINISHED:
        raise ValueError(f'status must be one of {", ".join(FINISHED)}')
    now = _now()
    changed = conn.execute(
        """UPDATE bot_assignments SET status=?, result=?, updated_at=?, finished_at=?
           WHERE id=? AND status IN ('queued','running')""",
        (status, _clean_text(result, 'result', limit=_RESULT_LIMIT), now, now, assignment_id),
    ).rowcount
    conn.commit()
    return bool(changed)


def get(conn, assignment_id):
    row = conn.execute('SELECT * FROM bot_assignments WHERE id=?', (assignment_id,)).fetchone()
    return _row(row) if row else None


def list_assignments(conn, *, chat_id=None, bot_id=None, statuses=None, limit=100):
    clauses = []
    values = []
    if chat_id:
        clauses.append('chat_id=?')
        values.append(chat_id)
    if bot_id:
        clauses.append('bot_id=?')
        values.append(bot_id)
    if statuses:
        statuses = [str(status) for status in statuses]
        clauses.append('status IN (' + ','.join('?' for _ in statuses) + ')')
        values.extend(statuses)
    sql = 'SELECT * FROM bot_assignments'
    if clauses:
        sql += ' WHERE ' + ' AND '.join(clauses)
    sql += ' ORDER BY updated_at DESC, created_at DESC LIMIT ?'
    values.append(max(1, min(500, int(limit))))
    return [_row(row) for row in conn.execute(sql, values)]


def status_summary(conn):
    rows = conn.execute(
        """SELECT bot_id, bot_name, status, COUNT(*) AS count,
                  MAX(updated_at) AS updated_at
           FROM bot_assignments GROUP BY bot_id, bot_name, status"""
    ).fetchall()
    by_bot = {}
    for row in rows:
        item = by_bot.setdefault(row['bot_id'], {'bot_id': row['bot_id'], 'bot_name': row['bot_name'], 'active': 0, 'completed': 0, 'failed': 0, 'stopped': 0, 'last_activity': row['updated_at']})
        count = int(row['count'])
        if row['status'] in ACTIVE:
            item['active'] += count
        else:
            item[row['status']] = item.get(row['status'], 0) + count
        if row['updated_at'] and (not item['last_activity'] or row['updated_at'] > item['last_activity']):
            item['last_activity'] = row['updated_at']
    return list(by_bot.values())


def stale_active(conn, *, chat_id=None):
    statuses = ACTIVE
    return list_assignments(conn, chat_id=chat_id, statuses=statuses, limit=100)


def public(row):
    value = dict(row)
    value['result'] = _clean_text(value.get('result'), 'result', limit=4000)
    return value


def public_list(rows):
    return [public(row) for row in rows]


def json_dumps(rows):
    return json.dumps(public_list(rows), ensure_ascii=False)
