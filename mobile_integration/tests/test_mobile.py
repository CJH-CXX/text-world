import json,sqlite3,tempfile,unittest,sys,uuid
from pathlib import Path
base=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(base/'assets'),str(base.parent),str(base.parent/'lite_engine')]
import mobile
from lite import LiteWorld
class Flow(unittest.TestCase):
 def setUp(self):
  self.d=tempfile.TemporaryDirectory();self.root=Path(self.d.name)
 def tearDown(self):self.d.cleanup()
 def runop(self,op,**k):return mobile.handle(dict(op=op,root=str(self.root),**k))
 def make(self,f='东方仙侠',sub='宗门收徒',system=True):
  prev=self.runop('preview',source='测试开篇',config=dict(family=f,subgenre=sub,system=system,character={'name':'顾南'}))
  id=self.runop('create',token=prev['token'],mode='ultra')['id']
  self.assertRaises(ValueError,self.runop,'create',token=prev['token'],mode='ultra');return id
 def test_private_offline_world(self):
  id=self.make();p=self.root/(id+'.sqlite')
  w=LiteWorld(p,offline=True);w.kernel.schedule(0,'c','SECRET_ONLY_C');w.close()
  rev=self.runop('read',id=id)['revision']
  for n in range(20):
   r=self.runop('act',id=id,revision=rev,intent='等待');rev=r['revision']
   self.assertNotIn('SECRET_ONLY_C',json.dumps(r,ensure_ascii=False))
  w=LiteWorld(p,offline=True);s=w.kernel.verify();self.assertGreater(len(s['history']['c']),4);w.close()
  self.assertEqual(r['usage']['calls'],0);self.assertTrue(self.runop('shelf')['worlds'])
  r2=self.runop('mode',id=id,mode='multi');self.assertEqual(r2['revision'],rev)
  r3=self.runop('act',id=id,revision=rev,intent='等待');self.assertEqual(r3['mode'],'multi');self.assertGreater(r3['revision'],rev)
  self.assertIn('lines',self.runop('history',id=id))
 def test_ledger(self):
  id=self.make();r=self.runop('read',id=id);rev=r['revision']
  self.assertRaises(ValueError,self.runop,'system',id=id,revision=rev,request='premature',operation='claim',item='first_water')
  r=self.runop('act',id=id,revision=rev,intent='取水');rev=r['revision'];req=dict(id=id,revision=rev,request='claim-1',operation='claim',item='first_water')
  r=self.runop('system',**req);r2=self.runop('system',**req);self.assertEqual(r2['revision'],r['revision'])
  r=self.runop('system',id=id,revision=r['revision'],request='buy-1',operation='buy',item='ration');self.assertTrue(r['panel']['system_enabled'])
  w=LiteWorld(self.root/(id+'.sqlite'),offline=True);s=w.kernel.verify();self.assertEqual(s['civilization']['inventories']['a']['food'],2);w.close()
 def test_off_and_retry(self):
  id=self.make('都市日常','职场人生',False);r=self.runop('read',id=id);self.assertFalse(r['panel']['system_enabled'])
  self.assertFalse(any(p['scope']=='system' for p in r['panel']['panels']))
  rev=r['revision'];self.assertRaises(ValueError,self.runop,'act',id=id,revision=rev,intent='凭空得到十万元')
  self.assertEqual(self.runop('read',id=id)['revision'],rev)
  self.assertRaises(ValueError,self.runop,'act',id=id,revision=rev,say='在吗',target='c')
  self.assertRaises(ValueError,self.runop,'act',id=id,revision=rev,intent='等待',online=True,key='')
  self.assertEqual(self.runop('read',id=id)['revision'],rev)
  r=self.runop('act',id=id,revision=rev,choice=0);self.assertRaises(ValueError,self.runop,'act',id=id,revision=rev,choice=0)
  self.assertEqual(self.runop('read',id=id)['revision'],r['revision'])
 def test_feedback_prefs(self):
  id=self.make();rev=self.runop('read',id=id)['revision'];r=self.runop('act',id=id,revision=rev,say='你好，我叫顾南。',target='b')
  self.assertTrue(r['passage']);self.assertEqual(self.runop('read',id=id)['passage'],r['passage'])
  self.assertTrue(self.runop('feedback',id=id,label='喜欢这段文风',passage=r['passage'])['recorded'])
  rr=self.runop('pref',id=id,settings={'perspective':'第二人称','psychology':'关闭'})
  self.assertEqual(rr['revision'],r['revision']);self.assertNotEqual(rr['passage'],r['passage'])
 def test_path(self):
  self.assertRaises(ValueError,self.runop,'read',id='../../secrets')
if __name__=='__main__':unittest.main(verbosity=2)
