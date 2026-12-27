"""Actual V1–4→V5 append-only migration tests, using only synthetic worlds."""
import copy,json,sys,tempfile,unittest,os
from pathlib import Path
from contextlib import closing
BASE=Path(__file__).resolve().parents[2]
sys.path[:0]=[os.environ['TW_TEST_PACKAGE_ROOT']] if 'TW_TEST_PACKAGE_ROOT' in os.environ else [str(BASE),str(BASE/'lite_engine'),str(BASE/'mobile_integration/assets')]
from domain_ledger import apply,view,DomainError
from domain_disciples import execute as disciple
from domain_gifts import execute as gift
from performance import FastWorld,FastKernel
from portable_engine import portable
from rule_config import inspect_sources,preview_rule,commit_rule
from world_backup import export_world,import_world,_seal,_verify_envelope,_replay,BackupError
from portable_runtime import export_portable,preview,confirm
from mobile import handle,WORLD_POOL
from engine import civilization

ID='a'*32
GIFT={'max_pending':4,'max_quantity':8}
POLICY={'group':'school','max_pending':2,'max_disciples':4,'qualification':{'kind':'domain_attribute','key':'level_count','minimum':5}}

class Agent:
    def __init__(self,target):
        self.target=target;self.accept=True;self.gift=True;self.packets=[]
    def __call__(self,_,p,limit):
        self.packets.append(copy.deepcopy(p));act={'kind':'wait'}
        if p['actor']==self.target:
            g=p.get('civilization',{}).get('groups',{}).get('school',{})
            if p.get('disciple_inbox'):act={'kind':'domain_disciple_response','offer':p['disciple_inbox'][0]['id'],'accept':self.accept}
            elif p.get('gift_inbox'):act={'kind':'domain_gift_response','offer':p['gift_inbox'][0]['id'],'accept':self.gift}
            elif g and self.target not in g.get('members',{}):act={'kind':'civ_join','group':'school'}
        return {'action':act,'beliefs':[]},{}

