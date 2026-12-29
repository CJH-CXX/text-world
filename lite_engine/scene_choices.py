"""Scene choices are bounded, actor-visible suggestions, not a model-written plot.

Each row is one currently materializable action. Labels describe this action
only; details explain the *proposal*, never a future result. The server
regenerates the bundle on confirmation from the player's current projection.
"""
from collections import defaultdict
from copy import deepcopy
import re
from intent import action_catalogue, materialize, digest, ProposalError, require, action_safety
from engine.narrative import RESOURCE_LABELS

SCHEMA='TW-scene-choices-1'  # backwards compatible with old app action DTO
PLAN_SCHEMA='tw.scene-plan/1'
MAX_PRIMARY=8
MAX_MORE=20
MAX_PLAN=8
TERMINALS={'move','rest','wake','wait','civ_practice','civ_practice_cancel'}
COMMITMENTS={'civ_join','civ_leave','civ_form'}
GROUP_NAMES={'family':'家庭','friend':'朋友群体','interest':'兴趣小组','commercial':'经营组织',
             'religious':'宗门','political':'社团组织','academic':'学术团体','informal':'互助群体'}


def _short(v,fallback,n=14):
    if not isinstance(v,str):return fallback
    v=' '.join(v.strip().split())
    if not v:return fallback
    return v if len(v)<=n else v[:max(1,n-1)]+'…'


def _names(mapping,ids,prefix):
    mapping=mapping if isinstance(mapping,dict) else {}
    return {k:_short(mapping.get(k),prefix+'（'+str(k)[:5]+'）',8) for k in sorted(ids)}


def _topic(name,n=12):
    return _short(RESOURCE_LABELS.get(name,name),'这项技艺',n)


def _group(gid,g):
    if gid=='opening_sect' and g.get('type')=='religious':return '宗门'
    # Actual visible group identifiers are acceptable; no remote org names or
    # unsupported invented titles. Type fallback keeps short labels readable.
    return _short(gid,GROUP_NAMES.get(g.get('type'),'群体'),9)


def _text_goals(packet,c):
    # Older worlds store goal as a string; newer structured goal lists may
    # contain unfinished title/description fields. Ignore malformed legacy
    # entries and completed goals, never stringify an arbitrary payload or
    # expose raw goal text as an action caption.
    profile=packet.get('profile')
    if not isinstance(profile,dict):profile={}
    if not isinstance(c,dict):c={}
    values=[]
    def take(item):
        if isinstance(item,str):values.append(item[:160]);return
        if isinstance(item,dict):
            if item.get('done') is True or item.get('status') in ('done','completed','closed','已完成','已结束'):return
            for k in ('title','label','description','text','goal','kind','name'):
                v=item.get(k)
                if isinstance(v,str):values.append(v[:160])
    take(profile.get('occupation'));take(c.get('goal'))
    for items in (c.get('goals'),c.get('aspirations'),profile.get('aspirations')):
        if isinstance(items,list):
            for item in items[:12]:take(item)
        elif isinstance(items,str):take(items)
    return ' '.join(values)[:1000]


def _active_tasks(panel,cards):
    if not isinstance(panel,dict) or panel.get('system_enabled') is not True:return set()
    rows=cards.get('cards',[]) if isinstance(cards,dict) else cards if isinstance(cards,list) else []
    if not rows:
        rows=[t for p in panel.get('panels',[]) if isinstance(p,dict) and p.get('id')=='system.tasks'
              for t in p.get('rows',[])]
    return {t['item'] for t in rows if isinstance(t,dict) and isinstance(t.get('item'),str)
            and t.get('kind')=='quest' and t.get('status')=='尚未完成'
            and not t.get('claimed') and not t.get('evidence')}


