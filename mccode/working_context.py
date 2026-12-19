"""Reuse automatic compaction without replacing the user's scrollback."""
import hashlib,json
from . import store

def signature(messages):
    digest=hashlib.sha256()
    for m in messages:
        digest.update(json.dumps(m,sort_keys=True,ensure_ascii=False).encode('utf8'))
        digest.update(b'\n')
    return digest.hexdigest()

def save(chat_id,history,active):
    if not chat_id:return
    with store.db() as c:
        c.execute('INSERT OR REPLACE INTO working_context VALUES(?,?,?,?)',
                  (chat_id,len(history),signature(history),json.dumps(active,ensure_ascii=False)))

def load(chat_id,history):
    if not chat_id:return history
    with store.db() as c:
        row=c.execute('SELECT * FROM working_context WHERE chat_id=?',(chat_id,)).fetchone()
    if not row:return history
    n=row['message_count']
    if len(history)<n or signature(history[:n])!=row['prefix_hash']:return history
    return json.loads(row['active'])+history[n:]

def latest_images(messages):
    last=-1
    for i,m in enumerate(messages):
        parts=m.get('content')
        if isinstance(parts,list) and any(p.get('type')=='image_url' for p in parts):last=i
    out=[]
    for i,m in enumerate(messages):
        if i!=last and isinstance(m.get('content'),list):
            m={**m,'content':[{'type':'text','text':'[Screenshot from an earlier step]'} if p.get('type')=='image_url' else p for p in m['content']]}
        out.append(m)
    return out

def estimate(chat_id,history):
    from .agent import text_context
    active=load(chat_id,history)
    working=latest_images(active)
    images=sum(p.get('type')=='image_url' for m in working if isinstance(m.get('content'),list) for p in m['content'])
    return {'chars':len(text_context(working)) if working else 0,'images':images,'count':len(working),'summarized':active is not history}

def threshold(cfg,window,output):
    # 160k characters was the legacy global default, independent of profile.
    configured=int(cfg.get('context_chars') or 160000)
    safe=max(1,min(3*window,4*(window-output)))
    return safe if configured==160000 else min(safe,configured)