class Tests(unittest.TestCase):
    def world(self,v,*,level=12,legacy_rule=False):
        td=tempfile.TemporaryDirectory();self.addCleanup(td.cleanup);root=Path(td.name)
        raw=json.loads((BASE/'portable_engine/examples/synthetic_domain_config_world.json').read_text())
        raw['player']['level_count']=level
        raw['characters'][0]['master']='a' # source fact, NOT V5 acceptance
        raw['inventory']['items'][0]['quantity']=5
        raw['inventory']['items'][1]['quantity']=3
        initial=portable.normalize(portable.parse(json.dumps(raw,ensure_ascii=False)))
        target=initial['characters'][0]['id']
        if v==1:raw.pop('domain_config')
        else:
            cfg=raw['domain_config'];cfg['schema']='TW-domain-'+str(v)
            if v>=3:cfg['m9_reserves']={}
            if v>=4:cfg['gift_policy']=copy.deepcopy(GIFT)
            if legacy_rule:
                cfg['rules'].append({'id':'legacy_direct','title':'旧直接返还','source':'合成作者原有文字绑定','once':False,'trigger':{'kind':'direct_gift','item':'guide','target':target,'direct_attribute':'master'},'conditions':[],'effects':[{'target':'inventory','key':'gem','amount':1,'cap':None},{'target':'reserves','key':'inventory:gem','amount':-1,'cap':None}]})
        p=portable.normalize(portable.parse(json.dumps(raw,ensure_ascii=False)))
        agent=Agent(target);w=FastWorld(root/(ID+'.sqlite'),mode='multi',model_client=agent,offline=False);self.addCleanup(w.close)
        portable.initialize(w,portable.compile(p),confirmed=True)
        return w,root,agent,target,initial['characters'][1]['id']
    def join(self,w,target):
        w.step('a',{'kind':'civ_form','group':'school','group_type':'religious'})
        w.kernel.schedule(w.view('a')['time'],target,'当前组织自主选择是否加入。')
        w.step('a',{'kind':'wait'})
        self.assertIn(target,w.kernel.verify()['civilization']['groups']['school']['members'])
    def draft(self,v,**kw):
        p=copy.deepcopy(POLICY);p.update(kw)
        if v<4:p['gift_policy']=copy.deepcopy(GIFT)
        return {'kind':'discipleship_policy','operation':'enable_discipleship','author_note':'合成作者明确确认现有组织的真实收徒许可','fields':p}
    def inspect(self,w):return inspect_sources(w.kernel,'a',w.kernel.revision())
    def pv(self,w,d):return preview_rule(w.kernel,'a',w.kernel.revision(),d)
    def apply_conf(self,w,d,rid='configure'):
        r=self.pv(w,d);self.assertTrue(r['ready_for_confirmation'] and r['can_commit'],r)
        rec=commit_rule(w.kernel,'a',rid,w.kernel.revision(),d,r['candidate'],confirmed=True)
        return rec,r
    def block(self,w,d,code=None,field=None):
        old=w.kernel.records();r=self.pv(w,d)
        self.assertFalse(r['ready_for_confirmation'],r);self.assertFalse(r['can_commit']);self.assertFalse(r['committed']);self.assertIsNone(r['candidate'])
        if code:self.assertIn(code,[x['code'] for x in r['errors']],r)
        if field:self.assertIn(field,[x['field'] for x in r['missing_fields']],r)
        self.assertEqual(w.kernel.records(),old)
    def roundtrip(self,w,root):
        rows=copy.deepcopy(w.kernel.records());state=w.kernel.verify()
        native=export_world(root,ID)['content'];new=import_world(root,native)
        with closing(FastWorld(root/(new['id']+'.sqlite'),offline=True)) as n:
            self.assertEqual(n.kernel.records(),rows);self.assertEqual(n.kernel.verify(),state)
        p=export_portable(w);self.assertTrue(p['portable_replay'])
        checked=preview(root,p['content'],kind='external_json');self.assertTrue(checked.get('token'),checked)
        new=confirm(root,checked['token'],confirmed=True,mode='multi',source_digest=checked['source_digest'])
        with closing(FastWorld(root/(new['id']+'.sqlite'),offline=True)) as n:
            self.assertEqual(n.kernel.records(),rows);self.assertEqual(n.kernel.verify(),state)
        self.assertEqual(w.kernel.records(),rows);self.assertEqual(w.kernel.verify(),state)
    def test_all_four_transitions_and_preserved_previous_state(self):
        for v in (1,2,3,4):
            with self.subTest(v=v):
                w,root,agent,target,_=self.world(v);self.join(w,target)
                if v>=2:apply(w.kernel,'a','prior-shop',w.kernel.revision(),'shop')
                before=w.kernel.verify()['domain'];rows=copy.deepcopy(w.kernel.records());tip=w.kernel.db.execute('SELECT seq,hash FROM log ORDER BY seq').fetchall()
                d=self.draft(v);r=self.pv(w,d)
                self.assertTrue(r['ready_for_confirmation'] and r['can_commit'],r)
                self.assertEqual(w.kernel.records(),rows)
                self.assertEqual(r['candidate']['funding_transfers'],[])
                rec=commit_rule(w.kernel,'a','upgrade',w.kernel.revision(),d,r['candidate'],confirmed=True)
                self.assertEqual(rec['operation'],'enable_discipleship');self.assertEqual(rec['changes'],[])
                self.assertEqual(rec['from_schema'],'TW-domain-'+str(v));self.assertEqual(rec['to_schema'],'TW-domain-5')
                after=w.kernel.verify()['domain']
                self.assertEqual(w.kernel.records()[:-1],rows)
                self.assertEqual(w.kernel.db.execute('SELECT seq,hash FROM log ORDER BY seq').fetchall()[:-1],tip)
                for k in ('attributes','balances','inventory','entities','rules','receipts','claims','evidence_used'):
                    self.assertEqual(after[k],before[k],k)
                for k in ('reserves','draw_counts','active_training','gifts','gift_accounts','gift_counter','gift_receipts'):
                    if k in before:self.assertEqual(after[k],before[k],k)
                self.assertEqual(after['gift_policy'],GIFT);self.assertEqual(after['discipleship_policy'],POLICY)
                self.assertEqual(after['disciple_bindings'],{});self.assertEqual(after['disciple_offers'],{});self.assertEqual(after['disciple_receipts'],[])
                self.assertEqual(after['disciple_counter'],0)
                self.assertEqual(commit_rule(w.kernel,'a','upgrade',len(rows),d,r['candidate'],confirmed=True),rec)
                self.assertEqual(w.kernel.records()[:-1],rows)
                # Native/Portable chain restores actual upgraded state.
                self.roundtrip(w,root)
    def test_no_group_unknown_qualification_and_exact_owner(self):
        w,root,a,target,_=self.world(1);d=self.draft(1)
        self.block(w,d,'founder_group_unconfirmed')
        self.join(w,target)
        self.block(w,self.draft(1,qualification={'kind':'knowledge','key':'not_real','minimum':30}),'qualification_unconfirmed')
        self.block(w,self.draft(1,qualification={'kind':'domain_attribute','key':'realm','minimum':3}),'invalid_discipleship_policy')
        d=self.draft(1);d['fields'].pop('gift_policy');self.block(w,d,field='fields.gift_policy')
        d=self.draft(1,max_pending=33);self.block(w,d,'invalid_discipleship_policy')
        d=self.draft(1,qualification={'kind':'domain_attribute','key':'level_count','minimum':20})
        r=self.pv(w,d);self.assertTrue(r['ready_for_confirmation'],r);self.assertTrue(any('尚不满足' in x for x in r['notes']))
        self.apply_conf(w,d)
        with self.assertRaises(DomainError):disciple(w.kernel,'a','not-qualified',w.kernel.revision(),'invite',target=target)
        # Old source says "master a", but no actual V5 acceptance.
        self.assertEqual(view(w.kernel,'a')['disciple_bindings'],{})
        w,_,_,target,_=self.world(1,level=None);self.join(w,target)
        self.block(w,self.draft(1),'invalid_discipleship_policy')
    def test_existing_v4_literal_return_blocks_without_history_rewrite(self):
        w,_,_,target,_=self.world(4,legacy_rule=True);self.join(w,target)
        before=copy.deepcopy(w.kernel.verify()['domain'])
        o=self.inspect(w)['discipleship_options'];self.assertEqual(o['legacy_rule_blockers'][0]['id'],'legacy_direct')
        self.assertFalse(o['can_propose']);self.block(w,self.draft(4),'legacy_direct_rule_conflict')
        self.assertEqual(w.kernel.verify()['domain'],before)
    def test_legacy_return_with_real_settled_receipt_blocks_upgrade(self):
        w,root,agent,target,_=self.world(4,legacy_rule=True);self.join(w,target)
        invited=gift(w.kernel,'a','historic-gift',w.kernel.revision(),'invite',target=target,item='guide',quantity=1)
        for _ in range(5):
            w.step('a',{'kind':'wait'})
            if w.kernel.verify()['domain']['gifts'][invited['offer']]['status']=='accepted':break
        seq=next(i+1 for i,e in enumerate(w.kernel.records()) if any(r['offer']==invited['offer'] and r['status']=='accepted' for r in e.get('domain_gift_receipts',[])))
        reward=apply(w.kernel,'a','historic-return',w.kernel.revision(),'legacy_direct',{'seq':seq,'id':invited['offer']})
        self.assertIn('gift_return',reward)
        before=copy.deepcopy(w.kernel.verify()['domain']);self.block(w,self.draft(4),'legacy_direct_rule_conflict')
        self.assertEqual(w.kernel.verify()['domain'],before)
        self.assertEqual(before['receipts'][-1],reward)
        self.roundtrip(w,root)
    def test_v5_dynamic_gift_return_not_retroactive(self):
        w,root,agent,target,_=self.world(4);self.join(w,target)
        prior=gift(w.kernel,'a','pre-gift',w.kernel.revision(),'invite',target=target,item='guide',quantity=1)
        for _ in range(5):
            w.step('a',{'kind':'wait'})
            if w.kernel.verify()['domain']['gifts'][prior['offer']]['status']=='accepted':break
        seq=next(i+1 for i,e in enumerate(w.kernel.records()) if any(r['offer']==prior['offer'] and r['status']=='accepted' for r in e.get('domain_gift_receipts',[])))
        self.apply_conf(w,self.draft(4))
        rule={'kind':'direct_gift','id':'v5-return','title':'独立同意后真实赠礼返还','author_note':'合成作者明确有限储备','fields':{'target':target,'item':'guide','direct_attribute':'registered_disciple','rewards':[{'asset':'inventory:gem','quantity':1}]},'funding':[{'asset':'inventory:gem','quantity':1,'source':'owner'}]}
        bad=copy.deepcopy(rule);bad['fields']['direct_attribute']='master'
        self.block(w,bad,'relationship_unconfirmed')
        self.apply_conf(w,rule,'return-config')
        with self.assertRaises(DomainError):apply(w.kernel,'a','unbound',w.kernel.revision(),'v5-return',{'seq':seq,'id':prior['offer']})
        invitation=disciple(w.kernel,'a','post-invite',w.kernel.revision(),'invite',target=target)
        for _ in range(5):
            w.step('a',{'kind':'wait'})
            if w.kernel.verify()['domain']['disciple_offers'][invitation['offer']]['status']=='accepted':break
        self.assertEqual(w.kernel.verify()['domain']['disciple_bindings'][target]['status'],'active')
        with self.assertRaises(DomainError):apply(w.kernel,'a','retroactive',w.kernel.revision(),'v5-return',{'seq':seq,'id':prior['offer']})
        new=gift(w.kernel,'a','post-gift',w.kernel.revision(),'invite',target=target,item='guide',quantity=1)
        for _ in range(5):
            w.step('a',{'kind':'wait'})
            if w.kernel.verify()['domain']['gifts'][new['offer']]['status']=='accepted':break
        seq=next(i+1 for i,e in enumerate(w.kernel.records()) if any(r['offer']==new['offer'] and r['status']=='accepted' for r in e.get('domain_gift_receipts',[])))
        receipt=apply(w.kernel,'a','actual-v5-return',w.kernel.revision(),'v5-return',{'seq':seq,'id':new['offer']})
        self.assertIn('gift_return',receipt);self.roundtrip(w,root)
    def test_v4_pending_and_accepted_gifts_survive_upgrade(self):
        w,root,agent,target,_=self.world(4);self.join(w,target)
        first=gift(w.kernel,'a','oldgift',w.kernel.revision(),'invite',target=target,item='guide',quantity=1)
        for _ in range(4):
            w.step('a',{'kind':'wait'})
            if w.kernel.verify()['domain']['gifts'][first['offer']]['status']=='accepted':break
        self.assertEqual(w.kernel.verify()['domain']['gifts'][first['offer']]['status'],'accepted')
        pending=gift(w.kernel,'a','pendinggift',w.kernel.revision(),'invite',target=target,item='guide',quantity=2)
        s=copy.deepcopy(w.kernel.verify()['domain']);self.assertEqual(s['inventory']['guide']['amount'],2)
        self.apply_conf(w,self.draft(4))
        now=w.kernel.verify()['domain']
        for k in ('gift_policy','gift_accounts','gifts','gift_counter','gift_receipts','inventory','balances','reserves'):
            self.assertEqual(now[k],s[k],k)
        self.assertEqual(now['gifts'][pending['offer']]['status'],'pending')
        self.roundtrip(w,root)
        gift(w.kernel,'a','cancelafter',w.kernel.revision(),'cancel',offer=pending['offer'])
        self.assertEqual(w.kernel.verify()['domain']['inventory']['guide']['amount'],4)
        self.assertEqual(w.kernel.verify()['domain']['gift_accounts'][target]['guide']['amount'],1)
        self.roundtrip(w,root)
    def test_actual_invite_accept_reward_and_no_cross_id(self):
        w,root,agent,target,other=self.world(1);self.join(w,target)
        rec,_=self.apply_conf(w,self.draft(1),'up')
        before=w.kernel.records()
        with self.assertRaises(DomainError):disciple(w.kernel,'a','up',w.kernel.revision(),'invite',target=target)
        with self.assertRaises(DomainError):gift(w.kernel,'a','up',w.kernel.revision(),'invite',target=target,item='guide',quantity=1)
        self.assertEqual(w.kernel.records(),before)
        reward={'kind':'disciple_accepted','id':'reward','title':'真实同意后的有限奖励','author_note':'合成作者明确有限储备','fields':{'target':target,'group':'school','rewards':[{'asset':'inventory:gem','quantity':1}]},'funding':[{'asset':'inventory:gem','quantity':2,'source':'owner'}]}
        self.apply_conf(w,reward,'reward-config')
        with self.assertRaises(DomainError):apply(w.kernel,'a','premature',w.kernel.revision(),'reward',{'seq':rec['revision'],'id':'up'})
        invitation=disciple(w.kernel,'a','invite',w.kernel.revision(),'invite',target=target)
        self.assertTrue(w.view(target)['disciple_inbox']);self.assertFalse(w.view(other)['disciple_inbox'])
        self.assertFalse(view(w.kernel,'a')['disciple_bindings'])
        with self.assertRaises(ValueError):w.step('a',{'kind':'domain_disciple_response','offer':invitation['offer'],'accept':True})
        with self.assertRaises(DomainError):apply(w.kernel,'a','invite',w.kernel.revision(),'reward',{'seq':invitation['revision'],'id':invitation['offer']})
        new={'kind':'gift_policy','operation':'amend_gift_policy','author_note':'合成作者另调赠礼限制','fields':{'max_pending':3,'max_quantity':7}}
        p=self.pv(w,new);self.assertTrue(p['ready_for_confirmation'],p)
        with self.assertRaises(DomainError):commit_rule(w.kernel,'a','invite',w.kernel.revision(),new,p['candidate'],confirmed=True)
        self.apply_conf(w,new,'amend');self.assertEqual(w.kernel.verify()['domain']['schema'],'TW-domain-5')
        self.roundtrip(w,root) # pending invitation remains exactly pending
        for _ in range(5):
            w.step('a',{'kind':'wait'})
            if w.kernel.verify()['domain']['disciple_offers'][invitation['offer']]['status']=='accepted':break
        b=w.kernel.verify()['domain']['disciple_bindings'][target]
        proof={'seq':b['accepted_revision'],'id':b['offer']}
        self.assertEqual(b['status'],'active');self.assertEqual(view(w.kernel,'a')['inventory']['gem']['amount'],1)
        apply(w.kernel,'a','real_reward',w.kernel.revision(),'reward',proof)
        self.assertEqual(view(w.kernel,'a')['inventory']['gem']['amount'],2)
        with self.assertRaises(DomainError): apply(w.kernel,'a','duplicate',w.kernel.revision(),'reward',proof)
        self.assertTrue(civilization.conservation(w.kernel.verify()['civilization'])['ok'])
        self.roundtrip(w,root)
    def test_actual_m9_knowledge_qualification_not_text_guess(self):
        # Native-only synthetic root tests the genuine knowledge projection.
        # This non-portable root CANNOT be committed by the migration writer.
        from engine.genesis import build
        from engine.acwk import Kernel
        from domain_ledger import attach_root
        sc=build('合成课程测试',genre='cultivation')['scenario']
        sc['world_state']['positions']['b']=sc['world_state']['positions']['a']
        seed={'schema':'TW-domain-1','owner':'a','attributes':{'realm':{'label':'文字境界','type':'text','value':'未换算','scope':'private'}},'balances':{},'inventory':{},'entities':{},'rules':[]}
        td=tempfile.TemporaryDirectory();self.addCleanup(td.cleanup)
        k=FastKernel(Path(td.name)/'actual-knowledge.sqlite');self.addCleanup(k.db.close)
        class Port:
            db=k.db
            records=k.records
            def append(self,row):attach_root(row,seed);return k.append(row)
        Kernel.init(Port(),**sc)
        def step(who,action):
            return k.step(None,autonomous=True,force_actor=who,batch_decide=lambda ps:[{'action':action if p['actor']==who else {'kind':'wait'},'beliefs':[]} for p in ps])
        step('a',{'kind':'civ_form','group':'school','group_type':'religious'})
        step('b',{'kind':'civ_join','group':'school'})
        o=inspect_sources(k,'a',k.revision())['discipleship_options']
        self.assertFalse(any(x['kind']=='knowledge' for x in o['qualifications']))
        # Actual independent knowledgeable actor teaches the owner.
        step('b',{'kind':'civ_teach','target':'a','topic':'herbal_knowledge'})
        actual=k.verify()['civilization']['knowledge']['a']['herbal_knowledge']['understanding']
        o=inspect_sources(k,'a',k.revision())['discipleship_options']
        self.assertIn({'kind':'knowledge','key':'herbal_knowledge','label':'herbal_knowledge','current':actual},o['qualifications'])
        d=self.draft(1,qualification={'kind':'knowledge','key':'herbal_knowledge','minimum':300})
        r=preview_rule(k,'a',k.revision(),d)
        self.assertTrue(r['ready_for_confirmation'],r);self.assertFalse(r['can_commit']) # non-portable root
        self.assertEqual(k.verify()['domain']['schema'],'TW-domain-1')
    def test_actual_mobile_preview_confirm_and_advisor_json(self):
        w,root,ag,target,_=self.world(4);self.join(w,target);self.addCleanup(WORLD_POOL.close)
        rev=w.kernel.revision();d=self.draft(4)
        q=lambda op,**kw:handle({'op':op,'root':str(root),'id':ID,**kw})
        r=q('advisor_rule_preview',revision=rev,text=json.dumps(d,ensure_ascii=False))
        self.assertTrue(r['can_commit'],r);self.assertFalse(r['committed']);self.assertEqual(w.kernel.revision(),rev)
        args={'revision':rev,'token':r['token'],'candidate_sha256':r['candidate']['candidate_sha256'],'request':'actual-up','confirmed':True}
        with self.assertRaises(ValueError):q('rule_config_confirm',**{**args,'confirmed':False})
        self.assertEqual(w.kernel.revision(),rev)
        result=q('rule_config_confirm',**args);self.assertTrue(result['rule_config_committed']);self.assertEqual(result['domain']['schema'],'TW-domain-5')
        self.assertEqual(result['domain']['disciple_bindings'],{})
        self.assertEqual(result['rule_config_receipt']['operation'],'enable_discipleship')
        # Valid native hash chain alone isn't enough to alter the configured policy.
        rows=copy.deepcopy(w.kernel.records());rows[-1]['receipt']['changes']=[{'target':'balances','key':'contribution','before':10,'after':99,'delta':89}]
        obj=_seal(rows,w.mode);_verify_envelope(obj)
        with self.assertRaises(BackupError):_replay(root/'forged.sqlite',obj)
    def test_actual_mobile_scoped_disciple_receipts(self):
        w,root,agent,target,_=self.world(4);self.addCleanup(WORLD_POOL.close);self.join(w,target)
        q=lambda op,**kw:handle({'op':op,'root':str(root),'id':ID,**kw})
        rev=w.kernel.revision();d=self.draft(4)
        pr=q('rule_config_preview',revision=rev,draft=d)
        r=q('rule_config_confirm',revision=rev,token=pr['token'],candidate_sha256=pr['candidate']['candidate_sha256'],request='policy-ui',confirmed=True)
        self.assertTrue(r['rule_config_committed'])
        self.assertTrue(any(n['kind']=='configuration' and not n['reward'] for n in r['settlement_notices']))
        rev=r['revision']
        with self.assertRaises(ValueError):q('domain_disciple',revision=rev,request='bad',confirmed=True,operation='accept',target=target)
        r=q('domain_disciple',revision=rev,request='invite-ui',confirmed=True,operation='invite',target=target)
        self.assertTrue(r['disciple_committed']);self.assertEqual(r['domain']['disciple_bindings'],{})
        note=next(n for n in r['settlement_notices'] if n['kind']=='disciple' and n['status']=='pending')
        self.assertFalse(note['reward']);self.assertEqual(note['revision'],r['revision'])
        # Actual independent agent consumes its private inbox through M9 step.
        for _ in range(5):
            w.step('a',{'kind':'wait'})
            if w.kernel.verify()['domain']['disciple_bindings']:break
        self.assertTrue(w.kernel.verify()['domain']['disciple_bindings'])
        after=q('read')
        found=[n for n in after['settlement_notices'] if n['kind']=='disciple' and n['status']=='accepted']
        self.assertTrue(found,after['settlement_notices']);self.assertTrue(all(not n['reward'] for n in found))
        self.assertEqual(after['usage']['calls'],0)
if __name__=='__main__':unittest.main()
