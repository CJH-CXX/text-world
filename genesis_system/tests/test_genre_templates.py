"""Exercise actual new WGS worlds and old-world compatibility, no model or network."""
import copy,json,tempfile,unittest,sys
from pathlib import Path
root=Path(__file__).resolve().parents[2];sys.path[:0]=[str(root/'lite_engine'),str(root)]
from genesis_system import catalogue,propose,validate,initialize,metadata
from genesis_system.genre_templates import VARIANTS
from genesis_system.randomizer import randomize
from lite import LiteWorld
from engine import civilization
class VariantTests(unittest.TestCase):
 def test_all_35_variants_have_real_differentiated_state_and_run(self):
  cat=catalogue();self.assertEqual(len(VARIANTS),35)
  self.assertEqual(sum(len(r['subgenres']) for r in cat['families'].values()),88)
  numeric=set();spatial=set()
  for i,((f,s),d) in enumerate(VARIANTS.items()):
   with self.subTest(family=f,sub=s):
    self.assertIn(s,cat['families'][f]['subgenres'])
    self.assertEqual(cat['families'][f]['variants'][s]['places'],d['places'])
    m=propose('原创开局候选',{'family':f,'subgenre':s,'seed':7,'system':i%2==0})
    self.assertTrue(validate(m)['ok'],validate(m));sc=m['scenario'];civ=sc['civilization'];wsc=sc['world_state']
    self.assertEqual(m['opening']['text'],d['opening'])
    self.assertEqual(list(wsc['places'].keys()),['hub','worksite','exchange'])
    self.assertEqual(sc['actors']['a']['occupation'],d['roles'][0])
    self.assertEqual([sc['actors'][a]['aspirations'][0] for a in 'abc'],d['goals'])
    self.assertEqual(civ['cash'],dict(zip('abc',d['cash'])))
    self.assertEqual(civ['jobs']['local_work']['wage'],d['wage'])
    self.assertIn(d['materials'][2],civ['knowledge']['b'])
    self.assertNotIn(d['materials'][2],civ['knowledge'].get('a',{}))
    self.assertIn(d['materials'][1],civ['recipes'])
    self.assertTrue(any(d['pending'] in p for p in m['pending']))
    # Compare actual numerical parameters and topology, independently of labels.
    numeric.add((tuple(d['stock']),tuple(civ['cash'].values()),d['wage']))
    spatial.add(tuple(x['minutes'] for x in wsc['edges']))
    w=LiteWorld(':memory:',offline=True)
    try:
     initialize(w,m,confirmed=True)
     self.assertEqual(w.view('a')['profile']['occupation'],d['roles'][0])
     for _ in range(4):w.step()
     state=w.kernel.verify()
     self.assertTrue(civilization.conservation(state['civilization'])['ok'])
     self.assertGreater(len(state['history']['b']),0)
     self.assertTrue(any(r['action']['kind']!='wait' for actor in ('b','c') for r in state['history'][actor]))
     self.assertNotIn('tw_merit',state['civilization']['inventories']['b'])
    finally:w.close()
  self.assertGreaterEqual(len(numeric),32);self.assertGreaterEqual(len(spatial),25)
 def test_task_job_resource_path_actual_and_system_finite(self):
  m=propose('小店运营',{'family':'都市日常','subgenre':'小店创业','system':True})
  w=LiteWorld(':memory:',offline=True)
  try:
   initialize(w,m,confirmed=True)
   state=w.kernel.state();money=state['civilization']['cash']['a']
   response=w.player_turn('a',{'kind':'civ_work','job':'local_work'},len(w.kernel.records()))
   self.assertEqual(response['own_results'][0]['status'],'accepted')
   self.assertGreaterEqual(w.kernel.state()['civilization']['cash']['a'],money+3)
   self.assertEqual(w.kernel.state()['civilization']['reserves']['hub']['tw_merit'],12)
   r=w.player_turn('a',{'kind':'move','destination':'exchange'},len(w.kernel.records()))
   self.assertEqual(r['own_results'][0]['status'],'conflict') # no direct teleport
   r=w.player_turn('a',{'kind':'move','destination':'worksite'},len(w.kernel.records()))
   self.assertEqual(r['own_results'][0]['status'],'accepted')
   w.kernel.verify()
  finally:w.close()
 def test_legacy_choice_import_and_same_save(self):
  old=propose('原根',{'family':'末世','subgenre':'天灾求生','seed':3})
  self.assertNotIn('原创细分题材候选',' '.join(old['assumptions']))
  [self.assertIn(s,catalogue()['families'][family]['subgenres']) for family,s in (('东方仙侠','宗门收徒'),('都市脑洞','穿书反派'),('悬疑灵异','规则怪谈'),('西方奇幻','领主经营'))]
  imported=propose(json.dumps({'scenario':old['scenario']},ensure_ascii=False),{'family':'科幻','subgenre':'月面基地','system':False,'seed':6},fmt='json')
  self.assertEqual(imported['scenario'],old['scenario']);self.assertNotIn('原创细分题材候选',' '.join(imported['assumptions']))
  with tempfile.TemporaryDirectory() as t:
   path=Path(t)/'legacy.sqlite';w=LiteWorld(path,offline=True)
   try:initialize(w,old,confirmed=True);w.step();records=w.kernel.records()
   finally:w.close()
   w=LiteWorld(path,offline=True)
   try:self.assertEqual(w.kernel.records(),records);w.step();w.kernel.verify();self.assertEqual(metadata(w)['textworld']['subgenre'],'天灾求生')
   finally:w.close()
 def test_randomize_current_variant_source_and_custom_role_override(self):
  r=randomize({'family':'科幻','subgenre':'近地空间站'},fields=['all'],seed=12)
  self.assertIn('生活舱',r['source']);self.assertIn('站务新人',r['config']['character']['identity'])
  m=propose('自定义人物',{'family':'科幻','subgenre':'近地空间站','character':{'name':'测试姓名','identity':'来访研究员'}})
  self.assertEqual(m['scenario']['actors']['a']['occupation'],'来访研究员')
  self.assertEqual(m['scenario']['actors']['a']['name'],'测试姓名')
 def test_selected_nondefault_actor_receives_only_current_place(self):
  m=propose('非默认人物',{'family':'科幻','subgenre':'近地空间站','player':'c','system':True})
  e=m['initial_events'][0];self.assertEqual(e['actor'],'c');self.assertIn('交换节点',e['text']);self.assertNotIn('生活舱',e['text'])
  w=LiteWorld(':memory:',offline=True)
  try:initialize(w,m,confirmed=True);w.step();self.assertNotIn(e['text'],str(w.view('a')));self.assertIn('交换节点',str(w.view('c')['observations']))
  finally:w.close()
if __name__=='__main__':unittest.main()
