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
  presentation=patch.object(mobile.DeepSeek,'presentation',lambda provider,i,p,n:provider(i,p,n));presentation.start();self.addCleanup(presentation.stop)
  self.q('set_episode_settings',settings={'review_mode':'严格'})
 def q(self,op,**kw):return mobile.handle({'root':str(self.d),'op':op,**kw})
 def live(self,**kw):return dict(online=True,key='MOBILE_FIXTURE_ONLY',model='deepseek-flash',**kw)
 def new(self,opening=False):
  p=self.q('preview',source='城市社区',config={'family':'都市日常','subgenre':'校园恋爱'})
  id=self.q('create',token=p['token'],mode='ultra',**(self.live(write_opening=True) if opening else {}))['id']
  return id,self.q('read',id=id)
 def provider(self,inst,p,limit):
  self.calls.append((inst,limit))
  self.assertNotIn('MOBILE_FIXTURE_ONLY',str(p))
  if inst.startswith(GEN.split('。',1)[0]+'。') and isinstance(p,dict) and 'facts' in p and 'current_ref_ids' in p:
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
   if loc['id'] not in refs:refs.append(loc['id']);text+=' 这里是'+loc['text'].split('：',1)[-1]
   return {'paragraphs':[{'refs':refs,'text':text}]},USAGE
  if inst.startswith(REVIEW.split('。',1)[0]+'。'):return {'checks':[{'index':i,'refs':f['refs'],'pass':True,'issues':[]} for i,f in enumerate(p['paragraphs'])]},USAGE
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
   if inst.startswith(GEN.split('。',1)[0]+'。') and isinstance(p,dict) and 'facts' in p and 'current_ref_ids' in p:raise TimeoutError('PRIVATE_SYNTHETIC')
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
 def ledger(self,created):
  with closing(LiteWorld(self.d/(created['id']+'.sqlite'),offline=True)) as w:
   rows=w.kernel.records();before=w.kernel.verify()['time']
   self.assertEqual(rows[0]['kind'],'root');self.assertTrue(all(r['kind']=='schedule' for r in rows[1:]),rows)
   self.assertEqual(len(rows),created['initial_revision'])
   self.assertEqual(mobile_episode.initial_revision(w.kernel),len(rows));return len(rows),before
 def test_full_random_multiple_tags_roundtrip(self):
  # Deterministic coverage: 32 independently seeded candidates plus explicit
  # entry modes. Initial schedule count is real, not a presumed number.
  seen=set();multirow=0
  for seed in range(32):
   r=self.q('randomize',config={'family':'东方仙侠','subgenre':'宗门收徒','character':{}},fields=['all','family','subgenre'],source='',seed=seed)
   c=r['config'];self.assertTrue(c['character']['name']);self.assertTrue(c['character']['abilities']);self.assertTrue(r['source'])
   seen.add(c['entry']);c['tags']=['成长','群像'];p=self.q('preview',config=c,source=r['source'])
   created=self.q('create',token=p['token'],mode='ultra');rev,clock=self.ledger(created)
   read=self.q('read',id=created['id']);self.assertEqual((read['revision'],read['worldtime']),(rev,clock))
   multirow+=rev>1
  self.assertGreaterEqual(len(seen),4);self.assertGreater(multirow,0)
  self.assertEqual(self.q('usage')['calls'],0)
 def scheduled_world(self,online=False,model=False):
  cfg={'family':'都市脑洞','subgenre':'穿书反派','entry':'穿书','book_memory':'BOOK_MEMORY_PENDING_777','character':{'name':'林岫'}}
  if model:
   from test_new_paths import fixture
   cfg.update(family='科幻',subgenre='人工智能')
   with patch.object(mobile.DeepSeek,'__call__',return_value=(fixture(),USAGE)):
    p=self.q('preview',**self.live(config=cfg,source='2101年，白港准备迎接冬季。三年前堤岸受损。仓管员私下发现旧账。',engine='model'))
  else:p=self.q('preview',config=cfg,source='一座独立的城市')
  return self.q('create',token=p['token'],mode='ultra',**(self.live(write_opening=True) if online else {}))
 def test_multirow_online_opening_exact_cache_and_no_leak(self):
  def inspect(inst,p,n):
   if inst.startswith(GEN.split('。',1)[0]+'。') and isinstance(p,dict) and 'facts' in p and 'current_ref_ids' in p:
    self.assertTrue(p['opening'])
    self.assertNotIn('BOOK_MEMORY_PENDING_777',str(p));self.assertNotIn('仓管员私下发现旧账',str(p))
   return self.provider(inst,p,n)
  with patch.object(mobile.DeepSeek,'__call__',side_effect=inspect) as fn:
   for model in (False,True):
    created=self.scheduled_world(online=True,model=model);i=created['id'];r=self.q('read',id=i)
    rev,clock=self.ledger(created)
    self.assertGreater(rev,1);self.assertEqual((r['revision'],r['worldtime']),(rev,clock))
    self.assertEqual(r['episode']['literary_status'],'reviewed',r['episode'])
    self.assertEqual(r['source'],'已确认的小说开篇')
    with closing(Studio(self.d/'reader.db')) as st:
     cache=st.db.execute('SELECT seq,state FROM mobile_episode_cache WHERE world=?',(i,)).fetchall()
     self.assertEqual([tuple(x) for x in cache],[(rev,'completed')])
    before=fn.call_count;usage=self.q('usage')['calls']
    mobile.WORLD_POOL.close();self.assertEqual(self.q('read',id=i)['text'],r['text'])
    self.assertEqual(self.q('mode',id=i,mode='multi')['text'],r['text'])
    self.assertEqual(fn.call_count,before);self.assertEqual(self.q('usage')['calls'],usage)
    self.assertEqual(self.ledger(created),(rev,clock))
  self.assertEqual(self.q('usage')['calls'],5)
 def test_legacy_opening_cache_reused_without_charge_or_retry(self):
  from ane_engine.longform import render_episode
  i=self.scheduled_world()['id'];r=self.q('read',id=i);self.assertEqual(r['revision'],2)
  with closing(Studio(self.d/'reader.db')) as st,closing(LiteWorld(self.d/(i+'.sqlite'),offline=True)) as w:
   with patch.object(mobile.DeepSeek,'__call__',side_effect=self.provider):
    old=render_episode(st,w.kernel,i,mobile.PLAYER,'a',after=0,through=1,provider=mobile.Meter(self.d,'MOBILE_FIXTURE_ONLY'),config={'review_mode':'严格','max_calls':2})
   self.assertEqual(old['literary_status'],'reviewed')
   # This is the previous released layout: a real generated opening stored at
   # seq=1 even if initialization committed a second schedule row.
   with st.db:st.db.execute('INSERT INTO mobile_episode_cache VALUES(?,?,?,?,?)',(i,1,mobile_episode.source(w.kernel,1),'completed',json.dumps(old,ensure_ascii=False)))
  calls=self.q('usage')['calls']
  with patch.object(mobile.DeepSeek,'__call__',side_effect=AssertionError('must not rerun opening')):
   v=self.q('read',id=i);self.assertEqual(v['text'],old['text']);self.assertEqual(v['revision'],2);self.assertEqual(self.q('usage')['calls'],calls)
  with patch.object(mobile.DeepSeek,'__call__',return_value=({'paragraphs':[{'refs':['fake'],'text':'错误'}]},USAGE)) as fn:
   result=self.q('literary',**self.live(id=i,revision=2));self.assertEqual(result['literary_status'],'fallback');self.assertEqual(fn.call_count,1)
  self.assertEqual(self.q('read',id=i)['text'],old['text']);self.assertEqual(self.q('read',id=i)['revision'],2)
  with patch.object(mobile.DeepSeek,'__call__',side_effect=self.provider):
   result=self.q('literary',**self.live(id=i,revision=2))
   self.assertEqual(result['target_revision'],2);self.assertEqual(result['literary_status'],'reviewed')
  with closing(Studio(self.d/'reader.db')) as st:
   self.assertIsNotNone(st.db.execute("SELECT seq FROM mobile_episode_cache WHERE world=? AND seq=2",(i,)).fetchone())
 def test_legacy_interrupted_opening_not_automatically_retried(self):
  c=self.scheduled_world();i=c['id']
  with closing(Studio(self.d/'reader.db')) as st,closing(LiteWorld(self.d/(i+'.sqlite'),offline=True)) as w:
   mobile_episode.setup(st)
   with st.db:st.db.execute('INSERT INTO mobile_episode_cache VALUES(?,?,?,?,?)',(i,1,mobile_episode.source(w.kernel,1),'started','{}'))
   with patch.object(mobile.DeepSeek,'__call__',side_effect=AssertionError('No repeat request')):
    ep=mobile_episode.episode(st,w,i,mobile.PLAYER,c['initial_revision'],mobile.Meter(self.d,'MOBILE_FIXTURE_ONLY'))
   self.assertEqual(ep['literary_reason'],'interrupted_no_retry')
  self.assertEqual(self.q('read',id=i)['episode']['literary_reason'],'interrupted_no_retry')
  self.assertEqual(self.q('usage')['calls'],0)
if __name__=='__main__':unittest.main(verbosity=2)
