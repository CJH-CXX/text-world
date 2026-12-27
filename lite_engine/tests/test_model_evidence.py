"""Replay model-shaped response JSON through actual DeepSeek parser; no external API."""
import io,json,unittest,sys,tempfile
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from lite import LiteWorld,DeepSeek,genesis,ResponseUsageError
from engine import civilization
from lite import _normalize_model

def claim(name,evidence):return {'claim':name,'confidence':.7,'evidence':evidence}
class EvidenceTests(unittest.TestCase):
 def setUp(self):
  self.w=LiteWorld(':memory:',model_client=DeepSeek('TEST_ONLY_NOT_A_REAL_KEY'),mode='ultra')
  self.w.initialize(genesis.build('宗门修仙',genre='cultivation'),True)
  self.w.kernel.schedule(0,'b','b 私有证据')
  self.w.kernel.schedule(0,'c','c 私有证据')
  self.calls=[]
 def tearDown(self):self.w.close()
 def replay(self,fn):
  def transport(req,timeout):
   body=json.loads(req.data);packet=json.loads(body['messages'][1]['content']);self.calls.append(packet)
   content=fn(packet)
   return io.BytesIO(json.dumps({'choices':[{'finish_reason':'stop','message':{'content':json.dumps(content,ensure_ascii=False)}}],
       'usage':{'prompt_tokens':100,'prompt_cache_hit_tokens':60,'prompt_cache_miss_tokens':40,'completion_tokens':20,'total_tokens':120}}).encode())
  return patch('lite.open_model',transport)
 def test_ultra_actor_scope_mixed_beliefs_and_player(self):
  rev=len(self.w.kernel.records());valid={}
  def fixture(batch):
   self.assertEqual(set(batch),{'b','c'});p=batch['b']['private_view'];q=batch['c']['private_view']
   alias,eid=next(iter(p['evidence_aliases'].items()));ca,ce=next(iter(q['evidence_aliases'].items()))
   self.assertNotEqual(alias,ca);valid['b']=eid
   return {'actors':{
       'b':{'action':{'kind':'civ_harvest','resource':'herbs','amount':1},
            'beliefs':[claim('legal alias',[alias]),claim('legal canonical',[eid]),claim('other actor canonical',[ce]),claim('mixed, reject whole',[alias,ce]),claim('invented',['E:b:999']),claim('foreign alias',[ca])]},
       'c':{'action':{'kind':'wait'},'beliefs':[claim('foreign b alias',[alias])]}}}
  with self.replay(fixture):response=self.w.player_turn('a',{'kind':'wait'},rev)
  self.assertEqual(response['revision'],rev+1);self.assertEqual(len(self.calls),1)
  self.assertEqual(response['decision_issues'],{'discarded_beliefs':5,'normalized_aliases':1,'fallback_actions':0,'invalid_belief_envelopes':0})
  self.assertEqual(response['own_results'][0]['status'],'accepted')
  self.assertNotIn('legal alias',str(response));self.assertNotIn('b 私有证据',str(response))
  s=self.w.kernel.verify();self.assertEqual(set(s['beliefs']['b']),{'legal alias','legal canonical'})
  self.assertEqual(s['beliefs']['b']['legal alias']['evidence'],[valid['b']]);self.assertEqual(s['beliefs']['c'],{})
  self.assertTrue(civilization.conservation(s['civilization'])['ok']);self.assertEqual(len(self.w.kernel.records()[-1]['results']),3)
  self.assertEqual(self.w.calls[0]['usage']['prompt_cache_hit_tokens'],60)
  with self.assertRaises(ValueError):self.w.player_turn('a',{'kind':'wait'},rev)
  self.assertEqual(len(self.calls),1)
 def test_multi_each_actor_only_own_and_no_legal_beliefs(self):
  self.w.set_mode('multi');rev=len(self.w.kernel.records())
  def fixture(p):
   me=p['actor'];self.assertIn(me,('b','c'));self.assertTrue(all(x.startswith('E:'+me+':') for x in p['evidence_aliases']))
   other='b' if me=='c' else 'c';self.assertNotIn(other+' 私有证据',str(p))
   return {'action':{'kind':'wait'},'beliefs':[claim('bad',['E:'+other+':1']),claim('invented',['fake'])]}
  with self.replay(fixture):response=self.w.player_turn('a',{'kind':'civ_harvest','resource':'water','amount':1},rev)
  self.assertEqual(len(self.calls),2);self.assertEqual(response['revision'],rev+1)
  self.assertEqual(response['decision_issues']['discarded_beliefs'],4);self.assertEqual(response['own_results'][0]['status'],'accepted')
  self.assertEqual(self.w.kernel.verify()['beliefs']['b'],{});self.assertEqual(self.w.kernel.verify()['beliefs']['c'],{})
 def test_invalid_model_action_fallback_other_actions_preserved(self):
  rev=len(self.w.kernel.records())
  def fixture(pk):
   return {'actors':{'b':{'action':{'kind':'say','targets':['invented'],'text':'hi'},'beliefs':[]},
                    'c':{'action':{'kind':'wait'},'beliefs':None}}}
  with self.replay(fixture):report=self.w.step('a',{'kind':'wait'},rev)
  self.assertEqual(report['routes']['b'],'ultra-fallback-rule');self.assertEqual(report['routes']['c'],'ultra')
  self.assertEqual(report['decision_issues']['fallback_actions'],1);self.assertEqual(report['decision_issues']['invalid_belief_envelopes'],1)
  self.assertEqual(report['through'],rev+1);self.assertEqual(len(self.calls),1)
 def test_bad_transport_still_no_commit_and_report_actual_usage(self):
  rev=len(self.w.kernel.records())
  def bad(req,timeout):
   return io.BytesIO(b'{"choices":[{"finish_reason":"stop","message":{"content":"not json"}}],"usage":{"prompt_tokens":11,"completion_tokens":1}}')
  with patch('lite.open_model',bad),self.assertRaises(ResponseUsageError):self.w.step('a',{'kind':'wait'},rev)
  self.assertEqual(len(self.w.kernel.records()),rev);self.assertEqual(self.w.calls,[{'route':'ultra','status':'failed','usage':{'prompt_tokens':11,'completion_tokens':1}}])
 def test_private_recall_and_delta_aliases_never_history_as_evidence(self):
  p=self.w.view('b');p['observations']=[{'id':'episode-now'}];p['recall']=[{'id':'episode-old'}];p['memory_delta']={'episodes':[{'id':'episode-delta'}]}
  p['history']=[{'id':'old-action'}];p['beliefs']={'x':{'evidence':['hidden']}}
  raw={'action':{'kind':'wait'},'beliefs':[claim('recall',['E:b:2']),claim('delta',['E:b:3']),claim('bad',['old-action']),claim('belief-is-not-evidence',['hidden'])]}
  r,s=_normalize_model(p,raw)
  self.assertEqual([x['evidence'] for x in r['beliefs']],[['episode-old'],['episode-delta']]);self.assertEqual(s['discarded_beliefs'],2)
if __name__=='__main__':unittest.main()
