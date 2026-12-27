"""M9 mobile orchestration with synthetic transport, no network and no personal saves."""
import json,os,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from contextlib import closing
base=Path(__file__).resolve().parents[1]
sys.path[:0]=[os.environ['TW_TEST_PACKAGE_ROOT']] if 'TW_TEST_PACKAGE_ROOT' in os.environ else [str(base/'assets'),str(base.parent),str(base.parent/'lite_engine')]
import mobile
from ane_engine.longform import GEN,REVIEW
from ane_engine import Studio
from engine import narrative
from lite import LiteWorld
import mobile_episode
USAGE={'prompt_tokens':20,'prompt_cache_hit_tokens':12,'prompt_cache_miss_tokens':8,'completion_tokens':9}
class Episodes(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup);self.d=Path(self.t.name);self.calls=[]
 def q(self,op,**kw):return mobile.handle({'root':str(self.d),'op':op,**kw})
 def live(self,**kw):return dict(online=True,key='MOBILE_FIXTURE_ONLY',model='deepseek-flash',**kw)
 def new(self,opening=False):
  p=self.q('preview',source='城市社区',config={'family':'都市日常','subgenre':'校园恋爱'})
  id=self.q('create',token=p['token'],mode='ultra',**(self.live(write_opening=True) if opening else {}))['id']
  return id,self.q('read',id=id)
 def provider(self,inst,p,limit):
  self.calls.append((inst,limit))
  self.assertNotIn('MOBILE_FIXTURE_ONLY',str(p))
  if inst==GEN:
   if p.get('opening'):
    a=next(x for x in p['facts'] if x['kind']=='opening')
    text=a['text']; refs=[a['id']]
    # Opening seed is a player-visible description, not a new event.
    if 'quote' in a:text='{{Q:'+a['id']+'}}'
   else:
    cur=[f for f in p['facts'] if f['id'] in p['current_ref_ids']]
    refs=[f['id'] for f in cur]
    text=''.join(f['text']+('{{Q:'+f['id']+'}}' if 'quote' in f else '') for f in cur)
   # Attach current context with factual snapshot to exercise independent review.
   loc=next(x for x in p['facts'] if x['kind'] in ('location','place'))
   if loc['id'] not in refs:refs.append(loc['id']);text+=' '+loc['text']
   return {'paragraphs':[{'refs':refs,'text':text}]},USAGE
  if inst==REVIEW:return {'checks':[{'index':i,'refs':f['refs'],'pass':True,'issues':[]} for i,f in enumerate(p['paragraphs'])]},USAGE
  # Standard coordinator supplies exactly the requested actor envelopes, not player intent.
  return {'actors':{aid:{'action':{'kind':'wait'},'beliefs':[]} for aid in p}},USAGE
 def test_settings_persist_and_defensive(self):
  self.assertEqual(self.q('episode_settings')['length'],'自动')
  q=self.q('set_episode_settings',settings={'enabled':False,'length':'超长','suggestions':'展开','pace':'慢节奏'})
  self.assertEqual(q,self.q('episode_settings'));self.assertEqual(self.q('usage')['calls'],0)
  with self.assertRaises(ValueError):self.q('set_episode_settings',settings={'enabled':'false'})
 def test_online_opening_is_cached_no_world_turn(self):
  with patch.object(mobile.DeepSeek,'__call__',side_effect=self.provider) as fn:
   i,r=self.new(opening=True)
   self.assertEqual(r['revision'],1);self.assertEqual(r['episode']['literary_status'],'reviewed',r['episode'])
   before=fn.call_count;self.assertEqual(before,2)
   self.assertEqual(self.q('read',id=i)['text'],r['text']);self.assertEqual(fn.call_count,before)
   self.assertEqual(self.q('usage')['calls'],2)
 def test_real_turn_review_and_cache_reopen_then_failed_rewrite(self):
  i,r=self.new();name=r['people'][0]['name']
  with patch.object(mobile.DeepSeek,'__call__',side_effect=self.provider) as fn:
   rr=self.q('act',**self.live(id=i,revision=r['revision'],intent='对'+name+'说：我想留在这里了解情况。'))
   self.assertEqual(rr['revision'],2);self.assertIn(rr['episode']['literary_status'],('reviewed','verified'),rr['episode'])
   before=fn.call_count;self.assertIn(before,(2,3))
   self.assertEqual(rr['text'],self.q('read',id=i)['text']);self.assertEqual(self.q('mode',id=i,mode='multi')['text'],rr['text'])
   self.assertEqual(fn.call_count,before);self.assertEqual(self.q('usage')['calls'],before)
  with patch.object(mobile.DeepSeek,'__call__',return_value=({'paragraphs':[{'refs':['fake'],'text':'不曾发生'}]},USAGE)) as fn:
   bad=self.q('literary',**self.live(id=i,revision=2));self.assertEqual(bad['literary_status'],'fallback');self.assertEqual(fn.call_count,1)
  self.assertEqual(self.q('read',id=i)['text'],rr['text']);self.assertEqual(self.q('read',id=i)['revision'],2)
 def test_fallback_and_inflight_cache_not_retried(self):
  i,r=self.new();name=r['people'][0]['name']
  def bad(inst,p,n):
   if inst==GEN:raise TimeoutError('PRIVATE_SYNTHETIC')
   return self.provider(inst,p,n)
  with patch.object(mobile.DeepSeek,'__call__',side_effect=bad) as fn:
   rr=self.q('act',**self.live(id=i,revision=r['revision'],intent='对'+name+'说：今天先聊一聊。'))
   self.assertEqual(rr['revision'],2);self.assertEqual(rr['episode']['literary_status'],'fallback')
   self.assertEqual(fn.call_count,2);self.assertNotIn('PRIVATE_SYNTHETIC',str(rr));self.assertEqual(self.q('read',id=i)['revision'],2)
   self.assertEqual(fn.call_count,2)
  with closing(Studio(self.d/'reader.db')) as s,closing(LiteWorld(self.d/(i+'.sqlite'),offline=True)) as w:
   with s.db:s.db.execute("UPDATE mobile_episode_cache SET state='started',body='{}' WHERE world=?",(i,))
   with patch.object(mobile.DeepSeek,'__call__',side_effect=AssertionError('must not retry')):
    r=mobile_episode.episode(s,w,i,mobile.PLAYER,2,mobile.Meter(self.d,'MOBILE_FIXTURE_ONLY'));self.assertEqual(r['literary_reason'],'interrupted_no_retry')
 def test_disabled_automatic_and_budget(self):
  self.q('set_episode_settings',settings={'enabled':False})
  with patch.object(mobile.DeepSeek,'__call__',side_effect=AssertionError('no model')):
   i,r=self.new(opening=True)
   self.assertEqual(r['revision'],1);self.assertEqual(self.q('usage')['calls'],0)
  self.q('set_episode_settings',settings={'enabled':True});self.q('set_budget',settings={'daily_yuan':'0.001','turn_yuan':'0'})
  with patch.object(mobile.DeepSeek,'__call__',side_effect=AssertionError('budget limit')):
   rr=self.q('literary',**self.live(id=i,revision=1))
   self.assertEqual(rr['revision'],1);self.assertEqual(rr['literary_status'],'fallback');self.assertEqual(self.q('usage')['calls'],0)
 def test_mobile_decision_issues_keep_world_real(self):
  self.q('set_episode_settings',settings={'enabled':False});i,r=self.new()
  def wrong(inst,p,limit):
   return {'actors':{aid:{'action':{'kind':'wait'},'beliefs':[{'claim':'不知道的事','confidence':.5,'evidence':['unknown-foreign']}]} for aid in p}},USAGE
  with patch.object(mobile.DeepSeek,'__call__',side_effect=wrong) as fn:
   rr=self.q('act',**self.live(id=i,revision=r['revision'],intent='等待'));self.assertEqual(fn.call_count,1)
  self.assertEqual(rr['revision'],2);self.assertGreater(rr['decision_issues']['discarded_beliefs'],0);self.assertNotIn('unknown-foreign',str(rr));self.assertIn('无效记忆',rr['decision_notice'])
 def test_randomize_does_not_create_or_bill(self):
  config={'family':'东方仙侠','subgenre':'宗门收徒','character':{'name':'原来姓名'}}
  r=self.q('randomize',config=config,fields=['age'],source='我写的故事')
  self.assertEqual(r['config']['character']['name'],'原来姓名');self.assertIsInstance(r['config']['character']['age'],int);self.assertEqual(r['source'],'我写的故事');self.assertEqual(self.q('usage')['calls'],0);self.assertEqual(self.q('shelf')['worlds'],[])
 def test_full_random_multiple_tags_roundtrip(self):
  r=self.q('randomize',config={'family':'东方仙侠','subgenre':'宗门收徒','character':{}},fields=['all','family','subgenre'],source='')
  c=r['config'];self.assertTrue(c['character']['name']);self.assertTrue(c['character']['abilities']);self.assertTrue(r['source'])
  c['tags']=['成长','群像'];p=self.q('preview',config=c,source=r['source'])
  i=self.q('create',token=p['token'],mode='ultra')['id'];self.assertEqual(self.q('read',id=i)['revision'],1);self.assertEqual(self.q('usage')['calls'],0)
if __name__=='__main__':unittest.main(verbosity=2)

