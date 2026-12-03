import argparse,json,os,time,sys,concurrent.futures
from contextlib import closing
from . import store,auth,workers,policy,delivery
from .config import load,VERSIONS,SERVICES
from .web import make_server

def main():
    os.umask(0o077)
    p=argparse.ArgumentParser(description='Logistics API Scenario Monitor');p.add_argument('--config');sub=p.add_subparsers(dest='command',required=True)
    for x in ('init','auth','alerts','deliver','web','cycle','demo-loop'):sub.add_parser(x)
    q=sub.add_parser('probe');q.add_argument('version',choices=VERSIONS);q.add_argument('service',choices=SERVICES)
    for x in ('contracts','verify'):
        q=sub.add_parser(x);q.add_argument('version',choices=VERSIONS)
    q=sub.add_parser('review');q.add_argument('--ids-file',required=True);q.add_argument('--note',required=True)
    q=sub.add_parser('revoke-review');q.add_argument('batch')
    q=sub.add_parser('add-webhook');q.add_argument('--env',default='MONITOR_NOTIFICATION_WEBHOOK')
    a=p.parse_args();c=load(a.config);db=store.connect()
    if a.command=='init':store.init(db);auth.cipher(True);result='initialized'
    elif a.command=='auth':result=auth.renew(db,c)
    elif a.command=='probe':result=workers.probe(db,c,a.version,a.service)
    elif a.command=='contracts':result=workers.contracts(db,c,a.version)
    elif a.command=='verify':result=workers.verify(db,c,a.version)
    elif a.command=='alerts':result=policy.evaluate(db,c)
    elif a.command=='deliver':result=delivery.deliver(db)
    elif a.command=='web':make_server(c).serve_forever();return
    elif a.command=='review':result=store.review(db,[x.strip() for x in open(a.ids_file) if x.strip()],a.note)
    elif a.command=='revoke-review':result=db.execute('UPDATE review_batches SET revoked=? WHERE id=? AND revoked IS NULL',(store.now(),a.batch)).rowcount
    elif a.command=='add-webhook':result=delivery.webhook(db,os.environ.get(a.env,''))
    else:
        if c['mode']!='demo':raise ValueError('cycle helpers are demo-only; use independent cron jobs in live mode')
        def run_cycle():
            auth.renew(db,c)
            def run_version(v):
                with closing(store.connect()) as d:
                    for s in ('pricing','tracking','create'):workers.probe(d,c,v,s)
                    workers.contracts(d,c,v);workers.probe(d,c,v,'cancel');workers.verify(d,c,v)
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:list(pool.map(run_version,VERSIONS))
            policy.evaluate(db,c);delivery.deliver(db);print(json.dumps({'cycle':'complete','slot':store.minute()}),flush=True)
        while True:
            run_cycle()
            if a.command=='cycle':return
            time.sleep(max(1,60-time.time()%60+1))
    print(json.dumps({'command':a.command,'result':result}),flush=True)
if __name__=='__main__':
    try:main()
    except KeyboardInterrupt:sys.exit(0)
    except Exception as e:
        # Avoid dumping response bodies, credentials or URLs into cron output.
        print(json.dumps({'error':type(e).__name__}),file=sys.stderr);sys.exit(1)
