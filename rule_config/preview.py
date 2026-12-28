"""Owner-accessible, deterministic configuration previews. Never commits a rule.

Only actual registered assets/relations/units and finite sources are admitted.
A candidate is NOT a seed replacement, live upgrade, or executable command.
The caller must obtain separate author approval and a future versioned event.
"""
from copy import deepcopy
import re,json,hashlib
import domain_ledger as ledger

SCHEMA='textworld.domain-rule-candidate/1'
KINDS={'exchange','draw','direct_gift','training','cultivation_feedback','summon','disciple_accepted'}
SCHEMAS=('TW-domain-1','TW-domain-2','TW-domain-3','TW-domain-4','TW-domain-5')
LABELS={'exchange':'有限物资兑换','draw':'有限虚拟积分抽取','direct_gift':'真实赠礼返还','training':'独立人物定时修习','cultivation_feedback':'真实修习结果返还','summon':'独立人物一次性到达','gift_policy':'开启或调整独立赠礼许可','discipleship_policy':'开启真实自主收徒许可','disciple_accepted':'真实接受师徒邀请后一次奖励'}
FIELDS={
 'discipleship_policy':{'group':'玩家实际创立并仍为成员的有效组织','max_pending':'同时待回应收徒上限','max_disciples':'最大实际亲传人数','qualification':'已知本人数字资格/真实M9知识；最低正整数'},
 'disciple_accepted':{'target':'实际独立人物','group':'已开启收徒许可的实际组织','rewards':'实际接受凭证一次性奖励；有限真实储备'},
 'gift_policy':{'max_pending':'待回应赠礼允许同时存在几份（1—32）','max_quantity':'单次赠礼数量上限（1—1000）'},
 'exchange':{'costs':'扣除什么货币、多少','rewards':'发放什么已有物资、多少'},
 'draw':{'costs':'每次抽取消耗的货币和数量','prizes':'奖品名称、明确整数权重和每项数量'},
 'direct_gift':{'item':'真实世界中实际持有的物品ID','target':'实际收礼人物ID','direct_attribute':'已经公开确认的直属关系字段','rewards':'每次实际赠礼的有限返还物资'},
 'training':{'actor':'实际独立人物','attribute':'已确认的公开数值修习属性','unit_attribute':'该属性的公开单位字段','unit':'明确单位','minutes':'实际修习分钟（15—1440）','gain':'每次完成增长值','cap':'绝对上限'},
 'cultivation_feedback':{'actor':'实际独立人物','training_rule':'对应已注册的实际修习规则ID','owner_attribute':'玩家已知数值属性','owner_unit_attribute':'玩家属性单位字段','unit':'相同的确认单位','direct_attribute':'已公开确认的直属关系字段','group':'实际玩家和人物同属的组织ID','multiplier':'明确整数返还倍率（1—100）','cap':'返还上限'},
 'summon':{'profile':'作者明确姓名、职业、独立目标、性格数据、价值与偏好','place':'玩家实际当前到达地点ID','initial_inventory':'明确初始随身物资：只能从当前地点的真实储备领取（可明确无）','costs':'一次到达确切消耗的有限虚拟货币'}
}
PROFILE_FIELDS={'name':'姓名','occupation':'身份或职业','aspirations':'至少一个独立人生目标','personality':'明确性格系数对象（可注明无额外设定）','values':'价值观列表（可明确无额外设定）','fears':'恐惧列表（可明确无额外设定）','curiosity':'好奇心0—1','prudence':'谨慎程度0—1','preferences':'偏好系数对象（可注明无额外设定）'}
TOP={'source_id','author_note','operation','id','title','kind','fields','definition','funding'}
RULE_KEYS={'id','title','source','trigger','conditions','effects','once'}

def _error(code,path,message):return {'code':code,'field':path,'message':message}
class ConfigError(ValueError):
    def __init__(self,code,path,message):self.info=_error(code,path,message);super().__init__(message)

def need(ok,code,path,msg):
    if not ok:raise ConfigError(code,path,msg)

def _base_response():
    return {'schema':SCHEMA,'ready_for_confirmation':False,'can_commit':False,'status':'needs_input','committed':False,'uses_model':False,'candidate':None,'missing_fields':[],'errors':[],'notes':[], 'commit_blocker':'候选尚未完整验证和确认。不能直接修改旧根或历史事件。'}

def _bounded(v,depth=0):
    need(depth<=16,'invalid_input','draft','字段嵌套过深。')
    if isinstance(v,dict):
        need(len(v)<=128 and all(isinstance(k,str) and len(k)<=120 for k in v),'invalid_input','draft','字段集合无效或过大。')
        for x in v.values():_bounded(x,depth+1)
    elif isinstance(v,list):
        need(len(v)<=128,'invalid_input','draft','列表过长。')
        for x in v:_bounded(x,depth+1)
    else:need(ledger.scalar(v) and (not isinstance(v,str) or len(v)<=4000),'invalid_input','draft','内容为空以外的无效类型、非法数字或过长文本。')

def _snapshot(kernel,actor,rev):
    # Verification is read only. Capture tip before and after all reads to
    # avoid presenting a candidate for mixed/concurrently changed snapshots.
    tip=kernel.db.execute('SELECT seq,hash FROM log ORDER BY seq DESC LIMIT 1').fetchone()
    need(tip is not None,'no_world','world','没有已初始化的世界。')
    need(type(rev)is int and rev==tip[0],'stale_revision','revision','世界已变化，请重新读取规则和资产后再预览。')
    state=kernel.verify();rows=kernel.records();s=state.get('domain')
    need(isinstance(s,dict),'no_domain','world','此世界没有已确认的领域账本。不会自动创建系统或资产。')
    need(actor==s.get('owner'),'forbidden','actor','只有此世界确认的系统所有者可以配置规则。')
    need(s.get('schema') in SCHEMAS,'unknown_version','world','当前领域账本版本不受支持。')
    need(len(rows)==rev and kernel.db.execute('SELECT seq,hash FROM log ORDER BY seq DESC LIMIT 1').fetchone()==tip,'stale_revision','revision','世界已变化，请重新预览。')
    return state,rows,s,tip