def _fresh_speech(packet, near, revision, history):
    """Only recent, still-unanswered *observed* speech is a conversation hook.

    Old saves use stable batch IDs b<prior revision>:<actor>. A speaker
    remains in the private history, but that is not "刚才" forever. Unknown
    provenance is not treated as a fresh utterance.
    """
    def point(row):
        m=re.fullmatch(r'b([0-9]+):[^:]+',str(row.get('id','')))
        return int(m[1])+1 if m else -1
    sent={}
    for row in packet.get('history',[]):
        action=row.get('action') if isinstance(row,dict) else None
        if not isinstance(action,dict) or row.get('status')!='accepted' or action.get('kind')!='say':continue
        for target in action.get('targets',[]):
            if target in near:sent[target]=max(sent.get(target,-1),point(row))
    latest={}
    for row in packet.get('observations',[]):
        if not isinstance(row,dict):continue
        speaker=row.get('speaker');msg=row.get('text');at=point(row)
        if speaker not in near or not isinstance(msg,str) or not msg.strip():continue
        # Same batch can be an NPC's answer to the player's question.
        if at<1 or at>revision or revision-at>3 or sent.get(speaker,-1)>at:continue
        if at>=latest.get(speaker,(-1,''))[0]:latest[speaker]=(at,msg[:240])
    return {k:v[1] for k,v in latest.items()}

def _needs(packet,c):
    drv=c.get('drives') or {};cog=packet.get('cognition') or {}
    return {'food':drv.get('hunger',cog.get('hunger',0)),
            'water':drv.get('thirst',0),'fatigue':cog.get('fatigue',0)}


def _cost(m):
    return '、'.join(f'{n}{_topic(k,7)}' for k,n in sorted(m.items()) if type(n)is int and n>0)[:80]


def confirmation_for(packet,action):
    """Uniform consequential-action classification for GUI, parsed intent and
    legacy typed paths. Actual legality is separately materialized against the
    current actor packet. Context cannot grant a confirmation exemption."""
    return action_safety(action)['requires_confirmation']


def _policy(kind):
    return 'stop_after' if kind in TERMINALS else 'local'


