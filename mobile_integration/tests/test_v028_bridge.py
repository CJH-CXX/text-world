"""Real mobile orchestration for V028: offline saves and strictly synthetic provider."""
import json,os,sys,sqlite3,tempfile,unittest
from pathlib import Path
from contextlib import closing
from unittest.mock import patch
base=Path(__file__).resolve().parents[1]
sys.path[:0]=[os.environ['TW_TEST_PACKAGE_ROOT']] if 'TW_TEST_PACKAGE_ROOT' in os.environ else [str(base/'assets'),str(base.parent),str(base.parent/'lite_engine')]
import mobile,mobile_episode as episodes
from lite import LiteWorld
from ane_engine import Studio
from engine.civilization import conservation
class Bridge(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup);self.root=Path(self.t.name)
  self.addCleanup(mobile.WORLD_POOL.close)
 def q(self,op,**kwargs):
  return mobile.handle({'root':str(self.root),'op':op,**kwargs})
 def state(self,id):
  with closing(LiteWorld(self.root/(id+'.sqlite'),offline=True)) as w:
   self.assertTrue(conservation(w.kernel.verify()['civilization'])['ok'])
   return w.kernel.records()
 def new(self,family='都市日常',subgenre='职场人生',system=False):
  p=self.q('preview',source='纯合成雨港，工人准备前往市场。',config={'family':family,'subgenre':subgenre,'system':system,'character':{'name':'测试居民','identity':'学徒'},'seed':7})
  id=self.q('create',token=p['token'],mode='ultra')['id'];return id,self.q('read',id=id)
 def item(self,r,kind,**kwargs):
  return next(x for x in r['actions'] if x['action']['kind']==kind and all(x['action'].get(k)==v for k,v in kwargs.items()))
 def test_actual_travel_persists_one_interval_and_stale_retry_refused(self):
  id,first=self.new();before=self.state(id);move=self.item(first,'move',destination='campus')
  result=self.q('act',id=id,revision=first['revision'],scene_choice_id=move['id'],display_words=move['label'])
  after=self.state(id);self.assertEqual(after[:len(before)],before)
  self.assertGreaterEqual(result['advance']['batches'],2);self.assertEqual(result['advance']['stop_reason'],'arrived')
  self.assertEqual((result['chapter_after'],result['chapter_through']),(len(before),len(after)))
  self.assertEqual(result['revision'],len(after));self.assertEqual(result['submission'],move['label'])
  self.assertEqual(len(self.q('history',id=id)['lines']),1)
  mobile.WORLD_POOL.close()
  with patch.object(mobile.DeepSeek,'__call__',side_effect=AssertionError('read cannot call model')):
   v=self.q('read',id=id);self.assertEqual(v['text'],result['text']);self.assertEqual(v['advance'],result['advance'])
   self.assertEqual((v['chapter_after'],v['chapter_through']),(len(before),len(after)))
   self.assertEqual(self.q('usage')['calls'],0)
  with self.assertRaises(ValueError):self.q('act',id=id,revision=first['revision'],scene_choice_id=move['id'])
  self.assertEqual(self.state(id),after)
  with closing(Studio(self.root/'reader.db')) as s,closing(LiteWorld(self.root/(id+'.sqlite'),offline=True)) as w:
   row=episodes.load(s,id,w.kernel,len(after));self.assertEqual(episodes.range_start(w.kernel,len(after),row),len(before))
   self.assertTrue(row['pending_presentation'])
 def test_preferences_atomic_no_new_book_or_model_call(self):
  id,r=self.new();before=self.state(id)
  with closing(Studio(self.root/'reader.db')) as st,st.db:
   st.db.execute('INSERT OR REPLACE INTO ane_profile VALUES(?,?)',(mobile.PLAYER,json.dumps({'style':'古典文风','pace':'慢节奏'},ensure_ascii=False)))
  old=self.q('episode_settings');self.assertEqual(old['style'],'古典仙侠');self.assertEqual(old['pace'],'慢节奏')
  saved=self.q('set_episode_settings',settings={'style':'自定义','custom_style':'平实有留白','dialogue':'丰富','detail':'简洁','psychology':'关闭','pace':'快节奏','length':'中'})
  self.assertEqual(saved['style'],'自定义');self.assertEqual(saved['custom_style'],'平实有留白')
  with self.assertRaises(ValueError):self.q('set_episode_settings',settings={'custom_style':'','length':'超长'})
  self.assertEqual(self.q('episode_settings'),saved);self.assertEqual(self.q('read',id=id)['episode_options'],saved)
  self.assertEqual(self.state(id),before);self.assertEqual(self.q('usage')['calls'],0)
 def test_read_only_plan_binding_confirmation_and_stale_scope(self):
  id,r=self.new();other,second=self.new();rev=r['revision'];before=self.state(id)
  harvest=[self.item(r,'civ_harvest',resource=k) for k in ('water','food')]
  move=self.item(r,'move',destination='campus')
  bad=self.q('scene_plan_preview',id=id,revision=rev,choice_ids=[move['id'],harvest[0]['id']])
  self.assertFalse(bad['ok']);self.assertFalse('plan_token' in bad)
  good=self.q('scene_plan_preview',id=id,revision=rev,choice_ids=[x['id'] for x in harvest])
  self.assertTrue(good['ok'],good);token=good['plan_token'];self.assertEqual(self.state(id),before);self.assertEqual(self.q('usage')['calls'],0)
  with self.assertRaises(ValueError):self.q('act',id=id,revision=rev,scene_choice_id=harvest[0]['id'],plan_token=token,plan_index=0)
  with self.assertRaises(ValueError):self.q('act',id=other,revision=second['revision'],scene_choice_id=self.item(second,'civ_harvest',resource='water')['id'],plan_token=token,plan_index=0,confirmed=True)
  self.assertEqual(self.state(id),before)
  r2=self.q('act',id=id,revision=rev,scene_choice_id=harvest[0]['id'],plan_token=token,plan_index=0,confirmed=True)
  self.assertEqual(r2['revision'],rev+1);self.assertIn('plan_continue',r2)
  with self.assertRaises(ValueError):self.q('act',id=id,revision=rev,scene_choice_id=harvest[0]['id'],plan_token=token,plan_index=0,confirmed=True)
  if r2['plan_continue']:
   r3=self.q('act',id=id,revision=r2['revision'],scene_choice_id=self.item(r2,'civ_harvest',resource='food')['id'],plan_token=token,plan_index=1,confirmed=True)
   self.assertFalse(r3['plan_continue']);self.assertEqual(r3['revision'],r2['revision']+1)
  else:self.assertTrue(r2['plan_stop'])
 def test_consequential_choice_requires_exact_confirmation_before_commit(self):
  p=self.q('preview',source='合成宗门建设，真实资源归属。',config={'family':'东方仙侠','subgenre':'宗门收徒','system':True,'character':{'name':'测试宗主','identity':'宗门创立者'},'seed':7})
  id=self.q('create',token=p['token'],mode='ultra')['id'];first=self.q('read',id=id)
  # Obtain the real starter receipt if necessary; do not hand-edit inventory.
  gift=next((x for x in first['system_cards']['cards'] if x.get('kind')=='gift' and x.get('available')),None)
  if gift:first=self.q('system',id=id,revision=first['revision'],request='synthetic-v028-gift',operation='claim',item=gift['item'])
  deposit=self.item(first,'civ_deposit');self.assertTrue(deposit['requires_confirmation'])
  before=self.state(id)
  with self.assertRaises(ValueError):self.q('act',id=id,revision=first['revision'],scene_choice_id=deposit['id'])
  self.assertEqual(self.state(id),before)
  actual=self.q('act',id=id,revision=first['revision'],scene_choice_id=deposit['id'],confirmed=True)
  self.assertEqual(actual['revision'],first['revision']+1)
  self.assertEqual(len(self.state(id)),len(before)+1)
 def test_cancel_at_actual_commit_never_calls_presentation_and_preserves_range(self):
  id,first=self.new();move=self.item(first,'move',destination='campus')
  cancel=False
  def sink(raw):
   nonlocal cancel
   event=json.loads(raw)
   if event.get('stage')=='committed':cancel=True
  with patch.object(mobile.DeepSeek,'__call__',side_effect=AssertionError('offline only')):
   response=mobile.handle({'root':str(self.root),'op':'act','id':id,'revision':first['revision'],'scene_choice_id':move['id']},mobile.RequestEvents(sink,lambda:cancel))
  self.assertEqual(response['advance']['stop_reason'],'cancelled');self.assertEqual(response['advance']['batches'],1)
  self.assertEqual(response['episode']['literary_reason'],'provider_cancelled')
  self.assertEqual(self.q('read',id=id)['text'],response['text']);self.assertEqual(self.q('usage')['calls'],0)
if __name__=='__main__':unittest.main(verbosity=2)