def _assets(s,rows):
    out={}
    # Imported author-marked gift reservations are not free spare stock.
    # No implicit release: a future committed reservation event is required.
    portable=(rows[0].get('textworld_genesis') or {}).get('portable_world',{}).get('portable',{})
    reserved={x['id']:x for x in portable.get('inventory',[]) if x.get('owner')==s['owner']}
    for scope in ('balances','inventory'):
        for k,a in s[scope].items():
            rid=scope+':'+k;reserve=s.get('reserves',{}).get(rid)
            mark=reserved.get(k,{}) if scope=='inventory' else {}
            held=mark.get('reserved_quantity');all_reserved=mark.get('reserved_flag') is True and held is None
            free=None if a['amount'] is None else 0 if all_reserved else max(0,a['amount']-(held or 0))
            out[rid]={'id':rid,'label':a['label'],'kind':scope,'owned':a['amount'], 'quantity_known':a['amount'] is not None,
                      'reserved_quantity':held,'reserved_all':all_reserved,'fundable':free,
                      'reserve':reserve['amount'] if reserve is not None else None,'reserve_registered':reserve is not None}
    return out

def _hints(text):
    # Hints only. A prohibition such as "赠礼不自动返还" does not configure
    # direct_gift. A sentence may match any number of hints; no mechanism or
    # amount is selected based on them.
    terms={'exchange':('兑换','商城'),'draw':('抽奖','抽取','奖池'),'direct_gift':('赠礼','赠送','返还'),
           'training':('修习','修炼'),'cultivation_feedback':('修为返还','修习反馈','修炼反馈','修为反馈'),'summon':('召唤','召来','招募')}
    return [k for k,words in terms.items() if any(w in text for w in words)]

def _source_facts(text,assets):
    # Parse only a deliberately narrow, fully specified one-line sentence
    # grammar. Label resolution must be exact and unambiguous. No generic
    # prose multiplier/probability/condition is converted into machine rules.
    m=re.fullmatch(r'\s*(?:每次)?(?:消耗|支付|花费)\s*([1-9][0-9]{0,11})\s*(.+?)[，,；;]\s*(?:获得|兑换为|换取)\s*([1-9][0-9]{0,11})\s*(?:份|个|枚|块|件)?\s*(.+?)\s*[。！!]?\s*',text)
    if not m:return []
    money=[a for a in assets.values() if a['kind']=='balances' and a['label']==m.group(2).strip()]
    reward=[a for a in assets.values() if a['label']==m.group(4).strip()]
    if len(money)!=1 or len(reward)!=1:return []
    return [{'field':'costs','asset':money[0]['id'],'quantity':int(m.group(1)),'source_span':m.group(0),'status':'explicit_source_needs_confirmation'},
            {'field':'rewards','asset':reward[0]['id'],'quantity':int(m.group(3)),'source_span':m.group(0),'status':'explicit_source_needs_confirmation'}]

def _sources(rows,assets):
    ext=(rows[0].get('textworld_genesis') or {}).get('portable_world')
    if not isinstance(ext,dict):return []
    from portable_engine import verify_root_extension
    try:verify_root_extension(ext)
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError,RecursionError):raise ConfigError('source_integrity','source_id','迁移来源验证失败，不能从原描述创建候选。') from None
    out=[]
    for i,r in enumerate(ext['portable']['rules']):
        if not isinstance(r,dict) or not isinstance(r.get('text'),str):continue
        body=r['text'];path=r.get('source_path') or f'/rules/{i}'
        ident='src_'+ledger.digest([ext['source_digest'],path,body,r.get('kind')])[:24]
        hint=_hints(body)
        facts=_source_facts(body,assets) if r.get('execution')=='not_implemented' and r.get('kind')!='narrative_preference' else []
        out.append({'id':ident,'source_path':path,'description':body[:4000],'source_kind':r.get('kind'),'execution_status':r.get('execution'),'kind_hints':hint,'determinate_fields':facts,'auto_enabled':False})
    return out

def _author_relationships(s,rows,aid):
    # The owner authored the original checkpoint. Only exact, explicit binding
    # fields already supplied in that source may be used; never infer from a
    # character role or expose unrelated private data.
    p=(rows[0].get('textworld_genesis') or {}).get('portable_world',{}).get('portable',{})
    source=next((x for x in p.get('characters',[]) if x['id']==aid),None)
    attrs=s['entities'].get(aid,{}).get('attributes',{});out=[]
    if isinstance(source,dict):
        from portable_engine.portable import IDENT,_id
        for raw,val in source.get('attributes',{}).items():
            # A generic field equal to 'a' is not a master relationship.
            if raw not in ('master','master_id','direct_master','teacher','teacher_id','师尊','师父','师父ID','直属师父'):continue
            key=raw if IDENT.fullmatch(raw) else _id('attr',raw)
            if val==s['owner'] and attrs.get(key,{}).get('type')=='text' and attrs[key]['value']==s['owner']:
                out.append({'key':key,'label':attrs[key]['label'],'source':'author_confirmed_original_binding'})
    return out

def _public_entities(s,actual,rows):
    out=[]
    for aid,e in s['entities'].items():
        if e['kind']!='character' or aid not in actual or aid==s['owner']:continue
        attrs={k:deepcopy(v) for k,v in e['attributes'].items() if v['scope']=='public'}
        # Only already-public field labels/types/values; do not reveal any
        # actor-private field name, relationship, motives, reserves or status.
        links=_author_relationships(s,rows,aid)
        if attrs or links:out.append({'id':aid,'label':e['label'],'attributes':attrs,'author_confirmed_relationships':links})
    return out

def _group_choices(state,owner):
    return [{'id':k,'label':v.get('label') or v.get('name') or k} for k,v in state.get('civilization',{}).get('groups',{}).items() if owner in v.get('members',{})]

