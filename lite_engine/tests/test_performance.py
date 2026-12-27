"""Same kernel, real sqlite state, fixtures authored locally. No external API."""
import tempfile,unittest,sys,sqlite3,threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from contextlib import closing
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'lite_engine'),str(ROOT)]
from lite import LiteWorld
from performance import FastWorld,FastKernel,VerifiedWorldPool
from engine import genesis,narrative
from genesis_system import propose,initialize,system_command

class PerformanceTests(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup);self.root=Path(self.t.name)
    def open(self,cls,path,**kwargs):
        w=cls(path,offline=True,**kwargs);self.addCleanup(w.close);return w
    def test_identical_events_120_turns_and_narrative_prefix(self):
        a=self.open(LiteWorld,self.root/'slow.db');b=self.open(FastWorld,self.root/'fast.db')
        m=propose('港区工人生活',{'family':'科幻','seed':1})
        initialize(a,m,confirmed=True);initialize(b,m,confirmed=True)
        for i in range(120):
            action={'kind':'wait'} if i%7!=0 else {'kind':'rest'}
            r=a.player_turn('a',action,i+1);s=b.player_turn('a',action,i+1)
            self.assertEqual(r,s)
            if i in (0,40,80,119):
                self.assertEqual(a.kernel.verify(),b.kernel.verify())
                self.assertEqual(a.kernel.records(),b.kernel.records())
                for scope,lens in [('actor','a'),('god',None)]:
                    self.assertEqual(narrative.collect(a.kernel,scope,lens,i,i+2),b.kernel.collect(scope,lens,i,i+2))
                self.assertEqual(b.kernel.prefix_digest(i+2),narrative.digest(a.kernel.records()))
        self.assertLess(b.kernel.stats['rows_verified'],130)
    def test_schedule_receipt_history_reopen_and_fork(self):
        p=self.root/'fast.db';w=FastWorld(p,offline=True)
        initialize(w,propose('雨港',{'family':'科幻','system':True}),confirmed=True)
        w.kernel.schedule(0,'a','私人观察')
        w.player_turn('a',{'kind':'civ_harvest','resource':'water','amount':1},2)
        cmd=system_command(w,'a','claim1',3,'claim','first_water')
        system_command(w,'a','buy1',cmd['revision'],'buy','ration')
        w.step()
        w.kernel.shock(w.view('a')['world']['place'],'food',1)
        full=w.kernel.records()
        summary=w.kernel.system_event_rows()
        from genesis_system.adapter import _ops,_water_evidence
        self.assertEqual(len(full),len(summary))
        self.assertEqual(_ops(full,'a'),_ops(summary,'a'))
        self.assertEqual(_water_evidence(full,'a'),_water_evidence(summary,'a'))
        for n in range(1,len(full)+1):
            for after in range(n+1):
                for scope,lens in [('actor','a'),('god',None)]:
                    self.assertEqual(narrative.collect(w.kernel,scope,lens,after,n),w.kernel.collect(scope,lens,after,n))
        old=w.kernel.verify();tip=w.kernel.revision()
        child=w.kernel.fork(self.root/'fork.db',tip-1);child.verify();child.db.close()
        w.close()
        with closing(FastWorld(p,offline=True)) as q:
            self.assertEqual(q.kernel.verify(),old);self.assertEqual(q.kernel.revision(),tip)
            self.assertEqual(q.kernel.stats['rows_verified'],tip)
        with closing(LiteWorld(p,offline=True)) as q:
            self.assertEqual(q.kernel.verify(),old)
    def test_external_and_same_connection_tamper_fail_closed(self):
        for external in (False,True):
            p=self.root/('external.db' if external else 'same.db')
            w=self.open(FastWorld,p);initialize(w,propose('都市'),confirmed=True);w.step()
            self.assertEqual(w.kernel.revision(),2)
            dbc=sqlite3.connect(p) if external else w.kernel.db
            with dbc:
                dbc.execute('DROP TRIGGER no_update')
                dbc.execute("UPDATE log SET body=body||' ' WHERE seq=1")
            if external:dbc.close()
            with self.assertRaises(ValueError):w.kernel.verify()
            with self.assertRaises(ValueError):w.step()
    def test_rollback_and_external_valid_commit(self):
        p=self.root/'world.db';w=self.open(FastWorld,p);initialize(w,propose('都市'),confirmed=True)
        before=w.kernel.state()
        with self.assertRaises(RuntimeError):
            with w.kernel.db:
                w.kernel.db.execute('BEGIN IMMEDIATE')
                w.kernel.append({'kind':'schedule','id':'rollback','actor':'a','time':0,'text':'不可提交'})
                self.assertEqual(w.kernel.state()['pending'][0]['id'],'rollback')
                raise RuntimeError()
        self.assertEqual(w.kernel.state(),before)
        with closing(LiteWorld(p,offline=True)) as old:old.kernel.schedule(0,'a','其他连接有效写入')
        self.assertEqual(w.kernel.state()['pending'][0]['text'],'其他连接有效写入')
        self.assertGreaterEqual(w.kernel.stats['full_replays'],2)
    def test_legacy_private_beliefs_and_memory_replay(self):
        from engine.acwk import Kernel
        path=self.root/'legacy.db';original=Kernel(path);self.addCleanup(original.db.close)
        original.init({'a':{'name':'甲'},'b':{'name':'乙'}},{'food:a':2})
        original.schedule(0,'a','我听见有消息')
        def decide(p):
            if p['actor']=='a':
                return {'action':{'kind':'say','targets':['b'],'text':'我不确定消息真假'},
                'beliefs':[{'claim':'可能有消息','confidence':0.4,'evidence':[p['observations'][0]['id']]}]}
            return {'action':{'kind':'wait'},'beliefs':[]}
        original.step(decide)
        k=FastKernel(path);self.addCleanup(k.db.close)
        self.assertEqual(original.verify(),k.verify())
        self.assertEqual(original.packet(original.state(),'b'),k.packet(k.state(),'b'))
        self.assertEqual(k.state()['beliefs']['b'],{})
        self.assertEqual(original.state()['memory']['a'],k.state()['memory']['a'])
        k.schedule(10,'b','仅乙私知');k.step(lambda _: {'action':{'kind':'wait'},'beliefs':[]})
        self.assertEqual(original.verify(),k.verify())
        self.assertEqual(narrative.collect(original,'actor','a',1),k.collect('actor','a',1))
    def test_external_modification_during_batch_aborts_append(self):
        path=self.root/'world.db';w=self.open(FastWorld,path)
        initialize(w,propose('港口'),confirmed=True);w.kernel.schedule(0,'a','听见消息')
        n=w.kernel.revision()
        def decide_batch(packets):
            # Simulate an external writer illegally modifying prefix while NPC is deciding.
            with closing(sqlite3.connect(path)) as db:
                with db:
                    db.execute('DROP TRIGGER no_update')
                    db.execute("UPDATE log SET body=body||' ' WHERE seq=1")
            return [{'action':{'kind':'wait'},'beliefs':[]} for p in packets]
        with self.assertRaises(ValueError):w.kernel.step(None,autonomous=True,batch_decide=decide_batch)
        self.assertEqual(w.kernel.db.execute('SELECT count(*) FROM log').fetchone()[0],n)
    def test_mutating_returned_snapshot_and_pool_lease(self):
        path=self.root/'world.sqlite';pool=VerifiedWorldPool(2);self.addCleanup(pool.close)
        w=FastWorld(path,offline=True);initialize(w,propose('都市'),confirmed=True);w.close()
        first=[]
        def lease(i):
            with closing(FastWorld(path,offline=True,pool=pool)) as w:
                k=w.kernel;s=k.state();s['civilization']['cash']['a']=999
                current=k.state();self.assertNotEqual(current['civilization']['cash']['a'],999)
                w.step();first.append((id(k),k.revision()))
        lease(0)
        with ThreadPoolExecutor(max_workers=1) as ex:ex.submit(lease,1).result()
        self.assertEqual(len(first),2);self.assertEqual(first[0][0],first[1][0]);self.assertEqual(first[1][1],3)

if __name__=='__main__':unittest.main()
