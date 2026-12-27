"""Actual V029 render path and audited release; no external providers called."""
import json,unittest
from pathlib import Path
import test_style_policy as baseline
from ane_engine import Studio,Settings
from ane_engine.longform import render_episode
from ane_engine.editorial_flow import scene_brief,check_editorial_flow,prose_profile
from ane_engine.repository import SKILLS

FIX=json.loads((Path(__file__).parent/'v029_editorial_native_fixture.json').read_text())

class EditorialFlowTests(unittest.TestCase):
 def test_brief_uses_existing_references_not_prose_or_invented_scene(self):
  facts=[{'id':'S2.1','kind':'location','phase':'snapshot','text':'地点'},
         {'id':'E1.9','kind':'known_history','phase':'past','text':'PAST_ONLY'},
         {'id':'E2.1','kind':'say','phase':'current','quote':'或许会来','actor':'许宁','text':'SYNTHETIC_SPEECH'},
         {'id':'E3.1','kind':'civ_experiment','phase':'current','text':'尝试'},
         {'id':'E3.2','kind':'innovation_result','phase':'current','text':'未验证'}]
  b=scene_brief(facts);self.assertEqual(b['context_refs'],['S2.1']);self.assertEqual(b['past_refs'],['E1.9'])
  self.assertEqual(b['actual_change_refs'],['E3.2']);self.assertEqual(b['dialogue_refs'],['E2.1']);self.assertEqual(b['end_ref'],'E3.2')
  self.assertEqual([x['role'] for x in b['ordered_groups']],['对话','行为与限制','已结算结果'])
  self.assertNotIn('SYNTHETIC_SPEECH',str(b));self.assertNotIn('PAST_ONLY',str(b));self.assertNotIn('许宁',str(b))
  self.assertEqual(scene_brief([facts[0]],opening=True)['actual_change_refs'],[])
  self.assertIsNone(scene_brief([facts[0]],opening=True)['end_ref'])
  many=[{'id':f'E{i}.1','kind':'say' if i%2 else 'innovation_result','phase':'current'} for i in range(1,21)]
  bb=scene_brief(many);self.assertEqual(len(bb['ordered_groups']),8);self.assertEqual(bb['omitted_group_count'],12)
 def test_editorial_diagnostics_are_limited_and_respect_actual_quotes(self):
  original=[{'text':'「就在这时，这意味着一切才刚刚开始。」'} for _ in range(5)]
  self.assertEqual(check_editorial_flow(original),[])
  # Three separate repeated explanatory passages and a generalized end.
  bad=[{'text':x} for x in ('就在这时，事情有了变化。这意味着不同的可能。','就在这时，大家知道了结果。这也让人明白什么是责任。','就在这时，双方已经交换意见。这充分说明了理解的重要。','一切才刚刚开始。')]
  issues={q['issue']:q for q in check_editorial_flow(bad)}
  self.assertEqual(issues['起笔趋同']['paragraphs'],[1,2,3]);self.assertEqual(issues['释义重复']['paragraphs'],[1,2,3])
  self.assertIn('空泛章尾',issues)
  self.assertNotIn('释义重复',[x['issue'] for x in check_editorial_flow(bad,'课堂')])
  good=[{'text':'「今天晚点回去。」环湖的路还未走完。'},{'text':'她说的是今天，不是明天。'}]
  self.assertEqual(check_editorial_flow(good),[]);stats=prose_profile(good)
  self.assertEqual(stats['paragraph_count'],2);self.assertGreater(stats['dialogue_share'],0);self.assertLess(stats['dialogue_share'],1)
 def test_actual_three_worlds_v4_packet_and_rollback(self):
  for mode in baseline.TESTS:
   with self.subTest(mode=mode):
    t=baseline.StyleTests();t.setUp();self.addCleanup(t.doCleanups)
    w,after,scene=t.world(mode);s=Studio(t.p/'new-v4-reader.db');self.addCleanup(s.close)
    k=w.kernel;before=k.records();seen=[]
    self.assertTrue(s.is_bundled_active('narrative_style','humanity-v4'))
    self.assertEqual(s.db.execute("SELECT count(*) FROM ane_skill WHERE reason='humanity-v4 bundled editorial release'").fetchone()[0],7)
    self.assertEqual(s.db.execute("SELECT count(*) FROM ane_example WHERE external_key LIKE 'ANE-humanity-v4-%' AND state='approved' AND rights='项目原创'").fetchone()[0],3)
    def provider(inst,p,limit):
     seen.append(p)
     available={f['id'] for f in p['facts']}
     self.assertNotIn('AUTHOR_PRIVATE_ONLY',str(p));self.assertNotIn('NPC_PRIVATE_TEST_ONLY',str(p))
     if len(seen)==1:
      b=p['editorial_brief'];self.assertEqual(b['schema'],'tw.ane.editorial_brief/1');self.assertTrue(b['dialogue_refs'])
      check=b['context_refs']+b['past_refs']+b['dialogue_refs']+b['actual_change_refs']+[v for x in b['ordered_groups'] for v in x['refs']]
      self.assertTrue(set(check)<=available);self.assertEqual(b['end_ref'],p['current_ref_ids'][-1])
      if mode=='cultivation':self.assertIn('E3.2',b['actual_change_refs'])
      else:self.assertEqual(b['actual_change_refs'],[])
      self.assertTrue(all(v['version']==4 for v in p['skills']));self.assertLess(sum(len(v['body']) for v in p['skills']),2500)
     else:
      self.assertNotIn('editorial_brief',p);self.assertTrue(all(v['version']==3 for v in p['skills']))
     return {'paragraphs':FIX['cases'][mode]},{}
    kwargs={'after':after,'provider':provider,'settings':Settings(perspective='第三人称限知',psychology='关闭'),'scene':{'scene':scene},'force':True}
    rr=render_episode(s,k,mode,'p','a',**kwargs)
    self.assertEqual(rr['provider_calls'],1);self.assertEqual(rr.get('editorial_policy'),'humanity-v4')
    self.assertEqual(rr['factual_patch_count'],0,rr);self.assertEqual(rr['rejected_paragraphs'],[],rr);self.assertEqual(rr['literary_status'],'editorial',rr)
    self.assertFalse(rr['canonical']);self.assertEqual(k.records(),before)
    self.assertTrue(rr['length_warning']);self.assertEqual(rr['prose_profile']['paragraph_count'],3)
    for actor,action in baseline.TESTS[mode][-1]:
     if action['kind']=='say':self.assertIn('「'+action['text']+'」',rr['text'])
    s.rollback_bundled_style_v4(reviewer='项目测试',reason='验证旧版回退')
    old=render_episode(s,k,mode,'p','a',**kwargs)
    self.assertEqual(old['provider_calls'],1);self.assertNotIn('editorial_policy',old);self.assertEqual(k.records(),before)
    self.assertFalse(s.is_bundled_active('narrative_style','humanity-v4'))
    self.assertEqual(s.db.execute("SELECT count(*) FROM ane_example WHERE external_key LIKE 'ANE-humanity-v4-%' AND state='rejected'").fetchone()[0],3)
    print('v029-native actual packet',mode,rr['length_chars'],'chars',rr['prose_profile'],'same ledger, one call, rollback passed')
 def test_v4_example_manifest_hashes_and_no_thirdparty_text(self):
  import hashlib
  folder=Path(__file__).resolve().parents[1]/'skills'/'v4';meta=json.loads((folder/'release.json').read_text())
  self.assertEqual(meta['migration'],4);self.assertEqual(set(meta['files']),{n+'.md' for n in SKILLS}|{'positive_examples.json'})
  for fn,h in meta['files'].items():self.assertEqual(hashlib.sha256((folder/fn).read_bytes()).hexdigest(),h)
  self.assertEqual({x['genre'] for x in json.loads((folder/'positive_examples.json').read_text())},{'东方仙侠','都市日常'})

if __name__=='__main__':unittest.main()
