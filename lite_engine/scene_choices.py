"""Short, scene-specific alternatives from actor-visible facts, no model calls.
The bundle is a suggestion only; rebuild from server-side state at confirmation.
Never forward the root manifest, NPC private goals, or global names to a model.
"""
from copy import deepcopy
from intent import action_catalogue, materialize, digest, ProposalError, require
from engine.narrative import RESOURCE_LABELS

SCHEMA='TW-scene-choices-1'
def _short(v,fallback,n=16):
    return ' '.join(v.strip().split())[:n] if isinstance(v,str) and v.strip() else fallback
def _names(mapping,ids,prefix):
    mapping=mapping if isinstance(mapping,dict) else {}
    return {k:_short(mapping.get(k),prefix+'（'+str(k)[:8]+'）') for k in ids}
def _task_water(panel):
    """Only a real enabled and unfinished visible system task influences rank.
    System claim/shop commands are never injected into ordinary choices."""
    if not isinstance(panel,dict) or panel.get('system_enabled') is not True:return False
    for p in panel.get('panels',[]):
        if isinstance(p,dict) and p.get('id')=='system.tasks':
            for t in p.get('rows',[]):
                if isinstance(t,dict) and t.get('item')=='first_water' and not t.get('evidence') and not t.get('claimed'):
                    return True
    return False
def _label(s):
    # Captions never append a second action or report a future outcome.
    return s if len(s)>=20 else s+'，根据这一步真实结果再决定之后怎么办。'
def _topic(name):return _short(RESOURCE_LABELS.get(name,name),'这项技艺',14)

