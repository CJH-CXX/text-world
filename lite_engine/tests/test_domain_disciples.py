"""Synthetic V5 real consent, NPC behavior, funding & strict native/portable replay."""
import copy,json,sys,tempfile,unittest,os
from pathlib import Path
BASE=Path(__file__).resolve().parents[2];sys.path.insert(0,os.environ.get('TW_TEST_PACKAGE_ROOT',str(BASE/'mobile_integration/assets')))
from portable_engine import portable
from performance import FastWorld,FastKernel
from domain_ledger import apply,apply_actor_training,DomainError,view
from domain_disciples import execute
from world_backup import export_world,import_world,_seal,_verify_envelope,_replay,BackupError
from portable_runtime import export_portable,preview,confirm
from mobile import handle
from engine import civilization
ID='d'*32
class Agent:
    def __init__(self,target,accept):
        self.target=target;self.accept=accept;self.packets=[];self.join=True;self.leave=False
    def __call__(self,instruction,p,limit):
        self.packets.append(copy.deepcopy(p));a={'kind':'wait'}
        if p['actor']==self.target:
            groups=p.get('civilization',{}).get('groups',{})
            group=groups.get('school',{})
            if p.get('disciple_inbox'):a={'kind':'domain_disciple_response','offer':p['disciple_inbox'][0]['id'],'accept':self.accept}
            elif self.leave and self.target in group.get('members',{}):a={'kind':'civ_leave','group':'school'}
            elif self.join and group and self.target not in group.get('members',{}):a={'kind':'civ_join','group':'school'}
        return {'action':a,'beliefs':[]},{}
