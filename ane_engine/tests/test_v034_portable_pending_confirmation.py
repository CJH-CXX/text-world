"""Regression: imported options are not executed by administrative records.

Real synthetic M9 organization and rule confirmations; exact native and
Portable runtime replay. No private user source, APK, paid model or network.
"""
import json,sys,tempfile,unittest
from pathlib import Path
BASE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(BASE/'lite_engine/tests'))
import test_org_migration_v034 as backend
from portable_engine import portable
from performance import FastKernel,FastWorld
from world_backup import export_world,import_world
from portable_runtime import export_portable,preview,confirm
from rule_config import preview_rule,commit_rule
from domain_ledger import apply
from ane_engine import Studio,Settings
from ane_engine.longform import render_episode,render_opening
from ane_engine.portable_history import portable_continuation,has_player_continuation,administrative_import_only

class PendingConfirmation(unittest.TestCase):
 def setUp(self):
  td=tempfile.TemporaryDirectory();self.addCleanup(td.cleanup);self.s=Studio(Path(td.name)/'reader.sqlite');self.addCleanup(self.s.close);self.st=Settings(perspective='第一人称',psychology='关闭')
 def forbidden(self,*a,**kw):self.fail('Administrative checkpoint must not call a literary provider')
 def assert_pending(self,k,original):
  current=portable_continuation(k,'a')
  self.assertTrue(current['can_continue_import']);self.assertEqual(current['checkpoint'],original['checkpoint'])
  self.assertEqual(current['pending_choices'],original['pending_choices']);self.assertEqual(current['pending_threads'],original['pending_threads']);self.assertEqual(current['known_history'],original['known_history'])
  self.assertFalse(has_player_continuation(k.records(),original['continuation_revision'],k.revision(),'a'))
  return current
 def assert_closed(self,k,original):
  current=portable_continuation(k,'a')
  self.assertFalse(current['can_continue_import']);self.assertEqual(current['pending_choices'],[]);self.assertEqual(current['pending_threads'],[])
  self.assertEqual(current['checkpoint'],original['checkpoint']);self.assertTrue(has_player_continuation(k.records(),original['continuation_revision'],k.revision(),'a'))
 def replay(self,w,root,original,verified,pending):
  raw=export_world(root,backend.ID)['content'];n=import_world(root,raw);kn=FastKernel(root/(n['id']+'.sqlite'));self.addCleanup(kn.db.close)
  ex=export_portable(w);p=preview(root,ex['content'],kind='external_json');n=confirm(root,p['token'],confirmed=True,mode='multi',source_digest=p['source_digest'])
  kp=FastKernel(root/(n['id']+'.sqlite'));self.addCleanup(kp.db.close)
  for k in (kn,kp):
   self.assertEqual(k.verify(),verified);self.assertEqual(k.records(),w.kernel.records())
   (self.assert_pending if pending else self.assert_closed)(k,original)
 def test_admin_registration_policy_do_not_advance_then_real_dialogue_closes(self):
  f=backend.OrganizationMigration();self.addCleanup(f.doCleanups);w,root,ag=f.setup(reward=False);k=w.kernel;base=k.revision()
  original=portable_continuation(k,'a');self.assertTrue(original['pending_choices']);self.assertTrue(original['pending_threads'])
  f.migrate(w);migration=k.revision();self.assert_pending(k,original)
  r=render_opening(self.s,k,'w','reader','a',settings=self.st,provider=self.forbidden)
  self.assertEqual(r['literary_status'],'imported_continuation');self.assertEqual(r['provider_calls'],0);self.assertEqual(r['portable_continuation']['pending_choices'],original['pending_choices'])
  e=render_episode(self.s,k,'w','reader','a',after=base,through=migration,settings=self.st,provider=self.forbidden)
  self.assertEqual(e['literary_reason'],'administrative_org_migration_only');self.assertEqual(e['provider_calls'],0);self.assertEqual(e['settlement_notices'][0]['kind'],'organization_migration')
  draft={'kind':'discipleship_policy','operation':'enable_discipleship','author_note':'原创合成授权','fields':{'group':f.group,'max_pending':3,'max_disciples':4,'qualification':{'kind':'domain_attribute','key':'level_count','minimum':5},'gift_policy':{'max_pending':4,'max_quantity':10}}}
  p=preview_rule(k,'a',migration,draft);self.assertTrue(p['can_commit'],p);commit_rule(k,'a','enable',migration,draft,p['candidate'],confirmed=True);config=k.revision()
  self.assertTrue(administrative_import_only(k.records(),base,config));self.assert_pending(k,original)
  e=render_episode(self.s,k,'w','reader','a',after=migration,through=config,settings=self.st,provider=self.forbidden)
  self.assertEqual(e['provider_calls'],0);self.assertEqual(e['settlement_notices'][0]['kind'],'configuration')
  self.replay(w,root,original,k.verify(),True)
  # Actual independent NPC reply and actual failed player action. Neither
  # has executed the imported player's decision.
  k.schedule(w.view('a')['time'],f.target,'请自行决定是否开口。')
  def decision(p):
   a=p['actor'];act={'kind':'civ_leave','group':'unknown_group'} if a=='a' else {'kind':'say','targets':['a'],'text':'我想先听听你的意见。'} if a==f.target and 'a' in p['world']['nearby'] else {'kind':'wait'}
   return {'action':act,'beliefs':[]}
  k.step(None,autonomous=True,force_actor='a',batch_decide=lambda ps:[decision(p) for p in ps]);rr=k.records()[-1]
  self.assertEqual(rr['kind'],'batch');self.assertTrue(any(x['actor']=='a' and x['status']!='accepted' for x in rr['results']));self.assertTrue(any(x['actor']==f.target and x['status']=='accepted' for x in rr['results']))
  self.assertFalse(administrative_import_only(k.records(),base,k.revision()));self.assert_pending(k,original)
  e=render_episode(self.s,k,'w','reader','a',after=config,through=k.revision(),settings=self.st)
  self.assertIn('我想先听听你的意见。',e['text']);self.assertNotEqual(e['literary_status'],'imported_continuation')
  self.replay(w,root,original,k.verify(),True)
  w.step('a',{'kind':'say','targets':[f.target],'text':'我想听你的意见。'});self.assert_closed(k,original)
  e=render_episode(self.s,k,'w','reader','a',after=config,through=k.revision(),settings=self.st)
  self.assertIn('我想听你的意见。',e['text']);self.replay(w,root,original,k.verify(),False)
  print('V034 actual import: original pending',len(original['pending_choices']),'threads',len(original['pending_threads']),'preserved through admin, failed-player/accepted-NPC batch and both exact replays; accepted player speech archives.')
 def test_separate_v2_domain_transaction_receipt_not_choice_execution(self):
  td=tempfile.TemporaryDirectory();self.addCleanup(td.cleanup);root=Path(td.name)
  source=(BASE/'portable_engine/examples/synthetic_domain_config_world.json').read_text()
  w=FastWorld(root/(backend.ID+'.sqlite'),offline=True);self.addCleanup(w.close);portable.initialize(w,portable.compile(portable.normalize(portable.parse(source))),confirmed=True)
  k=w.kernel;base=k.revision();original=portable_continuation(k,'a')
  r=apply(k,'a','shop',base,'shop');self.assertEqual(k.verify()['domain']['balances']['contribution']['amount'],8)
  self.assert_pending(k,original);self.assertFalse(administrative_import_only(k.records(),base,k.revision()))
  story=render_episode(self.s,k,'w','reader','a',after=base,through=k.revision(),settings=self.st)
  self.assertNotEqual(story['literary_status'],'imported_continuation');self.assertIn('贡献点',story['text'])
  self.replay(w,root,original,k.verify(),True)
if __name__=='__main__':unittest.main()
