"""Real SQLite/M9 settlements for new system cards and unchanged legacy saves.
NPC fixture responses are explicit isolated test decisions, never a production recruitment override.
"""
import json,unittest,copy,tempfile,sys
from pathlib import Path
HERE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(HERE/'lite_engine'),str(HERE)]
from lite import LiteWorld
from genesis_system import *
from genesis_system.system_quests import MERIT
from engine.civilization import conservation
from test_structured import fixture,Provider

class SystemQuestTests(unittest.TestCase):
    def setUp(self):
        self.w=LiteWorld(':memory:',offline=True);self.addCleanup(self.w.close)
    def prep(self,sect=True,enabled=True,identity='宗主'):
        q={'family':'东方仙侠','subgenre':'宗门收徒','system':enabled,'character':{'name':'沈青','identity':identity}} if sect else {
             'family':'都市日常','subgenre':'职场人生','system':enabled,'character':{'name':'沈青','identity':'普通市民'}}
        m=propose('初来当地，生活尚需安排。',q)
        initialize(self.w,m,confirmed=True);return m
    def rev(self):return len(self.w.kernel.records())
    def claim(self,item,request=None,rev=None):
        return system_command(self.w,'a',request or 'claim-'+item,self.rev() if rev is None else rev,'claim',item)
    def cards(self,after=0):return {x['id']:x for x in system_cards(self.w,'a',after)['cards']}
    def state(self):return self.w.kernel.verify()
    def act(self,actor,action):
        out=self.w.kernel.step(None,autonomous=True,force_actor=actor,
                  batch_decide=lambda packets:[{'action':action if p['actor']==actor else {'kind':'wait'},'beliefs':[]} for p in packets])
        return next(r for r in out if r['actor']==actor)
    def test_sect_is_real_and_opening_not_generic_laborer(self):
        m=self.prep();s=self.state();meta=metadata(self.w)
        self.assertEqual(meta['textworld']['system']['quest_profile'],'sect_founder')
        self.assertEqual(meta['textworld']['system']['quest_group'],'opening_sect')
        self.assertEqual(s['actors']['a']['occupation'],'宗主')
        self.assertEqual(s['world']['places'][s['world']['positions']['a']]['label'],'宗门议事厅')
        self.assertIn('mountain_gate',s['world']['places'])
        g=s['civilization']['groups']['opening_sect']
        self.assertEqual(g['members'],{'a':'founder'});self.assertEqual(g['status'],'proposed')
        self.assertEqual(g['vault'],{})
        self.assertNotIn(MERIT,s['civilization']['inventories']['a'])
        c=self.cards()
        self.assertEqual(c['binding']['status'],'已绑定')
        self.assertEqual(c['starter']['status'],'可领取')
        self.assertEqual(c['sect_supply']['status'],'尚未完成')
        self.assertEqual(c['sect_recruit']['status'],'待解锁')
        self.assertTrue(c['starter']['rewards']['herbs']>=1)
        known=json.dumps(initial_facts_from_runtime(self.w.kernel.records()[0],'a'),ensure_ascii=False)
        self.assertIn('宗门议事厅',known);self.assertIn('初建宗门',known);self.assertIn('尚未领取',known)
        self.assertNotIn('林铁生',known)
    def test_starter_atomic_finite_idempotent_and_receipt_timeline(self):
        self.prep();before=copy.deepcopy(self.state()['civilization'])
        rev=self.rev();r=self.claim('starter','one',rev);after=self.state()['civilization']
        self.assertEqual(r['evidence'],None);self.assertEqual(r['player_delta'],{MERIT:2,'food':2,'water':2,'herbs':2})
        self.assertEqual(self.rev(),rev+1)
        for key,n in r['player_delta'].items():
            self.assertEqual(after['inventories']['a'][key],before['inventories']['a'].get(key,0)+n)
            self.assertEqual(before['reserves']['outer_court'][key]-after['reserves']['outer_court'][key],n)
        self.assertTrue(conservation(after)['ok'])
        self.assertEqual(self.claim('starter','one',rev),r)
        with self.assertRaises(ValueError):self.claim('starter','two')
        with self.assertRaises(ValueError):system_command(self.w,'b','npc',self.rev(),'claim','starter')
        self.assertEqual(self.rev(),rev+1)
        events=system_cards(self.w,'a',rev)['events']
        self.assertTrue(any(e['kind']=='receipt' and e['delta']==r['player_delta'] for e in events))
        self.assertEqual(self.cards()['starter']['status'],'已领取')
    def test_sect_real_three_stages_no_forced_acceptance(self):
        self.prep();self.claim('starter')
        with self.assertRaises(ValueError):self.claim('sect_recruit')
        r=self.act('a',{'kind':'say','targets':['b'],'text':'愿意了解这里的安排吗？'})
        self.assertEqual(r['status'],'accepted')
        self.assertNotIn('b',self.state()['civilization']['groups']['opening_sect']['members'])
        r=self.act('a',{'kind':'civ_deposit','group':'opening_sect','resource':'herbs','amount':1})
        self.assertEqual(r['status'],'accepted')
        self.assertEqual(self.claim('sect_supply')['evidence'],r['id'])
        with self.assertRaises(ValueError):self.claim('sect_recruit')
        # An actual separate actor makes its own valid choice; kernel commits it.
        r=self.act('b',{'kind':'civ_join','group':'opening_sect'})
        self.assertEqual(r['status'],'accepted')
        self.assertEqual(self.claim('sect_recruit')['evidence'],r['id'])
        self.assertEqual(self.state()['civilization']['groups']['opening_sect']['status'],'active')
        with self.assertRaises(ValueError):self.claim('sect_reserve')
        r=self.act('a',{'kind':'civ_deposit','group':'opening_sect','resource':'food','amount':2})
        self.assertEqual(r['status'],'accepted');self.assertEqual(self.claim('sect_reserve')['evidence'],r['id'])
        self.assertEqual(self.cards()['sect_reserve']['status'],'已领取')
        self.assertTrue(conservation(self.state()['civilization'])['ok'])
        self.assertEqual(self.state()['civilization']['inventories']['a'][MERIT],8)
        r=self.act('a',{'kind':'civ_harvest','resource':'water','amount':1})
        self.claim('first_water')
        self.assertEqual(self.state()['civilization']['inventories']['a'][MERIT],12)
        self.assertEqual(self.state()['civilization']['reserves']['outer_court'][MERIT],0)
    def test_finite_starter_if_resources_depleted_no_mint(self):
        # Real time advancement transfers root food reserve into local stock;
        # the starter cannot create missing reserve items afterwards.
        w=LiteWorld(':memory:',offline=True);self.addCleanup(w.close)
        m=propose('都市',{'family':'都市日常','system':True});sy=m['textworld']['system']
        m['scenario']['civilization']['reserves'][sy['station']]={'tw_merit':12,'food':1}
        m['scenario']['civilization']['regeneration'][sy['station']]={'food':{'period':1,'amount':1}}
        initialize(w,m,confirmed=True);w.step()
        cards={k['id']:k for k in system_cards(w,'a')['cards']}
        self.assertEqual(cards['starter']['status'],'储备不足')
        self.assertEqual(cards['starter']['rewards'],{MERIT:2,'food':1})
        with self.assertRaises(ValueError):system_command(w,'a','cannot',len(w.kernel.records()),'claim','starter')
        self.assertEqual(w.kernel.state()['civilization']['inventories']['a'].get(MERIT,0),0)
        self.assertTrue(conservation(w.kernel.verify()['civilization'])['ok'])
    def test_common_disabled_nonfounder_and_legacy(self):
        self.prep(sect=False)
        self.assertEqual(metadata(self.w)['textworld']['system']['quest_profile'],'common')
        self.assertNotIn('sect_supply',self.cards())
        self.claim('starter')
        r=self.act('a',{'kind':'civ_work','job':'shop_help'});self.assertEqual(r['status'],'accepted')
        self.claim('common_work')
        self.act('a',{'kind':'civ_socialize','target':'b'});self.claim('common_contact')
        self.assertEqual(self.state()['civilization']['inventories']['a'][MERIT],8)
        for enabled,identity in [(False,'宗主'),(True,'山下卖花人')]:
            w=LiteWorld(':memory:',offline=True);self.addCleanup(w.close)
            m=propose('山下',{'family':'东方仙侠','subgenre':'宗门收徒','system':enabled,'character':{'identity':identity}})
            initialize(w,m,confirmed=True)
            result=system_cards(w,'a')
            if not enabled:self.assertEqual(result['cards'],[])
            else:self.assertEqual(metadata(w)['textworld']['system']['quest_profile'],'common')
        legacy=LiteWorld(':memory:',offline=True);self.addCleanup(legacy.close)
        m=propose('都市',{'family':'都市日常','system':True})
        sy=m['textworld']['system']
        for key in ('generation','quest_profile','quest_group'):del sy[key]
        initialize(legacy,m,confirmed=True)
        self.assertEqual([k['id'] for k in system_cards(legacy,'a')['cards']],['binding','first_water'])
        with self.assertRaises(ValueError):system_command(legacy,'a','x',1,'claim','starter')
        r=legacy.player_turn('a',{'kind':'civ_harvest','resource':'water','amount':1},1)
        self.assertEqual(system_command(legacy,'a','water',r['revision'],'claim','first_water')['player_delta'],{MERIT:4})
    def test_model_founder_requires_real_group_and_keeps_source(self):
        raw=fixture()
        conf={'family':'东方仙侠','subgenre':'宗门收徒','system':True,'character':{'name':'沈青','identity':'宗主'}}
        source='2101年，白港准备迎接冬季。三年前堤岸受损。仓管员私下发现旧账。'
        with self.assertRaises(ValueError):propose_with_model(source,conf,Provider(raw))
        raw['organizations'][0].update(id='actual_sect',type='religious',place='harbor',founder='a',members={'a':'founder'})
        m=propose_with_model(source,conf,Provider(raw));initialize(self.w,m,confirmed=True)
        self.assertEqual(metadata(self.w)['textworld']['system']['quest_group'],'actual_sect')
        self.assertEqual(self.state()['civilization']['groups']['actual_sect']['founder'],'a')
        self.assertEqual(metadata(self.w)['source']['text'],source)
        self.assertEqual(self.cards()['starter']['status'],'可领取')
if __name__=='__main__':unittest.main()
