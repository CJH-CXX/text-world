"""Actual paid stage with independently settled teaching, synthetic provider only."""
import tempfile,unittest
from pathlib import Path
from auto_advance import advance
from performance import FastWorld
from genesis_system import propose,initialize
from engine.civilization import conservation

class PracticeTeaching(unittest.TestCase):
    def make(self,d,other_kind=None):
        m=propose('练习测试',{'family':'东方仙侠','subgenre':'凡人修仙','seed':19,'system':False})
        sc=m['scenario'];c=sc['civilization']
        self.topic=next(iter(c['progression']['courses']))
        self.res=next(iter(c['progression']['courses'][self.topic]['input']))
        c['knowledge']['a'][self.topic]=180;c['knowledge']['b'][self.topic]=300
        c['inventories']['a'][self.res]=4
        c['cash']['b']=100
        # b is in the same real location as the player, c away.
        sc['world_state']['positions']['b']=sc['world_state']['positions']['a']
        issued=[]
        def provider(_i,p,_n):
            replies={}
            for aid,view in p.items():
                action={'kind':'wait'}
                if aid=='b' and not issued:
                    action={'kind':'civ_teach','target':'a','topic':self.topic}
                    if other_kind=='loan':action={'kind':'civ_loan_offer','target':'a','amount':1,'repayment':1}
                    issued.append(action)
                replies[aid]={'action':action,'beliefs':[]}
            return {'actors':replies},{}
        w=FastWorld(Path(d)/'practice.sqlite',model_client=provider,offline=False);self.addCleanup(w.close)
        initialize(w,m,confirmed=True)
        return w
    def test_same_course_teaching_completes_paid_session(self):
        with tempfile.TemporaryDirectory() as d:
            w=self.make(d);before=w.kernel.revision()
            r=advance(w,'a',{'kind':'civ_practice','topic':self.topic},before,repeat=1,max_model_batches=12)
            self.assertIn(r['stop_reason'],('target_reached','completed'))
            self.assertEqual(r['practice_completed'],1)
            self.assertEqual(w.view('a')['civilization']['inventory'][self.res],3)
            self.assertFalse(w.view('a')['civilization']['practice_session'])
            self.assertTrue(any(x['action']['kind']=='civ_teach' and x['status']=='accepted' for x in w.kernel.state()['history']['b']))
            self.assertTrue(conservation(w.kernel.verify()['civilization'])['ok'])
    def test_loan_offer_still_requires_new_decision(self):
        with tempfile.TemporaryDirectory() as d:
            w=self.make(d,'loan')
            r=advance(w,'a',{'kind':'civ_practice','topic':self.topic},w.kernel.revision(),max_model_batches=12)
            self.assertEqual(r['stop_reason'],'new_event')
            self.assertEqual(r['practice_completed'],0)
            self.assertEqual(w.view('a')['civilization']['inventory'][self.res],3)
            self.assertTrue(w.view('a')['civilization']['practice_session'])
if __name__=='__main__':unittest.main()
