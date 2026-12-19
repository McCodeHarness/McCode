import json, os, sqlite3, uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(os.environ.get('MCCODE_ROOT', Path(__file__).resolve().parent.parent))
DATA = ROOT / 'data'
DATA.mkdir(exist_ok=True)
SCRATCH = str(DATA / 'scratch')
Path(SCRATCH).mkdir(exist_ok=True)

def _load_local_secrets():
    """Load the optional local secrets file without ever logging its values.

    McCode keeps provider credentials out of the checked-in JSON configuration.
    The desktop launcher can therefore use ``.env.local\\secrets.env`` while the
    settings UI continues to redact credentials in API responses.
    """
    candidates = (ROOT / '.env.local' / 'secrets.env', ROOT / '.env.local')
    for path in candidates:
        try:
            if not path.is_file():
                continue
            for raw in path.read_text('utf-8').splitlines():
                line = raw.strip()
                if not line or line.startswith('#') or '=' not in line:
                    continue
                name, value = line.split('=', 1)
                name = name.strip()
                value = value.strip().strip('"').strip("'")
                if name and value and name not in os.environ:
                    os.environ[name] = value
            break
        except (OSError, UnicodeDecodeError):
            continue

_load_local_secrets()

def is_scratch(path):
    return os.path.normcase(os.path.realpath(path)) == os.path.normcase(os.path.realpath(SCRATCH))
DEFAULT = {'h2_enabled': False, 'providers': [], 'default_profile': '', 'profiles': [], 'mcp_servers': {}, 'workspace': SCRATCH, 'max_tokens': 16384, 'context_chars': 160000}

def config():
    from .private_solver import add_profile
    p = DATA / 'config.json'
    backup = DATA / 'config.backup.json'
    try:
        # Load a fresh catalog on first run, keeping user settings separate.
        source = p if p.exists() else Path(__file__).with_name('model_catalog.json')
        cfg = json.loads(source.read_text('utf-8')) if source.exists() else {}
    except (json.JSONDecodeError, UnicodeDecodeError):
        # Live file is corrupt — restore it from the last-known-good backup.
        cfg = json.loads(backup.read_text('utf-8'))
        save_config(cfg)
    if cfg and p.exists():
        try:
            if not backup.exists() or backup.read_bytes() != p.read_bytes():
                backup.write_bytes(p.read_bytes())
        except OSError:
            pass
    merged = DEFAULT | cfg
    # Resolve environment-backed providers only in memory.  This keeps the
    # credential out of data/config.json and lets the local secrets file be
    # edited independently by an agent or the user.
    for provider in merged.get('providers', []):
        env_name = provider.get('api_key_env')
        if env_name and os.environ.get(env_name):
            provider['api_key'] = os.environ[env_name]
    return add_profile(merged)

def save_config(value):
    # Keep environment-backed provider settings portable between machines.
    if 'providers' in value:
        providers = []
        for provider in value['providers']:
            entry = dict(provider)
            env_name = entry.get('api_key_env')
            if env_name and os.environ.get(env_name) and entry.get('api_key') == os.environ[env_name]:
                entry.pop('api_key', None)
            providers.append(entry)
        value = {**value, 'providers': providers}
    tmp = DATA / ('config-'+uuid.uuid4().hex+'.tmp')
    tmp.write_text(json.dumps(value, indent=2), 'utf-8')
    tmp.replace(DATA / 'config.json')
    try:(DATA / 'config.backup.json').write_bytes((DATA / 'config.json').read_bytes())
    except OSError:pass

class _Connection(sqlite3.Connection):
    """A SQLite connection whose transaction context also releases its handle."""
    def __exit__(self, exc_type, exc_value, traceback):
        try:
            return super().__exit__(exc_type, exc_value, traceback)
        finally:
            self.close()

def db():
    c = sqlite3.connect(DATA / 'mccode.sqlite', timeout=5, factory=_Connection)
    c.row_factory = sqlite3.Row
    c.execute('PRAGMA journal_mode=WAL')
    c.execute('PRAGMA busy_timeout=5000')
    c.execute('CREATE TABLE IF NOT EXISTS working_context(chat_id TEXT PRIMARY KEY,message_count INTEGER,prefix_hash TEXT,active TEXT)')
    c.executescript('CREATE TABLE IF NOT EXISTS chats(id TEXT PRIMARY KEY,title TEXT,messages TEXT,updated TEXT DEFAULT CURRENT_TIMESTAMP); CREATE TABLE IF NOT EXISTS memory(key TEXT PRIMARY KEY,value TEXT); CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT,chat_id TEXT,run_id TEXT,event TEXT); CREATE INDEX IF NOT EXISTS events_chat_id_id ON events(chat_id,id);')
    c.execute('CREATE TRIGGER IF NOT EXISTS clean_working_context AFTER DELETE ON chats BEGIN DELETE FROM working_context WHERE chat_id=OLD.id; END')
    from .bot_roster import init_schema
    init_schema(c)
    from .team_assignments import init_schema as init_assignment_schema
    init_assignment_schema(c)
    if 'workspace' not in {row['name'] for row in c.execute('PRAGMA table_info(chats)')}:        c.execute('ALTER TABLE chats ADD COLUMN workspace TEXT')
    return c

