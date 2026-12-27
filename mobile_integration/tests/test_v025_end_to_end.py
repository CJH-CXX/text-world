"""Actual JNI JSON dispatcher + M9/FastWorld + ANE, synthetic provider only.
No network, no DeepSeek quality claim, no real API Key or personal saves.
"""
import io,json,os,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from contextlib import closing
base=Path(__file__).resolve().parents[1]
sys.path[:0]=[os.environ['TW_TEST_PACKAGE_ROOT']] if 'TW_TEST_PACKAGE_ROOT' in os.environ else [str(base/'assets'),str(base.parent),str(base.parent/'lite_engine')]
import mobile
from lite import LiteWorld,RuleAgent
from engine import civilization
USAGE={'prompt_tokens':80,'prompt_cache_hit_tokens':50,'prompt_cache_miss_tokens':30,'completion_tokens':20,'total_tokens':100}
KEY='SYNTHETIC_TEST_NOT_REAL_KEY'

class EndToEnd(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup);self.root=Path(self.t.name)
  self.calls=[];self.mode='normal'
 def q(self,op,**kw):
  response=json.loads(mobile.dispatch(json.dumps({'root':str(self.root),'op':op,**kw},ensure_ascii=False)))
  self.assertTrue(response['ok'],response.get('message'))
  return response['data']
 def live(self,**kw):return dict(online=True,key=KEY,model='deepseek-flash',**kw)
 def transport(self,req,timeout):
  body=json.loads(req.data);pk=json.loads(body['messages'][1]['content']);inst=body['messages'][0]['content']
  self.assertNotIn(KEY,str(pk));finish='stop'
  if 'opening' in pk and 'current_ref_ids' in pk:
   self.calls.append(('opening' if pk['opening'] else 'episode',pk.get('goal_chars'),body['max_tokens']))
   # Use only actual fact refs and verbatim quote markers in this fixture.
   facts=[f for f in pk['facts'] if f['id'] in pk['current_ref_ids']]
   snaps=[f for f in pk['facts'] if f.get('phase')=='snapshot']
   if pk['opening']:
    extras=[f for f in pk['facts'] if f.get('kind') in ('location','place','time','own_identity','identity','profile','goal','visible_people','nearby','visible_routes','route','known_context','known_history')]
   else:extras=[f for f in pk['facts'] if f.get('kind') in ('location','place')][:1]
   rows=[];seen=set()
   for f in facts+extras:
    if f['id'] in seen:continue
    seen.add(f['id']);text=f.get('text','')+('{{Q:'+f['id']+'}}' if 'quote' in f else '')
    if text.strip():rows.append({'refs':[f['id']],'text':text})
   if not rows:raise AssertionError('no actor-visible facts to render')
   if self.mode=='broken':
    content='INVALID_UNSOURCED_NPC_BECOMES_SERVANT'
   elif self.mode=='truncated':
    content='{"paragraphs":['+json.dumps(rows[0],ensure_ascii=False)+',{"refs":["NOT_REAL"],"text":"UNFINISHED_TAIL'
    finish='length'
   else:content=json.dumps({'paragraphs':rows},ensure_ascii=False)
  elif 'paragraphs' in pk and isinstance(pk['paragraphs'],list):
   self.calls.append(('review',None,body['max_tokens']))
   content=json.dumps({'checks':[{'index':i,'refs':r['refs'],'pass':True,'issues':[]} for i,r in enumerate(pk['paragraphs'])]},ensure_ascii=False)
  elif 'candidates' in pk:
   self.calls.append(('intent',None,body['max_tokens']))
   c=next(x for x in pk['candidates'] if x['action']['kind']=='say')
   answer={'status':'proposal','options':[{'id':c['id'],'args':{'targets':[c['slots']['targets']['values'][0]],'text':'我准备把宗门库房整理明白。'}}]}
   content=json.dumps(answer,ensure_ascii=False)
  elif 'actor' in pk:
   self.calls.append(('npc-private',None,body['max_tokens']))
   content=json.dumps(RuleAgent()(pk),ensure_ascii=False)
  else:
   self.calls.append(('npc-ultra',None,body['max_tokens']))
   self.assertNotIn('a',pk) # human actor never simulated in this turn
   content=json.dumps({'actors':{i:RuleAgent()(v['private_view']) for i,v in pk.items()}},ensure_ascii=False)
  return io.BytesIO(json.dumps({'choices':[{'finish_reason':finish,'message':{'content':content}}],'usage':USAGE},ensure_ascii=False).encode())
 def history_text(self,wid):
  r=self.q('history',id=wid);return '\n'.join(r['lines'])
 def state(self,wid):
  with closing(LiteWorld(self.root/(wid+'.sqlite'),offline=True)) as w:
   return w.kernel.verify(),w.kernel.records()
 def test_sect_opening_action_history_autonomy_and_truncation(self):
  self.q('set_episode_settings',settings={'enabled':True,'length':'长'})
  preview=self.q('preview',source='创立宗门，从外门院落开始。角色希望通过实际经营和学习逐步建立宗门，不预定收徒结果。',config={'family':'东方仙侠','subgenre':'宗门收徒','system':True,'seed':5,'character':{'name':'陈长生','identity':'宗门创立者','background':'希望以实际劳动、交往和积累维持宗门。'}})
  with patch('lite.open_model',self.transport):
   make=self.q('create',**self.live(token=preview['token'],mode='ultra',write_opening=True));wid=make['id']
   opening=self.q('read',id=wid);initial=opening['revision'];self.assertEqual(initial,make['initial_revision'])
   self.assertTrue(opening['text']);self.assertTrue(any(x[0]=='opening' and x[2]>=3600 for x in self.calls))
   self.assertIn(opening['episode']['literary_status'],('verified','reviewed','editorial','partial'),opening['episode'])
   s,rows=self.state(wid);self.assertFalse(any(r.get('kind')=='batch' for r in rows))
   before=len(self.calls);self.assertEqual(self.q('read',id=wid)['text'],opening['text']);self.assertEqual(len(self.calls),before)
   self.assertGreaterEqual(opening['suggested_count'],4);self.assertLessEqual(opening['suggested_count'],8)
   item=next(a for a in opening['actions'][:opening['suggested_count']] if a['action']['kind']=='say')
   first=self.q('act',**self.live(id=wid,revision=initial,scene_choice_id=item['id']))
   self.assertEqual(first['revision'],initial+1);self.assertIn('已结算',first['outcome']);self.assertTrue(first['text'])
   self.assertEqual(self.q('read',id=wid)['text'],first['text'])
   prop=self.q('propose_action',**self.live(id=wid,revision=first['revision'],intent='向眼前人说明我准备整理库房。'))
   self.assertEqual(self.q('read',id=wid)['revision'],first['revision'])
   self.assertEqual(len(prop['options']),1)
   second=self.q('act',**self.live(id=wid,revision=first['revision'],proposal_token=prop['token'],index=0))
   self.assertEqual(second['revision'],first['revision']+1);self.assertIn('已结算',second['outcome'])
   self.assertIn('我准备把宗门库房整理明白',self.history_text(wid))
   old=second['text'];self.mode='broken'
   rewrite=self.q('literary',**self.live(id=wid,revision=second['revision']))
   self.assertEqual(rewrite['literary_status'],'fallback')
   self.assertEqual(self.q('read',id=wid)['text'],old)
   self.assertNotIn('INVALID_UNSOURCED',self.q('read',id=wid)['text'])
   self.mode='truncated';r=self.q('act',**self.live(id=wid,revision=second['revision'],intent='对'+second['people'][0]['name']+'说：今天先商量到这里。'))
   self.assertEqual(r['revision'],second['revision']+1);self.assertNotIn('UNFINISHED_TAIL',r['text'])
   historical=self.history_text(wid)
   self.assertIn('我准备把宗门库房整理明白',historical);self.assertIn('今天先商量到这里',historical)
   self.mode='normal';self.q('mode',id=wid,mode='multi')
   for _ in range(4):r=self.q('act',**self.live(id=wid,revision=r['revision'],intent='等待'))
   s,rows=self.state(wid);self.assertGreaterEqual(len([x for x in rows if x.get('kind')=='batch']),7)
   self.assertTrue(any(x['action']['kind']!='wait' for actor,rs in s['history'].items() if actor!='a' for x in rs))
   self.assertTrue(civilization.conservation(s['civilization'])['ok'])
   self.assertTrue(any(x[0]=='npc-ultra' for x in self.calls));self.assertTrue(any(x[0]=='npc-private' for x in self.calls))
   self.assertEqual(self.q('usage')['calls'],len(self.calls))
   self.assertIn('lines',self.q('history',id=wid))
if __name__=='__main__':unittest.main()
