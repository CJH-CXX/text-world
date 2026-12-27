"""Real FastWorld SQLite continuation, with optional synthetic provider."""
import tempfile, unittest
from pathlib import Path
from auto_advance import advance
from performance import FastWorld
from genesis_system import propose,initialize
from engine import civilization
from engine.runtime import RuleAgent

class AdvanceTests(unittest.TestCase):
    def build(self,family='东方仙侠',subgenre='宗门收徒',scenario=None,offline=True,client=None,mode='ultra'):
        m=propose('持续世界中的具体生活',{'family':family,'subgenre':subgenre,'seed':19,'system':False})
        if scenario:scenario(m['scenario'])
        td=tempfile.TemporaryDirectory();self.addCleanup(td.cleanup)
        path=Path(td.name)/'w.db';w=FastWorld(path,offline=offline,model_client=client,mode=mode)
        self.addCleanup(w.close);initialize(w,m,confirmed=True);return w,path
    def test_travel_arrival_and_stale_retry_cross_genres(self):
        for family,sub in [('东方仙侠','宗门收徒'),('都市脑洞','穿书反派'),('末世','天灾求生')]:
            w,_=self.build(family,sub)
            p=w.view('a');dest=p['world']['routes'][0]['to'];rev=w.kernel.revision()
            r=advance(w,'a',{'kind':'move','destination':dest},rev)
            self.assertEqual(r['stop_reason'],'arrived')
            self.assertGreaterEqual(r['batches'],2)
            self.assertEqual(w.view('a')['world']['place'],dest)
            self.assertTrue(all(x['action']['kind'] in ('move','wait') for x in r['own_results']))
            self.assertEqual(r['through']-r['before'],r['batches'])
            self.assertTrue(civilization.conservation(w.kernel.verify()['civilization'])['ok'])
            with self.assertRaises(ValueError):advance(w,'a',{'kind':'wait'},rev)
    def test_wait_not_time_skip_and_cancel_resume_without_repeat(self):
        w,path=self.build();rev=w.kernel.revision()
        one=advance(w,'a',{'kind':'wait'},rev)
        self.assertEqual(one['batches'],1)
        dest=w.view('a')['world']['routes'][0]['to']
        cancel=[False];seen=[]
        before=w.kernel.revision()
        def committed(event):seen.append(event);cancel[0]=True
        r=advance(w,'a',{'kind':'move','destination':dest},before,cancel=lambda:cancel[0],on_commit=committed)
        self.assertEqual(r['stop_reason'],'cancelled');self.assertEqual(r['batches'],1);self.assertTrue(w.view('a')['world']['busy'])
        w.close();reopened=FastWorld(path,offline=True);self.addCleanup(reopened.close)
        resumed=advance(reopened,'a',{'kind':'wait'},r['through'])
        self.assertEqual(resumed['stop_reason'],'arrived')
        self.assertEqual(reopened.view('a')['world']['place'],dest)
        self.assertEqual(sum(x['action']['kind']=='move' for x in reopened.kernel.state()['history']['a']),1)
        self.assertEqual(len(seen),1)
    def test_work_finite_and_material_research_bottleneck(self):
        def patch(sc):
            c=sc['civilization'];place=sc['world_state']['positions']['a'];c['jobs']['testjob']={'place':place,'employer':'b','wage':2,'capacity':4,'label':'手工任务'}
            c['cash']['b']=100;c['inventories']['a']['herbs']=8;c['experiments']['failtest']={'input':{'herbs':1},'requires':[],'threshold':1000}
        w,_=self.build(scenario=patch)
        start=w.view('a')['civilization']['cash']
        r=advance(w,'a',{'kind':'civ_work','job':'testjob'},w.kernel.revision(),repeat=3)
        self.assertGreaterEqual(r['completed_actions'],1);self.assertLessEqual(r['completed_actions'],3)
        self.assertGreaterEqual(w.view('a')['civilization']['cash'],start+2)
        amount=w.view('a')['civilization']['inventory']['herbs']
        r=advance(w,'a',{'kind':'civ_experiment','topic':'failtest'},w.kernel.revision(),repeat=4)
        self.assertEqual(r['stop_reason'],'research_bottleneck')
        self.assertEqual(r['completed_actions'],1)
        self.assertEqual(w.view('a')['civilization']['inventory']['herbs'],amount-1)
        self.assertTrue(civilization.conservation(w.kernel.verify()['civilization'])['ok'])
    def test_direct_observation_pause_prevents_more_work(self):
        def patch(sc):
            c=sc['civilization'];place=sc['world_state']['positions']['a'];c['jobs']['testjob']={'place':place,'employer':'b','wage':1,'capacity':4};c['cash']['b']=100
        w,_=self.build(scenario=patch)
        # Force first action now; next new observation stops continuation
        # without another labor action. All history remains valid.
        w.kernel.schedule(0,'a','开始授权工作')
        w.kernel.schedule(30,'a','出现新情况，请选择')
        # Initial own observation is itself a decision point, so no repeats.
        r=advance(w,'a',{'kind':'civ_work','job':'testjob'},w.kernel.revision(),repeat=4)
        self.assertEqual(r['stop_reason'],'new_event');self.assertEqual(r['completed_actions'],1)
        self.assertTrue(civilization.conservation(w.kernel.verify()['civilization'])['ok'])
    def test_rest_and_repeat_work_without_interruptions(self):
        def patch(sc):
            pos=sc['world_state']['positions'];place=pos['a'];other=next(x for x in sc['world_state']['places'] if x!=place)
            for actor in pos:
                if actor!='a':pos[actor]=other
            c=sc['civilization'];c['jobs']['testjob']={'place':place,'employer':'b','wage':1,'capacity':5};c['cash']['b']=100
        w,_=self.build(scenario=patch)
        start=w.view('a')['civilization']['cash'];r=advance(w,'a',{'kind':'civ_work','job':'testjob'},w.kernel.revision(),repeat=3)
        self.assertEqual(r['stop_reason'],'target_reached');self.assertEqual(r['completed_actions'],3)
        self.assertEqual(w.view('a')['civilization']['cash'],start+3)
        r=advance(w,'a',{'kind':'rest'},w.kernel.revision())
        self.assertEqual(r['stop_reason'],'rested')
        self.assertFalse(w.view('a')['cognition']['sleeping'])
        self.assertLessEqual(w.view('a')['cognition']['fatigue'],.18)
        self.assertTrue(all(x['action']['kind'] in ('rest','wait','wake') for x in r['own_results']))
        self.assertTrue(civilization.conservation(w.kernel.verify()['civilization'])['ok'])
    def test_due_stimulus_after_first_work_does_not_repeat_payment(self):
        def patch(sc):
            pos=sc['world_state']['positions'];place=pos['a'];other=next(x for x in sc['world_state']['places'] if x!=place)
            for actor in pos:
                if actor!='a':pos[actor]=other
            c=sc['civilization'];c['jobs']['testjob']={'place':place,'employer':'b','wage':1,'capacity':5};c['cash']['b']=100
        w,_=self.build(scenario=patch)
        start=w.view('a')['civilization']['cash']
        w.kernel.schedule(150,'a','新的重要消息到达')
        r=advance(w,'a',{'kind':'civ_work','job':'testjob'},w.kernel.revision(),repeat=4)
        self.assertEqual(r['stop_reason'],'new_event')
        self.assertEqual(r['completed_actions'],1)
        self.assertEqual(r['own_results'][-1]['action']['kind'],'wait')
        self.assertEqual(w.view('a')['civilization']['cash'],start+1)
        self.assertIn('新的重要消息到达',str(w.view('a')['observations']))
    def test_time_cap_and_conflict_reject_spending(self):
        w,_=self.build();rev=w.kernel.revision()
        r=advance(w,'a',{'kind':'wait'},rev,max_minutes=1)
        self.assertEqual(r['stop_reason'],'time_limit');self.assertEqual(rev,w.kernel.revision());self.assertFalse(r['committed'])
        with self.assertRaises(ValueError):advance(w,'a',{'kind':'wait'},rev,repeat=2)
        r=advance(w,'a',{'kind':'wait'},rev,cancel=lambda:True)
        self.assertEqual(r['stop_reason'],'cancelled');self.assertEqual(rev,w.kernel.revision())
    def test_online_important_route_and_provider_error(self):
        class Fixture:
            def __init__(self):self.n=0
            def __call__(self,i,p,n):
                self.n+=1
                if 'actor' in p:return RuleAgent()(p),{}
                return {'actors':{a:RuleAgent()(v['private_view']) for a,v in p.items()}},{}
        f=Fixture();w,_=self.build(offline=False,client=f)
        dest=w.view('a')['world']['routes'][0]['to']
        r=advance(w,'a',{'kind':'move','destination':dest},w.kernel.revision(),max_model_batches=1)
        self.assertEqual(r['calls'],f.n);self.assertGreaterEqual(f.n,1)
        self.assertEqual(r['stop_reason'],'model_limit')
        self.assertTrue(w.view('a')['world']['busy'])
        class Fail:
            def __call__(self,*args):raise OSError('internal confidential error')
        w.client=Fail()
        # Deliver explicit stimulus to important NPC, then verify failed batch
        # is not committed and error body is not surfaced.
        w.kernel.schedule(w.view('a')['time'],'b','新的可见刺激')
        rev=w.kernel.revision();result=advance(w,'a',{'kind':'wait'},rev)
        self.assertEqual(result['stop_reason'],'provider_failure')
        self.assertEqual(result['through'],rev);self.assertFalse(result['committed'])
        self.assertNotIn('internal confidential',str(result))
if __name__=='__main__':unittest.main()
