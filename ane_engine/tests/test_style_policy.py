"""No paid APIs. Three genuine synthetic settlements, original authored
contrast drafts, audited version migration and routed prompt inspection.
The paired drafts illustrate an editorial distinction, not a blinded
model-quality experiment or a claim of DeepSeek improvement.
"""
import json,sys,tempfile,shutil,unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'lite_engine'),str(ROOT)]
from lite import LiteWorld
from genesis_system import propose,initialize,validate
from ane_engine import Studio,Settings,Quality
from ane_engine.repository import SKILLS
from ane_engine.longform import render_episode,render_opening
from ane_engine.style_policy import select_skills,theme,actor_guidance

FIX=json.loads((Path(__file__).parent/'style_comparison_fixture.json').read_text())
TESTS={
 'urban':('都市日常','校园恋爱','学生','拒绝',[
    ('a',{'kind':'say','targets':['b'],'text':'昨天的车费我付了。你不用现在还。'}),
    ('b',{'kind':'say','targets':['a'],'text':'钱我会还。别替我跟店里请假，我自己去晚班。'}),
    ('a',{'kind':'say','targets':['b'],'text':'好，那我不去店里。'})]),
 'cultivation':('东方仙侠','凡人修仙','宗门杂役','研究中断',[
    ('a',{'kind':'civ_experiment','topic':'dry_herb_test'}),
    ('b',{'kind':'say','targets':['a'],'text':'药田还有活。这一轮先留着吧。'}),
    ('a',{'kind':'say','targets':['b'],'text':'没测成，我先收好记录。'})]),
 'sect':('东方仙侠','宗门收徒','宗主','收徒',[
    ('a',{'kind':'say','targets':['b'],'text':'若愿意，可以在这里先学几天，再决定是否加入。'}),
    ('b',{'kind':'say','targets':['a'],'text':'我还得把山下的账对完。暂时不入门。'}),
    ('a',{'kind':'say','targets':['b'],'text':'那不用现在定。山下的事先办。'})])
}
class StyleTests(unittest.TestCase):
 def setUp(self):
  t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.p=Path(t.name)
 def world(self,mode):
  family,subgenre,identity,scene,actions=TESTS[mode]
  w=LiteWorld(self.p/(mode+'.db'),offline=True);self.addCleanup(w.close)
  m=propose('独立合成风格试验，作者隐藏资料 AUTHOR_PRIVATE_ONLY',{'family':family,'subgenre':subgenre,'character':{'name':'陆原','identity':identity},'system':mode=='sect','seed':23})
  if mode=='cultivation':m['scenario']['civilization']['experiments']={'dry_herb_test':{'input':{'herbs':1},'requires':[],'threshold':900}}
  self.assertTrue(validate(m)['ok'])
  initialize(w,m,confirmed=True);k=w.kernel;k.schedule(0,'b','NPC_PRIVATE_TEST_ONLY');after=len(k.records())
  for actor,action in actions:k.step(lambda p:{'action':action if p['actor']==actor else {'kind':'wait'},'beliefs':[]},force_actor=actor)
  return w,after,scene
 def test_bundled_release_v2_migrates_without_overwriting_custom_or_rollback(self):
  # Recreate an exact v1 package with the original seven documents/12 seeds;
  # then upgrade the SAME persistent reader database through v2.
  old=self.p/'v1';old.mkdir();(old/'skills').mkdir()
  for n in ('schema.sql','seeds.json'):shutil.copy2(ROOT/'ane_engine'/n,old/n)
  for n in SKILLS:shutil.copy2(ROOT/'ane_engine'/'skills'/(n+'.md'),old/'skills'/(n+'.md'))
  db=self.p/'existing.db'
  with patch('ane_engine.repository.BASE',old):
   s=Studio(db);self.assertEqual(s.active_skills(['natural_dialogue'])[0]['version'],1)
   s.set_settings('reader',pace='慢节奏')
   v=s.propose_skill('natural_dialogue','用户已确认的自定义口吻，不覆盖原话。',author='合成测试编辑',reason='既有选择')
   self.assertTrue(s.activate_skill('natural_dialogue',v,reviewer='合成测试校对',verify=lambda x:{'都市对话':True,'修行中断':True,'收徒拒绝':True}))
   s.rollback_skill('anti_mechanical',1,reviewer='合成测试校对',reason='明确保留旧规范')
   s.close()
  s=Studio(db)
  self.assertEqual(s.settings('reader').pace,'慢节奏')
  self.assertEqual(s.active_skills(['natural_dialogue'])[0]['version'],v)
  self.assertEqual(s.active_skills(['anti_mechanical'])[0]['version'],1)
  self.assertEqual(s.active_skills(['narrative_style'])[0]['version'],4)
  self.assertEqual(s.db.execute("SELECT count(*) FROM ane_skill WHERE reason='humanity-v2 bundled editorial release'").fetchone()[0],7)
  self.assertEqual(s.db.execute("SELECT count(*) FROM ane_example WHERE external_key LIKE 'ANE-humanity-v2-%' AND state='approved'").fetchone()[0],9)
  self.assertEqual(s.db.execute('SELECT count(*) FROM ane_migration WHERE version=2').fetchone()[0],1)
  s.rollback_skill('narrative_style',1,reviewer='测试',reason='恢复v1');s.close()
  with __import__('contextlib').closing(Studio(db)) as again:
   self.assertEqual(again.active_skills(['narrative_style'])[0]['version'],1)
   self.assertEqual(again.db.execute("SELECT count(*) FROM ane_example WHERE external_key LIKE 'ANE-humanity-v2-%'").fetchone()[0],9)
   self.assertEqual(again.db.execute("SELECT count(*) FROM ane_skill WHERE reason='humanity-v2 bundled editorial release'").fetchone()[0],7)
 def test_release_rollback_keeps_records_and_disables_bundled_examples(self):
  db=self.p/'rollback.db';s=Studio(db);s.set_settings('p',pace='快节奏')
  s.rollback_bundled_style_v4(reviewer='测试编辑',reason='回退v4');s.rollback_bundled_style_v3(reviewer='测试编辑',reason='回退v3');s.rollback_bundled_style(reviewer='测试编辑',reason='完整回退');s.close()
  s=Studio(db);self.addCleanup(s.close);self.assertEqual(s.settings('p').pace,'快节奏')
  self.assertTrue(all(x['version']==1 for x in s.active_skills(SKILLS)))
  self.assertEqual(s.db.execute("SELECT count(*) FROM ane_example WHERE external_key LIKE 'ANE-humanity-v2-%' AND state='rejected'").fetchone()[0],9)
  self.assertEqual(s.db.execute("SELECT count(*) FROM ane_skill WHERE reason='humanity-v2 bundled editorial release'").fetchone()[0],7)
 def test_route_is_compact_and_scene_specific(self):
  st=Settings(psychology='关闭')
  quiet=select_skills([{'kind':'rest','phase':'current'}],{'scene':'日常','relation':'相识'},st,{},task='episode')
  self.assertEqual(quiet,('perspective_control','world_causality','narrative_style'))
  research=select_skills([{'kind':'civ_experiment','phase':'current'}, {'kind':'innovation_result','phase':'current'}],{'scene':'研究中断'},st,{},task='episode',theme_mode='cultivation')
  self.assertIn('character_behavior',research);self.assertNotIn('natural_dialogue',research);self.assertNotIn('emotion_evolution',research);self.assertNotIn('anti_mechanical',research)
  refusal=select_skills([{'kind':'say','quote':'不必。','phase':'current'}],{'scene':'拒绝','relation':'戒备'},st,{},theme_mode='urban')
  self.assertIn('emotion_evolution',refusal);self.assertIn('natural_dialogue',refusal);self.assertNotIn('anti_mechanical',refusal)
  self.assertIn('anti_mechanical',select_skills([{'kind':'rest'}],{'scene':'日常'},st,{'mechanical':2}))
 def test_original_examples_retrieval_and_no_scifi_or_negative_prompt(self):
  s=Studio(self.p/'examples.db');self.addCleanup(s.close)
  tracked=s.db.execute("SELECT category,genre,state,rights,reviewer,body FROM ane_example WHERE external_key LIKE 'ANE-humanity-v2-%'").fetchall()
  self.assertEqual(len(tracked),9);self.assertTrue(all(x['genre'] in ('东方仙侠','都市日常','现代言情') and x['state']=='approved' and x['rights']=='项目原创' and x['reviewer'] for x in tracked))
  rows=s.examples('p',{'genre':'东方仙侠','scene':'收徒','category':'人物冲突与争执'},budget=1400,exclude_genres=('科幻',))
  self.assertTrue(3<=len(rows)<=5)
  self.assertNotIn('绿灯灭了',str(rows));self.assertNotIn('这意味着他展现了',str(rows))
  with self.assertRaises(ValueError):s.examples('p',{},exclude_genres=True)
 def test_actor_guidance_is_compact_and_does_not_read_private_text(self):
  p={'actor':'b','world':{'nearby':['b','a']},'private':'TEST_PRIVATE_GUIDANCE_DO_NOT_SEND'}
  result=actor_guidance(p)
  self.assertIn('拒绝',result);self.assertIn('不猜隐藏信息',result)
  self.assertLess(len(result),250);self.assertNotIn('TEST_PRIVATE_GUIDANCE_DO_NOT_SEND',result)
  self.assertEqual(actor_guidance({'actor':'a','world':{'nearby':['a']}}),'')
 def test_three_real_world_source_paired_drafts_and_fabrication_guard(self):
  for mode in TESTS:
   with self.subTest(mode=mode):
    w,after,scene=self.world(mode);k=w.kernel;s=Studio(self.p/(mode+'-reader.db'));self.addCleanup(s.close)
    before=k.records();st=Settings(psychology='关闭',perspective='第三人称限知');calls=[]
    v2={x['name']:x['version'] for x in s.active_skills(SKILLS)}
    def run(which,version,negative=False):
     for n in SKILLS:s.rollback_skill(n,version[n] if isinstance(version,dict) else version,reviewer='合成测试',reason='固定对照')
     def provider(i,p,l):
      calls.append(p);self.assertEqual(p['scene']['genre'],TESTS[mode][0])
      self.assertNotIn('AUTHOR_PRIVATE_ONLY',str(p));self.assertNotIn('NPC_PRIVATE_TEST_ONLY',str(p));self.assertNotIn('绿灯灭了',str(p['examples']))
      self.assertTrue(all(x['version']==(version[x['name']] if isinstance(version,dict) else version) for x in p['skills']))
      self.assertLess(sum(len(x['body']) for x in p['skills']),3600);self.assertLessEqual(len(p['examples']),5)
      rows=FIX['cases'][mode][which]
      if negative:rows=rows+[FIX['cases'][mode]['hard_negative']]
      return {'paragraphs':rows},{}
     return render_episode(s,k,mode,'p','a',after=after,settings=st,scene={'scene':scene},force=True,provider=provider)
    a=run('baseline',1);b=run('improved',v2)
    self.assertIn(a['literary_status'],('editorial','partial'),a);self.assertEqual(b['literary_status'],'editorial',b);self.assertEqual(b['style_profile'],mode)
    self.assertIn('解释过密',[q['issue'] for q in a['quality']],a);self.assertNotIn('解释过密',[q['issue'] for q in b['quality']])
    self.assertEqual(b['factual_patch_count'],0,b);self.assertEqual(b['rejected_paragraphs'],[],b)
    self.assertEqual(a['provider_calls'],1);self.assertEqual(b['provider_calls'],1)
    for actor,action in TESTS[mode][-1]:
     if action['kind']=='say':self.assertIn('「'+action['text']+'」',b['text'])
    if mode=='cultivation':
     self.assertIn('没测成',b['text']);self.assertNotIn('成功突破',b['text'])
     self.assertNotIn('emotion_evolution',[x['name'] for x in calls[-1]['skills']])
    if mode=='sect':self.assertIn('暂时不入门',b['text'])
    bad=run('improved',v2,True);self.assertEqual(bad['literary_status'],'partial',bad)
    self.assertTrue(any(x['reason'] in ('unsupported_transition','source_order') for x in bad['rejected_paragraphs']),bad)
    self.assertNotIn(FIX['cases'][mode]['hard_negative']['text'],bad['text'])
    self.assertEqual(before,k.records());self.assertFalse(b['canonical'])
    print('style-pair',mode,'baseline',len(a['quality']),'improved',len(b['quality']),'chars',b['length_chars'],'skills',[x['name'] for x in calls[-2]['skills']],'fact ledger unchanged')
if __name__=='__main__':unittest.main()

