"""JNI author/editor and sustained-play regression. Synthetic local wire only."""
import json,unittest,time,sys
from pathlib import Path
from unittest.mock import patch
# Reuse the test-only transport helper without importing its TestCase name
# into this module's test discovery namespace.
import test_v025_end_to_end as fixture
import mobile
from engine import civilization

class EditorE2E(unittest.TestCase):
 def setUp(self):
  self.f=fixture.EndToEnd();self.f.setUp();self.addCleanup(self.f.doCleanups)
  self.q=self.f.q;self.live=self.f.live;self.raw=[]
 def transport(self,req,timeout):
  data=json.loads(req.data);p=json.loads(data['messages'][1]['content'])
  self.raw.append(p)
  return self.f.transport(req,timeout)
 def make(self):
  prev=self.q('preview',source='宗门庭院',config={'family':'东方仙侠','subgenre':'宗门收徒','seed':6,'system':True})
  made=self.q('create',token=prev['token'],mode='ultra')
  return made['id'],self.q('read',id=made['id'])
 def approve(self,wid,kind,text):
  p=self.q('advisor_preview',id=wid,proposal={'kind':kind,'text':text})
  self.assertEqual(p['status'],'pending')
  return self.q('advisor_confirm',id=wid,token=p['token'],revision=p['revision'])
 def fail(self,op,**kw):
  r=json.loads(mobile.dispatch(json.dumps({'root':str(self.f.root),'op':op,**kw},ensure_ascii=False)))
  self.assertFalse(r['ok'],r);return r
 def test_author_context_next_episode_not_npc_and_cancel_failure_no_calls(self):
  self.q('set_episode_settings',settings={'enabled':True,'length':'长'})
  wid,r=self.make();state,rows=self.f.state(wid);rev=r['revision']
  direction='AUTHOR_DIRECTION_ONLY：叙述克制，关注已经发生的劳动。'
  setting='AUTHOR_SETTING_ONLY：后续可以表现互助意向，但不能凭空生成人物行为。'
  cancelled='ABANDONED_EDIT_NEVER_APPLIES'
  with patch('lite.open_model',self.transport):
   d=self.approve(wid,'direction',direction);s=self.approve(wid,'setting',setting)
   self.assertEqual(self.f.state(wid)[1],rows)
   self.assertEqual(len(self.raw),0);self.assertEqual(self.q('usage')['calls'],0)
   # Preview abandoned and superseded; no actual edit or model request.
   x=self.q('advisor_preview',id=wid,proposal={'kind':'direction','text':cancelled})
   y=self.q('advisor_preview',id=wid,proposal={'kind':'title','text':'庭院新名'})
   title=self.q('advisor_confirm',id=wid,token=y['token'],revision=y['revision'])
   self.assertEqual(title['view']['title'],'庭院新名')
   self.fail('advisor_confirm',**self.live(id=wid,token=x['token'],revision=x['revision']))
   self.fail('advisor_preview',**self.live(id=wid,proposal={'kind':'grant_resource','text':'凭空赐予资产'}))
   self.assertEqual(len(self.raw),0)
   self.assertNotIn(cancelled,str(self.q('advisor_status',id=wid)['author_context']))
   # One meaningful ordinary player action generates a new real episode.
   person=r['people'][0]['name']
   r=self.q('act',**self.live(id=wid,revision=rev,intent='对'+person+'说：先从自己能做的事开始。'))
   self.assertEqual(r['revision'],rev+1)
   generations=[p for p in self.raw if 'current_ref_ids' in p]
   self.assertTrue(generations)
   self.assertIn(direction,generations[-1]['author_context']['direction'])
   self.assertIn(setting,generations[-1]['author_context']['setting'])
   for pk in self.raw:
    self.assertNotIn(cancelled,str(pk))
    if 'current_ref_ids' not in pk:self.assertNotIn(direction,str(pk))
   # Undo is presentation only; a next episode no longer receives that direction.
   n=len(self.raw);old_records=self.f.state(wid)[1]
   self.q('advisor_undo',id=wid,edit_id=d['id'],revision=r['revision'])
   self.assertEqual(len(self.raw),n);self.assertEqual(self.f.state(wid)[1],old_records)
   p=self.q('advisor_preview',id=wid,proposal={'kind':'setting','text':'STALE_PREVIEW'})
   r=self.q('act',**self.live(id=wid,revision=r['revision'],intent='对'+r['people'][0]['name']+'说：今天继续记下这些事情。'))
   ctx=[pk for pk in self.raw if 'current_ref_ids' in pk][-1].get('author_context',{})
   self.assertNotIn(direction,ctx.get('direction',[]));self.assertIn(setting,ctx.get('setting',[]))
   n=len(self.raw);calls=self.q('usage')['calls']
   self.fail('advisor_confirm',**self.live(id=wid,token=p['token'],revision=p['revision']))
   self.assertEqual(len(self.raw),n);self.assertEqual(self.q('usage')['calls'],calls)
   # Failure of a paid rewrite retains the prior presentation; duplicate
   # confirmation is no extra provider call, read never auto retries.
   prevtext=r['text'];p=self.q('advisor_preview',id=wid,proposal={'kind':'rewrite','text':'请忠实重写当前段落。'})
   self.f.mode='broken';self.fail('advisor_confirm',**self.live(id=wid,token=p['token'],revision=p['revision']))
   self.assertEqual(self.q('read',id=wid)['text'],prevtext)
   n=len(self.raw);calls=self.q('usage')['calls']
   self.fail('advisor_confirm',**self.live(id=wid,token=p['token'],revision=p['revision']))
   self.assertEqual(len(self.raw),n);self.assertEqual(self.q('usage')['calls'],calls)
   self.assertEqual(self.q('read',id=wid)['revision'],r['revision'])
 def test_sustained_normal_offline_turns_no_network_or_lost_history(self):
  self.q('set_episode_settings',settings={'enabled':False,'length':'中'})
  wid,r=self.make();rev=r['revision'];start=time.monotonic()
  with patch('lite.open_model',side_effect=AssertionError('offline must not contact provider')):
   for i in range(60):
    r=self.q('act',id=wid,revision=r['revision'],intent='等待')
    self.assertEqual(r['revision'],rev+i+1)
   # Read several windows and verify real history and active NPCs.
   latest=self.q('history',id=wid);older=self.q('history',id=wid,end=latest['before'])
   self.assertLess(older['before'],latest['before']);self.assertEqual(self.q('usage')['calls'],0)
  elapsed=time.monotonic()-start
  st,rows=self.f.state(wid);self.assertEqual(len([e for e in rows if e.get('kind')=='batch']),60)
  self.assertTrue(any(a['action']['kind']!='wait' for k,rs in st['history'].items() if k!='a' for a in rs))
  self.assertTrue(civilization.conservation(st['civilization'])['ok'])
  print('60实际离线JNI回合耗时 %.3fs（此云环境，不代表手机或真实网络）' % elapsed)
if __name__=='__main__':unittest.main()
