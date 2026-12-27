"""Private synthetic dispatch/settlement and real metering integration.
No real provider credentials or online requests. Transport timing is separately
covered by Lite/ANE/advisor loopback SSE tests."""
import os,sys,json,tempfile,unittest,threading
from pathlib import Path
from unittest.mock import patch
base=Path(__file__).resolve().parents[1]
sys.path[:0]=[os.environ['TW_TEST_PACKAGE_ROOT']] if 'TW_TEST_PACKAGE_ROOT' in os.environ else [str(base/'assets'),str(base.parent),str(base.parent/'lite_engine')]
import mobile
from lite import StreamFailure
from ane_engine.longform import GEN
USAGE={'prompt_tokens':40,'prompt_cache_hit_tokens':20,'prompt_cache_miss_tokens':20,'completion_tokens':12,'total_tokens':52}
KEY='SYNTHETIC_STREAM_FIXTURE_ONLY'
class BridgeTests(unittest.TestCase):
 def setUp(self):
  d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup);self.root=Path(d.name);self.events=[];self.stop=threading.Event()
 def q(self,op,emit=False,ok=True,**kw):
  raw=json.dumps(dict(root=str(self.root),op=op,**kw),ensure_ascii=False)
  r=json.loads(mobile.dispatch(raw,self.observe if emit else None,self.stop.is_set if emit else None))
  self.assertEqual(r['ok'],ok,r)
  return r.get('data',r)
 def observe(self,event):self.events.append(json.loads(event))
 def new(self,**kw):
  p=self.q('preview',source='真实回调合成世界',config={'family':'都市日常','character':{'name':'林七'}})
  return self.q('create',token=p['token'],mode='ultra',**kw)['id']
 def strict(self,i,p,n):
  self.assertNotIn(KEY,str(p))
  return {'actors':{aid:{'action':{'kind':'wait'},'beliefs':[]} for aid in p}},USAGE
 def body(self,p):
  facts=[f for f in p['facts'] if f['id'] in p['current_ref_ids']]
  if p.get('opening'):
   facts += [f for f in p['facts'] if f.get('kind') in ('location','place','own_identity','time','identity','visible_people','nearby')]
  rows=[];seen=set()
  for f in facts:
   if f['id'] in seen:continue
   seen.add(f['id']);text=f['text']+('{{Q:'+f['id']+'}}' if 'quote' in f else '')
   if text.strip():rows.append(dict(refs=[f['id']],text=text))
  self.assertTrue(rows);return rows
 def provider(self,i,p,n,on_delta=None,cancel=None):
  self.assertTrue(i.startswith('你是小说叙述编辑，不是人物代理或世界导演。'));self.assertIn('facts',p);self.assertIn('current_ref_ids',p);self.assertNotIn(KEY,str(p));self.assertTrue(callable(on_delta))
  rows=self.body(p);wire=json.dumps({'paragraphs':rows},ensure_ascii=False)
  for k in range(0,len(wire),11):on_delta(wire[k:k+11])
  return {'content':wire,'finish_reason':'stop'},USAGE
 def test_real_offline_commit_and_submitted_bubble_recovery(self):
  wid=self.new();before=self.q('read',id=wid)
  word='已确认行动计划：\n• 等待\n• 休息'
  after=self.q('act',emit=True,id=wid,revision=before['revision'],intent='等待',display_words=word)
  phases=[e for e in self.events if e['type']=='phase']
  self.assertEqual([e['stage'] for e in phases],['settling','committed'])
  self.assertEqual(phases[1]['revision'],after['revision'])
  self.assertGreater(after['worldtime'],before['worldtime'])
  self.assertEqual(after['submission'],word);self.assertEqual(self.q('read',id=wid)['submission'],word)
  self.assertEqual(after['usage']['calls'],0)
  self.q('act',ok=False,id=wid,revision=before['revision'],intent='等待',display_words='不能重复')
  self.assertEqual(self.q('read',id=wid)['revision'],after['revision'])
 def test_pre_cancel_never_acts_or_bills(self):
  wid=self.new();before=self.q('read',id=wid);self.events.clear();self.stop.set()
  with patch.object(mobile.DeepSeek,'__call__',side_effect=AssertionError('cancelled strict request')):
   result=self.q('act',emit=True,ok=False,id=wid,revision=before['revision'],intent='等待',online=True,key=KEY)
  self.assertIn('停止',result['message']);after=self.q('read',id=wid)
  self.assertEqual(before['revision'],after['revision']);self.assertEqual(after['usage']['calls'],0);self.assertEqual(self.events,[])
 def test_opening_stream_after_creation_and_cached(self):
  with patch.object(mobile.DeepSeek,'presentation_stream',side_effect=self.provider) as f,patch.object(mobile.DeepSeek,'__call__',side_effect=AssertionError('no strict opening')):
   wid=self.new(emit=True,online=True,key=KEY,write_opening=True)
   self.assertEqual(f.call_count,1)
   result=self.q('read',id=wid)
   self.assertEqual(f.call_count,1)
  types=[e['type'] for e in self.events]
  self.assertIn('paragraph',types)
  self.assertEqual(types[-1],'final');self.assertEqual(self.events[1]['stage'],'world_created')
  self.assertEqual(result['usage']['calls'],1)
  self.assertEqual(result['episode']['stream_status'],'live');self.assertTrue(result['text'])
  self.assertNotIn(KEY,str(self.events))
 def test_post_commit_cancel_preserves_record_no_duplicate_charge(self):
  wid=self.new();b=self.q('read',id=wid);name=b['people'][0]['name']
  def partial(i,p,n,on_delta=None,cancel=None):
   raw='{"paragraphs":['+json.dumps(self.body(p)[0],ensure_ascii=False)
   on_delta(raw);self.stop.set()
   raise StreamFailure(USAGE,'provider_cancelled','NEVER_EXPOSE_UNSAFE_PARTIAL')
  with patch.object(mobile.DeepSeek,'__call__',side_effect=self.strict) as strict,patch.object(mobile.DeepSeek,'presentation_stream',side_effect=partial) as pres:
   r=self.q('act',emit=True,id=wid,revision=b['revision'],intent='对'+name+'说：我想先了解情况。',display_words='合成测试输入',online=True,key=KEY)
   self.assertEqual((strict.call_count,pres.call_count),(1,1))
   self.assertTrue(r['episode']['stream_cancelled'],r['episode'])
   self.assertGreater(r['revision'],b['revision'])
   self.assertEqual(r['usage']['calls'],2)
   read=self.q('read',id=wid)
   self.assertEqual(read['text'],r['text']);self.assertEqual(read['submission'],'合成测试输入')
   self.assertEqual((strict.call_count,pres.call_count),(1,1));self.assertEqual(read['usage']['calls'],2)
  self.assertIn('committed',[e.get('stage') for e in self.events])
  self.assertNotIn('NEVER_EXPOSE_UNSAFE_PARTIAL',str(self.events)+str(r))
 def test_receiver_exception_cannot_rollback_real_action(self):
  wid=self.new();b=self.q('read',id=wid)
  def broken(_):raise RuntimeError('fixture callback detached')
  raw=json.loads(mobile.dispatch(json.dumps(dict(op='act',root=str(self.root),id=wid,revision=b['revision'],intent='等待')),broken))
  self.assertTrue(raw['ok'],raw);self.assertGreater(raw['data']['revision'],b['revision'])
if __name__=='__main__':unittest.main(verbosity=2)
