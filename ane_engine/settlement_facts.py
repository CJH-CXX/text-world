"""Read only the participant-visible parts of already verified domain receipts.

No proposal, gift invitation or configuration command is a grant of assets.
Raw offer identifiers, command/draft/candidate, unrelated profiles, and
recipient account totals never enter the literary packet.
"""
from copy import deepcopy

GIFT_KINDS={'domain_gift','domain_gift_response'}
CONFIG_KIND='domain_rule_configured'
ADMIN_KINDS=frozenset((CONFIG_KIND,'civ_org_migration'))
STATUSES={'pending','accepted','rejected','cancelled','returned','configured','ended','rewarded','credited','training_started','training_completed','training_interrupted','registered'}
_RESPONSE_SCHEMA='TW-gift-response-1'
_OFFER_SCHEMA='TW-gift-receipt-1'
_CONF_SCHEMA='textworld.domain-rule-config-event/1'

def _participant(g,viewer):
    if not isinstance(g,dict) or viewer is None or viewer not in (g.get('sender'),g.get('target')):return None
    return 'sender' if viewer==g['sender'] else 'recipient'

def _gift(g,viewer,statuses,schema):
    side=_participant(g,viewer)
    if side is None or g.get('schema')!=schema or g.get('status') not in statuses:return None
    label=g.get('label');quantity=g.get('quantity')
    if not isinstance(label,str) or not label.strip() or type(quantity)is not int or not 1<=quantity<=1000:return None
    return {'kind':'gift','status':g['status'],'side':side,'label':label[:120],'quantity':quantity}

def _same_status_text(s,info):
    # Stable collector text is an additional check, not evidence by itself.
    directional={
        ('pending','sender'):'已实际提出赠礼，物品暂锁待对方自主决定：',
        ('pending','recipient'):'收到一份实际的赠礼邀请，尚未决定是否接受：',
        ('cancelled','sender'):'我已取消待回应赠礼，物品恢复：',
        ('cancelled','recipient'):'对方取消了待回应赠礼：',
        ('accepted','sender'):'对方已自主接受赠礼，锁定物品实际转交：',
        ('accepted','recipient'):'我已自主接受并实际取得赠礼：',
        ('rejected','sender'):'对方已自主拒绝赠礼，锁定库存已恢复：',
        ('rejected','recipient'):'我已自主拒绝赠礼，没有取得：',
    }
    prefix=directional[(info['status'],info['side'])]
    suffix={'pending':'尚未完成交付。','cancelled':'没有完成交付。'}.get(info['status'],'')
    return s==f"{prefix}{info['label']} ×{info['quantity']}。{suffix}" 

def _config(row,seq,viewer):
    if row.get('kind')!='domain_rule_config' or row.get('version')!=_CONF_SCHEMA or viewer is None:return None
    r=row.get('receipt')
    if not isinstance(r,dict) or r.get('actor')!=viewer or r.get('revision')!=seq or r.get('operation') not in ('add','replace_unexecuted','enable_gifts','amend_gift_policy','enable_discipleship') or not isinstance(r.get('changes'),list):return None
    operation=r['operation']
    # Only receipt fields; never access title, command, draft or candidate.
    text='已确认'+{'add':'新增一条领域规则','replace_unexecuted':'替换尚未执行的一条领域规则','enable_gifts':'开启领域赠礼许可并设置明确上限','amend_gift_policy':'调整领域赠礼许可上限','enable_discipleship':'开启收徒许可并登记明确资格与上限'}[operation]+'；'
    if r['changes']:text+='本人资产按确认设置转入有限专用储备（账本内调整）；'
    if operation=='enable_discipleship':text+='此许可尚未提出实际收徒邀请或登记师徒关系；'
    text+='规则尚未触发，也未发放奖励。'
    return {'id':f'E{seq}.1','seq':seq,'index':1,'time':row.get('time',0),'kind':CONFIG_KIND,'actor':viewer,
            'sentence':text,'weight':4,'config_operation':operation,
            'settlement':{'kind':'configuration','status':'configured','operation':operation,'funded':bool(r['changes'])},
            'locator':{'row':seq,'source':'verified_domain_configuration_receipt','ref':f'E{seq}.1'}}

