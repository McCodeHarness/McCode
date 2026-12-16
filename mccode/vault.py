"""Windows-user-bound encrypted storage. Plain values never leave the vault API."""
import csv,io,json,uuid,threading
from pathlib import Path
from urllib.parse import urlsplit
import win32crypt
from . import store

LOCK=threading.RLock()

def path():return store.DATA/'vault.dpapi'

def _read_encrypted(target, default):
    with LOCK:
        if not target.exists():
            return default
        raw = win32crypt.CryptUnprotectData(target.read_bytes(), None, None, None, 0)[1]
        return json.loads(raw.decode('utf-8'))


def _write_encrypted(target, items):
    with LOCK:
        encoded = json.dumps(items, ensure_ascii=False).encode('utf-8')
        encrypted = win32crypt.CryptProtectData(encoded, 'McCode personal vault', None, None, None, 0)
        tmp = target.with_suffix('.tmp')
        tmp.write_bytes(encrypted)
        tmp.replace(target)


def read():
    return _read_encrypted(path(), [])


def write(items):
    _write_encrypted(path(), items)


# Private identity and banking details never enter the model-facing vault list,
# browser autofill, saved login matching, or SSH credential APIs.
BANK_FIELDS = ('bank_name', 'bank_account', 'routing', 'debit_name', 'debit_number',
               'debit_exp_month', 'debit_exp_year')
PROFILE_FIELDS = {
    'personal': ('proper_name', 'home_address', 'phone', 'ssn', *BANK_FIELDS),
    'business': ('title', 'business_name', 'business_address', 'business_phone',
                 'business_website', 'ein', *BANK_FIELDS),
}


def _profiles():
    return _read_encrypted(store.DATA / 'profiles.dpapi', {})


def profile_status():
    profiles = _profiles()
    return {kind: [key for key in fields if profiles.get(kind, {}).get(key)]
            for kind, fields in PROFILE_FIELDS.items()}


def profile_field(kind, key):
    if key not in PROFILE_FIELDS.get(kind, ()):
        raise ValueError('Choose a personal or business field.')
    return _profiles().get(kind, {}).get(key, '')


def save_profile(kind, changes):
    if kind not in PROFILE_FIELDS or not isinstance(changes, dict):
        raise ValueError('Choose a personal or business profile.')
    with LOCK:
        profiles = _profiles()
        profile = profiles.setdefault(kind, {})
        for key, value in changes.items():
            if key not in PROFILE_FIELDS[kind] or not isinstance(value, str) or len(value) > 2048:
                raise ValueError('Check the profile fields and lengths.')
            value = value.strip()
            if not value:
                profile.pop(key, None)
                continue
            if key in ('debit_number', 'routing', 'ssn', 'ein', 'debit_exp_month', 'debit_exp_year'):
                value = value.replace(' ', '').replace('-', '')
                if not value.isascii() or not value.isdecimal():
                    raise ValueError('Use digits for tax IDs, routing numbers and debit card details.')
                if key in ('routing', 'ssn', 'ein') and len(value) != 9:
                    raise ValueError('Routing numbers, SSNs and EINs need 9 digits.')
                if key == 'debit_number' and not 12 <= len(value) <= 19:
                    raise ValueError('Debit card numbers need 12–19 digits.')
                if key == 'debit_exp_month' and not 1 <= int(value) <= 12:
                    raise ValueError('Enter a month from 1 to 12.')
                if key == 'debit_exp_year' and len(value) not in (2, 4):
                    raise ValueError('Use a two- or four-digit expiration year.')
            profile[key] = value
        _write_encrypted(store.DATA / 'profiles.dpapi', profiles)
        return list(profile)


def bookmark_profiles():
    return _read_encrypted(store.DATA / 'bookmarks.dpapi', {})


def save_bookmarks(account, entries):
    with LOCK:
        profiles = bookmark_profiles()
        existing = profiles.setdefault(account, [])
        by_location = {(tuple(item['folders']), item['url']): item for item in existing}
        imported = updated = 0
        for item in entries:
            key = tuple(item['folders']), item['url']
            if key in by_location:
                by_location[key]['title'] = item['title']
                updated += 1
            else:
                by_location[key] = item
                existing.append(item)
                imported += 1
        _write_encrypted(store.DATA / 'bookmarks.dpapi', profiles)
        return dict(imported=imported, updated=updated)


