"""Real lite M9 settlements; only transport callbacks synthetic. No network."""
import json,sys,tempfile,unittest
from pathlib import Path
from urllib.error import HTTPError,URLError
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'lite_engine'),str(ROOT)]
from lite import LiteWorld,genesis,ResponseUsageError
from ane_engine import Studio,Settings
from ane_engine.longform import render_episode,GEN,REVIEW,EpisodeConfig
from ane_engine.presentation import normalize_response,PresentationError

class FlexibleTest(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
  p=Path(self.tmp.name);self.w=LiteWorld(p/'world.db',offline=True);self.addCleanup(self.w.close)
  self.w.initialize(genesis.build('都市日常测试',genre='urban'),True);self.k=self.w.kernel;self.s=Studio(p/'read.db');self.addCleanup(self.s.close)
  self.k.schedule(0,'b','PRIVATE_NPC_ONLY')
  self.k.step(lambda p:{'action':{'kind':'say','targets':['a'],'text':'我还没有答应入职介绍。'},'beliefs':[]},force_actor='b')
  self.k.step(lambda p:{'action':{'kind':'civ_harvest','resource':'water','amount':1},'beliefs':[]},force_actor='a')
  self.settings=Settings(perspective='第二人称',psychology='关闭')
 def run_ep(self,cb,**kwargs):
  old=self.k.records()
  result=render_episode(self.s,self.k,'world','reader','a',settings=self.settings,provider=cb,**kwargs)
  self.assertEqual(old,self.k.records());self.assertFalse(result['canonical']);return result
 def facts(self,p):
  self.assertNotIn('PRIVATE_NPC_ONLY',str(p))
  say=next(f for f in p['facts'] if f['kind']=='say');water=next(f for f in p['facts'] if f['kind']=='civ_harvest')
  return say,water
 def candidate(self,p):
  say,water=self.facts(p)
  return [{'refs':[say['id']],'text':'对方明确说道：{{Q:'+say['id']+'}}。'}, {'refs':[water['id']],'text':'你取得了一份水。'}]
 def test_default_one_raw_markdown_and_billing(self):
  owner=self
  class Meter:
   calls=0
   def __call__(self,*args):raise AssertionError('wrong strict transport')
   def presentation(self,i,p,l):
    self.calls+=1;return {'content':'```json\n'+json.dumps({'paragraphs':owner.candidate(p)},ensure_ascii=False)+'\n```','finish_reason':'stop'},{'total_tokens':99}
  m=Meter();r=self.run_ep(m)
  self.assertEqual(r['literary_status'],'editorial',r)
  self.assertEqual(m.calls,1);self.assertEqual(r['provider_calls'],1);self.assertEqual(r['provider_usage']['total_tokens'],99)
  self.assertEqual(r['output_format'],'markdown_json');self.assertIn('我还没有答应入职介绍。',r['text']);self.assertEqual(r['semantic_status'],'source_screened_editorial_not_proof')
 def test_plain_text_exact_quotes_and_inferred_refs(self):
  def provider(i,p,l):
   say,water=self.facts(p)
   return {'content':'对方说：“'+say['quote']+'”\n\n你取得了一份水。〔'+water['id']+'〕','finish_reason':'stop'},{}
  r=self.run_ep(provider);self.assertEqual(r['literary_status'],'editorial',r);self.assertEqual(r['output_format'],'plaintext');self.assertIn('「我还没有答应入职介绍。」',r['text'])
 def test_truncated_complete_prefix_and_missing_fact_patch(self):
  def provider(i,p,l):
   a,b=self.candidate(p)
   return {'content':'{"paragraphs":['+json.dumps(a,ensure_ascii=False)+',{"refs": [','finish_reason':'length'}, {'total_tokens':200}
  r=self.run_ep(provider);self.assertEqual(r['literary_status'],'partial',r);self.assertIn('truncated_complete_prefix',r['partial_reason']);self.assertEqual(r['factual_patch_count'],1);self.assertIn('水',r['text']);self.assertIn('我还没有答应入职介绍。',r['text']);self.assertEqual(r['provider_calls'],1)
 def test_partial_invalid_ref_and_direct_quote(self):
  def provider(i,p,l):
   a,b=self.candidate(p);return {'result':{'paragraphs':[a,{'refs':['E999.1'],'text':'凭空取到1000灵石。'}, {'refs':b['refs'],'text':'“我已经拜入你门下了。”'}]}},{}
  r=self.run_ep(provider);self.assertEqual(r['literary_status'],'partial',r);self.assertNotIn('1000灵石',r['text']);self.assertNotIn('拜入',r['text']);self.assertEqual(len(r['rejected_paragraphs']),2);self.assertEqual(r['factual_patch_count'],1)
 def test_optional_review_partial(self):
  def provider(i,p,l):
   if i==GEN:return {'paragraphs':self.candidate(p)},{}
   return {'checks':[{'index':0,'refs':p['paragraphs'][0]['refs'],'pass':True,'issues':[]},{'index':1,'refs':p['paragraphs'][1]['refs'],'pass':False,'issues':['test rejection']}]},{}
  r=self.run_ep(provider,config={'review_mode':'严格','max_calls':2})
  self.assertEqual(r['literary_status'],'partial');self.assertEqual(r['provider_calls'],2);self.assertEqual(r['factual_patch_count'],1);self.assertEqual(r['semantic_status'],'model_reviewed_expression_not_proof')
 def test_empty_truncated_invalid_and_reason_types(self):
  for payload,status in [
   ({'content':'','finish_reason':'stop'},'provider_empty'),
   ({'content':'{"paragraphs":[{','finish_reason':'length'},'provider_truncated'),
   ({'content':'no traceable source, random words','finish_reason':'stop'},'unlinked_prose'),
   ({'content':'secret raw reasoning','finish_reason':'content_filter'},'provider_filtered')]:
   r=self.run_ep(lambda *a:(payload,{}));self.assertEqual(r['literary_status'],'fallback');self.assertEqual(r['literary_reason'],status)
  for exc,reason in [(HTTPError('https://example.invalid/?key=NEVER_LOG',401,'NEVER_LOG',{},None),'provider_auth'),(HTTPError('',402,'',{},None),'provider_balance'),(HTTPError('',429,'',{},None),'provider_rate_limit'),(TimeoutError('NEVER_LOG'),'provider_timeout'),(URLError('NEVER_LOG'),'provider_network'),(ResponseUsageError({'total_tokens':12}),'provider_format_or_empty')]:
   def boom(*a):raise exc
   r=self.run_ep(boom);self.assertEqual(r['literary_reason'],reason,r);self.assertNotIn('NEVER_LOG',str(r));self.assertEqual(r['provider_calls'],1)
 def test_multiple_envelopes_and_format_faults(self):
  p,flags=normalize_response({'choices':[{'message':{'content':'```markdown\n[E1.1] 我在外门院落。\n```'},'finish_reason':'stop'}]});self.assertEqual(p[0]['refs'],['E1.1'])
  p,flags=normalize_response({'paragraphs':[None,{'refs':'E2.1, E2.2','content':'有效段落。'}]});self.assertEqual(flags['invalid_rows'],1);self.assertEqual(p[0]['refs'],['E2.1','E2.2'])
  self.assertEqual(EpisodeConfig().target(False,opening=True),[1000,2000])

 def test_author_world_preferences_are_scoped_not_evidence(self):
  notes={'direction':['描写不要草率，使用慢热自然的表达。'],'setting':['未来隐藏提案 AUTHOR_PRIVATE_MARKER_ONLY']}
  def write(i,p,l):
   self.assertIn('AUTHOR_PRIVATE_MARKER_ONLY',str(p['author_context']))
   self.assertNotIn('AUTHOR_PRIVATE_MARKER_ONLY',str(p['facts']))
   a,b=self.candidate(p);b['text']+='AUTHOR_PRIVATE_MARKER_ONLY'
   return {'paragraphs':[a,b]},{}
  r=self.run_ep(write,author_context=notes)
  self.assertTrue(r['author_context_applied']);self.assertEqual(r['literary_status'],'partial');self.assertNotIn('AUTHOR_PRIVATE_MARKER_ONLY',r['text'])
  self.assertIn('author_note_not_evidence',[p['reason'] for p in r['rejected_paragraphs']])
  with self.assertRaises(ValueError):self.run_ep(write,rewrite_instruction='重写本段')
  with self.assertRaises(ValueError):self.run_ep(write,author_context={'hard_rules':['修改世界']})
 def test_explicit_rewrite_receives_instruction_without_global_update(self):
  def write(i,p,l):
   self.assertEqual(p['author_context']['rewrite_instruction'],'把节奏放慢一些')
   return {'paragraphs':self.candidate(p)},{}
  r=self.run_ep(write,force=True,rewrite_instruction='把节奏放慢一些')
  self.assertEqual(r['provider_calls'],1);self.assertTrue(r['author_context_applied'])
 def test_known_historical_dialogue_remains_past_and_exact(self):
  from genesis_system import propose,initialize
  from ane_engine.longform import render_opening
  w=LiteWorld(Path(self.tmp.name)/'new.db',offline=True);self.addCleanup(w.close)
  m=propose('作者隐藏信息 AUTHOR_NOT_IN_OPENING_PROMPT',{'family':'东方仙侠','subgenre':'宗门收徒','character':{'name':'沈青','identity':'宗主'},'system':True,'seed':11})
  m['historical_archive']=[{'id':'h1','time':-100,'text':'昨日许清说：「我现在不承诺拜师。」','origin':'user','status':'confirmed','known_to':['a']},{'id':'h2','time':-99,'text':'NPC_ONLY_SECRET_MARKER','origin':'user','status':'confirmed','known_to':['b']}]
  initialize(w,m,confirmed=True);rows=w.kernel.records()
  def writer(inst,p,limit):
   self.assertNotIn('NPC_ONLY_SECRET_MARKER',str(p));self.assertNotIn('AUTHOR_NOT_IN_OPENING_PROMPT',str(p))
   fact=next(f for f in p['facts'] if f['kind']=='known_history_quote');op=next(f for f in p['facts'] if f['kind']=='opening')
   self.assertEqual(fact['phase'],'past');self.assertEqual(fact['quote'],'我现在不承诺拜师。')
   return {'content':'你此时在宗门议事厅。〔'+op['id']+'〕\n\n昨日听到许清说道：{{Q:'+fact['id']+'}}。〔'+fact['id']+'〕','finish_reason':'stop'},{}
  r=render_opening(self.s,w.kernel,'open','reader','a',settings=Settings(perspective='第二人称',psychology='关闭'),provider=writer)
  self.assertIn(r['literary_status'],('editorial','partial'));self.assertEqual(r['provider_calls'],1);self.assertIn('「我现在不承诺拜师。」',r['text']);self.assertEqual(w.kernel.records(),rows);self.assertFalse(r['canonical'])
