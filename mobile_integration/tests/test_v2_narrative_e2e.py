"""Offline mobile entry-point narrative regression: one real 20+ turn save.

No API/key/user data. Baseline mode reports unmet narrative assertions instead
of pretending they passed; default mode enforces them. Genre/prose guard
checks are deterministic, not a substitute for live-provider literary eval.
"""
import os,sys,json,re,unittest,tempfile
from pathlib import Path
from contextlib import closing
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[os.environ['TW_TEST_PACKAGE_ROOT']] if 'TW_TEST_PACKAGE_ROOT' in os.environ else [str(ROOT/'mobile_integration/assets'),str(ROOT/'lite_engine'),str(ROOT)]
import mobile
from lite import LiteWorld,fields
from engine import civilization
from performance import FastWorld

BASELINE=os.environ.get('TW_NARRATIVE_BASELINE')=='1'
FORBIDDEN=('两个人是认识的','他正是青年','话问出口后','这一刻还没有结果','没有别的新动静','事情就停在了这里','当前账本','已登记属性','已结算事实','模型声明','程序筛选')
GENRES=(('东方仙侠','凡人修仙'),('都市日常','职场人生'),('传统玄幻','异世大陆'),('末世','天灾求生'),('科幻','科技发展'),('现代言情','青春校园'))