class DiscipleTests(unittest.TestCase):
    def world(self,accept=True,qualification=12,training=True):
        td=tempfile.TemporaryDirectory();self.addCleanup(td.cleanup);root=Path(td.name);path=root/(ID+'.sqlite')
        raw=json.loads((BASE/'portable_engine/examples/synthetic_domain_config_world.json').read_text())
        raw['player'].update(level_count=qualification,power=100,power_unit='合成培养单位')
        raw['characters'][0].update(power=20,power_unit='合成培养单位')
        initial=portable.normalize(portable.parse(json.dumps(raw,ensure_ascii=False)))
        target=initial['characters'][0]['id'];self.target=target;self.other=initial['characters'][1]['id']
        effects=[{'target':'balances','key':'contribution','amount':2,'cap':None},{'target':'reserves','key':'balances:contribution','amount':-2,'cap':None}]
        rules=[{'id':'recruit','title':'实际收徒奖励','source':'合成确认','once':True,'trigger':{'kind':'disciple_accepted','target':target,'group':'school'},'conditions':[],'effects':effects}]
        if training:
            rules.extend([{'id':'train','title':'独立定时修习','source':'合成确认','once':False,'trigger':{'kind':'training','actor':target,'attribute':'power','unit_attribute':'power_unit','unit':'合成培养单位','minutes':30,'gain':7,'cap':80},'conditions':[],'effects':[]},
            {'id':'feedback','title':'实际亲传修习反馈','source':'合成确认','once':False,'trigger':{'kind':'cultivation_feedback','actor':target,'training_rule':'train','owner_attribute':'power','owner_unit_attribute':'power_unit','unit':'合成培养单位','direct_attribute':'registered_disciple','group':'school','multiplier':10,'cap':150},'conditions':[],'effects':[]}])
        raw['domain_config']={'schema':'TW-domain-5','rules':rules,'reserves':{'balances:contribution':{'label':'真实有限储备','amount':2}},'m9_reserves':{},'gift_policy':{'max_pending':4,'max_quantity':10},
          'discipleship_policy':{'group':'school','max_pending':3,'max_disciples':4,'qualification':{'kind':'domain_attribute','key':'level_count','minimum':5}}}
        p=portable.normalize(portable.parse(json.dumps(raw,ensure_ascii=False)));agent=Agent(target,accept);w=FastWorld(path,mode='multi',model_client=agent,offline=False);self.addCleanup(w.close)
        portable.initialize(w,portable.compile(p),confirmed=True)
        return w,root,agent
    def join(self,w):
        # Owner forms, NPC independently chooses membership later using only
        # its locally visible group. No fabricated initial group membership.
        w.step('a',{'kind':'civ_form','group':'school','group_type':'religious'})
        rev=w.kernel.revision()
        with self.assertRaises(DomainError):execute(w.kernel,'a','premature',rev,'invite',target=self.target)
        w.kernel.schedule(w.view('a')['time'],self.target,'附近有一个刚成立的组织；由你自行判断。')
        w.step('a',{'kind':'wait'})
        self.assertIn(self.target,w.kernel.verify()['civilization']['groups']['school']['members'])
    def invite(self,w,rid='invite'):
        return execute(w.kernel,'a',rid,w.kernel.revision(),'invite',target=self.target)
    def respond(self,w,offer,want):
        for _ in range(5):
            w.step('a',{'kind':'wait'})
            if w.kernel.state()['domain']['disciple_offers'][offer]['status']==want:break
        self.assertEqual(w.kernel.state()['domain']['disciple_offers'][offer]['status'],want)
    def test_actual_independent_consent_funded_reward_and_roundtrips(self):
        w,root,f=self.world();self.join(w);r=self.invite(w);self.assertFalse(view(w.kernel,'a')['disciple_bindings'])
        self.assertTrue(w.view(self.target)['disciple_inbox']);self.assertFalse(w.view(self.other)['disciple_inbox']);self.assertFalse(w.view('a')['disciple_inbox'])
        with self.assertRaises(DomainError):apply(w.kernel,'a','not-yet',w.kernel.revision(),'recruit',{'seq':r['revision'],'id':r['offer']})
        with self.assertRaises(ValueError):w.step('a',{'kind':'domain_disciple_response','offer':r['offer'],'accept':True})
        self.respond(w,r['offer'],'accepted');s=w.kernel.verify();b=s['domain']['disciple_bindings'][self.target]
        self.assertEqual(b['status'],'active');self.assertEqual(b['master'],'a');self.assertEqual(s['civilization']['groups']['school']['members'][self.target],'member')
        self.assertEqual(b['accepted_revision'],w.kernel.revision());self.assertTrue(any(p.get('disciple_inbox') for p in f.packets));self.assertEqual(view(w.kernel,'a')['balances']['contribution']['amount'],10)
        for actor in ('a',self.target):
            facts=w.kernel.collect('actor',actor,after=1)['facts'];self.assertTrue(any(x['kind']=='domain_disciple' for x in facts));self.assertTrue(any(x['kind']=='domain_disciple_response' for x in facts))
        self.assertFalse(any(x['kind'].startswith('domain_disciple') for x in w.kernel.collect('actor',self.other,after=1)['facts']))
        with self.assertRaises(DomainError):self.invite(w,'duplicate')
        ev={'seq':b['accepted_revision'],'id':b['offer']};reward=apply(w.kernel,'a','reward',w.kernel.revision(),'recruit',ev)
        self.assertEqual(view(w.kernel,'a')['balances']['contribution']['amount'],12)
        with self.assertRaises(DomainError):apply(w.kernel,'a','repeat',w.kernel.revision(),'recruit',ev)
        self.assertEqual(execute(w.kernel,'a','invite',1,'invite',target=self.target),r)
        self.assertTrue(civilization.conservation(w.kernel.verify()['civilization'])['ok'])
        content=export_world(root,ID)['content'];n=import_world(root,content);k=FastKernel(root/(n['id']+'.sqlite'));self.addCleanup(k.db.close)
        self.assertEqual(k.verify(),w.kernel.verify());self.assertEqual(k.records(),w.kernel.records())
        # Lossless portable capsule is actual event replay, not re-initialization.
        result=export_portable(w);self.assertTrue(result['portable_replay'])
        inspected=preview(root,result['content'],kind='external_json');self.assertTrue(inspected.get('token'))
        new=confirm(root,inspected['token'],confirmed=True,mode='multi',source_digest=inspected['source_digest'])
        kk=FastKernel(root/(new['id']+'.sqlite'));self.addCleanup(kk.db.close);self.assertEqual(kk.verify(),w.kernel.verify())
    def test_reject_cancel_and_qualification_no_implied_relation(self):
        w,_,f=self.world(accept=False);self.join(w);r=self.invite(w)
        self.respond(w,r['offer'],'rejected')
        self.assertFalse(view(w.kernel,'a')['disciple_bindings'])
        with self.assertRaises(DomainError):self.invite(w,'immediate-pressure')
        w,_,f=self.world();self.join(w);r=self.invite(w)
        execute(w.kernel,'a','cancel',w.kernel.revision(),'cancel',offer=r['offer'])
        self.assertFalse(w.view(self.target)['disciple_inbox']);self.assertFalse(view(w.kernel,'a')['disciple_bindings'])
        w,_,_=self.world(qualification=3);self.join(w)
        with self.assertRaises(DomainError):self.invite(w)
    def test_training_feedback_requires_prior_acceptance_and_current_membership(self):
        w,_,f=self.world();self.join(w)
        st=apply_actor_training(w.kernel,self.target,'before-start',w.kernel.revision(),'train')
        w.step('a',{'kind':'wait'})
        end=apply_actor_training(w.kernel,self.target,'before-end',w.kernel.revision(),'train',{'seq':st['revision'],'id':'before-start'})
        r=self.invite(w);self.respond(w,r['offer'],'accepted')
        with self.assertRaises(DomainError):apply(w.kernel,'a','retroactive',w.kernel.revision(),'feedback',{'seq':end['revision'],'id':'before-end'})
        st=apply_actor_training(w.kernel,self.target,'after-start',w.kernel.revision(),'train')
        w.step('a',{'kind':'wait'})
        end=apply_actor_training(w.kernel,self.target,'after-end',w.kernel.revision(),'train',{'seq':st['revision'],'id':'after-start'})
        self.assertEqual(end['training']['growth'],7)
        rec=apply(w.kernel,'a','real-feedback',w.kernel.revision(),'feedback',{'seq':end['revision'],'id':'after-end'})
        self.assertEqual(rec['feedback']['credited'],50);self.assertEqual(view(w.kernel,'a')['attributes']['power']['value'],150)
        f.leave=True;f.join=False;w.kernel.schedule(w.view('a')['time'],self.target,'你仍可独立离开组织。');w.step('a',{'kind':'wait'})
        self.assertEqual(w.kernel.verify()['domain']['disciple_bindings'][self.target]['status'],'ended')
        with self.assertRaises(DomainError):self.invite(w,'rebind')
    def test_mobile_explicit_invite_cancel_not_accept_and_no_network(self):
        w,root,_=self.world();self.join(w);rev=w.kernel.revision()
        req={'op':'domain_disciple','root':str(root),'id':ID,'revision':rev,'request':'mobile1','operation':'invite','target':self.target,'online':True,'key':'not-a-real-key'}
        self.assertEqual(view(w.kernel,'a')['eligible_disciple_targets'],[self.target])
        with self.assertRaises(ValueError):handle(req)
        with self.assertRaises(ValueError):handle({**req,'confirmed':True,'operation':'accept'})
        response=handle({**req,'confirmed':True})
        self.assertEqual(response['disciple_receipt']['status'],'pending')
        self.assertFalse(response['domain']['disciple_bindings'])
        self.assertFalse(response['domain']['eligible_disciple_targets'])
        self.assertEqual(w.kernel.verify()['domain']['disciple_offers'][response['disciple_receipt']['offer']]['status'],'pending')
        r=handle({**req,'confirmed':True,'operation':'cancel','request':'mobile-cancel','offer':response['disciple_receipt']['offer'],'revision':w.kernel.revision()})
        self.assertEqual(r['disciple_receipt']['status'],'cancelled');self.assertFalse(r['domain']['disciple_bindings'])
    def test_forged_acceptance_resealed_replay_fails(self):
        w,root,_=self.world();self.join(w);r=self.invite(w);self.respond(w,r['offer'],'accepted')
        rows=copy.deepcopy(w.kernel.records());e=next(x for x in rows if x.get('domain_disciple_receipts'))
        e['domain_disciple_receipts'][0]['target']=self.other
        obj=_seal(rows,w.mode);_verify_envelope(obj)
        with self.assertRaises(BackupError):_replay(root/'forged.sqlite',obj)
if __name__=='__main__':unittest.main()
