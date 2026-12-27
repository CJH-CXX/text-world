"""Actual verified historical organization mapping and subsequent choices.
Uses only independent synthetic worlds and a local synthetic SSE transport.
"""
import io,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
BASE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(BASE/'lite_engine/tests'))
import test_org_migration_v034 as backend
from domain_ledger import apply,view,DomainError
from domain_disciples import execute as invite
from rule_config import preview_rule,commit_rule
from performance import FastKernel
from world_backup import export_world,import_world
from portable_runtime import export_portable,preview as portable_preview,confirm as portable_confirm
from lite import DeepSeek
from ane_engine import Studio,Settings
from ane_engine.longform import render_episode
from ane_engine.literary import render_literary
from ane_engine.archive_org import owner_archive_snapshots,include_archive_registration

def chunk(t=None,finish=None):
 return ('data: '+json.dumps({'choices':[{'index':0,'delta':{'content':t} if t is not None else {},'finish_reason':finish}]},ensure_ascii=False,separators=(',',':'))+'\r\n\r\n').encode()
class Split(io.BytesIO):
 def read1(self,n):return self.read(min(n,7))

class ArchiveOrganizationNarrative(unittest.TestCase):
 def setUp(self):
  tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.s=Studio(Path(tmp.name)/'reader.sqlite');self.addCleanup(self.s.close)
  self.st=Settings(perspective='第三人称限知',psychology='关闭')
 def build(self,reward=True):
  f=backend.OrganizationMigration();w,root,agent=f.setup(reward=reward);self.addCleanup(f.doCleanups)
  self.fixture=f;self.w=w;self.k=w.kernel;self.root=root;self.agent=agent;self.target=f.target;self.other=f.other;self.g=f.group
  self.base=self.k.revision();self.old=self.k.verify();self.r=f.migrate(w);self.rev=self.k.revision()
 def forbidden(self,*a,**k):self.fail('Historical organization administrative registration is not a literary model request')
 def administrative(self,k,world='w'):
  return render_episode(self.s,k,world,'reader','a',after=self.base,through=self.rev,settings=self.st,provider=self.forbidden,force=True)
 def test_actual_migration_admin_no_api_no_new_members_or_rewards_and_roundtrip(self):
  self.build();state=self.k.verify();old=self.k.records()
  r=self.administrative(self.k)
  self.assertEqual(r['provider_calls'],0,r);self.assertEqual(r['renderer'],'verified_organization_registration_notice')
  self.assertIn('登记时运行名册有2位具名成员',r['text']);self.assertIn('原档声明总人数500',r['text'])
  self.assertIn('原档金库未知',r['text']);self.assertIn('不代表金库为零',r['text'])
  self.assertIn('不是今日新创宗',r['text']);self.assertIn('原有组织档案映射',r['text'])
  self.assertEqual(len(r['settlement_notices']),1);n=r['settlement_notices'][0]
  self.assertEqual(n['kind'],'organization_migration');self.assertEqual(n['status'],'registered');self.assertFalse(n['reward'])
  self.assertEqual(n['declared_member_count'],500);self.assertEqual(n['operational_member_count'],2);self.assertEqual(n['ref'],f'E{self.rev}.1')
  # Names/role claims/source paths not needed for this administrative count.
  self.assertNotIn('selected_members',str(r));self.assertNotIn('excluded_members',str(r));self.assertNotIn(self.target,str(r))
  self.assertEqual(self.k.verify()['domain'],self.old['domain']);self.assertEqual(self.k.verify()['actors'],self.old['actors'])
  self.assertEqual(self.k.verify()['social'],self.old['social']);self.assertEqual(self.k.records(),old)
  with self.assertRaises(DomainError):apply(self.k,'a','fake-new-join',self.k.revision(),'new_join',{'seq':self.rev,'id':self.target})
  base=self.s.render(self.k,'w','reader','a',after=self.base,through=self.rev,settings=self.st,provider=self.forbidden)
  self.assertIn('原档声明总人数500',base['text'])
  explicit=render_literary(self.s,self.k,'w','reader','a',after=self.base,through=self.rev,settings=self.st,provider=self.forbidden)
  self.assertEqual(explicit['provider_calls'],0);self.assertEqual(explicit['literary_reason'],'administrative_org_migration_only')
  for viewer in (self.target,self.other,None):
   mode='god' if viewer is None else 'actor'
   facts=self.k.collect(mode,viewer,after=self.base,through=self.rev)['facts']
   clean=include_archive_registration(old,facts,viewer,self.base,self.rev)
   self.assertFalse(any(f['kind']=='civ_org_migration' for f in clean));self.assertEqual(owner_archive_snapshots(state,viewer),[])
  native=export_world(self.root,backend.ID)['content'];n=import_world(self.root,native)
  k=FastKernel(self.root/(n['id']+'.sqlite'));self.addCleanup(k.db.close)
  ex=export_portable(self.w);p=portable_preview(self.root,ex['content'],kind='external_json')
  n=portable_confirm(self.root,p['token'],confirmed=True,mode='multi',source_digest=p['source_digest'])
  kk=FastKernel(self.root/(n['id']+'.sqlite'));self.addCleanup(kk.db.close)
  for replay in (k,kk):
   again=self.administrative(replay,'replay')
   self.assertEqual(again['settlement_notices'],r['settlement_notices']);self.assertEqual(again['source_hash'],r['source_hash'])
   self.assertEqual(replay.verify(),state)
 def speak(self,text):
  self.w.step('a',{'kind':'say','targets':[self.target],'text':text})
 def story(self,after,through,count,good,bad=(),receipt=None):
  calls=[];events=[];old=self.k.records();state=self.k.verify()
  def wire(req,timeout):
   q=json.loads(req.data);p=json.loads(q['messages'][1]['content']);calls.append(p)
   self.assertTrue(q['stream']);self.assertIn('organization_archive_scope',p)
   frame=next(f for f in p['facts'] if f['kind']=='archive_org_snapshot')
   a=frame['archive_org'];self.assertEqual(a['name'],'晨雾书院');self.assertEqual(a['operational_member_count'],count);self.assertEqual(a['declared_member_count'],500)
   self.assertEqual(a['treasury_status'],'unknown_archive_no_native_assets_transferred')
   for x in ('selected_members','excluded_members','archive_roles','candidate_sha256','source_path','registered_members'):
    self.assertNotIn(x,str(p))
   rows=[]
   # Show actual original speech/results and separate read-only organization
   # context, not a newly executed event. One spoiled paragraph must never
   # remove its honest siblings.
   rows.append({'refs':[frame['id']],'text':good})
   for t in bad:rows.append({'refs':[frame['id']],'text':t})
   for f in p['facts']:
    if f['phase']!='current':continue
    txt=f['text']+('{{Q:'+f['id']+'}}' if 'quote' in f else '')
    rows.append({'refs':[f['id']],'text':txt})
   raw=json.dumps({'paragraphs':rows},ensure_ascii=False)
   return Split(b''.join(chunk(raw[i:i+23]) for i in range(0,len(raw),23))+chunk(finish='stop')+b'data: [DONE]\n\n')
  with patch('lite.open_model',side_effect=wire):
   r=render_episode(self.s,self.k,'w','reader','a',after=after,through=through,provider=DeepSeek('SYNTHETIC_V034_NOT_REAL',timeout=2),settings=self.st,on_stream=events.append)
  self.assertEqual(len(calls),1,r);self.assertEqual(r['provider_calls'],1)
  self.assertIn(good,r['text']);self.assertEqual(r['factual_patch_count'],0,r)
  for t in bad:self.assertNotIn(t,r['text']);self.assertNotIn(t,str(events))
  self.assertEqual(len(r['rejected_paragraphs']),len(bad),r)
  self.assertEqual(r['literary_status'],'partial' if bad else 'editorial',r)
  self.assertEqual(self.k.records(),old);self.assertEqual(self.k.verify(),state)
  if receipt:
   self.assertTrue(any(n['kind']=='disciple' and n['status']==receipt and not n['reward'] for n in r['settlement_notices']),r)
  self.assertFalse(any(n['kind']=='organization_migration' for n in r['settlement_notices']),'old registration must not repeat in new chapter')
  print('V034 actual roster',count,'declared 500','receipt',receipt,'rejected',len(bad),'provider_calls',r['provider_calls'])
  return r
 def test_actual_followup_sse_no_administrative_fabricated_creation_or_counts(self):
  self.build();self.speak('今天只整理已有书册。');after=self.k.revision()
  r=self.story(self.rev,after,2,'晨雾书院目前有2位具名成员。原档声明总人数500，不是当前运行名册。',[
   '晨雾书院今天成立。','晨雾书院目前有500名具名成员。','晨雾书院现在坐拥五百弟子。','晨雾书院当前有2名亲传弟子。','晨雾书院金库余额为零。','晨雾书院金库没有任何资产。','原档声明500名未具名弟子。','原档登记奖励到账。','周样自动效忠宗门。','周样成为亲传弟子。','晨雾书院新招收500名弟子。'])
  self.assertIn('今天只整理已有书册。',r['text'])
 def test_after_migration_real_v5_consent_then_autonomous_leaving(self):
  self.build(False)
  self.assertFalse(self.k.verify()['domain'].get('disciple_bindings'))
  draft={'kind':'discipleship_policy','operation':'enable_discipleship','author_note':'原创合成授权','fields':{'group':self.g,'max_pending':3,'max_disciples':4,'qualification':{'kind':'domain_attribute','key':'level_count','minimum':5},'gift_policy':{'max_pending':4,'max_quantity':10}}}
  p=preview_rule(self.k,'a',self.rev,draft);self.assertTrue(p['can_commit'],p)
  commit_rule(self.k,'a','enable',self.rev,draft,p['candidate'],confirmed=True);config=self.k.revision()
  self.assertFalse(self.k.verify()['domain']['disciple_bindings'])
  r=invite(self.k,'a','new-invite',config,'invite',target=self.target);pending=self.k.revision()
  self.assertFalse(self.k.verify()['domain']['disciple_bindings'])
  for _ in range(5):
   self.w.step('a',{'kind':'wait'})
   if self.target in self.k.verify()['domain']['disciple_bindings']:break
  accepted=self.k.revision();self.assertEqual(self.k.verify()['domain']['disciple_bindings'][self.target]['status'],'active')
  self.story(pending,accepted,2,'晨雾书院当前有2位具名成员。原档声明总人数500。',[
   '晨雾书院新成立。','旧档登记后500人新入宗。','原档奖励到账。'],receipt='accepted')
  self.agent.leave=True;self.k.schedule(self.w.view('a')['time'],self.target,'由你独立决定是否离开组织。');self.w.step('a',{'kind':'wait'});end=self.k.revision()
  self.assertEqual(self.k.verify()['domain']['disciple_bindings'][self.target]['status'],'ended')
  self.assertNotIn(self.target,self.k.verify()['civilization']['groups'][self.g]['members'])
  result=self.story(accepted,end,1,'晨雾书院目前有1位具名成员。原档声明总人数500。',[
   '晨雾书院当前仍有2位具名成员。','晨雾书院当前有500位成员。','周样重新成为亲传弟子。','金库现有0灵石。'],receipt='ended')
  self.assertIn('晨雾书院的登记中实际退出',result['text'])
if __name__=='__main__':unittest.main()