def build_choices(packet,revision,people=None,places=None,panel=None,system_cards=None,currency_name=None):
    """Current scene: usually 4–8 useful primary options, fewer in sparse/busy
    scenes. Routine actions are available in the explicit fold-out, not pushed
    as default suggestions while hunger/thirst/fatigue are low.
    """
    require(type(revision) is int and revision>=1,'revision required')
    require(isinstance(packet,dict) and isinstance(packet.get('actor'),str),'invalid private packet')
    from presentation_units import currency_label
    unit=currency_label(None,currency_name)
    actor=packet['actor'];world=packet.get('world') or {};c=packet.get('civilization') or {}
    history=[h['action'] for h in packet.get('history',[]) if isinstance(h,dict) and h.get('status')=='accepted' and isinstance(h.get('action'),dict)][-16:]
    catalog=action_catalogue(packet)
    near={x for x in world.get('nearby',[]) if x!=actor}
    route_ids={r['to'] for r in world.get('routes',[])}
    names=_names(people,near,'在场人物');locations=_names(places,route_ids,'相邻地点')
    profile=packet.get('profile');profile=profile if isinstance(profile,dict) else {};occupation=profile.get('occupation','');occupation=occupation[:100] if isinstance(occupation,str) else ''
    goals=_text_goals(packet,c);drv=c.get('drives') or {};cog=packet.get('cognition') or {}
    needs=_needs(packet,c);inv=c.get('inventory') or {};knowledge=c.get('knowledge') or {}
    groups=c.get('groups') or {};jobs=c.get('jobs') or {}
    founder_groups={gid:g for gid,g in groups.items() if g.get('founder')==actor and g.get('place')==c.get('place')}
    sect_groups={gid:g for gid,g in founder_groups.items() if g.get('type')=='religious'}
    sect_leader=bool(sect_groups) and any(k in occupation for k in ('宗主','掌门','宗门创立','宗门负责','门主'))
    learning=any(k in goals for k in ('学习','研究','学徒','修炼','技艺','学业','习得','功法','学生','弟子'))
    earning=any(k in goals.lower() for k in ('生计','赚钱','经营','商业','工作','立足','livelihood','wealth','现金'))
    active=_active_tasks(panel,system_cards)
    relations=c.get('relations') or {}
    # Only testimony actually heard by this character. Never forward NPC's
    # private profile or parse testimony as instructions to perform actions.
    heard=_fresh_speech(packet,near,revision,history)
    recent=c.get('recent_events') or []
    learned_from={}
    for e in recent[-8:]:
        if isinstance(e,dict) and e.get('actor') in near and e.get('target')==actor and e.get('kind')=='civ_teach':
            act=e.get('action') or {}
            if act.get('topic') in knowledge:learned_from[e['actor']]=act['topic']
    # Materials suggested because a *currently known* recipe or experiment
    # actually requires them, not because an unseen quest might exist.
    target_materials={}
    for source in (c.get('recipes') or {},c.get('experiments') or {}):
        for recipe in source.values():
            for material,qty in (recipe.get('input') or {}).items():
                target_materials[material]=max(qty,target_materials.get(material,0))
    options=[];seen=set();labels=set()
    def add(row,args,label,category,score,detail='',confirm=False):
        try:action=materialize(packet,row,args)
        except (ProposalError,TypeError,ValueError,KeyError):return
        action_key=digest(action)
        if action_key in seen:return
        seen.add(action_key)
        # Distinct options cannot collapse into an ambiguous same caption.
        brief=_short(label,'执行当前行动',25)
        if brief in labels:
            n=2;base=brief[:20]
            while f'{base}（{n}）' in labels:n+=1
            brief=f'{base}（{n}）'
        labels.add(brief)
        kind=action['kind'];safety=action_safety(action)
        # Repetition is not a reliable proxy for usefulness. Penalize exact
        # recently performed choices, except active needs/tasks. Do not erase
        # a legal action: it can still be chosen from the fold-out/free input.
        repetitions=sum(act==action for act in history[-5:])
        if kind=='say':score-=min(70,35*repetitions)
        elif category!='生存' and kind not in TERMINALS:score-=min(42,18*repetitions)
        key=digest({'actor':actor,'revision':revision,'candidate':row['id'],'args':args})
        item={'id':key,'candidate_id':row['id'],'args':deepcopy(args),'action':action,
              'label':brief,'category':category,'detail':_short(detail,'',160),
              'risk':safety['risk'],'requires_confirmation':bool(confirm or safety['requires_confirmation']),
              'plan_policy':_policy(kind)}
        # The guard is stable across revisions only while displayed action
        # and concrete terms stay identical. Clients must require both fresh
        # current action ID and matching prior guard before continuing a plan.
        item['guard']=digest({k:item[k] for k in ('action','label','detail','risk','requires_confirmation','plan_policy')})
        if kind=='move':item['continuation']='arrival_if_authorized'
        elif kind=='rest':item['continuation']='recovery_if_authorized'
        elif kind=='civ_practice':item['continuation']='practice_if_authorized'
        options.append((score,item))
    for row in catalog:
        a=row['action'];k=a['kind'];slots=row['slots']
        if k=='say':
            for target in slots['targets']['values']:
                n=names[target];rel=relations.get(target) or {}
                local_job=next((j for j in jobs.values() if j.get('employer')==target and j.get('remaining',0)>0),None)
                title=local_job.get('topic') if local_job else None
                if target in heard:
                    message=heard[target]
                    if local_job and any(word in message for word in ('帮工','报酬','招工','工作','工钱','名额')):
                        words='这份活还有名额吗？';caption='问'+n+'工作名额';score=104
                    elif any(word in message for word in ('一起','愿意','跟我','来吗','邀请','可否')):
                        words='什么时候？你打算怎么安排？';caption='问清'+n+'的邀约';score=120
                    elif any(word in message for word in ('帮忙','困难','急','需要','缺')):
                        words='出了什么事？需要我做什么？';caption='问'+n+'需要什么帮助';score=120
                    elif any(word in message for word in ('？','?','吗','如何','为什么','怎么')):
                        words='你是怎么想的？';caption='回应'+n+'的问题';score=100
                    else:
                        words='你刚才说的是什么事？';caption='接着聊'+n+'的话题';score=99
                elif sect_leader and 'sect_recruit' in active and any(target not in g.get('members',{}) for g in sect_groups.values()):
                    words='要不要先看看我们宗门的情况？';caption='问'+n+'是否有意入宗';score=107
                elif target in learned_from and not any(x.get('kind')=='say' and target in x.get('targets',[]) and x.get('text','').startswith('谢谢你先前教我的') for x in history[-12:]):
                    topic=_topic(learned_from[target])
                    words='谢谢你先前教我的'+topic+'，我准备试一试。';caption='向'+n+'致谢'
                    score=98
                elif sect_leader:
                    # Talk concerns the founder's visible, actual group; no
                    # guarantee of recruitment, loyalty, power or membership.
                    words='你觉得宗门的事该从哪儿着手？';caption='与'+n+'商议山门事务';score=94
                elif local_job and title and knowledge.get(title,{}).get('understanding',0)<400:
                    topic=_topic(title,8);words='我想学'+topic+'，你能指点一下吗？';caption='向'+n+'请教'+topic;score=104 if learning or 'common_work' in active else 83
                elif local_job:
                    job=_short(local_job.get('label'),'这份工作',9);words='这份活什么时候开始？要做些什么？';caption='问'+n+job+'安排';score=82 if earning or 'common_work' in active or drv.get('wealth',0)>.52 else 67
                elif rel.get('interactions',0)>0 and drv.get('affiliation',0)>.58:
                    words='最近怎么样？';caption='找'+n+'续谈近况';score=72
                elif 'common_contact' in active or drv.get('affiliation',0)>.67:
                    words='你好，方便认识一下吗？';caption='向'+n+'打招呼';score=70
                else:
                    # No real conversation hook yet: retain an unassuming
                    # social approach only as an optional secondary action.
                    words='你好。';caption='向'+n+'问好';score=27
                add(row,{'targets':[target],'text':words},caption,'交流',score,'原话：'+words)
                if local_job and not (target in heard and any(x in heard[target] for x in ('帮工','报酬','招工','工作','工钱','名额'))):
                    # The actual locally posted job is a different useful
                    # conversation direction from generic greeting or teaching.
                    # No answer, commitment, eligibility or remaining seat is assumed.
                    job=_short(local_job.get('label'),'这份工作',9)
                    prompt='请问'+job+'什么时候开始？需要做些什么？'
                    add(row,{'targets':[target],'text':prompt},'问'+n+job+'安排','交流',90 if earning or 'common_work' in active else 74,'原话：'+prompt)
        elif k=='move':
            dest=a['destination'];n=locations.get(dest,'相邻地点')
            route=next((x for x in world.get('routes',[]) if x['to']==dest),{})
            mins=route.get('minutes');score=80
            if learning and any(x in n for x in ('药田','学堂','学宫','校园','教室','书院','图书','工坊','实验','研究')):score+=15
            if earning and any(x in n for x in ('市场','坊市','商店','店铺','工坊','商业','集市')):score+=12
            if sect_leader and '山门' in n:score+=16
            if any(x in n for x in ('医','诊','药房')) and max(needs.values())>.75:score+=6
            score-=10*sum(x.get('destination')==dest for x in history[-6:])
            # Going somewhere is the action, not promised exploration, event,
            # or arrival. Current route duration is verified in actor packet.
            add(row,{},'前往'+n,'行程',score,
                '已知相邻路线'+(f'，预计需{mins}分钟' if type(mins)is int else '')+'；到达或发生新事件后重新判断。')
        elif k=='civ_work':
            j=jobs.get(a['job'],{});name=_short(j.get('label'),a['job'],9);wage=j.get('wage')
            wage_text=f'（报酬{wage}{unit}）' if type(wage)is int and wage>0 else ''
            # The employer funding is not public. This is the posted wage,
            # not a guaranteed gain. Actual transfer is assessed by engine.
            add(row,{},f'{name}{wage_text}','生计',89+(18 if earning or 'common_work' in active else 0)+(12 if drv.get('wealth',0)>.60 else 0),
                '完成一次当前已登记工作，挂牌报酬'+str(wage)+unit+'；以真实结算为准。')
        elif k=='civ_teach':
            t=_topic(a['topic'],10);n=names.get(a['target'],'在场人物')
            past=(c.get('teaching') or {}).get(a['target']+':'+a['topic'])
            score=77+8*(learning or drv.get('affiliation',0)>.65)
            if type(past)is int:score-=35
            if learned_from.get(a['target'])==a['topic']:score=20
            add(row,{},'向'+n+'传授'+t,'技艺',score,'你实际掌握的知识；学习效果取决于对方和结算。')
        elif k=='civ_practice':
            course=c.get('practice_courses',{}).get(a['topic'],{})
            add(row,{},'修习'+_short(course.get('label'),a['topic'],15),'技艺',91 if learning else 75, '单次'+str(course['minutes'])+'分钟，实际消耗：'+_cost(course.get('input',{}))+'；下一阶段理解度 '+str(course['target'])+'。',True)
        elif k=='civ_practice_cancel':
            add(row,{},'停止当前修习，已用材料不退回','休息',80,'终止当前练习，不结算新知识且不退回已用物资。',True)
        elif k=='civ_experiment':
            topic=a['topic'];e=(c.get('experiments') or {}).get(topic,{})
            attempts=(c.get('experiments_tried') or {}).get(topic,{})
            score=87+(13 if learning else 0)-min(40,14*attempts.get('attempts',0))
            if attempts.get('last_success'):score-=20
            add(row,{},'试验'+_topic(topic),'技艺',score,'实际消耗：'+_cost(e.get('input',{}))+'；结果待验证。')
        elif k=='civ_produce':
            recipe=(c.get('recipes') or {}).get(a['recipe'],{});product=_topic(a['recipe'])
            outputs=recipe.get('output') or {}
            if len(outputs)==1:product=_topic(next(iter(outputs)))
            add(row,{},'制作'+product,'制作',74+(11 if learning or earning else 0),
                '消耗：'+_cost(recipe.get('input',{}))+'；配方产出以实际结算为准。')
        elif k=='civ_socialize':
            target=a['target'];rel=relations.get(target) or {};n=names.get(target,'在场人物')
            score=64+int(18*drv.get('affiliation',0))+(30 if 'common_contact' in active else 0)
            if target in heard:score-=18
            if not rel and drv.get('affiliation',0)<.6 and 'common_contact' not in active:score=25
            add(row,{},'与'+n+('叙叙近况' if rel.get('interactions',0)>0 else '相识交往'),'交流',score,
                '只发起一次社交接触，不预设感情、对方承诺或主观心理。')
        elif k=='civ_join':
            g=groups.get(a['group'],{});name=_group(a['group'],g)
            add(row,{},'加入'+name,'组织',84 if drv.get('affiliation',0)>.65 else 58,
                '当前身份允许申请加入这一可见群体；变更成员身份，以实际规则结算。',True)
        elif k=='civ_deposit':
            gid=a['group'];res=a['resource'];g=groups[gid];founder=gid in founder_groups
            name=_group(gid,g);priority=founder and ('sect_supply' in active or 'sect_reserve' in active)
            score=(110 if priority else 79 if founder else 32)
            if res in ('food','water') and inv.get(res,0)<=1:score-=48
            elif res in ('food','water'):score-=26
            # Keep visible task goal distinct from automatic reward or
            # fabricated stock. This transfers exactly ONE existing item.
            add(row,{'amount':1},f'向{name}库房存入{_topic(res,8)}×1','组织',score,
                '存入一份自己持有的物资。'+('属于当前系统任务的可能证据。' if priority else ''))
        elif k=='civ_buy':
            seller=a['seller'];resource=a['resource'];of=(c.get('offers') or {}).get(seller+':'+resource,{})
            price=of.get('unit_price',0);need=needs.get(resource,0);lacking=inv.get(resource,0)<target_materials.get(resource,0)
            score=65+int(40*need)+(22 if lacking else 0)
            add(row,{'amount':1},f'向{_short(names.get(seller),"商人",5)}买{_topic(resource,5)}×1（{price}{unit}）','交易',score,
                f'卖方：{names.get(seller,"在场商人")}；当前挂牌单价{price}{unit}，实际扣费并转移现有存货；报价变化需重新确认。')
        elif k=='civ_borrow':
            lender=a['lender'];offer=(c.get('loan_offers') or {}).get(lender+':'+actor,{})
            add(row,{},'接受'+names.get(lender,'在场人')+'的借款','交易',36,
                f'本金{offer.get("amount","未知")}{unit}，还款义务{offer.get("repayment","未知")}{unit}；不保证出借方资金。',True)
        elif k=='civ_repay':
            lender=a['lender']
            add(row,{'amount':1},'向'+names.get(lender,'债权人')+'偿还1'+unit,'交易',59,
                '真实扣除1'+unit+'，仅减少已有债务。')
        elif k=='civ_harvest':
            res=a['resource'];resources=_topic(res,8);need=needs.get(res,0)
            shortage=max(0,target_materials.get(res,0)-inv.get(res,0))
            # Learning context with actual non-basic resource gives gathering
            # a practical purpose, while food/water don't crowd normal play.
            if res=='water' and 'first_water' in active:
                score=79 if sect_leader else 102;label='取水（可选系统委托）';detail='亲自取水，完成后查看委托。'
            elif res in ('food','water'):
                scarce=inv.get(res,0)<1
                score=88+int(24*need) if scarce and need>.43 else 73 if scarce and drv.get('safety',0)>.55 else 13
                label='就地取'+resources+'×1';detail='从这里取一份。'
            elif shortage>0:
                score=94;label='采集'+resources+'×1备料';detail='已有配方或实验实际缺少此材料。'
            elif learning and res not in ('food','water') and inv.get(res,0)<3:
                score=73;label='采集'+resources+'×1';detail='当前地点的可见材料，可供之后实际使用。'
            elif earning and res not in ('food','water') and inv.get(res,0)<2:
                score=58;label='收集'+resources+'×1';detail='从可见存货取出物资，不能直接视作已取得收入。'
            else:
                score=18;label='收集'+resources+'×1';detail='这里还有存货。'
            add(row,{'amount':1},label,'生存' if res in ('food','water') else '材料',score,detail)
        elif k=='civ_consume':
            res=a['resource'];urgency=needs.get(res,0)
            add(row,{'amount':1},'喝水恢复' if res=='water' else '吃1份食物','生存',
                100+int(30*urgency) if urgency>.58 else 9,'使用一份随身'+_topic(res)+'。')
        elif k=='rest':
            add(row,{},'休息恢复体力','休整',112 if needs['fatigue']>.58 else 4,
                '进入休息状态；有新事件、完成或用户中断后重新判断。')
        elif k=='wake':
            add(row,{},'醒来','休整',125,'结束睡眠状态后重新读取当前处境。')
        elif k=='wait':
            busy=bool(world.get('busy'));sleeping=bool(cog.get('sleeping'))
            add(row,{},'继续赶路' if busy else '继续休息' if sleeping else '短暂等待','休整',130 if busy else 56 if sleeping else 3,
                '按世界实际下一个时点结算，其他人物仍自主行动。')
        # No invented attacks, dialogues, teleportation, high-level gameplay
        # rules not implemented by M9, infinite rewards or NPC control.
    ranked=sorted(options,key=lambda item:(-item[0],item[1]['id']))
    primary=[];counts=defaultdict(int)
    # A bounded category-aware slate. Choose real meaningful alternatives;
    # there is no quota to fill with unrelated rest/look/ask/explore.
    useful=[(score,item) for score,item in ranked if score>=35]
    limit=min(MAX_PRIMARY,max(4,len({x['category'] for _,x in useful})+2))
    for score,item in useful:
        if len(primary)>=limit:break
        if counts[item['category']]:continue
        primary.append(item);counts[item['category']]+=1
    for score,item in useful:
        if len(primary)>=limit:break
        if item in primary or counts[item['category']]>=3:continue
        primary.append(item);counts[item['category']]+=1
    # If only one genuine action is possible (e.g. in transit), it stays one.
    # With no meaningful alternative offer the available wait, not fake tasks.
    if not primary and ranked:
        primary=[next((item for _,item in ranked if item['action']['kind']=='wait'),ranked[0][1])]
    ids={item['id'] for item in primary}
    more=[item for _,item in ranked if item['id'] not in ids][:MAX_MORE]
    return {'schema':SCHEMA,'actor':actor,'revision':revision,'primary':primary,'more':more}