def augment_settlement_facts(rows,facts,viewer,after,through):
    """Apply only to facts sourced from the verified engine collector.
    Config receipts can be rendered deterministically even before its
    optional collector adapter is wired. No arbitrary commands run here.
    """
    out=[];seen_configs=set()
    if viewer is None:
        # No private gift or configuration facts in unbound overview.
        return [deepcopy(f) for f in facts if f.get('kind') not in GIFT_KINDS|{CONFIG_KIND}]
    for f in facts:
        q=deepcopy(f);seq=f.get('seq')
        if type(seq)is not int or not 1<=seq<=through or seq>len(rows):continue
        row=rows[seq-1]
        if q.get('kind')==CONFIG_KIND:
            config=_config(row,seq,viewer)
            if config is not None:out.append(config);seen_configs.add(seq)
            continue
        if q.get('kind')=='domain_gift':
            info=_gift(row.get('receipt'),viewer,{'pending','cancelled'},_OFFER_SCHEMA) if row.get('kind')=='domain_gift' and (row.get('receipt') or {}).get('revision')==seq else None
            if info is None or not _same_status_text(q['sentence'],info):continue
            q['settlement']=info
            q['locator']={'row':seq,'source':'verified_domain_gift_receipt','ref':q['id']}
        elif q.get('kind')=='domain_gift_response':
            matches=[]
            if row.get('kind')=='batch':
                for i,r in enumerate(row.get('domain_gift_receipts',[]),1):
                    info=_gift(r,viewer,{'accepted','rejected'},_RESPONSE_SCHEMA)
                    if info is not None and _same_status_text(q['sentence'],info):matches.append((i,info))
            if not matches:continue
            # In the rare case identical offers produce identical public
            # status/label/quantity, retain the collector's stable E reference
            # and the matching ordinals; do not guess a recipient's identity.
            q['settlement']=matches[0][1]
            q['locator']={'row':seq,'source':'verified_domain_gift_response','ref':q['id'],'receipt_ordinals':[i for i,_ in matches]}
        elif q.get('kind')=='domain_receipt' and row.get('kind')=='domain_tx':
            r=row.get('receipt') or {}
            if r.get('revision')==seq and (row.get('command') or {}).get('actor')==viewer and isinstance(r.get('gift_return'),dict):
                q['settlement']={'kind':'gift_return','status':'returned','side':'sender'}
                q['locator']={'row':seq,'source':'verified_separate_gift_return_receipt','ref':q['id']}
        out.append(q)
    for seq in range(after+1,through+1):
        if seq not in seen_configs:
            config=_config(rows[seq-1],seq,viewer)
            if config is not None:out.append(config)
    return sorted(out,key=lambda f:(f['seq'],f['index']))

def settlement_notices(facts):
    """Small deterministic same-span display notices, not a whole ledger.
    Stable refs let a mobile reader deduplicate reopening and chapter replay.
    """
    out=[];seen=set()
    for f in facts:
        info=f.get('settlement')
        if not isinstance(info,dict) or info.get('status') not in STATUSES or f['id'] in seen:continue
        seen.add(f['id'])
        kind=info['kind'];status=info['status']
        if kind=='disciple':
            label={'pending':'收徒邀请待回应','accepted':'师徒关系已实际登记','rejected':'收徒邀请被拒绝','cancelled':'收徒邀请已取消','ended':'师徒登记已失效'}[status]
        else:label={'registered':'原档组织登记确认','pending':'赠礼待回应','accepted':'赠礼已接受／实际转交','rejected':'赠礼被拒绝','cancelled':'赠礼已取消','returned':'实际返还已结算','configured':'规则设置已确认','rewarded':'收徒奖励已实际结算','credited':'本人修习反馈已实际结算','training_started':'修习已开始','training_completed':'本人修习已结算','training_interrupted':'修习已中断'}[status]
        row={'ref':f['id'],'revision':f['seq'],'kind':kind,'status':status,'title':label,
             'text':f['sentence'],'reward':status in ('returned','rewarded','credited')}
        if kind=='gift':
            row.update({'label':info['label'],'quantity':info['quantity'],'side':info['side']})
        elif kind=='disciple':row.update({'counterparty':info['counterparty'],'group':info['group'],'side':info['side']})
        elif kind=='organization_migration':row.update({k:info[k] for k in ('name','operational_member_count','declared_member_count','treasury_status')})
        # Configuration notice is non-fiction administrative status, not a
        # reward card. Pending/rejection/cancel never look like a reward.
        out.append(row)
    return out
