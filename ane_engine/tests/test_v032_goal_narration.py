"""Actual V032 stage-goal backend + ANE intent/result boundary.

Run on the integrated V032 backend. Older independent engine worktrees
skip explicitly; the V032 integration validation invokes the actual backend.
"""
import inspect,json,tempfile,unittest
from pathlib import Path
from ane_engine import Studio,Settings
from ane_engine.longform import render_episode
from genesis_system import propose,initialize
from performance import FastWorld
from auto_advance import advance

class GoalNarrationTests(unittest.TestCase):
 def setUp(self):
  if 'until_stage' not in inspect.signature(advance).parameters:self.skipTest('requires actual V032 goal-advance backend')
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.p=Path(self.tmp.name)
  self.reader=Studio(self.p/'reader.sqlite');self.addCleanup(self.reader.close)
  self.st=Settings(perspective='第三人称限知',psychology='关闭')
 def build(self,materials):
  m=propose('合成V032阶段目标叙事验收',{'family':'东方仙侠','subgenre':'凡人修仙','seed':4,'system':False,'character':{'name':'顾实','identity':'宗门杂役'}})
  sc=m['scenario'];c=sc['civilization'];place=sc['world_state']['positions']['a']
  other=next(k for k in sc['world_state']['places'] if k!=place)
  for a in sc['actors']:
   if a!='a':sc['world_state']['positions'][a]=other
  topic=next(iter(c['progression']['courses']));self.material=next(iter(c['progression']['courses'][topic]['input']))
  c['knowledge'].setdefault('a',{})[topic]=180;c['inventories']['a'][self.material]=materials
  w=FastWorld(self.p/'w.sqlite',mode='multi',offline=True);self.addCleanup(w.close);initialize(w,m,confirmed=True)
  return w,topic
 def check_narration(self,w,report,expected,new_sessions):
  actual=w.kernel.verify();prior=w.kernel.records();seen=[];events=[]
  class Provider:
   def presentation_stream(_,i,p,l,on_delta=None,cancel=None):
    seen.append(p)
    facts=[f for f in p['facts'] if f['phase']=='current']
    ps=[{'refs':[f['id']],'text':f['text']+('{{Q:'+f['id']+'}}' if 'quote' in f else '')} for f in facts]
    self.assertEqual(sum(f['kind']=='civ_practice' for f in facts),new_sessions)
    r=[f for f in facts if f['kind']=='practice_result'];self.assertTrue(r)
    self.assertTrue(any(str(expected) in f['text'] for f in r))
    ps.append({'refs':[r[-1]['id']],'text':'顾实成功突破到筑基期。'})
    raw=json.dumps({'paragraphs':ps},ensure_ascii=False);on_delta(raw)
    return {'content':raw,'finish_reason':'stop'},{}
  result=render_episode(self.reader,w.kernel,'goal','reader','a',after=report['before'],through=report['through'],provider=Provider(),settings=self.st,on_stream=events.append)
  self.assertEqual(len(seen),1);self.assertEqual(result['provider_calls'],1)
  self.assertIn(str(expected),result['text']);self.assertNotIn('成功突破到筑基期',result['text']);self.assertNotIn('成功突破到筑基期',str(events))
  self.assertTrue(any(x['reason']=='unsupported_transition' for x in result['rejected_paragraphs']))
  self.assertEqual(w.kernel.records(),prior);self.assertEqual(w.kernel.verify(),actual)
  print('V032 goal actual',report['stop_reason'],'new_sessions',new_sessions,'understanding',expected,'span',report['before'],report['through'],'provider_calls',result['provider_calls'])
 def test_already_paid_resource_stop_and_no_unearned_breakthrough(self):
  from auto_advance import practice_preview
  w,topic=self.build(1);w.step('a',{'kind':'civ_practice','topic':topic});paid=w.kernel.revision()
  self.assertEqual(w.view('a')['civilization']['inventory'][self.material],0)
  preview=practice_preview(w.view('a'),topic);self.assertEqual(preview['action'],{'kind':'wait'});self.assertTrue(preview['already_paid_session'])
  report=advance(w,'a',preview['action'],paid,until_stage=True)
  self.assertEqual(report['stop_reason'],'resource_limit');self.assertEqual(report['practice_completed'],1)
  self.assertEqual(w.view('a')['civilization']['knowledge'][topic]['understanding'],290);self.assertEqual(w.view('a')['civilization']['inventory'][self.material],0)
  self.check_narration(w,report,290,0)
 def test_actual_next_stage_and_new_session_only_once(self):
  from auto_advance import practice_preview
  w,topic=self.build(4);w.step('a',{'kind':'civ_practice','topic':topic});paid=w.kernel.revision()
  preview=practice_preview(w.view('a'),topic)
  report=advance(w,'a',preview['action'],paid,until_stage=True)
  self.assertEqual(report['stop_reason'],'target_reached');self.assertEqual(report['practice_completed'],2);self.assertEqual(report['practice_goal']['new_sessions'],1)
  self.assertEqual(w.view('a')['civilization']['knowledge'][topic]['understanding'],400);self.assertEqual(w.view('a')['civilization']['inventory'][self.material],2)
  self.check_narration(w,report,400,1)
 def test_real_external_interrupt_only_before_first_material_charge(self):
  w,topic=self.build(4);w.kernel.schedule(0,'a','来客先提出了一件需要本人决定的事情。')
  rev=w.kernel.revision();report=advance(w,'a',{'kind':'civ_practice','topic':topic},rev,until_stage=True)
  self.assertEqual(report['stop_reason'],'new_event');self.assertEqual(report['practice_goal']['new_sessions'],0)
  self.assertEqual(w.view('a')['civilization']['inventory'][self.material],4)
  prior=w.kernel.records();r=render_episode(self.reader,w.kernel,'goal','reader','a',after=report['before'],through=report['through'],provider=None,settings=self.st)
  self.assertIn('来客先提出了一件需要本人决定的事情。',r['text']);self.assertNotIn('通过验证',r['text']);self.assertEqual(r['provider_calls'],0);self.assertEqual(w.kernel.records(),prior)

if __name__=='__main__':unittest.main()
