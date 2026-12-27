import unittest,tempfile,sys, threading
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from lite import LiteWorld,genesis,RuleAgent
from engine import civilization

class ProtocolFixture:
    """Local protocol-only test callback; not DeepSeek and never used in production."""
    def __init__(self):self.requests=[];self.bad=False
    def __call__(self,system,data,limit):
        self.requests.append(data)
        if self.bad: return {},{}
        if 'actor' in data:return RuleAgent()(data),{}
        return {'actors':{k:RuleAgent()(v['private_view']) for k,v in data.items()}},{}

class Tests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.path=Path(self.temp.name)/'world.db'
        self.fixture=ProtocolFixture()
        self.w=LiteWorld(self.path,model_client=self.fixture)
        self.w.initialize(genesis.build('都市世界',genre='urban'),True)
    def tearDown(self):self.w.close();self.temp.cleanup()
    def test_one_batch_call(self):
        info=self.w.step()
        self.assertEqual(len(self.fixture.requests),1)
        self.assertEqual(set(self.fixture.requests[0]),{'a','b','c'})
        self.assertEqual(set(info['routes'].values()),{'ultra'})
        self.assertEqual(len(info['results']),3)
        self.assertTrue(civilization.conservation(self.w.kernel.verify()['civilization'])['ok'])
    def test_multi_isolated_and_concurrency(self):
        self.w.set_mode('multi')
        self.w.kernel.schedule(0,'c','ONLY_C_SEES_SECRET')
        self.w.step()
        self.assertEqual(len(self.fixture.requests),1)
        self.assertEqual(self.fixture.requests[0]['actor'],'c')
        self.assertIn('ONLY_C_SEES_SECRET',str(self.fixture.requests[0]))
        self.w.step()
        for p in self.fixture.requests:
            if p['actor']!='c':self.assertNotIn('ONLY_C_SEES_SECRET',str(p))
        self.assertNotIn('ONLY_C_SEES_SECRET',str(self.w.view('a')))
    def test_multi_nonplayer_and_mode_switch(self):
        self.w.set_mode('multi')
        info=self.w.step('a',{'kind':'wait'})
        self.assertEqual(info['routes']['a'],'player')
        self.assertTrue({'b','c'}<=set(info['routes']))
        self.assertTrue(all(p['actor']!='a' for p in self.fixture.requests))
        old=self.w.kernel.records()
        self.w.set_mode('ultra')
        self.w.close();self.w=LiteWorld(self.path,self.fixture)
        self.assertEqual(self.w.mode,'ultra')
        self.assertEqual(self.w.kernel.records(),old)
        self.w.step('a',{'kind':'wait'})
        self.assertGreater(self.w.kernel.state()['time'],old[-1]['time'])
    def test_actual_parallelism(self):
        self.w.set_mode('multi')
        barrier=threading.Barrier(3,timeout=3)
        def fixture(system,data,max_tokens):
            self.assertIsInstance(data['actor'],str)
            barrier.wait()
            return RuleAgent()(data),{}
        self.w.client=fixture
        self.assertEqual(len(self.w.step()['calls']),3)
    def test_player_contract(self):
        self.w.offline=True
        self.w.kernel.schedule(0,'c','NEVER_SHOW_PLAYER')
        rev=len(self.w.kernel.records())
        response=self.w.player_turn('a',{'kind':'wait'},rev)
        self.assertNotIn('NEVER_SHOW_PLAYER',str(response))
        self.assertTrue(all(x['actor']=='a' for x in response['own_results']))
        with self.assertRaises(ValueError):self.w.player_turn('a',{'kind':'wait'},rev)
    def test_failure_atomic(self):
        before=self.w.kernel.records();self.fixture.bad=True
        with self.assertRaises(ValueError):self.w.step()
        self.assertEqual(self.w.kernel.records(),before)
    def test_copy_existing_hash_history(self):
        self.w.step(); dest=LiteWorld(Path(self.temp.name)/'dest.db',offline=True)
        try:
            dest.import_save(self.path);self.assertEqual(self.w.kernel.records(),dest.kernel.records())
            dest.step();dest.kernel.verify()
            self.assertEqual(len(self.w.kernel.records())+1,len(dest.kernel.records()))
        finally:dest.close()
    def test_many_independent_background_batches(self):
        self.w.offline=True
        for _ in range(28): self.w.step('a',{'kind':'wait'})
        state=self.w.kernel.verify()
        self.assertGreater(state['time'],1000)
        for id in ('b','c'):
            self.assertGreater(len(state['history'][id]),3)
            self.assertTrue(any(r['action']['kind']!='wait' for r in state['history'][id]))
        self.assertEqual(self.fixture.requests,[])
    def test_invalid_model_belief_discarded_and_action_commits(self):
        self.w.kernel.schedule(0,'c','secret')
        before=self.w.kernel.records()
        def fake(system,data,max_tokens):
            d={a:RuleAgent()(packet['private_view']) for a,packet in data.items()}
            d['c']['beliefs']=[{'claim':'unverified','confidence':.9,'evidence':['not-an-observation']}]
            return {'actors':d},{}
        self.w.client=fake
        result=self.w.step()
        self.assertEqual(result['decision_issues']['discarded_beliefs'],1)
        self.assertEqual(len(self.w.kernel.records()),len(before)+1)
        self.assertNotIn('unverified',self.w.kernel.state()['beliefs']['c'])
    def test_offline_narration_actor_scope(self):
        self.w.offline=True
        self.w.kernel.schedule(0,'c','private-phrase')
        self.w.step()
        self.assertNotIn('private-phrase',str(self.w.story('a')))
        self.assertIn('private-phrase',str(self.w.story('c')))
if __name__=='__main__':unittest.main()
