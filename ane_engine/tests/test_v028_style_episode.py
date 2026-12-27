"""V028 reader settings, merged settled scenes, selective cards, privacy.
All worlds and prose fixtures are original synthetic data; no external API.
"""
import copy,json,sys,tempfile,shutil,unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT/'lite_engine'),str(ROOT)]
from lite import LiteWorld
from genesis_system import propose,initialize,panels,system_cards,system_command
from card_protocol import build_card_catalogue
from ane_engine import Studio,Settings,Quality
from ane_engine.repository import SKILLS,js
from ane_engine.style_presets import STYLE_CHOICES,presentation_preferences
from ane_engine.longform import render_episode,EpisodeConfig
from ane_engine.chapter_cards import chapter_card_refs
from ane_engine.episode_span import MAX_CURRENT_FACTS

FIX=json.loads((Path(__file__).parent/'v028_multiturn_native_fixture.json').read_text())
MODES={
'urban':('都市日常','校园恋爱','学生',[
 [('a',{'kind':'say','targets':['b'],'text':'那份资料要我带过去吗？'}),('b',{'kind':'say','targets':['a'],'text':'不用。我约了室友一起去。'}),('a',{'kind':'civ_harvest','resource':'water','amount':1}),('a',{'kind':'civ_harvest','resource':'water','amount':1})],
 [('b',{'kind':'say','targets':['a'],'text':'资料我找到了。谢谢，下午我还要去兼职。'}),('a',{'kind':'say','targets':['b'],'text':'行，那下午你忙。'})]]),
'cultivation':('东方仙侠','凡人修仙','宗门杂役',[
 [('a',{'kind':'civ_experiment','topic':'dry_herb_test'}),('b',{'kind':'say','targets':['a'],'text':'先回来当值吧，材料别都用光了。'}),('a',{'kind':'say','targets':['b'],'text':'试过了，还不能下结论。'})],
 [('a',{'kind':'civ_experiment','topic':'dry_herb_test'}),('b',{'kind':'say','targets':['a'],'text':'这回有结果了么？'}),('a',{'kind':'say','targets':['b'],'text':'还没有，等补到材料再试。'})]]),
'sect':('东方仙侠','宗门收徒','宗主',[
 [('a',{'kind':'say','targets':['b'],'text':'山门暂时缺人。你愿意留下帮忙吗？'}),('b',{'kind':'say','targets':['a'],'text':'我还要去问家里。现在不答应。'}),('a',{'kind':'say','targets':['b'],'text':'好，不急着定。'})],
 [('b',{'kind':'say','targets':['a'],'text':'家里的事办妥了，我愿意留下做事。'}),('b',{'kind':'civ_join','group':'opening_sect'}),('a',{'kind':'say','targets':['b'],'text':'那等你熟悉以后，再谈分工。'})]])
}
class V028Test(unittest.TestCase):
 def setUp(self):
  t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.p=Path(t.name)
 def make(self,mode,tag=''):
  family,sub,identity,spans=MODES[mode];m=propose('合成连续测试，不是实际用户小说。',{'family':family,'subgenre':sub,'character':{'name':'陆原','identity':identity},'system':mode=='sect','seed':23})
  if mode=='cultivation':m['scenario']['civilization']['experiments']={'dry_herb_test':{'input':{'herbs':1},'requires':[],'threshold':900}}
  w=LiteWorld(self.p/(mode+tag+'.db'),offline=True);self.addCleanup(w.close);initialize(w,m,confirmed=True)
  return w
 def settle(self,w,actions):
  k=w.kernel;before=len(k.records());k.schedule(k.state()['time'],'b','PRIVATE_TEST_NPC_ONLY')
  for actor,action in actions:k.step(lambda p:{'action':action if p['actor']==actor else {'kind':'wait'},'beliefs':[]},force_actor=actor)
  return before,len(k.records())
 def catalogue(self,w):
  root=w.kernel.records()[0];view=w.view('a');rev=len(w.kernel.records())
  return build_card_catalogue(view,rev,people={a:v.get('name',a) for a,v in root['actors'].items()},places={p:x.get('label',p) for p,x in root['world']['places'].items()},panel=panels(w,'a'),system_cards=system_cards(w,'a'))
 def test_v3_presets_old_aliases_persist_and_independent_density(self):
  self.assertEqual(len(STYLE_CHOICES),8);self.assertEqual(Settings().style,'现代白话')
  self.assertEqual(Settings(style='古典文风').style,'古典仙侠')
  self.assertEqual(Settings.load({'style':'自然写实'}).dialogue,'均衡')
  with self.assertRaises(ValueError):Settings(style='自定义')
  with self.assertRaises(ValueError):Settings(dialogue='随便')
  for name in STYLE_CHOICES:
   s=Settings(style=name,custom_style='自然一点' if name=='自定义' else '',detail='丰富',dialogue='少量',psychology='关闭')
   d=presentation_preferences(s);self.assertEqual(d['style'],name);self.assertEqual(d['environment_density'],'丰富');self.assertEqual(d['dialogue_ratio'],'少量');self.assertEqual(d['psychology'],'关闭')
  db=self.p/'profile.db'
  # Original v2 package: no v3 manifest, saved old display names and weights.
  v2=self.p/'v2';(v2/'skills').mkdir(parents=True)
  for n in ('schema.sql','seeds.json'):shutil.copy2(ROOT/'ane_engine'/n,v2/n)
  for n in SKILLS:shutil.copy2(ROOT/'ane_engine'/'skills'/(n+'.md'),v2/'skills'/(n+'.md'))
  shutil.copytree(ROOT/'ane_engine'/'skills'/'v2',v2/'skills'/'v2')
  with patch('ane_engine.repository.BASE',v2):
   x=Studio(db)
   with x.db:
    x.db.execute('INSERT INTO ane_profile VALUES(?,?)',('p',js({'style':'古典文风','psychology':'关闭','detail':'丰富','pace':'快节奏'})))
    x.db.execute("INSERT INTO ane_weight VALUES ('p','style','古典文风',3)")
   self.assertEqual(x.active_skills(['narrative_style'])[0]['version'],2);x.close()
  y=Studio(db);self.addCleanup(y.close)
  self.assertEqual(y.settings('p').style,'古典仙侠');self.assertEqual(y.settings('p').dialogue,'均衡');self.assertEqual(y.settings('p').detail,'丰富')
  stored=json.loads(y.db.execute("SELECT settings FROM ane_profile WHERE player='p'").fetchone()[0])
  self.assertEqual(stored['style'],'古典仙侠');self.assertEqual(stored['dialogue'],'均衡')
  self.assertEqual(y.db.execute("SELECT weight FROM ane_weight WHERE owner='p' AND value='古典仙侠'").fetchone()[0],3)
  self.assertEqual(y.active_skills(['narrative_style'])[0]['version'],4)
  y.rollback_bundled_style_v4(reviewer='测试编辑',reason='验证回退v4')
  self.assertEqual(y.active_skills(['narrative_style'])[0]['version'],3)
  y.rollback_bundled_style_v3(reviewer='测试编辑',reason='验证回退')
  self.assertEqual(y.active_skills(['narrative_style'])[0]['version'],2);self.assertEqual(y.settings('p').style,'古典仙侠')
  self.assertEqual(y.db.execute("SELECT count(*) FROM ane_example WHERE external_key LIKE 'ANE-humanity-v3-%' AND state='rejected'").fetchone()[0],3)
 def test_ordinary_important_and_climax_targets(self):
  c=EpisodeConfig()
  self.assertEqual(c.target(False),[400,800]);self.assertEqual(c.target(True),[800,1500]);self.assertEqual(c.target(False,opening=True),[800,1500])
  self.assertEqual(c.target(True,climax=True),[1200,2200]);self.assertEqual(c.target(False,transition=True),[100,260])
 def test_context_warnings_not_blanket_bans(self):
  paragraphs=[{'text':'吾等方知，此乃要事。尔等稍候。'},{'text':'吾乃来人，然也。'}]
  modern=[x['issue'] for x in Quality.check(paragraphs,settings=Settings())];classic=[x['issue'] for x in Quality.check(paragraphs,settings=Settings(style='古典仙侠'))]
  self.assertIn('文言堆叠',modern);self.assertNotIn('文言堆叠',classic)
  self.assertNotIn('文言堆叠',[x['issue'] for x in Quality.check([{'text':'他原话是「吾等方知，此乃要事，尔等稍候。」'}],settings=Settings())])
 def test_three_worlds_two_contiguous_native_substitute_episodes_each(self):
  for mode in MODES:
   w=self.make(mode);k=w.kernel;s=Studio(self.p/(mode+'-read.db'));self.addCleanup(s.close)
   for index,actions in enumerate(MODES[mode][-1]):
    with self.subTest(mode=mode,episode=index+1):
     before,through=self.settle(w,actions);prior=k.records();seen=[]
     chosen=('细腻情感' if mode=='urban' else '写实沉浸' if mode=='cultivation' else '热血爽文') if index else '现代白话'
     s.set_settings('reader',style=chosen,dialogue='丰富',detail='简洁',pace='快节奏',psychology='关闭')
     fixture=FIX[mode][index]
     def writer(i,p,l):
      seen.append(p);self.assertNotIn('PRIVATE_TEST_NPC_ONLY',str(p))
      self.assertEqual(p['presentation_preferences']['style'],chosen);self.assertEqual(p['presentation_preferences']['environment_density'],'简洁');self.assertEqual(p['presentation_preferences']['dialogue_ratio'],'丰富')
      self.assertEqual(p['settled_interval']['after'],before);self.assertEqual(p['settled_interval']['through'],through)
      return {'paragraphs':fixture},{}
     rr=render_episode(s,k,mode,'reader','a',after=before,through=through,provider=writer,scene={'scene':'日常' if mode=='urban' and index else '拒绝' if mode=='urban' else '研究中断' if mode=='cultivation' else '收徒'})
     self.assertEqual(rr['after'],before);self.assertEqual(rr['through'],through);self.assertEqual(len(seen),1);self.assertEqual(rr['provider_calls'],1)
     self.assertEqual(rr['style_profile'],mode);self.assertIn(rr['literary_status'],('editorial','verified'),rr)
     self.assertFalse(rr['canonical']);self.assertEqual(k.records(),prior);self.assertEqual(rr['factual_patch_count'],0,rr);self.assertEqual(rr['rejected_paragraphs'],[],rr)
     for actor,action in actions:
      if action['kind']=='say':self.assertIn('「'+action['text']+'」',rr['text'])
     if mode=='urban' and not index:
      cov=rr['interval'];self.assertEqual(cov['compressed_routine_count'],1)
      ref='R'+str(through)+'.1';loc=rr['sections'][0]['source_index'][ref];self.assertEqual(loc['actual_count'],2);self.assertEqual(len(loc['source_refs']),2)
     if mode=='cultivation':
      self.assertNotIn('成功突破',rr['text'])
      if index:self.assertEqual(rr['interval']['projection_alias_count'],1)
     if mode=='sect' and not index:self.assertIn('现在不答应',rr['text'])
     if mode=='sect' and index:
      self.assertIn('b',k.state()['civilization']['groups']['opening_sect']['members'])
      refs=chapter_card_refs(self.catalogue(w),k,'a',before,through)
      self.assertTrue(any(c['kind']=='organization' and c['ref'] in refs for c in self.catalogue(w)['cards']))
     # V032 recognizes a genuinely short ordinary follow-up as a
     # transition rather than demanding a 400-word narrative artificially.
     if rr['scene_weight']=='过渡':
      self.assertEqual(rr['target_chars'],[100,260])
      self.assertEqual(bool(rr['length_warning']),rr['length_chars']<100)
     else:self.assertTrue(rr['length_warning'],'sparse fixture must not fake target length')
     print('v028-native',mode,index+1,'chars',rr['length_chars'],'target',rr['target_chars'],'batch_count',rr['interval']['batch_count'],'merged',rr['interval']['compressed_routine_count'],'projection_alias',rr['interval']['projection_alias_count'],'facts_unchanged=True')
 def test_no_fabricated_player_affection_or_inner_in_live_stream(self):
  w=self.make('urban','guard');k=w.kernel;before,through=self.settle(w,[MODES['urban'][-1][0][1]])
  s=Studio(self.p/'guard-reader.db');self.addCleanup(s.close);events=[]
  class Provider:
   def presentation_stream(self,i,p,l,on_delta=None,cancel=None):
    say=next(f for f in p['facts'] if f['phase']=='current' and f['kind']=='say')
    rows=[{'refs':[say['id']],'text':'对方说：{{Q:'+say['id']+'}}。'},
          {'refs':[say['id']],'text':'你终于喜欢上他。'},
          {'refs':[say['id']],'text':'你心想，此人多么可靠。'}]
    raw=json.dumps({'paragraphs':rows},ensure_ascii=False);on_delta(raw)
    return {'content':raw,'finish_reason':'stop'},{}
  r=render_episode(s,k,'w','p','a',after=before,through=through,settings=Settings(perspective='第二人称',psychology='关闭'),provider=Provider(),on_stream=events.append)
  self.assertEqual(r['literary_status'],'partial');self.assertNotIn('喜欢上',r['text']);self.assertNotIn('你心想',str(events))
  self.assertEqual({x['reason'] for x in r['rejected_paragraphs']},{'unsupported_player_stance','psychology_disabled'})
 def test_overflow_keeps_all_original_quotes_without_model(self):
  w=self.make('urban','overflow');k=w.kernel
  actions=[('b',{'kind':'say','targets':['a'],'text':f'第{i}项独立回合记录。'}) for i in range(MAX_CURRENT_FACTS+2)]
  before,through=self.settle(w,actions);s=Studio(self.p/'overflow-reader.db');self.addCleanup(s.close);prior=k.records()
  def forbidden(*a):raise AssertionError('too much source must not call model or silently drop important quotes')
  rr=render_episode(s,k,'w','p','a',after=before,through=through,provider=forbidden)
  self.assertEqual(rr['provider_calls'],0);self.assertEqual(rr['literary_reason'],'too_many_current_facts')
  self.assertEqual(rr['interval']['selected_fact_count'],len(actions));self.assertEqual(k.records(),prior)
  for _,a in actions:self.assertIn('「'+a['text']+'」',rr['factual_text'])
 def test_no_lie_climax_long_dialogue_ordinary(self):
  w=self.make('urban','talk');k=w.kernel;actions=[('b',{'kind':'say','targets':['a'],'text':f'闲聊第{i}件事。'}) for i in range(9)]
  before,through=self.settle(w,actions);s=Studio(self.p/'talk-reader.db');self.addCleanup(s.close)
  def probe(i,p,l):
   rows=[{'refs':[f['id']],'text':'对方说：{{Q:'+f['id']+'}}。'} for f in p['facts'] if f['phase']=='current' and f['kind']=='say']
   return {'paragraphs':rows},{}
  rr=render_episode(s,k,'w','p','a',after=before,through=through,provider=probe,scene={'scene':'日常'})
  self.assertEqual(rr['scene_weight'],'普通');self.assertEqual(rr['target_chars'],[400,800])
 def test_chapter_cards_only_real_triggers_never_opening_full_snapshot(self):
  w=self.make('sect','cards');k=w.kernel;cat=self.catalogue(w)
  refs=chapter_card_refs(cat,k,'a',0,len(k.records()),opening=True)
  self.assertLessEqual(len(refs),2);self.assertLess(len(refs),len(cat['cards']))
  self.assertTrue(all(c['kind']=='task' and any(r['key']=='task_state' for r in c['rows']) for c in cat['cards'] if c['ref'] in refs))
  old=len(k.records());system_command(w,'a','synthetic-select-claim',old,'claim','starter')
  new=self.catalogue(w);receipt_refs=chapter_card_refs(new,k,'a',old,len(k.records()))
  self.assertTrue(receipt_refs);self.assertTrue(all(c['kind']=='reward' for c in new['cards'] if c['ref'] in receipt_refs))
  after,through=self.settle(w,[('a',{'kind':'say','targets':['b'],'text':'今日先到这里。'})]);last=self.catalogue(w)
  self.assertEqual(chapter_card_refs(last,k,'a',after,through),[])
  self.assertEqual(chapter_card_refs(new,k,'a',after,through),[])
  u=self.make('urban','no-cards');self.assertEqual(chapter_card_refs(self.catalogue(u),u.kernel,'a',0,len(u.kernel.records()),opening=True),[])


 def test_confirmed_currency_player_balance_and_npc_private_cash_guard(self):
  from presentation_units import currency_for_metadata
  m=propose('合成币种测试',{'family':'东方仙侠','subgenre':'凡人修仙','character':{'name':'陆原','identity':'杂役'},'seed':23})
  m['scenario']['civilization']['cash']['b']=777777
  w=LiteWorld(self.p/'money.db',offline=True);self.addCleanup(w.close);initialize(w,m,confirmed=True)
  k=w.kernel;s=Studio(self.p/'money-reader.db');self.addCleanup(s.close)
  self.assertEqual(currency_for_metadata(k.records()[0]),'灵石')
  def opening_provider(i,p,l):
   self.assertEqual(p['currency_name'],'灵石')
   self.assertTrue(any(f['kind']=='resources' and '余额：2灵石' in f['text'] for f in p['facts']))
   self.assertNotIn('777777',str(p));op=next(f for f in p['facts'] if f['kind']=='opening')
   return {'paragraphs':[{'refs':[op['id']],'text':'陆原此时在外门院落。'}]},{}
  from ane_engine.longform import render_opening
  initial=render_opening(s,k,'money','p','a',provider=opening_provider,settings=Settings(psychology='关闭'));self.assertIn(initial['literary_status'],('editorial','verified'))
  before,through=self.settle(w,[('b',{'kind':'say','targets':['a'],'text':'我记得旧账上写的是五元，先别换算。'})])
  prior=k.records()
  def writer(i,p,l):
   self.assertEqual(p['currency_name'],'灵石');self.assertNotIn('777777',str(p))
   cash=next(f for f in p['facts'] if f['kind']=='owned_cash');self.assertIn('2灵石',cash['text']);self.assertNotIn('单位',cash['text'])
   say=next(f for f in p['facts'] if f['phase']=='current' and f['kind']=='say')
   return {'paragraphs':[{'refs':[say['id']],'text':'对方说：{{Q:'+say['id']+'}}。'},
      {'refs':[say['id'],cash['id']],'text':'许清账户余额七十七万灵石。'}]},{}
  rr=render_episode(s,k,'money','p','a',after=before,through=through,provider=writer,settings=Settings(psychology='关闭'))
  self.assertIn('「我记得旧账上写的是五元，先别换算。」',rr['text'])
  self.assertNotIn('七十七万',rr['text']);self.assertIn('unverified_npc_assets',[x['reason'] for x in rr['rejected_paragraphs']]);self.assertEqual(k.records(),prior)

if __name__=='__main__':unittest.main()

