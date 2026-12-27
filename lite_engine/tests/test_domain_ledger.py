"""Synthetic, actual M9 evidence and private domain transaction/unknowns tests.
No user imported source or paid model.
"""
import unittest,copy,tempfile
from pathlib import Path
from performance import FastKernel
from engine.acwk import Kernel
from engine.genesis import build
from engine import civilization
from domain_ledger import attach_root,initialize,view,apply,replay,DomainError

def attr(label,t,v,scope='private'):return {'label':label,'type':t,'value':v,'scope':scope}
def amount(label,n):return {'label':label,'amount':n}
def rule(id,tr,effects,conditions=(),once=False):
    return {'id':id,'title':id,'source':'synthetic confirmed rule','trigger':tr,'conditions':list(conditions),'effects':effects,'once':once}
def effect(target,key,n,cap=None):return dict(target=target,key=key,amount=n,cap=cap)
def seed():
    return {'schema':'TW-domain-1','owner':'a','attributes':{'skill':attr('能力','integer',30),'unknown':attr('未知能力','number',None)},
      'balances':{'contribution':amount('贡献',730),'unknown':amount('未记录',None)},
      'inventory':{'manual':amount('手册',2),'secret_count':amount('数量不明',None)},
      'entities':{'b':{'label':'测试人物','kind':'character','attributes':{'secret':attr('私密','text','NPC_PRIVATE'), 'public':attr('公开身份','text','学员','public')}}},
      'rules':[rule('reward',{'kind':'claim'},[effect('balances','contribution',15)],once=True),
               rule('join',{'kind':'accepted_action','action':'civ_join','group':'club'},[effect('balances','contribution',20)]),
               rule('gift',{'kind':'accepted_action','action':'give','item':'book','target':'b'},[effect('inventory','manual',1)]),
               rule('feedback',{'kind':'practice_result','topic':'herbal_knowledge','group':'club'},[effect('attributes','skill',5,100)]),
               rule('unknown_spend',{'kind':'claim'},[effect('balances','unknown',-1)],once=True)]}
def create(k,legacy=False,world_only=False):
    m=build('独立合成世界',genre='cultivation');sc=m['scenario'];c=sc['civilization'];w=sc['world_state']
    w['positions']['b']=w['positions']['a']
    c['progression']={'version':'TW-practice-1','courses':{'herbal_knowledge':{'label':'药草基础','places':[w['positions']['a']],'input':{'herbs':1},'minimum':150,'minutes':60,'gain':110,'stages':[400,650,850,1000]}}}
    c['groups']={'club':{'type':'religious','place':w['positions']['a'],'founder':'a','members':{'a':'founder'},'vault':{}}}
    if world_only:
        w['items']['book']={'owner':'a','holder':'a'}
        sc.pop('civilization')
    class Port:
        def __init__(self,k):self.k=k;self.db=k.db;self.records=k.records
        def append(self,root):
            if not legacy:
                root['textworld_genesis']={'portable_world':{'schema':'synthetic'}}
                attach_root(root,seed())
            self.k.append(root)
    Kernel.init(Port(k),**sc)
def rev(k):return k.revision()
def batch(k,actor,action):
    return k.step(None,autonomous=True,force_actor=actor,
        batch_decide=lambda packets:[{'action':action if p['actor']==actor else {'kind':'wait'},'beliefs':[]} for p in packets])
