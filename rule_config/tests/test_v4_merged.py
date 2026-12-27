"""True independent V4 upgrade + rules + gift escrow + portable/native clone.
All actors and inputs are synthetic, model responses are local deterministic callbacks.
"""
import copy,json,sys,tempfile,unittest,uuid
from pathlib import Path
from contextlib import closing
R=Path(__file__).resolve().parents[2];sys.path[:0]=[str(R),str(R/'lite_engine'),str(R/'mobile_integration/assets')]
from portable_engine import portable as P
from portable_runtime import export_portable,preview,confirm
from rule_config import preview_rule,commit_rule,inspect_sources
from rule_config.tests.test_rule_config import author_v1,exchange
from lite import LiteWorld
from performance import FastWorld
from engine.runtime import RuleAgent
from engine import civilization
import domain_ledger as ledger,domain_gifts as gifts,world_backup as backup

class Provider:
 def __init__(self,accept=True):self.accept=accept;self.packets=[]
 def __call__(self,inst,p,limit):
    self.packets.append(copy.deepcopy(p));return ({'action':{'kind':'domain_gift_response','offer':p['gift_inbox'][0]['id'],'accept':self.accept},'beliefs':[]} if p.get('gift_inbox') else RuleAgent()(p)),{}

def policy(maxq=10,limit=4,operation='enable_gifts'):
    return {'kind':'gift_policy','operation':operation,'author_note':'合成作者明确赠礼邀请范围','fields':{'max_pending':limit,'max_quantity':maxq}}

def source():
    r=author_v1();r['characters'][0]['master']='a';r['inventory']['items'][0]['quantity']=8;r['inventory']['items'][1]['quantity']=4;return r

