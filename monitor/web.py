"""Read-only reports with authenticated device registration and signed callback hints."""
import hashlib,hmac,json,os,time,csv,io
from contextlib import closing
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlsplit,parse_qs
from . import store,delivery
from .config import ROOT
from .report import report
from .adapter import valid_id

STATIC={'/':('index.html','text/html; charset=utf-8'),'/app.js':('app.js','application/javascript'),'/style.css':('style.css','text/css')}

def make_server(c,port=None):
    if c['mode']=='live' and len(os.environ.get('MONITOR_DASHBOARD_TOKEN',''))<32:raise ValueError('set a high-entropy dashboard token of at least 32 characters')
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def reply(self,status,data,mime='application/json'):
            raw=json.dumps(data,ensure_ascii=False).encode() if mime=='application/json' else data
            self.send_response(status);self.send_header('Content-Type',mime);self.send_header('Content-Length',str(len(raw)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('X-Frame-Options','DENY');self.send_header('Referrer-Policy','no-referrer');self.send_header('Content-Security-Policy',"default-src 'self'; style-src 'self'; script-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'");self.end_headers();self.wfile.write(raw)
        def authorized(self):
            token=os.environ.get('MONITOR_DASHBOARD_TOKEN','')
            return (c['mode']=='demo' and not token and self.client_address[0]=='127.0.0.1') or (bool(token) and hmac.compare_digest(self.headers.get('Authorization','').encode(),('Bearer '+token).encode()))
        def body(self):
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=65536:raise ValueError('invalid length')
            return self.rfile.read(n)
        def do_GET(self):
            u=urlsplit(self.path)
            if u.path in STATIC:
                f,mime=STATIC[u.path];return self.reply(200,(ROOT/'web'/f).read_bytes(),mime)
            if u.path not in ('/api/report','/api/archive.csv'):return self.reply(404,{'error':'not_found'})
            if not self.authorized():return self.reply(401,{'error':'unauthorized'})
            if u.path=='/api/archive.csv':
                # Identifiers are allow-listed by the adapter; protect spreadsheet cells anyway.
                def cell(x):
                    if isinstance(x,str) and x.startswith(('=','+','-','@','\t','\r')):return "'"+x
                    return x
                with closing(store.connect()) as db:
                    cursor=db.execute('SELECT id,version,barcode,state,created,updated,cancel_http,verified_at,verify_result FROM orders ORDER BY created,id')
                    stream=io.StringIO();writer=csv.writer(stream);writer.writerow([c[0] for c in cursor.description]);writer.writerows([cell(x) for x in row] for row in cursor)
                return self.reply(200,stream.getvalue().encode(),'text/csv; charset=utf-8')
            try:
                n=int(parse_qs(u.query).get('minutes',['60'])[0]);assert n in (60,360,1440)
            except (ValueError,AssertionError):return self.reply(400,{'error':'invalid_range'})
            with closing(store.connect()) as db:return self.reply(200,report(db,n))
        def do_POST(self):
            path=urlsplit(self.path).path
            try:
                if path=='/api/callback':
                    raw=self.body(); secret=os.environ.get('MONITOR_CALLBACK_SECRET','');timestamp=self.headers.get('X-Event-Timestamp','');sig=self.headers.get('X-Event-Signature','')
                    if not secret or not timestamp.isdigit() or abs(store.now()-int(timestamp))>300 or not hmac.compare_digest(sig,hmac.new(secret.encode(),timestamp.encode()+b'.'+raw,hashlib.sha256).hexdigest()):return self.reply(401,{'error':'invalid_signature'})
                    d=json.loads(raw);eid=d.get('event_id');corr=d.get('correlation');kind=d.get('kind')
                    if not valid_id(eid) or not valid_id(corr) or kind not in ('accepted','failed','issued'):raise ValueError('invalid event')
                    with closing(store.connect()) as db:db.execute('INSERT OR IGNORE INTO callback_hints VALUES(?,?,?,?)',(eid,corr,store.now(),kind))
                    return self.reply(202,{'received':True})
                if path not in ('/api/devices','/api/devices/revoke'):return self.reply(404,{'error':'not_found'})
                if not self.authorized():return self.reply(401,{'error':'unauthorized'})
                d=json.loads(self.body())
                with closing(store.connect()) as db:
                    if path.endswith('/revoke'):
                        if not valid_id(d.get('id')):raise ValueError('invalid ID')
                        db.execute("UPDATE destinations SET active=0 WHERE id=? AND kind='fcm'",(d['id'],));return self.reply(200,{'revoked':True})
                    return self.reply(200,{'id':delivery.register(db,d.get('token'))})
            except (ValueError,TypeError,AttributeError,UnicodeError):return self.reply(400,{'error':'invalid_request'})
    host=c['dashboard_host']
    if host not in ('127.0.0.1','localhost'):raise ValueError('bind loopback and use HTTPS reverse proxy')
    return ThreadingHTTPServer((host,c['dashboard_port'] if port is None else port),Handler)
