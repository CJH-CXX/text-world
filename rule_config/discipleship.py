"""Author-confirmed V5 migration candidate. No direct mutation or enrollment.

Imported aggregate disciple counts and historical prose/fields remain facts
in their original source, not evidence of a newly accepted V5 invitation.
"""
from copy import deepcopy
import domain_ledger as ledger

VERSION='TW-domain-5'
OPERATION='enable_discipleship'

def owner_options(state,s):
    c=state.get('civilization',{});owner=s['owner']
    groups=[{'id':k,'label':v.get('label') or v.get('name') or k,'member_count':len(v.get('members',{}))}
            for k,v in c.get('groups',{}).items() if v.get('status')=='active' and v.get('founder')==owner and owner in v.get('members',{})]
    qualifications=[{'kind':'domain_attribute','key':k,'label':a['label'],'current':a['value']}
                    for k,a in s['attributes'].items() if ledger.key(k) and a.get('type') in ('integer','number') and type(a.get('value')) in (int,float)]
    qualifications.extend({'kind':'knowledge','key':k,'label':k,'current':v['understanding']}
                          for k,v in c.get('knowledge',{}).get(owner,{}).items() if ledger.key(k) and isinstance(v,dict) and type(v.get('understanding')) is int)
    # No raw source master labels or private NPC attributes. Only active
    # groups founded by this real owner and the owner's actual qualifications.
    blockers=[{'id':r['id'],'title':r['title'],'kind':r['trigger']['kind']}
              for r in s['rules'] if r['trigger']['kind'] in ('direct_gift','cultivation_feedback') and r['trigger'].get('direct_attribute')!='registered_disciple']
    return {'current_policy':deepcopy(s.get('discipleship_policy')),
            'groups':groups,'qualifications':qualifications,'legacy_rule_blockers':blockers,
            'requires_gift_policy':s['schema'] not in ('TW-domain-4',VERSION),
            'can_propose':s['schema']!=VERSION and bool(groups) and bool(qualifications) and not blockers}

def candidate(state,rows,s,tip,actor,rev,draft,result,source):
    # Import locally to avoid a cycle and keep old candidate logic unchanged.
    from .preview import need,ConfigError,SCHEMA
    from domain_disciples import validate_policy
    from domain_gifts import validate_policy as validate_gifts
    need(s['schema']!=VERSION,'already_discipleship','operation','已启用真实师徒许可；不能重新设置来清空既有邀约或绑定。')
    need(draft.get('operation',OPERATION)==OPERATION,'invalid_operation','operation','只有明确开启真实收徒机制，不自动替换或重置已有关系。')
    need('definition' not in draft and not draft.get('funding'),'invalid_policy','funding','开启收徒只登记许可，不得扣除库存、创建资源或奖励。')
    f=draft.get('fields',{});required={'group','max_pending','max_disciples','qualification'}
    allowed=required|({'gift_policy'} if s['schema'] not in ('TW-domain-4',VERSION) else set())
    need(isinstance(f,dict) and set(f)<=allowed,'invalid_policy','fields','仅填写组织、两项收徒上限、已知资格；旧V1–3另需明确赠礼上限。V4保持原赠礼设置。')
    labels={'group':'实际已成立、由玩家担任founder并仍是成员的组织','max_pending':'同时待回应邀约上限（1—32）','max_disciples':'最大实际亲传人数（1—64）','qualification':'知晓的数值属性或真实知识课程及最低资格','gift_policy':'V1—3需明确现有赠礼许可两项上限，不默认猜测'}
    missing=[{'field':'fields.'+k,'label':labels[k]} for k in sorted(allowed) if f.get(k) is None]
    if isinstance(f.get('qualification'),dict):
        for k,label in (('kind','资格类型：已知数值属性或实际知识'),('key','真实属性/知识字段'),('minimum','明确正整数最低资格')):
            if f['qualification'].get(k) is None:missing.append({'field':'fields.qualification.'+k,'label':label})
    if isinstance(f.get('gift_policy'),dict):
        for k,label in (('max_pending','同时待回应赠礼上限（1—32）'),('max_quantity','单次赠礼上限（1—1000）')):
            if f['gift_policy'].get(k) is None:missing.append({'field':'fields.gift_policy.'+k,'label':label})
    if missing:result.update(missing_fields=missing,source=source);return result
    o=owner_options(state,s)
    need(not o['legacy_rule_blockers'],'legacy_direct_rule_conflict','fields','当前存在旧版明文字段直接返还规则：'+', '.join(r['id'] for r in o['legacy_rule_blockers'][:20])+'。V5仅认可实际独立接受凭证；不会改写、禁用或删除旧规则及历史。本次无法安全升级。')
    p={k:deepcopy(f[k]) for k in sorted(required)}
    gift=deepcopy(s['gift_policy'] if s['schema']=='TW-domain-4' else f['gift_policy'])
    try:
        validate_gifts(gift)
        validate_policy(p,s)
    except (ValueError,TypeError,KeyError,AttributeError):
        raise ConfigError('invalid_discipleship_policy','fields','请核对明确上限、资格类型和最低正整数。文字境界、未知数值不能换算为资格；知识阈值限1—1000。') from None
    group=next((g for g in o['groups'] if g['id']==p['group']),None)
    need(group is not None,'founder_group_unconfirmed','fields.group','未找到玩家真实创立、仍为成员且有效的组织。原文中的宗门或聚合弟子人数不足以确认权限。')
    q=p['qualification']
    val=next((x for x in o['qualifications'] if x['kind']==q['kind'] and x['key']==q['key']),None)
    need(val is not None,'qualification_unconfirmed','fields.qualification','该资格未找到实际本人已知数值或真实M9课程；不根据境界名推算。')
    seed={k:deepcopy(s[k]) for k in ('owner','attributes','entities','rules','inventory','balances')}
    seed.update(schema=VERSION,reserves=deepcopy(s.get('reserves',{})),gift_policy=gift,discipleship_policy=p)
    try:ledger.validate_seed(seed)
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError,RecursionError):
        raise ConfigError('v5_incompatible_seed','fields','现有领域规则无法不改写地兼容V5，已拒绝升级，全部旧资产和历史保持。') from None
    c={'schema':SCHEMA,'operation':OPERATION,'base_schema':s['schema'],'target_schema':VERSION,
       'base_revision':rev,'base_tip':tip[1],'state_digest':ledger.digest(s),'owner':actor,
       'source_id':draft.get('source_id'),'source_digest':ledger.digest(source) if source else None,
       'rule':None,'discipleship_policy':p,'gift_policy':gift,'funding_transfers':[],'reserves':[],
       'draft_sha256':ledger.digest(draft),'requires_author_confirmation':True}
    c['candidate_sha256']=ledger.digest(c)
    result.update(status='awaiting_author_confirmation',ready_for_confirmation=True,candidate=c,source=source)
    result['notes'].extend([
        '只开启真实收徒许可，不新增成员、人物、亲传关系、资金、修为或奖励；所有NPC必须独立接受邀约。',
        '旧原文亲传关系、历史统计与凭证保留，不迁成新的已接受记录。未产生V5凭证时活跃绑定数从0开始。',
        '保留已有实际赠礼许可和所有锁定资产；V1—3按本次明确数值开启赠礼许可。'])
    if val['current']<q['minimum']:result['notes'].append('当前确认资格尚不满足最低值；许可登记后仍不能发出有效邀请。')
    return result
