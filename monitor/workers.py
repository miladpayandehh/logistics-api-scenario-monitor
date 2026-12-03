"""Independent minute probes and bounded read-only lifecycle reconciliation."""
import hashlib,json,uuid
from . import store
from .adapter import Adapter, valid_id
from .auth import access

def obj(r): return r.body if r.ok and isinstance(r.body,dict) else {}
def hash_receipt(d): return hashlib.sha256(json.dumps(d,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def receipt_valid(o):
    try:
        d=json.loads(o['receipt_json']);return (hash_receipt(d)==o['receipt_hash'] and d['accepted'] is True and d['barcode']==o['barcode'] and d['correlation']==o['correlation'] and (d['order_id'] is None and o['version']=='v4' or valid_id(d['order_id']) and d['order_id']==o['order_id']))
    except (ValueError,TypeError,KeyError):return False

def same(d,barcode,oid=None): return d.get('barcode')==barcode and valid_id(d.get('order_id')) and (oid is None or d['order_id']==oid)

def grade(r,valid,c,s):
    if not r.ok or not valid:return 'BAD',r.error or 'invalid_business_response'
    if r.ms>c['slow_ms']:return 'SLOW','slow_response'
    return ('HTTP_OK' if s=='cancel' else 'GOOD'),'validated_response'

def probe(db,c,v,s,slot=None):
    slot=store.minute() if slot is None else slot
    if slot!=store.minute():return 'slot_expired'
    if not store.reserve(db,v,s,slot):return 'already_reserved'
    def done(g,reason,r=None):
        store.finish(db,v,s,slot,g,reason,r.http if r else None,r.ms if r else None); return g
    token=access(db)
    if not token:return done('BLOCKED','token_unavailable')
    a=Adapter(c,token)
    if s=='pricing':
        if not c['quote_fixture']:return done('BLOCKED','quote_fixture_missing')
        r=a.price(v,c['quote_fixture']); d=obj(r); ok=valid_id(d.get('quote_id')) and type(d.get('amount_minor')) is int and d['amount_minor']>=0
        with store.tx(db):
            if ok:db.execute('INSERT INTO quotes VALUES(?,?,?)',(v,slot,d['quote_id']))
            return done(*grade(r,ok,c,s),r)
    if s=='tracking':
        anchor=c['tracking_anchors'].get(v)
        if not valid_id(anchor):return done('BLOCKED','tracking_anchor_missing')
        r=a.track(v,anchor); return done(*grade(r,same(obj(r),anchor),c,s),r)
    if not c['enable_mutations']:return done('BLOCKED','mutations_disabled')
    if s=='create':
        q=db.execute('SELECT quote_id FROM quotes WHERE version=? AND slot=?',(v,slot)).fetchone()
        if not q:return done('BLOCKED','pricing_hold')
        if not c['order_fixture']:return done('BLOCKED','order_fixture_missing')
        if store.minute()!=slot:return done('BLOCKED','slot_expired')
        oid=uuid.uuid4().hex; corr=uuid.uuid4().hex; t=store.now()
        db.execute('INSERT INTO orders(id,version,slot,correlation,state,created,updated,contract_due,verify_due) VALUES(?,?,?,?,?,?,?,?,?)',(oid,v,slot,corr,'CREATE_RESERVED',t,t,t,t))
        r=a.create(v,q['quote_id'],corr,c['order_fixture']); d=obj(r)
        ok=valid_id(d.get('barcode')) and d.get('correlation')==corr and d.get('accepted') is True and (v=='v4' or valid_id(d.get('order_id')))
        receipt={'accepted':True,'barcode':d['barcode'],'correlation':corr,'order_id':d.get('order_id') if valid_id(d.get('order_id')) else None} if ok else None
        with store.tx(db):
            db.execute('UPDATE orders SET barcode=?,order_id=?,state=?,receipt_hash=?,receipt_json=?,updated=? WHERE id=?',(receipt['barcode'] if ok else None,receipt['order_id'] if ok else None,'ACCEPTED' if ok else 'CREATE_UNCERTAIN',hash_receipt(receipt) if ok else None,json.dumps(receipt,sort_keys=True) if ok else None,store.now(),oid))
            return done(*grade(r,ok,c,s),r)
    if s=='cancel':
        candidates=db.execute('SELECT o.* FROM orders o WHERE o.version=? AND o.receipt_hash IS NOT NULL AND o.contract_id IS NOT NULL AND o.cancel_reserved IS NULL AND o.state=\'ISSUED\' AND '+store.VISIBLE+' ORDER BY o.created DESC LIMIT ?',(v,c['cancel_scan_limit'])).fetchall()
        for o in candidates:
            if store.minute()!=slot:return done('BLOCKED','slot_expired')
            proof=identity(db,a,o,'cancel_preflight')
            if not proof or proof[0]!='active':continue
            if store.minute()!=slot:return done('BLOCKED','slot_expired')
            with store.tx(db):
                claimed=db.execute('UPDATE orders SET cancel_reserved=?,state=\'CANCEL_RESERVED\',updated=? WHERE id=? AND state=\'ISSUED\' AND cancel_reserved IS NULL AND verified_at IS NULL AND NOT EXISTS(SELECT 1 FROM review_items i JOIN review_batches b ON b.id=i.batch_id WHERE i.order_id=orders.id AND b.revoked IS NULL)',(store.now(),store.now(),o['id'])).rowcount
            if not claimed:continue
            r=a.cancel(v,proof[1],o['correlation']); d=obj(r); ok=d.get('accepted') is True and d.get('order_id')==proof[1]
            with store.tx(db):
                db.execute('UPDATE orders SET cancel_http=?,state=?,updated=?,verify_due=? WHERE id=? AND verified_at IS NULL',(r.http,'CANCEL_ACK' if ok else 'CANCEL_UNCERTAIN',store.now(),store.now(),o['id']))
                return done(*grade(r,ok,c,s),r)
        return done('BLOCKED','identity_or_status_blocked' if candidates else 'no_eligible_order')
    raise ValueError('unknown service')

def identity(db,a,o,purpose):
    """Record normalized evidence, never payloads; a receipt hash binds known identity."""
    evidence={}
    def get(label,response):
        evidence[label]={'http':response.http,'elapsed_ms':response.ms,'error':response.error}
        d=obj(response)
        evidence[label]['identity_match']=d.get('barcode')==o['barcode'] and d.get('correlation')==o['correlation']
        evidence[label]['status']=d.get('status') if d.get('status') in ('active','cancelled') else None
        return d
    def finish(result,p=None):
        db.execute('INSERT INTO verification_attempts(order_id,checked,purpose,result,evidence_json) VALUES(?,?,?,?,?)',(o['id'],store.now(),purpose,result,json.dumps(evidence,sort_keys=True)))
        return p
    if not receipt_valid(o):return finish('receipt_unverified')
    bar=o['barcode'];v=o['version'];first=get('barcode',a.track(v,bar));ctr=get('contract',a.contract(v,bar))
    cid=ctr.get('contract_id');oid=first.get('order_id')
    if not same(first,bar,o['order_id']) or not same(ctr,bar,oid) or ctr.get('issued') is not True or not valid_id(cid):return finish('insufficient')
    if o['contract_id'] and cid!=o['contract_id']:return finish('identity_conflict')
    third=get('contract_tracking',a.by_contract(v,cid))
    if not same(third,bar,oid) or third.get('contract_id')!=cid or first.get('contract_id')!=cid:return finish('identity_conflict')
    if any(d.get('correlation')!=o['correlation'] for d in (first,ctr,third)):return finish('identity_conflict')
    statuses=[d.get('status') for d in (first,ctr,third)]
    if not all(isinstance(x,str) for x in statuses) or len(set(statuses))!=1:return finish('status_conflict')
    status=statuses[0]
    return finish('verified' if status=='cancelled' else 'not_confirmed',(status,oid,cid)) if status in ('active','cancelled') else finish('insufficient')

def contracts(db,c,v):
    token=access(db)
    if not token:return 'token_unavailable'
    a=Adapter(c,token); t=store.now()
    db.execute("UPDATE orders SET state='REVIEW',updated=? WHERE version=? AND state IN ('CREATE_RESERVED','CREATE_UNCERTAIN') AND created<=?",(t,v,t-3600))
    # Ambiguous writes are reconciled via read-only correlation lookup, never replayed.
    uncertain=db.execute("SELECT * FROM orders WHERE version=? AND state IN ('CREATE_RESERVED','CREATE_UNCERTAIN') AND created<=? AND verify_due<=? ORDER BY created LIMIT ?",(v,t-60,t,c['contract_batch_limit'])).fetchall()
    for o in uncertain:
        if not db.execute("UPDATE orders SET verify_due=? WHERE id=? AND verify_due=? AND state IN ('CREATE_RESERVED','CREATE_UNCERTAIN')",(t+300,o['id'],o['verify_due'])).rowcount:continue
        r=a.recover(v,o['correlation']);d=obj(r)
        if d.get('correlation')==o['correlation'] and valid_id(d.get('barcode')) and valid_id(d.get('order_id')):
            db.execute("UPDATE orders SET barcode=?,order_id=?,state='REVIEW',verify_result='receipt_unverified',updated=? WHERE id=? AND state IN ('CREATE_RESERVED','CREATE_UNCERTAIN')",(d['barcode'],d['order_id'],store.now(),o['id']))
    db.execute("UPDATE orders SET state='EXPIRED_UNVERIFIED',updated=? WHERE version=? AND state='ACCEPTED' AND created<=?",(t,v,t-86400))
    rows=db.execute("SELECT * FROM orders WHERE version=? AND state='ACCEPTED' AND barcode IS NOT NULL AND contract_due<=? ORDER BY contract_due LIMIT ?",(v,t,c['contract_batch_limit'])).fetchall()
    for o in rows:
        if o['contract_checks']>=288:
            db.execute("UPDATE orders SET state='EXPIRED_UNVERIFIED' WHERE id=? AND state='ACCEPTED'",(o['id'],));continue
        # Claim before network. A lost read-only attempt is not evidence of absence.
        if not db.execute("UPDATE orders SET contract_due=? WHERE id=? AND state='ACCEPTED' AND contract_due=?",(store.minute(t)+300,o['id'],o['contract_due'])).rowcount:continue
        response=a.contract(v,o['barcode']);d=obj(response);ts=store.now();check_slot=store.minute(t)
        with store.tx(db):
            if d.get('issued') is True and valid_id(d.get('contract_id')) and same(d,o['barcode'],o['order_id']) and d.get('correlation')==o['correlation']:
                db.execute('INSERT INTO contract_observations(order_id,checked,result,http,elapsed_ms) VALUES(?,?,?,?,?)',(o['id'],ts,'issued',response.http,response.ms))
                db.execute("UPDATE orders SET order_id=?,contract_id=?,state='ISSUED',updated=?,absence_streak=0,verify_due=? WHERE id=? AND state='ACCEPTED'",(d['order_id'],d['contract_id'],ts,ts,o['id']));continue
            eligible=d.get('issued') is False and d.get('barcode')==o['barcode'] and d.get('correlation')==o['correlation']
            db.execute('INSERT INTO contract_observations(order_id,checked,result,http,elapsed_ms) VALUES(?,?,?,?,?)',(o['id'],ts,'absent' if eligible else 'unverified',response.http,response.ms))
            streak=0; last=None; level=o['absence_level']
            if eligible and o['contract_checks']>0:
                streak=o['absence_streak']+1 if o['absence_last'] is not None and check_slot-o['absence_last']==300 else 1
                last=check_slot
                new=2 if streak>=12 else 1 if streak>=6 else 0
                if new>level:
                    name='critical' if new==2 else 'warning';store.emit(db,v,'contract',name,'Contract not observed in consecutive eligible checks',o['id']+'-contract-'+name);level=new
            db.execute('UPDATE orders SET contract_checks=contract_checks+1,absence_streak=?,absence_last=?,absence_level=?,contract_due=?,updated=? WHERE id=? AND state=\'ACCEPTED\'',(streak,last,level,check_slot+300,ts,o['id']))
    return len(rows)

def verify(db,c,v):
    token=access(db)
    if not token:return 'token_unavailable'
    a=Adapter(c,token); t=store.now()
    rows=db.execute('SELECT * FROM orders WHERE version=? AND barcode IS NOT NULL AND receipt_hash IS NOT NULL AND verified_at IS NULL AND verify_due<=? ORDER BY verify_due,created LIMIT ?',(v,t,c['verify_batch_limit'])).fetchall()
    for o in rows:
        interval=120 if t-o['created']<900 else 300 if t-o['created']<3600 else 900 if t-o['created']<86400 else 86400
        if not db.execute('UPDATE orders SET verify_due=? WHERE id=? AND verify_due=? AND verified_at IS NULL',(t+interval,o['id'],o['verify_due'])).rowcount:continue
        p=identity(db,a,o,'verification')
        if p and p[0]=='cancelled':
            db.execute("UPDATE orders SET verified_at=?,verify_result='verified',order_id=?,contract_id=?,state='CANCEL_VERIFIED',updated=? WHERE id=? AND verified_at IS NULL",(store.now(),p[1],p[2],store.now(),o['id']))
        else:
            reason=db.execute('SELECT result FROM verification_attempts WHERE order_id=? AND purpose=\'verification\' ORDER BY id DESC LIMIT 1',(o['id'],)).fetchone()[0]
            db.execute('UPDATE orders SET verify_result=? WHERE id=? AND verified_at IS NULL',(reason,o['id']))
    return len(rows)