def inspect_sources(kernel,actor,expected_revision):
    try:
        state,rows,s,tip=_snapshot(kernel,actor,expected_revision);assets=_assets(s,rows)
        source=_sources(rows,assets);w=state.get('world',{});place=w.get('positions',{}).get(actor) if actor not in w.get('busy',{}) else None
        place_label=w.get('places',{}).get(place,{}).get('label') if place is not None else None
        from engine.narrative import RESOURCE_LABELS
        actual_supply=state.get('civilization',{}).get('reserves',{}).get(place,{}) if place is not None else {}
        arrival=[{'id':k,'label':RESOURCE_LABELS.get(k,k),'available':n} for k,n in actual_supply.items() if k!='tw_merit' and type(n)is int and n>0]
        audit=[{k:deepcopy(r[k]) for k in ('revision','rule_id','operation','source_id','from_schema','to_schema','changes')} for r in s.get('config_receipts',[])[-20:]]
        item_choices=[{'id':k,'label':v.get('label') or v.get('name') or k} for k,v in state.get('world',{}).get('items',{}).items() if v.get('owner')==actor]
        kinds=[{'id':k,'label':LABELS[k],'fields':[{'field':n,'label':label} for n,label in FIELDS[k].items()]} for k in LABELS if k not in ('discipleship_policy','disciple_accepted')]
        from .discipleship import owner_options
        new_kinds=[{'id':k,'label':LABELS[k],'fields':[{'field':n,'label':label} for n,label in FIELDS[k].items()]} for k in (('disciple_accepted',) if s['schema']=='TW-domain-5' else ('discipleship_policy',))]
        existing=[{'id':r['id'],'title':r['title'],'kind':r['trigger']['kind'],'used':any(x['rule']==r['id'] for x in s['receipts'])} for r in s['rules']]
        need(kernel.db.execute('SELECT seq,hash FROM log ORDER BY seq DESC LIMIT 1').fetchone()==tip,'stale_revision','revision','世界已变化，请重新预览。')
        return {'schema':SCHEMA,'revision':expected_revision,'domain_schema':s['schema'],'sources':source,'assets':list(assets.values()),'owner_attributes':deepcopy(s['attributes']),
                'entities':_public_entities(s,state['actors'],rows),'current_place':place,'current_place_label':place_label,'arrival_supply_options':arrival,'configuration_history':audit,'held_items':item_choices,'groups':_group_choices(state,actor),
                'gift_policy':deepcopy(s.get('gift_policy')),'pending_gift_count':sum(g['status']=='pending' for g in s.get('gifts',{}).values()),'kinds':kinds,'new_kinds':new_kinds,'discipleship_options':owner_options(state,s),'registered_rules':existing,'can_commit':False,'uses_model':False,'errors':[]}
    except ConfigError as exc:return {'schema':SCHEMA,'can_commit':False,'sources':[],'assets':[],'errors':[exc.info],'uses_model':False}
    except (ValueError,KeyError,TypeError,AttributeError,OverflowError,RecursionError):return {'schema':SCHEMA,'can_commit':False,'sources':[],'assets':[],'errors':[_error('invalid_state','world','领域状态未通过实际内核验证。')],'uses_model':False}

def _asset_key(asset,assets,path):
    need(isinstance(asset,str) and asset in assets,'unknown_asset',path,'请选择领域账本中已有的货币或物资；未知或未登记物资不能凭空创建。')
    need(assets[asset]['quantity_known'],'unknown_quantity',path,'该物资当前数量未知或仅有历史报告，不能转入储备或用于规则扣发。')
    return tuple(asset.split(':',1))

def _asset_rows(rows,assets,path,*,costs=False):
    need(isinstance(rows,list) and 1<=len(rows)<=12,'invalid_rows',path,'请至少填写一项、至多12项确切物资和数量。')
    out={}
    for i,r in enumerate(rows):
        p=f'{path}.{i}'
        need(isinstance(r,dict) and set(r)=={'asset','quantity'},'invalid_asset',p,'每项需要已有资产ID和正整数数量。')
        a=r['asset'];scope,k=_asset_key(a,assets,p+'.asset')
        need(not costs or scope=='balances','invalid_cost',p,'当前机制的费用只能明确扣除已有虚拟货币。')
        q=r['quantity'];need(type(q)is int and 1<=q<=ledger.LIMIT,'invalid_quantity',p+'.quantity','请输入1至有限上限的正整数数量。')
        need(a not in out,'duplicate_asset',p,'同一物资不可重复填写。');out[a]=q
    return out

def _effects(amounts,sign):
    out=[]
    for rid,n in amounts.items():
        scope,k=rid.split(':',1)
        out.extend([{'target':scope,'key':k,'amount':sign*n,'cap':None},{'target':'reserves','key':rid,'amount':-sign*n,'cap':None}])
    return out

def _conditions(rows,s,assets):
    need(isinstance(rows,list) and len(rows)<=16,'invalid_conditions','fields.conditions','条件应为最多16项明确比较，可明确无。')
    out=[]
    for i,r in enumerate(rows):
        p=f'fields.conditions.{i}';need(isinstance(r,dict) and set(r)=={'asset','op','value'},'invalid_condition',p,'每项条件需要字段、比较符与确切值。')
        a=r['asset'];op=r['op'];v=r['value'];need(isinstance(a,str) and ':' in a,'invalid_condition',p,'请选择当前已知属性或物资余额。')
        scope,k=a.split(':',1)
        if scope=='attributes':
            need(k in s['attributes'] and s['attributes'][k]['value'] is not None,'unknown_condition',p,'玩家该属性未知，不可当作0或猜测。');current=s['attributes'][k]['value']
        else:scope,k=_asset_key(a,assets,p);current=s[scope][k]['amount']
        need(op in ('eq','gte') and v is not None and ledger.scalar(v),'invalid_condition',p,'只允许明确等于或大于等于；不能填写表达式或未知值。')
        need((op=='gte' and type(v) in (int,float) and type(current) in (int,float)) or (op=='eq' and type(v)is type(current)),'condition_type',p,'比较值必须与当前字段类型一致。')
        out.append({'target':scope,'key':k,'op':op,'value':v})
    return out

