"""Conditional addressed speech is decided and actually settled as NPC action.

Real M9/FastKernel journals and offline or synthetic provider only; no API.
"""
import tempfile,unittest,sys,copy,os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[os.environ['TW_TEST_PACKAGE_ROOT']] if 'TW_TEST_PACKAGE_ROOT' in os.environ else [str(ROOT/'lite_engine'),str(ROOT)]
from lite import LiteWorld
from performance import FastWorld
from genesis_system import propose,initialize
from engine import narrative
from engine.acwk import dialogue_outcomes
from engine.civilization import conservation

class NpcResponse(unittest.TestCase):
 def make(self,d,cls=LiteWorld,**kwargs):
  w=cls(Path(d)/('world'+str(len(list(Path(d).glob('*.sqlite'))))+'.sqlite'),**kwargs)
  self.addCleanup(w.close)
  m=propose('合成测试世界',{'family':'东方仙侠','subgenre':'凡人修仙','seed':15,'character':{'name':'陆原','identity':'宗门杂役'}})
  initialize(w,m,confirmed=True)
  return w
 def say(self,w,words='请问你叫什么名字？',target='b'):
  rev=len(w.kernel.records())
  return w.step('a',{'kind':'say','targets':[target],'text':words},expected_revision=rev)
 def assert_pair(self,w,report,words):
  rr=[r for r in report['results'] if r['actor'] in ('a','b')]
  self.assertEqual([r['actor'] for r in rr],['a','b'])
  self.assertTrue(all(r['status']=='accepted' and r['action']['kind']=='say' for r in rr))
  self.assertEqual(rr[0]['action'],{'kind':'say','targets':['b'],'text':words})
  self.assertEqual(rr[1]['action']['targets'],['a'])
  self.assertEqual(w.kernel.records()[-1]['results'],report['results'])
  state=w.kernel.verify()
  self.assertTrue(conservation(state['civilization'])['ok'])
  self.assertIn({'id':rr[1]['id'],'text':rr[1]['action']['text'],'speaker':'b'},state['inbox']['a'])
  self.assertIn({'id':rr[0]['id'],'text':words,'speaker':'a'},state['inbox']['b'])
  self.assertNotIn(rr[0]['id'],{x['id'] for x in state['inbox']['c']})
  facts=narrative.collect(w.kernel,'actor','a',report['before'],report['through'])['facts']
  quotes=[f.get('quote') for f in facts if f.get('kind')=='say']
  self.assertEqual(quotes[:2],[words,rr[1]['action']['text']])
  outcomes=dialogue_outcomes(w.kernel,'a',report['before'],report['through'])
  self.assertEqual([(x['target'],x['status'],x['text']) for x in outcomes],[('b','responded','')])
  return rr[1]['action']['text']
 def test_offline_target_wakes_early_and_reply_persists_both_backends(self):
  with tempfile.TemporaryDirectory() as d:
   for cls in (LiteWorld,FastWorld):
    w=self.make(d,cls,offline=True)
    # Before normal 30-minute NPC cadence, an addressed legal stimulus
    # nevertheless receives an actual reply. Distant actor remains absent.
    w.kernel.schedule(1,'a','合成提醒')
    before=w.kernel.records()
    words='请问你叫什么名字？';r=self.say(w,words)
    self.assertEqual(r['time'],1)
    self.assertEqual(r['through'],len(before)+1)
    self.assertEqual(w.kernel.records()[:len(before)],before)
    self.assertIn(w.kernel.state()['actors']['b']['name'],self.assert_pair(w,r,words))
    self.assertEqual(r['routes']['b'],'offline-rule')
    self.assertFalse(r['calls'])
    self.assertNotIn('c',r['routes'])
 def test_synthetic_online_ultra_multi_private_conditional_stimulus(self):
  with tempfile.TemporaryDirectory() as d:
   for mode in ('ultra','multi'):
    captured=[]
    def provider(inst,p,limit):
     # Models receive private per-actor views with current speech only for
     # actual addressed NPC, no uncommitted canonical evidence identifier.
     if mode=='ultra':
      packets=[v['private_view'] for v in p.values()]
     else:packets=[p]
     replies={}
     for packet in packets:
      captured.append(copy.deepcopy(packet))
      aid=packet['actor'];msg=packet.get('pending_speech')
      if aid=='b':
       self.assertEqual(msg['text'],'你叫什么名字？')
       self.assertNotIn(msg['text'],str(packet.get('observations')))
       self.assertNotIn(msg['text'],str(packet.get('recall')))
       self.assertNotIn('id',msg)
       replies[aid]={'action':{'kind':'say','targets':['a'],'text':'我叫'+packet['profile']['name']+'。'},'beliefs':[]}
      else:
       self.assertIsNone(msg)
       replies[aid]={'action':{'kind':'wait'},'beliefs':[]}
     return ({'actors':replies} if mode=='ultra' else next(iter(replies.values()))),{}
    w=self.make(d,FastWorld,offline=False,mode=mode,model_client=provider)
    r=self.say(w,'你叫什么名字？')
    self.assertIn(w.kernel.state()['actors']['b']['name'],self.assert_pair(w,r,'你叫什么名字？'))
    self.assertTrue(captured)
    self.assertEqual(sum(p.get('pending_speech') is not None for p in captured),1)
    self.assertEqual(len([c for c in r['calls'] if c['route']=='ultra' or c['route']=='b']),1)
 def test_sleeping_or_unreachable_never_invents_reply_and_old_history_replay(self):
  with tempfile.TemporaryDirectory() as d:
   w=self.make(d,offline=True)
   # Old-style committed history retained byte-equivalent; no new packet
   # field or reply added when old rows are replayed.
   w.kernel.step(lambda p:{'action':{'kind':'say','targets':['b'],'text':'旧原话'} if p['actor']=='a' else {'kind':'wait'},'beliefs':[]},force_actor='a')
   old=w.kernel.records()
   w.kernel.step(lambda p:{'action':{'kind':'rest'},'beliefs':[]},force_actor='b')
   w.kernel.schedule(w.kernel.state()['time'],'a','合成提醒，早于对方自然起床')
   r=self.say(w)
   self.assertFalse(any(x['actor']=='b' and x['action']['kind']=='say' for x in r['results']))
   outcome=dialogue_outcomes(w.kernel,'a',r['before'],r['through']);self.assertEqual(len(outcome),1)
   self.assertEqual(outcome[0]['status'],'sleeping');self.assertIn('正在休息',outcome[0]['text'])
   self.assertEqual(dialogue_outcomes(w.kernel,'a',r['before'],r['through']),outcome)
   self.assertEqual(old,w.kernel.records()[:len(old)])
   before=w.kernel.records()
   with self.assertRaises(ValueError):self.say(w,target='c')
   self.assertEqual(before,w.kernel.records())
   self.assertTrue(conservation(w.kernel.verify()['civilization'])['ok'])
 def test_offline_topic_and_unknown_not_fabricated(self):
  with tempfile.TemporaryDirectory() as d:
   w=self.make(d,offline=True)
   # NPC name is real; jobs/knowledge reply either known or honest unclear.
   for question in ('你叫什么名字？','你是什么身份？','这里是什么地方？','附近有什么工作？','今天皇帝私下做了什么？'):
    report=self.say(w,question)
    text=self.assert_pair(w,report,question)
    if '皇帝' in question:self.assertIn('不清楚',text)
    if '身份' in question:self.assertIn(w.kernel.state()['actors']['b']['occupation'],text)
   self.assertFalse(w.calls)

if __name__=='__main__':unittest.main(verbosity=2)
