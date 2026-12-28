"""Native long-stage actual mobile entry, injected non-network provider only."""
import json,os,sys,tempfile,unittest,uuid
from pathlib import Path
from contextlib import closing
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[os.environ['TW_TEST_PACKAGE_ROOT']] if 'TW_TEST_PACKAGE_ROOT' in os.environ else [str(ROOT/'mobile_integration/assets'),str(ROOT/'lite_engine'),str(ROOT)]
import mobile
from genesis_system import propose,initialize
from performance import FastWorld
from engine import civilization

class NativeStageFlow(unittest.TestCase):
 def setUp(self):
  td=tempfile.TemporaryDirectory();self.addCleanup(td.cleanup);self.root=Path(td.name)
  self.addCleanup(mobile.WORLD_POOL.close)
  self.calls=[];self.fail_at=None
  self.block=patch('lite.open_model',side_effect=AssertionError('live provider forbidden in native stage QA'));self.block.start();self.addCleanup(self.block.stop)
 def q(self,op,**kw):return mobile.handle({'root':str(self.root),'op':op,**kw})
 def setup_world(self,family,subgenre,paid=False,stimulus=False):
  i=uuid.uuid4().hex
  m=propose('合成阶段测试',{'family':family,'subgenre':subgenre,'seed':4,'system':False})
  sc=m['scenario'];c=sc['civilization'];place=sc['world_state']['positions']['a']
  other=next(k for k in sc['world_state']['places'] if k!=place)
  for a in sc['actors']:
   if a!='a':sc['world_state']['positions'][a]=other
  topic=next(iter(c['progression']['courses']));resource=next(iter(c['progression']['courses'][topic]['input']))
  c['knowledge'].setdefault('a',{})[topic]=180;c['inventories']['a'][resource]=4
  with closing(FastWorld(self.root/(i+'.sqlite'),offline=True)) as w:
   initialize(w,m,confirmed=True)
   if paid:w.step('a',{'kind':'civ_practice','topic':topic},expected_revision=w.kernel.revision())
   if stimulus:w.kernel.schedule(w.view('a')['time'],'a','有一件新事需要你决定。')
  r=self.q('read',id=i);r=self.q('narrative_mode',id=i,revision=r['revision'],mode='native')
  return i,topic,resource,r
 def snapshot(self,i,res):
  with closing(FastWorld(self.root/(i+'.sqlite'),offline=True)) as w:
   self.assertTrue(civilization.conservation(w.kernel.verify()['civilization'])['ok'])
   return w.kernel.records(),w.view('a')['civilization']['inventory'].get(res,0)
 def provider(self,inst,p,limit):
  self.assertEqual(p['schema'],'tw.ane.native_scene/1')
  self.calls.append(p)
  self.assertNotIn('SYNTHETIC_NATIVE_ONLY',str(p))
  if self.fail_at==len(self.calls):return {'prose':'不能写入的伪造状态','actors':{},'assertions':[{'key':'cash','value':999999999}]},{}
  kind=p['action']['kind'];description='你按已经确认的计划开始这一段练习。' if kind=='civ_practice' else '你继续专心练习。'
  return {'prose':description+'（合成段落'+str(len(self.calls))+'）',
          'actors':{a:{'action':{'kind':'wait'},'beliefs':[]} for a in p['actors']},'new_facts':[],'assertions':[]},{}
 def live(self,**kw):return dict(online=True,key='SYNTHETIC_NATIVE_ONLY',model='deepseek-flash',**kw)
 def preview(self,i,r,topic):return self.q('practice_goal_preview',id=i,revision=r['revision'],topic=topic)['token']
 def assert_span(self,i,r,before):
  rows=self.snapshot(i,self.resource)[0];new=rows[len(before):]
  self.assertEqual(rows[:len(before)],before)
  self.assertTrue(new and all(x['kind']=='batch' and x.get('native_scene') for x in new))
  text='\n\n'.join(x['native_scene']['prose'] for x in new)
  self.assertEqual(r['text'],text);self.assertEqual(r['chapter_after'],len(before));self.assertEqual(r['chapter_through'],len(rows))
  history=self.q('history',id=i,end=r['revision'])
  self.assertEqual(history['lines'][-1],text)
  self.assertEqual(sum(line.count('合成段落') for line in history['lines']),len(new))
  reread=self.q('read',id=i);self.assertEqual(reread['text'],text);self.assertEqual(reread['advance'],r['advance'])
  return rows
 def run_stage(self,family,subgenre,paid):
  i,topic,self.resource,r=self.setup_world(family,subgenre,paid)
  before,initial=self.snapshot(i,self.resource);preview=self.q('practice_goal_preview',id=i,revision=r['revision'],topic=topic)
  token=preview['token']
  with patch.object(mobile,'Meter',return_value=self.provider):
   with self.assertRaises(ValueError):self.q('act',id=i,revision=r['revision'],practice_goal_token=token,**self.live())
   self.assertEqual(self.calls,[]);self.assertEqual(self.snapshot(i,self.resource),(before,initial))
   done=self.q('act',id=i,revision=r['revision'],practice_goal_token=token,confirmed=True,**self.live())
   calls=len(self.calls);self.assertLessEqual(calls,4);self.assertGreater(calls,1)
   self.assertEqual(done['advance']['model_batches'],calls)
   self.assertEqual(done['advance']['calls'],calls)
   rows=self.assert_span(i,done,before)
   self.assertEqual(len(rows)-len(before),calls)
   g=done['advance']['practice_goal'];self.assertEqual(g['authorized_new_sessions'],preview['goal']['max_new_sessions'])
   self.assertLessEqual(g['new_sessions'],g['authorized_new_sessions'])
   self.assertEqual(initial-self.snapshot(i,self.resource)[1],g['new_sessions'])
   with self.assertRaises(ValueError):self.q('act',id=i,revision=done['revision'],practice_goal_token=token,confirmed=True,**self.live())
   self.assertEqual(len(self.calls),calls)
  mobile.WORLD_POOL.evict(self.root/(i+'.sqlite'))
  self.assertEqual(self.q('read',id=i)['text'],done['text'])
  restore=self.q('backup_import',content=self.q('backup_export',id=i)['content'])['id']
  self.assertEqual(self.snapshot(restore,self.resource),self.snapshot(i,self.resource))
  print(f'Native stage {family}/{subgenre}: {calls} real batches, {g["new_sessions"]} new material-paid sessions, {done["advance"]["stop_reason"]}; exact reopen/re-export')
 def test_cultivation_fresh(self):self.run_stage('东方仙侠','凡人修仙',False)
 def test_science_paid_session(self):self.run_stage('科幻','科技发展',True)
 def test_failure_second_batch_retains_first_and_does_not_retry(self):
  i,topic,self.resource,r=self.setup_world('东方仙侠','凡人修仙')
  before,initial=self.snapshot(i,self.resource);token=self.preview(i,r,topic);self.fail_at=2
  with patch.object(mobile,'Meter',return_value=self.provider):
   done=self.q('act',id=i,revision=r['revision'],practice_goal_token=token,confirmed=True,**self.live())
  self.assertEqual(done['advance']['stop_reason'],'provider_failure')
  self.assertEqual(done['advance']['batches'],1);self.assertEqual(done['advance']['calls'],2)
  self.assertEqual(len(self.calls),2);self.assertEqual(self.snapshot(i,self.resource)[1],initial-1)
  self.assertTrue(done['advance']['practice_goal']['active']);self.assert_span(i,done,before)
 def test_cancel_after_commit_preserves_paid_session_and_prose(self):
  i,topic,self.resource,r=self.setup_world('东方仙侠','凡人修仙')
  before,initial=self.snapshot(i,self.resource);token=self.preview(i,r,topic);flag=[False]
  def sink(raw):
   if json.loads(raw).get('stage')=='committed':flag[0]=True
  with patch.object(mobile,'Meter',return_value=self.provider):
   done=mobile.handle({'root':str(self.root),'op':'act','id':i,'revision':r['revision'],'practice_goal_token':token,'confirmed':True,**self.live()},
                      events=mobile.RequestEvents(sink,lambda:flag[0]))
  self.assertEqual(done['advance']['stop_reason'],'cancelled')
  self.assertEqual(done['advance']['batches'],1);self.assertEqual(len(self.calls),1)
  self.assertTrue(done['advance']['practice_goal']['active']);self.assertEqual(self.snapshot(i,self.resource)[1],initial-1)
  self.assert_span(i,done,before)
 def test_first_failure_leaves_world_and_inventory_untouched(self):
  i,topic,self.resource,r=self.setup_world('东方仙侠','凡人修仙')
  before,initial=self.snapshot(i,self.resource);token=self.preview(i,r,topic)
  self.fail_at=1
  with patch.object(mobile,'Meter',return_value=self.provider):
   with self.assertRaises(ValueError):self.q('act',id=i,revision=r['revision'],practice_goal_token=token,confirmed=True,**self.live())
  self.assertEqual(self.snapshot(i,self.resource),(before,initial));self.assertEqual(len(self.calls),1)
 def test_stimulus_before_spend_stops_at_new_decision(self):
  i,topic,self.resource,r=self.setup_world('东方仙侠','凡人修仙',stimulus=True)
  before,initial=self.snapshot(i,self.resource);token=self.preview(i,r,topic)
  with patch.object(mobile,'Meter',return_value=self.provider):
   done=self.q('act',id=i,revision=r['revision'],practice_goal_token=token,confirmed=True,**self.live())
  self.assertEqual(done['advance']['stop_reason'],'new_event')
  self.assertEqual(done['advance']['practice_goal']['new_sessions'],0)
  self.assertEqual(self.snapshot(i,self.resource)[1],initial)
  self.assertEqual(len(self.calls),1);self.assertEqual(self.calls[0]['action']['kind'],'wait');self.assert_span(i,done,before)
if __name__=='__main__':unittest.main(verbosity=2)