def _form(draft,s,assets,source):
    kind=draft.get('kind');fields=draft.get('fields');need(isinstance(fields,dict),'missing_fields','fields','请填写当前规则的具体参数。')
    allowed=set(FIELDS[kind])|{'conditions'}
    need(set(fields)<=allowed,'unknown_field','fields','当前机制含未支持字段，不能执行任意表达式。')
    missing=[{'field':'fields.'+k,'label':v} for k,v in FIELDS[kind].items() if k not in fields or fields[k] is None]
    if kind=='summon' and isinstance(fields.get('profile'),dict):
        missing.extend({'field':'fields.profile.'+k,'label':v} for k,v in PROFILE_FIELDS.items() if k not in fields['profile'] or fields['profile'][k] is None)
    if missing:return None,missing
    id=draft.get('id');title=draft.get('title');more=[]
    if id is None:more.append({'field':'id','label':'规则唯一编号（应用可按标题生成稳定编号）'})
    if title is None:more.append({'field':'title','label':'显示名称'})
    if more:return None,more
    r={'id':id,'title':title,'source':source,'once':kind in ('summon','disciple_accepted'),'trigger':{'kind':kind},'conditions':_conditions(fields.get('conditions',[]),s,assets),'effects':[]}
    t=r['trigger']
    if kind in ('exchange','draw','summon'):
        cost=_asset_rows(fields['costs'],assets,'fields.costs',costs=True);r['effects']=_effects(cost,-1)
    if kind in ('exchange','direct_gift','disciple_accepted'):
        reward=_asset_rows(fields['rewards'],assets,'fields.rewards')
        if kind=='exchange':need(not set(cost)&set(reward),'circular_asset','fields.rewards','同一资产不能在兑换中同时扣减和发放。')
        r['effects']+=_effects(reward,1)
    if kind=='draw':
        prizes=fields['prizes'];need(isinstance(prizes,list) and 1<=len(prizes)<=64,'invalid_prizes','fields.prizes','请填写至少一个明确且有限的奖池条目。')
        t['prizes']=[];seen=set()
        for i,p in enumerate(prizes):
            path=f'fields.prizes.{i}';need(isinstance(p,dict) and set(p)=={'id','title','weight','rewards'},'missing_prize_fields',path,'每个奖项必须明确编号、名称、整数权重和物资数量；不能平均猜测概率。')
            need(ledger.key(p['id']) and p['id'] not in seen and ledger.txt(p['title']),'invalid_prize',path,'奖项编号须唯一且有明确名称。');seen.add(p['id'])
            need(type(p['weight'])is int and 1<=p['weight']<=10**9,'invalid_weight',path+'.weight','请输入明确的正整数权重，不能根据“高级/稀有”自动估计。')
            t['prizes'].append({'id':p['id'],'title':p['title'],'weight':p['weight'],'effects':_effects(_asset_rows(p['rewards'],assets,path+'.rewards'),1)})
    if kind in ('training','cultivation_feedback'):
        t.update({k:deepcopy(fields[k]) for k in FIELDS[kind]})
    elif kind=='direct_gift':t.update({k:deepcopy(fields[k]) for k in ('item','target','direct_attribute')})
    elif kind=='summon':t.update({k:deepcopy(fields[k]) for k in ('profile','place','initial_inventory')})
    elif kind=='disciple_accepted':t.update({k:deepcopy(fields[k]) for k in ('target','group')})
    return r,[]

