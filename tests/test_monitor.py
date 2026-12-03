import hashlib,hmac,json,os,tempfile,threading,unittest
from unittest.mock import patch
from pathlib import Path
from monitor import store,auth,workers,policy,delivery
from monitor.config import ROOT,load
from monitor.mock import make_server
from monitor.web import make_server as web_server
from monitor.report import report
from monitor.adapter import request

class PolicyTests(unittest.TestCase):
    def run_grades(self,grades,service='pricing',slow=('pricing',)):
        d={'last_slot':None,'level':0,'bad':0,'good':0,'incident_id':None};events=[]
        for i,g in enumerate(grades):
            d,e=policy.transition(d,g,i*60,service,slow)
            if e:events.append((i+1,e))
        return d,events
    def test_primary_362(self):
        self.assertEqual(self.run_grades(['BAD']*8+['GOOD']*2)[1],[(3,'warning'),(6,'critical'),(10,'recovery')])
    def test_cancel_15302(self):
        self.assertEqual(self.run_grades(['BAD']*32+['HTTP_OK']*2,'cancel')[1],[(15,'warning'),(30,'critical'),(34,'recovery')])
    def test_missing_breaks_streak(self):
        self.assertEqual(self.run_grades(['BAD']*2+['MISSING']+['BAD']*3)[1],[(6,'warning')])
    def test_blocked_breaks_recovery(self):
        self.assertEqual(self.run_grades(['BAD']*6+['GOOD','BLOCKED','GOOD','GOOD'])[1],[(3,'warning'),(6,'critical'),(10,'recovery')])
    def test_warning_only_recovery_silent(self):
        self.assertEqual(self.run_grades(['BAD']*3+['GOOD']*3)[1],[(3,'warning')])
    def test_slow_default_and_override(self):
        self.assertEqual(self.run_grades(['SLOW']*6,'create')[1],[])
        self.assertEqual(self.run_grades(['SLOW']*6,'create',('create',))[1],[(3,'warning'),(6,'critical')])
    def test_gap_resets(self):
        d={'last_slot':0,'level':0,'bad':2,'good':0,'incident_id':None};d,e=policy.transition(d,'BAD',120,'pricing',('pricing',));self.assertIsNone(e);self.assertEqual(d['bad'],1)

class IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.env=patch.dict(os.environ,{'MONITOR_STATE':self.temp.name,'MONITOR_DASHBOARD_TOKEN':'','MONITOR_CALLBACK_SECRET':''});self.env.start()
        self.mock=make_server(0);self.thread=threading.Thread(target=self.mock.serve_forever,daemon=True);self.thread.start()
        self.c=load(ROOT/'config/demo.json');self.c['api_base_url']='http://127.0.0.1:'+str(self.mock.server_port)
        self.db=store.connect();store.init(self.db);self.clock=1800000000;self.time=patch('monitor.store.now',side_effect=lambda:self.clock);self.time.start();self.assertEqual(auth.renew(self.db,self.c),'renewed')
    def tearDown(self):
        self.time.stop();self.db.close();self.mock.shutdown();self.mock.server_close();self.thread.join();self.env.stop();self.temp.cleanup()
    def create(self,v):
        self.assertEqual(workers.probe(self.db,self.c,v,'pricing'),'GOOD');self.assertEqual(workers.probe(self.db,self.c,v,'create'),'GOOD');return self.db.execute('SELECT * FROM orders WHERE version=?',(v,)).fetchone()
    def test_lifecycle_both_versions(self):
        for v in ('v3','v4'):
            o=self.create(v);self.assertEqual(workers.probe(self.db,self.c,v,'create'),'already_reserved');self.assertEqual(workers.probe(self.db,self.c,v,'tracking'),'GOOD')
            self.mock.model.orders[o['barcode']]['ready']=0;workers.contracts(self.db,self.c,v)
            self.assertEqual(workers.probe(self.db,self.c,v,'cancel'),'HTTP_OK')
            self.assertIsNone(self.db.execute('SELECT verified_at FROM orders WHERE id=?',(o['id'],)).fetchone()[0]);workers.verify(self.db,self.c,v)
            self.assertEqual(self.db.execute('SELECT state FROM orders WHERE id=?',(o['id'],)).fetchone()[0],'CANCEL_VERIFIED');self.assertEqual(workers.probe(self.db,self.c,v,'cancel'),'already_reserved')
        self.assertEqual(report(self.db,60,self.clock+60)['orders']['verified'],2)
    def test_missing_pricing_and_disabled_write(self):
        self.assertEqual(workers.probe(self.db,self.c,'v3','create'),'BLOCKED');self.assertEqual(len(self.mock.model.orders),0)
        self.c['enable_mutations']=False;self.assertEqual(workers.probe(self.db,self.c,'v4','create'),'BLOCKED')
        self.assertEqual(report(self.db,60,self.clock+60)['series'][1]['missing'],60)
    def test_actual_http_failure(self):
        self.mock.model.faults[('v3','quotes')]=True;self.assertEqual(workers.probe(self.db,self.c,'v3','pricing'),'BAD');r=self.db.execute('SELECT * FROM samples').fetchone();self.assertEqual(r['http'],503);self.assertIsNotNone(r['elapsed_ms'])
    def test_receipt_tampering_blocks_cancel(self):
        o=self.create('v3');workers.contracts(self.db,self.c,'v3');self.db.execute('UPDATE orders SET receipt_hash=? WHERE id=?',('tampered',o['id']));self.assertEqual(workers.probe(self.db,self.c,'v3','cancel'),'BLOCKED');self.assertEqual(self.mock.model.orders[o['barcode']]['status'],'active');self.assertEqual(self.db.execute('SELECT result FROM verification_attempts').fetchone()[0],'receipt_unverified')
    def test_contract_absence_and_no_green(self):
        o=self.create('v4');self.mock.model.orders[o['barcode']]['ready']=float('inf');workers.contracts(self.db,self.c,'v4')
        for _ in range(12):self.clock+=300;workers.contracts(self.db,self.c,'v4')
        self.assertEqual([x['level'] for x in self.db.execute('SELECT level FROM events ORDER BY created')],['warning','critical']);self.mock.model.orders[o['barcode']]['ready']=0;self.clock+=300;workers.contracts(self.db,self.c,'v4');self.assertEqual(self.db.execute('SELECT COUNT(*) FROM events').fetchone()[0],2)
    def test_manual_review_does_not_verify(self):
        o=self.create('v3');bid=store.review(self.db,[o['id']],'Operator-reviewed demonstration');r=report(self.db,60,self.clock+60);self.assertEqual(r['orders'],{'total':1,'verified':0,'followup':0,'reviewed_unverified':1});self.assertEqual(len(r['archive']),1);self.db.execute('UPDATE review_batches SET revoked=? WHERE id=?',(self.clock,bid));self.assertEqual(report(self.db)['orders']['followup'],1)
    def test_policy_independent_and_outbox(self):
        dest=delivery.register(self.db,'demo-device-token-0000000000')
        for i in range(6):
            slot=self.clock;store.reserve(self.db,'v3','pricing',slot);store.finish(self.db,'v3','pricing',slot,'BAD','demo',503,20);policy.evaluate(self.db,self.c,slot+90);self.clock+=60
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM events').fetchone()[0],2);self.assertEqual(self.db.execute('SELECT COUNT(*) FROM deliveries').fetchone()[0],2)
        with patch('monitor.delivery.send',return_value=200):delivery.deliver(self.db)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM deliveries WHERE state='sent'").fetchone()[0],2);self.assertEqual(policy.evaluate(self.db,self.c,self.clock+30),0)
    def test_token_cache_encrypted(self):
        row=self.db.execute('SELECT cipher FROM token_cache').fetchone()[0];self.assertNotIn(b'local-demo-access',row);self.assertEqual(auth.access(self.db),'local-demo-access');self.assertEqual(auth.renew(self.db,self.c),'cache_ready')
    def test_report_and_callback_http(self):
        token='test-only-dashboard-token-not-for-production';secret='test-only-callback-secret';self.c['mode']='live'
        with patch.dict(os.environ,{'MONITOR_DASHBOARD_TOKEN':token,'MONITOR_CALLBACK_SECRET':secret}):
            w=web_server(self.c,0);thread=threading.Thread(target=w.serve_forever,daemon=True);thread.start();base='http://127.0.0.1:'+str(w.server_port)
            try:
                self.assertEqual(request(base+'/api/report').http,401);self.assertEqual(request(base+'/api/report',headers={'Authorization':'Bearer '+token}).http,200)
                data={'event_id':'demo-event','correlation':'demo-correlation','kind':'issued'};raw=json.dumps(data,separators=(',',':')).encode();stamp=str(self.clock);sig=hmac.new(secret.encode(),stamp.encode()+b'.'+raw,hashlib.sha256).hexdigest();h={'X-Event-Timestamp':stamp,'X-Event-Signature':sig}
                self.assertEqual(request(base+'/api/callback','POST',data).http,401);self.assertEqual(request(base+'/api/callback','POST',data,h).http,202);self.assertEqual(request(base+'/api/callback','POST',data,h).http,202);self.assertEqual(self.db.execute('SELECT COUNT(*) FROM callback_hints').fetchone()[0],1)
            finally:w.shutdown();w.server_close();thread.join()
    def test_ambiguous_create_not_replayed(self):
        self.mock.model.faults[('v4','orders')]=True;workers.probe(self.db,self.c,'v4','pricing');self.assertEqual(workers.probe(self.db,self.c,'v4','create'),'BAD');self.assertEqual(workers.probe(self.db,self.c,'v4','create'),'already_reserved');self.clock+=3601;workers.contracts(self.db,self.c,'v4');self.assertEqual(self.db.execute('SELECT state FROM orders').fetchone()[0],'REVIEW')

if __name__=='__main__':unittest.main()

