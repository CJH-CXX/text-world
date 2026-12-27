"""Real source/ledger/persistence tests for the player-private, finite system shop."""
import sys,tempfile,unittest,uuid,copy
from pathlib import Path
HERE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(HERE),str(HERE/'lite_engine'),str(HERE/'mobile_integration/assets')]
from genesis_system import propose,initialize,panels,system_command
from genesis_system.shop_catalog import group
from engine.civilization import conservation
from lite import LiteWorld
import world_backup

class ShopTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
  self.root=Path(self.tmp.name)
 def create(self,f='东方仙侠',sub='宗门收徒',legacy=False,system=True):
  ident=uuid.uuid4().hex;w=LiteWorld(self.root/(ident+'.sqlite'),offline=True)
  m=propose('初到此地。',{'family':f,'subgenre':sub,'system':system,'seed':15})
  if legacy:
   cfg=m['textworld'];c=m['scenario']['civilization'];v=c['reserves'][cfg['system']['station']]
   for p in group(cfg):v.pop(p.resource,None)
   for k in list(c.get('recipes',{})):
    if k.startswith('tw1_'):c['recipes'].pop(k)
  initialize(w,m,confirmed=True);self.addCleanup(w.close);return w,ident
 def state(self,w):return w.kernel.verify()['civilization']
 def cmd(self,w,op,item,req=None,rev=None,q=1,a='a'):
  return system_command(w,a,req or uuid.uuid4().hex,len(w.kernel.records()) if rev is None else rev,op,item,q)
 def list(self,w):
  return [r for p in panels(w,'a')['panels'] if p['id']=='system.shop' for r in p['rows']]
 def test_genres_are_not_generic(self):
  names=[]
  for f,sub,expected in [('东方仙侠','宗门收徒','《百草识灵篇》'),('都市日常','职场人生','实用服务技能手册'),('历史古代','朝堂权谋','《工务常识》'),('科幻','星际文明','基础设备维护手册')]:
   w,_=self.create(f,sub);rows=self.list(w);labels={r['label'] for r in rows}
   self.assertIn(expected,labels);self.assertGreaterEqual(len(labels),6);self.assertNotIn('稀有度未评定',[r['rarity'] for r in rows]);names.append(labels)
  self.assertEqual(len(set(map(frozenset,names))),4)
  w,_=self.create(system=False);self.assertEqual(self.list(w),[])
 def test_purchase_study_real_unlock_and_idempotence(self):
  w,_=self.create();self.cmd(w,'claim','starter')
  self.assertNotIn('herbal_bundle',w.view('a')['civilization']['recipes'])
  rev=len(w.kernel.records());r=self.cmd(w,'buy','tw1_baicao','order',rev)
  self.assertEqual(self.cmd(w,'buy','tw1_baicao','order',rev),r)
  self.assertEqual(r['player_delta'],{'tw_merit':-2,'tw1_baicao':1})
  self.assertNotIn('herbal_knowledge',self.state(w)['knowledge']['a'])
  self.assertIn('tw1_baicao',[x['item'] for x in self.list(w) if x['action']=='use'])
  r=self.cmd(w,'use','tw1_baicao','study');self.assertEqual(r['effect']['understanding'],420)
  self.assertIn('herbal_bundle',w.view('a')['civilization']['recipes'])
  self.assertIn('tw1_herbal_bundle',w.view('a')['civilization']['recipes'])
  s=self.state(w);self.assertEqual(s['inventories']['a'].get('tw1_baicao',0),0)
  self.assertEqual(s['destroyed']['tw1_baicao'],1);self.assertTrue(conservation(s)['ok'])
  before=copy.deepcopy(w.kernel.records())
  for op,sku,a in [('buy','tw1_baicao','a'),('use','tw1_baicao','a'),('buy','tw1_bigu','b')]:
   with self.assertRaises(ValueError):self.cmd(w,op,sku,a=a)
  self.assertEqual(before,w.kernel.records())
 def test_consumable_and_roundtrip(self):
  w,ident=self.create();self.cmd(w,'claim','starter')
  r=self.cmd(w,'buy','tw1_bigu');self.assertEqual(r['player_delta']['tw_merit'],-2)
  before=self.state(w)['people']['a']['drives']['hunger'];r=self.cmd(w,'use','tw1_bigu')
  self.assertLess(r['effect']['after'],before);self.assertEqual(self.state(w)['destroyed']['tw1_bigu'],1)
  state=self.state(w);w.close()
  serialized=world_backup.export_world(self.root,ident)
  imported=world_backup.import_world(self.root,serialized['content'])
  w2=LiteWorld(self.root/(imported['id']+'.sqlite'),offline=True);self.addCleanup(w2.close)
  self.assertEqual(state,self.state(w2));self.assertTrue(conservation(self.state(w2))['ok'])
 def test_legacy_lesson_no_inventory_mint(self):
  w,_=self.create(legacy=True);self.cmd(w,'claim','starter')
  self.assertIn('百草入门指导',[r['label'] for r in self.list(w)])
  self.assertNotIn('辟谷丹',[r['label'] for r in self.list(w)])
  old=copy.deepcopy(self.state(w));r=self.cmd(w,'buy','tw1_lesson_herbal')
  now=self.state(w)
  self.assertEqual(r['player_delta'],{'tw_merit':-2});self.assertEqual(r['effect']['understanding'],420)
  self.assertEqual(old['initial_total'],now['initial_total']);self.assertEqual(conservation(old)['material'],conservation(now)['material'])
  with self.assertRaises(ValueError):self.cmd(w,'buy','tw1_lesson_herbal')
 def test_out_of_stock_and_prerequisite_no_partial_charge(self):
  w,_=self.create();self.cmd(w,'claim','starter')
  records=copy.deepcopy(w.kernel.records())
  with self.assertRaises(ValueError):self.cmd(w,'buy','tw1_baicao_adv')
  with self.assertRaises(ValueError):self.cmd(w,'buy','tw1_array_book')
  with self.assertRaises(ValueError):self.cmd(w,'buy','tw1_qinglu',q=30)
  self.assertEqual(records,w.kernel.records())
  self.assertTrue(conservation(self.state(w))['ok'])

if __name__=='__main__':unittest.main()