def _validate_refs(r,s,state,rows):
    t=r['trigger'];k=t['kind'];owner=s['owner'];entities=s['entities'];actual=state['actors']
    if k in ('direct_gift','training','cultivation_feedback'):
        aid=t.get('target') if k=='direct_gift' else t.get('actor')
        need(isinstance(aid,str) and aid!=owner and aid in actual and aid in entities,'unknown_character','fields.actor','请选择已有独立人物，不能用虚构角色或玩家代替。')
        attrs=entities[aid]['attributes']
        def pub(a,typ=None):
            v=attrs.get(a,{}) if isinstance(a,str) else {}
            return v.get('scope')=='public' and v.get('value') is not None and (typ is None or v.get('type')==typ)
        if k in ('direct_gift','cultivation_feedback'):
            a=t.get('direct_attribute')
            if s['schema']=='TW-domain-5':
                need(a=='registered_disciple','relationship_unconfirmed','fields.direct_attribute','V5只接受真实独立邀请已登记的绑定；原档master文字不能作新凭证。')
                g=s['discipleship_policy']['group'];group=state.get('civilization',{}).get('groups',{}).get(g,{})
                need(group.get('founder')==owner and group.get('status')=='active' and owner in group.get('members',{}) and aid in group.get('members',{}),'group_unconfirmed','fields.group','缺实际已登记共同组织成员；配置不代表收徒同意。')
                if k=='cultivation_feedback':need(t.get('group')==g,'group_unconfirmed','fields.group','反馈须绑定当前已开启真实收徒的组织。')
            else:
                source_bound=any(x['key']==a for x in _author_relationships(s,rows,aid));need((pub(a,'text') or source_bound) and attrs[a]['value']==owner,'relationship_unconfirmed','fields.direct_attribute','缺已公开或作者原档明确绑定的直属关系字段；不能凭“可能是弟子”自动返还。')
        if k=='training':
            a=t.get('attribute');u=t.get('unit_attribute');need(pub(a,'integer') and pub(u,'text') and attrs[u]['value']==t.get('unit'),'unit_unconfirmed','fields.unit','没有明确、公开且同单位的数值修习属性；文字境界不能换算成任意数字。')
        if k=='direct_gift':
            i=t.get('item');native_item=isinstance(i,str) and state.get('world',{}).get('items',{}).get(i,{}).get('owner')==owner
            domain_item=isinstance(i,str) and s['schema'] in ('TW-domain-4','TW-domain-5') and i in s['inventory'] and ledger.integer(s['inventory'][i]['amount'])
            need(native_item or domain_item,'item_unconfirmed','fields.item','请选择实际拥有的M9物品，或已启用V4赠礼且数量明确的领域物资；不能凭同名描述配置奖励。')
        if k=='cultivation_feedback':
            a,u=t.get('owner_attribute'),t.get('owner_unit_attribute');own=s['attributes']
            need(isinstance(a,str) and isinstance(u,str) and a in own and u in own and own[a]['type']=='integer' and own[a]['value'] is not None and own[u]['type']=='text' and own[u]['value']==t.get('unit'),'unit_unconfirmed','fields.unit','玩家和人物须有真实可核对的同一修习单位。')
            g=t.get('group');members=state.get('civilization',{}).get('groups',{}).get(g,{}).get('members',{}) if isinstance(g,str) else {}
            need(owner in members and aid in members,'group_unconfirmed','fields.group','缺少实际共同组织成员关系，不能把聚合弟子数当成成员凭证。')
    if k=='disciple_accepted':
        need(s['schema']=='TW-domain-5','discipleship_disabled','kind','必须先由作者明确开启真实收徒许可。')
        aid,g=t.get('target'),t.get('group')
        need(isinstance(aid,str) and aid!=owner and aid in actual,'unknown_character','fields.target','请选择实际独立人物。')
        group=state.get('civilization',{}).get('groups',{}).get(g,{}) if isinstance(g,str) else {}
        need(g==s['discipleship_policy']['group'] and group.get('status')=='active' and group.get('founder')==owner and owner in group.get('members',{}) and aid in group.get('members',{}),'group_unconfirmed','fields.group','收徒奖励须绑定真实共同组织和实际独立人物。')
    if k=='summon':
        p=t.get('place');w=state.get('world',{});c=state.get('civilization',{})
        need(isinstance(p,str) and p in w.get('places',{}) and w.get('positions',{}).get(owner)==p and owner not in w.get('busy',{}),'arrival_unconfirmed','fields.place','一次到达规则需要绑定玩家当前实际地点；未知/遥远地点不能被猜作入口。')
        inv=t.get('initial_inventory');need(isinstance(inv,dict),'missing_inventory','fields.initial_inventory','须明确随身物资列表或空对象；不默认生成。')
        stock=c.get('reserves',{}).get(p,{})
        for material,n in inv.items():
            need(isinstance(material,str) and material!='tw_merit' and type(n)is int and 0<n<=1000,'invalid_arrival_supply','fields.initial_inventory','到达物资必须是独立有限的实际普通库存。')
            need(stock.get(material,0)>=n,'insufficient_arrival_supply','fields.initial_inventory','当前地点的实际储备不足，不能为人物凭空配装备或启动资金。')
        need(len(actual)<200,'actor_capacity','fields.profile','当前世界已达人物容量上限。')

def _funding(raw,s,assets):
    need(isinstance(raw,list) and len(raw)<=24,'invalid_funding','funding','储备来源必须逐项填写（最多24项），可明确无额外转入。')
    balances=deepcopy(s['balances']);inventory=deepcopy(s['inventory']);reserves=deepcopy(s.get('reserves',{}));out=[];seen=set()
    accounts={'balances':balances,'inventory':inventory}
    for i,f in enumerate(raw):
        p=f'funding.{i}';need(isinstance(f,dict) and set(f)=={'asset','quantity','source'} and f['source']=='owner','unverified_supply',p,'运行中新增储备只允许从玩家当前已知实际库存/余额转入，不接受外部口头赠予或自行增发。')
        a=f['asset'];scope,k=_asset_key(a,assets,p+'.asset');q=f['quantity']
        need(type(q)is int and 1<=q<=ledger.LIMIT and a not in seen,'invalid_funding',p,'储备转入数量须为正整数，同一物资仅填一次。');seen.add(a)
        current=accounts[scope][k]['amount'];need(current>=q,'insufficient_owner_stock',p,'持有的已知物资不足，不得构造未拥有的储备。')
        need(assets[a]['fundable']>=q,'reserved_owner_stock',p,'此物资有已确认的赠礼预留，不能把预留份额抽走作为奖池；只能转入可用余量。')
        before=reserves.get(a,{'label':assets[a]['label']+'专用储备','amount':0})
        need(ledger.integer(before['amount']) and ledger.integer(before['amount']+q),'invalid_reserve',p,'储备数量超过有效上限或未知。')
        accounts[scope][k]['amount']-=q;reserves[a]={**before,'amount':before['amount']+q}
        out.append({'asset':a,'source':'owner','quantity':q,'owner_before':current,'owner_after':current-q,'reserve_before':before['amount'],'reserve_after':before['amount']+q})
    return accounts,reserves,out

def _all_effects(r):
    return [r['effects']]+[p['effects'] for p in r['trigger'].get('prizes',[])]

def _validate_conditions(r,s,assets):
    rows=r.get('conditions');need(isinstance(rows,list) and len(rows)<=16,'invalid_conditions','definition.conditions','条件需要明确结构化比较数组，不能是表达式。')
    for i,q in enumerate(rows):
        p=f'definition.conditions.{i}'
        need(isinstance(q,dict) and set(q)=={'target','key','op','value'} and isinstance(q['key'],str),'invalid_condition',p,'每项条件需要字段、比较符和确切比较值。')
        scope,k=q['target'],q['key']
        if scope=='attributes':
            need(k in s['attributes'] and s['attributes'][k]['value'] is not None,'unknown_condition',p,'玩家当前属性未知，不能用于比较或猜测。');current=s['attributes'][k]['value']
        else:
            _asset_key(str(scope)+':'+k,assets,p);current=s[scope][k]['amount']
        v=q['value'];op=q['op']
        need(v is not None and ledger.scalar(v) and ((op=='gte' and type(v) in (int,float) and type(current) in (int,float)) or (op=='eq' and type(v)is type(current))),'condition_type',p,'只允许对同类型已知值做等于或数值大于等于比较。')

