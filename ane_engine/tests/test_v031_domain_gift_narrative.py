"""Actual M9 V031 participant-visible gift statuses and replay (synthetic only)."""
import json,tempfile,unittest,sys
from pathlib import Path
BASE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(BASE/'lite_engine/tests'))
import test_domain_gifts as backend
from domain_gifts import execute
from domain_ledger import apply,view
from performance import FastKernel
from world_backup import export_world,import_world
from ane_engine import Studio,Settings
from ane_engine.longform import render_episode

class GiftNarrativeTests(unittest.TestCase):
 def build(self,accept=True,returns=False):
  d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup)
  fixture=backend.Gifts();w,path,agent=fixture.build(accept,returns=returns);self.addCleanup(fixture.doCleanups)
  self.fixture=fixture;self.w=w;self.k=w.kernel;self.target=fixture.target;self.other=fixture.other;self.path=path;self.agent=agent
  self.reader=Studio(Path(d.name)/'reader.db');self.addCleanup(self.reader.close)
  self.st=Settings(perspective='第三人称限知',psychology='关闭')
  self.base=self.k.revision()
 def invite(self):
  return execute(self.k,'a','gift-test-1',self.k.revision(),'invite',target=self.target,item='guide',quantity=2)
 def settle(self,offer,status):
  for _ in range(4):
   self.w.step('a',{'kind':'wait'})
   if self.k.state()['domain']['gifts'][offer['offer']]['status']==status:return self.k.revision()
  self.fail('actual independent recipient did not settle')
 def render_status(self,after,through,status,good,bad):
  events=[];seen=[];prior=self.k.records()
  class Provider:
   def presentation_stream(_,i,p,l,on_delta=None,cancel=None):
    seen.append(p)
    self.assertIn('settlement_scope',p)
    self.assertNotIn('gift_',json.dumps(p,ensure_ascii=False).replace('domain_gift_response','').replace('domain_gift','').replace('gift_return',''))
    f=next(f for f in p['facts'] if f.get('phase')=='current' and (f.get('settlement') or {}).get('status')==status)
    if status!='returned':
     self.assertEqual(f['settlement']['quantity'],2);self.assertEqual(f['settlement']['label'],'示例手册')
     self.assertEqual(f['settlement']['side'],'sender')
    rows=[{'refs':[f['id']],'text':good}]+[{'refs':[f['id']],'text':x} for x in bad]
    raw=json.dumps({'paragraphs':rows},ensure_ascii=False);on_delta(raw)
    return {'content':raw,'finish_reason':'stop'},{}
  r=render_episode(self.reader,self.k,'giftworld','reader','a',after=after,through=through,provider=Provider(),settings=self.st,on_stream=events.append)
  self.assertEqual(len(seen),1,r);self.assertEqual(r['provider_calls'],1,r);self.assertIn(good,r['text'],r)
  for x in bad:self.assertNotIn(x,r['text']);self.assertNotIn(x,str(events))
  self.assertGreaterEqual(len(r['rejected_paragraphs']),len(bad),r)
  self.assertEqual(self.k.records(),prior);self.assertFalse(r['canonical'])
  match=[n for n in r['settlement_notices'] if n['status']==status]
  self.assertEqual(len(match),1);self.assertEqual(match[0]['reward'],status=='returned')
  self.assertTrue(match[0]['ref'].startswith('E'));self.assertTrue(after<match[0]['revision']<=through)
  return r
 def test_pending_accepted_and_return_are_three_separate_actual_events(self):
  self.build(accept=True,returns=True);offer=self.invite();pending=self.k.revision()
  self.assertEqual(view(self.k,'a')['inventory']['guide']['amount'],3)
  self.assertEqual(self.w.view(self.target)['domain_received_assets'],{})
  pending_story=self.render_status(self.base,pending,'pending','林试提出赠礼，示例手册 ×2 暂锁，等待对方决定。',[
   '对方已经收下了示例手册 ×2。','系统自动返还十倍奖励。','对方心生感激。','林试撤回了赠礼。'])
  with self.assertRaises(Exception):apply(self.k,'a','too-early-return',self.k.revision(),'returngift',{'seq':pending,'id':offer['offer']})
  accepted=self.settle(offer,'accepted')
  self.assertEqual(self.w.view(self.target)['domain_received_assets']['guide']['amount'],2)
  self.assertEqual(view(self.k,'a')['inventory']['gem']['amount'],0)
  accepted_story=self.render_status(pending,accepted,'accepted','对方已自主接受赠礼，示例手册 ×2 实际转交。',[
   '对方收下了三本示例手册。','我收下了示例手册 ×2。','系统自动返还十倍奖励。','对方因此心生感激。','对方成为亲传弟子。'])
  apply(self.k,'a','actual-return',self.k.revision(),'returngift',{'seq':accepted,'id':offer['offer']})
  final=self.k.revision();self.assertEqual(view(self.k,'a')['inventory']['gem']['amount'],1)
  returned_story=self.render_status(accepted,final,'returned','已经单独结算赠礼返还，示例晶石从0变为1。',[
    '系统自动返还示例晶石。','返还了五份示例晶石。','对方因此成为亲传弟子。'])
  # Re-reading/replaying the exact chapter retains stable event IDs and no
  # additional charge or world change; no old pending notice in next span.
  refs=[pending_story['settlement_notices'][0]['ref'],accepted_story['settlement_notices'][0]['ref'],returned_story['settlement_notices'][0]['ref']]
  self.assertEqual(len(set(refs)),3)
  again=render_episode(self.reader,self.k,'giftworld','reader','a',after=accepted,through=final,provider=None,settings=self.st)
  self.assertEqual(again['provider_calls'],0);self.assertEqual(again['settlement_notices'],returned_story['settlement_notices'])
  content=export_world(self.path.parent,backend.ID)['content'];imported=import_world(self.path.parent,content)
  k2=FastKernel(self.path.parent/(imported['id']+'.sqlite'));self.addCleanup(k2.db.close)
  rr=render_episode(self.reader,k2,'reopened','reader','a',after=accepted,through=final,provider=None,settings=self.st)
  self.assertEqual(rr['settlement_notices'],returned_story['settlement_notices']);self.assertEqual(rr['source_hash'],again['source_hash'])
  self.assertEqual(k2.verify(),self.k.verify())
 def test_independent_rejection_restores_stock_without_reward(self):
  self.build(accept=False);offer=self.invite();pending=self.k.revision();end=self.settle(offer,'rejected')
  self.assertEqual(view(self.k,'a')['inventory']['guide']['amount'],5)
  self.assertEqual(self.w.view(self.target)['domain_received_assets'],{})
  rejected=self.render_status(pending,end,'rejected','对方已自主拒绝赠礼，锁定库存已恢复：示例手册 ×2。',[
   '对方收下了示例手册 ×2。','我已自主拒绝赠礼。','系统返还了奖励。','对方因此心生感激。'])
  self.assertEqual([n['status'] for n in rejected['settlement_notices']],['rejected'])
 def test_cancel_is_not_acceptance_and_nonparticipants_receive_no_facts(self):
  self.build();offer=self.invite();pending=self.k.revision()
  execute(self.k,'a','cancel-test-1',self.k.revision(),'cancel',offer=offer['offer']);end=self.k.revision()
  self.assertEqual(view(self.k,'a')['inventory']['guide']['amount'],5)
  self.assertEqual(self.w.view(self.target)['domain_received_assets'],{})
  self.render_status(pending,end,'cancelled','我已取消待回应赠礼，物品恢复：示例手册 ×2。',[
   '对方收下了示例手册 ×2。','对方已自主拒绝赠礼。','系统返还了奖励。'])
  for mode,actor in [('actor',self.other),('god',None)]:
   f=self.k.collect(mode,actor,after=self.base,through=end)['facts']
   self.assertFalse(any(x['kind'] in ('domain_gift','domain_gift_response') for x in f))
  other=self.reader.render(self.k,'giftworld','reader',self.other,after=self.base,through=end,settings=self.st)
  self.assertNotIn('示例手册',other['text'])
  recipient=self.reader.render(self.k,'giftworld','reader',self.target,after=self.base,through=end,settings=self.st)
  self.assertIn('赠礼邀请',recipient['text']);self.assertIn('取消',recipient['text']);self.assertNotIn('库存余额',recipient['text'])

 def test_recipient_projection_does_not_use_sender_receipt(self):
  self.build(accept=True);offer=self.invite();pending=self.k.revision()
  end=self.settle(offer,'accepted');actual=self.k.collect('actor',self.target,after=pending,through=end)['facts']
  f=next(x for x in actual if x['kind']=='domain_gift_response')
  self.assertIn('我已自主接受并实际取得赠礼',f['sentence'])
  from ane_engine.settlement_facts import augment_settlement_facts
  own=augment_settlement_facts(self.k.records(),actual,self.target,pending,end)
  g=next(x for x in own if x['kind']=='domain_gift_response')
  self.assertEqual(g['settlement']['side'],'recipient')
  self.assertEqual(g['settlement']['quantity'],2)
  # A compositional reader cannot reinterpret the sender projection as
  # the recipient if two otherwise equal labels/quantities share a batch.
  from ane_engine.settlement_facts import _same_status_text
  self.assertFalse(_same_status_text(f['sentence'],dict(g['settlement'],side='sender')))
  from ane_engine.presentation import _settlement_claim
  one={'phase':'current','text':f['sentence'],'kind':'domain_gift_response','settlement':g['settlement']}
  two={'phase':'current','text':'对方已自主接受赠礼，锁定物品实际转交：另一册 ×1。','kind':'domain_gift_response','settlement':dict(g['settlement'],side='sender',label='另一册',quantity=1)}
  self.assertFalse(_settlement_claim('我收下了两本示例手册。',[one,two]))
  self.assertTrue(_settlement_claim('我收下了一本另一册。',[one,two]))

if __name__=='__main__':unittest.main()
