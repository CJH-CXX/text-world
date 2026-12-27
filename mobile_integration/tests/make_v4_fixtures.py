"""Exercise the real merged V031 mobile bridge; synthetic world and local NPC callback only.

All preview tokens, confirmation envelopes, receipts and reads come from
mobile.handle. Gift responses use genuine independent M9 batch decisions with
a deterministic test-only callback. No real provider/API or user data.
"""
from pathlib import Path
from contextlib import closing
import sys,tempfile,json,uuid,copy
from hashlib import sha256
base=Path(sys.argv[1]).resolve();out=Path(sys.argv[2])
sys.path[:0]=[str(base/'mobile_integration/assets'),str(base),str(base/'lite_engine')]
from rule_config.tests.test_v4_merged import Provider,policy,source
from rule_config.tests.test_rule_config import exchange
from performance import FastWorld
import mobile

def uid():return uuid.uuid4().hex
def q(op,**kwargs):return mobile.handle(dict(op=op,root=str(root),**kwargs))
def read():return q('read',id=id)
def at(op,**kwargs):return q(op,id=id,revision=read()['revision'],**kwargs)
def rejects(op,**kwargs):
    rev=read()['revision']
    try:q(op,**kwargs)
    except ValueError:pass
    else:raise AssertionError('expected mobile rejection: '+op)
    assert read()['revision']==rev
def config(d):
    before=read();rev=before['revision'];ins=at('rule_config_inspect')
    p=at('rule_config_preview',draft=d)
    assert p['can_commit'] and p['ready_for_confirmation'] and not p['committed'],p
    assert p['id']==id and p['revision']==rev and p.get('token')
    req=uid()
    args=dict(id=id,revision=rev,token=p['token'],candidate_sha256=p['candidate']['candidate_sha256'],request=req,confirmed=True)
    rejects('rule_config_confirm',**{**args,'confirmed':False})
    rejects('rule_config_confirm',**{**args,'candidate_sha256':'0'*64})
    after=q('rule_config_confirm',**args)
    assert after['rule_config_committed'] is True
    duplicate=q('rule_config_confirm',**args)
    assert duplicate['rule_config_committed'] is False and duplicate['revision']==after['revision']
    rejects('rule_config_confirm',**{**args,'request':uid()})
    return {'inspect':ins,'draft':d,'preview':p,'request':req,'before':before,'after':after,'duplicate':duplicate}
def gift(operation,**kwargs):
    before=read();req=uid()
    args=dict(id=id,revision=before['revision'],request=req,operation=operation,confirmed=True,**kwargs)
    rejects('domain_gift',**{**args,'confirmed':False})
    after=q('domain_gift',**args)
    assert after['gift_committed'] is True
    duplicate=q('domain_gift',**args)
    assert duplicate['gift_committed'] is False and duplicate['revision']==after['revision']
    return {'before':before,'after':after,'duplicate':duplicate,'request':req,'offer':after['gift_receipt']['offer'],**kwargs}
def invite(target,item,n):
    r=gift('invite',target=target,item=item,quantity=n)
    assert r['after']['gift_receipt']['status']=='pending'
    rejects('domain_gift',id=id,revision=r['after']['revision'],request=uid(),operation='accept',confirmed=True,offer=r['offer'])
    return r
def state(fn):
    mobile.WORLD_POOL.evict(root/(id+'.sqlite'))
    with closing(FastWorld(root/(id+'.sqlite'),offline=True)) as w:return fn(w.kernel)
def respond(offer,desired):
    mobile.WORLD_POOL.evict(root/(id+'.sqlite'))
    with closing(FastWorld(root/(id+'.sqlite'),offline=False,mode='multi',model_client=provider)) as w:
        t=w.kernel.revision()
        try:w.step('a',{'kind':'domain_gift_response','offer':offer,'accept':True})
        except ValueError:pass
        else:raise AssertionError('player accepted another actor gift')
        assert w.kernel.revision()==t
        for _ in range(5):
            w.step('a',{'kind':'wait'})
            if w.kernel.verify()['domain']['gifts'][offer]['status']==desired:break
        else:raise AssertionError('NPC independent response not recorded')
    return read()

