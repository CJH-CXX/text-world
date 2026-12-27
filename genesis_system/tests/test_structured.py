"""One injected provider call with synthetic authored JSON, verified against actual M9 Lite."""
import copy
import json
import sys
import unittest
from pathlib import Path

HERE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(HERE/'lite_engine'),str(HERE)]
from lite import LiteWorld
from genesis_system import *
from genesis_system.structured import SCHEMA_HINT
from engine.civilization import conservation

SOURCE='2101年，白港准备迎接冬季。三年前堤岸受损。仓管员私下发现旧账。'

def fixture(theme='未来'):
    names=['任一','叶小春','季禾','宁安','周卫']
    def person(a,i):
        return {'id':a,'name':names[i],'gender':'未指定','age':23+i*4,'identity':['新来者','仓管员','店员','研究者','巡守'][i],
             'appearance':'平时穿便服','background':'独自在港区谋生，熟悉附近道路。','temperament':['谨慎','节俭','直率','细心','急躁'][i],
             'talents':'观察周边','values':['自行作出选择'],'fears':['收入不稳定'],'goals':['寻找适合自己的生活','改善当前工作环境'],
             'traits':{k:.42+i*.05 for k in SCHEMA_HINT['people'][0]['traits']},
             'initial_drives':{k:.22+i*.05 for k in SCHEMA_HINT['people'][0]['initial_drives']},
             'preferences':{k:.35+i*.07 for k in SCHEMA_HINT['people'][0]['preferences']},
             'curiosity':.4,'prudence':.7,'position':['harbor','harbor','road','lab','gate'][i],
             'cash':4+2*i,'inventory':{'food':2,'water':1,'parts':2},'knowledge':{'repair':800} if a=='d' else {}}
    places=[{'id':a,'label':b,'description':'当地常有人工作','stocks':{'food':4,'water':6,'parts':3},
             'reserves':{'food':12,'water':12},'regeneration':{'water':{'amount':1,'period':60}}}
            for a,b in [('harbor','白港'),('road','石桥'),('lab','工作坊'),('gate','城门')]]
    return {'title':theme+'港区','time_origin':'2101年冬','opening':'余下的居民准备冬季物资，各有自己的事务。',
             'world_context':{k:'港区的一项初始条件，待作者确认。' for k in SCHEMA_HINT['world_context']},
             'people':[person(a,i) for i,a in enumerate('abcde')],'places':places,
             'routes':[{'from':a['id'],'to':b['id'],'minutes':20} for a in places for b in places if a!=b],
             'history':[{'id':'h1','time':-200000,'text':'三年前堤岸受损。','known_to':['a','b','c'],'source_quote':'三年前堤岸受损。'},
                        {'id':'h2','time':-2,'text':'仓管员私下发现旧账。','known_to':['b'],'source_quote':'仓管员私下发现旧账。'},
                        {'id':'h3','time':-120,'text':'研究者迁入工作坊。','known_to':['d'],'source_quote':None}],
             'relationships':[{'from':'a','to':'b','trust':.4,'affinity':.3,'evidence':['h1']}],
             'organizations':[{'id':'workers','type':'commercial','place':'lab','founder':'d','members':{'d':'founder','e':'member'},
                                'vault':{'parts':2},'goal':'改善工作环境','rule':'member_withdrawal'}],
             'jobs':[{'id':'carry','place':'harbor','employer':'b','label':'整理仓库','wage':1,'capacity':2,'topic':None}],
             'recipes':[{'id':'bundle','input':{'parts':1},'output':{'repair_bundle':1},'requires':['repair']}],
             'experiments':[{'id':'repair_fine','input':{'parts':1},'requires':['repair'],'threshold':700}],
             'rules':['飞行高度有限（当前无飞行规则）'],
             'conflicts':[{'text':'冬季补给与交通需要协调。','known_to':['a','b'],'history_id':None}]}

class Provider:
    def __init__(self,r):self.r=r;self.calls=[]
    def __call__(self,instruction,payload,limit):
        self.calls.append((instruction,payload,limit));return copy.deepcopy(self.r),{'prompt_tokens':900,'completion_tokens':1600,'total_tokens':2500,'other':'drop'}

