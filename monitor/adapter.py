"""Reference transport contract. Adapt only this boundary to an authorized API."""
from dataclasses import dataclass
import json, time, urllib.request, urllib.error
from urllib.parse import quote

@dataclass(frozen=True)
class Response:
    http: int
    ms: int
    body: object
    error: str = ''
    @property
    def ok(self): return 200 <= self.http < 300 and not self.error

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

def request(url,method='GET',body=None,headers=None,timeout=8):
    h={'Accept':'application/json', **(headers or {})}
    data=None if body is None else json.dumps(body,separators=(',',':')).encode()
    if data is not None: h['Content-Type']='application/json'
    start=time.monotonic()
    def elapsed(): return round((time.monotonic()-start)*1000)
    try:
        with urllib.request.build_opener(NoRedirect()).open(urllib.request.Request(url,data=data,headers=h,method=method),timeout=timeout) as r:
            raw=r.read(1024*1024+1)
            if len(raw)>1024*1024: return Response(r.status,elapsed(),None,'oversize_response')
            try: payload=json.loads(raw)
            except (ValueError,UnicodeError): return Response(r.status,elapsed(),None,'invalid_json')
            return Response(r.status,elapsed(),payload)
    except urllib.error.HTTPError as e:
        e.close(); return Response(e.code,elapsed(),None,'http_error')
    except (OSError,ValueError): return Response(0,elapsed(),None,'transport_error')

def valid_id(x): return isinstance(x,str) and 0<len(x)<=160 and all(ch.isalnum() or ch in '-_.' for ch in x)

class Adapter:
    def __init__(self,c,token=''):
        self.c=c; self.token=token
    def call(self,path,method='GET',body=None,key=None):
        h={}
        if self.token: h['Authorization']='Bearer '+self.token
        if key: h['Idempotency-Key']=key
        return request(self.c['api_base_url'].rstrip('/')+path,method,body,h,self.c['timeout_seconds'])
    def auth(self,body): return self.call('/auth/token','POST',body)
    def price(self,v,fixture): return self.call('/'+v+'/quotes','POST',fixture)
    def create(self,v,quote_id,correlation,fixture): return self.call('/'+v+'/orders','POST',{'quote_id':quote_id,'correlation':correlation,'fixture':fixture},correlation)
    def recover(self,v,correlation): return self.call('/'+v+'/orders/by-correlation/'+quote(correlation,safe=''))
    def track(self,v,barcode): return self.call('/'+v+'/tracking/'+quote(barcode,safe=''))
    def contract(self,v,barcode): return self.call('/'+v+'/contracts/by-barcode/'+quote(barcode,safe=''))
    def by_contract(self,v,cid): return self.call('/'+v+'/tracking/by-contract/'+quote(cid,safe=''))
    def cancel(self,v,oid,correlation): return self.call('/'+v+'/orders/'+quote(oid,safe='')+'/cancel','POST',{},'cancel-'+correlation)