with tempfile.TemporaryDirectory(prefix='tw-v4-ui-actual-') as tmp:
    root=Path(tmp);provider=Provider(accept=True)
    content=json.dumps(source(),ensure_ascii=False);digest=sha256(content.encode()).hexdigest()
    p=q('portable_preview',kind='external_json',format='json',content=content,source_digest=digest,online=False)
    assert p['can_confirm'],p
    imported=q('portable_confirm',token=p['token'],source_digest=digest,confirmed=True,mode='multi')
    id=imported['id'];before=read();root_record=state(lambda k:copy.deepcopy(k.records()[0]))
    target=before['people'][0]['id'];item='guide'
    enable=config(policy())
    assert enable['after']['domain']['inventory']==before['domain']['inventory']
    assert enable['after']['domain']['balances']==before['domain']['balances']
    assert enable['after']['domain']['gift_policy']=={'max_pending':4,'max_quantity':10}
    gift_rule={'kind':'direct_gift','title':'已接受礼物有限返还','author_note':'合成作者核对直属原档及限量奖励',
               'fields':{'item':'guide','target':target,'direct_attribute':'master','rewards':[{'asset':'inventory:gem','quantity':1}]},
               'funding':[{'asset':'inventory:gem','quantity':2,'source':'owner'}]}
    rule=config(gift_rule);assert rule['preview']['candidate']['target_schema']=='TW-domain-4'
    assert any(x['id']==target and x.get('author_confirmed_relationships') for x in rule['inspect']['entities'])
    normal=config(exchange())
    assert normal['after']['domain']['gift_policy']==enable['after']['domain']['gift_policy']
    lock=invite(target,item,2)
    asset_before=lock['before']['domain']['inventory'][item]['amount']
    assert lock['after']['domain']['inventory'][item]['amount']==asset_before-2
    assert lock['after']['domain']['pending_gift_count']==1
    assert lock['after']['domain']['gift_locked_inventory']=={item:2}
    blocked_draft=policy(1,1,'amend_gift_policy')
    p=at('rule_config_preview',draft=blocked_draft)
    assert not p['can_commit'] and not p.get('token') and p['errors'][0]['code']=='pending_gifts'
    blocked={'inspect':at('rule_config_inspect'),'draft':blocked_draft,'preview':p}
    cancel=gift('cancel',offer=lock['offer'])
    assert cancel['after']['domain']['inventory'][item]['amount']==asset_before
    assert cancel['after']['domain']['pending_gift_count']==0
    assert cancel['after']['domain']['gift_locked_inventory']=={}
    amend=config(policy(12,5,'amend_gift_policy'))
    assert amend['after']['domain']['inventory']==amend['before']['domain']['inventory']
    accepted_lock=invite(target,item,1);actual_rule=rule['preview']['candidate']['rule']['id']
    rejects('domain_apply',id=id,request=uid(),revision=read()['revision'],rule=actual_rule,confirmed=True,
            evidence={'seq':accepted_lock['after']['revision'],'id':accepted_lock['offer']})
    accepted=respond(accepted_lock['offer'],'accepted')
    assert accepted['domain']['inventory'][item]['amount']==accepted_lock['after']['domain']['inventory'][item]['amount']
    evidence=next(x for x in accepted['domain']['rules'] if x['id']==actual_rule)['eligible_evidence'][0]['evidence']
    reward_req=uid();args=dict(id=id,request=reward_req,revision=accepted['revision'],rule=actual_rule,evidence=evidence,confirmed=True)
    returned=q('domain_apply',**args);assert returned['domain_committed'] is True
    return_duplicate=q('domain_apply',**args)
    assert return_duplicate['domain_committed'] is False and return_duplicate['revision']==returned['revision']
    rejects('domain_apply',**{**args,'revision':returned['revision'],'request':uid()})
    provider.accept=False
    rejected_lock=invite(target,item,1)
    rejected=respond(rejected_lock['offer'],'rejected')
    assert rejected['domain']['inventory'][item]['amount']==rejected_lock['before']['domain']['inventory'][item]['amount']
    assert state(lambda k:k.records()[0])==root_record
    output={'world':id,'enable':enable,'rule':rule,'normal':normal,'lock':lock,'blockedAmend':blocked,'cancel':cancel,
            'amend':amend,'acceptedLock':accepted_lock,'accepted':accepted,'returned':returned,'returnRequest':reward_req,
            'returnDuplicate':return_duplicate,'rejectedLock':rejected_lock,'rejected':rejected}
    # Real >50 terminal events: old pending still visible and cancellable after
    # a native replay, with complete actual count/lock projection.
    from domain_gifts import execute
    imported=q('portable_confirm',token=q('portable_preview',kind='external_json',format='json',content=content,source_digest=digest,online=False)['token'],
               source_digest=digest,confirmed=True,mode='multi')
    id=imported['id'];config(policy());target=read()['people'][0]['id']
    mobile.WORLD_POOL.evict(root/(id+'.sqlite'))
    with closing(FastWorld(root/(id+'.sqlite'),offline=True)) as w:
        def submit(op,**args):return execute(w.kernel,'a',uid(),w.kernel.revision(),op,**args)
        early=submit('invite',target=target,item=item,quantity=2)['offer']
        late=submit('invite',target=target,item=item,quantity=1)['offer']
        for i in range(52):
            transient=submit('invite',target=target,item=item,quantity=1)['offer']
            submit('cancel',offer=transient)
    original=read()
    assert len(original['domain']['outgoing_gifts'])==52 and original['domain']['pending_gift_count']==2
    assert original['domain']['gift_locked_inventory']=={item:3}
    backup=q('backup_export',id=id)
    restored=q('backup_import',content=backup['content']);id=restored['id']
    restored_view=read();assert restored_view['domain']==original['domain']
    old_cancel=gift('cancel',offer=early)
    assert old_cancel['after']['domain']['pending_gift_count']==1
    assert old_cancel['after']['domain']['gift_locked_inventory']=={item:1}
    output['longPending']={'world':id,'early':early,'late':late,'cancel':old_cancel}
    out.write_text(json.dumps(output,ensure_ascii=False,indent=2),'utf-8')
    mobile.WORLD_POOL.close()
    print('Actual V031 mobile: import, strict token enable/amend, direct_gift and ordinary V4 rules, real lock/cancel and count, independent NPC accept/reject, exact one-time return, idempotent flags, immutable root. No real provider.')
