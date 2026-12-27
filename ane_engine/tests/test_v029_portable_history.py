"""Real confirmed portable migration, small original fixtures only.

No actual user archive, private source, DeepSeek call, or simulated
provider success for external services.
"""
import json,tempfile,unittest,copy
from pathlib import Path
from lite import LiteWorld
from portable_engine.portable import parse,normalize,compile,initialize,initial_revision
from ane_engine import Studio,Settings
from ane_engine.portable_history import portable_continuation,portable_history_facts,continuation_revision,PortableHistoryError
from ane_engine.longform import render_episode,render_opening
from ane_engine.presentation import normalize_response,screen_paragraphs

# All names/events here are new synthetic examples, not imported user content.
EXT={'schema_version':'1.0','title':'白石园合成测试','save':{'chapter':3,'chapter_title':'旧桥边','date':'合成年春','location':'白石园'},
     'world':{'name':'白石测试世界','realms':['炼气','筑基']},
     'player':{'name':'孟林','role':'杂役','realm':'炼气二层','age':20},
     'characters':[{'id':'b','name':'简禾','role':'同门','realm':'炼气三层','current_location':'白石园','current_dialogue':'昨天的记录还在，今天先别去山下。','history':'NPC_PROFILE_PRIVATE_ONLY'},
                   {'id':'c','name':'顾岳','role':'路人','realm':'筑基','history':'FAR_NPC_PRIVATE_ONLY'}],
     'system':{'name':'合成记账','contribution_points':12},
     'inventory':{'items':[]},'pending_actions':[{'id':'A','text':'UNEXECUTED_CHOICE_TEST 前往山下'}],
     'open_threads':['UNEXECUTED_THREAD_TEST'],
     'continuation_instruction':'INSTRUCTION_TEST_ONLY 请继续旧节点。',
     'history':[{'chapter':2,'event':'未标知情者的旧摘要 SUMMARY_READER_ONLY'}]}

def synthetic():
 p=normalize(parse(EXT))
 entries=p['historical_archive']['entries']
 entries.extend([
    {'id':'visible_original','chapter':1,'title':'合成一','date':None,'kind':'original','text':'过去园中有一件待还的药盒。\n\n这只是已登记的旧观察。','source_path':'/synthetic/first','known_to':['a']},
    {'id':'npc_only','chapter':2,'title':'合成二','date':None,'kind':'summary_only','text':'NPC_HISTORY_ONLY 上回某个路人私事。','source_path':'/synthetic/second','known_to':['c']},
    {'id':'visible_summary','chapter':3,'title':'合成三','date':None,'kind':'summary_only','text':'孟林以前领取了12贡献点，来源摘要。','source_path':'/synthetic/third','known_to':['a']},
    {'id':'reader_original','chapter':3,'title':'合成三原文','date':None,'kind':'original','text':'读者能读的原始段落。\n\nREADER_ARCHIVE_ONLY；并未绑定人物知情。','source_path':'/synthetic/archive','known_to':[]},
    {'id':'future_original','chapter':4,'title':'之后','date':None,'kind':'original','text':'FUTURE_ARCHIVE_ONLY','source_path':'/synthetic/future','known_to':['a']}
 ])
 return p

