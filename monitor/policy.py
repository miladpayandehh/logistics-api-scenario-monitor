"""Evidence-based state transitions; delivery is decoupled from evaluation."""
import uuid
from . import store
from .config import VERSIONS,SERVICES

def transition(state,grade,slot,service,slow_services):
    d=dict(state); event=None
    if d.get('last_slot') is not None and slot!=d['last_slot']+60:d['bad']=d['good']=0
    d['last_slot']=slot
    bad=grade=='BAD' or (grade=='SLOW' and service in slow_services)
    good=grade in ('GOOD','HTTP_OK') or (grade=='SLOW' and service not in slow_services)
    warn,crit=(15,30) if service=='cancel' else (3,6)
    if bad:
        d['good']=0;d['bad']+=1
        if d['level']<2 and d['bad']>=crit:d['level']=2;event='critical'
        elif d['level']==0 and d['bad']>=warn:d['level']=1;d['incident_id']=uuid.uuid4().hex;event='warning'
    elif good:
        d['bad']=0;d['good']+=1
        if d['level']==2 and d['good']>=2:event='recovery';d['level']=0;d['good']=0
        elif d['level']==1:d['level']=0;d['good']=0;d['incident_id']=None
    else:d['bad']=d['good']=0
    return d,event

def evaluate(db,c,t=None):
    t=store.now() if t is None else t; cutoff=store.minute(t-90); n=0
    with store.tx(db):
        for v in VERSIONS:
            for s in SERVICES:
                r=db.execute('SELECT * FROM incidents WHERE version=? AND service=?',(v,s)).fetchone()
                d=dict(r) if r else {'last_slot':None,'level':0,'bad':0,'good':0,'incident_id':None}
                start=max(cutoff-60,(d['last_slot']+60) if d['last_slot'] is not None else cutoff)
                for slot in range(start,cutoff+1,60):
                    if not db.execute('INSERT OR IGNORE INTO evaluations VALUES(?,?,?,?)',(v,s,slot,'PENDING')).rowcount:continue
                    row=db.execute('SELECT grade,elapsed_ms,finished FROM samples WHERE version=? AND service=? AND slot=?',(v,s,slot)).fetchone()
                    g='MISSING' if not row else 'UNFINISHED' if row['grade']=='RUNNING' or (row['finished'] is not None and row['finished']>slot+90) else row['grade']
                    if g in ('GOOD','BAD','SLOW','HTTP_OK') and row['elapsed_ms'] is None:g='UNVERIFIED'
                    db.execute('UPDATE evaluations SET grade=? WHERE version=? AND service=? AND slot=?',(g,v,s,slot))
                    d,event=transition(d,g,slot,s,c['slow_alert_services'])
                    if event:
                        store.emit(db,v,s,event,f'{v.upper()} {s}: {event}',d['incident_id']+'-'+event)
                        if event=='recovery':d['incident_id']=None
                    db.execute('INSERT INTO incidents VALUES(?,?,?,?,?,?,?) ON CONFLICT(version,service) DO UPDATE SET last_slot=excluded.last_slot,level=excluded.level,bad=excluded.bad,good=excluded.good,incident_id=excluded.incident_id',(v,s,d['last_slot'],d['level'],d['bad'],d['good'],d['incident_id']));n+=1
    return n