def build_choices(packet,revision,people=None,places=None,panel=None,system_cards=None):
    """Rank at most four primary (five when a genuine urgent need competes);
    more remains an explicit fold-out, including wait/rest and basic resources.
    Each result is a single materialized current action with a stable ID.
    Names maps are for presentation only and intersected with legal visibility.
    """
    require(type(revision) is int and revision>=1,'revision required')
    require(isinstance(packet,dict) and isinstance(packet.get('actor'),str),'invalid private packet')
    actor=packet['actor'];world=packet.get('world') or {};c=packet.get('civilization') or {}
    cat=action_catalogue(packet);near={x for x in world.get('nearby',[]) if x!=actor}
    route_ids={r['to'] for r in world.get('routes',[])}
    names=_names(people,near,'身旁人物');locations=_names(places,route_ids,'相邻地点')
    cog=packet.get('cognition') or {};drv=c.get('drives') or {}
    inv=c.get('inventory',{});goals=str(c.get('goals',[]))[:500]+str(packet.get('profile',{}).get('aspirations',[]))[:500]
    occupation=str(packet.get('profile',{}).get('occupation',''))[:100]
    leader=('宗主' in occupation or '掌门' in occupation or '创立' in occupation or '负责人' in occupation) and any(g.get('founder')==actor for g in c.get('groups',{}).values())
    sect_leader=leader and any(k in occupation for k in ('宗主','掌门','宗门创立','宗门负责'))
    learning=any(k in occupation+goals for k in ('学习','研究','学徒','修炼','技艺','学业'))
    active=set()
    if isinstance(panel,dict) and panel.get('system_enabled') is True:
        cards=system_cards.get('cards',[]) if isinstance(system_cards,dict) else system_cards if isinstance(system_cards,list) else []
        for card in cards:
            if isinstance(card,dict) and card.get('kind')=='quest' and card.get('status')=='尚未完成' and not card.get('claimed'):
                if isinstance(card.get('item'),str):active.add(card['item'])
    task_water=_task_water(panel) or 'first_water' in active
    # Only private testimony that is actually available in context.
    heard=[]
    for row in packet.get('observations',[]):
        speaker=row.get('speaker') if isinstance(row,dict) else None
        if speaker in near:heard.append(speaker)
    latest=heard[-1] if heard else None
    options=[];seen=set()
    def add(row,args,caption,category,score):
        try:action=materialize(packet,row,args)
        except (ProposalError,TypeError,ValueError,KeyError):return
        if digest(action) in seen:return
        seen.add(digest(action));key=digest({'actor':actor,'revision':revision,'candidate':row['id'],'args':args})
        label=_label(caption)
        # Keep actual spoken words intact; generated captions have short names
        # and do not represent the speaking of unshown extra content.
        if len(label)>60:label=label[:57]+'…'
        options.append((score,{'id':key,'candidate_id':row['id'],'args':deepcopy(args),'action':action,'label':label,'category':category}))
    for row in cat:
        k=row['action']['kind'];a=row['action'];s=row['slots']
        if k=='say':
            for target in s['targets']['values']:
                n=names[target]
                if target==latest:
                    words='你方才说的那件事，还有什么细节需要我留意？';bonus=14
                elif sect_leader and 'sect_recruit' in active:
                    words='你是否愿意了解我们宗门？我想听听你自己的想法。';bonus=15
                elif sect_leader:
                    words='眼下宗门有什么事务值得商议？你有什么看法？';bonus=10
                elif leader:
                    words='眼下我们有哪些共同事务需要商量？你有什么看法？';bonus=8
                elif learning:
                    words='你平时怎样学习或练习？我想听听你的经验。';bonus=6
                else:
                    words='你现在有什么安排？这里有什么需要留意的？';bonus=0
                add(row,{'targets':[target],'text':words},'向'+n+'询问：「'+words+'」','交流',100+bonus+(6 if 'common_contact' in active else 0))
        elif k=='move':
            dest=a['destination'];n=locations.get(dest,'相邻地点')
            hist=[x.get('action',{}).get('destination') for x in packet.get('history',[]) if isinstance(x,dict) and x.get('status')=='accepted']
            add(row,{},'动身前往'+n+'，先抵达现场，看看那里实际有什么值得留意的。','探索',84-5*hist[-6:].count(dest))
        elif k=='civ_work':
            j=c.get('jobs',{}).get(a['job'],{});name=_short(j.get('label'),a['job'])
            add(row,{},'接下一次'+name+'的工作，亲自完成眼前事务，争取取得相应报酬。','职责',78+(12 if drv.get('wealth',0)>.65 or 'common_work' in active else 0))
        elif k=='civ_teach':
            add(row,{},'把自己已经掌握的'+_topic(a['topic'])+'分享给'+names.get(a['target'],'眼前人物')+'，尝试实际传授。','技艺',72+(14 if learning else 0))
        elif k=='civ_experiment':
            add(row,{},'用现有材料尝试一次'+_topic(a['topic'])+'实验，看看这项方法能否成立。','技艺',76+(15 if learning else 0))
        elif k=='civ_produce':
            add(row,{},'利用已经备齐的材料制作'+_topic(a['recipe'])+'，通过实际制作检验所学。','技艺',70+(15 if learning else 0))
        elif k=='civ_socialize':
            add(row,{},'与'+names.get(a['target'],'眼前人物')+'进行一次日常交往，先慢慢熟悉彼此的相处方式。','交流',42)
        elif k=='civ_join':
            add(row,{},'尝试加入眼前能够接触的群体（'+_short(a['group'],'群体',10)+'），看实际规则是否允许。','组织',62+(10 if leader else 0))
        elif k=='civ_deposit':
            # Catalogue guarantees own visible inventory and actual group
            # membership at the current place; protected tw_merit is excluded.
            gid=a['group'];res=a['resource'];g=c['groups'][gid]
            if sect_leader and g.get('founder')==actor:
                score=82+(16 if {'sect_supply','sect_reserve'}&active else 0)
                caption='将一份自己拥有的'+_topic(res)+'正式存入宗门库房，作为实际建设物资，按账本扣除。'
            else:
                score=40
                caption='将一份自有'+_topic(res)+'存入已加入的群体库房（'+_short(gid,'群体',10)+'），实际记账。'
            # Prefer non-basic materials over scarce food/water; no automatic
            # donation of everything, one unit only, user confirms.
            if res in ('food','water') and inv.get(res,0)<=1:score-=26
            elif res not in ('food','water'):score+=3
            add(row,{'amount':1},caption,'组织',score)
        elif k=='civ_buy':
            o=c.get('offers',{}).get(a['seller']+':'+a['resource'],{})
            label='向'+names.get(a['seller'],'眼前商人')+'购买一份'+_topic(a['resource'])+'，按已有报价完成交换。'
            need=drv.get('hunger' if a['resource']=='food' else 'thirst',0) if a['resource'] in ('food','water') else 0
            add(row,{'amount':1},label,'交易',65+30*need)
        elif k=='civ_borrow':
            add(row,{},'接受已被明确提出的借贷条件，先取得借款，同时承担既定还款责任。','交易',36)
        elif k=='civ_repay':
            add(row,{'amount':1},'先偿还一单位现有债务，减少已经记账的欠款，不增加额外承诺。','交易',40)
        elif k=='civ_consume':
            res=a['resource'];urgency=drv.get('hunger' if res=='food' else 'thirst',0)
            add(row,{'amount':1},'先用掉自己已有的一份'+_topic(res)+'，缓解当前身体需求，恢复行动准备。','生存',12+105*urgency if urgency>.66 else 8)
        elif k=='civ_harvest':
            res=a['resource'];urgency=drv.get('hunger' if res=='food' else 'thirst',0) if res in ('food','water') else 0
            if res=='water' and task_water:caption='先亲自取一份清水，完成眼下系统委托要求的那一步，之后再按规则核对记录。';score=91
            else:
                caption='从当前位置可见的资源中取得一份'+_topic(res)+'，作为自己接下来活动的实际物资。'
                score=8+95*urgency if urgency>.7 and not inv.get(res,0) else 10
            add(row,{'amount':1},caption,'生存',score)
        elif k=='rest':
            add(row,{},'先在当前处境下休息，暂时不安排其他行动，等待身体状态慢慢恢复。','休息',100 if cog.get('fatigue',0)>.7 else 12)
        elif k=='wake':add(row,{},'结束休息并醒来，先确认当前时间与周围处境，再决定接下来的行动。','休息',95)
        elif k=='wait':add(row,{},'留在眼下的位置暂且等待，让世界其他人物按自己的安排继续行动。','等待',11)
        # No default-generated loans/offers/prices, gifts, resource changes,
        # system shop, irreversible group dissolution etc. Free input remains.
    ranked=sorted(options,key=lambda x:(-x[0],x[1]['id']))
    primary=[];cats=set();limit=5 if max(drv.get('hunger',0),drv.get('thirst',0),cog.get('fatigue',0))>.8 else 4
    # Prefer diverse meaningful choices, but preserve a non-action option.
    # Routine need management becomes prominent only with real urgency/task.
    meaningful=[(score,x) for score,x in ranked if score>=35]
    pause=next((x for score,x in ranked if x['category'] in ('休息','等待') and score<35),None)
    cap=limit-1 if pause and meaningful else limit
    for score,item in meaningful:
        if len(primary)>=cap:break
        if item['category'] in cats:continue
        primary.append(item);cats.add(item['category'])
    for score,item in meaningful:
        if len(primary)>=cap:break
        if item not in primary:primary.append(item)
    if pause and pause not in primary and len(primary)<limit:primary.append(pause)
    # Genuinely sparse/busy/sleeping scenes show their true limited alternatives.
    if len(primary)<min(3,len(ranked)):
        for score,item in ranked:
            if len(primary)>=min(3,len(ranked)):break
            if item not in primary:primary.append(item)
    ids={x['id'] for x in primary};more=[x for _,x in ranked if x['id'] not in ids]
    return {'schema':SCHEMA,'actor':actor,'revision':revision,'primary':primary,'more':more}

def validate_scene_choice(packet,bundle,choice_id,revision):
    """The bundle must be regenerated server-side at current revision, not accepted
    from an untrusted client. Re-materialize the exact action against fresh packet."""
    require(isinstance(bundle,dict) and bundle.get('schema')==SCHEMA and bundle.get('actor')==packet.get('actor') and type(revision) is int and bundle.get('revision')==revision,'stale/wrong character scene choice')
    require(isinstance(choice_id,str),'scene choice ID required')
    matches=[x for x in bundle.get('primary',[])+bundle.get('more',[]) if x.get('id')==choice_id]
    require(len(matches)==1,'scene choice missing or duplicated');selected=matches[0]
    cat={x['id']:x for x in action_catalogue(packet)}
    require(isinstance(selected.get('candidate_id'),str) and selected['candidate_id'] in cat,'scene action no longer available')
    c=cat[selected['candidate_id']];action=materialize(packet,c,selected['args'])
    require(action==selected.get('action') and digest({'actor':packet['actor'],'revision':revision,'candidate':c['id'],'args':selected['args']})==choice_id,'scene choice modified')
    return action