_DSL_ERRORS={
 'closed asset effects':'成本和奖励必须分别含真实资产与对应储备的明确扣发。',
 'closed asset effect':'成本或奖励字段不合法，不能含任意属性修改、上限或未知储备。',
 'duplicate commerce asset leg':'同一项资产或储备不能多次填写相互抵消的变化。',
 'asset effects must exactly conserve':'每项资产的玩家与储备变化必须数量相反、严格守恒。',
 'empty/circular commerce':'同一物资不能在兑换中循环抵消扣发。',
 'cost must debit':'费用必须真实扣除确知的虚拟货币。',
 'prizes must transfer':'奖项只能从有限真实储备转给玩家。',
 'exchange requires':'兑换必须同时包含明确货币支出和有限物资收益。',
 'exchange cannot':'当前兑换不允许自动消耗无关物品。',
 'V2 triggers':'兑换、抽取、修习和反馈属于明确可重复机制，不能伪设一次性领取。',
 'training rate/cap':'修习时长须15—1440分钟、增长为明确正整数且上限不低于当前确认值。',
 'training has no':'修习不允许附加任意效果或条件。',
 'feedback not linked':'反馈必须绑定对应人物、同一单位的实际已注册定时修习规则。',
 'bounded feedback':'返还倍率须1—100、上限不低于当前确认值，不允许任意自定义效果。',
 'invalid feedback trigger':'反馈必须提供对应人物、修习规则、实际组织、同一单位、倍率及上限。',
 'summon must':'人物一次性到达规则需V3且once为真，明确完整资料、位置及供给。',
 'actor name/occupation':'请填写明确人物姓名及职业/身份。',
 'invalid independent actor profile':'必须提供完整独立人物资料，不得加入忠诚、归属或控制字段。',
 'invalid actor motive list':'独立目标、价值观和恐惧需明确文本列表，最多12项。',
 'invalid actor independent goal/trait':'人物需有独立目标；好奇与谨慎数值均须0—1。',
 'invalid actor personality':'性格仅允许信任倾向、主张性、合作倾向和韧性，数值0—1。',
 'invalid actor preferences':'偏好仅允许安全、关怀、好奇、财富、目标，数值0—1。',
 'summon inventory':'到达随身物资须现有普通库存，不允许虚构系统货币和资金。',
 'invalid prize':'奖项编号、名称、整数权重或奖励结构无效。',
 'invalid draw pool':'抽取至少一个、最多64个明确奖池条目。',
 'invalid rule limits':'规则数量、条件或效果条目超出限定范围。',
 'invalid/duplicate domain rule':'规则编号重复、缺标题或来源、或次数参数无效。',
}
def _dsl_message(exc):
    text=str(exc)
    for k,v in _DSL_ERRORS.items():
        if k in text:return v
    return '规则未通过实际领域DSL验证；请检查明确触发、已确认对象、数量类型及有限守恒扣发。'

def _check_effects(r,assets,reserves):
    for block in _all_effects(r):
        need(isinstance(block,list),'invalid_effects','definition.effects','领域效果必须是确认的结构化数组。')
        for e in block:
            need(isinstance(e,dict) and set(e)=={'target','key','amount','cap'} and e['target'] in ('balances','inventory','reserves'),'unsupported_effect','definition.effects','当前成本/奖励仅允许真实库存与对应储备；任意属性修改和任意代码不支持。')
            rid=e['key'] if e['target']=='reserves' else e['target']+':'+str(e['key'])
            _asset_key(rid,assets,'definition.effects')
            if rid not in reserves:reserves[rid]={'label':assets[rid]['label']+'专用储备','amount':0}

def _shortages(r,reserves):
    # First actual debit would put the exact payment into its own reserve.
    # We check all declared prizes independently against that balance; weights
    # remain explicit and not reinterpreted as guaranteed probabilities.
    available={k:v['amount'] for k,v in reserves.items()}
    def missing(block,prefix=''):
        return [{'field':'funding','asset':e['key'],'required':-e['amount'],'available':available[e['key']], 'shortfall':-e['amount']-available[e['key']], 'prize':prefix,
                 'label':'补充真实有限储备'} for e in block if e['target']=='reserves' and e['amount']<0 and available[e['key']]<-e['amount']]
    first=missing(r['effects']);out=list(first)
    if r['trigger']['kind']=='draw':
        for e in r['effects']:
            if e['target']=='reserves':available[e['key']]+=e['amount']
        for p in r['trigger']['prizes']:out.extend(missing(p['effects'],p['id']))
    return out

