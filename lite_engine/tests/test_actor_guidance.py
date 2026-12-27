"""Actual decision routes and actor-local prompt behavior, no paid API."""
import unittest, threading
from lite import LiteWorld, _model_packet, RuleAgent, genesis
from performance import FastWorld
class GuidanceTests(unittest.TestCase):
    def test_static_only_and_absent_without_recipient(self):
        p={'actor':'a','world':{'nearby':['a']},'observations':[],'recall':[]}
        self.assertNotIn('dialogue_guidance',_model_packet(p))
        p['world']['nearby'].append('b');p['private_note']='SECRET TEXT NEVER COPIED INTO HINT'
        hint=_model_packet(p)['dialogue_guidance']
        self.assertIn('say',hint);self.assertLessEqual(len(hint),250)
        self.assertNotIn(p['private_note'],hint)
        self.assertNotIn('dialogue_guidance',p)
    def test_fastworld_ultra_and_multi_real_requests(self):
        for mode in ('ultra','multi'):
            requests=[];lock=threading.Lock()
            def fixture(inst,packet,limit):
                with lock:requests.append((inst,packet))
                self.assertIn('dialogue_guidance',inst)
                if 'actor'in packet:return RuleAgent()(packet),{}
                return {'actors':{k:RuleAgent()(v['private_view']) for k,v in packet.items()}},{}
            w=FastWorld(':memory:',model_client=fixture,mode=mode)
            try:
                w.initialize(genesis.build('都市世界',genre='urban'),True)
                w.kernel.schedule(0,'c','PRIVATE_C_SECRET')
                w.step('a',{'kind':'wait'})
                self.assertTrue(requests)
                if mode=='ultra':
                    self.assertEqual(len(requests),1)
                    packets=[x['private_view'] for x in requests[0][1].values()]
                else:packets=[x[1] for x in requests]
                self.assertTrue(all(p['actor']!='a' for p in packets))
                for p in packets:
                    nearby=p.get('world',{}).get('nearby',[])
                    self.assertEqual('dialogue_guidance'in p,any(a!=p['actor'] for a in nearby))
                    if p['actor']!='c':self.assertNotIn('PRIVATE_C_SECRET',str(p))
                    self.assertNotIn('PRIVATE_C_SECRET',p.get('dialogue_guidance',''))
                self.assertNotIn('PRIVATE_C_SECRET',str(w.view('a')))
                w.kernel.verify()
            finally:w.close()
if __name__=='__main__':unittest.main()
