"""Actual long-history native memory tests. All actors and wire responses synthetic."""
import json,os,sys,tempfile,unittest
from pathlib import Path
from contextlib import closing
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[os.environ['TW_TEST_PACKAGE_ROOT']] if 'TW_TEST_PACKAGE_ROOT' in os.environ else [str(ROOT/'mobile_integration/assets'),str(ROOT/'lite_engine'),str(ROOT)]
from ane_engine.native_memory import scene_memory,select_established,typed_memory,actor_recall
from ane_engine.native_scene import validate_proposal
from performance import FastWorld
from engine.acwk import native_scene_index
import mobile

class NativeMemory(unittest.TestCase):
 def test_owner_scoped_exact_privacy_and_undefined_details(self):
  ctx={'player':'a','public':{},'actors':{'b':{'observations':[{'id':'e1','text':'本人的隐秘笔记 PRIVATE_B_SECRET_123。'}]},
       'c':{'observations':[{'id':'e2','text':'本人的另一份笔记 PRIVATE_C_SECRET_123。'}]}},'established_facts':{}}
  action={'kind':'wait'}
  def out(actor,text,prose='故事继续。'):
   return {'prose':prose,'actors':{actor:{'action':{'kind':'say','targets':['a'],'text':text},'beliefs':[]}},'new_facts':[]}
  r=validate_proposal(out('c','PRIVATE_B_SECRET_123'),ctx,action=action)
  self.assertEqual(r['status'],'rejected');self.assertEqual(r['draft_prose'],'')
  self.assertTrue(any(x['code']=='foreign_actor_private_memory' for x in r['issues']))
  r=validate_proposal(out('b','不谈这件事。','PRIVATE_B_SECRET_123'),ctx,action=action)
  self.assertEqual(r['status'],'rejected')
  # A character's deliberate own disclosure may appear as testimony, not
  # as an objective world statement. A different actor cannot authorize it.
  line='本人的隐秘笔记 PRIVATE_B_SECRET_123。'
  r=validate_proposal(out('b',line,'对方说：「'+line+'」'),ctx,action=action)
  self.assertEqual(r['status'],'candidate')
  bad=out('b',line,'对方说：「'+line+'」');bad['new_facts']=[{'key':'world.secret','category':'established','value':line}]
  self.assertEqual(validate_proposal(bad,ctx,action=action)['status'],'rejected')
  ctx['established_facts']={'scene.known':'真实房间。'}
  unknown=out('b','不谈这件事。');unknown['new_facts']=[{'key':'scene.known','category':'undefined','value':None}]
  self.assertEqual(validate_proposal(unknown,ctx,action=action)['status'],'rejected')
 def test_wire_has_no_gap_or_false_shared_recollection(self):
  from ane_engine.native_memory import focus_history
  from ane_engine.native_writer import writing_view
  def row(text,**kwargs):
   return {'native_scene':dict(schema='tw.native-scene/1',player='a',prose=text,**kwargs)}
  def ask(q,r):
   return row('我暗暗记下红签。「'+q+'」岑舟答道：「'+r+'」',
        continuity={'actions':[['ask','岑舟',q]],'patch':{'lines':{'岑舟':2}}})
  def wire(rows,q):
   pub={'player_input':'问岑舟，'+q,'local_steps':[['ask','岑舟',q]],
        'past_visible_events':[{'text':'另一处的信箱里藏着底片。'}]}
   focus_history(pub,rows,'a')
   return writing_view({'player':'a','public':pub,'actors':{},'request':pub['player_input']})
  rows=[ask('蓝绳的暗号呢？','两短一长。')]
  for i in range(12):
   rows.append(ask('第%d排呢？'%i,'空的。'))
   view=wire(rows,'蓝绳的暗号呢？')
   self.assertIn('两短一长',str(view),i)
   self.assertNotIn('红签',str(view),i)
   self.assertNotIn('底片',str(view),i)
   self.assertLessEqual(len(view.get('上文',[])),2)
   self.assertLessEqual(len(view.get('读者见过',[])),3)
  rows.extend([row('我独自拆开琥珀色的信封。'),row('天台空无一人。')])
  unrelated=wire(rows,'晚饭吃什么？')
  self.assertNotIn('琥珀',str(unrelated))
  self.assertNotIn('两短一长',str(unrelated))
  self.assertNotIn('上文',unrelated)
  self.assertNotIn('读者见过',unrelated)
  self.assertIn('两短一长',str(wire(rows,'蓝绳的暗号呢？')))
  self.assertIn('琥珀',str(scene_memory(rows,'a','信封')))
 def test_fixed_speech_requires_actual_listeners(self):
  from ane_engine.native_memory import focus_history
  def say(actor,targets,text):
   return {'actor':actor,'action':{'kind':'say','targets':targets,'text':text},'status':'accepted'}
  def recall(*audience):
   pub={'focus_targets':list(audience),'player_input':'底片的去向？'}
   focus_history(pub,[{'native_scene':{'schema':'tw.native-scene/1','player':'a',
       'prose':'我把纸条悄悄藏好。「底片的去向？」「在暗房。」「我去找蓝帽子。」',
       'claims':[say('a',['b'],'底片的去向？'),say('b',['a'],'在暗房。'),say('c',['a'],'我去找蓝帽子。')]}}],'a')
   return str(pub['recent_scenes'])
  self.assertIn('在暗房',recall('b'))
  self.assertNotIn('蓝帽子',recall('b'))
  self.assertNotIn('纸条',recall('b'))
  self.assertIn('蓝帽子',recall('c'))
  self.assertNotIn('暗房',recall('c'))
  self.assertNotIn('底片',recall('b','c'))
  self.assertNotIn('蓝帽子',recall('b','c'))
 def test_native_history_scope_and_relevant_index(self):
  # Actual ledger validation tested below; here isolate selector semantics
  # including another player's native prose and raw unrelated event bodies.
  rows=[{'kind':'batch','native_scene':{'schema':'tw.native-scene/1','player':'a',
           'prose':'旧院玄石信封藏在窗边。','new_facts':[]}}]
  for i in range(40):rows.append({'kind':'batch','native_scene':{'schema':'tw.native-scene/1','player':'a',
        'prose':'目前只是在庭院等待。','new_facts':[]},'private_data':'RAW_DATABASE_CANARY'})
  rows.append({'kind':'batch','native_scene':{'schema':'tw.native-scene/1','player':'other','prose':'OTHER_READER_CANARY','new_facts':[]}})
  m=scene_memory(rows,'a','玄石信封',[
       {'seq':50,'id':'E50.1','kind':'observation','sentence':'RAW_PRIVATE_OBSERVATION_CANARY'},
       {'seq':50,'id':'E50.2','kind':'say','sentence':'对方说：','quote':'玄石信封曾放这里。'}])
  self.assertEqual(m['relevant_scenes'][0]['revision'],1)
  self.assertIn('玄石信封',str(m));self.assertIn('E50.2',str(m))
  self.assertNotIn('CANARY',str(m))
  known={f'scene.fact_{i}':f'第{i}件庭院物件' for i in range(90)}
  known['scene.old']='玄石信封在窗边。'
  chosen,index=select_established(known,'玄石信封')
  self.assertIn('scene.old',chosen);self.assertGreater(index['omitted_count'],0)
  self.assertEqual(index['known_count'],len(known));self.assertLessEqual(len(json.dumps(chosen,ensure_ascii=False)),11000)
 def run_long(self,family,subgenre):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d)
   def call(op,**q):return mobile.handle({'root':d,'op':op,**q})
   created=call('preview',source='合成原生长期记忆测试',config={'family':family,'subgenre':subgenre,'seed':23,'character':{'name':'陆原'}})
   wid=call('create',token=created['token'],mode='ultra')['id']
   path=root/(wid+'.sqlite')
   with closing(FastWorld(path,offline=True)) as w:
    peers=[x for x in w.view('a')['world']['nearby'] if x!='a'];peer=peers[0]
    first_time=w.view('a')['time']
    private='玄石信封附页记着 PRIVATE_NPC_ONLY_123，尚未告诉任何人。'
    w.kernel.schedule(first_time,peer,private)
    # Legacy actor-visible fact before native mode begins.
    legacy={'kind':'say','targets':[peer],'text':'玄石信封是我之前见到的。'}
    def legacy_decide(ps):return [{'action':legacy if p['actor']=='a' else {'kind':'wait'},'beliefs':[]} for p in ps]
    w.kernel.step(None,autonomous=True,force_actor='a',batch_decide=legacy_decide,interactive_action=legacy)
    old=w.kernel.records();first=None;captured=[]
    def turn(text,i):
     a={'kind':'say','targets':[peer],'text':text}
     context=mobile.native_context(w,wid,root,text)
     before=w.kernel.records()
     def provider(prompt,p,limit):
      captured.append(p)
      facts=[]
      if i==0:
       facts=[{'key':'scene.old_envelope','category':'established','value':'窗边有一封玄石信封。'},
              {'key':'world.unverified_rumor','category':'unknown','value':None},
              {'key':'scene.paint','category':'undefined','value':None},
              {'key':'scene.private_opinion','category':'subjective','actor':peer,'value':'玄石信封的颜色让人难以判断。'}]
      elif i==1:
       facts=[{'key':'scene.paint','category':'established','value':'旁边的墙是素色。'}]
      elif i<27:
       facts=[{'key':f'scene.item_{i}_a','category':'established','value':'院中摆着普通物件。'},
              {'key':f'scene.item_{i}_b','category':'established','value':'墙上有一处旧纹样。'}]
      else:
       self.assertIn('scene.old_envelope',p['established_facts'])
       self.assertGreater(p['established_index']['omitted_count'],0)
       self.assertTrue(any('玄石信封' in x['excerpt'] for x in p['public']['relevant_scenes']))
       self.assertTrue(any('玄石信封' in x['text'] for x in p['public']['past_visible_events']))
       self.assertNotIn('PRIVATE_NPC_ONLY_123',str(p['public']))
       self.assertIn('PRIVATE_NPC_ONLY_123',str(p['actors'][peer]['recall']))
       self.assertTrue(all('PRIVATE_NPC_ONLY_123' not in str(v) for k,v in p['actors'].items() if k!=peer))
       self.assertTrue(any(f['category']=='subjective' and f['key']=='scene.private_opinion' for f in p['actors'][peer]['native_subjective_memory']))
       self.assertTrue(all(not v.get('native_subjective_memory') for k,v in p['actors'].items() if k!=peer))
       statuses={f['key']:f['category'] for f in p['public']['objective_uncertainty']}
       self.assertEqual(statuses.get('world.unverified_rumor'),'unknown')
       self.assertNotIn('scene.paint',statuses)
       facts=[{'key':'scene.new_detail','category':'established','value':'窗旁还有一张旧桌。'}]
      prose='你说：「'+text+'」'
      if i==0:prose+='窗边有一封玄石信封。'
      return {'prose':prose,'actors':{aid:{'action':{'kind':'wait'},'beliefs':[]} for aid in p['actors']},
              'new_facts':facts,'assertions':[]},{}
     r=w.native_step('a',a,len(before),context=context,provider=provider)
     self.assertEqual(r['provider_calls'],1);self.assertEqual(w.kernel.records()[:len(before)],before)
     return r
    for i in range(27):
     turn('玄石信封的事以后再说。' if i==0 else '今天照常做事。',i)
    last=turn('我想问之前那封玄石信封。',27)
    self.assertIn('玄石信封',last['native_scene']['prose']);rows=w.kernel.records()
    self.assertEqual(len(rows),len(old)+28);self.assertEqual(rows[:len(old)],old)
    full=native_scene_index(rows)
    self.assertEqual(full['scene.old_envelope'],'窗边有一封玄石信封。')
    self.assertIn('scene.new_detail',full);self.assertGreater(len(full),48)
    # Immutable conflict uses FULL index, even if lore is absent from current selection.
    omitted=next(k for k in full if k not in captured[-1]['established_facts'] and k!='scene.new_detail')
    def wrong(prompt,p,limit):
     return {'prose':'你说：「今天照常做事。」','actors':{aid:{'action':{'kind':'wait'},'beliefs':[]} for aid in p['actors']},
             'new_facts':[{'key':omitted,'category':'established','value':'从来不存在。'}]},{}
    a={'kind':'say','targets':[peer],'text':'今天照常做事。'}
    with self.assertRaisesRegex(ValueError,'native scene rejected'):
     w.native_step('a',a,len(rows),context=mobile.native_context(w,wid,root,a['text']),provider=wrong)
    self.assertEqual(w.kernel.records(),rows);self.assertTrue(w.kernel.verify())
    # Freeform selection retrieves the same bounded narrator memory, but
    # even an old fact omitted from its prompt cannot be overwritten.
    free_calls=[]
    name=w.view(peer)['profile']['name']
    words='请问'+name+'，之前那封玄石信封在哪里？'
    def choose(prompt,p,limit):
     free_calls.append(p)
     self.assertIn('scene.old_envelope',p['established_facts'])
     self.assertGreater(p['established_index']['omitted_count'],0)
     self.assertTrue(any('玄石信封' in x['text'] for x in p['public']['past_visible_events']))
     self.assertNotIn('PRIVATE_NPC_ONLY_123',str(p['public']))
     self.assertTrue(all('PRIVATE_NPC_ONLY_123' not in str(v) for k,v in p['actors'].items() if k!=peer))
     self.assertNotIn('pending_speech',p['actors'][peer])
     c=next(x for x in p['candidates'] if x['action']['kind']=='say')
     self.assertIn(peer,c['slots']['targets']['values'])
     due=set(p['base_due_npcs'])|({peer}&set(p['eligible_speech_recipients']))
     actors={aid:{'action':{'kind':'wait'},'beliefs':[]} for aid in due}
     return {'status':'proposal','selection':{'id':c['id'],'args':{'text':words,'targets':[peer]}},
             'prose':'你说：「'+words+'」','actors':actors,
             'new_facts':[{'key':next(k for k in full if k not in p['established_facts']),
                           'category':'established','value':'从来不存在。'}],
             'assertions':[]},{}
    proposal=w.native_freeform_proposal('a',words,len(rows),context=mobile.native_context(w,wid,root,words),provider=choose)
    self.assertEqual(proposal['status'],'clarify')
    self.assertEqual(len(free_calls),1);self.assertEqual(w.kernel.records(),rows)
    def answer(prompt,p,limit):
     # A real received NPC answer, not a narration of an unanswered request.
     raw,_=choose(prompt,p,limit)
     raw['new_facts']=[]
     self.assertIn(peer,raw['actors'])
     reply='这件事，我没有把握。'
     raw['actors'][peer]={'action':{'kind':'say','targets':['a'],'text':reply},'beliefs':[]}
     raw['prose']+='\n\n对方说：「'+reply+'」'
     return raw,{}
    proposal=w.native_freeform_proposal('a',words,len(rows),context=mobile.native_context(w,wid,root,words),provider=answer)
    self.assertEqual(proposal['status'],'proposal')
    shown=w.native_commit_prepared('a',proposal,len(rows))
    self.assertEqual(shown['provider_calls'],0);self.assertEqual(len(free_calls),2)
    final=w.kernel.records()[-1]
    self.assertTrue(any(x['actor']==peer and x['action'].get('text')=='这件事，我没有把握。' and x['status']=='accepted' for x in final['results']))
    self.assertEqual(w.kernel.records()[:len(rows)],rows)
    rows=w.kernel.records()
   with closing(FastWorld(path,offline=True)) as reopened:
    self.assertEqual(reopened.kernel.records(),rows);self.assertEqual(native_scene_index(rows),full)
   print('Native memory',family,subgenre,'28 real scenes',len(full),'immutable lore facts; exact reopen and blocked overwrite')
 def test_long_actual_cultivation(self):self.run_long('东方仙侠','凡人修仙')
 def test_long_actual_urban(self):self.run_long('都市日常','校园恋爱')
if __name__=='__main__':unittest.main(verbosity=2)

