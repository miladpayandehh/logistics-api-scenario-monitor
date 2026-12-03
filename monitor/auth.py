"""One encrypted access/refresh cache; only the auth worker may renew it."""
import os,json,fcntl
from cryptography.fernet import Fernet, InvalidToken
from .config import state_dir
from .store import now
from .adapter import Adapter

def cipher(create=False):
    p=state_dir()/'token.key'
    if create:
        try:
            fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            with os.fdopen(fd,'wb') as f: f.write(Fernet.generate_key())
        except FileExistsError: pass
    return Fernet(p.read_bytes())

def pair(db):
    row=db.execute('SELECT * FROM token_cache WHERE id=1').fetchone()
    if not row:return None
    try: return json.loads(cipher().decrypt(row['cipher']))
    except (OSError,ValueError,InvalidToken):return None

def access(db):
    p=pair(db)
    return p['access_token'] if p and p['expires']>now()+30 else None

def renew(db,c):
    with open(state_dir()/'auth.lock','a') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:return 'busy'
        p=pair(db)
        if p and p['expires']>now()+300:return 'cache_ready'
        a=Adapter(c); response=None
        if p and p.get('refresh_token'):response=a.auth({'grant_type':'refresh_token','refresh_token':p['refresh_token']})
        if not response or not response.ok:
            if c['mode']=='demo': body={'grant_type':'demo'}
            else:
                user=os.environ.get('MONITOR_API_USER',''); password=os.environ.get('MONITOR_API_PASSWORD','')
                if not user or not password:return 'credentials_missing'
                body={'grant_type':'password','username':user,'password':password}
            response=a.auth(body)
        d=response.body
        if not response.ok or not isinstance(d,dict) or not all(isinstance(d.get(k),str) and d[k] for k in ('access_token','refresh_token')) or type(d.get('expires_in')) is not int or d['expires_in']<=30:return 'auth_failed'
        p={'access_token':d['access_token'],'refresh_token':d['refresh_token'],'expires':now()+d['expires_in']}
        db.execute('INSERT INTO token_cache VALUES(1,?,?) ON CONFLICT(id) DO UPDATE SET cipher=excluded.cipher,expires=excluded.expires',(cipher(True).encrypt(json.dumps(p).encode()),p['expires']))
        return 'renewed'
