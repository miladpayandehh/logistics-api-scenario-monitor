"""Local synthetic reference API. No real addresses, accounts or orders."""
import json,threading,uuid,os,time
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlsplit,unquote

class Model:
    def __init__(self):self.orders={};self.lock=threading.Lock();self.faults={}
    def handle(self,method,path,d,headers):
        parts=[unquote(p) for p in urlsplit(path).path.split('/') if p]
        if parts==['auth','token'] and method=='POST':return 200,{'access_token':'local-demo-access','refresh_token':'local-demo-refresh','expires_in':3600}
        if headers.get('Authorization')!='Bearer local-demo-access':return 401,{'error':'unauthorized'}
        if len(parts)<2 or parts[0] not in ('v3','v4'):return 404,{}
        v,route=parts[:2]
        with self.lock:
            if self.faults.get((v,route)):return 503,{'error':'injected_demo_failure'}
            if route=='quotes' and method=='POST':return 200,{'quote_id':'quote-'+uuid.uuid4().hex,'amount_minor':1250}
            if route=='orders' and len(parts)==2 and method=='POST':
                corr=d.get('correlation')
                if not corr or headers.get('Idempotency-Key')!=corr:return 400,{}
                o=next((x for x in self.orders.values() if x['correlation']==corr),None)
                if not o:
                    oid=uuid.uuid4().hex;bar='demo-'+uuid.uuid4().hex
                    o={'version':v,'barcode':bar,'order_id':oid,'correlation':corr,'contract_id':'contract-'+oid,'status':'active','ready':time.time()+(0 if v=='v3' else 2)};self.orders[bar]=o
                return 200 if v=='v3' else 202,{'accepted':True,'barcode':o['barcode'],'correlation':corr,**({'order_id':o['order_id']} if v=='v3' else {})}
            if route=='orders' and len(parts)==4 and parts[3]=='cancel' and method=='POST':
                o=next((x for x in self.orders.values() if x['version']==v and x['order_id']==parts[2]),None)
                if not o or o['ready']>time.time() or o['status']!='active':return 409,{}
                o['status']='cancelled';return 200,{'accepted':True,'order_id':o['order_id']}
            if route=='orders' and len(parts)==4 and parts[2]=='by-correlation':o=next((x for x in self.orders.values() if x['correlation']==parts[3]),None)
            elif route=='tracking' and len(parts)==3:
                bar=parts[2]
                if bar=='demo-anchor-'+v:return 200,{'barcode':bar,'order_id':'anchor-'+v,'status':'delivered'}
                o=self.orders.get(bar)
            elif route=='tracking' and len(parts)==4 and parts[2]=='by-contract':o=next((x for x in self.orders.values() if x['contract_id']==parts[3]),None)
            elif route=='contracts' and len(parts)==4 and parts[2]=='by-barcode':o=self.orders.get(parts[3])
            else:return 404,{}
            if not o or o['version']!=v:return 404,{}
            if o['ready']>time.time():return 200,{'issued':False,'barcode':o['barcode'],'correlation':o['correlation']}
            return 200,{k:x for k,x in o.items() if k not in ('version','ready')}|{'issued':True}

def make_server(port=8081):
    model=Model()
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def run_request(self):
            try:
                length=int(self.headers.get('Content-Length',0));assert 0<=length<=65536
                body=json.loads(self.rfile.read(length)) if length else {}
                code,data=model.handle(self.command,self.path,body,self.headers)
            except (ValueError,TypeError,AttributeError,AssertionError):code,data=400,{'error':'bad_request'}
            raw=json.dumps(data).encode();self.send_response(code);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
        do_GET=do_POST=run_request
    server=ThreadingHTTPServer(('127.0.0.1',port),Handler);server.model=model;return server
if __name__=='__main__':make_server(int(os.environ.get('MOCK_PORT','8081'))).serve_forever()
