"""One-call native freeform, true mobile state and zero-call confirmation."""
import json,os,sys,tempfile,unittest
from pathlib import Path
from contextlib import closing
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[os.environ['TW_TEST_PACKAGE_ROOT']] if 'TW_TEST_PACKAGE_ROOT' in os.environ else [str(ROOT/'mobile_integration/assets'),str(ROOT/'lite_engine'),str(ROOT)]
import mobile
from lite import LiteWorld
from engine.civilization import conservation

class Freeform(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
  self.addCleanup(mobile.WORLD_POOL.close)
  self.calls=[]
 def q(self,op,**kw):return mobile.handle({'root':str(self.root),'op':op,**kw})
 def rows(self,i):
  with closing(LiteWorld(self.root/(i+'.sqlite'),offline=True)) as w:
   self.assertTrue(conservation(w.kernel.verify()['civilization'])['ok'])
   return w.kernel.records()
 def new(self):
  p=self.q('preview',source='合成自由输入',config={'family':'东方仙侠','subgenre':'凡人修仙','seed':11})
  i=self.q('create',token=p['token'],mode='ultra')['id'];r=self.q('read',id=i)
  self.q('narrative_mode',id=i,revision=r['revision'],mode='native')
  return i,self.q('read',id=i)
 def live(self,**kw):return dict(online=True,key='SYNTHETIC_FREEFORM_ONLY',model='deepseek-flash',**kw)
 def provider(self,inst,p,limit):
  self.calls.append(p);self.assertEqual(p['schema'],'tw.native-freeform/1')
  self.assertNotIn('SYNTHETIC_FREEFORM_ONLY',str(p))
  w=p['request'];selection={};args={};assertions=[];prose=''
  if '不可能' in w:return {'status':'unsupported'},{'total_tokens':10}
  if '模糊' in w:return {'status':'clarify'},{'total_tokens':10}
  if '名字' in w:
   c=next(c for c in p['candidates'] if c['action']['kind']=='say');target=c['slots']['targets']['values'][0]
   args={'text':'你叫什么名字？','targets':[target]};chosen='say';name=p['actors'][target]['profile']['name']
   prose='「你叫什么名字？」\n\n对方答道：「我叫'+name+'。」'
  elif '探索' in w:
   c=next(c for c in p['candidates'] if c['action']['kind']=='move');chosen='move';prose='你沿着道路动身前往目的地。'
  elif '借' in w:
   c=next(c for c in p['candidates'] if c['action']['kind']=='civ_loan_offer');chosen='civ_loan_offer';args={'amount':1,'repayment':1};prose='你提出借出灵石的条件，等对方日后作决定。'
  else:
   c=next(c for c in p['candidates'] if c['action']['kind']=='wait');chosen='wait';prose='你暂时没有动身。'
  due=set(p['base_due_npcs'])
  if chosen=='say':due.update(set(args['targets'])&set(p['eligible_speech_recipients']))
  actors={a:{'action':{'kind':'wait'},'beliefs':[]} for a in sorted(due)}
  if chosen=='say' and target in actors:actors[target]={'action':{'kind':'say','targets':['a'],'text':'我叫'+name+'。'},'beliefs':[]}
  return {'status':'proposal','selection':{'id':c['id'],'args':args},'prose':prose,'actors':actors,'new_facts':[],'assertions':assertions},{'total_tokens':20}
 def test_question_then_exploration_one_call_each(self):
  i,r=self.new();before=self.rows(i);name=r['people'][0]['name']
  with patch.object(mobile.DeepSeek,'presentation',side_effect=self.provider):
   r=self.q('act',id=i,revision=r['revision'],**self.live(intent='请问'+name+'叫什么名字？'))
   self.assertEqual(len(self.calls),1);self.assertIn(name,r['text'])
   last=self.rows(i)[-1]
   self.assertEqual(last['native_scene']['prose'],r['text'])
   self.assertEqual(last['results'][0]['action']['kind'],'say')
   r=self.q('act',id=i,revision=r['revision'],**self.live(intent='我想顺路探索附近'))
   self.assertEqual(len(self.calls),2)
   self.assertEqual(self.rows(i)[-1]['results'][0]['action']['kind'],'move')
  self.assertEqual(self.rows(i)[:len(before)],before)
 def test_clarify_and_unsupported_no_commit(self):
  i,r=self.new();before=self.rows(i)
  with patch.object(mobile.DeepSeek,'presentation',side_effect=self.provider):
   for word,status in [('模糊的动作','clarify'),('不可能的超越世界行动','unsupported')]:
    m=self.q('act',id=i,revision=r['revision'],**self.live(intent=word))
    self.assertEqual(m['native_intent']['status'],status)
    self.assertEqual(m['revision'],r['revision']);self.assertEqual(self.rows(i),before)
  self.assertEqual(len(self.calls),2)
 def test_unknown_candidate_refuses_and_old_parser_not_used(self):
  i,r=self.new();before=self.rows(i);used=[]
  def invalid(i,p,l):
   used.append(p);return {'status':'proposal','selection':{'id':'not-in-catalogue','args':{}},'prose':'不存在的行动','actors':{},'new_facts':[],'assertions':[]},{}
  with patch.object(mobile.DeepSeek,'presentation',side_effect=invalid):
   m=self.q('act',id=i,revision=r['revision'],**self.live(intent='我要尝试未知动作'))
   self.assertEqual(m['native_intent']['status'],'clarify')
   self.assertEqual(self.rows(i),before);self.assertEqual(len(used),1)
  with patch.object(mobile.DeepSeek,'__call__',side_effect=AssertionError('old parser must not run')):
   with self.assertRaises(ValueError):self.q('propose_action',id=i,revision=r['revision'],**self.live(intent='等待'))
  self.assertEqual(self.rows(i),before)
 def test_minimal_freeform_proposal_and_categorized_invalid_output(self):
  i,r=self.new();before=self.rows(i);name=r['people'][0]['name']
  def minimal(inst,p,limit):
   original,usage=self.provider(inst,p,limit)
   return {'status':'proposal','selection':original['selection'],'narrative':'你询问了对方的名字。',
           'npc_actions':[{'actor_id':aid,**v['action']} for aid,v in original['actors'].items()]},usage
  with patch.object(mobile.DeepSeek,'presentation',side_effect=minimal):
   reply=self.q('act',id=i,revision=r['revision'],**self.live(intent='请问'+name+'叫什么名字？'))
  self.assertEqual(len(self.calls),1);self.assertIn(name,reply['text'])
  self.assertEqual(self.rows(i)[:len(before)],before)
  self.assertIn('exact_dialogue_restored',reply['native_validation']['repairs'])
  before=self.rows(i)
  def bad(inst,p,limit):
   return {'content':'{"prose":"重复","prose":"不可接受"}','finish_reason':'stop'},{}
  with patch.object(mobile.DeepSeek,'presentation',side_effect=bad):
   out=self.q('act',id=i,revision=reply['revision'],**self.live(intent='等待'))
  self.assertEqual(out['native_intent']['diagnostic'],{'stage':'envelope','codes':['duplicate_json_key']})
  self.assertEqual(self.rows(i),before)
 def test_legacy_parsed_token_cannot_trigger_native_second_call(self):
  i,r=self.new();self.q('narrative_mode',id=i,revision=r['revision'],mode='legacy');before=self.rows(i)
  def choose(inst,p,limit):
   c=next(c for c in p['candidates'] if c['action']['kind']=='wait')
   return {'status':'proposal','options':[{'id':c['id'],'args':{}}]},{}
  with patch.object(mobile.DeepSeek,'__call__',side_effect=choose):
   p=self.q('propose_action',id=i,revision=r['revision'],**self.live(intent='等待'))
  self.assertTrue(p['token']);self.q('narrative_mode',id=i,revision=r['revision'],mode='native')
  with patch.object(mobile.DeepSeek,'presentation',side_effect=AssertionError('no second request')):
   with self.assertRaises(ValueError):self.q('act',id=i,revision=r['revision'],proposal_token=p['token'],index=0,confirmed=True)
  self.assertEqual(self.rows(i),before)
 def test_consequential_confirmation_zero_api_and_stale(self):
  i,r=self.new();before=self.rows(i)
  with patch.object(mobile.DeepSeek,'presentation',side_effect=self.provider):
   m=self.q('act',id=i,revision=r['revision'],**self.live(intent='给附近的人提供借款'))
   preview=m['native_intent'];self.assertEqual(preview['status'],'confirmation_required')
   self.assertIn('1 灵石',preview['display']);self.assertNotIn('scene',preview);self.assertEqual(len(self.calls),1);self.assertEqual(self.rows(i),before)
  with patch.object(mobile.DeepSeek,'presentation',side_effect=AssertionError('confirmation must not charge')):
   with self.assertRaises(ValueError):self.q('act',id=i,revision=r['revision'],native_intent_token=preview['token'])
   done=self.q('act',id=i,revision=r['revision'],native_intent_token=preview['token'],confirmed=True)
   self.assertEqual(done['revision'],r['revision']+1)
   with self.assertRaises(ValueError):self.q('act',id=i,revision=done['revision'],native_intent_token=preview['token'],confirmed=True)
  self.assertEqual(self.rows(i)[:len(before)],before)
  i,r=self.new()
  with patch.object(mobile.DeepSeek,'presentation',side_effect=self.provider):
   p=self.q('act',id=i,revision=r['revision'],**self.live(intent='借给对方灵石'))['native_intent']
   self.q('narrative_mode',id=i,revision=r['revision'],mode='legacy')
   w=self.q('act',id=i,revision=r['revision'],intent='等待')
   self.q('narrative_mode',id=i,revision=w['revision'],mode='native');before=self.rows(i)
   with self.assertRaises(ValueError):self.q('act',id=i,revision=w['revision'],native_intent_token=p['token'],confirmed=True)
   self.assertEqual(self.rows(i),before)

if __name__=='__main__':unittest.main(verbosity=2)
