"""Actual offline mobile worlds, local model paragraph gate, preserved original cache."""
import json,os,sys,tempfile,unittest
from pathlib import Path
from contextlib import closing
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[os.environ['TW_TEST_PACKAGE_ROOT']] if 'TW_TEST_PACKAGE_ROOT' in os.environ else [str(ROOT/'mobile_integration'/'assets'),str(ROOT/'lite_engine'),str(ROOT)]
import mobile,mobile_episode
from lite import LiteWorld
from engine.civilization import conservation
from ane_engine import Studio
from ane_engine.presentation import screen_paragraphs
from ane_engine.style_quality import mechanical_prose_reason

class ReaderLanguage(unittest.TestCase):
 def test_real_three_world_opening_and_two_turns(self):
  with tempfile.TemporaryDirectory() as d,patch.object(mobile.DeepSeek,'__call__',side_effect=AssertionError('offline only')):
   def q(op,**kw):return mobile.handle({'root':d,'op':op,**kw})
   for family,sub,role,unit in [('东方仙侠','凡人修仙','宗门杂役','灵石'),('东方仙侠','宗门收徒','宗门创立者','灵石'),('都市脑洞','穿书反派','学生','元')]:
    preview=q('preview',source='合成测试世界',config={'family':family,'subgenre':sub,'seed':23,'character':{'name':'陆原','identity':role}})
    i=q('create',token=preview['token'],mode='ultra')['id']
    opening=q('read',id=i)
    self.assertEqual(opening['episode_options']['perspective'],'第二人称')
    self.assertIn('你',opening['text'])
    self.assertIn(role,opening['text'])
    self.assertNotIn('单位',opening['text'])
    self.assertNotIn('随身',opening['text'])
    self.assertEqual(opening['currency_name'],unit)
    with closing(LiteWorld(Path(d)/(i+'.sqlite'),offline=True)) as w:
     first=w.kernel.records()
     self.assertEqual(first[0]['actors']['a']['name'],'陆原')
    r=opening
    for res in ('water','food'):
     action=next(x for x in r['actions'] if x['action']['kind']=='civ_harvest' and x['action']['resource']==res)
     r=q('act',id=i,revision=r['revision'],scene_choice_id=action['id'])
     self.assertNotIn('单位',r['text'])
     self.assertNotIn('账本',r['text'])
     self.assertEqual(mechanical_prose_reason(r['text']), '')
    mobile.WORLD_POOL.close()
    with closing(LiteWorld(Path(d)/(i+'.sqlite'),offline=True)) as w:
     self.assertEqual(w.kernel.records()[:len(first)],first)
     self.assertTrue(conservation(w.kernel.verify()['civilization'])['ok'])
     latest=w.kernel.records()
     self.assertGreater(len(latest),len(first))
     # Simulate the previously saved prose as an immutable original cache. A
     # read must not silently overwrite it, charge API or change the ledger.
     old='旧正文：我带着1单位食物。这是原样保存的历史。'
     with closing(Studio(Path(d)/'reader.db')) as s,s.db:
      mobile_episode.setup(s)
      s.db.execute('INSERT OR REPLACE INTO mobile_episode_cache VALUES(?,?,?,?,?)',(i,len(latest),mobile_episode.source(w.kernel,len(latest)),'completed',json.dumps({'text':old,'literary_status':'verified'})))
    self.assertEqual(q('read',id=i)['text'],old)
    with closing(LiteWorld(Path(d)/(i+'.sqlite'),offline=True)) as w:
     self.assertEqual(w.kernel.records(),latest)
   self.assertEqual(q('usage')['calls'],0)
   mobile.WORLD_POOL.close()

 def test_model_prose_gate_keeps_legitimate_dialogue_and_unit_word(self):
  source=[{'id':'E2.1','kind':'say','phase':'current','text':'你说：','quote':'工作单位发了1单位材料。'}]
  flags={'invalid_rows':0}
  def gate(text):
   return screen_paragraphs([{'text':text,'refs':['E2.1'],'refs_inferred':False}],source,source,flags,[100,800])[:2]
  accepted,bad=gate('你提到工作单位。{{Q:E2.1}}')
  self.assertFalse(bad);self.assertIn('1单位材料',accepted[0]['text'])
  for text,reason in [('随身带着1单位饮水。{{Q:E2.1}}','generic_resource_unit'),('根据账本记录，已结算事实如下。{{Q:E2.1}}','audit_register'),('你随身带着食物和饮水。{{Q:E2.1}}','irrelevant_inventory_recital')]:
   accepted,bad=gate(text);self.assertFalse(accepted);self.assertEqual(bad[0]['reason'],reason)

if __name__=='__main__':unittest.main(verbosity=2)
