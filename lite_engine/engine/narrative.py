"""M9 independent, factual narrative selection and chapter ledger. Never writes the world DB."""
from pathlib import Path
from copy import deepcopy
import json,hashlib,os,tempfile
from presentation_units import currency_for_metadata
IMPORTANT={'civ_org_migration':9,'domain_disciple':8,'domain_disciple_response':9,'domain_gift':8,'domain_gift_response':9,'actor_spawn':9,'practice_result':8,'civ_practice':5,'civ_practice_cancel':5,'domain_receipt':8,'civ_work':7,'say':9,'civ_teach':7,'civ_experiment':8,'civ_buy':6,'civ_borrow':6,'civ_repay':5,'civ_form':7,'civ_join':7,'civ_leave':7,'civ_rule_propose':8,'civ_rule_vote':8,'civ_dissolve':8,'civ_socialize':5,'move':4,'goal':5,'civ_produce':4,'civ_harvest':2,'civ_consume':1,'civ_offer':3,'give':6,'pay':5,'org_create':7,'org_join':7,'org_leave':7,'rest':1,'wake':1}
RESOURCE_LABELS={'tw_merit':'贡献点','food':'食物','water':'水','wood':'木材','herbs':'药草','parts':'零件','materials':'材料','herbal_bundle':'药草束','repair_kit':'修理工具','prepared_goods':'加工品','herbal_knowledge':'药草知识','repair_knowledge':'修理知识','service_knowledge':'服务知识','herbal_knowledge_refined':'改进药草处理法','repair_knowledge_refined':'改进修理法','service_knowledge_refined':'改进加工法'}
# Static labels for the versioned shop, copied from the confirmed catalogue.
# No runtime dependency on genesis_system and no change to legacy labels.
RESOURCE_LABELS.update({'tw1_array_basics': '基础阵纹知识', 'tw1_array_book': '《山门阵纹初解》', 'tw1_array_marker': '阵纹标桩', 'tw1_baicao': '《百草识灵篇》', 'tw1_baicao_adv': '《百草辨性录》', 'tw1_bigu': '辟谷丹', 'tw1_craft_basics': '基础工务知识', 'tw1_futuremeal': '浓缩能量餐', 'tw1_futurewater': '净化补水包', 'tw1_herbal': '干制灵草', 'tw1_herbal_bundle': '干制药草束', 'tw1_histbook': '《工务常识》', 'tw1_histmeal': '行路干粮', 'tw1_histsalves': '随行药包', 'tw1_histwood': '成束木料', 'tw1_prepared_goods': '手工加工品', 'tw1_qinglu': '清露丹', 'tw1_repair_kit': '维修工具', 'tw1_servicebook': '实用服务技能手册', 'tw1_stone': '青纹石', 'tw1_techbook': '基础设备维护手册', 'tw1_techparts': '标准维修组件', 'tw1_timber': '青松木料', 'tw1_travelkit': '应急物资包', 'tw1_travelmeal': '耐储口粮', 'tw1_travelwater': '密封水囊', 'tw1_urbanmaterial': '手工材料包', 'tw1_urbanmeal': '便携营养餐', 'tw1_urbanwater': '运动饮料', 'tw1_wood_tool': '木制用具', 'tw1_yangxi': '养息散'})
def canon(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
def digest(rows):return hashlib.sha256(canon(rows).encode()).hexdigest()
def _short(v):return str(v)[:120]
def _name(root,a,viewer=None):
    if viewer is not None:
        if a==viewer:return '我'
        if viewer in root.get('_spawn_owners',{}).get(a,()):return _short(root['_spawn_names'][a])
        return str(a)
    return _short(root.get('actors',{}).get(a,{}).get('name',a))
def _place(root,p):
    return _short((root.get('world') or {}).get('places',{}).get(p,{}).get('label',p))
def _time(t):
    day,minute=divmod(int(t),1440);h,m=divmod(minute,60);return f'第{day+1}日 {h:02d}:{m:02d}'
def _fact(out,seq,index,t,kind,actor,text,weight,quote=None):
    f={'id':f'E{seq}.{index}','seq':seq,'index':index,'time':t,'kind':kind,'actor':actor,'sentence':text,'weight':weight}
    if quote is not None:f['quote']=quote
    out.append(f)
def _action_sentence(root,x,who,status,viewer=None):
    k=x.get('kind','unknown');unit=currency_for_metadata(root)
    def o(f):
        v=x.get(f,'未知');return _short(RESOURCE_LABELS.get(v,v) if isinstance(v,str) else v)
    def person(f):return _name(root,x.get(f,'未知'),viewer)
    if status!='accepted':return f'{who}尝试了「{k}」，但此次行动没有成功。',None,6
    if k=='say':return f'{who}说：',str(x['text']),9
    if k=='move':return f'{who}动身前往{_place(root,x.get("destination"))}。',None,4
    if k=='civ_work':
        j=(root.get('civilization') or {}).get('jobs',{}).get(x.get('job'),{});label=_short(j.get('label',x.get('job')))
        return f'{who}完成了一次{label}的劳动，获得已结算工资。',None,7
    if k=='civ_teach':return f'{who}向{person("target")}传授了{o("topic")}。',None,7
    if k=='civ_practice':return f'{who}用去登记材料，开始限时修习{o("topic")}；尚未结算成果。',None,5
    if k=='civ_practice_cancel':return f'{who}中止了当前修习，已用材料没有返还。',None,5
    if k=='civ_experiment':return f'{who}用掉实验所需的材料，尝试验证{o("topic")}。',None,8
    if k=='civ_buy':return f'{who}从{person("seller")}手中买下{o("amount")}单位{o("resource")}。',None,6
    if k=='civ_offer':return f'{who}提出报价：{o("amount")}单位{o("resource")}，单价{o("price")}{unit}。',None,3
    if k=='civ_produce':return f'{who}按{o("recipe")}的配方完成了生产。',None,4
    if k=='civ_harvest':return f'{who}收集了{o("amount")}单位{o("resource")}。',None,2
    if k=='civ_consume':return f'{who}用掉了{o("amount")}单位{o("resource")}。',None,1
    if k=='civ_socialize':return f'{who}与{person("target")}发生了一次交往。',None,5
    if k=='civ_form':return f'{who}提出组建{o("group")}的倡议；组织尚未因此成立。',None,7
    if k=='civ_join':return f'{who}加入了{o("group")}。',None,7
    if k=='civ_leave':return f'{who}退出了{o("group")}。',None,7
    if k=='civ_rule_propose':return f'{who}向{o("group")}提出变更规则：{o("policy")}。',None,8
    if k=='civ_rule_vote':return f'{who}对{o("group")}的规则提案投了'+('赞成' if x.get('accept') else '反对')+'票。',None,8
    if k=='civ_vote_close':return f'{who}同意解散{o("group")}。',None,7
    if k=='civ_dissolve':return f'{who}执行了{o("group")}的解散决议。',None,8
    if k=='civ_loan_offer':return f'{who}向{person("target")}提出借贷条件：本金{o("amount")}{unit}，应偿还{o("repayment")}{unit}。',None,5
    if k=='civ_borrow':return f'{who}从{person("lender")}处接受了已确认的贷款。',None,6
    if k=='civ_repay':return f'{who}向{person("lender")}偿还了{o("amount")}{unit}。',None,5
    if k=='civ_deposit':return f'{who}向{o("group")}的共同库房存入{o("amount")}单位{o("resource")}。',None,4
    if k=='civ_withdraw':return f'{who}从{o("group")}的共同库房取出{o("amount")}单位{o("resource")}。',None,4
    if k=='eat':return f'{who}进食了。',None,1
    if k=='rest':return f'{who}开始休息。',None,1
    if k=='wake':return f'{who}醒了。',None,1
    if k=='goal':return f'{who}完成了自身已记录的目标{o("goal")}。',None,5
    if k=='wait':return None,None,0
    return f'{who}完成了一项已结算行为：{k}。',None,IMPORTANT.get(k,2)
_NEEDS_LABEL={'hunger':'饥饿需求','thirst':'口渴需求','safety':'生存压力'}
def _system_use_fact(root,row,seq,viewer):
    """Only the bound actor can read a private, committed item-use receipt.
    Values come from its actual committed effect/state, not prose or a
    proposed SKU. An uninvolved reader receives no receipt at all.
    """
    r=row.get('textworld_receipt');meta=root.get('textworld_genesis') or {}
    cfg=meta.get('textworld',{});sys=cfg.get('system',{})
    if not isinstance(r,dict) or r.get('schema')!='tw.receipt/1' or r.get('revision')!=seq:return None
    actor=r.get('actor')
    if viewer is None or viewer!=actor or sys.get('enabled') is not True or actor!=sys.get('owner'):return None
    cmd=r.get('command') or {};effect=r.get('effect') or {};delta=r.get('player_delta');c=row.get('civilization') or {}
    item=cmd.get('item')
    if cmd.get('operation')!='use' or cmd.get('quantity')!=1 or item not in RESOURCE_LABELS or delta!={item:-1}:return None
    label=RESOURCE_LABELS[item];who=_name(root,actor,viewer)
    if effect.get('kind')=='knowledge':
        topic=effect.get('topic');level=effect.get('understanding')
        k=c.get('knowledge',{}).get(actor,{}).get(topic,{})
        if type(level)is not int or not 0<=level<=1000 or k.get('understanding')!=level:return None
        if not any(x.get('kind')=='system_manual' and x.get('actor')==actor and x.get('item')==item and x.get('time')==row['time'] for x in k.get('sources',[]) if isinstance(x,dict)):return None
        return f'{who}研读了{label}（实际消耗一份）；已结算的{RESOURCE_LABELS.get(topic,"相关知识")}理解度为{level}（满度1000）。'
    if effect.get('kind')=='need':
        need=effect.get('need');before=effect.get('before');after=effect.get('after')
        if need not in _NEEDS_LABEL or type(before) not in (int,float) or type(after) not in (int,float):return None
        if not 0<=after<=before<=1 or c.get('people',{}).get(actor,{}).get('drives',{}).get(need)!=after:return None
        verb='服用' if label.endswith(('丹','散')) else '使用'
        return f'{who}{verb}了{label}（实际消耗一份）；{_NEEDS_LABEL[need]}由{round(before*100)}%变为{round(after*100)}%。'
    return None

def collect(kernel,mode='god',actor=None,after=0,through=None):
    rows=kernel.records()
    if not rows or rows[0].get('kind')!='root':raise ValueError('world unavailable')
    root=dict(rows[0]);root['actors']=dict(root['actors']);n=len(rows) if through is None else through
    root['_spawn_names']={};root['_spawn_owners']={}
    from domain_ledger import seed_at
    if seed_at(root) is not None and callable(getattr(kernel,'verify',None)):kernel.verify()
    known=set(root.get('actors',{}))|{e.get('spawn',{}).get('id') for e in rows[:n] if e.get('kind')=='actor_spawn'}
    if mode not in ('god','actor') or (mode=='actor' and actor not in known):raise ValueError('invalid narrative scope')
    if type(after) is not int or type(n) is not int or not 0<=after<=n<=len(rows):raise ValueError('invalid cursor')
    viewer=actor if mode=='actor' else None;out=[]
    prev_world=root.get('world');prev_event_count=(root.get('civilization') or {}).get('event_count',0);prev_org=(root.get('civilization') or {}).get('organization_history',[])
    for seq,row in enumerate(rows[:n],1):
        kind=row.get('kind');t=row.get('time',0);i=0
        if kind=='root':
            if seq>after:
                names=({actor:root['actors'][actor]} if actor in root['actors'] else {}) if viewer is not None else root.get('actors',{})
                for a in sorted(names):
                    who=_name(root,a,viewer);pos=(prev_world or {}).get('positions',{}).get(a)
                    if pos is not None:
                        i+=1;_fact(out,seq,i,t,'opening',a,f'{who}此时在{_place(root,pos)}。',2)
            continue
        if kind=='batch':
            if seq>after:
                for p in row.get('observations',[]):
                    a=p.get('actor')
                    if viewer is not None and a!=viewer:continue
                    i+=1;_fact(out,seq,i,t,'observation',a,f'{_name(root,a,viewer)}收到一条尚未证实的信息：',7,str(p.get('text','')))
                for r in row.get('results',[]):
                    a=r.get('actor');x=r.get('action') or {};status=r.get('status');k=x.get('kind')
                    if k in ('domain_gift_response','domain_disciple_response'):continue  # Separate verified private receipt below.
                    visible=(viewer is None or viewer==a or (status=='accepted' and ((k=='say' and viewer in x.get('targets',[])) or (k in ('civ_teach','civ_socialize') and x.get('target')==viewer))))
                    if not visible:continue
                    if viewer is not None and viewer!=a and a in root['_spawn_names'] and status=='accepted':
                        root['_spawn_owners'][a]=tuple(set(root['_spawn_owners'][a])|{viewer})
                    sentence,quote,weight=_action_sentence(root,x,_name(root,a,viewer),status,viewer)
                    if sentence is not None:
                        i+=1;_fact(out,seq,i,t,k or 'action',a,sentence,weight,quote)
                for g in row.get('domain_gift_receipts',[]):
                    if viewer not in (g['sender'],g['target']):continue
                    item=f"{_short(g['label'])} ×{g['quantity']}"
                    if g['status']=='accepted':sentence=('对方已自主接受赠礼，锁定物品实际转交：' if viewer==g['sender'] else '我已自主接受并实际取得赠礼：')+item+'。'
                    else:sentence=('对方已自主拒绝赠礼，锁定库存已恢复：' if viewer==g['sender'] else '我已自主拒绝赠礼，没有取得：')+item+'。'
                    i+=1;_fact(out,seq,i,t,'domain_gift_response',viewer,sentence,9)
                for g in row.get('domain_disciple_receipts',[]):
                    if viewer not in (g['master'],g['target']):continue
                    label={'accepted':'对方已自主接受，师徒关系实际登记；并不表示效忠或好感。','rejected':'对方已自主拒绝，未登记师徒关系。','ended':'实际组织关系终止，师徒登记已失效。'}[g['status']]
                    if viewer==g['target'] and g['status']!='ended':label=('我已自主接受师徒关系，仍独立决定行为。' if g['status']=='accepted' else '我已自主拒绝师徒邀请。')
                    i+=1;_fact(out,seq,i,t,'domain_disciple_response',viewer,label,9)
                w=row.get('world') or {};old=prev_world or {}
                for a,oldbusy in (old.get('busy') or {}).items():
                    if viewer is not None and a!=viewer:continue
                    dest=oldbusy.get('destination')
                    if oldbusy.get('until',10**20)<=t and w.get('positions',{}).get(a)==dest:
                        i+=1;_fact(out,seq,i,t,'arrival',a,f'{_name(root,a,viewer)}到达了{_place(root,dest)}。',4)
                civ=row.get('civilization') or {}
                for h in civ.get('innovation_history',[]):
                    if h.get('time')!=t:continue
                    a=h.get('actor')
                    if viewer is not None and a!=viewer:continue
                    if not any(r.get('actor')==a and r.get('status')=='accepted' and r.get('action',{}).get('kind')=='civ_experiment' and r['action'].get('topic')==h.get('topic') for r in row.get('results',[])):continue
                    i+=1;_fact(out,seq,i,t,'innovation_result',a,f'{_name(root,a,viewer)}关于{_short(RESOURCE_LABELS.get(h.get("topic"),h.get("topic","未命名")))}的实验'+('通过验证，结果成为其知识。' if h.get('success') else '没有达到验证门槛。'),8)
                for e in civ.get('events',[]):
                    if e.get('kind')!='practice_result' or e.get('seq',0)<=prev_event_count or (viewer is not None and e.get('actor')!=viewer):continue
                    a=e['actor'];topic=_short(RESOURCE_LABELS.get(e.get('topic'),e.get('topic','技术')))
                    status=e.get('status');label={'stage_reached':'达到本次阶段门槛','stage_met_elsewhere':'实际已有知识已达到该阶段，本次未额外增加理解度','progress':'实际理解度有所增长','blocked':'未达到修习条件，没有新的技能增益','cancelled':'中止，没有新的技能增益'}.get(status,'完成结算')
                    i+=1;_fact(out,seq,i,t,'practice_result',a,f'{_name(root,a,viewer)}的{topic}修习：{label}；理解度 {e.get("before")} → {e.get("after")}。',8)
                if viewer is None:
                    for e in civ.get('events',[]):
                        if e.get('seq',0)<=prev_event_count:continue
                        if e.get('kind')=='environment_transfer':
                            i+=1;_fact(out,seq,i,t,'environment',None,f'{_place(root,e.get("place"))}的储备转入了{e.get("amount")}单位{RESOURCE_LABELS.get(e.get("resource"),e.get("resource"))}。',2)
                    for e in civ.get('organization_history',[]):
                        if e in prev_org or e.get('time')!=t or e.get('event') not in ('formed','rule_changed','dissolved'):continue
                        label={'formed':'实际成立','rule_changed':'实际通过规则变更','dissolved':'实际解散'}[e['event']]
                        i+=1;_fact(out,seq,i,t,'organization',e.get('actor'),f'组织{_short(e.get("group"))}{label}。',8)
            prev_world=row.get('world',prev_world)
        elif kind=='civ_org_migration' and seq>after:
            r=row.get('receipt') or {}
            if viewer==r.get('owner') and viewer is not None:
                i+=1;_fact(out,seq,i,t,'civ_org_migration',viewer,f'原档中的组织「{_short(r["name"])}」已按明确确认名单登记为实际运行组织，共{r["operational_member_count"]}位具名成员。不是新成立或新入宗；没有发放历史奖励或凭空转移金库。',9)
        elif kind=='domain_disciple' and seq>after:
            g=row.get('receipt') or {}
            if viewer in (g.get('master'),g.get('target')) and viewer is not None:
                if g['status']=='pending':label=('我已提出收徒邀请，对方尚未决定。' if viewer==g['master'] else '收到收徒邀请，仍可自主接受或拒绝。')
                else:label=('我已取消尚未回应的收徒邀请。' if viewer==g['master'] else '对方已经取消收徒邀请。')
                i+=1;_fact(out,seq,i,t,'domain_disciple',viewer,label,8)
        elif kind=='domain_gift' and seq>after:
            g=row.get('receipt') or {}
            if viewer in (g.get('sender'),g.get('target')) and viewer is not None:
                item=f"{_short(g['label'])} ×{g['quantity']}"
                if g['status']=='pending':sentence=('已实际提出赠礼，物品暂锁待对方自主决定：' if viewer==g['sender'] else '收到一份实际的赠礼邀请，尚未决定是否接受：')+item+'。尚未完成交付。'
                else:sentence=('我已取消待回应赠礼，物品恢复：' if viewer==g['sender'] else '对方取消了待回应赠礼：')+item+'。没有完成交付。'
                i+=1;_fact(out,seq,i,t,'domain_gift',viewer,sentence,8)
        elif kind=='actor_spawn':
            x=row.get('spawn') or {};a=x.get('id');owner=x.get('owner');profile=x.get('profile') or {}
            # Dynamic names become known only to the actual authorized
            # observer and newly arrived actor; no private template prose.
            if isinstance(a,str) and isinstance(profile.get('name'),str):
                root['actors'][a]={'name':profile['name']};root['_spawn_names'][a]=profile['name'];root['_spawn_owners'][a]=(owner,a)
                if seq>after and (viewer is None or viewer in (owner,a)):
                    position=_place(root,x.get('place'))
                    sentence=(f'我实际到达了{position}。' if viewer==a else f'{_short(profile["name"])}实际到达了{position}；尚未因此加入任何组织或承诺效忠。')
                    i+=1;_fact(out,seq,i,t,'actor_spawn',a,sentence,9)
                    if viewer==owner:
                        actual_seed=seed_at(root) or {};receipt=row.get('receipt') or {};costs=[]
                        for change in receipt.get('changes',[]):
                            if change.get('target')!='balances':continue
                            prop=actual_seed.get('balances',{}).get(change.get('key'),{})
                            if isinstance(prop.get('label'),str):
                                costs.append(f'{prop["label"]}：{change.get("before")} → {change.get("after")}')
                        if costs:
                            i+=1;_fact(out,seq,i,t,'domain_receipt',owner,'本次实际召唤已结算费用：'+'；'.join(costs)+'。',8)
        elif kind=='domain_rule_config' and seq>after:
            # An owner-confirmed configuration is an out-of-world setting,
            # not a reward, gift, arrival or NPC decision. Do not inspect or
            # pass the author draft/candidate/private future actor profile.
            r=row.get('receipt') or {};owner=r.get('actor');operation=r.get('operation')
            if viewer is not None and viewer==owner and r.get('revision')==seq and operation in ('add','replace_unexecuted','enable_gifts','amend_gift_policy'):
                verb={'add':'新增','replace_unexecuted':'替换尚未执行的','enable_gifts':'开启赠礼许可并设置','amend_gift_policy':'调整赠礼许可对应的'}[operation]
                i+=1;_fact(out,seq,i,t,'domain_rule_configured',viewer,f'你已确认{verb}一条领域规则；有限储备按实际设置更新，规则尚未触发，也未领取奖励。',8)
                out[-1]['config_operation']=operation
        elif kind=='domain_tx' and seq>after:
            from domain_ledger import seed_at
            seed=seed_at(root);r=row.get('receipt') or {}
            if seed and viewer==seed.get('owner') and r.get('revision')==seq:
                fields=[]
                for change in r.get('changes',[]):
                    table=seed.get(change.get('target'),{});prop=table.get(change.get('key'),{})
                    if isinstance(prop,dict) and isinstance(prop.get('label'),str):
                        fields.append(f'{prop["label"]}：{change.get("before")} → {change.get("after")}')
                if fields:
                    i+=1;_fact(out,seq,i,t,'domain_receipt',viewer,f'{_name(root,viewer,viewer)}的已确认规则「{_short(r.get("title","结算"))}」实际结算：'+ '；'.join(fields)+'。',8)
        elif kind=='civ_upgrade' and seq>after:
            sentence=_system_use_fact(root,row,seq,viewer)
            if sentence is not None:
                i+=1;_fact(out,seq,i,t,'system_use',viewer,sentence,8)
        elif kind=='civ_shock' and seq>after and viewer is None:
            i+=1;_fact(out,seq,i,t,'resource_shock',None,f'{_place(root,row.get("place"))}的{RESOURCE_LABELS.get(row.get("resource"),row.get("resource"))}库存明确减少了{row.get("amount")}单位。',8)
        if 'civilization' in row:
            prev_event_count=row['civilization'].get('event_count',prev_event_count);prev_org=row['civilization'].get('organization_history',prev_org)
    return {'mode':mode,'actor':viewer,'after':after,'through':n,'source_hash':digest(rows[:n]),'facts':out}
def select(bundle,limit=20,plan=None):
    facts=bundle['facts'];byid={f['id']:f for f in facts}
    if type(limit) is not int or not 1<=limit<=100:raise ValueError('invalid selection limit')
    if plan is not None:
        if not isinstance(plan,dict) or set(plan)!={'event_ids'} or not isinstance(plan['event_ids'],list):raise ValueError('selection plan must contain only event_ids')
        ids=plan['event_ids']
        if len(ids)>limit or any(not isinstance(i,str) or i not in byid for i in ids) or len(set(ids))!=len(ids):raise ValueError('unknown or duplicate source event')
        return [byid[i] for i in ids]
    meaningful=[f for f in facts if f['weight']>=3];candidates=meaningful or [f for f in facts if f['weight']>=2 and f['kind']!='opening']
    if not candidates:return []
    if bundle['after']==0:
        openings=[f for f in facts if f['kind']=='opening'][:min(1,limit//3)]
    else:openings=[]
    picks=sorted(candidates,key=lambda f:(-f['weight'],f['seq'],f['index']))[:limit-len(openings)]
    return sorted(openings+picks,key=lambda f:(f['seq'],f['index']))
def render(bundle,title='未命名作品',chapter=1,limit=20,plan=None):
    if type(chapter) is not int or chapter<1:raise ValueError('invalid chapter number')
    chosen=select(bundle,limit,plan)
    if not chosen:return {'status':'insufficient','reason':'新增已确认素材不足，请继续推进世界。','after':bundle['after'],'through':bundle['after'],'requested_through':bundle['through'],'mode':bundle['mode'],'actor':bundle['actor'],'facts':[],'markdown':'','text':'','summary':''}
    header=f'第{chapter}章　{_short(title)}';lines=[];last_time=None;paragraph=[]
    for f in chosen:
        if f['time']!=last_time:
            if paragraph:lines.extend([''.join(paragraph),'']);paragraph=[]
            lines.append(f'【{_time(f["time"])}】');last_time=f['time']
        sentence=f['sentence'];cite=f'〔{f["id"]}〕'
        if 'quote' in f:sentence+='「'+f['quote']+'」'
        paragraph.append(sentence+cite)
        if 'quote' in f:lines.extend([''.join(paragraph),'']);paragraph=[]
    if paragraph:lines.append(''.join(paragraph))
    md='# '+header+'\n\n'+'\n'.join(lines)+'\n'
    counts={}
    for f in chosen:counts[f['kind']]=counts.get(f['kind'],0)+1
    summary=f'本章取材于{len(chosen)}条实际可观察事件，时间从{_time(min(f["time"] for f in chosen))}至{_time(max(f["time"] for f in chosen))}。事件分类：'+ '，'.join(f'{k}×{v}' for k,v in counts.items())+'。叙事压缩了未选中的日常，未补写不存在的动作、对话或内心。'
    return {'status':'ok','renderer':'deterministic_factual_CN','literary_quality':'规则化事实叙事初稿，可供文学编辑；不宣称等同成熟文学模型','title':header,'chapter':chapter,'mode':bundle['mode'],'actor':bundle['actor'],'after':bundle['after'],'through':bundle['through'],'source_hash':bundle['source_hash'],'source_refs':[f['id'] for f in chosen],'facts':deepcopy(chosen),'summary':summary,'markdown':md,'text':header+'\n\n'+'\n'.join(lines)+'\n'}
class ChapterLedger:
    def __init__(self,path):self.path=Path(path)
    def load(self):return json.loads(self.path.read_text(encoding='utf-8')) if self.path.exists() else {'version':1,'scopes':{}}
    def _write(self,value):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=self.path.parent,delete=False) as f:
            name=f.name;json.dump(value,f,ensure_ascii=False,indent=2);f.flush();os.fsync(f.fileno())
        os.replace(name,self.path)
    @staticmethod
    def scope(mode,actor):return 'god' if mode=='god' else 'actor:'+str(actor)
    def list(self,mode='god',actor=None):
        d=self.load()['scopes'].get(self.scope(mode,actor),{});return deepcopy(d.get('chapters',[]))
    def bundle(self,kernel,mode='god',actor=None,limit=20,through=None):
        current=self.list(mode,actor);rows=kernel.records();after=0
        if current:
            old=current[-1];after=old['through']
            if after>len(rows) or digest(rows[:after])!=old['source_hash']:raise ValueError('world history diverged; create a new chapter ledger for branch')
        bundle=collect(kernel,mode,actor,after,through)
        meaningful=[f for f in bundle['facts'] if f['weight']>=3]
        if through is None and len(meaningful)>limit*2:
            bundle=collect(kernel,mode,actor,after,meaningful[limit*2-1]['seq'])
        return bundle
    def generate(self,kernel,title='未命名作品',mode='god',actor=None,limit=20,through=None,plan=None):
        value=self.load();key=self.scope(mode,actor);scope=value['scopes'].setdefault(key,{'cursor':0,'chapters':[]})
        bundle=self.bundle(kernel,mode,actor,limit,through)
        result=render(bundle,title,chapter=len(scope['chapters'])+1,limit=limit,plan=plan)
        if result['status']=='ok':
            scope['chapters'].append(result);scope['cursor']=result['through'];self._write(value)
        return result
def export(chapter,fmt='md'):
    if fmt=='json':return json.dumps(chapter,ensure_ascii=False,indent=2)
    if fmt in ('md','markdown'):return chapter.get('markdown','')
    if fmt=='txt':return chapter.get('text','')
    raise ValueError('unsupported export format')
def validate_literary_draft(chapter,model):
    """Only provenance format checked, semantic fidelity still requires review. Never canonical."""
    if not isinstance(model,dict) or set(model)!={'paragraphs'} or not isinstance(model['paragraphs'],list):raise ValueError('invalid draft structure')
    allowed={f['id']:f for f in chapter.get('facts',[])};paragraphs=[]
    for p in model['paragraphs']:
        if not isinstance(p,dict) or set(p)!={'refs','text'} or not isinstance(p['refs'],list) or not p['refs'] or any(not isinstance(i,str) or i not in allowed for i in p['refs']) or not isinstance(p['text'],str) or not p['text'].strip() or len(p['text'])>3000:raise ValueError('draft has unknown event source or invalid paragraph')
        for i in p['refs']:
            if allowed[i].get('quote') and allowed[i]['quote'] not in p['text']:raise ValueError('draft changed or omitted original quote')
        paragraphs.append({'refs':deepcopy(p['refs']),'text':p['text']})
    if not paragraphs:raise ValueError('empty draft')
    return {'status':'model_draft_requires_review','canonical':False,'warning':'仅校验引用与原话，未经语义审读，不保证所有表述均真实；永不写回世界内核。','paragraphs':paragraphs,'markdown':'\n\n'.join(p['text']+'〔'+','.join(p['refs'])+'〕' for p in paragraphs)}
