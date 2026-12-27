"""Real SQLite kernel tests with synthetic protocol callbacks, not live DeepSeek."""
import json,tempfile,unittest,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'lite_engine' if (ROOT/'lite_engine').exists() else ROOT.parent/'v022'/'lite_engine'))
from lite import LiteWorld,genesis
from ane_engine import Studio,Settings
from ane_engine.longform import render_episode,render_opening,EpisodeConfig,GEN,REVIEW

class LongFormTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);path=Path(self.tmp.name)
  self.w=LiteWorld(path/'world.db',offline=True);self.addCleanup(self.w.close);self.w.initialize(genesis.build('都市日常',genre='urban'),True)
  self.k=self.w.kernel;self.s=Studio(path/'read.db');self.addCleanup(self.s.close)
  self.k.schedule(0,'a','请先安排自己的事。');self.k.schedule(0,'b','B_PRIVATE_ONLY_FOR_TEST')
  self.k.step(lambda p:{'action':({'kind':'say','targets':['a'],'text':'我不打算答应你，先把自己的事做完。'} if p['actor']=='b' else {'kind':'civ_harvest','resource':'water','amount':1} if p['actor']=='a' else {'kind':'wait'}),'beliefs':[]})
  self.settings=Settings(perspective='第二人称',psychology='关闭');self.calls=[]
 def run_ep(self,provider=None,**kwargs):
  kwargs['config']={'review_mode':'严格','max_calls':2,**kwargs.get('config',{})};return render_episode(self.s,self.k,'world','player','a',settings=self.settings,provider=provider,**kwargs)
 def prose(self,inst,payload,limit):
  self.calls.append(inst);self.assertNotIn('B_PRIVATE_ONLY_FOR_TEST',json.dumps(payload))
  if inst==GEN:
   obs=next(x for x in payload['facts'] if x['kind']=='observation' and x['phase']=='current');say=next(x for x in payload['facts'] if x['kind']=='say');harvest=next(x for x in payload['facts'] if x['kind']=='civ_harvest');loc=next(x for x in payload['facts'] if x['kind']=='location')
   return {'paragraphs':[{'refs':[obs['id'],harvest['id'],say['id'],loc['id']],'text':'消息尚未得到证实：{{Q:'+obs['id']+'}}。你取了一份水。这时，你仍在这里，听对方说：{{Q:'+say['id']+'}}。'}]},{'total_tokens':90}
  return {'checks':[{'index':i,'refs':p['refs'],'pass':True,'issues':[]} for i,p in enumerate(payload['paragraphs'])]},{'total_tokens':40}
 def test_real_source_review_and_memory(self):
  before=self.k.records();r=self.run_ep(self.prose);self.assertEqual(r['literary_status'],'reviewed',r);self.assertEqual(r['provider_calls'],2);self.assertEqual(r['provider_usage'],{'total_tokens':130});self.assertIn('我不打算答应你',r['text']);self.assertNotIn('B_PRIVATE_ONLY_FOR_TEST',r['text']);self.assertEqual(before,self.k.records());self.assertFalse(r['canonical']);self.assertTrue(r['length_warning']);self.assertTrue(self.s.feedback('player',r['passage_id'],'喜欢这段文风')['feedback_id'])
 def test_no_calls_offline_and_disabled(self):
  self.assertEqual(self.run_ep()['provider_calls'],0);r=self.run_ep(self.prose,config={'enabled':False});self.assertEqual(r['literary_reason'],'auto_disabled');self.assertEqual(self.calls,[]);self.assertEqual(self.run_ep(self.prose,config={'enabled':False},force=True)['provider_calls'],2)
 def test_independent_review_required_and_rejection(self):
  def deny(i,p,l):
   if i==GEN:return self.prose(i,p,l)
   return {'checks':[{'index':j,'refs':x['refs'],'pass':False,'issues':['unsupported assertion']} for j,x in enumerate(p['paragraphs'])]},{}
  r=self.run_ep(deny);self.assertEqual(r['literary_status'],'fallback');self.assertEqual(r['literary_reason'],'review_rejected');self.assertEqual(r['text'],r['factual_text'])
  r=self.run_ep(self.prose,config={'max_calls':1});self.assertEqual(r['literary_reason'],'review_budget');self.assertEqual(r['provider_calls'],1)
 def test_unknown_ref_extra_quote_money_and_observation(self):
  for extra in ['「我答应了。」','你取得8888元。','{{Q:E999.1}}','许宁答道：我愿意嫁给你。','她微笑了。','街上飘起雪花。']:
   def wrong(i,p,l):
    r,u=self.prose(i,p,l);r['paragraphs'][0]['text']+=extra;return r,u
   rr=self.run_ep(wrong);self.assertEqual(rr['literary_status'],'fallback');self.assertEqual(rr['provider_calls'],1)
 def test_provider_errors_redacted(self):
  def broken(*args):raise RuntimeError('SK_SECRET_NEVER_LOG')
  r=self.run_ep(broken);self.assertEqual(r['provider_calls'],1);self.assertNotIn('SK_SECRET_NEVER_LOG',json.dumps(r));self.assertEqual(r['literary_status'],'fallback')
 def test_routine_skips_without_force(self):
  after=len(self.k.records());self.k.step(lambda p:{'action':{'kind':'civ_harvest','resource':'water','amount':1},'beliefs':[]},force_actor='a')
  r=self.run_ep(self.prose,after=after);self.assertIn(r['literary_reason'],('routine_short','no_new_facts'));self.assertEqual(r['provider_calls'],0)
 def test_history_is_labeled_and_no_secret_through(self):
  self.w.step('a',{'kind':'civ_harvest','resource':'water','amount':1});previous=len(self.k.records())-1
  def check(i,p,l):
   self.assertTrue(any(f['phase']=='past' for f in p['facts']));self.assertFalse(any('B_PRIVATE_ONLY_FOR_TEST' in str(f) for f in p['facts']));raise RuntimeError('stop after inspecting request')
  self.assertEqual(self.run_ep(check,after=previous,force=True)['provider_calls'],1)
 def test_latest_immersion_targets(self):
  c=EpisodeConfig();self.assertEqual(c.target(False),[600,1000]);self.assertEqual(c.target(True),[1000,2000]);self.assertEqual(c.max_calls,1);self.assertEqual(EpisodeConfig(length='超长').target(True),[1500,2400]);self.assertEqual(EpisodeConfig(length='短').target(True),[160,320])
 def test_opening_is_real_visible_projection_and_no_step(self):
  k=LiteWorld(Path(self.tmp.name)/'open.db',offline=True);self.addCleanup(k.close);k.initialize(genesis.build('修仙开篇',genre='cultivation'),True)
  k.kernel.schedule(5,'b','PENDING_NPC_HIDDEN');k.kernel.schedule(5,'a','FUTURE_SELF_NOT_DELIVERED')
  before=k.kernel.records()
  def writer(i,p,l):
   self.assertTrue(p['opening']);self.assertNotIn('PENDING_NPC_HIDDEN',str(p));self.assertNotIn('FUTURE_SELF_NOT_DELIVERED',str(p))
   if i==GEN:
    f={x['kind']:x for x in p['facts']};return {'paragraphs':[{'refs':[f['opening']['id'],f['location']['id'],f['own_identity']['id'],f['visible_people']['id']],'text':'这里是外门院落，你此时身份是宗门杂役。许清也在这处院落。'}]},{}
   return {'checks':[{'index':j,'refs':x['refs'],'pass':True,'issues':[]} for j,x in enumerate(p['paragraphs'])]},{}
  r=render_opening(self.s,k.kernel,'open','player','a',settings=self.settings,provider=writer,config={'review_mode':'严格','max_calls':2});self.assertEqual(r['literary_status'],'reviewed',r);self.assertEqual(r['provider_calls'],2);self.assertTrue(r['opening']);self.assertEqual(before,k.kernel.records());self.assertIn('宗门杂役',r['text']);self.assertFalse(r['canonical'])
  offline=render_opening(self.s,k.kernel,'open','player','a',settings=self.settings);self.assertEqual(offline['provider_calls'],0);self.assertEqual(offline['literary_reason'],'offline_no_provider')
  with self.assertRaises(ValueError):render_opening(self.s,self.k,'played','player','a',provider=writer)

 def test_confirmed_opening_history_is_player_specific(self):
  from genesis_system import propose,initialize
  w=LiteWorld(Path(self.tmp.name)/'confirmed-open.db',offline=True);self.addCleanup(w.close)
  m=propose('测试开篇（含作者保留的隐藏设定 RAW_SOURCE_DO_NOT_SEND）',{'family':'都市日常','seed':123,'character':{'name':'林舟','identity':'青年','age':20}})
  m['historical_archive']=[{'id':'h1','time':-100,'text':'本人获知，昨天社区店铺贴出工作招募。','origin':'user','status':'confirmed','known_to':['a']},{'id':'h2','time':-99,'text':'ONLY_NPC_PRIVATE_HISTORY','origin':'user','status':'confirmed','known_to':['b']}]
  initialize(w,m,confirmed=True);rows=w.kernel.records()
  def writer(i,p,l):
   self.assertNotIn('RAW_SOURCE_DO_NOT_SEND',str(p));self.assertNotIn('ONLY_NPC_PRIVATE_HISTORY',str(p))
   self.assertIn('昨天社区店铺贴出工作招募',str(p));self.assertTrue(p['opening'])
   if i==GEN:
    facts=p['facts'];op=next(x for x in facts if x['kind']=='opening');hist=next(x for x in facts if x['kind']=='known_history')
    return {'paragraphs':[{'refs':[op['id'],hist['id']],'text':'你现在在居民区。你在开局前已经获知，昨天社区店铺贴出工作招募。'}]},{}
   return {'checks':[{'index':j,'refs':x['refs'],'pass':True,'issues':[]} for j,x in enumerate(p['paragraphs'])]},{}
  r=render_opening(self.s,w.kernel,'confirmed','player','a',settings=self.settings,provider=writer,config={'review_mode':'严格','max_calls':2})
  self.assertEqual(r['literary_status'],'reviewed',r);self.assertTrue(w.kernel.records()==rows);self.assertNotIn('ONLY_NPC_PRIVATE_HISTORY',r['text'])
