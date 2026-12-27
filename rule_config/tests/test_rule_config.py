"""Synthetic regressions using the real SQLite M9 kernel. No private data/API."""
import copy,json,sys,tempfile,unittest
from pathlib import Path
from contextlib import closing
R=Path(__file__).resolve().parents[2];sys.path[:0]=[str(R),str(R/'lite_engine')]
from portable_engine import parse_portable,initialize_portable
from lite import LiteWorld
import domain_ledger as ledger
from rule_config import inspect_sources,preview_rule,verify_candidate

EX=R/'portable_engine/examples/synthetic_domain_config_world.json'

def author_v1():
    v=json.loads(EX.read_text());v.pop('domain_config');v['inventory']['items'][0]['quantity']=3;v['inventory']['items'][1]['quantity']=2;v['inventory']['items'][2]['quantity']=1
    v['system']['constraints']+=['每次消耗2贡献点，获得1份示例手册。','高级抽奖存在稀有物资，具体权重暂未公布。','修为返还取决于独立人物真实修习。']
    return v

def exchange(**kw):
    d={'author_note':'合成作者待确认设定','title':'手册兑换','kind':'exchange','fields':{'costs':[{'asset':'balances:contribution','quantity':2}],'rewards':[{'asset':'inventory:guide','quantity':1}]},'funding':[{'asset':'inventory:guide','quantity':2,'source':'owner'}]};d.update(kw);return d

def draw():
    return {'author_note':'合成作者明确待确认','title':'有限抽取','kind':'draw','fields':{'costs':[{'asset':'balances:contribution','quantity':1}],
            'prizes':[{'id':'gem','title':'晶石','weight':2,'rewards':[{'asset':'inventory:gem','quantity':1}]},{'id':'rare','title':'矿石','weight':1,'rewards':[{'asset':'inventory:rare','quantity':1}]}]},
            'funding':[{'asset':'inventory:gem','quantity':2,'source':'owner'},{'asset':'inventory:rare','quantity':1,'source':'owner'}]}

