"""Only the initial bound player's knowable facts; never send author-only source or archives."""
import hashlib,json
from .adapter import need

LABELS={'food':'食物','water':'饮水','herbs':'药草','materials':'材料','parts':'零件','tw_merit':'贡献点'}

def _collect(sc,conf,actor,initial_observations=()):
    from presentation_units import resource_quantity,currency_for_metadata
    coin=currency_for_metadata(conf)
    cfg=conf.get('textworld',{});actor=cfg.get('actor') if actor is None else actor
    need(actor==cfg.get('actor') and actor in sc.get('actors',{}),'开篇视角必须绑定玩家')
    root_person=sc['actors'][actor];world=sc.get('world_state') or sc.get('world') or {}
    civ=sc.get('civilization') or {};place=world['positions'][actor];loc=world['places'][place]
    facts=[]
    def add(kind,text):
        if isinstance(text,str) and text.strip() and text not in {f['text'] for f in facts}:
            facts.append({'id':'I'+str(len(facts)+1),'kind':kind,'text':text})
    name=root_person.get('name',actor)
    add('identity','我的姓名是'+name+'，当前身份是'+str(root_person.get('occupation','未设定'))+'。')
    creation=root_person.get('creation_details',{})
    for k,label in [('age','年龄'),('gender','性别'),('appearance','外貌'),('personality','性格'),('background','本人经历'),('talents','自认擅长'),('abilities','能力设定候选（不能当成已掌握的执行权限）')]:
        v=creation.get(k,{}).get('value')
        if type(v)is int or isinstance(v,str):add('profile',label+'：'+str(v))
    if 'background' not in creation:
        bg=root_person.get('background',{})
        if isinstance(bg,dict):
            for key in ('personal','entry_background'):
                if isinstance(bg.get(key),str):add('profile','本人经历：'+bg[key])
    for goal in root_person.get('aspirations',[]):
        if isinstance(goal,str):add('goal','我的当前愿望：'+goal+'（未完成）。')
    time=conf.get('time_origin')
    if isinstance(time,str) and time!='待确认':add('time','世界开局时间：'+time+'。')
    add('place','我目前所在地点：'+str(loc.get('label',place))+'。')
    if conf.get('scenario_origin')=='system_assumption' and isinstance(loc.get('description'),str):
        add('scene','我眼前的场所：'+loc['description'])
    for gid,g in sorted(civ.get('groups',{}).items()):
        role=g.get('members',{}).get(actor)
        if role is None or g.get('place')!=place:continue
        if role=='founder':
            label='初建宗门' if gid=='opening_sect' else gid
            add('organization','我确实是'+label+'的创立者，眼下已有'+str(len(g['members']))+'名正式登记成员（含自己）；不是凭称号自动获得其他人的效忠。')
            vault=g.get('vault',{})
            add('organization','宗门当前库房：'+('、'.join(resource_quantity(LABELS.get(k,k),v,coin) for k,v in sorted(vault.items()) if v>0) or '尚无已登记物资')+'。')
    sy=cfg.get('system',{})
    if sy.get('enabled') is True and sy.get('owner')==actor and sy.get('generation')==2:
        add('system','开局时系统已绑定我本人。初始新手礼包尚未领取，不应把待领奖励写成现有物资。')
        add('system',''+('当前宗门主线要求安顿山门、等待真正自主加入的成员、充实库房。' if sy.get('quest_profile')=='sect_founder' else '当前主线是立足生计、建立真实来往。')+'任务进度由已结算行动决定。')
    for edge in world.get('edges',[]):
        if edge.get('from')==place:
            dest=world['places'][edge['to']].get('label',edge['to'])
            add('route','从这里可以前往'+str(dest)+'，需要约'+str(edge['minutes'])+'分钟。')
    cash=civ.get('cash',{}).get(actor)
    if type(cash)is int:add('resources','我当前可支配货币余额：'+str(cash)+'。')
    for k,n in sorted(civ.get('inventories',{}).get(actor,{}).items()):
        if type(n)is int and n>0:add('resources','当前储备（仅供核对，非正文素材）：'+resource_quantity(LABELS.get(k,k),n,coin)+'。')
    # Only relationships / knowledge available to this actor. Never expose another actor's
    # profile, private memories, specific financial status, motives, or hidden appearance labels.
    rel=civ.get('relations',{}).get(actor,{})
    if 'people'in civ:rel=civ['people'].get(actor,{}).get('relations',{})
    unknown=0
    for other,dest in world.get('positions',{}).items():
        if other==actor or dest!=place:continue
        if other in rel:
            add('nearby','同地有我已经认识的人：'+str(sc['actors'][other].get('name',other))+'。')
        else:
            unknown+=1
    if unknown:add('nearby','同地还有'+str(unknown)+'名尚未确认身份的人。')
    for jid,j in sorted(civ.get('jobs',{}).items()):
        if j.get('place')==place and j.get('employer')!=actor:
            add('opportunity','当地已登记的工作：'+str(j.get('label',jid))+'，报酬'+str(j.get('wage'))+'；不代表已接受、完成或必然获得该岗位。')
    known_hist=[]
    for h in conf.get('historical_archive',[]):
        if actor in h.get('known_to',[]) and h.get('status')=='confirmed':
            known_hist.append(h['text'])
            add('known_history','我开局前已经获知：'+h['text'])
    wc=conf.get('world_context',{})
    for co in wc.get('conflicts',[]) if isinstance(wc,dict) else []:
        if actor in co.get('known_to',[]):add('known_context','我开局已经知道的处境：'+co['text'])
    for o in initial_observations:
        if isinstance(o,dict) and o.get('actor')==actor and o.get('time')==0 and o.get('kind','schedule')=='schedule':
            if isinstance(o.get('text'),str):
                if o['text'].startswith('开局前我已知的历史：') and o['text'].split('：',1)[-1] in known_hist:continue
                add('known_observation',o['text'])
    return {'schema':'tw.opening.facts/1','actor':actor,'facts':facts,'source_hash':hashlib.sha256(
       json.dumps(facts,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()}

def initial_facts_from_runtime(root,actor=None,initial_observations=()):
    """Trusted caller supplies the immutable confirmed root and any confirmed opening observations.
    Unknown future observations and other actors' knowledge are discarded. No world advancement.
    """
    need(isinstance(root,dict) and root.get('kind')=='root' and 'textworld_genesis' in root,'无已确认的创世根事件')
    return _collect(root,root['textworld_genesis'],actor,initial_observations)

def initial_facts(manifest,actor=None):
    """Author-preview-only version of the player-view facts; proposed histories tentatively known
    only after approval. This does not initialize the world.
    """
    from .adapter import validate
    from .structured import confirmed_projection
    report=validate(manifest);need(report['ok'],'须先通过创世一致性校验')
    m=confirmed_projection(manifest)
    # M9 archive records marked proposed are never shown as confirmed opening facts.
    return _collect(m['scenario'],m,actor,[o for o in m.get('initial_events',[]) if o.get('status') in ('confirmed','proposed')])
