"""True offline V030 mobile import and atomic independent dynamic actor arrival."""
import copy,hashlib,json,os,sys,tempfile,unittest,uuid
from pathlib import Path
from contextlib import closing
BASE=Path(__file__).resolve().parents[1]
sys.path[:0]=[os.environ['TW_TEST_PACKAGE_ROOT']] if 'TW_TEST_PACKAGE_ROOT' in os.environ else [str(BASE/'assets'),str(BASE.parent),str(BASE.parent/'lite_engine')]
import mobile
from performance import FastWorld
from engine.civilization import conservation
from unittest.mock import patch
from portable_engine import portable

def source(stock=3):
 raw=json.loads((BASE.parent/'portable_engine/examples/synthetic_domain_config_world.json').read_text())
 initial=portable.normalize(portable.parse(json.dumps(raw,ensure_ascii=False)));place=initial['player']['location_id']
 profile={'name':'合成来客','occupation':'独立旅者','aspirations':['寻找长期生计'],'personality':{'trust':.4,'cooperation':.6},'values':['自行决定'],'fears':[],'curiosity':.7,'prudence':.6,'preferences':{'purpose':.7,'security':.6}}
 raw['domain_config']={'schema':'TW-domain-3','reserves':{'balances:contribution':{'label':'合成积分回收库','amount':0}},'m9_reserves':{place:{'food':stock,'water':stock}},
      'rules':[{'id':'summon1','title':'邀来独立旅者','source':'合成确认召唤条款','once':True,'trigger':{'kind':'summon','profile':profile,'place':place,'initial_inventory':{'food':1,'water':1}},'conditions':[],
      'effects':[{'target':'balances','key':'contribution','amount':-3,'cap':None},{'target':'reserves','key':'balances:contribution','amount':3,'cap':None}]}]}
 return raw

class MobileSpawn(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name);self.addCleanup(mobile.WORLD_POOL.close)
 def q(self,op,**kw):return mobile.handle({'op':op,'root':str(self.root),**kw})
 def import_raw(self,raw,kind='external_json'):
  text=raw if isinstance(raw,str) else json.dumps(raw,ensure_ascii=False)
  p=self.q('portable_preview',kind=kind,content=text,source_digest=hashlib.sha256(text.encode()).hexdigest())
  self.assertTrue(p['can_confirm'],p)
  return self.q('portable_confirm',token=p['token'],source_digest=p['source_digest'],mode='ultra',confirmed=True)['id']
 def records(self,i):
  with closing(FastWorld(self.root/(i+'.sqlite'),offline=True)) as w:return w.kernel.records()
 def test_summon_real_mobile_receipt_and_new_card(self):
  with patch.object(mobile.DeepSeek,'__call__',side_effect=AssertionError('Paid API must not run')):
   i=self.import_raw(source());r=self.q('read',id=i);rev=r['revision'];rule=r['domain']['rules'][0]
   self.assertTrue(rule['available']);self.assertEqual(rule['arrival_preview']['status'],'not_executed')
   self.assertNotIn('actor_id',rule['arrival_preview']);self.assertFalse(any(p['name']=='合成来客' for p in r['people']))
   before=self.records(i);req=uuid.uuid4().hex
   with self.assertRaises(ValueError):self.q('domain_apply',id=i,revision=rev,rule='summon1',request=req)
   self.assertEqual(self.records(i),before)
   real=self.q('domain_apply',id=i,revision=rev,rule='summon1',request=req,confirmed=True,evidence=None)
   self.assertTrue(real['domain_committed']);receipt=real['domain_receipt'];aid=receipt['spawned']['actor_id'];self.assertRegex(aid,r'^spawn_[0-9a-f]{20}$')
   self.assertEqual(real['domain']['balances']['contribution']['amount'],7)
   self.assertIn({'id':aid,'name':'合成来客'},real['people'])
   ref=real['actor_card_refs'][aid];card=next(c for c in real['display_cards']['cards'] if c['ref']==ref)
   self.assertEqual((card['kind'],card['title']),('character','合成来客'))
   self.assertFalse(any(x['key']=='cash' or x['key']=='inventory' for x in card['rows']))
   with closing(FastWorld(self.root/(i+'.sqlite'),offline=True)) as w:
    st=w.kernel.verify();self.assertIn(aid,st['actors']);self.assertFalse(any(aid in g['members'] for g in st['civilization']['groups'].values()))
    self.assertTrue(conservation(st['civilization'])['ok']);self.assertEqual(w.view(aid)['civilization']['inventory'],{'food':1,'water':1})
   first=self.records(i)
   duplicate=self.q('domain_apply',id=i,revision=rev,rule='summon1',request=req,confirmed=True,evidence=None)
   self.assertFalse(duplicate['domain_committed']);self.assertEqual(duplicate['domain_receipt'],receipt);self.assertEqual(self.records(i),first)
   portable_export=self.q('portable_export',id=i);self.assertTrue(portable_export['portable_replay'])
   portable_clone=self.import_raw(portable_export['content']);self.assertEqual(self.records(portable_clone),first)
   for _ in range(3):
    current=self.q('read',id=i)
    self.q('act',id=i,revision=current['revision'],intent='等待')
   with closing(FastWorld(self.root/(i+'.sqlite'),offline=True)) as w:self.assertTrue(w.kernel.verify()['history'][aid])
   backed=self.q('backup_export',id=i);other=self.import_raw(backed['content'],'native_backup')
   self.assertNotEqual(i,other);self.assertEqual(self.records(i),self.records(other));self.assertEqual(self.q('usage')['calls'],0)
 def test_rule_preview_has_no_commit_or_world_mutation(self):
  raw=json.loads((BASE.parent/'portable_engine/examples/synthetic_domain_config_world.json').read_text());raw.pop('domain_config')
  raw['inventory']['items'][0]['quantity']=3
  i=self.import_raw(raw);r=self.q('read',id=i);rev=r['revision'];old=self.records(i)
  inspect=self.q('rule_config_inspect',id=i,revision=rev,online=True,key='NOT A KEY')
  self.assertFalse(inspect['can_commit']);self.assertTrue(inspect['assets'])
  draft={'author_note':'合成作者待确认设定','title':'手册兑换','kind':'exchange','fields':{'costs':[{'asset':'balances:contribution','quantity':2}],'rewards':[{'asset':'inventory:guide','quantity':1}]},'funding':[{'asset':'inventory:guide','quantity':2,'source':'owner'}]}
  preview=self.q('rule_config_preview',id=i,revision=rev,draft=draft,online=True,key='NOT A KEY')
  self.assertTrue(preview['ready_for_confirmation'],preview);self.assertTrue(preview['can_commit']);self.assertRegex(preview['token'],r'^[0-9a-f]{32}$')
  with self.assertRaises(ValueError):self.q('rule_config_confirm',id=i,revision=rev,confirmed=True)
  self.assertEqual(self.records(i),old);self.assertEqual(self.q('usage')['calls'],0)
if __name__=='__main__':unittest.main(verbosity=2)
