"""V032 actual M9/SSE reader scenes. No real API. No user archive."""
import io,json,re,tempfile,unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch
from ane_engine import Studio,Settings
from ane_engine.longform import render_episode
from ane_engine.presentation import normalize_response,screen_paragraphs
from ane_engine.streaming import complete_rows
from ane_engine.organization_facts import visible_membership_facts
from performance import FastWorld
from lite import DeepSeek
from v032_scene_fixture_worlds import CASES,build,settle

FIX=json.loads((Path(__file__).parent/'v032_scene_native_fixture.json').read_text())
def sse(obj):return ('data: '+json.dumps(obj,ensure_ascii=False,separators=(',',':'))+'\r\n\r\n').encode()
def chunk(text=None,finish=None):return sse({'choices':[{'index':0,'delta':{'content':text} if text is not None else {},'finish_reason':finish}]})
DONE=b'data: [DONE]\n\n'
class Split(io.BytesIO):
 def read1(self,n):return self.read(min(11,n))

def raw_response(fixture):
 if fixture['format']=='plaintext':
    return '\n'.join(p['text']+'〔'+','.join(p['refs'])+'〕' for p in fixture['paragraphs'])+'\n'
 return json.dumps({'paragraphs':fixture['paragraphs']},ensure_ascii=False,separators=(',',':'))

class SceneMaterialTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.path=Path(self.temp.name)
  self.st=Settings(perspective='第三人称限知',psychology='关闭')
 def run_case(self,mode,add_invalid=False):
  c=CASES[mode];path=self.path/(mode+'.sqlite');w=build(path,mode);self.addCleanup(w.close)
  s=Studio(self.path/(mode+'-reader.sqlite'));self.addCleanup(s.close)
  for i,actions in enumerate(c['chapters']):
   after,through=settle(w,actions);ledger=w.kernel.records();calls=[];events=[]
   fixture=FIX[mode][i]
   raw=raw_response(fixture)
   if add_invalid and not i:
    assert fixture['format']=='plaintext'
    ps=raw.splitlines();ps.insert(2,'对方忽然爱上周远，并送出1000灵石。〔E999.1〕')
    raw='\n'.join(ps)+'\n'
   def transport(req,timeout):
    data=json.loads(req.data);p=json.loads(data['messages'][1]['content']);calls.append(p)
    self.assertTrue(data['stream']);self.assertNotIn('V032_PRIVATE_OTHER_ACTOR_CANARY',str(p))
    self.assertNotIn('V032_UNVISITED_SETTING_CANARY',str(p))
    self.assertIn('scene_material',p);self.assertEqual(p['scene_material']['schema'],'tw.ane.scene_material/1')
    self.assertEqual(p['settled_interval']['after'],after);self.assertEqual(p['settled_interval']['through'],through)
    facts={f['id']:f for f in p['facts']};material=p['scene_material']
    self.assertTrue(material['start_refs']);self.assertTrue(material['setting_refs'])
    self.assertTrue(all(facts[x]['phase']=='snapshot' for x in material['start_refs']+material['setting_refs']+material['end_state_refs']))
    self.assertEqual(material['last_event_ref'],p['current_ref_ids'][-1])
    self.assertTrue(set(x for g in material['stages'] for x in g['refs'])<=set(p['current_ref_ids']))
    self.assertTrue(set(x for r in fixture['paragraphs'] for x in r['refs'])<=set(facts))
    # Actual label and NPC speech authority from the same revision, never raw
    # actor IDs or hidden goal/financial state.
    self.assertTrue(all(f['text'].startswith(c['npc']) for f in facts.values() if f.get('phase')=='current' and f.get('kind')=='say' and f.get('actor')==c['npc']))
    if mode=='sect' and not i:
     membership=next(f for f in facts.values() if f['kind']=='civ_member_change' and f['phase']=='current')
     self.assertEqual(membership['membership']['status'],'joined');self.assertEqual(membership['membership']['member'],c['npc'])
     joinseq=int(membership['id'][1:].split('.')[0]);self.assertIn('b',w.kernel.state(through=joinseq)['civilization']['groups']['opening_sect']['members'])
     self.assertEqual(visible_membership_facts(w.kernel,ledger,'c',after,through),[])
    return Split(b''.join(chunk(raw[j:j+17]) for j in range(0,len(raw),17))+chunk(finish='stop')+DONE)
   with patch('lite.open_model',side_effect=transport):
    r=render_episode(s,w.kernel,'world','reader','a',after=after,through=through,scene={'scene':c['scene']},settings=self.st,provider=DeepSeek('V032_SYNTHETIC_NOT_A_KEY',timeout=2),on_stream=events.append)
   self.assertEqual(w.kernel.records(),ledger);self.assertFalse(r['canonical'])
   self.assertEqual(r['provider_calls'],1);self.assertEqual(len(calls),1)
   self.assertEqual(r['scene_material_status'],'included')
   self.assertEqual(r['stream_status'],'live');self.assertTrue(any(e['type']=='paragraph' for e in events))
   self.assertEqual(events[-1]['type'],'final');self.assertTrue(events[-1]['replace'])
   self.assertEqual(r['streamed_paragraph_count'],len([e for e in events if e['type']=='paragraph']))
   self.assertNotIn('1000灵石',r['text']);self.assertNotIn('1000灵石',str(events))
   self.assertEqual(r['factual_patch_count'],0,r)
   self.assertEqual(r['literary_status'],'partial' if add_invalid and not i else 'editorial',r)
   self.assertEqual(len(r['rejected_paragraphs']),int(bool(add_invalid and not i)),r)
   # Count repeats exactly per actual action; explicit references must
   # disambiguate two identical commonplace direct quotes in same chapter.
   speech=Counter(x['text'] for a,x in actions if x['kind']=='say')
   for line,n in speech.items():self.assertEqual(r['text'].count('「'+line+'」'),n,(mode,i,line,r['text']))
   if not i:
    self.assertGreaterEqual(r['length_chars'],r['target_chars'][0],r);self.assertLessEqual(r['length_chars'],r['target_chars'][1],r)
   else:
    self.assertTrue(r['length_warning']);self.assertLess(r['length_chars'],r['target_chars'][0])
   if mode=='sect' and not i:self.assertIn('温荷实际加入初建宗门',r['text'])
   if mode=='cultivation':self.assertNotIn('成功突破',r['text'])
   saved=s.db.execute('SELECT result FROM ane_passage WHERE id=?',(r['passage_id'],)).fetchone()
   self.assertEqual(json.loads(saved[0])['text'],r['text'])
   print('V032 real scene',mode,i+1,'batches',through-after,'chars',r['length_chars'],'target',r['target_chars'],'format',r['output_format'],'accepted',r['presentation_diagnostics']['prechecked_paragraphs'],'rejected',len(r['rejected_paragraphs']),'calls',r['provider_calls'])
  w.close()
  with FastWorldContext(path) as reopened:self.assertEqual(reopened.kernel.records(),ledger)
 def test_urban_actual_cited_single_newlines_repeat_quote_and_short_followup(self):self.run_case('urban')
 def test_cultivation_actual_attempt_failure_teach_paid_work_and_short_followup(self):self.run_case('cultivation')
 def test_sect_actual_varying_npc_own_roster_and_short_followup(self):self.run_case('sect')
 def test_bad_single_line_does_not_pollute_good_siblings_or_stream(self):self.run_case('urban',add_invalid=True)
 def test_completed_plaintext_only_explicit_boundaries_not_unknown_tail(self):
  raw='甲说：「好。」〔E2.1〕\n乙说：「好。」〔E3.1〕\n未完成的尾段。'
  rows,fmt=complete_rows(raw);self.assertEqual(fmt,'plaintext_prefix');self.assertEqual(len(rows),2)
  p,flags=normalize_response(raw)
  self.assertEqual(len(p),3);self.assertEqual(p[0]['refs'],['E2.1']);self.assertEqual(p[1]['refs'],['E3.1'])
  self.assertEqual(complete_rows('任意无引用行\n只是继续同段')[0],[])
  src=[{'id':'E2.1','phase':'current','actor':'甲','kind':'say','text':'甲说：','quote':'好。'}, {'id':'E3.1','phase':'current','actor':'乙','kind':'say','text':'乙说：','quote':'好。'}]
  ok,bad,*_=screen_paragraphs(p[:2],src,src,flags,[400,800])
  self.assertEqual(len(ok),2);self.assertFalse(bad)
  p2,f2=normalize_response('「好。」')
  ok,bad,*_=screen_paragraphs(p2,src,src,f2,[400,800])
  self.assertEqual(ok,[]);self.assertEqual(bad[0]['reason'],'unrecorded_direct_speech')
 def test_small_input_budget_omits_optional_scene_not_actual_events(self):
  from ane_engine.repository import js
  w=build(self.path/'budget.sqlite','urban');self.addCleanup(w.close)
  after,through=settle(w,CASES['urban']['chapters'][1]);prior=w.kernel.records()
  st=Studio(self.path/'budget-reader.sqlite');self.addCleanup(st.close);calls=[]
  def writer(i,p,limit):
   self.assertLessEqual(len(i)+len(js(p)),4000)
   self.assertFalse(any(f['kind'] in ('owned_cash','owned_inventory','scene_role') for f in p['facts']))
   self.assertEqual(len(p['current_ref_ids']),2)
   f=[x for x in p['facts'] if x['phase']=='current'];calls.append(len(p['facts']))
   return {'paragraphs':[{'refs':[x['id']],'text':x['text']+'{{Q:'+x['id']+'}}'} for x in f]},{}
  r=render_episode(st,w.kernel,'w','reader','a',after=after,through=through,provider=writer,settings=self.st,config={'max_input_chars':4000})
  self.assertEqual(len(calls),1);self.assertEqual(r['provider_calls'],1);self.assertIn(r['scene_material_status'],('included','omitted_budget'));self.assertEqual(r['editorial_scope'],'focused_dialogue')
  self.assertEqual(r['scene_weight'],'过渡');self.assertEqual(r['target_chars'],[100,260]);self.assertEqual(r['factual_patch_count'],0)
  self.assertEqual(w.kernel.records(),prior)
 def test_roster_narrow_actual_event_and_block_unsupported_ranks(self):
  w=build(self.path/'roster.sqlite','sect');self.addCleanup(w.close)
  k=w.kernel;before,after=settle(w,CASES['sect']['chapters'][0]);rows=k.records()
  a=visible_membership_facts(k,rows,'a',before,after)
  self.assertEqual(len(a),1);f=a[0];self.assertEqual(f['membership']['status'],'joined')
  self.assertEqual(visible_membership_facts(k,rows,'c',before,after),[])
  self.assertEqual(visible_membership_facts(k,rows,None,before,after),[])
  self.assertEqual(visible_membership_facts(k,rows,'b',before,after),[])
  st=Studio(self.path/'roster-reader.sqlite');self.addCleanup(st.close)
  one=f['seq'];r=render_episode(st,k,'w','reader','a',after=one-1,through=one,provider=None,settings=self.st)
  self.assertIn('温荷',r['text']);self.assertIn('实际加入',r['text'])
  outsider=st.render(k,'w','reader','c',after=one-1,through=one,settings=self.st)
  self.assertFalse(any('温荷' in p['text'] and '实际加入' in p['text'] for section in outsider.get('sections',[]) for p in section.get('paragraphs',[])))
  event={'id':f['id'],'phase':'current','kind':f['kind'],'text':f['sentence'],'actor':'温荷','membership':f['membership']}
  p,flags=normalize_response({'paragraphs':[{'refs':[f['id']],'text':'温荷实际加入初建宗门。'},{'refs':[f['id']],'text':'温荷正式加入了另设书院。'},{'refs':[f['id']],'text':'温荷成为亲传弟子。'}, {'refs':[f['id']],'text':'温荷实际加入了别的宗门。'}, {'refs':[f['id']],'text':'谢衡实际加入初建宗门。'}]})
  ok,bad,*_=screen_paragraphs(p,[event],[event],flags,[400,800])
  self.assertEqual(len(ok),1);self.assertEqual(len(bad),4)
  self.assertEqual(k.records(),rows)
class FastWorldContext:
 def __init__(self,path):self.w=FastWorld(path,offline=True)
 def __enter__(self):return self.w
 def __exit__(self,*exc):self.w.close()
if __name__=='__main__':unittest.main()
