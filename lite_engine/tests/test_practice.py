"""Real versioned M9 practice: no DeepSeek/API; explicit timed ledger."""
import unittest,tempfile
from pathlib import Path
from performance import FastWorld
from genesis_system import propose,initialize
from engine import civilization, narrative
from engine.runtime import RuleAgent
from auto_advance import advance,practice_preview
from intent import action_catalogue
from card_protocol import build_card_catalogue
from scene_choices import build_choices

TOPIC='herbal_knowledge'
def choices(p):
    return {x['action']['kind'] for x in action_catalogue(p)}
class TestPractice(unittest.TestCase):
    def world(self,*,legacy=False,herbs=3,knowledge=180,body=None,mode='ultra',client=None,offline=True):
        m=propose('凡人修仙，学习药草技艺',{'family':'东方仙侠','subgenre':'凡人修仙','seed':4,'system':False})
        sc=m['scenario'];c=sc['civilization']
        # Separate actual NPCs to verify growth originates only from practice;
        # normal worlds can also learn from independent NPCs by teaching.
        sc['world_state']['positions']['b']='market'
        c['inventories']['a']['herbs']=herbs;c['knowledge']['a'][TOPIC]=knowledge
        if body:sc['actors']['a']['initial_drives'].update(body)
        if legacy:c.pop('progression',None)
        td=tempfile.TemporaryDirectory();self.addCleanup(td.cleanup);path=Path(td.name)/'world.db'
        w=FastWorld(path,mode=mode,model_client=client,offline=offline);self.addCleanup(w.close);initialize(w,m,confirmed=True)
        return w,path
    def test_start_does_not_claim_growth_then_real_stage_unlocks(self):
        w,_=self.world()
        p=w.view('a');self.assertEqual(p['civilization']['knowledge'][TOPIC]['understanding'],180)
        self.assertNotIn('civ_work',choices(p));self.assertNotIn('civ_produce',choices(p))
        preview=practice_preview(p,TOPIC);self.assertEqual(preview['max_sessions'],2);self.assertEqual(preview['max_materials'],{'herbs':2})
        r=w.step('a',{'kind':'civ_practice','topic':TOPIC})
        p=w.view('a');self.assertEqual(p['civilization']['inventory']['herbs'],2)
        self.assertEqual(p['civilization']['knowledge'][TOPIC]['understanding'],180)
        self.assertEqual(p['civilization']['practice_session']['until']-r['time'],60)
        self.assertEqual(choices(p),{'wait','civ_practice_cancel'})
        r=advance(w,'a',{'kind':'wait'},r['through'])
        self.assertEqual(r['practice_completed'],1)
        p=w.view('a');self.assertEqual(p['civilization']['knowledge'][TOPIC]['understanding'],290)
        r=advance(w,'a',{'kind':'civ_practice','topic':TOPIC},r['through'],until_stage=True)
        self.assertEqual(r['stop_reason'],'target_reached')
        p=w.view('a');self.assertEqual(p['civilization']['knowledge'][TOPIC]['understanding'],400)
        self.assertEqual(p['civilization']['inventory']['herbs'],1)
        self.assertIn('civ_work',choices(p));self.assertIn('civ_produce',choices(p))
        self.assertEqual([s['kind'] for s in p['civilization']['knowledge'][TOPIC]['sources']],['initial','practice','practice'])
        self.assertTrue(civilization.conservation(w.kernel.verify()['civilization'])['ok'])
        fact=w.story('a',after=1)['text'];self.assertIn('180 → 290',fact);self.assertIn('290 → 400',fact)
        cat=build_card_catalogue(p,w.kernel.revision())
        rows=[row for x in cat['cards'] if x['kind']=='skill' for row in x['rows']]
        self.assertTrue(any(x['key']=='duration' and x['value']==60 for x in rows))
        self.assertTrue(any('修习' in x['label'] for x in rows))
        self.assertTrue(any(x['action']['kind']=='civ_practice' for x in build_choices(p,w.kernel.revision())['primary']+build_choices(p,w.kernel.revision())['more']))
    def test_stage_macro_and_material_bottleneck(self):
        w,_=self.world(herbs=1)
        r=advance(w,'a',{'kind':'civ_practice','topic':TOPIC},w.kernel.revision(),until_stage=True)
        self.assertEqual(r['stop_reason'],'resource_limit')
        self.assertEqual(r['practice_completed'],1)
        self.assertEqual(w.view('a')['civilization']['knowledge'][TOPIC]['understanding'],290)
        self.assertEqual(w.view('a')['civilization']['inventory']['herbs'],0)
        self.assertNotIn('civ_practice',choices(w.view('a')))
    def test_old_root_and_history_not_reinterpreted(self):
        w,path=self.world(legacy=True);p=w.view('a');self.assertNotIn('practice_version',p['civilization'])
        before=w.kernel.records()
        with self.assertRaises(ValueError):advance(w,'a',{'kind':'civ_practice','topic':TOPIC},w.kernel.revision())
        self.assertEqual(before,w.kernel.records());w.step('a',{'kind':'wait'})
        self.assertNotIn('progression',w.kernel.verify()['civilization'])
        frozen=w.kernel.records();w.close();other=FastWorld(path,offline=True);self.addCleanup(other.close)
        self.assertEqual(other.kernel.records(),frozen);self.assertNotIn('practice_version',other.view('a')['civilization'])
    def test_resume_after_cancellation_without_duplicate_material(self):
        w,path=self.world();before=w.kernel.revision()
        cancelling=[False]
        r=advance(w,'a',{'kind':'civ_practice','topic':TOPIC},before,on_commit=lambda _:cancelling.__setitem__(0,True),cancel=lambda:cancelling[0])
        self.assertEqual(r['stop_reason'],'cancelled');self.assertEqual(r['batches'],1)
        w.close();other=FastWorld(path,offline=True);self.addCleanup(other.close)
        self.assertEqual(other.view('a')['civilization']['inventory']['herbs'],2)
        r=advance(other,'a',{'kind':'wait'},r['through'])
        self.assertEqual(r['practice_completed'],1)
        self.assertEqual(other.view('a')['civilization']['inventory']['herbs'],2)
        self.assertEqual(other.view('a')['civilization']['knowledge'][TOPIC]['understanding'],290)
    def test_needs_can_block_at_completion_and_sources_not_faked(self):
        w,_=self.world(body={'thirst':.735})
        # initial natural 120 minutes increases thirst to .7905; 60-minute
        # practice completes before .82. Use precisely the threshold edge.
        w.close()
        w,_=self.world(body={'thirst':.75})
        r=advance(w,'a',{'kind':'civ_practice','topic':TOPIC},w.kernel.revision(),until_stage=True)
        self.assertEqual(r['stop_reason'],'practice_bottleneck')
        p=w.view('a');self.assertEqual(p['civilization']['knowledge'][TOPIC]['understanding'],180)
        self.assertEqual(p['civilization']['inventory']['herbs'],2)
        self.assertEqual(p['civilization']['practice_records'][TOPIC]['status'],'blocked')
        self.assertEqual([x['kind'] for x in p['civilization']['knowledge'][TOPIC]['sources']],['initial'])
    def test_nonplayer_practice_private_and_no_provider_during_active(self):
        w,_=self.world()
        # Without player actions an independently awake NPC with known skills
        # can choose practice from private view. Simulate explicit NPC's own
        # authorized choice in actual engine; no private NPC facts leak.
        # b is remote, so course unavailable; move b to outer court.
        w.step('b',{'kind':'move','destination':'outer_court'})
        for _ in range(3): 
            if w.view('b')['world']['place']=='outer_court':break
            w.step('b',{'kind':'wait'})
        self.assertEqual(w.view('b')['world']['place'],'outer_court')
        p=w.view('b');self.assertIn('civ_practice',choices(p))
        w.step('b',{'kind':'civ_practice','topic':TOPIC})
        self.assertIsNotNone(w.view('b')['civilization']['practice_session'])
        self.assertIsNone(w.view('a')['civilization']['practice_session'])
        self.assertEqual(RuleAgent()(w.view('b'))['action'],{'kind':'wait'})
        w.step('b',{'kind':'wait'})
        self.assertEqual(w.view('b')['civilization']['knowledge'][TOPIC]['understanding'],960)
        self.assertNotIn('850 → 960',w.story('a',after=1)['text'])
        self.assertTrue(civilization.conservation(w.kernel.verify()['civilization'])['ok'])
if __name__=='__main__':unittest.main()
