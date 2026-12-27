"""Pure local verification at the JNI accounting seam. Nothing is sent to an external API."""
import io,json,os,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
p=Path(__file__).resolve().parents[1]
sys.path[:0]=[os.environ['TW_TEST_PACKAGE_ROOT']] if 'TW_TEST_PACKAGE_ROOT'in os.environ else [str(p/'assets'),str(p.parent),str(p.parent/'lite_engine')]
import mobile,lite
class BudgetBridge(unittest.TestCase):
 def setUp(self):
  t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.d=Path(t.name)
 def q(self,op,**kw):return mobile.handle(dict(op=op,root=str(self.d),**kw))
 def set(self,day,turn):
  return self.q('set_budget',settings={'daily_yuan':day,'turn_yuan':turn,'tariff':'custom','custom_model':'deepseek-flash','hit_per_m':'1','miss_per_m':'2','out_per_m':'3'})
 def test_daily_0_means_unlimited_and_legacy_daily_limit_ignored(self):
  self.set('0','0');client=mobile.Meter(self.d,'SYNTHETIC_NOT_A_KEY','deepseek-flash',turn='turn-a')
  with patch.object(mobile.DeepSeek,'__call__',return_value=({'x':1},{'prompt_tokens':55,'prompt_cache_hit_tokens':25,'prompt_cache_miss_tokens':30,'completion_tokens':11})):
   for i in range(25):client('test',{'number':i},16)
  u=self.q('usage');self.assertEqual((u['calls'],u['input'],u['hit'],u['miss'],u['output']),(25,1375,625,750,275))
 def test_invalid_credential_is_rejected_without_printing_value(self):
  with self.assertRaises(ValueError) as caught:mobile.Meter(self.d,'PRIVATE\nSYNTHETIC')
  self.assertNotIn('PRIVATE',str(caught.exception));self.assertEqual(self.q('usage')['calls'],0)
 def test_small_budget_stops_before_real_provider(self):
  self.set('0.001','0');client=mobile.Meter(self.d,'SYNTHETIC_NOT_A_KEY')
  with patch.object(mobile.DeepSeek,'__call__',side_effect=AssertionError('should not call upstream')) as fn:
   with self.assertRaises(ValueError):client('test',{},12)
   self.assertEqual(fn.call_count,0)
 def test_malformed_response_keeps_actual_usage(self):
  self.set('0','0');client=mobile.Meter(self.d,'SYNTHETIC_NOT_A_KEY')
  response={'choices':[{'finish_reason':'stop','message':{'content':'not json'}}],'usage':{'prompt_tokens':10,'prompt_cache_hit_tokens':3,'prompt_cache_miss_tokens':7,'completion_tokens':2}}
  with patch.object(lite,'open_model',return_value=io.BytesIO(json.dumps(response).encode())):
   with self.assertRaises(lite.ResponseUsageError):client('test',{},12)
  u=self.q('usage');self.assertEqual((u['calls'],u['hit'],u['miss'],u['output']),(1,3,7,2))
 def test_missing_response_not_counted_as_free(self):
  self.set('4','0');client=mobile.Meter(self.d,'SYNTHETIC_NOT_A_KEY')
  with patch.object(mobile.DeepSeek,'__call__',side_effect=TimeoutError):
   with self.assertRaises(TimeoutError):client('test',{},12)
  u=self.q('usage');self.assertGreater(u['unconfirmed'],0);self.assertGreater(float(u['held_yuan']),0)
 def test_advisor_has_a_real_meter_and_never_advances_world(self):
  self.set('0','0');p=self.q('preview',source='公开的雨港',config={'family':'科幻','subgenre':'星际文明','character':{'name':'林川'}})
  i=self.q('create',token=p['token'],mode='ultra')['id'];rr=self.q('read',id=i)
  with self.assertRaises(ValueError):self.q('world_advisor',id=i,question='我在哪里？')
  def response(*args):
   self.assertTrue(args[1]['sources']);return ({'answer':'你可以先看看自己的物品。','refs':[args[1]['sources'][0]['id']]},{'prompt_tokens':10,'prompt_cache_hit_tokens':4,'prompt_cache_miss_tokens':6,'completion_tokens':2})
  with patch.object(mobile.DeepSeek,'__call__',side_effect=response) as send:
   r=self.q('world_advisor',id=i,key='SYNTHETIC_NOT_A_KEY',online=True,question='我能做什么？');self.assertEqual(send.call_count,1)
  self.assertFalse(r['action_executed']);self.assertEqual(len(self.q('advisor_history',id=i)['messages']),2)
  self.assertEqual((r['usage']['calls'],r['usage']['hit'],r['usage']['miss']),(1,4,6))
  after=self.q('read',id=i);self.assertEqual((after['revision'],after['worldtime'],after['panel']),(rr['revision'],rr['worldtime'],rr['panel']))
  self.assertEqual(self.q('advisor_clear',id=i)['messages'],[])
if __name__=='__main__':unittest.main(verbosity=2)