class NarrativeEndToEnd(unittest.TestCase):
 def setUp(self):
  td=tempfile.TemporaryDirectory(prefix='tw-narrative-qa-');self.addCleanup(td.cleanup);self.root=Path(td.name)
  self.addCleanup(mobile.WORLD_POOL.close)
  p=patch('lite.open_model',side_effect=AssertionError('NO EXTERNAL MODEL REQUESTS'));p.start();self.addCleanup(p.stop)
  self.report=[];self.gaps=[]
 def q(self,op,**kw):return mobile.handle({'root':str(self.root),'op':op,**kw})
 def snapshot(self,i):
  with closing(LiteWorld(self.root/(i+'.sqlite'),offline=True)) as w:
   state=w.kernel.verify();self.assertTrue(civilization.conservation(state['civilization'])['ok']);return w.kernel.records(),state,w.view('a')
 def new(self,family,subgenre,system=False):
  p=self.q('preview',source='独立QA：虚构人物与场景。',config={'family':family,'subgenre':subgenre,'seed':23,'system':system,'character':{'name':'陈澜'}})
  i=self.q('create',token=p['token'],mode='ultra')['id'];return i,self.q('read',id=i)
 def check(self,condition,message):
  if not condition:self.gaps.append(message)
 def prose(self,r,tag):
  txt=r['text'];self.assertIsInstance(txt,str);self.assertTrue(txt.strip(),tag)
  # Keep quoted player/NPC speech intact, only inspect narrator lines.
  prose=re.sub(r'「[^」]*」|“[^”]*”','',txt)
  for bad in FORBIDDEN:self.check(bad not in prose,f'{tag}: {bad}')
  self.check(not re.search(r'\d+\s*单位(?:饮水|食物|水|药草|材料|灵石|元)',prose),f'{tag}: abstract quantity')
  self.check(not re.search(r'(?:^|\n|[。！？])\s*[a-z]\s*(?:向|说|去了|离开|到达|来到|对)',prose),f'{tag}: raw resident ID')
  self.check(len(r.get('chapter_card_refs',[]))<=4,f'{tag}: excessive chapter card references')
 def commit(self,i,r,tag,allowed,expected=None,**kw):
  before,st0,view0=self.snapshot(i);rev=r['revision'];self.assertEqual(rev,len(before))
  r=self.q('act',id=i,revision=rev,display_words=tag,**kw)
  after,st1,view1=self.snapshot(i);delta=after[rev:];self.assertEqual(after[:rev],before,'history changed')
  self.assertGreater(len(after),rev,tag);self.assertEqual(r['revision'],len(after));self.assertGreaterEqual(st1['time'],st0['time'])
  self.assertTrue(all(e['kind']=='batch' for e in delta))
  self.assertEqual(r.get('chapter_after'),rev);self.assertEqual(r.get('chapter_through'),len(after))
  own=[x for e in delta for x in e['results'] if x['actor']=='a']; npc=[x for e in delta for x in e['results'] if x['actor']!='a']
  self.assertTrue(own,tag);self.assertTrue(all(x['action']['kind'] in allowed for x in own),(tag,own))
  if expected:self.assertTrue(any(x['action']==expected and x['status']=='accepted' for x in own),(tag,own))
  self.assertTrue(any(x['status']=='accepted' for x in own),tag)
  self.prose(r,tag)
  self.report.append({'tag':tag,'revision':r['revision'],'time':r['worldtime'],'own':[x['action']['kind'] for x in own],'npc':[x['action']['kind'] for x in npc],'text':r['text'],'stop':r.get('advance',{}).get('stop_reason'),'batches':len(delta),'chars':len(r['text'])})
  return r,own,npc,st0,st1
 def select(self,i,r,kind,**fixed):
  action=next((x for x in r['actions'] if x['action']['kind']==kind and all(x['action'].get(k)==v for k,v in fixed.items())),None)
  self.assertIsNotNone(action,(kind,fixed,[x['action'] for x in r['actions']]))
  return action
 def act(self,i,r,kind,**fixed):
  x=self.select(i,r,kind,**fixed);allowed={kind}
  if kind in ('move','rest','wait','civ_practice'):allowed.update(('wait','wake'))
  return self.commit(i,r,x['label'],allowed,expected=x['action'],scene_choice_id=x['id'],confirmed=True)
 def ask(self,i,r,text):
  self.assertTrue(r['people'], 'fixture requires a genuinely visible person')
  npc=r['people'][0];aid=npc['id'];before=self.snapshot(i)[1]
  sleeping=before['cognition'][aid]['sleeping'];busy=aid in before['world'].get('busy',{})
  from engine.practice import active
  practising=active(before['civilization'],aid)
  available=not (sleeping or busy or practising)
  act={'kind':'say','targets':[aid],'text':text}
  r,_,other,_,_=self.commit(i,r,'问'+npc['name']+'：'+text,{'say'},expected=act,say=text,target=aid)
  replies=[x['action']['text'] for x in other if x['actor']==aid and x['status']=='accepted' and x['action']['kind']=='say' and 'a' in x['action']['targets']]
  if available:self.check(bool(replies),f'未产生实际NPC回复: {text}')
  else:
   self.check(not replies,f'不在可回应状态的NPC被强制回答: {text}')
   reason_text=r['text']+' '+r.get('outcome','')+' '+r.get('decision_notice','')
   self.check(any(x in reason_text for x in ('睡','休息','太忙','修习','腾不出','赶路','无法回应','没有回应','未回应','没有应答')),f'缺少有事实依据的无法回应原因: {text}')
  for reply in replies:self.check(reply in r['text'],f'NPC已说的话未呈现: {reply}')
  self.check(text in r['text'],f'玩家原话未呈现: {text}')
  self.report[-1]['actual_npc_replies']=replies
  self.report[-1]['recipient_available']=available
  return r,replies
 def system(self,i,r,op,item):
  before,old,_=self.snapshot(i);rr=self.q('system',id=i,revision=r['revision'],request=f'qa-{op}-{item}',operation=op,item=item)
  after,new,_=self.snapshot(i);self.assertEqual(after[:-1],before);e=after[-1];self.assertEqual(e['kind'],'civ_upgrade')
  receipt=e['textworld_receipt'];self.assertEqual(receipt['command']['operation'],op);self.assertEqual(receipt['command']['item'],item)
  self.assertEqual(rr['revision'],r['revision']+1);self.assertEqual(old['time'],new['time'])
  return rr,receipt
 def test_single_save_twenty_turns(self):
  i,r=self.new('东方仙侠','凡人修仙',True);first,state,_=self.snapshot(i);self.prose(r,'opening')
  self.check(r['episode_options'].get('perspective')=='第二人称','new default not second person')
  # Real finite trade/study receipt, not a mock wallet or a story-only item.
  r,gift=self.system(i,r,'claim','starter');self.assertEqual(gift['player_delta']['tw_merit'],2)
  r,buy=self.system(i,r,'buy','tw1_baicao');self.assertEqual(buy['player_delta'],{'tw_merit':-2,'tw1_baicao':1})
  r,study=self.system(i,r,'use','tw1_baicao');self.assertEqual(study['player_delta'],{'tw1_baicao':-1});self.assertEqual(study['effect']['kind'],'knowledge')
  # Three explicit questions and a genuinely independent relationship contact.
  r,reply1=self.ask(i,r,'你叫什么名字？')
  if reply1:self.check(any('许清' in x for x in reply1),'name answer lacks actual known identity')
  goals=r['practice_goals'];self.assertTrue(goals,'actual practice system enabled')
  topic=goals[0]['topic'];pre=self.snapshot(i);p=self.q('practice_goal_preview',id=i,revision=r['revision'],topic=topic)
  self.assertEqual(self.snapshot(i),pre)
  r,_,_,old,new=self.commit(i,r,'修习阶段：'+p['goal']['label'],{'civ_practice','wait','wake'},practice_goal_token=p['token'],confirmed=True)
  self.assertTrue(r['advance']['practice_goal']);self.assertLessEqual(r['advance']['practice_goal']['new_sessions'],p['goal']['max_new_sessions'])
  old_k=old['civilization']['knowledge']['a'].get(topic,{}).get('understanding',0);new_k=new['civilization']['knowledge']['a'].get(topic,{}).get('understanding',0)
  self.assertTrue(new_k>old_k or r['advance']['practice_goal']['active'] or r['advance']['stop_reason'] in ('new_event','urgent_need','resource_limit','action_conflict'),('practice',r['advance']))
  # Interrupted stage continuation can leave the actor genuinely occupied.
  # Do not bypass the visible availability guard to force a conversation.
  for _ in range(8):
   _,_,v=self.snapshot(i)
   if not v['civilization'].get('practice_session'):break
   r,*_=self.act(i,r,'wait')
  self.assertFalse(self.snapshot(i)[2]['civilization'].get('practice_session'),'bounded real practice did not finish after waiting')
  r,reply2=self.ask(i,r,'药田协作有什么安排？')
  if reply2:self.check(any('药田' in x or '活' in x or '不清楚' in x or '不知道' in x or '不想' in x for x in reply2),'job answer not addressing real task or refusal')
  if r['people']:
   r,reply3=self.ask(i,r,'你愿意聊聊吗？不方便也没关系。')
  if any(x['action']['kind']=='civ_socialize' for x in r['actions']):r,*_=self.act(i,r,'civ_socialize')
  # Actual skill study unlocks paid work; harvest and paid stage advance.
  for key in ('water','herbs','food'):
   r,_,_,old,new=self.act(i,r,'civ_harvest',resource=key);self.assertGreater(new['civilization']['inventories']['a'].get(key,0),old['civilization']['inventories']['a'].get(key,0))
  if any(x['action']['kind']=='civ_work' for x in r['actions']):
   r,_,_,old,new=self.act(i,r,'civ_work');self.assertGreater(new['civilization']['cash']['a'],old['civilization']['cash']['a'])
  else:self.gaps.append('未提供真实帮工入口')
  # Travel across actual routes; no invented encounter or combat.
  r,*_=self.act(i,r,'move',destination='market')
  recs,s,v=self.snapshot(i);self.assertEqual(v['world']['place'],'market')
  if any(x['action']['kind']=='civ_buy' for x in r['actions']):r,*_=self.act(i,r,'civ_buy')
  if any(x['action']['kind']=='civ_offer' for x in r['actions']):r,*_=self.act(i,r,'civ_offer')
  if r['people']:r,_=self.ask(i,r,'这里有什么需要留意的？')
  # Explicitly unsupported battle remains unexecuted rather than narrated as a victory.
  records0,state0,p0=self.snapshot(i);supported=any(k in fields(p0) for k in ('attack','fight','combat','civ_attack','domain_combat'))
  if not supported:
   with self.assertRaises(ValueError):self.q('act',id=i,revision=r['revision'],intent='发动不存在的战斗能力，强制获胜')
   self.assertEqual(self.snapshot(i),(records0,state0,p0))
  # Continue actual current choices, switching among routes and practical actions.
  while len(self.report)<22:
   _,_,v=self.snapshot(i);place=v['world']['place']
   acts=r['actions'];candidate=next((x for x in acts if x['action']['kind']=='move' and x['action']['destination']=='outer_court'),None) if place!='outer_court' and len(self.report)%3==0 else None
   if candidate is None and len(self.report)%4==0:candidate=next((x for x in acts if x['action']['kind']=='move'),None)
   if candidate is None and r['people'] and len(self.report)%5==0:r,_=self.ask(i,r,'你现在有什么打算？');continue
   if candidate is None:
    want=('civ_work','civ_harvest','wait') if len(self.report)%2==0 else ('civ_consume','civ_harvest','wait')
    for k in want:
     candidate=next((x for x in acts if x['action']['kind']==k),None)
     if candidate:break
   self.assertIsNotNone(candidate,r['actions']);a=candidate['action'];r,*_=self.act(i,r,a['kind'],**{k:v for k,v in a.items() if k!='kind'})
  final,st,last=self.snapshot(i);self.assertEqual(final[:len(first)],first);self.assertGreater(st['time'],state['time']+120)
  self.assertGreaterEqual(len(self.report),20);self.assertTrue(any(row['batches']>1 for row in self.report));self.assertTrue(any(row['npc'] for row in self.report))
  # Native export/re-import produces same verified event chain/state under a distinct ID.
  mobile.WORLD_POOL.close();reopened=self.q('read',id=i);self.assertEqual(reopened['text'],r['text']);self.assertEqual(self.snapshot(i)[0],final)
  exported=self.q('backup_export',id=i)['content'];j=self.q('backup_import',content=exported)['id'];self.assertNotEqual(i,j)
  exported_rows,exported_state,_=self.snapshot(j);self.assertEqual(exported_rows,final);self.assertEqual(exported_state,st)
  self.assertTrue(self.q('history',id=i)['lines']);self.assertEqual(self.q('usage')['calls'],0)
  print('SINGLE SAVE',json.dumps({'actual_act_turns':len(self.report),'system_events':3,'final_revision':len(final),'elapsed_world_minutes':st['time'],'report_chars':[x['chars'] for x in self.report],'npc_action_kinds':sorted({k for x in self.report for k in x['npc']}),'battle_supported':supported,'practice':{'before':old_k,'after':new_k,'stop':next(x['stop'] for x in self.report if x['tag'].startswith('修习阶段'))},'gaps':self.gaps},ensure_ascii=False))
  if os.environ.get('TW_NARRATIVE_REPORT'):Path(os.environ['TW_NARRATIVE_REPORT']).write_text(json.dumps(self.report,ensure_ascii=False,indent=2))
  if not BASELINE:self.assertEqual(self.gaps,[])
 def test_genre_smoke_six_worlds(self):
  results=[]
  for family,subgenre in GENRES:
   with self.subTest(family=family):
    i,r=self.new(family,subgenre);self.prose(r,f'{family}开篇');old_rev=r['revision']
    self.assertTrue(r['actions']);self.assertTrue(r['people'])
    r,replies=self.ask(i,r,'你叫什么名字？');self.assertGreater(r['revision'],old_rev)
    r,*_=self.act(i,r,'move');self.assertEqual(self.q('usage')['calls'],0)
    results.append({'genre':family,'currency':r['currency_name'],'actual_reply':bool(replies),'revision':r['revision'],'scene':self.snapshot(i)[2]['world']['place']})
  print('GENRE SMOKE',json.dumps({'worlds':results,'gaps':self.gaps},ensure_ascii=False))
  if not BASELINE:self.assertEqual(self.gaps,[])

if __name__=='__main__':unittest.main(verbosity=2)
