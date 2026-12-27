"""Executable against the real M9 Lite kernel, not mock responses."""
import concurrent.futures
import copy
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

HERE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(HERE/'lite_engine'),str(HERE)]
from lite import LiteWorld
from genesis_system import *
from genesis_system.adapter import COMPONENTS,MERIT

class GenesisTests(unittest.TestCase):
    def setUp(self):
        self.dir=tempfile.TemporaryDirectory();self.addCleanup(self.dir.cleanup)
        self.path=str(Path(self.dir.name)/'world.sqlite')
        self.w=LiteWorld(self.path,offline=True);self.addCleanup(self.w.close)
    def prep(self, **sels):
        m=propose('小镇的第一天。',{'family':'东方仙侠','subgenre':'宗门收徒','system':True,**sels})
        initialize(self.w,m,confirmed=True);return m
    def act(self,kind,**action):
        return self.w.player_turn('a',{'kind':kind,**action},len(self.w.kernel.records()))
    def cmd(self,i,op,item,n=1):
        return system_command(self.w,'a',i,len(self.w.kernel.records()),op,item,n)
    def test_family_catalog_and_sublabels(self):
        c=catalogue();self.assertEqual(17,len(c['families']));count=0
        for f,desc in c['families'].items():
            for sub in desc['subgenres']:
                with self.subTest(f=f,sub=sub):
                    m=propose('开局。',{'family':f,'subgenre':sub})
                    self.assertTrue(validate(m)['ok']);self.assertEqual(m['textworld']['subgenre'],sub)
                    w=LiteWorld(':memory:',offline=True)
                    try:
                        initialize(w,m,confirmed=True);w.step()
                        self.assertGreater(len(w.kernel.records()),1)
                    finally:w.close()
                    count+=1
        self.assertGreaterEqual(count,48)
    def test_extensible_family(self):
        c=catalogue(); d=copy.deepcopy(c['families']['自定义']);d['subgenres']=['灯塔值班']
        c['families']['海岛']=d
        m=propose('潮声。',{'family':'海岛'},catalog=c);initialize(self.w,m,confirmed=True)
        self.assertEqual(metadata(self.w)['textworld']['subgenre'],'灯塔值班')
    def test_source_traits_provenance_and_no_silent_magic(self):
        m=self.prep(character={'name':'林岫','age':16,'talents':'千里瞬移','personality':'内向'},rules=['飞剑瞬移'],tags=['恋爱'])
        self.assertEqual(metadata(self.w)['source']['text'],'小镇的第一天。')
        p=self.w.view('a');self.assertEqual(p['profile']['name'],'林岫')
        self.assertNotIn('textworld_genesis',p);self.assertNotIn('talents',self.w.view('b')['profile'])
        self.assertEqual(m['constraints']['hard_rules'][-1]['status'],'pending')
        self.assertEqual(m['constraints']['creative_tendencies'][0]['status'],'preference')
        with self.assertRaises(ValueError):self.act('teleport')
    def test_no_unconfirmed_root(self):
        m=propose('世界');self.assertRaises(ValueError,initialize,self.w,m)
        self.assertEqual(len(self.w.kernel.records()),0)
    def test_rebirth_requires_time_and_does_not_rewrite_old_save(self):
        with self.assertRaises(ValueError):propose('世界',{'entry':'重生'})
        m=propose('开局',{'entry':'重生','rebirth_at':'2006年秋'})
        initialize(self.w,m,confirmed=True);self.assertEqual(metadata(self.w)['time_origin'],'2006年秋')
        with self.assertRaises(ValueError):initialize(self.w,m,confirmed=True)
        self.assertEqual(len(self.w.kernel.records()),1)
    def test_novel_knowledge_scoped(self):
        m=self.prep(entry='穿书',book_memory='仓库的钟今晚会停');self.w.step()
        self.assertIn('仓库的钟今晚会停',json.dumps(self.w.view('a')['observations'],ensure_ascii=False))
        self.assertNotIn('仓库的钟今晚会停',json.dumps(self.w.view('c'),ensure_ascii=False))
        self.assertFalse(any(r.get('action',{}).get('kind')=='ending' for r in self.w.kernel.records()))
    def test_player_not_automatically_promoted(self):
        self.prep(character={'identity':'山下卖花人'})
        groups=self.w.kernel.state()['civilization']['groups']
        self.assertNotEqual(groups['opening_sect']['founder'],'a')
        self.assertNotIn('a',groups['opening_sect']['members'])
    def test_seed_and_defaults(self):
        sel={'seed':7,'entry':'随机穿越','random_profile':True,'character':{'age':30}}
        a=propose('世界',sel);b=propose('世界',sel)
        self.assertEqual(a,b);profile=a['textworld']['character_fields']
        self.assertEqual(profile['age']['origin'],'user');self.assertEqual(profile['name']['origin'],'system_assumption')
    def test_initial_stocks_no_hero_bias(self):
        def stock(d):return propose('场景',{'family':'末世','difficulty':d})['scenario']['civilization']['stocks']
        hard,ordinary=stock('残酷'),stock('普通')
        for p,s in hard.items():
            for k,n in s.items():self.assertEqual(n,ordinary[p][k]//2)
    def test_legacy_replay_and_custom_input_priority(self):
        a=propose('都市',{'family':'都市日常'});a['scenario']['actors']['a']['name']='由用户命名'
        s=json.dumps({'scenario':a['scenario'],'title':'手写原世界'},ensure_ascii=False)
        m=propose(s,{'family':'自定义','difficulty':'残酷'},fmt='json')
        self.assertEqual(a['scenario'],m['scenario']);self.assertEqual(m['title'],'手写原世界')
    def test_system_off_and_privacy(self):
        self.prep(family='都市脑洞',subgenre='穿书反派',system=False)
        p=panels(self.w,'a');self.assertFalse(p['system_enabled']);self.assertFalse(any(x['scope']=='system' for x in p['panels']))
        self.assertTrue(all(x['component'] in COMPONENTS for x in p['panels']))
        self.assertNotIn('affinity',json.dumps(p));self.assertNotIn('trust',json.dumps(p));self.assertNotIn('fears',json.dumps(p))
        with self.assertRaises(ValueError):panels(self.w,'c')
        with self.assertRaises(ValueError):self.cmd('x','buy','ration')
        self.assertNotIn(MERIT,str(self.w.kernel.state()['civilization']))
    def test_finite_exchange_conflict_retry_and_exact_audit(self):
        self.prep();s0=self.w.kernel.verify()['civilization']
        with self.assertRaises(ValueError):self.cmd('x','claim','first_water')
        with self.assertRaises(ValueError):self.cmd('x','buy','water')
        turn=self.act('civ_harvest',resource='water',amount=1);w0=self.w.kernel.verify()['civilization']
        first=self.cmd('q','claim','first_water')
        self.assertEqual(first['evidence'],turn['own_results'][0]['id'])
        self.assertEqual(w0['reserves']['outer_court'][MERIT]-4,self.w.kernel.state()['civilization']['reserves']['outer_court'][MERIT])
        paid=self.cmd('buy','buy','ration',2)
        self.assertEqual(paid['player_delta'],{'tw_merit':-4,'food':2})
        self.assertEqual(self.w.kernel.state()['civilization']['inventories']['a']['food'],w0['inventories']['a']['food']+2)
        self.assertEqual(self.w.kernel.state()['civilization']['reserves']['outer_court']['food'],w0['reserves']['outer_court']['food']-2)
        self.assertEqual(system_command(self.w,'a','buy',1,'buy','ration',2),paid)
        for args in [('q2','claim','first_water',1),('buy','buy','water',1),('q3','buy','ration',-1)]:
            with self.assertRaises(ValueError):self.cmd(*args)
        with self.assertRaises(ValueError):system_command(self.w,'c','new',4,'claim','first_water')
        self.assertEqual(self.w.kernel.verify()['civilization']['initial_total'],s0['initial_total'])
    def test_empty_store_cannot_issue_and_nonplayer_doesnt_count(self):
        m=propose('末世补给',{'family':'末世','system':True});s=m['scenario']['civilization']
        s['reserves']['hub']['food']=0;initialize(self.w,m,confirmed=True)
        self.w.player_turn('b',{'kind':'civ_harvest','resource':'water','amount':1},1)
        if not any(r['action'].get('kind')=='civ_harvest' and r['action'].get('resource')=='water' for r in self.w.kernel.state()['history']['a']):
            with self.assertRaises(ValueError):self.cmd('q','claim','first_water')
        self.act('civ_harvest',resource='water',amount=1);self.cmd('q2','claim','first_water')
        with self.assertRaises(ValueError):self.cmd('buyX','buy','ration')
        self.assertEqual(self.w.kernel.state()['civilization']['inventories']['a'][MERIT],4)
    def test_replay_and_restore(self):
        self.prep();self.act('civ_harvest',resource='water',amount=1);self.cmd('q','claim','first_water')
        w2=LiteWorld(str(Path(self.dir.name)/'import.db'),offline=True);self.addCleanup(w2.close)
        w2.import_save(self.path); self.assertEqual(metadata(self.w),metadata(w2))
        self.assertEqual(panels(self.w,'a'),panels(w2,'a'))
        with self.assertRaises(ValueError):system_command(w2,'a','dup',3,'claim','first_water')
    def test_competing_claims_one_commit(self):
        self.prep();self.act('civ_harvest',resource='water',amount=1)
        def attempt(i):
            w=LiteWorld(self.path,offline=True)
            try:
                try:system_command(w,'a',str(i),2,'claim','first_water');return True
                except ValueError:return False
            finally:w.close()
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(attempt,[1,2])),[False,True])
        self.assertEqual(len(self.w.kernel.records()),3);self.assertEqual(self.w.kernel.state()['civilization']['inventories']['a'][MERIT],4)

if __name__=='__main__':unittest.main()
