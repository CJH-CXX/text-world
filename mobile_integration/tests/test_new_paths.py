"""End-to-end bridge tests using the actual M9 ledger and a local synthetic wire provider.
These tests make zero network requests and do not stand in for a DeepSeek quality benchmark.
"""
import importlib.util,json,sys,tempfile,unittest,os
from pathlib import Path
from unittest.mock import patch
base=Path(__file__).resolve().parents[1]; sys.path[:0]=[os.environ['TW_TEST_PACKAGE_ROOT']] if 'TW_TEST_PACKAGE_ROOT' in os.environ else [str(base/'assets'),str(base.parent),str(base.parent/'lite_engine')]
import mobile
from lite import LiteWorld

def fixture():
 x=base.parent/'genesis_system/tests/test_structured.py'
 spec=importlib.util.spec_from_file_location('demo_structured_fixtures',x);m=importlib.util.module_from_spec(spec);prev=sys.path[:]
 try:spec.loader.exec_module(m);return m.fixture()
 finally:sys.path[:]=prev
class Paths(unittest.TestCase):
 def setUp(self):
  t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.d=Path(t.name)
  presentation=patch.object(mobile.DeepSeek,'presentation',lambda provider,i,p,n:provider(i,p,n));presentation.start();self.addCleanup(presentation.stop)
 def q(self,op,**v):return mobile.handle(dict(root=str(self.d),op=op,**v))
 def new(self):
  p=self.q('preview',source='一座小城',config={'family':'都市日常'});self.assertEqual(p['generator'],'本机规则候选 · 无模型请求')
  i=self.q('create',token=p['token'],mode='ultra')['id'];return i,self.q('read',id=i)
 def live(self,**v):return dict(online=True,key='LOCAL_UNIT_TEST_ONLY',model='deepseek-flash',daily_limit=5,**v)
 def test_model_genesis_manual_confirm_and_meter(self):
  req=self.live(engine='model',source='2101年，白港准备迎接冬季。三年前堤岸受损。仓管员私下发现旧账。',config={'family':'科幻','subgenre':'人工智能','character':{'name':'林岫','age':24}})
  with patch.object(mobile.DeepSeek,'__call__',return_value=(fixture(),{'prompt_tokens':14,'completion_tokens':23})) as cb:
   p=self.q('preview',**req);self.assertEqual(cb.call_count,1)
  self.assertEqual(len(p['details']['people']),5);self.assertNotIn('knowledge',json.dumps(p['details']))
  self.assertEqual(self.q('shelf')['worlds'],[]);i=self.q('create',token=p['token'],mode='multi')['id']
  self.assertEqual(self.q('read',id=i)['mode'],'multi');self.assertEqual(self.q('usage')['calls'],1)
  self.assertEqual(self.q('usage')['output'],23)
 def test_model_failure_never_fabricates_candidate(self):
  req=self.live(engine='model',source='候选测试',config={})
  with patch.object(mobile.DeepSeek,'__call__',side_effect=ValueError('Synthetic no server')):
   with self.assertRaises(ValueError):self.q('preview',**req)
  self.assertEqual(self.q('usage')['unconfirmed'],1);self.assertEqual(self.q('shelf')['worlds'],[])
 def test_confirm_selected_only_and_factual_fallback(self):
  i,r=self.new();rev=r['revision']
  def callback(provider,instr,pk,n):
   c=next(x for x in pk['candidates'] if x['action']['kind']=='wait')
   return {'status':'proposal','options':[{'id':c['id'],'args':{}}]},{'total_tokens':4}
  with patch.object(mobile.DeepSeek,'__call__',callback):
   prop=self.q('propose_action',**self.live(id=i,revision=rev,intent='我想先不动，过会再看情况。'))
  self.assertEqual(len(prop['options']),1);self.assertEqual(self.q('read',id=i)['revision'],rev)
  r=self.q('act',id=i,revision=rev,proposal_token=prop['token'],index=0);self.assertEqual(r['revision'],rev+1)
  with self.assertRaises(ValueError):self.q('act',id=i,revision=r['revision'],proposal_token=prop['token'],index=0)
  # Use guaranteed focal event; timeline and state remain unchanged during optional styling.
  r=self.q('act',id=i,revision=r['revision'],intent='取水')
  with patch.object(mobile.DeepSeek,'__call__',return_value=({'paragraphs':[{'refs':['invented'],'text':'无来源的故事'}]},{})):
   lit=self.q('literary',**self.live(id=i,revision=r['revision']))
  self.assertEqual(lit['literary_status'],'fallback');self.assertNotIn('无来源的故事',lit['text']);self.assertEqual(self.q('read',id=i)['revision'],r['revision'])
 def test_system_contribution_not_for_ordinary_transfers(self):
  from intent import action_catalogue
  p=self.q('preview',source='系统接口账本测试',config={'family':'东方仙侠','subgenre':'宗门收徒','system':True})
  identifier=self.q('create',token=p['token'],mode='ultra')['id'];r=self.q('read',id=identifier)
  r=self.q('act',id=identifier,revision=r['revision'],intent='取水')
  r=self.q('system',id=identifier,request='proofcredit',operation='claim',item='first_water',revision=r['revision'])
  from contextlib import closing
  with closing(LiteWorld(str(self.d/(identifier+'.sqlite')),offline=True)) as w:
   packet=w.view('a');self.assertEqual(packet['civilization']['inventory']['tw_merit'],4)
   for rec in action_catalogue(packet):
    self.assertNotIn('tw_merit',json.dumps(rec,ensure_ascii=False))
  r=self.q('system',id=identifier,request='proofspend',operation='buy',item='ration',revision=r['revision'])
  with closing(LiteWorld(str(self.d/(identifier+'.sqlite')),offline=True)) as w:self.assertEqual(w.view('a')['civilization']['inventory']['tw_merit'],2)
 def test_clarification_and_unverified_offline(self):
  i,r=self.new();req=dict(id=i,revision=r['revision'],intent='做一件事')
  with self.assertRaises(ValueError):self.q('propose_action',**req)
  with patch.object(mobile.DeepSeek,'__call__',return_value=({'status':'clarify','options':[]},{})):
   p=self.q('propose_action',**self.live(**req))
  self.assertEqual(p['status'],'clarify');self.assertEqual(p['token'],'');self.assertEqual(self.q('read',id=i)['revision'],r['revision'])
if __name__=='__main__':unittest.main(verbosity=2)
