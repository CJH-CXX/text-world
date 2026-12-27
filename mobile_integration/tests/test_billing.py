"""Real SQLite tests; no provider or network."""
import concurrent.futures,sqlite3,sys,tempfile,unittest,os
from pathlib import Path
from unittest import mock
sys.path.insert(0,os.environ.get('TW_TEST_PACKAGE_ROOT',str(Path(__file__).resolve().parents[1]/'assets')))
import billing as b
class Billing(unittest.TestCase):
 def setUp(self):
  self.d=tempfile.TemporaryDirectory();self.root=Path(self.d.name)
  self.clock=mock.patch.object(b,'_stamp',return_value='2026-12-28T10:00:00+08:00');self.clock.start()
  self.day=mock.patch.object(b,'_today',return_value='2026-12-28');self.day.start()
 def tearDown(self):self.day.stop();self.clock.stop();self.d.cleanup()
 def reserve(self,turn='t',inp=1000,out=1000,model='deepseek-flash'):
  return b.reserve(self.root,model,turn,inp,out)
 def usage(self,hit=800,miss=200,out=200):return dict(prompt_tokens=hit+miss,prompt_cache_hit_tokens=hit,prompt_cache_miss_tokens=miss,completion_tokens=out)
 def total(self):return b.totals(self.root)
 def config(self,**kwargs):return b.set_budget(self.root,kwargs)
 def test_exact_split_and_range(self):
  self.assertEqual(b.budget_settings(self.root)['daily_yuan'],'0');r=self.reserve();t=self.total()
  self.assertEqual(t['held_yuan'],'0.01');self.assertIsNone(t['estimated_yuan']);self.assertIsNone(t['input'])
  b.settle(self.root,r,self.usage());t=self.total()
  self.assertEqual((t['input'],t['hit'],t['miss'],t['output']),(1000,800,200,200))
  self.assertEqual((t['estimated_low_yuan'],t['estimated_high_yuan']),('0.001016','0.002032'))
  self.assertEqual(t['held_yuan'],'0');self.assertEqual(t['unconfirmed'],0);self.assertTrue(t['cost_is_estimate'])
 def test_proven_offpeak_and_uncertain_crossing(self):
  with mock.patch.object(b,'_stamp',return_value='2026-12-28T02:00:00+08:00'):
   r=self.reserve();self.assertEqual(self.total()['held_yuan'],'0.01')
   b.settle(self.root,r,self.usage());self.assertEqual(self.total()['estimated_yuan'],'0.001016')
  with mock.patch.object(b,'_stamp',return_value='2026-12-28T08:59:59+08:00'):r2=self.reserve('2')
  with mock.patch.object(b,'_stamp',return_value='2026-12-28T09:00:01+08:00'):b.settle(self.root,r2,self.usage())
  t=self.total();self.assertEqual(t['estimated_low_yuan'],'0.002032');self.assertEqual(t['estimated_high_yuan'],'0.003048')
 def test_daily_release_after_confirm(self):
  self.config(daily_yuan='0.01');r=self.reserve()
  with self.assertRaises(b.BudgetError):self.reserve('t2')
  b.settle(self.root,r,self.usage(hit=1000,miss=0,out=0))
  self.assertEqual(self.total()['exposure_yuan'],'0.00004');self.reserve('t2',1000,500)
  self.assertEqual(self.total()['calls'],2)
 def test_per_turn_and_unlimited_0(self):
  self.config(turn_yuan='0.01',daily_yuan='0');self.reserve()
  with self.assertRaises(b.BudgetError):self.reserve()
  self.reserve('distinct');self.config(turn_yuan='0')
  for _ in range(205):self.reserve('same',1,1)
  self.assertEqual(self.total()['calls'],207)
 def test_parallel_no_race(self):
  self.config(daily_yuan='0.05',turn_yuan='0.03')
  def call(i):
   try:return self.reserve()
   except b.BudgetError:return None
  with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:refs=list(pool.map(call,range(24)))
  self.assertEqual(sum(x is not None for x in refs),3);self.assertEqual(self.total()['held_yuan'],'0.03')
  self.reserve('other');self.reserve('other')
  with self.assertRaises(b.BudgetError):self.reserve('third')
  self.assertEqual(self.total()['held_yuan'],'0.05')
 def test_failure_partial_hold_and_late_reconciliation(self):
  self.config(daily_yuan='0.01');r=self.reserve();b.settle(self.root,r,None)
  self.assertIsNone(self.total()['estimated_yuan']);self.assertEqual(self.total()['held_yuan'],'0.01')
  b.settle(self.root,r,{'prompt_tokens':1000,'completion_tokens':200});t=self.total()
  self.assertEqual(t['input'],1000);self.assertIsNone(t['hit']);self.assertEqual(t['unconfirmed'],1)
  self.assertIsNone(t['estimated_yuan']);self.assertEqual(t['held_yuan'],'0.01')
  with self.assertRaises(b.BudgetError):self.reserve('other')
  b.settle(self.root,r,self.usage());self.assertEqual(self.total()['held_yuan'],'0')
  b.settle(self.root,r,self.usage())
  with self.assertRaises(b.BudgetError):b.settle(self.root,r,self.usage(out=201))
 def test_custom_exact_prices_snapshot(self):
  self.config(tariff='custom',custom_model='my-model',hit_per_m='0.003',miss_per_m='1.234',out_per_m='2.345')
  r=self.reserve(model='my-model');self.assertEqual(self.total()['held_yuan'],'0.003579')
  self.config(out_per_m='100');b.settle(self.root,r,self.usage(hit=1,miss=1,out=1));self.assertEqual(self.total()['estimated_yuan'],'0.000003582')
  with self.assertRaises(b.BudgetError):self.reserve(model='deepseek-flash')
  for invalid in ('-1','NaN','1e-3','0.00001',1.2):
   with self.assertRaises(b.BudgetError):self.config(out_per_m=invalid)
 def test_model_price_requires_verification(self):
  with self.assertRaises(b.BudgetError):self.reserve(model='unverified-model')
  self.assertEqual(self.total()['calls'],0)
  r=self.reserve(model='deepseek-v4-pro');self.assertEqual(self.total()['held_yuan'],'0.036')
  b.settle(self.root,r,self.usage(hit=1000,miss=0,out=1000))
  self.assertEqual(self.total()['estimated_low_yuan'],'0.01365');self.assertEqual(self.total()['estimated_high_yuan'],'0.0273')
 def test_migration_old_records_retained_no_guessed_prices(self):
  with sqlite3.connect(self.root/'usage.db') as c:
   c.execute('CREATE TABLE usage(id INTEGER PRIMARY KEY,day TEXT,status TEXT,input INTEGER,output INTEGER)')
   c.execute("INSERT INTO usage(day,status,input,output) VALUES(?, 'ok',500,20)",(b._today(),))
   c.execute("INSERT INTO usage(day,status) VALUES(?,'unknown')",(b._today(),))
  t=self.total();self.assertEqual((t['calls'],t['input'],t['unconfirmed']),(2,500,2))
  self.assertIsNone(t['estimated_yuan']);self.assertIsNone(t['held_yuan']);self.assertEqual(t['unknown_holds'],2)
  self.config(daily_yuan='1')
  with self.assertRaises(b.BudgetError):self.reserve()
  self.config(daily_yuan='0');self.reserve();self.assertEqual(self.total()['calls'],3)
  with sqlite3.connect(self.root/'usage.db') as c:self.assertEqual(c.execute('SELECT COUNT(*) FROM usage').fetchone()[0],2)
 def test_midnight_turn_spans_days(self):
  self.config(daily_yuan='0.01',turn_yuan='0.01')
  with mock.patch.object(b,'_stamp',return_value='2026-12-27T23:59:59+08:00'),mock.patch.object(b,'_today',return_value='2026-12-27'):
   r=self.reserve('same');self.assertEqual(self.total()['held_yuan'],'0.01')
  with mock.patch.object(b,'_stamp',return_value='2026-12-28T00:00:01+08:00'):
   self.assertEqual(self.total()['calls'],0)
   with self.assertRaises(b.BudgetError):self.reserve('same')
   self.reserve('new');b.settle(self.root,r,self.usage());self.assertEqual(self.total()['held_yuan'],'0.01')
  with mock.patch.object(b,'_today',return_value='2026-12-27'):
   self.assertEqual(self.total()['estimated_yuan'],'0.002032')
 def test_bad_split_and_overrun(self):
  r=self.reserve();b.settle(self.root,r,{'prompt_tokens':10,'completion_tokens':0,'prompt_cache_hit_tokens':1,'prompt_cache_miss_tokens':1})
  self.assertEqual(self.total()['unconfirmed'],1);self.assertEqual(self.total()['held_yuan'],'0.01')
  r=self.reserve('2');b.settle(self.root,r,self.usage(hit=1000,miss=1000,out=2000));self.assertEqual(self.total()['overrun'],1)
  self.config(daily_yuan='100')
  with self.assertRaises(b.BudgetError):self.reserve('3')
if __name__=='__main__':unittest.main()