def _policy_candidate(state,rows,s,tip,actor,rev,draft,result,source):
    from domain_gifts import validate_policy
    has_gifts=s['schema'] in ('TW-domain-4','TW-domain-5')
    op=draft.get('operation','amend_gift_policy' if has_gifts else 'enable_gifts')
    need(op in ('enable_gifts','amend_gift_policy'),'invalid_operation','operation','请选择明确开启赠礼或修改现有赠礼上限。')
    need((op=='enable_gifts' and not has_gifts) or (op=='amend_gift_policy' and has_gifts),'invalid_operation','operation','当前世界的赠礼版本与操作不匹配。')
    need(not draft.get('funding') and 'definition' not in draft,'invalid_policy','funding','赠礼政策不允许预扣资产或发放奖励。')
    f=draft.get('fields',{});need(isinstance(f,dict) and set(f)<=set(FIELDS['gift_policy']),'invalid_policy','fields','只允许作者明确填写两项赠礼上限，不支持自动决定。')
    missing=[{'field':'fields.'+k,'label':v} for k,v in FIELDS['gift_policy'].items() if f.get(k) is None]
    if missing:result.update(missing_fields=missing,source=source);return result
    try:validate_policy(f)
    except ValueError:raise ConfigError('gift_policy_limits','fields','同时待回应赠礼须1—32份，单次赠礼数须1—1000，必须是明确整数。') from None
    pending=[g for g in s.get('gifts',{}).values() if g['status']=='pending']
    need(len(pending)<=f['max_pending'] and all(g['quantity']<=f['max_quantity'] for g in pending),'pending_gifts','fields','新上限不能低于仍待回应的实际锁定赠礼；请先让对方独立回应，或由主人明确取消。')
    seed={k:deepcopy(s[k]) for k in ('owner','attributes','entities','rules','inventory','balances')}
    target='TW-domain-5' if s['schema']=='TW-domain-5' else 'TW-domain-4'
    seed.update(schema=target,reserves=deepcopy(s.get('reserves',{})),gift_policy=deepcopy(f))
    if target=='TW-domain-5':seed['discipleship_policy']=deepcopy(s['discipleship_policy'])
    ledger.validate_seed(seed)
    c={'schema':SCHEMA,'operation':op,'base_schema':s['schema'],'target_schema':target,'base_revision':rev,'base_tip':tip[1],'state_digest':ledger.digest(s),
       'owner':actor,'source_id':draft.get('source_id'),'source_digest':ledger.digest(source) if source else None,'rule':None,'gift_policy':deepcopy(f),'funding_transfers':[],'reserves':[],'draft_sha256':ledger.digest(draft),'requires_author_confirmation':True}
    c['candidate_sha256']=ledger.digest(c);result.update(status='awaiting_author_confirmation',ready_for_confirmation=True,candidate=c,source=source)
    result['notes'].append('仅开启/调整赠礼邀请许可，不生成礼物、不发放返还、不替独立角色同意；实际邀请与回应另有事务。')
    return result

def _derive(state,rows,s,tip,actor,rev,draft,result):
    """Pure evidence-bound candidate derivation used by live preview and replay."""
    assets=_assets(s,rows)
    need(isinstance(draft,dict),'invalid_input','draft','规则参数必须是一个结构化对象。');_bounded(draft)
    need(set(draft)<=TOP and len(ledger.canon(draft).encode())<=96*1024,'invalid_input','draft','规则包含不支持字段或超出长度限制。')
    operation=draft.get('operation','add');need(operation in ('add','replace_unexecuted','enable_gifts','amend_gift_policy','enable_discipleship'),'invalid_operation','operation','只支持明确新增/替换未执行规则与赠礼许可；历史结算不能改写。')
    srcs=_sources(rows,assets);sid=draft.get('source_id');source=next((x for x in srcs if x['id']==sid),None) if sid is not None else None
    need(sid is None or source is not None,'unknown_source','source_id','原始规则来源已变化或不存在，请重新选取来源。')
    note=draft.get('author_note');need(note is None or ledger.txt(note,240),'invalid_source','author_note','作者补充说明须是明确、长度合理的文本。')
    definition=draft.get('definition')
    if source is None and not note and definition is None:
        result['missing_fields']=[{'field':'author_note','label':'这条规则的来源或作者明确设定'}];return result
    if draft.get('kind')=='gift_policy':return _policy_candidate(state,rows,s,tip,actor,rev,draft,result,source)
    if draft.get('kind')=='discipleship_policy':
        from .discipleship import candidate
        return candidate(state,rows,s,tip,actor,rev,draft,result,source)
    need(operation in ('add','replace_unexecuted'),'invalid_operation','operation','该操作只用于赠礼许可。')
    if definition is not None:
        need(isinstance(definition,dict) and set(definition)==RULE_KEYS and isinstance(definition.get('trigger'),dict) and ledger.txt(definition['source'],512),'invalid_definition','definition','作者机器规则须含完整来源、ID、名称、触发、条件、效果及次数。')
        need('fields' not in draft and all(k not in draft or draft[k]==definition[k] for k in ('id','title')),'ambiguous_definition','definition','不能混用同一规则的两套互相冲突结构。')
        r=deepcopy(definition);kind=r['trigger'].get('kind')
        need('kind' not in draft or draft['kind']==kind,'ambiguous_definition','kind','规则类型与机器定义不一致。')
        # Canonical literal provenance selected by author; never silently
        # substitute a model-produced description as evidence.
        r['source']=('原始来源 '+sid+'；' if sid else '')+(note or definition['source'])
    else:
        kind=draft.get('kind')
        if kind is None:
            result['missing_fields']=[{'field':'kind','label':'选择机制（原描述只作提示，不自动绑定执行能力）'}];result['source']=source;return result
        need(isinstance(kind,str) and kind in KINDS,'unsupported_kind','kind','此类规则尚无有限、可验证的结算机制；保留文字描述，不启用。')
        # A stable ID is bookkeeping, not a new in-world fact. The human
        # can freely change it before confirmation; generated only when title
        # and mechanism are explicitly selected.
        d=deepcopy(draft)
        if 'id' not in d and ledger.txt(d.get('title')):d['id']='rule_'+ledger.digest([kind,d['title'],sid,note])[:20]
        d.setdefault('fields',{})
        r,missing=_form(d,s,assets,('原始来源 '+sid+'；' if sid else '')+(note or '作者待确认的新配置'))
        if missing:result.update(missing_fields=missing,source=source);return result
    need(isinstance(kind,str) and kind in KINDS,'unsupported_kind','kind','该规则不属于已实现的有限领域机制，不能凭文字注册为能力。')
    need(ledger.key(r['id']) and ledger.txt(r['title']) and ledger.txt(r['source'],512),'invalid_rule','id','规则编号、显示名称或来源无效。')
    old=next((x for x in s['rules'] if x['id']==r['id']),None)
    if operation=='add':need(old is None,'duplicate_rule','id','该规则编号已注册，新增必须使用不同编号。')
    else:
        need(old is not None,'rule_not_found','id','未找到要替换的旧规则。')
        need(r['id'] not in s['claims'] and not any(x['rule']==r['id'] for x in s['receipts']) and not any(x.get('rule')==r['id'] for x in s.get('active_training',{}).values()),'historic_rule','id','旧规则已有领取、结算或修习记录，不能通过替换抹掉历史证据。需未来正式版本化规则机制。')
    _validate_refs(r,s,state,rows)
    _validate_conditions(r,s,assets)
    accounts,reserves,funding=_funding(draft.get('funding',[]),s,assets)
    _check_effects(r,assets,reserves)
    rule_assets={e['key'] for b in _all_effects(r) for e in b if e['target']=='reserves'}
    target=SCHEMAS[max(SCHEMAS.index(s['schema']),2 if kind=='summon' else 1)]
    # A pure *hypothetical* snapshot projects the exact finite transfer and
    # rule candidate for existing validator. It is not persisted or returned
    # (which could otherwise reveal hidden entity fields).
    seed={k:deepcopy(s[k]) for k in ('owner','attributes','entities','rules')}
    seed.update(schema=target,reserves=reserves,**accounts)
    if target in ('TW-domain-4','TW-domain-5'):seed['gift_policy']=deepcopy(s['gift_policy'])
    if target=='TW-domain-5':seed['discipleship_policy']=deepcopy(s['discipleship_policy'])
    seed['rules']=[x for x in seed['rules'] if old is None or x['id']!=old['id']]+[r]
    try:ledger.validate_seed(seed)
    except ledger.DomainError as exc:raise ConfigError('dsl_validation','definition',_dsl_message(exc)) from None
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError,RecursionError):raise ConfigError('dsl_validation','definition','规则结构未通过实际领域DSL验证。') from None
    need(all(x['asset'] in rule_assets for x in funding),'unrelated_funding','funding','储备只可用于当前候选规则明确关联的资产。')
    # Provide exact deficits rather than quietly invent a finite prize pool.
    shortages=_shortages(r,reserves)
    if shortages:
        result.update(source=source,missing_fields=shortages,errors=[_error('insufficient_reserve','funding','奖品或兑换物资尚无足够实际有限储备；请从确知持有物资转入，不自动创建。')]);return result
    if kind=='draw':result['notes'].append('公布的是作者确认的整数权重。实际抽取只在仍有真实储备的可用奖项之间进行，库存不足后的有效权重会变化；当前权重不是长期保证概率。')
    if kind in ('training','cultivation_feedback','direct_gift'):result['notes'].append('规则结构验证不代表事件已发生、人物已同意或修为已增长。实际执行仍必须有独立人物行为、时间或因果凭证。')
    if kind=='disciple_accepted':result['notes'].append('只登记有限奖励；真实受邀者必须自主接受，凭证产生且仍有有效绑定后方能另行领取一次。')
    if kind=='summon':result['notes'].append('候选不会创建人物、扣费、分配关系或赋予忠诚；正式一次性到达仍需真实内核结算，来者有独立目标。')
    if not r['effects'] and kind in ('training','cultivation_feedback'):result['notes'].append('当前数字修习规则仅是预览；生产调度和反馈证据仍按内核实际支持执行。')
    # State-bound preview. Return only candidate DSL and finite transfer,
    # never a new seed to write into root or a callable execution command.
    affected=set(e['key'] for b in _all_effects(r) for e in b if e['target']=='reserves')|{x['asset'] for x in funding}
    reserve_projection=[{'asset':k,'current':s.get('reserves',{}).get(k,{}).get('amount'),'after_funding':reserves[k]['amount'],'creates_empty_account':k not in s.get('reserves',{}) and reserves[k]['amount']==0} for k in sorted(affected)]
    c={'schema':SCHEMA,'operation':operation,'base_schema':s['schema'],'target_schema':target,'base_revision':rev,'base_tip':tip[1],'state_digest':ledger.digest(s),
       'owner':actor,'source_id':sid,'source_digest':ledger.digest(source) if source else None,'rule':r,'funding_transfers':funding,'reserves':reserve_projection,'draft_sha256':ledger.digest(draft),'requires_author_confirmation':True}
    c['candidate_sha256']=ledger.digest(c)
    result.update(status='awaiting_author_confirmation',ready_for_confirmation=True,candidate=c,source=source)
    return result