def chats():
    # Event IDs identify changes even when several messages arrive in one second.
    with db() as c:
        rows=[dict(x) for x in c.execute('SELECT id,title,workspace,updated,COALESCE((SELECT MAX(events.id) FROM events WHERE events.chat_id=chats.id),0) AS revision FROM chats ORDER BY revision DESC,updated DESC')]
        for row in rows:
            messages=json.loads(c.execute('SELECT messages FROM chats WHERE id=?',(row['id'],)).fetchone()['messages'])
            for role,key in (('user','last_user'),('assistant','last_assistant')):
                content=next((m.get('content') for m in reversed(messages) if m.get('role')==role and m.get('content')), '')
                if isinstance(content,list):content=' '.join(str(p.get('text','')) for p in content if isinstance(p,dict) and p.get('type')=='text')
                content=' '.join(str(content).split())
                row[key]=content[:280]
            row['message_count']=sum(1 for m in messages if m.get('role') in ('user','assistant'))
            instruction=c.execute("SELECT id,event FROM events WHERE chat_id=? AND json_extract(event,'$.type')='instruction_received' ORDER BY id DESC LIMIT 1",(row['id'],)).fetchone()
            row['instruction']=({'revision':instruction['id'],**json.loads(instruction['event'])} if instruction else None)
        return rows

def get_chat(id):
    with db() as c:
        row = c.execute('SELECT * FROM chats WHERE id=?', (id,)).fetchone()
        return dict(row) | {'messages': json.loads(row['messages'])} if row else None

def save_chat(id, title, messages, workspace=None):
    with db() as c: c.execute('INSERT INTO chats(id,title,messages,workspace) VALUES(?,?,?,?) ON CONFLICT(id) DO UPDATE SET messages=excluded.messages, updated=CURRENT_TIMESTAMP, workspace=COALESCE(excluded.workspace,chats.workspace)', (id,title,json.dumps(messages),workspace))

def memory(key=None, value=None):
    with db() as c:
        if value is not None: c.execute('INSERT OR REPLACE INTO memory VALUES(?,?)',(key,value))
        return {r['key']:r['value'] for r in c.execute('SELECT * FROM memory')}

def log_event(chat_id,run_id,event):
    stored = dict(event)
    stored.setdefault('timestamp', datetime.now(timezone.utc).isoformat())
    with db() as c:c.execute('INSERT INTO events(chat_id,run_id,event) VALUES(?,?,?)',(chat_id,run_id,json.dumps(stored)))

def chat_events(chat_id, limit=300):
    """Return stored activity events, newest-bounded by default.

    The events table is a durable audit log and may span months of use. Chat
    restoration only needs recent progress/error context; loading the entire
    table into memory can make long-running installations appear to leak RAM.
    """
    with db() as c:
        if limit is None:
            rows=c.execute('SELECT event FROM events WHERE chat_id=? ORDER BY id',(chat_id,)).fetchall()
        else:
            rows=c.execute('SELECT event FROM (SELECT id,event FROM events WHERE chat_id=? ORDER BY id DESC LIMIT ?) ORDER BY id',(chat_id,max(1,int(limit)))).fetchall()
        return [json.loads(r['event']) for r in rows]

TODOS_FILE=DATA/'todos.json'

def load_todos(chat_id=None):
    try:
        rows=json.loads(TODOS_FILE.read_text('utf-8')) if TODOS_FILE.is_file() else {}
        todos=rows.get(chat_id or 'default',[])
        return [t for t in todos if isinstance(t,dict) and t.get('content')]
    except Exception:return []

def save_todos(chat_id,todos):
    try:
        rows=json.loads(TODOS_FILE.read_text('utf-8')) if TODOS_FILE.is_file() else {}
        rows[chat_id or 'default']=todos
        TODOS_FILE.write_text(json.dumps(rows,indent=1),'utf-8')
    except Exception:pass

def _message_text(content):
    if isinstance(content,list):
        return ' '.join(str(p.get('text','')) for p in content if isinstance(p,dict) and p.get('type')=='text')
    return str(content or '')

def resolve_thread(ref):
    q=str(ref or '').strip().lstrip('@#')
    if q.lower().startswith('thread:'):q=q[7:].strip()
    if not q:return None
    exact=get_chat(q)
    if exact:return exact
    with db() as c:
        rows=c.execute('SELECT * FROM chats WHERE id LIKE ? ORDER BY updated DESC',(q+'%',)).fetchall()
        if not rows:
            rows=c.execute('SELECT * FROM chats WHERE lower(title) LIKE ? ORDER BY updated DESC',('%'+q.lower()+'%',)).fetchall()
        if not rows:return None
        row=dict(rows[0])
        return row | {'messages':json.loads(row['messages'])}

def format_thread_excerpt(chat,limit=12,max_chars=12000):
    msgs=[m for m in chat.get('messages',[]) if m.get('role') in ('user','assistant') and _message_text(m.get('content')).strip()]
    tail=msgs[-max(1,int(limit)):]
    lines=[f"[Referenced Thread {chat['id']} · Title: {chat.get('title','Untitled')} · Workspace: {chat.get('workspace') or 'default'}]"]
    total=len(lines[0])
    for m in tail:
        role='User' if m.get('role')=='user' else 'Assistant'
        body=_message_text(m.get('content')).strip()
        if len(body)>1500:body=body[:1500]+'…'
        entry=f"{role}: {body}"
        if total+len(entry)>max_chars:break
        lines.append(entry);total+=len(entry)
    return '\n'.join(lines)

def expand_thread_references(text,exclude_id=None):
    import re
    pattern=re.compile(r'(?:@|#)\bthread:([A-Za-z0-9_-]{4,64})\b',re.I)
    refs=[]
    seen=set()
    for match in pattern.finditer(str(text or '')):
        token=match.group(1)
        chat=resolve_thread(token)
        if not chat or chat['id']==exclude_id or chat['id'] in seen:continue
        seen.add(chat['id'])
        refs.append({'id':chat['id'],'title':chat.get('title',''),'excerpt':format_thread_excerpt(chat)})
    if not refs:return text,[]
    blocks='\n\n'.join(r['excerpt'] for r in refs)
    return f"{text}\n\n---\n{blocks}",refs

