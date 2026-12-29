"""Actual one-call native scene + real state settlement; no paid provider."""
import tempfile,unittest,sys,copy,os,json
from pathlib import Path
from contextlib import closing
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[os.environ['TW_TEST_PACKAGE_ROOT']] if 'TW_TEST_PACKAGE_ROOT' in os.environ else [str(ROOT/'mobile_integration/assets'),str(ROOT/'lite_engine'),str(ROOT)]
from performance import FastWorld
from lite import LiteWorld
from genesis_system import propose,initialize
from engine.acwk import native_scene_index
from engine.civilization import conservation
import world_backup

class NativeTxn(unittest.TestCase):
 def make(self,d,cls=FastWorld):
  i='abc123'*5+'ab';w=cls(Path(d)/(i+'.sqlite'),offline=True)
  initialize(w,propose('合成原生叙事',{'family':'东方仙侠','subgenre':'凡人修仙','seed':18}),confirmed=True)
  return i,w
 def test_atomic_prose_receipts_and_reimport(self):
  for cls in (LiteWorld,FastWorld):
   with self.subTest(cls=cls.__name__),tempfile.TemporaryDirectory() as d:
    i,w=self.make(d,cls)
    self.addCleanup(w.close)
    w.kernel.schedule(1,'a','合成提示')
    old=w.kernel.records()
    name=w.kernel.state()['actors']['b']['name']
    calls=[]
    def provider(prompt,p,limit):
     calls.append(p)
     self.assertEqual(set(p['public']['current_player_state']),{'time','place','nearby'})
     return {'prose':'「你叫什么名字？」\n\n对方回答：「我叫'+name+'。」',
             'actors':{aid:{'action':{'kind':'say','targets':['a'],'text':'我叫'+name+'。'} if aid=='b' else {'kind':'wait'},'beliefs':[]} for aid in p['actors']},
             'new_facts':[{'key':'scene.notice_board','category':'established','value':'院中有一块告示牌。'},{'key':'world.rumor','category':'unknown','value':None}],
             'assertions':[{'key':'time','value':1}]},{'total_tokens':23}
    a={'kind':'say','targets':['b'],'text':'你叫什么名字？'}
    report=w.native_step('a',a,len(old),context={},provider=provider)
    self.assertEqual(len(calls),1)
    self.assertEqual(report['provider_calls'],1);self.assertEqual(report['provider_usage'],{'total_tokens':23})
    rows=w.kernel.records()
    self.assertEqual(len(rows),len(old)+1)
    self.assertEqual(rows[:len(old)],old)
    self.assertEqual(rows[-1]['interactive_speech']['targets'],['b'])
    self.assertEqual(rows[-1]['native_scene'],report['native_scene'])
    self.assertIn('我叫'+name,report['native_scene']['prose'])
    self.assertTrue(conservation(w.kernel.verify()['civilization'])['ok'])
    self.assertEqual(native_scene_index(rows),{'scene.notice_board':'院中有一块告示牌。'})
    backup=world_backup.export_world(Path(d),i)
    copied=world_backup.import_world(Path(d),backup['content'])
    with closing(FastWorld(Path(d)/(copied['id']+'.sqlite'),offline=True)) as restored:
     self.assertEqual(restored.kernel.records(),rows)
     self.assertEqual(restored.kernel.verify(),w.kernel.verify())
    obj=json.loads(backup['content']);bad=copy.deepcopy(rows);bad[-1]['native_scene']['assertions'][0]['value']=999
    sealed=world_backup._seal(bad,obj['mode'])
    with self.assertRaises(world_backup.BackupError):world_backup.import_world(Path(d),json.dumps(sealed,ensure_ascii=False))
    self.assertEqual(w.kernel.records(),rows)
    w.close()
 def test_reject_wrong_state_and_missing_actor_no_commit(self):
  with tempfile.TemporaryDirectory() as d:
   i,w=self.make(d)
   a={'kind':'say','targets':['b'],'text':'你好。'}
   before=w.kernel.records()
   calls=[]
   def wrong(prompt,p,limit):
    calls.append(1)
    return {'prose':'真实状态不能任意覆盖。','actors':{aid:{'action':{'kind':'wait'},'beliefs':[]} for aid in p['actors']},
            'assertions':[{'key':'cash','value':99999999}]},{}
   with self.assertRaisesRegex(ValueError,'native state assertion mismatch'):w.native_step('a',a,len(before),context={},provider=wrong)
   self.assertEqual(w.kernel.records(),before);self.assertEqual(len(calls),1)
   def missing(prompt,p,limit):
    return {'prose':'无效缺少NPC','actors':{}},{}
   with self.assertRaisesRegex(ValueError,'missing actual NPC'):w.native_step('a',a,len(before),context={},provider=missing)
   self.assertEqual(w.kernel.records(),before)
   w.close()
 def test_explicit_invented_gain_quote_and_choice_roll_back(self):
  with tempfile.TemporaryDirectory() as d:
   i,w=self.make(d);before=w.kernel.records();a={'kind':'wait'}
   for prose in ('你获得10000灵石。','你拿到一颗丹药。','对方说：「我愿意拜师。」','你决定离开并喜欢上了她。','你成功突破筑基。'):
    def provider(prompt,p,limit):
     return {'prose':prose,'actors':{aid:{'action':{'kind':'wait'},'beliefs':[]} for aid in p['actors']}},{}
    with self.assertRaisesRegex(ValueError,'native prose'):w.native_step('a',a,len(before),context={},provider=provider)
    self.assertEqual(w.kernel.records(),before)
   w.close()
 def test_minimal_actual_reply_and_closed_diagnostics(self):
  with tempfile.TemporaryDirectory() as d:
   i,w=self.make(d)
   before=w.kernel.records();a={'kind':'say','targets':['b'],'text':'你叫什么名字？'}
   def model(prompt,p,limit):
    actors={aid:{'kind':'say','targets':['a'],'text':'我叫许清。'} if aid=='b' else {'kind':'wait'} for aid in p['actors']}
    return {'narrative':'你问起他的名字。对方抬头。','npc_actions':actors},{}
   r=w.native_step('a',a,len(before),context={},provider=model)
   self.assertIn('「你叫什么名字？」',r['native_scene']['prose']);self.assertIn('「我叫许清。」',r['native_scene']['prose'])
   self.assertIn('exact_dialogue_restored',r['validation_repairs'])
   self.assertEqual(w.kernel.records()[:len(before)],before)
   before=w.kernel.records();action={'kind':'wait'}
   from ane_engine.native_scene import safe_native_exception
   def bad(prompt,p,limit):
    return {'prose':'你等待。','actors':{'PRIVATE_UNVERIFIED_ACTOR':{'kind':'wait'}}},{}
   try:w.native_step('a',action,len(before),context={},provider=bad)
   except ValueError as exc:
    self.assertEqual(safe_native_exception(exc),{'stage':'proposal','codes':['unknown_actor']})
    self.assertNotIn('PRIVATE_UNVERIFIED_ACTOR',str(exc))
   else:self.fail('unknown actor accepted')
   self.assertEqual(w.kernel.records(),before);w.close()
 def test_legacy_addressed_reply_roundtrip(self):
  with tempfile.TemporaryDirectory() as d:
   i,w=self.make(d);w.kernel.schedule(1,'a','合成提醒')
   old=w.kernel.records()
   r=w.step('a',{'kind':'say','targets':['b'],'text':'你叫什么名字？'})
   rows=w.kernel.records();self.assertEqual(rows[:len(old)],old)
   self.assertIn('interactive_speech',rows[-1]);self.assertNotIn('native_scene',rows[-1])
   saved=world_backup.export_world(Path(d),i);r=world_backup.import_world(Path(d),saved['content'])
   with closing(FastWorld(Path(d)/(r['id']+'.sqlite'),offline=True)) as copyworld:self.assertEqual(copyworld.kernel.records(),rows)
   w.close()

if __name__=='__main__':unittest.main(verbosity=2)
