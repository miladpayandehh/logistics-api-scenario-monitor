import sqlite3, time, uuid
from contextlib import contextmanager
from .config import ROOT, state_dir

def now(): return int(time.time())
def minute(t=None): return (now() if t is None else int(t))//60*60

def connect():
    db = sqlite3.connect(state_dir()/'monitor.sqlite3', timeout=10, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys=ON'); db.execute('PRAGMA busy_timeout=10000')
    return db

def init(db):
    db.execute('PRAGMA journal_mode=WAL')
    db.executescript((ROOT/'database/schema.sql').read_text())

@contextmanager
def tx(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        yield
        db.execute('COMMIT')
    except BaseException:
        db.execute('ROLLBACK'); raise

def reserve(db,v,s,slot):
    return db.execute('INSERT OR IGNORE INTO samples(version,service,slot,grade,reason,started) VALUES(?,?,?,\'RUNNING\',\'reserved\',?)',(v,s,slot,now())).rowcount == 1

def finish(db,v,s,slot,grade,reason,http=None,ms=None):
    db.execute('UPDATE samples SET grade=?,reason=?,http=?,elapsed_ms=?,finished=? WHERE version=? AND service=? AND slot=? AND grade=\'RUNNING\'',(grade,reason,http,ms,now(),v,s,slot))

def emit(db,v,s,level,message,event_id=None):
    eid=event_id or uuid.uuid4().hex; t=now()
    if db.execute('INSERT OR IGNORE INTO events VALUES(?,?,?,?,?,?)',(eid,v,s,level,t,message)).rowcount:
        db.execute('INSERT OR IGNORE INTO deliveries(event_id,destination_id,due) SELECT ?,id,? FROM destinations WHERE active=1',(eid,t))
    return eid

VISIBLE = """o.verified_at IS NULL AND NOT EXISTS(SELECT 1 FROM review_items i JOIN review_batches b ON b.id=i.batch_id WHERE i.order_id=o.id AND b.revoked IS NULL)"""

def review(db,ids,note):
    if not ids or not note.strip(): raise ValueError('explicit order IDs and review note required')
    bid=uuid.uuid4().hex
    with tx(db):
        db.execute('INSERT INTO review_batches VALUES(?,?,?,NULL)',(bid,now(),note))
        for oid in set(ids):
            if not db.execute('SELECT 1 FROM orders WHERE id=?',(oid,)).fetchone(): raise ValueError('unknown order ID')
            db.execute('INSERT INTO review_items VALUES(?,?)',(bid,oid))
    return bid