class PortableHistoryTests(unittest.TestCase):
 def setUp(self):
  d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup);self.dir=Path(d.name)
  self.w=LiteWorld(self.dir/'world.db',offline=True);self.addCleanup(self.w.close)
  self.p=synthetic();self.plan=compile(self.p);result=initialize(self.w,self.plan,confirmed=True);self.k=self.w.kernel
  self.assertEqual(result['revision'],initial_revision(self.p));self.anchor=result['revision']
  self.s=Studio(self.dir/'reader.db');self.addCleanup(self.s.close)
  self.st=Settings(perspective='第三人称限知',psychology='关闭')
 def forbidden(self,*args,**kwargs):self.fail('Opening/imported checkpoint read may not call a model')
 def test_initial_read_preserves_pending_only_and_separates_reader_archive(self):
  prior=self.k.records()
  c=portable_continuation(self.k,'a')
  self.assertEqual(c['continuation_revision'],self.anchor);self.assertTrue(c['can_continue_import'])
  self.assertEqual(c['checkpoint']['chapter'],3)
  self.assertTrue(c['pending_choices']);self.assertEqual(c['pending_choices'][0]['status'],'pending_not_executed')
  self.assertIn('READER_ARCHIVE_ONLY',str(c['reader_archive']));self.assertNotIn('READER_ARCHIVE_ONLY',c['text'])
  self.assertNotIn('FUTURE_ARCHIVE_ONLY',str(c))
  self.assertTrue(any(x['source_type']=='original' for x in c['known_history']))
  self.assertTrue(any(x['source_type']=='summary_only' for x in c['known_history']))
  self.assertEqual(c['domain_status'],'rules_unimplemented')
  self.assertNotIn('UNEXECUTED_CHOICE_TEST',c['text'])
  self.assertEqual(len(c['known_history']),3) # two explicitly player-known historical entries + current actual quote
  self.assertTrue(any('12' in x['text'] for x in c['domain_facts']))
  rr=render_opening(self.s,self.k,'imported','p','a',provider=self.forbidden,settings=self.st)
  self.assertEqual(rr['literary_status'],'imported_continuation');self.assertEqual(rr['provider_calls'],0);self.assertFalse(rr['opening'])
  self.assertNotIn('READER_ARCHIVE_ONLY',str(rr));self.assertEqual(prior,self.k.records())
  again=render_episode(self.s,self.k,'imported','p','a',provider=self.forbidden,settings=self.st,force=True)
  self.assertEqual(again['text'],rr['text']);self.assertEqual(prior,self.k.records())
  with self.assertRaises(PermissionError):portable_continuation(self.k,'b')
  with self.assertRaises(PermissionError):portable_history_facts(prior[0],'b')
 def test_first_then_second_actual_turn_projects_prior_only_rejects_new_gains(self):
  before=self.anchor
  for actor,text in [('a','我只问旧记录在哪里。'),('b','先看桌上已有的记录。')]:
   act={'kind':'say','targets':['b' if actor=='a' else 'a'],'text':text}
   self.k.step(lambda p:{'action':act if p['actor']==actor else {'kind':'wait'},'beliefs':[]},force_actor=actor)
   through=len(self.k.records());prior=self.k.records();seen=[];events=[]
   class Provider:
    def presentation_stream(_,i,p,l,on_delta=None,cancel=None):
     seen.append(p);encoded=json.dumps(p,ensure_ascii=False)
     self.assertIn('portable_context',p);self.assertIn('导入存档摘要',encoded)
     self.assertTrue(any(f['id'].startswith('P') and f['phase']=='past' for f in p['facts']))
     for marker in ('READER_ARCHIVE_ONLY','FUTURE_ARCHIVE_ONLY','NPC_HISTORY_ONLY','NPC_PROFILE_PRIVATE_ONLY','FAR_NPC_PRIVATE_ONLY','SUMMARY_READER_ONLY','UNEXECUTED_CHOICE_TEST','UNEXECUTED_THREAD_TEST','INSTRUCTION_TEST_ONLY'):
      self.assertNotIn(marker,encoded)
     self.assertNotIn('当前账本余额：0',encoded)
     # Imported schedules consumed on first actual turn are old memories.
     self.assertFalse(any(f['kind']=='observation' and f['phase']=='current' and '昨天的记录' in f.get('quote','') for f in p['facts']))
     say=next(f for f in p['facts'] if f['kind']=='say' and f['phase']=='current')
     old=next(f for f in p['facts'] if f.get('source_type')=='summary_only')
     rows=[{'refs':[old['id']],'text':'此前领取了12贡献点，这只是原档摘要。'},
           {'refs':[say['id']],'text':say['actor']+'说：{{Q:'+say['id']+'}}'},
           {'refs':[old['id'],say['id']],'text':'这次领取了12贡献点。'}]
     raw=json.dumps({'paragraphs':rows},ensure_ascii=False);on_delta(raw)
     return {'content':raw,'finish_reason':'stop'},{}
   out=render_episode(self.s,self.k,'imported','p','a',after=before,through=through,settings=self.st,provider=Provider(),on_stream=events.append)
   self.assertEqual(len(seen),1,out);self.assertEqual(out['provider_calls'],1);self.assertEqual(out['literary_status'],'partial',out)
   self.assertIn('「'+text+'」',out['text']);self.assertNotIn('这次领取了12贡献点',out['text']);self.assertNotIn('这次领取了12贡献点',str(events))
   self.assertTrue(any(q['reason']=='portable_unsettled_result' for q in out['rejected_paragraphs']),out)
   self.assertEqual(prior,self.k.records());before=through
   self.assertEqual(continuation_revision(self.k),self.anchor)
  c=portable_continuation(self.k,'a');self.assertFalse(c['can_continue_import']);self.assertEqual(c['pending_choices'],[])
  with self.assertRaises(PortableHistoryError):render_opening(self.s,self.k,'imported','p','a',provider=self.forbidden,settings=self.st)
 def test_non_actor_ledger_and_tampered_hash_fail_before_render(self):
  root=copy.deepcopy(self.k.records()[0]);root['textworld_genesis']['portable_world']['portable_sha256']='0'*64
  with self.assertRaises(PortableHistoryError):portable_history_facts(root,'a')
 def test_post_import_p_reference_format_and_actual_receipt_guard(self):
  facts=[{'id':'P1.1','phase':'past','kind':'known_history','text':'此前领取了12贡献点。'},
         {'id':'E4.1','phase':'current','kind':'domain_receipt','text':'实际结算：贡献点：12 → 14'},
         {'id':'S4.9001','phase':'snapshot','kind':'portable_balance','text':'已确认本人当前贡献点14，不是本轮新获。'}]
  rows,flags=normalize_response({'paragraphs':[{'refs':['P1.1'],'text':'此前领取了12贡献点。'},
         {'refs':['E4.1'],'text':'贡献点增加了2。'},
         {'refs':['P1.1'],'text':'今日领取了12贡献点。'},
         {'refs':['E4.1'],'text':'贡献点增加了12。'},
         {'refs':['E4.1'],'text':'贡献点增加了一百。'},
         {'refs':['E4.1'],'text':'成功突破。'}]})
  good,bad,_,_=screen_paragraphs(rows,facts,facts[1:2],flags,[0,800],portable_context=True)
  self.assertEqual(len(good),2);self.assertEqual([r['paragraph'] for r in bad],[2,3,4,5])
  self.assertTrue(all(r['reason']=='portable_unsettled_result' for r in bad))

if __name__=='__main__':unittest.main()