def _preview(kernel,actor,rev,draft,result):
    state,rows,s,tip=_snapshot(kernel,actor,rev)
    result=_derive(state,rows,s,tip,actor,rev,draft,result)
    need(kernel.db.execute('SELECT seq,hash FROM log ORDER BY seq DESC LIMIT 1').fetchone()==tip,'stale_revision','revision','世界已变化，此候选已过期，请重新预览。')
    if result['ready_for_confirmation']:
        # Only the portable-root event writer is enabled in this experiment.
        # Eligibility for confirmation is not a successful commit.
        m=rows[0].get('textworld_genesis',{})
        if isinstance(m.get('portable_world'),dict) and 'model_initialization' not in m:
            result.update(can_commit=True,commit_blocker=None)
        else:result['commit_blocker']='该根类型尚未具备原生备份重演兼容的配置写入。'
    return result

def preview_rule(kernel,actor,expected_revision,draft):
    result=_base_response()
    try:return _preview(kernel,actor,expected_revision,draft,result)
    except ConfigError as exc:result['errors']=[exc.info];return result
    except (ValueError,KeyError,TypeError,AttributeError,OverflowError,RecursionError):
        result['errors']=[_error('invalid_rule_or_state','definition','规则字段或已存档状态无效，未启用、未扣费。')];return result

def verify_candidate(kernel,actor,expected_revision,draft,candidate):
    """A future event writer must independently revalidate exact preview.
    This function deliberately never consumes a token, confirms, or commits."""
    result=preview_rule(kernel,actor,expected_revision,draft)
    need(result['ready_for_confirmation'] and isinstance(candidate,dict) and result['candidate']==candidate,'stale_or_tampered','candidate','配置候选已修改、过期或未通过验证，请重新预览。')
    return deepcopy(result['candidate'])
