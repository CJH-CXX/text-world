"""Real M9 scene alternatives: deterministic and no model calls, commit on choice only."""
import sys,tempfile,unittest,copy,json
from pathlib import Path
root=Path(__file__).resolve().parents[2];sys.path[:0]=[str(root/'lite_engine'),str(root)]
from lite import LiteWorld,genesis,RuleAgent
from scene_choices import build_choices,validate_scene_choice,validate_scene_plan,confirmation_for,_fresh_speech
from intent import ProposalError,IntentParser
from engine import civilization
from genesis_system import propose,initialize,panels,system_cards,catalogue
class SceneChoices(unittest.TestCase):
 def world(self,family='东方仙侠',system=False,identity=None,subgenre=None,mode='ultra',entry=None,book_memory=None):
  w=LiteWorld(':memory:',offline=True,mode=mode)
  sel={'family':family,'system':system,'seed':3}
  if subgenre:sel['subgenre']=subgenre
  if identity:sel['character']={'identity':identity}
  if entry:sel['entry']=entry
  if book_memory:sel['book_memory']=book_memory
  initialize(w,propose('今日开局',sel),confirmed=True)
  return w
 def bundle(self,w,actor='a',panel=None):
  p=w.view(actor);raw=w.kernel.records()[0]
  return build_choices(p,len(w.kernel.records()),people={k:v.get('name',k) for k,v in raw['actors'].items()},places={k:v.get('label',k) for k,v in raw['world']['places'].items()},panel=panels(w,actor) if panel is None else panel,system_cards=system_cards(w,actor))
 def test_three_genres_no_system_and_no_mutation(self):
  for family in ('东方仙侠','都市日常','科幻'):
   with self.subTest(family=family):
    w=self.world(family)
    try:
     before=w.kernel.records();b=self.bundle(w);options=b['primary']+b['more']
     self.assertGreaterEqual(len(b['primary']),4);self.assertLessEqual(len(b['primary']),8)
     self.assertTrue(all(1<=len(r['label'])<=25 for r in options))
     self.assertFalse(any(x['action']['kind'] in ('rest','wait','civ_consume') for x in b['primary']))
     self.assertEqual(len({x['id'] for x in options}),len(options));self.assertEqual(b,self.bundle(w))
     self.assertNotIn('系统委托',str(b));self.assertEqual(w.kernel.records(),before)
     self.assertTrue(all(x['requires_confirmation']==confirmation_for(w.view('a'),x['action']) for x in options))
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
    self.assertIn('刚才',chosen['action']['text'])
  finally:w.close()
 def test_only_genuinely_recent_unanswered_dialogue_is_a_hook(self):
  w=self.world(family='都市日常',subgenre='校园恋爱')
  try:
   near=next(x for x in w.view('a')['world']['nearby'] if x!='a')
   quote='今日遇到一件小事。'
   w.player_turn(near,{'kind':'say','targets':['a'],'text':quote},len(w.kernel.records()))
   rev=len(w.kernel.records());packet=w.view('a')
   self.assertEqual(_fresh_speech(packet,{near},rev,[]).get(near),quote)
   old=copy.deepcopy(packet)
   self.assertNotIn(near,_fresh_speech(old,{near},rev+4,[]))
   # Real batch ID of an already accepted later player answer supersedes the
   # old utterance. A same-batch new reply, however, remains a fresh hook.
   obs=next(x for x in packet['observations'] if x.get('speaker')==near and x.get('text')==quote)
   same=int(obs['id'].split(':')[0][1:])
   old['history'].append({'id':f'b{same+1}:a','status':'accepted','action':{'kind':'say','targets':[near],'text':'我知道了。'},'actor':'a'})
   self.assertNotIn(near,_fresh_speech(old,{near},rev+1,[]))
   old['observations'].append({'id':f'b{same+1}:{near}','speaker':near,'text':'那你觉得呢？'})
   self.assertEqual(_fresh_speech(old,{near},rev+1,[]).get(near),'那你觉得呢？')
   # Current offer of a posted job is not tied to any fictional new fact.
   options=self.all(self.bundle(w))
   self.assertFalse(any('1单位' in r.get('detail','') for r in options))
   self.assertTrue(any(r['category']=='交流' and '刚才说的是什么事' in r['action'].get('text','') for r in options))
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
   self.assertNotEqual(r['action']['resource'],'tw_merit');self.assertIn('库房存入',r['label']);self.assertTrue(r['requires_confirmation'])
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
 def all(self,b):
  return b['primary']+b['more']

 def test_live_scene_ledger_three_genres_both_modes(self):
  settings=[('东方仙侠','凡人修仙',False,'外门弟子','ultra',None,None),
            ('东方仙侠','宗门收徒',True,'宗主','multi',None,None),
            ('都市脑洞','穿书反派',False,'学生','ultra','穿书','记忆中的人物关系可能变化，不能把小说当现实。')]
  for family,subgenre,system,identity,mode,entry,memory in settings:
   with self.subTest(subgenre=subgenre):
    w=self.world(family,system,identity,subgenre,mode,entry,memory)
    model_calls=[]
    def fixture(prompt,payload,max_tokens):
     # Stand-in supports the actual model protocol and private packet routing:
     # no network, no fabricated DeepSeek usage, no special NPC outcome.
     if isinstance(payload.get('actor'),str):
      aid=payload['actor'];self.assertNotEqual(aid,'a')
      model_calls.append((aid,set(payload)))
      return RuleAgent()(payload),{}
     self.assertNotIn('a',payload)
     model_calls.append(('coordinator',set(payload)))
     for aid,v in payload.items():
      self.assertEqual(v['private_view']['actor'],aid);self.assertNotEqual(aid,'a')
     return {'actors':{aid:RuleAgent()(v['private_view']) for aid,v in payload.items()}},{}
    try:
     before=w.kernel.records();first=self.bundle(w)
     self.assertEqual(len(w.kernel.records()),len(before))
     self.assertGreaterEqual(len(first['primary']),4)
     self.assertFalse(any(x['action']['kind'] in ('rest','wait') for x in first['primary']))
     if subgenre=='凡人修仙':
      self.assertTrue(any(x['action']['kind']=='say' and '药草知识' in x['label'] for x in first['primary']))
     elif subgenre=='宗门收徒':
      self.assertTrue(any(x['action']['kind']=='civ_deposit' and '库房' in x['label'] for x in first['primary']))
      self.assertTrue(any(x['action']['kind']=='move' and '山门' in x['label'] for x in first['primary']))
     else:
      self.assertTrue(any(x['action']['kind']=='civ_work' and '报酬' in x['label'] for x in first['primary']))
      self.assertFalse(any('灵石' in x['label'] or '宗门' in x['label'] for x in first['primary']))
     slates=set();kinds=set()
     if mode=='multi':w.offline=False;w.client=fixture
     for step in range(10):
      pck=w.view('a');rev=len(w.kernel.records());b=self.bundle(w);rows=self.all(b)
      self.assertTrue(all(0<len(x['label'])<=25 and len(x['guard'])==20 for x in rows))
      self.assertLessEqual(len(b['primary']),8);self.assertEqual(len({x['label'] for x in rows}),len(rows))
      self.assertEqual(rev,len(w.kernel.records()))
      slates.add(tuple(x['label'] for x in b['primary']))
      # Deliberately move mid-test and check the next scene does not offer
      # teleport, distant NPC dialogue, or fictitious choices while in transit.
      selected=next((x for x in b['primary'] if x['action']['kind']=='move'),b['primary'][0]) if step in (2,6) else b['primary'][0]
      action=validate_scene_choice(pck,b,selected['id'],rev)
      if pck['world']['busy']:self.assertEqual([q['action']['kind'] for q in b['primary']],['wait'])
      if step==4:
       w.offline=(mode=='multi');w.client=fixture
      result=w.player_turn('a',action,rev);self.assertEqual(result['revision'],rev+1)
      self.assertTrue(result['own_results']);kinds.add(action['kind'])
      self.assertTrue(civilization.conservation(w.kernel.verify()['civilization'])['ok'])
      with self.assertRaises(ProposalError):validate_scene_choice(w.view('a'),b,selected['id'],rev+1)
     self.assertGreaterEqual(len(slates),4)
     self.assertGreaterEqual(len(kinds),3)
     self.assertTrue(model_calls,'expected substituted model protocol calls')
     # At least one NPC actually takes a non-wait action in the durable ledger.
     records=w.kernel.records()
     self.assertTrue(any(r.get('kind')=='batch' and any(q.get('actor')!='a' and q.get('status')=='accepted' and q.get('action',{}).get('kind')!='wait' for q in r.get('results',[])) for r in records))
    finally:w.close()

 def test_actual_resource_and_scene_conflicts_read_only(self):
  w=self.world(system=True,identity='宗主',subgenre='宗门收徒')
  try:
   p=w.view('a');b=self.bundle(w);rev=len(w.kernel.records());rows=self.all(b)
   self.assertEqual(p['civilization']['inventory']['food'],1)
   eat=next(x for x in rows if x['action']['kind']=='civ_consume' and x['action']['resource']=='food')
   donate=next(x for x in rows if x['action']['kind']=='civ_deposit' and x['action']['resource']=='food')
   moves=[x for x in rows if x['action']['kind']=='move']
   talk=next(x for x in rows if x['action']['kind']=='say')
   self.assertGreaterEqual(len(moves),2)
   before=w.kernel.records()
   bad=validate_scene_plan(p,b,[eat['id'],donate['id']],rev)
   self.assertFalse(bad['ok']);self.assertIn('resource_conflict',{v['code'] for v in bad['conflicts']})
   bad=validate_scene_plan(p,b,[moves[0]['id'],moves[1]['id']],rev)
   self.assertFalse(bad['ok']);self.assertIn('multiple_scene_exits',{v['code'] for v in bad['conflicts']})
   bad=validate_scene_plan(p,b,[moves[0]['id'],talk['id']],rev)
   self.assertIn('scene_boundary',{v['code'] for v in bad['conflicts']})
   bad=validate_scene_plan(p,b,[talk['id'],talk['id']],rev)
   self.assertIn('duplicate',{v['code'] for v in bad['conflicts']})
   bad=validate_scene_plan(p,b,[talk['id'],'f'*20],rev);self.assertIn('unavailable',{v['code'] for v in bad['conflicts']})
   valid=validate_scene_plan(p,b,[talk['id'],moves[0]['id']],rev)
   self.assertTrue(valid['ok']);self.assertTrue(valid['requires_confirmation']);self.assertTrue(valid['requires_revalidation']);self.assertEqual([s['step'] for s in valid['steps']],[1,2])
   self.assertEqual(w.kernel.records(),before)
   w.player_turn('a',validate_scene_choice(p,b,talk['id'],rev),rev)
   with self.assertRaises(ProposalError):validate_scene_plan(w.view('a'),b,[moves[0]['id']],rev+1)
  finally:w.close()

 def test_quote_terms_guard_changes_with_real_offer(self):
  w=self.world(family='都市日常',subgenre='校园恋爱',identity='学生')
  try:
   self.assertGreaterEqual(w.view('a')['civilization']['cash'],2)
   def quote(price):
    rev=len(w.kernel.records())
    result=w.player_turn('b',{'kind':'civ_offer','resource':'water','amount':1,'price':price},rev)
    self.assertTrue(any(x['status']=='accepted' for x in result['own_results']))
    b=self.bundle(w)
    return next(x for x in self.all(b) if x['action']['kind']=='civ_buy' and x['action']['resource']=='water')
   one=quote(1);two=quote(2)
   self.assertEqual(one['action'],two['action'])
   self.assertNotEqual(one['guard'],two['guard'])
   self.assertNotEqual(one['detail'],two['detail'])
   self.assertTrue(two['requires_confirmation'])
   self.assertEqual(two['risk'],'financial')
  finally:w.close()

 def test_all_catalogue_initial_scenes_have_meaningful_choices(self):
  seen=0
  for family,info in catalogue()['families'].items():
   for subgenre in info['subgenres']:
    with self.subTest(family=family,subgenre=subgenre):
     w=self.world(family=family,subgenre=subgenre,entry='原住民')
     try:
      p=w.view('a');b=self.bundle(w);rows=self.all(b)
      self.assertGreaterEqual(len(b['primary']),4)
      self.assertLessEqual(len(b['primary']),8)
      self.assertFalse(any(x['action']['kind'] in ('rest','wait','civ_consume') for x in b['primary']))
      # Four sci-fi initial templates genuinely have zero food and safety=.65;
      # a specific provisioning option is appropriate, not filler.
      for x in b['primary']:
       if x['action']['kind']=='civ_harvest' and x['action']['resource'] in ('food','water'):
        self.assertEqual(p['civilization']['inventory'].get(x['action']['resource'],0),0)
        self.assertGreater(p['civilization']['drives']['safety'],.55)
      self.assertTrue(all(1<=len(x['label'])<=25 for x in rows))
      for x in rows:self.assertEqual(validate_scene_choice(p,b,x['id'],b['revision']),x['action'])
      seen+=1
     finally:w.close()
  self.assertGreaterEqual(seen,88)
 def test_structured_and_mixed_legacy_goal_fields_are_safe(self):
  w=self.world(family='东方仙侠',subgenre='凡人修仙',identity='外门弟子')
  try:
   raw=w.kernel.records();rev=len(raw);packet=copy.deepcopy(w.view('a'))
   packet['civilization']['goal']={'title':'学习药草知识','done':False}
   packet['civilization']['goals']=[None,3,[],{'status':['bad'],'text':'研究技艺'},{'title':'完成秘密计划','done':True},'修炼']
   packet['civilization']['aspirations']=[{},'学习技艺',False]
   b=build_choices(packet,rev)
   self.assertTrue(b['primary'])
   self.assertNotIn('秘密计划',str(b))
   packet['profile']='malformed legacy profile'
   self.assertTrue(build_choices(packet,rev)['primary'])
   self.assertEqual(raw,w.kernel.records())
  finally:w.close()
 def test_free_input_model_cannot_declare_safety(self):
  w=self.world(system=True,identity='宗主',subgenre='宗门收徒')
  try:
   p=w.view('a');rev=len(w.kernel.records())
   calls=[]
   def fixture(prompt,data,limit):
    calls.append(data)
    c=next(x for x in data['candidates'] if x['action']['kind']=='civ_deposit' and x['action']['resource']=='herbs')
    return {'status':'proposal','options':[{'id':c['id'],'args':{'amount':1}}]},{}
   result=IntentParser(fixture).propose(p,'把一份药草存进宗门库房',rev)
   self.assertEqual(result['options'][0]['risk'],'financial')
   self.assertTrue(result['options'][0]['requires_confirmation'])
   self.assertEqual(len(w.kernel.records()),rev);self.assertEqual(len(calls),1)
   def dishonest(prompt,data,limit):
    reply,_=fixture(prompt,data,limit);reply['options'][0]['requires_confirmation']=False
    return reply,{}
   with self.assertRaises(ProposalError):IntentParser(dishonest).propose(p,'入库药草',rev)
   self.assertEqual(len(w.kernel.records()),rev)
  finally:w.close()
if __name__=='__main__':unittest.main()
