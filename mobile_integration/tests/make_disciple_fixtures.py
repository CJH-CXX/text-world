"""Actual V033 merged mobile V5 synthetic receipts; isolated independent NPC only."""
import json,sys,uuid,copy
from pathlib import Path
from contextlib import closing
base=Path(sys.argv[1]).resolve();out=Path(sys.argv[2]);sys.path[:0]=[str(base/'mobile_integration/assets'),str(base),str(base/'lite_engine')]
from rule_config.tests.test_v033_discipleship_upgrade import Tests,ID,POLICY,GIFT
from performance import FastWorld
from world_backup import export_world,import_world
import mobile
def uid():return uuid.uuid4().hex
def run(v,legacy=False,high=False,reject=False):
    t=Tests();w,root,agent,target,_=t.world(v,legacy_rule=legacy);path=root/(ID+'.sqlite')
    def q(op,**args):return mobile.handle(dict(op=op,root=str(root),id=ID,**args))
    def read():return q('read')
    def inspect():return q('rule_config_inspect',revision=read()['revision'])
    def config(d,advisor=False):
        before=read();rev=before['revision'];ins=inspect()
        if advisor:
            text=json.dumps(d,ensure_ascii=False);outer=q('advisor_rule_preview',revision=rev,text=text,allow_model=False)
            p={**outer['rule_preview'],'id':ID,'revision':rev}
            if 'token' in outer:p['token']=outer['token']
        else:p=q('rule_config_preview',revision=rev,draft=d);outer=None;text=None
        row={'before':before,'inspect':ins,'draft':d,'preview':p}
        if advisor:row.update(advisor=outer,raw=text)
        assert read()['domain']==before['domain']
        if not p['can_commit']:return row
        args=dict(revision=rev,token=p['token'],candidate_sha256=p['candidate']['candidate_sha256'],request=uid(),confirmed=True)
        for bad in ({**args,'confirmed':False},{**args,'candidate_sha256':'0'*64}):
            try:q('rule_config_confirm',**bad)
            except ValueError:pass
            else:raise AssertionError('unsafe confirm')
        row['request']=args['request'];row['after']=q('rule_config_confirm',**args)
        row['duplicate']=q('rule_config_confirm',**args)
        assert row['after']['rule_config_committed'] and not row['duplicate']['rule_config_committed']
        return row
    def disc(operation,**kwargs):
        before=read();args=dict(revision=before['revision'],request=uid(),operation=operation,confirmed=True,**kwargs)
        after=q('domain_disciple',**args);duplicate=q('domain_disciple',**args)
        assert after['disciple_committed'] and not duplicate['disciple_committed']
        return {'before':before,'after':after,'duplicate':duplicate,'request':args['request'],'offer':after['disciple_receipt']['offer'],**kwargs}
    def gift(operation,**kwargs):
        before=read();args=dict(revision=before['revision'],request=uid(),operation=operation,confirmed=True,**kwargs)
        after=q('domain_gift',**args);return {'before':before,'after':after,'request':args['request'],'offer':after['gift_receipt']['offer'],**kwargs}
    try:
        unjoined=w.kernel.revision()
        # Real group formation + private NPC join, then switch to actual mobile read.
        before_join={'before':read(),'inspect':inspect(),'draft':t.draft(v)}
        before_join['preview']=q('rule_config_preview',revision=unjoined,draft=t.draft(v))
        assert not before_join['preview']['can_commit'];mobile.WORLD_POOL.evict(path)
        t.join(w,target);w.close()
        if legacy:return {'unjoined':before_join,'blocked':config(t.draft(v))}
        pending_gift=gift('invite',target=target,item='guide',quantity=1) if v==4 and not high and not reject else None
        draft=t.draft(v,qualification={'kind':'domain_attribute','key':'level_count','minimum':20}) if high else t.draft(v)
        enable=config(draft,advisor=(v==4 and not high and not reject));assert enable['after']['domain']['schema']=='TW-domain-5'
        data={'unjoined':before_join,'enable':enable,'target':target}
        if pending_gift:
            data['priorGift']=pending_gift;data['cancelGift']=gift('cancel',offer=pending_gift['offer'])
        if high:
            assert enable['after']['domain']['eligible_disciple_targets']==[]
            return data
        # Actual configured finite reward, not an announcement.
        reward=config({'kind':'disciple_accepted','id':'actual-disciple-reward','title':'实际接受后有限奖励','author_note':'合成作者明确实际组织和有限奖励',
          'fields':{'target':target,'group':POLICY['group'],'rewards':[{'asset':'inventory:gem','quantity':1}]},
          'funding':[{'asset':'inventory:gem','quantity':1,'source':'owner'}]})
        assert reward['after']['rule_config_committed'];data['reward']=reward
        inv=disc('invite',target=target);data['invite']=inv
        assert not inv['after']['domain']['disciple_bindings']
        try:q('domain_disciple',revision=inv['after']['revision'],request=uid(),operation='accept',offer=inv['offer'],confirmed=True)
        except ValueError:pass
        else:raise AssertionError('player accepted NPC invitation')
        assert read()['revision']==inv['after']['revision']
        if v==1 and not reject:
            data['cancel']=disc('cancel',offer=inv['offer']);return data
        # Real independent addressed NPC accepts/rejects. No player operation.
        agent.accept=not reject;mobile.WORLD_POOL.evict(path)
        with closing(FastWorld(path,offline=False,mode='multi',model_client=agent)) as w2:
            for _ in range(8):
                w2.step('a',{'kind':'wait'})
                status=w2.kernel.verify()['domain']['disciple_offers'][inv['offer']]['status']
                if status!='pending':break
            assert status==('rejected' if reject else 'accepted')
        data['responded']=read()
        if not reject:
            rule=next(r for r in data['responded']['domain']['rules'] if r['id']=='actual-disciple-reward')
            evidence=rule['eligible_evidence'][0]['evidence'];req=uid();args=dict(revision=data['responded']['revision'],request=req,rule=rule['id'],confirmed=True,evidence=evidence)
            paid=q('domain_apply',**args);again=q('domain_apply',**args)
            assert paid['domain_committed'] and not again['domain_committed'];data.update(paid=paid,paidRequest=req,paidDuplicate=again)
            data['giftAmend']=config({'kind':'gift_policy','operation':'amend_gift_policy','author_note':'合成作者调整赠礼许可','fields':{'max_pending':5,'max_quantity':9}})
            assert data['giftAmend']['after']['domain']['disciple_bindings']==data['responded']['domain']['disciple_bindings']
            here=inspect()['current_place']
            summon=config({'kind':'summon','title':'V5真实合成到达','author_note':'合成作者明确独立人物与实际地点',
               'fields':{'place':here,'profile':{'name':'合成来者','occupation':'旅人','aspirations':['寻找住处'],
               'personality':{},'values':[],'fears':[],'curiosity':.3,'prudence':.6,'preferences':{}},'initial_inventory':{},
               'costs':[{'asset':'balances:contribution','quantity':1}]}})
            summonBefore=summon['after'];rule=next(r for r in summonBefore['domain']['rules'] if r['id']==summon['preview']['candidate']['rule']['id'])
            req=uid();spawned=q('domain_apply',revision=summonBefore['revision'],request=req,rule=rule['id'],confirmed=True)
            assert spawned['domain_committed'] and spawned['domain']['schema']=='TW-domain-5'
            assert spawned['domain']['disciple_bindings']==summonBefore['domain']['disciple_bindings']
            assert spawned['domain_receipt']['spawned']['actor_id'] not in spawned['domain']['disciple_bindings']
            data['summon']={'config':summon,'before':summonBefore,'rule':rule,'after':spawned,'request':req}
        else:
            assert data['responded']['domain']['eligible_disciple_targets']==[]
            try:q('domain_disciple',revision=data['responded']['revision'],request=uid(),operation='invite',target=target,confirmed=True)
            except ValueError:pass
            else:raise AssertionError('ignored actual rejection cooldown')
        mobile.WORLD_POOL.evict(path)
        native=export_world(root,ID)['content'];restored=import_world(root,native)
        a=mobile.handle({'op':'read','root':str(root),'id':restored['id']})
        assert a['domain']==read()['domain'];data['restored']=a
        assert mobile.handle({'op':'usage','root':str(root)})['calls']==0
        return data
    finally:
        try:mobile.WORLD_POOL.evict(path)
        except Exception:pass
        t.doCleanups()
output={'v1':run(1),'v4':run(4),'rejected':run(4,reject=True),'high':run(1,high=True),'legacy':run(4,legacy=True)}
out.write_text(json.dumps(output,ensure_ascii=False,indent=2),'utf-8')
mobile.WORLD_POOL.close()
print('Real V033 merged V5 mobile fixtures: V1/V4 policy, unknown/legacy, actual old gift escrow retained, invite/cancel, independent accepted/rejected, finite reward, gift amend, real V5 arrival, rejection cooldown, native replay.')
