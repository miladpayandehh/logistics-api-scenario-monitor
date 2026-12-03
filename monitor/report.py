from . import store
from .config import VERSIONS,SERVICES
from datetime import datetime,timezone

def report(db,minutes=60,t=None):
    end=store.minute(t)-60; start=end-(minutes-1)*60; series=[]
    for v in VERSIONS:
        for s in SERVICES:
            rows={r['slot']:dict(r) for r in db.execute('SELECT slot,grade,reason,http,elapsed_ms FROM samples WHERE version=? AND service=? AND slot BETWEEN ? AND ?',(v,s,start,end))}
            data=[]
            for k in range(start,end+1,60):
                r=rows.get(k,{'slot':k,'grade':'MISSING','reason':'no_sample','http':None,'elapsed_ms':None})
                if r['grade']=='RUNNING':r['grade']='UNFINISHED'
                data.append(r)
            good=sum(r['grade'] in ('GOOD','HTTP_OK','SLOW') for r in data);bad=sum(r['grade']=='BAD' for r in data); missing=minutes-good-bad
            latencies=sorted(r['elapsed_ms'] for r in data if r['elapsed_ms'] is not None and r['grade'] in ('GOOD','HTTP_OK','SLOW','BAD'))
            p95=latencies[max(0,(95*len(latencies)+99)//100-1)] if latencies else None
            series.append({'avg_ms':round(sum(latencies)/len(latencies),1) if latencies else None,'p95_ms':p95,'version':v,'service':s,'good':good,'bad':bad,'missing':missing,'coverage':round((good+bad)*100/minutes,2),'samples':data})
    fields='o.id,o.version,o.barcode,o.state,o.created,o.cancel_http,o.verified_at,o.verify_result'
    visible=db.execute('SELECT COUNT(*) FROM orders o WHERE '+store.VISIBLE).fetchone()[0]
    total=db.execute('SELECT COUNT(*) FROM orders').fetchone()[0]
    verified=db.execute('SELECT COUNT(*) FROM orders WHERE verified_at IS NOT NULL').fetchone()[0]
    return {'contract_states':[dict(r) for r in db.execute("SELECT version,state,COUNT(*) AS count FROM orders GROUP BY version,state ORDER BY version,state")],'contract_observations':[dict(r) for r in db.execute("SELECT o.version,o.barcode,c.checked,c.result,c.http,c.elapsed_ms FROM contract_observations c JOIN orders o ON o.id=c.order_id ORDER BY c.checked DESC,c.id DESC LIMIT 100")],'incidents':[dict(r) for r in db.execute('SELECT version,service,level,bad,good,last_slot FROM incidents ORDER BY version,service')],'as_of':datetime.now(timezone.utc).isoformat(),'minutes':minutes,'series':series,'orders':{'total':total,'verified':verified,'followup':visible,'reviewed_unverified':total-verified-visible},'followup':[dict(r) for r in db.execute('SELECT '+fields+' FROM orders o WHERE '+store.VISIBLE+' ORDER BY created DESC LIMIT 200')],'archive':[dict(r) for r in db.execute('SELECT '+fields+' FROM orders o ORDER BY created DESC LIMIT 200')],'events':[dict(r) for r in db.execute('SELECT * FROM events ORDER BY created DESC LIMIT 100')]}
