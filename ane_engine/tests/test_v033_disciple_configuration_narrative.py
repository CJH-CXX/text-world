"""V5 actual owner-confirmed migration. Requires merged rule_config backend."""
import importlib.util,tempfile,unittest,json,os
from pathlib import Path
from ane_engine import Studio,Settings
from ane_engine.longform import render_episode
from ane_engine.disciple_facts import include_discipleship
from domain_disciples import execute
from domain_ledger import apply,view,DomainError

class DiscipleConfigurationNarrativeTests(unittest.TestCase):
 def setUp(self):
  if os.environ.get('TW_TEST_PACKAGE_ROOT'):
   # Import only the repository's synthetic fixture helper from its exact source
   # path; all runtime modules remain from the extracted APK game.zip.
   f=Path(__file__).resolve().parents[2]/'rule_config/tests/test_v033_discipleship_upgrade.py'
   spec=importlib.util.spec_from_file_location('tw_v033_synthetic_fixture',f)
   fixture=importlib.util.module_from_spec(spec);spec.loader.exec_module(fixture);Tests=fixture.Tests
  else:
   if importlib.util.find_spec('rule_config.tests.test_v033_discipleship_upgrade') is None:self.skipTest('requires actual V033 rule-configuration merge')
   from rule_config.tests.test_v033_discipleship_upgrade import Tests
  self.backend=Tests();self.addCleanup(self.backend.doCleanups)
  tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
  self.reader=Studio(Path(tmp.name)/'read.sqlite');self.addCleanup(self.reader.close)
  self.st=Settings(perspective='第三人称限知',psychology='关闭')
 def forbidden(self,*args,**kwargs):self.fail('Administrative configuration must not generate a new story or model request')
 def upgrade(self,v):
  w,root,agent,target,other=self.backend.world(v);self.backend.join(w,target)
  k=w.kernel;before=k.revision();old=k.verify()['domain'];raw=k.records()
  draft=self.backend.draft(v)
  draft['author_note']='V033_SYNTHETIC_PRIVATE_AUTHOR_CANARY'
  rec,p=self.backend.apply_conf(w,draft,'upgrade')
  after=k.revision();new=k.verify()['domain']
  self.assertEqual(rec['operation'],'enable_discipleship');self.assertEqual(rec['changes'],[])
  self.assertEqual(new['schema'],'TW-domain-5');self.assertFalse(new['disciple_offers']);self.assertFalse(new['disciple_bindings'])
  self.assertEqual(old['balances'],new['balances']);self.assertEqual(old['inventory'],new['inventory'])
  self.assertEqual(k.records()[:-1],raw)
  r=render_episode(self.reader,k,'cfgworld','reader','a',after=before,through=after,provider=self.forbidden,settings=self.st,force=True)
  self.assertEqual(r['provider_calls'],0,r);self.assertEqual(r['renderer'],'verified_configuration_notice')
  self.assertIn('已确认开启收徒许可',r['text']);self.assertIn('尚未提出实际收徒邀请或登记师徒关系',r['text'])
  self.assertNotIn('V033_SYNTHETIC_PRIVATE_AUTHOR_CANARY',str(r))
  self.assertEqual([n['status'] for n in r['settlement_notices']],['configured']);self.assertFalse(r['settlement_notices'][0]['reward'])
  for actor in (target,other):
   foreign=self.reader.render(k,'cfgworld','reader',actor,after=before,through=after,settings=self.st)
   self.assertNotIn('开启收徒许可',foreign['text'])
  return w,k,target,other,after
 def test_each_actual_old_schema_permission_is_only_config(self):
  for v in (1,2,3,4):
   with self.subTest(v=v):self.upgrade(v)
 def test_after_permission_real_reward_rule_then_actual_consent_separate_settlement(self):
  w,k,target,other,before=self.upgrade(1)
  draft={'kind':'disciple_accepted','id':'reward-narrative','title':'配置候选不可泄露','author_note':'V033_SYNTHETIC_PRIVATE_REWARD_NOTE','fields':{'target':target,'group':'school','rewards':[{'asset':'inventory:gem','quantity':1}]},'funding':[{'asset':'inventory:gem','quantity':2,'source':'owner'}]}
  old=view(k,'a')['inventory']['gem']['amount']
  self.backend.apply_conf(w,draft,'reward-config');config=k.revision()
  r=render_episode(self.reader,k,'cfgworld','reader','a',after=before,through=config,provider=self.forbidden,force=True,settings=self.st)
  self.assertEqual(r['provider_calls'],0);self.assertIn('规则尚未触发',r['text'])
  self.assertNotIn('V033_SYNTHETIC_PRIVATE_REWARD_NOTE',str(r));self.assertEqual(view(k,'a')['inventory']['gem']['amount'],old-2)
  invite=execute(k,'a','actual-invite',config,'invite',target=target);pending=k.revision()
  q=render_episode(self.reader,k,'cfgworld','reader','a',after=config,through=pending,provider=None,settings=self.st)
  self.assertEqual([n['status'] for n in q['settlement_notices']],['pending']);self.assertFalse(view(k,'a')['disciple_bindings'])
  for _ in range(5):
   w.step('a',{'kind':'wait'})
   if k.verify()['domain']['disciple_offers'][invite['offer']]['status']=='accepted':break
  accepted=k.revision();self.assertEqual(k.verify()['domain']['disciple_offers'][invite['offer']]['status'],'accepted')
  x=render_episode(self.reader,k,'cfgworld','reader','a',after=pending,through=accepted,provider=None,settings=self.st)
  self.assertEqual([n['status'] for n in x['settlement_notices']],['accepted']);self.assertFalse(x['settlement_notices'][0]['reward'])
  self.assertEqual(view(k,'a')['inventory']['gem']['amount'],old-2)
  apply(k,'a','actual-reward',accepted,'reward-narrative',{'seq':accepted,'id':invite['offer']});end=k.revision()
  q=render_episode(self.reader,k,'cfgworld','reader','a',after=accepted,through=end,provider=None,settings=self.st)
  self.assertEqual(view(k,'a')['inventory']['gem']['amount'],old-1)
  self.assertEqual([n['status'] for n in q['settlement_notices']],['rewarded']);self.assertTrue(q['settlement_notices'][0]['reward'])
  self.assertNotIn('配置候选不可泄露',q['text']);self.assertNotIn('V033_SYNTHETIC_PRIVATE_REWARD_NOTE',str(q))
if __name__=='__main__':unittest.main()
