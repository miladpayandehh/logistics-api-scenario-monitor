"""Durable per-destination outbox. External delivery is at-least-once, not exactly-once."""
import os,hashlib
from urllib.parse import urlsplit
from . import store
from .adapter import request

def register(db,token):
    if not isinstance(token,str) or not 20<=len(token)<=4096 or any(c.isspace() for c in token):raise ValueError('invalid registration token')
    key=hashlib.sha256(token.encode()).hexdigest()
    db.execute("INSERT INTO destinations VALUES(?, 'fcm', ?, 1) ON CONFLICT(id) DO UPDATE SET active=1",(key,token));return key

def webhook(db,url):
    u=urlsplit(url)
    if u.scheme!='https' or not u.hostname or u.username or u.password or u.fragment:raise ValueError('HTTPS webhook required')
    key=hashlib.sha256(url.encode()).hexdigest()
    db.execute("INSERT INTO destinations VALUES(?, 'webhook', ?, 1) ON CONFLICT(id) DO UPDATE SET active=1",(key,url));return key

def send(row):
    payload={'id':row['event_id'],'version':row['version'],'service':row['service'],'level':row['level'],'message':row['message']}
    if row['kind']=='webhook':return request(row['address'],'POST',payload,{'Idempotency-Key':row['event_id']},8).http
    project=os.environ.get('MONITOR_FCM_PROJECT','');path=os.environ.get('GOOGLE_APPLICATION_CREDENTIALS','')
    if not project or not path:return 0
    if not all(c.isalnum() or c in '-_' for c in project):return 0
    from google.oauth2 import service_account
    from google.auth.transport.requests import Request
    credentials=service_account.Credentials.from_service_account_file(path,scopes=['https://www.googleapis.com/auth/firebase.messaging']);credentials.refresh(Request())
    body={'message':{'token':row['address'],'data':payload,'android':{'priority':'high'}}}
    return request('https://fcm.googleapis.com/v1/projects/'+project+'/messages:send','POST',body,{'Authorization':'Bearer '+credentials.token},8).http

def deliver(db,limit=20):
    t=store.now();rows=db.execute("SELECT d.*,e.version,e.service,e.level,e.message,a.kind,a.address FROM deliveries d JOIN events e ON e.id=d.event_id JOIN destinations a ON a.id=d.destination_id WHERE d.state='pending' AND d.due<=? AND a.active=1 ORDER BY d.due LIMIT ?",(t,limit)).fetchall()
    for r in rows:
        if not db.execute("UPDATE deliveries SET due=?,attempts=attempts+1 WHERE event_id=? AND destination_id=? AND state='pending' AND due=?",(t+600,r['event_id'],r['destination_id'],r['due'])).rowcount:continue
        try:code=send(r)
        except Exception:code=0 # Never log credentials, URLs or registration tokens.
        state='sent' if 200<=code<300 else 'failed' if r['attempts']+1>=8 else 'pending'
        db.execute('UPDATE deliveries SET state=?,due=? WHERE event_id=? AND destination_id=?',(state,store.now()+min(3600,30*2**r['attempts']),r['event_id'],r['destination_id']))
    return len(rows)