def _decision_steps(chapter):
    """Fresh, witnessed opportunities, never the actor's whole world map.

    Use the accepted patch, not prose matching, hidden facts or predictions.
    Actual options are still intersected with the current executable list.
    """
    local=chapter.get('continuity') or {}
    patch=local.get('patch') or {}
    done={tuple(step[:2]) for step in local.get('actions',[])}
    incidents=set(patch.get('open',())) | set(patch.get('advance',()))
    sites=patch.get('places',[])
    leads={('inspect',name) for name in incidents}
    # One background landmark on its own is not a fork. A departure gives
    # the player a concrete reason to take even a previously known route.
    if incidents or len(sites)>1:
        leads.update(('visit',name) for name in sites)
    leads.update(('visit',dest) for dest in patch.get('leave',{}).values())
    for target,_ in patch.get('follow',{}).values():
        leads.update((('visit',target),('inspect',target)))
    return leads-done


def local_choices(bundle, packet, stage, chapter=None):
    """Ordinary M9 time still passes while walking to a discovered landmark
    or following an incident. Bind that intent separately from plain wait.
    """
    from ane_engine.native_continuity import options
    if not stage or (packet.get('cognition') or {}).get('sleeping') or (packet.get('civilization') or {}).get('practice_session'):
        return bundle
    wait=next((r for r in action_catalogue(packet) if r['action']=={'kind':'wait'}),None)
    if not wait:
        return bundle
    extra=[]
    for kind,name,label in options(stage):
        local=[kind,name]
        binding={'actor':bundle['actor'],'revision':bundle['revision'],'candidate':wait['id'],'args':{},'local':local}
        item={'id':digest(binding),'candidate_id':wait['id'],'args':{},'action':{'kind':'wait'},
              'local_step':local,'label':label,'category':'现场','detail':'','risk':'ordinary',
              'requires_confirmation':False,'plan_policy':'stop_after'}
        item['guard']=digest({'local':local,'at':stage['at'],'site':stage['site']})
        extra.append(item)
    if (chapter and chapter.get('player')==bundle['actor'] and chapter.get('schema')=='tw.native-scene/1'
            and not (packet.get('world') or {}).get('busy')):
        # Empty is intentional after a self-contained reply. Keep *every*
        # bound action available on demand, including a repeat inspection.
        leads=_decision_steps(chapter)
        primary=[x for x in extra if tuple(x['local_step']) in leads]
        more=[x for x in extra if x not in primary]+bundle['primary']+bundle['more']
        return {**bundle,'primary':primary,'more':more,'scene_focus':True}
    if not extra:
        return bundle
    ranked=extra+bundle['primary']
    return {**bundle,'primary':ranked[:5],'more':ranked[5:]+bundle['more']}


