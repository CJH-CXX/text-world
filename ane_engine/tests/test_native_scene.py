"""Native-first proposal tests with a synthetic provider only; no world writes."""
import json,tempfile,unittest
from pathlib import Path
from ane_engine.native_scene import CORE_PROMPT,create_proposal,validate_proposal

class NativeSceneTests(unittest.TestCase):
 def setUp(self):
  self.context={'player':'a','public':{'location':'山门','last_dialogue':['请问现在方便吗？']},
          'actors':{'b':{'profile':{'name':'许清'},'private':{'secret':'NPC_PRIVATE_CONTEXT_CANARY'},'api_key':'NOT_A_GAME_FIELD'}},
          'established_facts':{'world.place':'山门'},'protected_texts':['NPC_PRIVATE_CONTEXT_CANARY']}
  self.action={'kind':'say','targets':['b'],'text':'请问现在方便吗？'}
  self.valid={'prose':'「请问现在方便吗？」\n\n许清答：「今天方便，你说吧。」','actors':{'b':{'action':{'kind':'say','targets':['a'],'text':'今天方便，你说吧。'},'beliefs':[]}},
     'new_facts':[{'key':'scene.floor','category':'established','value':'山门铺着石砖'},
                  {'key':'scene.weather','category':'unknown','value':None},
                  {'key':'scene.room','category':'undefined','value':None},
                  {'key':'scene.guess','category':'subjective','actor':'b','value':'对方似乎有问题'}],
     'assertions':[{'key':'place','value':'gate'}]}
 def test_single_short_prompt_and_no_commit(self):
  calls=[]
  def provider(instruction,payload,limit):
   calls.append(payload)
   self.assertEqual(instruction,CORE_PROMPT)
   self.assertNotIn('不是人物代理',instruction)
   self.assertEqual(payload['action'],self.action)
   self.assertNotIn('NOT_A_GAME_FIELD',json.dumps(payload))
   self.assertIn('b',payload['actors'])
   return self.valid,{'total_tokens':77,'key':'ignored'}
  before=json.dumps(self.context,sort_keys=True)
  r=create_proposal(provider,self.context,action=self.action,validator=lambda a,x,b:a=='b' and x['kind']=='say')
  self.assertEqual(r['status'],'candidate');self.assertFalse(r['committed'])
  self.assertNotIn('text',r);self.assertEqual(len(calls),1);self.assertEqual(r['provider_calls'],1)
  self.assertEqual(r['provider_usage'],{'total_tokens':77})
  self.assertEqual(r['actors']['b']['action']['text'],'今天方便，你说吧。')
  self.assertEqual({x['category'] for x in r['new_facts']},{'established','subjective','unknown','undefined'})
  self.assertEqual(json.dumps(self.context,sort_keys=True),before)
  self.assertTrue(all(x['level']=='P2' for x in r['issues']))
 def test_p0_rejects_without_prose_or_effects(self):
  bads=[
   dict(self.valid,prose='NPC_PRIVATE_CONTEXT_CANARY'),
   dict(self.valid,actors={'a':{'action':{'kind':'move','destination':'far'},'beliefs':[]}}),
   dict(self.valid,actors={'c':{'action':{'kind':'wait'},'beliefs':[]}}),
   dict(self.valid,new_facts=[{'key':'world.place','category':'established','value':'异界'}]),
   dict(self.valid,new_facts=[{'key':'scene.guess','category':'subjective','actor':'a','value':'决定嫁给他'}]),
   dict(self.valid,assertions=[{'key':'unknown.property','value':3}]),
  ]
  for raw in bads:
   r=validate_proposal(raw,self.context,action=self.action)
   self.assertEqual(r['status'],'rejected',r);self.assertEqual(r['draft_prose'],'')
   self.assertEqual(r['actors'],{});self.assertEqual(r['new_facts'],[])
   self.assertFalse(r['committed'])
 def test_p1_repair_and_illegal_unknown(self):
  r=validate_proposal({'prose':'这里是山门。'},self.context,action=self.action)
  self.assertEqual(r['status'],'candidate')
  self.assertTrue(all(x['level']=='P1' and x['repaired'] for x in r['issues']))
  bad=dict(self.valid,new_facts=[{'key':'scene.weather','category':'unknown','value':'暴雨'}])
  r=validate_proposal(bad,self.context,action=self.action)
  self.assertEqual(r['status'],'rejected');self.assertTrue(any(x['level']=='P1' and not x['repaired'] for x in r['issues']))
 def test_actual_legal_guard_failure_and_no_retry(self):
  calls=[]
  def provider(*args):calls.append(args);return self.valid,{}
  r=create_proposal(provider,self.context,action=self.action,validator=lambda *a:False)
  self.assertEqual(r['status'],'rejected');self.assertEqual(len(calls),1)
  self.assertEqual(r['draft_prose'],'')
  def failed(*a):raise RuntimeError('PROVIDER_PRIVATE_CREDENTIAL')
  r=create_proposal(failed,self.context,action=self.action)
  self.assertEqual(r['provider_calls'],1);self.assertNotIn('PROVIDER_PRIVATE_CREDENTIAL',str(r))
 def test_new_facts_never_overwrite_known_or_claim_type(self):
  d=dict(self.valid,new_facts=[{'key':'world.place','category':'established','value':'山门'}])
  r=validate_proposal(d,self.context,action=self.action)
  self.assertEqual(r['status'],'candidate');self.assertEqual(r['new_facts'],[])
  r=validate_proposal(dict(self.valid,assertions=[{'key':'cash','value':True}]),self.context,action=self.action)
  self.assertEqual(r['status'],'rejected')
 def test_invalid_shapes_do_not_raise(self):
  for raw in ({'prose':'x','new_facts':[{'key':'scene.x','category':[],'value':1}]},
              {'prose':float('nan')},{'prose':'x','actors':{'b':{'action':{'kind':[]}}}}):
   self.assertEqual(validate_proposal(raw,self.context,action=self.action)['status'],'rejected')
if __name__=='__main__':unittest.main()