def origin(url):
    parts=urlsplit(url)
    if parts.scheme not in ('http','https') or not parts.hostname:raise ValueError('A full http:// or https:// website URL is required')
    port=parts.port
    return parts.scheme.lower()+'://'+parts.hostname.lower()+(f':{port}' if port and port!=({'http':80,'https':443}[parts.scheme]) else '')

def public(item):
    result={k:item.get(k,'') for k in ('id','kind','label','account','url','username','host','port')}
    if item['kind']=='card':result['last4']=item.get('number','')[-4:]
    return result

def list_items(kind=None,url=None):
    items=read()
    if kind:items=[x for x in items if x['kind']==kind]
    if url:items=[x for x in items if x['kind']!='password' or origin(x['url'])==origin(url)]
    return [public(x) for x in items]

def put(item):
    allowed={'password':('label','account','url','username','password','notes'),'address':('label','name','given_name','family_name','email','phone','organization','line1','line2','city','state','postal_code','country'),'card':('label','name','number','exp_month','exp_year','billing_address'),'ssh':('label','host','port','username','password','key_file','key_passphrase')}
    kind=item.get('kind')
    if kind not in allowed:raise ValueError('Choose password, address, card, or SSH')
    clean={k:str(item.get(k,'')) for k in allowed[kind]}
    clean|={'id':item.get('id') or uuid.uuid4().hex,'kind':kind}
    if kind=='password':
        origin(clean['url'])
        if not clean['password']:raise ValueError('Password is empty')
    if kind=='card':
        clean['number']=''.join(x for x in clean['number'] if x.isdigit())
        if not 12<=len(clean['number'])<=19:raise ValueError('Card number must contain 12–19 digits')
        if not clean['exp_month'].isdigit() or not 1<=int(clean['exp_month'])<=12:raise ValueError('Expiration month must be 1–12')
    if kind=='ssh':
        if not clean['host'] or not clean['username']:raise ValueError('SSH host and username are required')
        clean['port']=clean['port'] or '22'
        if not clean['port'].isdigit() or not 1<=int(clean['port'])<=65535:raise ValueError('SSH port must be 1–65535')
    with LOCK:
        items=read();items=[x for x in items if x['id']!=clean['id']];items.append(clean);write(items)
    return public(clean)

def remove(id):
    with LOCK:write([x for x in read() if x['id']!=id])

def get(id):
    return next((x for x in read() if x['id']==id),None)

def import_passwords(content:bytes,account:str):
    text=content.decode('utf-8-sig');reader=csv.DictReader(io.StringIO(text, newline=''))
    if not reader.fieldnames:raise ValueError('Password CSV is empty')
    names={x.lower().strip():x for x in reader.fieldnames}
    def value(row,*keys):return next(((row.get(names[k]) or '') for k in keys if k in names),'')
    if 'password' not in names or not any(k in names for k in ('url','website','origin','login_uri')):raise ValueError('CSV needs URL/website and password columns. Chrome/Google Password Manager exports are supported.')
    imported=updated=skipped=0
    with LOCK:
        items=read()
        index = {(origin(x['url']), x.get('username', '')): x
                 for x in items if x['kind'] == 'password' and x.get('account') == account}
        for row in reader:
            url=value(row,'url','website','origin','login_uri').strip();password=value(row,'password')
            try:site=origin(url)
            except ValueError:skipped+=1;continue
            if not password:skipped+=1;continue
            username=value(row,'username','user','login_username')
            existing=index.get((site, username))
            entry={'id':existing['id'] if existing else uuid.uuid4().hex,'kind':'password','label':value(row,'name','title') or urlsplit(url).hostname,'account':account,'url':url,'username':username,'password':password,'notes':value(row,'note','notes')}
            if existing:
                existing.update(entry)
                updated += 1
            else:
                items.append(entry)
                index[(site, username)] = entry
                imported += 1
        write(items)
    return {'imported':imported,'updated':updated,'skipped':skipped,'account':account}