class Tests(unittest.TestCase):
 def world(self,raw=None):
    w=LiteWorld(':memory:',offline=True);self.addCleanup(w.close);initialize_portable(w,parse_portable(author_v1() if raw is None else raw),confirmed=True);return w
 def preview(self,w,d,actor='a',rev=None):return preview_rule(w.kernel,actor,len(w.kernel.records()) if rev is None else rev,d)
 def assert_blocked(self,r,code):
    self.assertFalse(r['ready_for_confirmation']);self.assertFalse(r['can_commit']);self.assertFalse(r['committed']);self.assertIsNone(r['candidate']);self.assertIn(code,[x['code'] for x in r['errors']])
 def test_v1_source_exact_and_unresolved(self):
    w=self.world();k=w.kernel;rows=copy.deepcopy(k.records());state=k.verify();r=inspect_sources(k,'a',len(rows))
    self.assertFalse(r['errors']);self.assertEqual(r['domain_schema'],'TW-domain-1');self.assertFalse(r['can_commit'])
    sources=r['sources'];exact=next(x for x in sources if '每次消耗' in x['description']);self.assertEqual([x['quantity'] for x in exact['determinate_fields']],[2,1]);self.assertEqual([x['asset'] for x in exact['determinate_fields']],['balances:contribution','inventory:guide'])
    vague=next(x for x in sources if '稀有' in x['description']);self.assertIn('draw',vague['kind_hints']);self.assertEqual(vague['determinate_fields'],[])
    self.assertTrue(all(not x['auto_enabled'] for x in sources));self.assertEqual(k.records(),rows);self.assertEqual(k.verify(),state)
    no=self.preview(w,{'source_id':vague['id']});self.assertFalse(no['ready_for_confirmation']);self.assertEqual(no['missing_fields'][0]['field'],'kind')
    draft={'source_id':vague['id'],'title':'待确认抽取','kind':'draw'};missing=self.preview(w,draft);self.assertEqual({x['field'] for x in missing['missing_fields']},{'fields.costs','fields.prizes'})
 def test_v1_exchange_candidate_finite_no_migration(self):
    w=self.world();k=w.kernel;before=copy.deepcopy(k.records());s=k.verify();d=exchange();r=self.preview(w,d)
    self.assertTrue(r['ready_for_confirmation'],r);self.assertTrue(r['can_commit']);self.assertFalse(r['committed']);c=r['candidate']
    self.assertEqual(c['base_schema'],'TW-domain-1');self.assertEqual(c['target_schema'],'TW-domain-2');self.assertEqual(c['rule']['trigger'],{'kind':'exchange'});self.assertEqual(c['funding_transfers'][0]['owner_after'],1);self.assertEqual(c['funding_transfers'][0]['reserve_after'],2)
    self.assertEqual(c,verify_candidate(k,'a',len(before),d,c));self.assertEqual(k.records(),before);self.assertEqual(k.verify(),s);self.assertEqual(ledger.seed_at(before[0])['schema'],'TW-domain-1')
    forged=copy.deepcopy(c);forged['funding_transfers'][0]['reserve_after']=500
    with self.assertRaises(ValueError):verify_candidate(k,'a',len(before),d,forged)
 def test_unknown_and_insufficient_sources(self):
    w=self.world();r=self.preview(w,exchange(funding=[]));self.assert_blocked(r,'insufficient_reserve');self.assertEqual(r['missing_fields'][0]['shortfall'],1)
    for funding,code in [([{'asset':'inventory:guide','quantity':4,'source':'owner'}],'insufficient_owner_stock'),([{'asset':'inventory:guide','quantity':2,'source':'external_story'}],'unverified_supply')]:self.assert_blocked(self.preview(w,exchange(funding=funding)),code)
    d=exchange();d['fields']['costs'][0]['asset']='balances:upper_spirit_stones';self.assert_blocked(self.preview(w,d),'unknown_quantity')
    d=exchange();d['fields']['rewards'][0]['asset']='inventory:invented';self.assert_blocked(self.preview(w,d),'unknown_asset')
 def test_gift_reserved_stock_not_free_funding(self):
    raw=author_v1();raw['inventory']['items'][0]['reserved_for_gift']=2
    w=self.world(raw);a=next(x for x in inspect_sources(w.kernel,'a',len(w.kernel.records()))['assets'] if x['id']=='inventory:guide')
    self.assertEqual((a['owned'],a['reserved_quantity'],a['fundable']),(3,2,1))
    self.assert_blocked(self.preview(w,exchange()),'reserved_owner_stock')
    d=exchange(funding=[{'asset':'inventory:guide','quantity':1,'source':'owner'}]);self.assertTrue(self.preview(w,d)['ready_for_confirmation'])
 def test_draw_exact_weights_and_budget(self):
    w=self.world();d=draw();r=self.preview(w,d);self.assertTrue(r['ready_for_confirmation'],r);self.assertEqual([p['weight'] for p in r['candidate']['rule']['trigger']['prizes']],[2,1]);self.assertTrue(r['can_commit']);self.assertFalse(r['committed'])
    d=draw();del d['fields']['prizes'][1]['weight'];self.assert_blocked(self.preview(w,d),'missing_prize_fields')
    d=draw();d['fields']['prizes'][1]['weight']=.5;self.assert_blocked(self.preview(w,d),'invalid_weight')
    d=draw();d['funding'].pop();r=self.preview(w,d);self.assert_blocked(r,'insufficient_reserve');self.assertEqual(r['missing_fields'][0]['prize'],'rare')
 def test_exact_author_dsl_and_conservation(self):
    w=self.world();form=exchange();d0=self.preview(w,form)['candidate']['rule'];dsl={'definition':d0,'funding':form['funding']}
    r=self.preview(w,dsl);self.assertTrue(r['ready_for_confirmation'],r)
    bad=copy.deepcopy(dsl);bad['definition']['effects'].pop();self.assert_blocked(self.preview(w,bad),'dsl_validation')
    missing=copy.deepcopy(dsl);missing['definition']['conditions']=[{'target':'balances','key':'lower_spirit_stones','op':'gte','value':0}];self.assert_blocked(self.preview(w,missing),'unknown_quantity')
    arbitrary=copy.deepcopy(dsl);arbitrary['definition']['effects'][2]={'target':'attributes','key':'realm','amount':999,'cap':1000};self.assert_blocked(self.preview(w,arbitrary),'unsupported_effect')
 def test_v2_registered_replacement_and_historical_lock(self):
    w=self.world(json.loads(EX.read_text()));r=inspect_sources(w.kernel,'a',len(w.kernel.records()));self.assertEqual(r['domain_schema'],'TW-domain-2')
    d=exchange(id='shop',funding=[],operation='replace_unexecuted');preview=self.preview(w,d);self.assertTrue(preview['ready_for_confirmation'],preview)
    self.assert_blocked(self.preview(w,exchange(id='shop',funding=[])),'duplicate_rule')
    ledger.apply(w.kernel,'a','existing-shop',len(w.kernel.records()),'shop');self.assert_blocked(self.preview(w,d),'historic_rule')
 def test_privacy_unknown_units_direct_gift(self):
    w=self.world();k=w.kernel;before=k.records();root=before[0];seed=ledger.seed_at(root);npc=next(e for e in seed['entities'] if seed['entities'][e]['kind']=='character');r=inspect_sources(k,'a',len(before))
    allowed={e['id']:set(e['attributes']) for e in r['entities']}
    for aid,e in seed['entities'].items():
        actual_private={p for p,v in e['attributes'].items() if v['scope']=='private'};self.assertFalse(allowed.get(aid,set())&actual_private)
    d={'author_note':'独立人物修习候选','title':'修习','kind':'training','fields':{'actor':npc,'attribute':'realm','unit_attribute':'unit','unit':'修为点','minutes':30,'gain':1,'cap':100}}
    self.assert_blocked(self.preview(w,d),'unit_unconfirmed');self.assert_blocked(self.preview(w,exchange(),actor=npc),'forbidden')
    self.assertEqual(inspect_sources(k,npc,len(before))['assets'],[]);self.assertEqual(k.records(),before)
 def test_summon_v3_explicit_without_creating_actor(self):
    w=self.world();k=w.kernel;before=k.records();state=k.verify();place=state['world']['positions']['a'];profile={'name':'合成新来者','occupation':'独立旅人','aspirations':['找自己的住处'],'personality':{},'values':['自主选择'],'fears':[],'curiosity':.4,'prudence':.6,'preferences':{}}
    d={'kind':'summon','title':'一次到达','author_note':'合成作者待确认设定','fields':{'place':place,'profile':profile,'initial_inventory':{},'costs':[{'asset':'balances:contribution','quantity':2}]}}
    r=self.preview(w,d);self.assertTrue(r['ready_for_confirmation'],r);self.assertEqual(r['candidate']['target_schema'],'TW-domain-3');self.assertTrue(r['candidate']['rule']['once']);self.assertEqual(k.records(),before);self.assertEqual(k.verify(),state)
    bad=copy.deepcopy(d);bad['fields']['initial_inventory']={'imagined':1};self.assert_blocked(self.preview(w,bad),'insufficient_arrival_supply')
    bad=copy.deepcopy(d);bad['fields']['profile']['loyalty']=1;self.assert_blocked(self.preview(w,bad),'dsl_validation')
    bad=copy.deepcopy(d);del bad['fields']['profile']['aspirations'];r=self.preview(w,bad);self.assertFalse(r['ready_for_confirmation']);self.assertEqual(r['missing_fields'][0]['field'],'fields.profile.aspirations')
 def test_stale_and_source_spoof_rejected(self):
    w=self.world();k=w.kernel;rev=len(k.records());d=exchange();c=self.preview(w,d)['candidate'];w.player_turn('a',{'kind':'wait'},rev)
    self.assert_blocked(self.preview(w,d,rev=rev),'stale_revision')
    with self.assertRaises(ValueError):verify_candidate(k,'a',len(k.records()),d,c)
    self.assert_blocked(self.preview(w,exchange(source_id='made-up')),'unknown_source')
 def test_input_no_unbounded_expression_or_new_claim(self):
    w=self.world();self.assert_blocked(self.preview(w,exchange(script='eval(input())')),'invalid_input');bad=exchange(kind='claim');self.assert_blocked(self.preview(w,bad),'unsupported_kind')
    bad=exchange();bad['fields']['costs'][0]['quantity']=True;self.assert_blocked(self.preview(w,bad),'invalid_quantity')
    bad=exchange();bad['fields']['costs'][0]['quantity']=float('nan');self.assert_blocked(self.preview(w,bad),'invalid_input')

if __name__=='__main__':unittest.main()