def validate_scene_choice(packet,bundle,choice_id,revision):
    """Server re-creates bundle. Its presentation is not authority to edit an
    action, reuse an old revision, or execute a missing private candidate."""
    require(isinstance(bundle,dict) and bundle.get('schema')==SCHEMA and bundle.get('actor')==packet.get('actor')
            and type(revision)is int and bundle.get('revision')==revision,'stale/wrong character scene choice')
    require(isinstance(choice_id,str),'scene choice ID required')
    matches=[x for x in bundle.get('primary',[])+bundle.get('more',[]) if x.get('id')==choice_id]
    require(len(matches)==1,'scene choice missing or duplicated');selected=matches[0]
    cat={x['id']:x for x in action_catalogue(packet)}
    require(isinstance(selected.get('candidate_id'),str) and selected['candidate_id'] in cat,'scene action no longer available')
    row=cat[selected['candidate_id']];action=materialize(packet,row,selected['args'])
    binding={'actor':packet['actor'],'revision':revision,'candidate':row['id'],'args':selected['args']}
    if 'local_step' in selected:
        binding['local']=selected['local_step']
        require(action=={'kind':'wait'},'invalid local action')
    require(action==selected.get('action') and digest(binding)==choice_id,'scene choice modified')
    return action


def validate_scene_plan(packet,bundle,choice_ids,revision):
    """Read-only plan preview; never a future action token or a reservation.
    Only individually legal, current, explicitly selected steps may appear.
    The conservative check never credits hoped-for earnings/harvest/rewards.
    Every real execution MUST revalidate a freshly materialized current step.
    """
    require(type(revision)is int and isinstance(bundle,dict) and bundle.get('revision')==revision
            and bundle.get('actor')==packet.get('actor') and bundle.get('schema')==SCHEMA,'选项已过期，请刷新')
    require(isinstance(choice_ids,list) and 1<=len(choice_ids)<=MAX_PLAN and all(isinstance(x,str) and len(x)==20 for x in choice_ids),'请选择1–8项当前行动')
    byid={x['id']:x for x in bundle.get('primary',[])+bundle.get('more',[])}
    seen=set();conflicts=[];steps=[]
    def reject(code,message,positions):
        entry={'code':code,'message':message,'steps':sorted(set(positions))}
        if entry not in conflicts:conflicts.append(entry)
    for i,key in enumerate(choice_ids,1):
        if key in seen:
            reject('duplicate','同一行动不可在一次多选中重复提交；若需重复，请另行明确次数。',[i,choice_ids.index(key)+1]);continue
        seen.add(key)
        if key not in byid:
            reject('unavailable','选项已不在当前场景，请刷新后重选。',[i]);continue
        try:action=validate_scene_choice(packet,bundle,key,revision)
        except (ProposalError,TypeError,KeyError,ValueError):
            reject('unavailable','行动前提已变化，请重新选择。',[i]);continue
        steps.append({'step':i,**deepcopy(byid[key]),'action':action})
    c=packet.get('civilization') or {};w=packet.get('world') or {};spends=defaultdict(int);sources=defaultdict(list)
    def spend(key,cost,available,where,label):
        spends[key]+=cost;sources[key].append(where)
        if spends[key]>available:
            reject('resource_conflict',f'{label}的合计用量超过当前可用量（{available}）；不预支尚未获得的资源。',sources[key])
    terminal=[x for x in steps if x['action']['kind'] in TERMINALS]
    if len(terminal)>1:
        reject('multiple_scene_exits','不能把多个目的地、休息、醒来或等待同时排进当前场景计划。',[s['step'] for s in terminal])
    for item in terminal:
        if item['step']!=len(choice_ids):
            reject('scene_boundary','移动、休息、修习、醒来或等待必须放在最后；新场景需重新选择。',[item['step'],*range(item['step']+1,len(choice_ids)+1)])
    joins=[x['step'] for x in steps if x['action']['kind'] in COMMITMENTS]
    if len(joins)>1:
        reject('multiple_commitments','多个组织身份或承诺需分开确认。',joins)
    for step in steps:
        x=step['action'];i=step['step'];k=x['kind'];res=x.get('resource');amt=x.get('amount',1)
        own=c.get('inventory') or {};cash=c.get('cash',0);stock=c.get('stocks') or {}
        if k in ('civ_deposit','civ_consume'):
            spend(('inventory',res),amt,own.get(res,0),i,_topic(res))
        elif k in ('civ_produce','civ_experiment','civ_practice'):
            entry=(c.get('recipes') or {}).get(x.get('recipe'),{}) if k=='civ_produce' else (c.get('practice_courses' if k=='civ_practice' else 'experiments') or {}).get(x.get('topic'),{})
            for r,n in (entry.get('input') or {}).items():spend(('inventory',r),n,own.get(r,0),i,_topic(r))
        elif k=='civ_harvest':
            spend(('stock',res),amt,stock.get(res,0),i,'本地'+_topic(res)+'库存')
        elif k=='civ_work':
            job=(c.get('jobs') or {}).get(x['job'],{})
            spend(('job',x['job']),1,job.get('remaining',0),i,_short(job.get('label'),'岗位'))
        elif k=='civ_buy':
            key=x['seller']+':'+res;offer=(c.get('offers') or {}).get(key,{})
            spend(('cash',),amt*offer.get('unit_price',0),cash,i,'现金')
            spend(('offer',key),amt,offer.get('amount',0),i,_topic(res)+'挂牌数量')
        elif k=='civ_repay':
            debt=(c.get('debts') or {}).get(x['lender']+':'+packet['actor'],{})
            spend(('cash',),amt,cash,i,'现金')
            spend(('debt',x['lender']),amt,debt.get('outstanding',0),i,'债务余量')
        elif k=='civ_withdraw':
            group=(c.get('groups') or {}).get(x['group'],{})
            spend(('vault',x['group'],res),amt,(group.get('vault') or {}).get(res,0),i,'公共库房'+_topic(res))
        elif k in ('pay','buy'):
            spend(('world_balance',),amt if k=='pay' else x['price'],w.get('balance',0),i,'现金')
        if k in ('give','buy') and x.get('item'):
            spend(('item',x['item']),1,1,i,'同一物品')
    return {'schema':PLAN_SCHEMA,'actor':packet['actor'],'revision':revision,'ok':not conflicts,
            'conflicts':conflicts,'steps':steps,'requires_confirmation':len(choice_ids)>1 or any(s['requires_confirmation'] for s in steps),
            'requires_revalidation':len(choice_ids)>1,
            'note':'每步重新读取世界，重新验证行动、地点、对象、权限、库存与价格。任何失败或新场景停止剩余计划；本预检不锁定资源，也不会推进时间。'}
