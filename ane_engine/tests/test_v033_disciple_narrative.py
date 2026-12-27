"""V033 real M9 direct-consent, reward/feedback, privacy and native replay.
Original synthetic test fixture only. Actual DeepSeek parser receives local
synthetic SSE bytes; no real network, model or user archive.
"""
import io,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
BASE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(BASE/'lite_engine/tests'))
import test_domain_disciples as backend
from domain_disciples import execute
from domain_ledger import apply,apply_actor_training,view,DomainError
from performance import FastKernel
from world_backup import export_world,import_world
from lite import DeepSeek
from ane_engine import Studio,Settings
from ane_engine.longform import render_episode
from ane_engine.disciple_facts import include_discipleship
from ane_engine.presentation import normalize_response,screen_paragraphs

def sse(x):return ('data: '+json.dumps(x,ensure_ascii=False,separators=(',',':'))+'\r\n\r\n').encode()
def chunk(t=None,finish=None):return sse({'choices':[{'index':0,'delta':{'content':t} if t is not None else {},'finish_reason':finish}]})
class Split(io.BytesIO):
 def read1(self,n):return self.read(min(n,9))

class DiscipleNarrativeTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
  self.reader=Studio(Path(self.tmp.name)/'reader.sqlite');self.addCleanup(self.reader.close)
  self.st=Settings(perspective='第三人称限知',psychology='关闭')
 def world(self,accept=True):
  fixture=backend.DiscipleTests();w,root,agent=fixture.world(accept=accept);self.addCleanup(fixture.doCleanups)
  self.fixture=fixture;self.w=w;self.k=w.kernel;self.root=root;self.agent=agent;self.target=fixture.target;self.other=fixture.other
  fixture.join(w);self.base=self.k.revision()
 def invite(self):
  return self.fixture.invite(self.w)
 def respond(self,r,status):
  self.fixture.respond(self.w,r['offer'],status);return self.k.revision()
 def render(self,after,through,status,good,bad=(),kind='disciple'):
  events=[];calls=[];prior=self.k.records();old=self.k.verify()
  def wire(req,timeout):
   data=json.loads(req.data);packet=json.loads(data['messages'][1]['content']);calls.append(packet)
   self.assertTrue(data['stream']);self.assertIn('discipleship_scope',packet)
   self.assertNotIn('disciple_'+self.offer['offer'].split('disciple_',1)[-1],str(packet))
   # Only the actual player's permitted information, not other person's
   # raw training/evidence, reserve or a private rule candidate.
   self.assertNotIn('training_gain',str(packet));self.assertNotIn('gross',str(packet));self.assertNotIn('PRIVATE_TEST',str(packet))
   f=next(x for x in packet['facts'] if x['phase']=='current' and (x.get('settlement') or {}).get('kind')==kind and x['settlement']['status']==status)
   # Other actual events in this span get their exact factual text, never
   # suppressed in order to make the targeted receipt look good.
   rows=[]
   for x in packet['facts']:
    if x['phase']!='current':continue
    text=good if x['id']==f['id'] and good is not None else x['text']+('{{Q:'+x['id']+'}}' if 'quote' in x else '')
    rows.append({'refs':[x['id']],'text':text})
    if x['id']==f['id']:rows.extend({'refs':[f['id']],'text':t} for t in bad)
   raw=json.dumps({'paragraphs':rows},ensure_ascii=False)
   return Split(b''.join(chunk(raw[i:i+19]) for i in range(0,len(raw),19))+chunk(finish='stop')+b'data: [DONE]\n\n')
  with patch('lite.open_model',side_effect=wire):
   result=render_episode(self.reader,self.k,'disciple-world','reader','a',after=after,through=through,provider=DeepSeek('V033_SYNTHETIC_NOT_REAL',timeout=2),settings=self.st,on_stream=events.append)
  self.assertEqual(len(calls),1,result);self.assertEqual(result['provider_calls'],1)
  self.assertTrue(any(e['type']=='paragraph' for e in events));self.assertEqual(events[-1]['type'],'final')
  if good:self.assertIn(good,result['text'],result)
  for text in bad:self.assertNotIn(text,result['text']);self.assertNotIn(text,str(events))
  self.assertEqual(len(result['rejected_paragraphs']),len(bad),result)
  self.assertEqual(result['factual_patch_count'],0,result)
  self.assertEqual(result['literary_status'],'partial' if bad else 'editorial',result)
  self.assertEqual(self.k.records(),prior);self.assertEqual(self.k.verify(),old)
  notices=[n for n in result['settlement_notices'] if n['kind']==kind and n['status']==status]
  self.assertEqual(len(notices),1,result);self.assertEqual(notices[0]['reward'],status in ('rewarded','credited'))
  self.assertTrue(after<notices[0]['revision']<=through)
  print('V033 actual',kind,status,'ref',notices[0]['ref'],'rejected',len(bad),'calls',result['provider_calls'])
  return result
 def test_actual_pending_accept_reward_and_native_replay(self):
  self.world();self.offer=self.invite();pending=self.k.revision()
  self.assertFalse(view(self.k,'a')['disciple_bindings'])
  pending_story=self.render(self.base,pending,'pending','林试向周样提出收徒邀请，周样尚未决定。',[
   '周样已经成为亲传弟子。','周样已经拜林试为师。','对方已自主接受收徒邀请。','系统自动发放收徒奖励。','周样承诺效忠。'])
  with self.assertRaises(DomainError):apply(self.k,'a','too-early',pending,'recruit',{'seq':pending,'id':self.offer['offer']})
  accepted=self.respond(self.offer,'accepted')
  self.assertEqual(view(self.k,'a')['balances']['contribution']['amount'],10)
  self.assertEqual(self.k.verify()['domain']['disciple_bindings'][self.target]['accepted_revision'],accepted)
  accepted_story=self.render(pending,accepted,'accepted','周样已自主接受收徒邀请，直接师徒关系已实际登记。',[
   '顾例成为亲传弟子。','顾例的直接师徒关系已实际登记。','周样与顾例成为师徒。','我已经拜周样为师。','周样成为首席弟子。','系统自动发放收徒奖励。','周样因此好感提升。','林试取得三十贡献点。'])
  reward=apply(self.k,'a','actual-reward',accepted,'recruit',{'seq':accepted,'id':self.offer['offer']});end=self.k.revision()
  self.assertEqual(view(self.k,'a')['balances']['contribution']['amount'],12)
  reward_story=self.render(accepted,end,'rewarded','另行结算收徒奖励，本次取得2贡献点。',[
   '系统自动发放收徒奖励。','因收徒奖励结算，领取12贡献点。','收徒奖励，取得2铜钱。','收徒奖励，取得三十贡献点。'],kind='disciple_reward')
  refs=[pending_story['settlement_notices'][0]['ref'],accepted_story['settlement_notices'][0]['ref'],reward_story['settlement_notices'][0]['ref']]
  self.assertEqual(len(set(refs)),3)
  again=render_episode(self.reader,self.k,'disciple-world','reader','a',after=accepted,through=end,provider=None,settings=self.st)
  self.assertEqual(again['settlement_notices'],reward_story['settlement_notices']);self.assertEqual(again['provider_calls'],0)
  raw=export_world(self.root,backend.ID)['content'];new=import_world(self.root,raw)
  replay=FastKernel(self.root/(new['id']+'.sqlite'));self.addCleanup(replay.db.close)
  r=render_episode(self.reader,replay,'replayed','reader','a',after=accepted,through=end,provider=None,settings=self.st)
  self.assertEqual(r['settlement_notices'],reward_story['settlement_notices']);self.assertEqual(r['source_hash'],again['source_hash'])
  self.assertEqual(replay.verify(),self.k.verify())
 def test_independent_reject_and_cancel_never_bind_or_reward(self):
  self.world(False);self.offer=self.invite();pending=self.k.revision();rejected=self.respond(self.offer,'rejected')
  self.assertFalse(view(self.k,'a')['disciple_bindings'])
  self.render(pending,rejected,'rejected','周样已自主拒绝收徒邀请，未登记师徒关系。',['周样已经拜林试为师。','我已自主拒绝收徒邀请。','收徒奖励到账。'])
  self.world();self.offer=self.invite();pending=self.k.revision();execute(self.k,'a','cancel-test',pending,'cancel',offer=self.offer['offer']);end=self.k.revision()
  self.assertFalse(view(self.k,'a')['disciple_bindings'])
  self.render(pending,end,'cancelled','我已取消向周样提出的收徒邀请。',['周样已自主拒绝收徒邀请。','周样成为亲传弟子。'])
  for mode,actor in [('actor',self.other),('god',None)]:
   facts=self.k.collect(mode,actor,after=self.base,through=end)['facts']
   extra=include_discipleship(self.k,self.k.records(),facts,actor,self.base,end)
   self.assertFalse(any((f.get('settlement') or {}).get('kind')=='disciple' for f in extra))
  recipient=self.reader.render(self.k,'disciple-world','reader',self.target,after=self.base,through=end,settings=self.st)
  self.assertIn('林试',recipient['text']);self.assertIn('取消',recipient['text']);self.assertNotIn(self.offer['offer'],recipient['text'])
 def test_actual_training_private_feedback_only_credited_and_leaving_ends(self):
  self.world();self.offer=self.invite();accepted=self.respond(self.offer,'accepted')
  st=apply_actor_training(self.k,self.target,'training-start',accepted,'train');start=self.k.revision()
  self.w.step('a',{'kind':'wait'})
  done=apply_actor_training(self.k,self.target,'training-end',self.k.revision(),'train',{'seq':st['revision'],'id':'training-start'});finished=self.k.revision()
  self.assertEqual(done['training']['growth'],7)
  # The owner is not licensed to see the NPC's private progression simply
  # because a binding exists. The actor themselves sees only their own.
  for viewer in ('a',self.other):
   facts=self.k.collect('actor',viewer,after=accepted,through=finished)['facts']
   extra=include_discipleship(self.k,self.k.records(),facts,viewer,accepted,finished)
   self.assertFalse(any((f.get('settlement') or {}).get('kind')=='domain_training' for f in extra),extra)
  own=self.reader.render(self.k,'w','reader',self.target,after=accepted,through=finished,settings=self.st)
  self.assertIn('本次增长7合成培养单位',own['text']);self.assertNotIn('training-start',own['text'])
  self.assertEqual(view(self.k,'a')['attributes']['power']['value'],100)
  fb=apply(self.k,'a','actual-feedback',finished,'feedback',{'seq':done['revision'],'id':'training-end'});end=self.k.revision()
  self.assertEqual(fb['feedback']['credited'],50)
  self.render(finished,end,'credited','另行实际结算师徒修习反馈，本人本次取得50合成培养单位。',[
   '修习反馈到账，获得150合成培养单位。','修习反馈到账，取得100培养单位。','自动发放修习反馈。','发生师徒修习反馈，林试成功突破到筑基期。'],kind='disciple_feedback')
  self.agent.leave=True;self.agent.join=False
  self.k.schedule(self.w.view('a')['time'],self.target,'由你独立考虑离开组织。');self.w.step('a',{'kind':'wait'});leave=self.k.revision()
  self.assertEqual(self.k.verify()['domain']['disciple_bindings'][self.target]['status'],'ended')
  self.render(end,leave,'ended','与周样相关的实际组织关系终止，直接师徒登记已失效。',[
   '周样仍然是林试的亲传弟子。','周样重新成为亲传弟子。','收徒奖励到账。'])
 def test_gift_accept_and_ordinary_group_join_never_authorize_v5_binding(self):
  src=[{'id':'E1.1','phase':'current','kind':'domain_gift_response','text':'对方已自主接受赠礼，示例手册 ×2 实际转交。','settlement':{'kind':'gift','status':'accepted','side':'sender','quantity':2,'label':'示例手册'}},
       {'id':'E2.1','phase':'current','kind':'civ_member_change','text':'周样实际加入初建宗门。','membership':{'status':'joined','group':'初建宗门','member':'周样'}}]
  rows,flags=normalize_response({'paragraphs':[{'refs':['E1.1','E2.1'],'text':'周样已经成为亲传弟子。'},{'refs':['E1.1'],'text':'对方已自主接受赠礼，示例手册 ×2 实际转交。'}]})
  good,bad,*_=screen_paragraphs(rows,src,src,flags,[400,800],player_name='林试',settlement_context=True,disciple_context=True)
  self.assertEqual(len(good),1);self.assertEqual(len(bad),1)
if __name__=='__main__':unittest.main()