class DomainTests(unittest.TestCase):
    def build(self,legacy=False,world_only=False):
        td=tempfile.TemporaryDirectory();self.addCleanup(td.cleanup);path=Path(td.name)/'domain.db';k=FastKernel(path);self.addCleanup(k.db.close);create(k,legacy,world_only);return k,path
    def test_exact_unknown_no_double_claim_and_private_projection(self):
        k,_=self.build();v=view(k,'a');self.assertEqual(v['balances']['contribution']['amount'],730);self.assertIsNone(v['balances']['unknown']['amount'])
        self.assertNotIn('NPC_PRIVATE',str(v));self.assertIn('学员',str(v))
        with self.assertRaises(DomainError):view(k,'b')
        r=apply(k,'a','r1',rev(k),'reward');self.assertEqual(r['changes'][0]['after'],745)
        self.assertEqual(apply(k,'a','r1',1,'reward'),r)
        self.assertEqual(rev(k),2)
        with self.assertRaises(DomainError):apply(k,'a','r2',rev(k),'reward')
        with self.assertRaises(DomainError):apply(k,'a','u',rev(k),'unknown_spend')
        self.assertIsNone(view(k,'a')['balances']['unknown']['amount'])
        self.assertEqual(k.verify()['domain']['balances']['contribution']['amount'],745)
        f=k.collect('actor','a',after=1)['facts'];self.assertEqual(len(f),1);self.assertEqual(f[0]['kind'],'domain_receipt');self.assertIn('730 → 745',f[0]['sentence'])
        self.assertEqual(k.collect('actor','b',after=1)['facts'],[])
    def test_independent_recruit_evidence_receipt_and_no_replays(self):
        k,path=self.build();r=batch(k,'b',{'kind':'civ_join','group':'club'})
        own=next(x for x in r if x['actor']=='b');self.assertEqual(own['status'],'accepted')
        evidence={'seq':rev(k),'id':own['id']}
        before=rev(k);out=apply(k,'a','join1',before,'join',evidence)
        self.assertEqual(out['changes'][0]['after'],750)
        self.assertTrue(civilization.conservation(k.verify()['civilization'])['ok'])
        with self.assertRaises(DomainError):apply(k,'a','join2',rev(k),'join',evidence)
        with self.assertRaises(DomainError):apply(k,'a','invent',rev(k),'join',{'seq':before,'id':'madeup'})
        batch(k,'b',{'kind':'civ_leave','group':'club'})
        r=batch(k,'b',{'kind':'civ_join','group':'club'})
        again=next(x for x in r if x['actor']=='b')
        with self.assertRaises(DomainError):apply(k,'a','join3',rev(k),'join',{'seq':rev(k),'id':again['id']})
        self.assertEqual(view(k,'a')['balances']['contribution']['amount'],750)
        other=FastKernel(path);self.addCleanup(other.db.close);self.assertEqual(other.verify()['domain'],k.verify()['domain'])
        self.assertEqual(replay(k.records()),k.verify()['domain'])
    def test_actual_gift_no_speech_or_fake_item(self):
        k,_=self.build(world_only=True)
        r=batch(k,'a',{'kind':'give','item':'book','target':'b'})
        own=next(x for x in r if x['actor']=='a');self.assertEqual(own['status'],'accepted')
        receipt=apply(k,'a','gift1',rev(k),'gift',{'seq':rev(k),'id':own['id']})
        self.assertEqual(receipt['changes'][0]['after'],3)
        self.assertEqual(k.verify()['world']['items']['book']['owner'],'b')
    def test_feedback_requires_actual_member_timed_growth(self):
        k,_=self.build()
        # Independent NPC joins the real group, starts and settles a genuine
        # practice session; owner attribute is not modified until explicit
        # confirmed literal feedback rule claim.
        batch(k,'b',{'kind':'civ_join','group':'club'})
        r=batch(k,'b',{'kind':'civ_practice','topic':'herbal_knowledge'})
        self.assertEqual(next(x for x in r if x['actor']=='b')['status'],'accepted')
        for _ in range(4):
            batch(k,'b',{'kind':'wait'})
            events=[e for e in k.verify()['civilization']['events'] if e.get('kind')=='practice_result' and e.get('actor')=='b']
            if events:break
        self.assertTrue(events)
        ev=events[-1];self.assertGreater(ev['after'],ev['before'])
        self.assertEqual(view(k,'a')['attributes']['skill']['value'],30)
        r=apply(k,'a','feedback1',rev(k),'feedback',{'seq':rev(k),'id':ev['seq']})
        self.assertEqual(r['changes'][0]['after'],35)
        self.assertEqual(k.verify()['domain']['attributes']['skill']['value'],35)
        with self.assertRaises(DomainError):apply(k,'a','feedback2',rev(k),'feedback',{'seq':rev(k)-1,'id':ev['seq']})
    def test_legacy_and_tampered_domain_reject(self):
        k,_=self.build(legacy=True);self.assertIsNone(view(k,'a'));self.assertNotIn('domain',k.verify())
        k,_=self.build();apply(k,'a','reward1',rev(k),'reward');rows=k.records()
        modified=copy.deepcopy(rows);modified[-1]['receipt']['changes'][0]['after']=999
        with self.assertRaises(DomainError):replay(modified)
        # A malicious valid M9 chain containing a falsified extension still
        # fails deterministic domain replay, not merely byte hash validation.
        with k.db:
            k.append({**rows[-1],'command':{**rows[-1]['command'],'request_id':'reward2'},'time':0})
        with self.assertRaises(DomainError):k.verify()
    def test_unknown_seed_and_nonliteral_fields_reject(self):
        s=seed();s['rules'][0]['effects'][0]['amount']='eval(1+1)'
        with self.assertRaises(DomainError):initialize(s)
        s=seed();s['rules'][0]['once']=False
        with self.assertRaises(DomainError):initialize(s)
if __name__=='__main__':unittest.main()
