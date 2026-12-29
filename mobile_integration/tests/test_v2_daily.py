"""Exercise the new story/survival marker, deterministic replay and old saves."""
from contextlib import closing
from pathlib import Path
import sys, tempfile, unittest
BASE=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(BASE/'assets'),str(BASE.parent),str(BASE.parent/'lite_engine')]
import mobile
from lite import LiteWorld
from performance import FastWorld

class DailyLife(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root=Path(d.name)

    def call(self,op,**kw):
        return mobile.handle(dict(root=str(self.root),op=op,**kw))

    def create(self,rule):
        preview=self.call('preview',config=dict(family='都市日常',subgenre='校园恋爱',system=False,seed=42),
                          source='校园开学。',daily_life=rule)
        return self.call('create',token=preview['token'],mode='ultra')['id']

    def state(self,wid):
        path=self.root/(wid+'.sqlite')
        with closing(LiteWorld(path,offline=True)) as w:actual=w.kernel.state()
        with closing(FastWorld(path,offline=True,pool=mobile.WORLD_POOL)) as w:
            self.assertEqual(w.kernel.state(),actual)
        return actual

    def test_modes_and_legacy_replay(self):
        for rule in ('story-v1','survival-v1',None):
            with self.subTest(rule=rule):
                wid=self.create(rule)
                initial=self.state(wid)
                r=self.call('read',id=wid)
                self.assertEqual(r['survival'],rule=='survival-v1')
                self.assertEqual(any(x['id']=='needs' for x in r['panel']['panels']),rule=='survival-v1')
                for i in range(3):
                    r=self.call('act',id=wid,revision=r['revision'],intent='等待')
                state=self.state(wid)
                self.assertGreater(state['time'],0)
                get=lambda s,k:s['civilization']['people'][k]['drives']['thirst']
                self.assertEqual(get(initial,'a')==get(state,'a'),rule=='story-v1')
                self.assertEqual(initial['cognition']['a']['fatigue']==state['cognition']['a']['fatigue'],rule=='story-v1')
                self.assertTrue(any(get(initial,k)!=get(state,k) for k in state['actors'] if k!='a'))
                exported=self.call('backup_export',id=wid)['content']
                fresh=self.call('backup_import',content=exported)['id']
                self.assertNotEqual(wid,fresh)
                self.assertEqual(self.state(fresh),state)
                self.assertEqual(self.call('read',id=fresh)['panel'],r['panel'])

    def test_unsupported_rule_does_not_create(self):
        with self.assertRaises(ValueError):self.create('typo')
        self.assertEqual(self.call('shelf')['worlds'],[])

if __name__=='__main__':unittest.main()