class StructuredTests(unittest.TestCase):
    def setUp(self):
        self.w=LiteWorld(':memory:',offline=True);self.addCleanup(self.w.close)
    def propose(self,provider=None,selection=None,source=SOURCE):
        return propose_with_model(source,selection or {'family':'科幻','subgenre':'人工智能'},provider or Provider(fixture()))
    def invalid(self,raw):
        p=Provider(raw)
        with self.assertRaises(ValueError):self.propose(p)
        self.assertEqual(len(p.calls),1);self.assertEqual(self.w.kernel.records(),[])
    def test_variable_worlds_use_same_real_kernel(self):
        for family in ('科幻','东方仙侠','末世'):
            with self.subTest(family=family):
                p=Provider(fixture(family))
                m=self.propose(p,{'family':family,'title':'用户世界','character':{'name':'林岫','age':18},'system':True})
                self.assertEqual(len(p.calls),1);self.assertEqual(m['title'],'用户世界')
                self.assertEqual(m['scenario']['actors']['a']['name'],'林岫');self.assertEqual(len(m['scenario']['actors']),5)
                self.assertEqual(len(m['scenario']['world_state']['places']),4)
                self.assertEqual(m['scenario']['actors']['a']['creation_details']['age']['origin'],'user')
                self.assertEqual(m['opening']['status'],'proposed');self.assertTrue(validate(m)['ok'])
                summary=review_summary(m)
                self.assertEqual(summary['origin'],'model_proposal');self.assertEqual(len(summary['people']),5)
                self.assertEqual(summary['world_context']['politics'],'港区的一项初始条件，待作者确认。')
                self.assertTrue(summary['requires_confirmation']);self.assertEqual(summary['history'][0]['status'],'proposed')
                w=LiteWorld(':memory:',offline=True)
                try:
                    with self.assertRaises(ValueError):initialize(w,m)
                    self.assertEqual(len(w.kernel.records()),0)
                    initialize(w,m,confirmed=True)
                    self.assertTrue(metadata(w)['model_initialization']['status']=='confirmed_by_user')
                    state=w.kernel.verify();self.assertIn('workers',state['civilization']['groups'])
                    self.assertEqual(state['civilization']['cash']['d'],10)
                    for _ in range(5):w.step()
                    self.assertGreater(len(w.kernel.state()['history']['d']),0)
                    self.assertTrue(conservation(w.kernel.verify()['civilization'])['ok'])
                    self.assertTrue(panels(w,'a')['system_enabled'])
                finally:w.close()
    def test_history_is_private_before_and_after_scheduled_events(self):
        m=self.propose();initialize(self.w,m,confirmed=True)
        self.assertNotIn('仓管员私下发现旧账',json.dumps(self.w.view('a'),ensure_ascii=False))
        self.w.step()
        self.assertNotIn('仓管员私下发现旧账',json.dumps(self.w.view('a'),ensure_ascii=False))
        self.assertIn('仓管员私下发现旧账',json.dumps(self.w.view('b')['observations'],ensure_ascii=False))
        self.assertTrue(all(x['status']=='confirmed' for x in metadata(self.w)['historical_archive']))
        self.assertNotIn('source_quote',json.dumps(self.w.view('a'),ensure_ascii=False))
        self.assertTrue(any(r['status']=='pending' and r['code']=='unimplemented' for r in m['constraints']['hard_rules']))
    def test_imported_novel_has_quote_anchoring_and_no_fabricated_history(self):
        d=fixture();d['history'].pop()
        m=self.propose(Provider(d),{'family':'科幻','opening_mode':'existing'})
        initialize(self.w,m,confirmed=True)
        self.assertEqual(len(metadata(self.w)['historical_archive']),2)
        with self.assertRaises(ValueError):
            self.propose(Provider(fixture()),{'family':'科幻','opening_mode':'existing'})
    def test_anchored_user_scenario_never_overwritten(self):
        b=propose('世界');s=json.dumps({'scenario':b['scenario']},ensure_ascii=False)
        p=Provider(fixture())
        with self.assertRaises(ValueError):propose_with_model(s,{},p,fmt='json')
        self.assertEqual(p.calls,[])
    def test_invalid_model_no_fallback(self):
        def boom(*a):raise TimeoutError()
        with self.assertRaises(TimeoutError):self.propose(boom)
        self.assertEqual(self.w.kernel.records(),[])
        for r in [None,{'title':'报告'},'not json',{'people':{}}]:
            self.invalid(r)
    def test_cross_references_numbers_unsupported_fields_and_history(self):
        edits=[lambda r:r['people'][0].update(position='none'),
               lambda r:r['people'][1].update(id='a'),
               lambda r:r['people'][1].update(cash=-10),
               lambda r:r['people'][1].update(knowledge={'secret':True}),
               lambda r:r['people'][1]['traits'].update(trust=2),
               lambda r:r['people'][1].update(ending='强制答应玩家'),
               lambda r:r['places'][0]['stocks'].update(tw_merit=999),
               lambda r:r['history'][0].update(source_quote='原文未写的事'),
               lambda r:r['history'][0].update(time=1),
               lambda r:r['relationships'][0].update(evidence=['h2']),
               lambda r:r['routes'][0].update(minutes=0),
               lambda r:r['organizations'][0].update(founder='a'),
               lambda r:r['recipes'][0]['output'].update(repair_bundle=1000000),
               lambda r:r['recipes'][0].update(input={'ghost':1}),
               lambda r:r['people'].pop(0)]
        for edit in edits:
            r=fixture();edit(r);self.invalid(r)
    def test_sealed_preview_mutation_rejected(self):
        m=self.propose()
        m['scenario']['civilization']['cash']['a']+=100
        self.assertFalse(validate(m)['ok'])
        with self.assertRaises(ValueError):initialize(self.w,m,confirmed=True)
        self.assertEqual(self.w.kernel.records(),[])
    def test_system_and_recipe_transfer_real_resources(self):
        m=self.propose(selection={'family':'科幻','system':True});initialize(self.w,m,confirmed=True)
        rev=len(self.w.kernel.records());turn=self.w.player_turn('a',{'kind':'civ_harvest','resource':'water','amount':1},rev)
        receipt=system_command(self.w,'a','claim',turn['revision'],'claim','first_water')
        receipt=system_command(self.w,'a','buy',receipt['revision'],'buy','ration')
        self.assertEqual(receipt['player_delta'],{'tw_merit':-2,'food':1})
        s=self.w.kernel.state();prior=s['civilization']['inventories']['d'].get('repair_bundle',0)
        self.w.player_turn('d',{'kind':'civ_produce','recipe':'bundle'},receipt['revision'])
        self.assertEqual(self.w.kernel.state()['civilization']['inventories']['d']['repair_bundle'],prior+1)
        self.assertTrue(conservation(self.w.kernel.verify()['civilization'])['ok'])

if __name__=='__main__':unittest.main()
