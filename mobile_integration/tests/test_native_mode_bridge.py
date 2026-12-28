"""Native experimental mode is explicit, reversible, and never fake-offline."""
import json,os,sys,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[os.environ['TW_TEST_PACKAGE_ROOT']] if 'TW_TEST_PACKAGE_ROOT' in os.environ else [str(ROOT/'mobile_integration'/'assets'),str(ROOT/'lite_engine'),str(ROOT)]
import mobile
from lite import LiteWorld
from contextlib import closing

class NativeModeBridge(unittest.TestCase):
 def test_switch_is_read_only_and_offline_rejected(self):
  with tempfile.TemporaryDirectory() as root:
   def call(op,**q):return mobile.handle({'root':root,'op':op,**q})
   p=call('preview',config={'family':'都市日常','subgenre':'校园恋爱','seed':23,'character':{'name':'陆原'}},source='合成测试')
   wid=call('create',token=p['token'],mode='ultra')['id']
   a=call('read',id=wid);rev=a['revision']
   self.assertEqual(a['narrative_mode'],'legacy')
   b=call('narrative_mode',id=wid,revision=rev,mode='native')
   self.assertEqual(b['revision'],rev)
   self.assertEqual(b['narrative_mode'],'native')
   with self.assertRaises(ValueError):call('act',id=wid,revision=rev,intent='等待')
   c=call('read',id=wid);self.assertEqual(c['revision'],rev);self.assertEqual(c['narrative_mode'],'native')
   with self.assertRaises(ValueError):call('narrative_mode',id=wid,revision=rev+1,mode='legacy')
   d=call('narrative_mode',id=wid,revision=rev,mode='legacy')
   self.assertEqual(d['revision'],rev);self.assertEqual(d['narrative_mode'],'legacy')
   self.assertGreater(call('act',id=wid,revision=rev,intent='等待')['revision'],rev)
 def test_explicit_natural_question_selects_real_nearby_actor(self):
  with tempfile.TemporaryDirectory() as root:
   def call(op,**q):return mobile.handle({'root':root,'op':op,**q})
   p=call('preview',config={'family':'都市日常','subgenre':'校园恋爱','seed':23,'character':{'name':'陆原'}},source='合成测试')
   wid=call('create',token=p['token'],mode='ultra')['id']
   a=call('read',id=wid);target=a['people'][0]
   b=call('act',id=wid,revision=a['revision'],intent='问'+target['name']+'社区临时帮工安排')
   with closing(LiteWorld(Path(root)/(wid+'.sqlite'),offline=True)) as w:
    r=[x for x in w.kernel.records()[-1]['results'] if x['actor']=='a'][0]
    self.assertEqual(r['action'],{'kind':'say','targets':[target['id']],'text':'社区临时帮工安排？'})
    self.assertEqual(r['status'],'accepted');self.assertTrue(w.kernel.verify())
 def test_empty_visible_interval_never_recaps_entire_story(self):
  with tempfile.TemporaryDirectory() as root:
   def call(op,**q):return mobile.handle({'root':root,'op':op,**q})
   p=call('preview',config={'family':'都市日常','subgenre':'校园恋爱','seed':23,'character':{'name':'陆原'}},source='合成测试')
   wid=call('create',token=p['token'],mode='ultra')['id']
   with closing(LiteWorld(Path(root)/(wid+'.sqlite'),offline=True)) as w:
    nearby=next(x for x in w.view('a')['world']['nearby'] if x!='a')
    w.player_turn('a',{'kind':'say','targets':[nearby],'text':'先前唯一口令。'},len(w.kernel.records()))
    w.player_turn('a',{'kind':'wait'},len(w.kernel.records()))
    after=len(w.kernel.records())
    short=mobile.brief_scene_fallback(w,after)
    self.assertNotIn('先前唯一口令',short)
    self.assertLess(len(short),80)
if __name__=='__main__':unittest.main()
