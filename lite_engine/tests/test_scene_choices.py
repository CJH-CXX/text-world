"""Real M9 scene alternatives: deterministic and no model calls, commit on choice only."""
import sys,tempfile,unittest,copy
from pathlib import Path
root=Path(__file__).resolve().parents[2];sys.path[:0]=[str(root/'lite_engine'),str(root)]
from lite import LiteWorld,genesis
from scene_choices import build_choices,validate_scene_choice
from intent import ProposalError
from engine import civilization
from genesis_system import propose,initialize,panels
class SceneChoices(unittest.TestCase):
 def world(self,family='东方仙侠',system=False,identity=None,subgenre=None):
  w=LiteWorld(':memory:',offline=True)
  sel={'family':family,'system':system,'seed':3}
  if subgenre:sel['subgenre']=subgenre
  if identity:sel['character']={'identity':identity}
  initialize(w,propose('今日开局',sel),confirmed=True)
  return w
 def bundle(self,w,actor='a',panel=None):
  p=w.view(actor);raw=w.kernel.records()[0]
  return build_choices(p,len(w.kernel.records()),people={k:v.get('name',k) for k,v in raw['actors'].items()},places={k:v.get('label',k) for k,v in raw['world']['places'].items()},panel=panels(w,actor) if panel is None else panel)
 def test_three_genres_no_system_and_no_mutation(self):
  for family in ('东方仙侠','都市日常','科幻'):
   with self.subTest(family=family):
    w=self.world(family)
    try:
     before=w.kernel.records();b=self.bundle(w);options=b['primary']+b['more']
     self.assertGreaterEqual(len(b['primary']),3);self.assertLessEqual(len(b['primary']),5)
     self.assertTrue(all(20<=len(r['label'])<=60 for r in b['primary']))
     self.assertEqual(len({x['id'] for x in options}),len(options));self.assertEqual(b,self.bundle(w))
     self.assertNotIn('系统委托',str(b));self.assertEqual(w.kernel.records(),before)
     self.assertTrue(any(x['action']['kind'] in ('say','move','civ_work','civ_experiment') for x in b['primary']))
     self.assertTrue(all(validate_scene_choice(w.view('a'),b,r['id'],len(before))==r['action'] for r in options))
     self.assertTrue(any(r['action']['kind']=='wait' for r in options))
     self.assertTrue(any(r['action']['kind']=='rest' for r in options))
    finally:w.close()
 def test_system_task_visible_deterministic_and_not_reward(self):
  w=self.world(system=True)
  try:
   b=self.bundle(w);r=next(x for x in b['primary'] if '系统委托' in x['label'])
   self.assertEqual(r['action'],{'kind':'civ_harvest','resource':'water','amount':1})
   rev=len(w.kernel.records());a=validate_scene_choice(w.view('a'),b,r['id'],rev)
   result=w.player_turn('a',a,rev);self.assertEqual(result['own_results'][0]['status'],'accepted')
   self.assertNotIn('系统委托',str(self.bundle(w)))
   self.assertTrue(civilization.conservation(w.kernel.verify()['civilization'])['ok'])
  finally:w.close()
 def test_role_and_private_speaker_priority(self):
  w=self.world(identity='宗门创立者',subgenre='宗门收徒')
  try:
   b=self.bundle(w);says=[x for x in b['primary'] if x['action']['kind']=='say']
   self.assertTrue(says);self.assertIn('宗门',says[0]['action']['text'])
   w.kernel.schedule(0,'a','当前场景开始')
   # Actual NPC same-place dialogue, not author lore.
   near=[x for x in w.view('a')['world']['nearby'] if x!='a']
   if near:
    w.player_turn(near[0],{'kind':'say','targets':['a'],'text':'今日遇到一件小事。'},len(w.kernel.records()))
    fresh=self.bundle(w)
    chosen=next(x for x in fresh['primary'] if x['action']['kind']=='say')
    self.assertIn('方才说',chosen['action']['text'])
  finally:w.close()
 def test_hidden_names_and_tamper(self):
  w=self.world()
  try:
   p=w.view('a');rev=len(w.kernel.records())
   b=build_choices(p,rev,people={'not-visible':'秘密组织领袖'},places={'not-reachable':'秘密地宫'})
   self.assertNotIn('秘密',str(b));r=b['primary'][0]
   with self.assertRaises(ProposalError):validate_scene_choice(p,b,r['id'],rev+1)
   bad=copy.deepcopy(b);bad['primary'][0]['action']={'kind':'wait'}
   with self.assertRaises(ProposalError):validate_scene_choice(p,bad,r['id'],rev)
   p2=copy.deepcopy(p);p2['world']['busy']={'until':10,'destination':'market'}
   current=build_choices(p2,rev)
   self.assertEqual(len(current['primary']),1);self.assertEqual(current['primary'][0]['action'],{'kind':'wait'})
   self.assertEqual(current['more'],[])
  finally:w.close()
 def test_deposit_actual_member_own_inventory_only(self):
  w=self.world(identity='宗门创立者',subgenre='宗门收徒',system=True)
  try:
   panel=panels(w,'a');cards=[{'kind':'quest','status':'尚未完成','item':'sect_supply','claimed':False}]
   p=w.view('a');rev=len(w.kernel.records())
   b=build_choices(p,rev,system_cards=cards,panel=panel)
   r=next(x for x in b['primary'] if x['action']['kind']=='civ_deposit')
   self.assertNotEqual(r['action']['resource'],'tw_merit');self.assertIn('实际建设物资',r['label'])
   before=p['civilization']['inventory'][r['action']['resource']]
   result=w.player_turn('a',validate_scene_choice(p,b,r['id'],rev),rev)
   self.assertEqual(result['own_results'][0]['status'],'accepted')
   self.assertEqual(w.view('a')['civilization']['inventory'][r['action']['resource']],before-1)
   self.assertTrue(civilization.conservation(w.kernel.verify()['civilization'])['ok'])
  finally:w.close()
 def test_role_without_founder_privilege_not_assumed(self):
  w=self.world(identity='山下卖花人',subgenre='宗门收徒')
  try:
   b=self.bundle(w);self.assertFalse(any('眼下宗门有什么事务' in r['label'] for r in b['primary']))
  finally:w.close()
if __name__=='__main__':unittest.main()