class MergedTests(unittest.TestCase):
 def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
 def world(self,raw=None,provider=None):
    ident=uuid.uuid4().hex;w=FastWorld(self.root/(ident+'.sqlite'),offline=provider is None,mode='multi',model_client=provider);self.addCleanup(w.close)
    P.initialize(w,P.compile(P.normalize(P.parse(source() if raw is None else raw))),confirmed=True)
    target=next(a for a in w.kernel.verify()['actors'] if a!='a' and w.view(a)['world']['place']==w.view('a')['world']['place']);return ident,w,target
 def config(self,k,d,req):
    rev=len(k.records());pr=preview_rule(k,'a',rev,d);self.assertTrue(pr['can_commit'],pr);r=commit_rule(k,'a',req,rev,d,pr['candidate'],confirmed=True);return r,pr['candidate']
 def no_change(self,k,func):
    before=k.records();state=k.verify()
    with self.assertRaises(ValueError):func()
    self.assertEqual(k.records(),before);self.assertEqual(k.verify(),state)
 def return_rule(self,target):return {'author_note':'合成作者确认的直属关系与有限返还','title':'实际已接受赠礼返还','kind':'direct_gift','fields':{'item':'guide','target':target,'direct_attribute':'master','rewards':[{'asset':'inventory:gem','quantity':1}]},'funding':[{'asset':'inventory:gem','quantity':2,'source':'owner'}]}
 def respond(self,w,offer):
    for _ in range(5):
        w.step('a',{'kind':'wait'})
        if w.kernel.verify()['domain']['gifts'][offer]['status']!='pending':return next(i+1 for i,e in enumerate(w.kernel.records()) if any(r['offer']==offer and r['status']=='accepted' for r in e.get('domain_gift_receipts',[])))
    self.fail('expected independent accepted response')
 def restored(self,port):
    pr=preview(self.root,port['content']);self.assertTrue(pr['can_confirm'],pr);self.assertTrue(pr['portable_replay']);out=confirm(self.root,pr['token'],confirmed=True,source_digest=pr['source_digest']);self.assertTrue(out['portable_replay']);return out
 def test_explicit_upgrade_v1_v2_v3_and_preserve_state(self):
    for old in ('TW-domain-1','TW-domain-2','TW-domain-3'):
        with self.subTest(old=old):
            ident,w,target=self.world();k=w.kernel
            if old!='TW-domain-1':
                _,c=self.config(k,exchange(),'prior-shop');ledger.apply(k,'a','purchase',len(k.records()),c['rule']['id'])
            if old=='TW-domain-3':
                place=k.verify()['world']['positions']['a'];self.config(k,{'kind':'summon','title':'未执行的明确到达','author_note':'纯合成设定','fields':{'place':place,'profile':{'name':'新来者','occupation':'旅人','aspirations':['寻找住处'],'personality':{},'values':[],'fears':[],'curiosity':.3,'prudence':.6,'preferences':{}},'initial_inventory':{},'costs':[{'asset':'balances:contribution','quantity':1}]}},'prior-v3')
            before=k.verify()['domain'];prefix=k.db.execute('SELECT seq,body,hash FROM log ORDER BY seq').fetchall();r,c=self.config(k,policy(),'enable')
            cur=k.verify()['domain'];self.assertEqual(before['schema'],old);self.assertEqual(cur['schema'],'TW-domain-4');self.assertEqual(cur['gift_policy'],{'max_pending':4,'max_quantity':10});self.assertEqual(cur['gifts'],{});self.assertEqual(cur['gift_accounts'],{});self.assertEqual(cur['gift_counter'],0);self.assertEqual(cur['inventory'],before['inventory']);self.assertEqual(cur['balances'],before['balances']);self.assertEqual(cur['receipts'],before['receipts']);self.assertEqual(cur['rules'],before['rules']);self.assertEqual(k.db.execute('SELECT seq,body,hash FROM log WHERE seq<=? ORDER BY seq',(len(prefix),)).fetchall(),prefix)
 def test_shared_ids_policy_limits_and_pending_escrow(self):
    ident,w,target=self.world();k=w.kernel;r,_=self.config(k,policy(),'same-config')
    self.no_change(k,lambda:gifts.execute(k,'a','same-config',len(k.records()),'invite',target=target,item='guide',quantity=2))
    g=gifts.execute(k,'a','gift-id',len(k.records()),'invite',target=target,item='guide',quantity=3)
    self.assertEqual(k.verify()['domain']['inventory']['guide']['amount'],5);self.assertEqual(k.verify()['domain']['gifts'][g['offer']]['status'],'pending')
    bad=preview_rule(k,'a',len(k.records()),policy(2,1,'amend_gift_policy'));self.assertFalse(bad['can_commit']);self.assertEqual(bad['errors'][0]['code'],'pending_gifts')
    d=policy(11,5,'amend_gift_policy');rev=len(k.records());p=preview_rule(k,'a',rev,d);self.assertTrue(p['can_commit']);self.no_change(k,lambda:commit_rule(k,'a','gift-id',rev,d,p['candidate'],confirmed=True));r=self.config(k,d,'amend')[0]
    self.assertEqual(k.verify()['domain']['gifts'][g['offer']]['status'],'pending');self.assertEqual(k.verify()['domain']['inventory']['guide']['amount'],5)
    _,c=self.config(k,self.return_rule(target),'return-conf');self.no_change(k,lambda:ledger.apply(k,'a','gift-id',len(k.records()),c['rule']['id'],{'seq':g['revision'],'id':g['offer']}));self.no_change(k,lambda:ledger.apply(k,'a','same-config',len(k.records()),c['rule']['id'],{'seq':g['revision'],'id':g['offer']}));self.no_change(k,lambda:ledger.apply(k,'a','premature',len(k.records()),c['rule']['id'],{'seq':g['revision'],'id':g['offer']}))
 def test_full_portable_pending_and_completed_gift_replay(self):
    prov=Provider();ident,w,target=self.world(provider=prov);k=w.kernel;self.config(k,policy(),'enable');_,c=self.config(k,self.return_rule(target),'return-config')
    # Player chooses invite, recipient independently accepts actual batch.
    first=gifts.execute(k,'a','invite-accepted',len(k.records()),'invite',target=target,item='guide',quantity=2);seq=self.respond(w,first['offer']);ev={'seq':seq,'id':first['offer']}
    reward=ledger.apply(k,'a','first-reward',len(k.records()),c['rule']['id'],ev)
    second=gifts.execute(k,'a','invite-pending',len(k.records()),'invite',target=target,item='guide',quantity=1);before=k.verify();records=k.records();self.assertEqual(before['domain']['gifts'][second['offer']]['status'],'pending');self.assertEqual(before['domain']['inventory']['guide']['amount'],5);self.assertEqual(before['domain']['gift_accounts'][target]['guide']['amount'],2)
    port=export_portable(w);self.assertTrue(port['portable_replay']);p=json.loads(port['content']);rt=p['extensions']['runtime_checkpoint'];self.assertEqual(rt['gifts'][second['offer']]['status'],'pending');self.assertEqual(rt['gift_accounts'][target]['guide']['amount'],2);self.assertEqual(len(rt['configuration_history']),2)
    try:import jsonschema
    except ImportError:pass
    else:jsonschema.validate(p,json.loads((R/'portable_engine/schema/portable-world-1.schema.json').read_text()))
    out=self.restored(port);self.assertNotEqual(out['id'],ident);w2=FastWorld(self.root/(out['id']+'.sqlite'),offline=False,model_client=Provider());self.addCleanup(w2.close);k2=w2.kernel
    self.assertEqual(k2.records(),records);self.assertEqual(k2.verify(),before);self.assertEqual(k2.verify()['domain']['gifts'][second['offer']]['status'],'pending');self.assertEqual(k2.verify()['domain']['inventory']['guide']['amount'],5);self.assertEqual(export_portable(w2)['content'],port['content'])
    self.assertEqual(gifts.execute(k2,'a','invite-pending',second['revision']-1,'invite',target=target,item='guide',quantity=1),second);self.assertEqual(len(k2.records()),len(records));self.assertEqual(ledger.apply(k2,'a','first-reward',1,c['rule']['id'],ev),reward);self.assertEqual(len(k2.records()),len(records));self.no_change(k2,lambda:ledger.apply(k2,'a','repeat-reward',len(k2.records()),c['rule']['id'],ev))
    seq2=self.respond(w2,second['offer']);s=k2.verify();self.assertEqual(s['domain']['gifts'][second['offer']]['status'],'accepted');self.assertEqual(s['domain']['inventory']['guide']['amount'],5);self.assertEqual(s['domain']['gift_accounts'][target]['guide']['amount'],3);self.no_change(k2,lambda:ledger.apply(k2,'a','split-reward',len(k2.records()),c['rule']['id'],{'seq':seq2,'id':second['offer']}))
    self.assertTrue(civilization.conservation(s['civilization'])['ok']);nat=backup.export_world(self.root,out['id']);again=backup.import_world(self.root,nat['content'])
    with closing(LiteWorld(self.root/(again['id']+'.sqlite'),offline=True)) as restored:self.assertEqual(restored.kernel.verify(),s);self.assertEqual(restored.kernel.records(),k2.records())
 def test_pristine_v2_and_advanced_v2_portable_compatibility(self):
    raw=json.loads((R/'portable_engine/examples/synthetic_domain_config_world.json').read_text());ident,w,target=self.world(raw);k=w.kernel
    pristine=export_portable(w);self.assertFalse(pristine['portable_replay']);pr=preview(self.root,pristine['content']);self.assertTrue(pr['can_confirm']);r=confirm(self.root,pr['token'],confirmed=True,source_digest=pr['source_digest'])
    with closing(LiteWorld(self.root/(r['id']+'.sqlite'),offline=True)) as old:self.assertEqual(old.kernel.verify()['domain'],k.verify()['domain'])
    actual=ledger.apply(k,'a','old-v2-purchase',len(k.records()),'shop');port=export_portable(w);self.assertTrue(port['portable_replay']);out=self.restored(port)
    with closing(LiteWorld(self.root/(out['id']+'.sqlite'),offline=True)) as new:
        self.assertEqual(new.kernel.records(),k.records());self.assertEqual(new.kernel.verify(),k.verify());before=len(new.kernel.records());self.assertEqual(ledger.apply(new.kernel,'a','old-v2-purchase',1,'shop'),actual);self.assertEqual(len(new.kernel.records()),before)
 def test_reserved_pending_portable_and_cancel_restore(self):
    raw=source();raw['inventory']['items'][0].update(quantity=3,reserved_for_gift=2);ident,w,target=self.world(raw);k=w.kernel;self.config(k,policy(),'enable');g=gifts.execute(k,'a','pending2',len(k.records()),'invite',target=target,item='guide',quantity=2)
    self.assertEqual(k.verify()['domain']['inventory']['guide']['amount'],1);port=export_portable(w);p=json.loads(port['content']);self.assertEqual(next(x for x in p['inventory'] if x['id']=='guide')['reserved_quantity'],1);out=self.restored(port)
    with closing(LiteWorld(self.root/(out['id']+'.sqlite'),offline=True)) as new:
        self.assertEqual(new.kernel.verify(),k.verify());self.assertEqual(new.kernel.verify()['domain']['inventory']['guide']['amount'],1);gifts.execute(new.kernel,'a','cancel-reserved',len(new.kernel.records()),'cancel',offer=g['offer']);self.assertEqual(new.kernel.verify()['domain']['inventory']['guide']['amount'],3);self.assertEqual(new.kernel.verify()['domain']['gifts'][g['offer']]['status'],'cancelled')
 def test_portable_runtime_capsule_tamper_cancel_no_flatten(self):
    ident,w,target=self.world();k=w.kernel;self.config(k,policy(),'enable');g=gifts.execute(k,'a','pending',len(k.records()),'invite',target=target,item='guide',quantity=2);p=json.loads(export_portable(w)['content']);n=set(self.root.glob('*.sqlite'))
    normalized=P.normalize(P.parse(p));self.assertTrue(P.requires_event_replay(normalized))
    with self.assertRaises(P.PortableError):P.compile(normalized)
    for bad in ('missing','removed_markers','outer','inner','state'):
        forged=copy.deepcopy(p);capsule=forged['extensions']['runtime_replay']
        if bad=='missing':forged['extensions'].pop('runtime_replay')
        elif bad=='removed_markers':forged['extensions'].pop('runtime_replay');forged['extensions'].pop('runtime_checkpoint')
        elif bad=='outer':
            forged['extensions']['runtime_checkpoint']['gifts'][g['offer']]['status']='accepted';outside=copy.deepcopy(forged);outside['extensions'].pop('runtime_replay');capsule['snapshot_sha256']=P.digest(outside)
        elif bad=='inner':capsule['native_chunks'][0]='x'+capsule['native_chunks'][0]
        else:capsule['state_sha256']='1'*64
        with self.assertRaises((P.PortableError,backup.BackupError)):preview(self.root,forged)
        self.assertEqual(set(self.root.glob('*.sqlite')),n)
    pr=preview(self.root,p)
    with self.assertRaises(P.PortableError):confirm(self.root,pr['token'],confirmed=True,source_digest='0'*64)
    self.assertEqual(set(self.root.glob('*.sqlite')),n)

if __name__=='__main__':unittest.main()
