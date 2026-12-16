"""Durable per-chat follow-ups and steering at model/tool boundaries."""
import asyncio
from . import store

def db():
    c=store.db()
    c.executescript('CREATE TABLE IF NOT EXISTS pending_messages(id INTEGER PRIMARY KEY AUTOINCREMENT,chat_id TEXT,message TEXT,profile TEXT,kind TEXT,position INTEGER,state TEXT DEFAULT "pending"); CREATE TABLE IF NOT EXISTS queue_state(chat_id TEXT PRIMARY KEY,paused INTEGER DEFAULT 0);')
    return c

def enqueue(chat_id,message,profile=None,kind='queue'):
    if not isinstance(message,str) or not message.strip():raise ValueError('Message cannot be empty')
    with db() as c:
        position=c.execute('SELECT COALESCE(MAX(position),0)+1 FROM pending_messages WHERE chat_id=?',(chat_id,)).fetchone()[0]
        cursor=c.execute('INSERT INTO pending_messages(chat_id,message,profile,kind,position) VALUES(?,?,?,?,?)',(chat_id,message,profile,kind,position))
        return cursor.lastrowid

def listing(chat_id):
    with db() as c:
        row=c.execute('SELECT paused FROM queue_state WHERE chat_id=?',(chat_id,)).fetchone()
        return {'paused':bool(row and row['paused']),'items':[dict(x) for x in c.execute('SELECT * FROM pending_messages WHERE chat_id=? AND state="pending" ORDER BY position,id',(chat_id,))]}

def pause(chat_id,paused=True):
    with db() as c:c.execute('INSERT INTO queue_state VALUES(?,?) ON CONFLICT(chat_id) DO UPDATE SET paused=excluded.paused',(chat_id,int(paused)))

def take(chat_id,kind='queue'):
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        if kind=='queue':
            row=c.execute('SELECT paused FROM queue_state WHERE chat_id=?',(chat_id,)).fetchone()
            if row and row['paused']:return None
        row=c.execute('SELECT * FROM pending_messages WHERE chat_id=? AND state="pending" AND kind=? ORDER BY position,id LIMIT 1',(chat_id,kind)).fetchone()
        if not row:return None
        c.execute('UPDATE pending_messages SET state="consumed" WHERE id=?',(row['id'],))
        return dict(row)

def edit(chat_id,id,message):
    if not message.strip():raise ValueError('Message cannot be empty')
    with db() as c:c.execute('UPDATE pending_messages SET message=? WHERE chat_id=? AND id=? AND state="pending"',(message,chat_id,id))

def remove(chat_id,id):
    with db() as c:c.execute('UPDATE pending_messages SET state="cancelled" WHERE chat_id=? AND id=? AND state="pending"',(chat_id,id))

def restore(id):
    with db() as c:c.execute('UPDATE pending_messages SET state="pending" WHERE id=?',(id,))

def reorder(chat_id,ids):
    with db() as c:
        current=[r['id'] for r in c.execute('SELECT id FROM pending_messages WHERE chat_id=? AND state="pending"',(chat_id,))]
        if len(ids)!=len(set(ids)) or set(ids)!=set(current):raise ValueError('Queue changed. Refresh it and reorder again.')
        for i,id in enumerate(ids):c.execute('UPDATE pending_messages SET position=? WHERE id=? AND chat_id=?',(i,id,chat_id))

def steer_next(chat_id,expected_id=None,message=None):
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        row=c.execute('SELECT * FROM pending_messages WHERE chat_id=? AND state="pending" AND kind="queue" ORDER BY position,id LIMIT 1',(chat_id,)).fetchone()
        if not row or (expected_id is not None and row['id']!=expected_id):raise ValueError('The next queued message changed. Refresh the queue and try again.')
        text=row['message'] if message is None else message
        if not isinstance(text,str) or not text.strip():raise ValueError('Message cannot be empty')
        c.execute('UPDATE pending_messages SET kind="steer",message=? WHERE id=?',(text,row['id']))
        return row['id']

def merge(chat_id,source_id,target_id,source_message=None,target_message=None):
    if source_id==target_id:raise ValueError('Drop onto a different queued message')
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        rows={r['id']:r for r in c.execute('SELECT * FROM pending_messages WHERE chat_id=? AND state="pending" AND id IN (?,?)',(chat_id,source_id,target_id))}
        if len(rows)!=2:raise ValueError('A queued message was already delivered or removed. Refresh the queue and try again.')
        source=rows[source_id]['message'] if source_message is None else source_message
        target=rows[target_id]['message'] if target_message is None else target_message
        if not all(isinstance(t,str) and t.strip() for t in (source,target)):raise ValueError('Message cannot be empty')
        c.execute('UPDATE pending_messages SET message=? WHERE id=?',(target.rstrip()+'\n\n'+source.lstrip(),target_id))
        c.execute('UPDATE pending_messages SET state="cancelled" WHERE id=?',(source_id,))

class Steering:
    def __init__(self,chat_id):
        self.chat_id=chat_id;self.changed=asyncio.Event()
        self.goal_paused=False;self.resume=asyncio.Event();self.resume.set()
        self.compaction=None
    def set_goal_paused(self,paused):
        self.goal_paused=paused
        if paused:self.resume.clear()
        else:self.resume.set()
    def pending(self):return any(x['kind']=='steer' for x in listing(self.chat_id)['items'])
    def signal(self):self.changed.set()
    def drain(self):
        self.changed.clear();items=[]
        while item:=take(self.chat_id,'steer'):items.append(item)
        return items
