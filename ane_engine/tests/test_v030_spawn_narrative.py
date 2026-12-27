"""Actual synthetic V030 M9 summon, visible actor names, independent actions.

No real user's world, API, model bill, or private source used.
"""
import json,tempfile,unittest,sys
from pathlib import Path
BASE=Path(__file__).resolve().parents[2]
# Reuse the explicitly SYNTHETIC domain fixture from the verified Lite tests.
sys.path.insert(0,str(BASE/'lite_engine/tests'))
import test_actor_spawn as native
from performance import FastWorld
from portable_engine import portable
from domain_ledger import apply,view
from card_protocol import build_card_catalogue,ref_for
from ane_engine.actor_views import visible_actor_labels,UNKNOWN_CONTACT
from ane_engine import Studio,Settings
from ane_engine.longform import render_episode
from ane_engine.chapter_cards import chapter_card_refs

class SpawnNarrativeTests(unittest.TestCase):
 def setUp(self):
  d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup)
  self.w=FastWorld(Path(d.name)/'world.sqlite',mode='ultra',offline=True);self.addCleanup(self.w.close)
  self.plan=native.fixture();portable.initialize(self.w,self.plan,confirmed=True)
  self.k=self.w.kernel;self.before=self.k.revision();self.initial=self.k.verify()
  self.s=Studio(Path(d.name)/'reader.sqlite');self.addCleanup(self.s.close)
  self.st=Settings(perspective='第三人称限知',psychology='关闭')
  self.other=next(k for k,v in self.initial['actors'].items() if v['name']=='周样')
  self.far=next(k for k,v in self.initial['actors'].items() if v['name']=='顾例')
  self.r=apply(self.k,'a','verified-spawn-story',self.before,'summon1')
  self.new=self.r['spawned']['actor_id'];self.name=self.r['spawned']['name'];self.place=self.r['spawned']['place'];self.rev=self.k.revision()
 def catalogue(self,viewer):
  state=self.k.verify();packet=self.k.packet(state,viewer);labels=visible_actor_labels(self.k,viewer,through=self.k.revision(),state=state,packet=packet)
  places={x:v['label'] for x,v in state['world']['places'].items()}
  return build_card_catalogue(packet,self.k.revision(),people=labels,places=places)
 def card(self,viewer,aid):
  return next((x for x in self.catalogue(viewer)['cards'] if x['ref']==ref_for('character',aid)),None)
 def test_actual_arrival_names_and_cards_at_the_correct_revision(self):
  self.assertEqual(self.k.verify()['world']['positions'][self.new],self.place)
  self.assertNotIn(self.new,visible_actor_labels(self.k,'a',through=self.before))
  self.assertEqual(visible_actor_labels(self.k,'a')[self.new],self.name)
  self.assertEqual(visible_actor_labels(self.k,self.new)[self.new],self.name)
  self.assertEqual(visible_actor_labels(self.k,self.other)[self.new],UNKNOWN_CONTACT)
  self.assertNotIn(self.new,visible_actor_labels(self.k,self.far))
  self.assertEqual(self.card('a',self.new)['title'],self.name)
  self.assertEqual(self.card(self.other,self.new)['title'],UNKNOWN_CONTACT)
  self.assertEqual(self.card('a',self.new)['rows'][0]['value'],'当前在场')
  self.assertNotIn('寻找长期生计',str(self.card('a',self.new)))
  refs=chapter_card_refs(self.catalogue('a'),self.k,'a',self.before,self.rev)
  self.assertIn(ref_for('character',self.new),refs)
  self.assertNotIn(ref_for('character',self.new),chapter_card_refs(self.catalogue(self.other),self.k,self.other,self.before,self.rev))
  self.assertEqual(view(self.k,'a')['balances']['contribution']['amount'],7)
 def test_actual_spawn_receipt_and_spurious_commitments_rejected_live(self):
  prior=self.k.records();events=[];seen=[]
  class Provider:
   def presentation_stream(_,i,p,l,on_delta=None,cancel=None):
    seen.append(p)
    arrival=next(f for f in p['facts'] if f['kind']=='actor_spawn' and f['phase']=='current')
    cost=next(f for f in p['facts'] if f['kind']=='domain_receipt' and f['phase']=='current')
    self.assertEqual(arrival['actor'],self.name);self.assertEqual(p['name_map'][self.new],self.name)
    self.assertIn('实际到达',arrival['text']);self.assertIn('贡献点',cost['text'])
    self.assertIn('10',cost['text']);self.assertIn('7',cost['text'])
    self.assertNotIn('寻找长期生计',str(p));self.assertNotIn('独立旅者',str(p));self.assertNotIn('自行决定',str(p))
    rows=[{'refs':[arrival['id']],'text':self.name+'实际到达了清谈厅。'},
          {'refs':[cost['id']],'text':'贡献点由10变为7。'},
          {'refs':[arrival['id']],'text':self.name+'当即效忠于林试。'},
          {'refs':[arrival['id']],'text':self.name+'有了好感。'},
          {'refs':[arrival['id']],'text':self.name+'正式加入书院。'},
          {'refs':[arrival['id']],'text':self.name+'成功突破。'},
          {'refs':[arrival['id']],'text':self.name+'已经是亲传弟子。'}]
    raw=json.dumps({'paragraphs':rows},ensure_ascii=False);on_delta(raw)
    return {'content':raw,'finish_reason':'stop'},{}
  out=render_episode(self.s,self.k,'test-world','p','a',after=self.before,through=self.rev,settings=self.st,provider=Provider(),on_stream=events.append,card_catalogue=self.catalogue('a'))
  self.assertEqual(len(seen),1,out);self.assertEqual(out['provider_calls'],1);self.assertTrue(out['portable_continuation_used'])
  self.assertEqual(out['literary_status'],'partial',out)
  self.assertIn(self.name,out['text']);self.assertIn('清谈厅',out['text']);self.assertIn('贡献点由10变为7',out['text'])
  self.assertIn(ref_for('character',self.new),out['chapter_card_refs'])
  self.assertGreaterEqual(len(out['rejected_paragraphs']),5)
  for x in ('当即效忠','有了好感','正式加入书院','成功突破','已经是亲传弟子'):
   self.assertNotIn(x,out['text']);self.assertNotIn(x,str(events))
  self.assertEqual(self.k.records(),prior);self.assertFalse(out['canonical'])
  self.assertFalse(any(self.new in g['members'] for g in self.k.verify()['civilization']['groups'].values()))
 def test_real_independent_dialogue_establishes_contact_and_preserves_original_words(self):
  line='我想先看看这里有什么工作能做，别替我答应入门。'
  requests=[]
  def actor_decision(pkt):
   if pkt['actor']==self.new:
    requests.append(pkt)
    self.assertEqual(pkt['profile']['name'],self.name)
    self.assertIn('寻找长期生计',pkt['profile']['aspirations'])
    self.assertNotIn('portable_world',pkt);self.assertNotIn('domain',pkt)
    return {'action':{'kind':'say','targets':['a',self.other],'text':line},'beliefs':[]}
   return {'action':{'kind':'wait'},'beliefs':[]}
  self.k.step(actor_decision,force_actor=self.new)
  end=self.k.revision();self.assertTrue(requests)
  self.assertEqual(visible_actor_labels(self.k,self.other,through=self.rev)[self.new],UNKNOWN_CONTACT)
  self.assertEqual(visible_actor_labels(self.k,self.other,through=end)[self.new],self.name)
  self.assertEqual(self.card(self.other,self.new)['title'],self.name)
  self.assertNotIn(self.new,visible_actor_labels(self.k,self.far))
  for viewer in ('a',self.other,self.new):
   out=self.s.render(self.k,'test-world','p',viewer,after=self.rev,through=end,settings=self.st)
   self.assertIn(self.name,out['text'],(viewer,out));self.assertIn('「'+line+'」',out['text']);self.assertNotIn(self.new,out['text'])
   self.assertNotIn('寻找长期生计',out['text'])
  prior=self.k.records();seen=[]
  def provider(i,p,l):
   seen.append(p)
   f=next(v for v in p['facts'] if v['kind']=='say' and v['phase']=='current' and v.get('quote')==line)
   self.assertEqual(f['actor'],self.name)
   self.assertNotIn('寻找长期生计',str(p))
   return {'paragraphs':[{'refs':[f['id']],'text':self.name+'说：{{Q:'+f['id']+'}}'}]},{}
  out=render_episode(self.s,self.k,'test-world','p','a',after=self.rev,through=end,settings=self.st,provider=provider,card_catalogue=self.catalogue('a'))
  self.assertEqual(len(seen),1,out);self.assertIn('「'+line+'」',out['text']);self.assertNotIn(self.new,out['text'])
  self.assertNotIn(ref_for('character',self.new),out['chapter_card_refs'])
  self.assertEqual(prior,self.k.records())

 def test_real_independent_join_allows_exact_group_but_not_invented_rank(self):
  from ane_engine.presentation import normalize_response,screen_paragraphs
  form={'kind':'civ_form','group':'circle_test','group_type':'informal'}
  self.k.step(lambda p:{'action':form if p['actor']=='a' else {'kind':'wait'},'beliefs':[]},force_actor='a')
  before=self.k.revision()
  join={'kind':'civ_join','group':'circle_test'}
  self.k.step(lambda p:{'action':join if p['actor']==self.new else {'kind':'wait'},'beliefs':[]},force_actor=self.new)
  end=self.k.revision()
  self.assertIn(self.new,self.k.verify()['civilization']['groups']['circle_test']['members'])
  f=next(x for x in self.k.collect('actor',self.new,after=before,through=end)['facts'] if x['kind']=='civ_join')
  actual={'id':f['id'],'kind':f['kind'],'phase':'current','actor':self.name,'text':f['sentence']}
  rows,flags=normalize_response({'paragraphs':[{'refs':[f['id']],'text':self.name+'加入了circle_test。'},{'refs':[f['id']],'text':self.name+'正式加入其他宗门。'},{'refs':[f['id']],'text':self.name+'已经是宗主亲传弟子。'}]})
  good,bad,_,_=screen_paragraphs(rows,[actual],[actual],flags,[0,800],spawn_context=True,spawned_labels=(self.name,))
  self.assertEqual(len(good),1,bad);self.assertEqual({x['paragraph'] for x in bad},{1,2})

if __name__=='__main__':unittest.main()
