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
 def test_minimal_model_json_and_known_fact(self):
  value={'narrative':'请问现在方便吗？\n\n许清回答，今天方便，你说吧。',
         'npc_actions':[{'actor_id':'b','kind':'say','targets':['a'],'text':'今天方便，你说吧。'}],
         'new_facts':[{'key':'world.place','category':'established','value':'山门'}],
         'assertions':None}
  wrapped={'content':'```json\n'+json.dumps(value,ensure_ascii=False)+'\n```','finish_reason':'stop'}
  r=validate_proposal(wrapped,self.context,action=self.action,validator=lambda a,x,b:a=='b' and x['kind']=='say')
  self.assertEqual(r['status'],'candidate',r);self.assertEqual(r['new_facts'],[])
  self.assertEqual(r['actors']['b']['action']['text'],'今天方便，你说吧。')
  self.assertEqual(r['draft_prose'].count('「请问现在方便吗？」'),1)
  self.assertEqual(r['draft_prose'].count('「今天方便，你说吧。」'),1)
  self.assertIn('exact_dialogue_restored',[x['code'] for x in r['issues']])
  self.assertIn('alias_normalized',[x['code'] for x in r['issues']])
 def test_omitted_speech_substring_does_not_nest_quote(self):
  value={'prose':'对方答：「你好，欢迎。」','actors':{'b':{'kind':'say','targets':['a'],'text':'你好，欢迎。'}}}
  r=validate_proposal(value,self.context,action={'kind':'say','targets':['b'],'text':'你好'})
  self.assertEqual(r['status'],'candidate',r)
  self.assertIn('「你好，欢迎。」',r['draft_prose'])
  self.assertIn('「你好」',r['draft_prose'])
  self.assertNotIn('「「',r['draft_prose'])
  self.assertLess(r['draft_prose'].index('「你好」'),r['draft_prose'].index('「你好，欢迎。」'))
 def test_missing_fields_and_bad_envelopes(self):
  value={'prose':'你在山门停了一会儿。','actors':{'b':{'action':'wait','beliefs':None}}}
  r=validate_proposal(value,self.context,action={'kind':'wait'},validator=lambda a,x,b:x=={'kind':'wait'})
  self.assertEqual(r['status'],'candidate',r);self.assertEqual(r['actors']['b']['action'],{'kind':'wait'})
  from ane_engine.native_scene import proposal_diagnostic
  for bad,code in (({'content':'{"prose":"x","prose":"y"}','finish_reason':'stop'},'duplicate_json_key'),
                   ({'content':'{"prose":"x"}','finish_reason':'length'},'provider_incomplete'),
                   ({'prose':'x','narrative':'y'},'unknown_top_level_fields'),
                   ({'prose':'「伪造的原话。」','actors':{'b':{'kind':'wait'}}},'unverified_dialogue')):
   r=validate_proposal(bad,self.context,action={'kind':'wait'})
   self.assertEqual(r['status'],'rejected');self.assertIn(code,proposal_diagnostic(r)['codes'])
 def test_native_transport_json_mode_only(self):
  from lite import DeepSeek
  from unittest.mock import patch
  from io import BytesIO
  reqs=[]
  def wire(req,timeout):
   reqs.append(json.loads(req.data))
   return BytesIO(json.dumps({'choices':[{'finish_reason':'stop','message':{'content':'{}'}}],'usage':{}}).encode())
  with patch('lite.open_model',side_effect=wire):
   client=DeepSeek('SYNTHETIC_NOT_REAL')
   client.presentation('prompt',{'schema':'tw.ane.native_scene/1'},1000)
   client.presentation('prompt',{'schema':'tw.native-freeform/1'},1000)
   client.presentation('prompt',{'facts':[]},1000)
  self.assertEqual(reqs[0]['response_format'],{'type':'json_object'})
  self.assertEqual(reqs[1]['response_format'],{'type':'json_object'})
  self.assertNotIn('response_format',reqs[2]);self.assertEqual(reqs[2]['messages'][0]['content'],'prompt')
 def test_invalid_shapes_do_not_raise(self):
  for raw in ({'prose':'x','new_facts':[{'key':'scene.x','category':[],'value':1}]},
              {'prose':float('nan')},{'prose':'x','actors':{'b':{'action':{'kind':[]}}}}):
   self.assertEqual(validate_proposal(raw,self.context,action=self.action)['status'],'rejected')

class LegacySceneTests(unittest.TestCase):
 def test_static_labels_and_default_perspective(self):
  from ane_engine import Studio,Settings
  from ane_engine.studio import _variants
  self.assertEqual(Settings().perspective,'第二人称')
  with tempfile.TemporaryDirectory() as d:
   s=Studio(Path(d)/'profile.sqlite')
   try:
    self.assertEqual(s.settings('new').perspective,'第二人称')
    s.set_settings('old',perspective='第一人称')
    self.assertEqual(s.settings('old').perspective,'第一人称')
    f={'actor':'b','kind':'civ_teach','sentence':'b向我传授了药草知识。'}
    self.assertEqual(_variants(f,Settings(), '陈澜','a',{'b':'许清'})[0],'许清向你传授了药草知识。')
   finally:s.close()
 def test_actual_teaching_fallback_keeps_result_and_names(self):
  from ane_engine import Studio,Settings
  from ane_engine.longform import render_episode
  from v032_scene_fixture_worlds import build,settle
  with tempfile.TemporaryDirectory() as d:
   w=build(Path(d)/'scene.sqlite','cultivation')
   s=Studio(Path(d)/'reader.sqlite')
   try:
    a,b=settle(w,[('b',{'kind':'civ_teach','target':'a','topic':'herbal_knowledge'})]);ledger=w.kernel.records()
    r=render_episode(s,w.kernel,'w','reader','a',after=a,through=b,settings=Settings(),provider=None)
    self.assertIn('贺青',r['text']);self.assertIn('药草知识',r['text']);self.assertNotIn('b向',r['text'])
    self.assertEqual(r['provider_calls'],0);self.assertEqual(w.kernel.records(),ledger)
   finally:s.close();w.close()
 def test_scene_repair_preserves_quotes_and_rejects_invented_inner(self):
  from ane_engine.presentation import normalize_response,screen_paragraphs
  src=[{'id':'S2.1','phase':'snapshot','kind':'location','text':'玩家当前所在地点：药田。'},
       {'id':'E2.1','phase':'current','kind':'say','actor':'陈澜','text':'陈澜说：','quote':'你叫什么名字？'},
       {'id':'E2.2','phase':'current','kind':'say','actor':'许清','text':'许清说：','quote':'许清，你叫我许师兄就好。'}]
  rows,flags=normalize_response({'paragraphs':[{'refs':['S2.1','E2.1'],'text':'玩家当前所在地点：药田。你问：{{Q:E2.1}}。'},
        {'refs':['E2.2'],'text':'许清说：{{Q:E2.2}}。话问出口还没结果。'},
        {'refs':['E2.2'],'text':'你心想，他值得信任。'}]})
  accepted,bad,*_=screen_paragraphs(rows,src,src[1:],flags,[100,400],player_name='陈澜',psychology='适中')
  text=''.join(p['text'] for p in accepted)
  self.assertIn('「你叫什么名字？」',text);self.assertIn('「许清，你叫我许师兄就好。」',text)
  self.assertNotIn('玩家当前所在地点',text);self.assertNotIn('话问出口还没结果',text)
  self.assertTrue(any(x['reason']=='unsupported_player_inner' for x in bad),bad)

if __name__=='__main__':unittest.main()
