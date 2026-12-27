"""Versioned optional system tasks; every award is a transfer from initial finite stock.
All progress is derived from accepted M9 results plus committed system receipts.
"""
from copy import deepcopy
import re
MERIT='tw_merit'
VERSION='tw.system.cards/1'
RESERVE=12
STARTER='starter'
WATER='first_water'
QUESTS={
 'common_work':('主线一 · 建立生计','完成一项已登记且真实结算的本地工作。',3,()),
 'common_contact':('主线二 · 建立来往','与他人发生一次真实交往；不要求对方喜欢或答应你。',3,('common_work',)),
 'sect_supply':('主线一 · 安顿山门','将至少一单位普通物资存进本人创立宗门的库房。',2,()),
 'sect_recruit':('主线二 · 开门纳新','一名原本不在宗门中的人物自行决定加入，且当前仍为成员。交谈或邀请不会直接成为成员。',2,('sect_supply',)),
 'sect_reserve':('主线三 · 充实宗门库房','完成至少两笔不同的真实入库，宗门目前至少有三单位普通物资。',2,('sect_recruit',)),
 WATER:('可选补给委托','亲自完成一次已结算的取水。此项不是宗门主线。',4,())
}
PROFILES={'common':('common_work','common_contact',WATER),'sect_founder':('sect_supply','sect_recruit','sect_reserve',WATER)}
LABELS={'food':'食物','water':'清水','herbs':'药草',MERIT:'贡献点','materials':'材料','parts':'零件'}
def need(condition,msg):
    if not condition:raise ValueError(msg)

def is_founder(role):
    return isinstance(role,str) and any(s in role for s in ('宗主','掌门','创立者','创始人','宗门主人'))

def sect_title(cfg,sc):
    a=cfg['actor'];p=sc['actors'][a]
    return cfg['family']=='东方仙侠' and cfg['subgenre']=='宗门收徒' and is_founder(p.get('occupation'))

def configure_offline_sect(m):
    """A founder opening is a real spatial/social initialization, not a title pasted onto a laborer."""
    cfg=m['textworld'];sc=m['scenario'];a=cfg['actor']
    if m['scenario_origin']!='system_assumption' or not sect_title(cfg,sc):return
    w=sc['world_state'];c=sc['civilization'];p=w['positions'][a]
    group=c['groups'].get('opening_sect')
    need(group and group['founder']==a,'创立者缺少实际宗门组织')
    # Preserve physical internal IDs for old routes/saves/tests; this NEW root describes a different setting.
    w['places'][p].update(label='宗门议事厅',description='旧木案、空账册与初建宗门的库房交接处；山门登记尚未完善。')
    if 'outer_court'==p and 'mountain_gate' not in w['places']:
        w['places']['mountain_gate']={'label':'宗门山门','description':'通往山下坊市的山门，有来往访客；无人被预定为弟子。'}
        for origin,dest in ((p,'mountain_gate'),('mountain_gate',p),('mountain_gate','market'),('market','mountain_gate')):
            if origin in w['places'] and dest in w['places']:w['edges'].append({'from':origin,'to':dest,'minutes':10})
        c['stocks']['mountain_gate']={'food':3,'water':4};c['reserves']['mountain_gate']={'water':4}
    if cfg['system']['enabled'] and 'herbs' not in c['reserves'][p]:
        c['reserves'][p]['herbs']=4
        m['assumptions'].append('开局系统药草储备为4单位（创世有限物资分布，计入初始守恒）；礼包最多可转移2单位。')
    group['goal']='建立可维持的宗门，先做好库房、人员和日常事务安排'
    sc['actors'][a]['aspirations']=['安顿初建宗门','与来访者协商互惠安排','在真实资源范围内改善宗门事务']
    fact=cfg['character_fields'].get('identity')
    if fact is None or not is_founder(fact['value']):
        cfg['character_fields']['identity']={'value':sc['actors'][a]['occupation'],'origin':'system_assumption'}
        sc['actors'][a].setdefault('creation_details',{})['identity']=deepcopy(cfg['character_fields']['identity'])
    m['opening']={'text':'初建宗门的议事厅内，创立者面前是一份尚未填满的库房账册。山门已经存在，组织却尚待建立稳定的成员与物资来源。山下坊市和药田可以实际抵达，邻近人物各有生计，尚没有任何人保证拜师。','origin':'system_assumption','status':'proposed'}
    m['assumptions'].append('创世实际组织 opening_sect：玩家为唯一创立者，初态成员1人，状态待发展；议事厅、山门、药田及坊市连接，以账本记录物资。访客未来是否加入由其自主行动。')

def configure_system(m, *, model=False):
    """Initialize ONLY a new draft. No old-save migration, no post-root grant."""
    cfg=m['textworld'];sy=cfg['system']
    if not sy['enabled']:return
    sc=m['scenario'];a=cfg['actor'];station=sc['world_state']['positions'][a];c=sc['civilization']
    old_profile=sy.get('quest_profile')
    # The model-created founder scenario must actually include a founder group
    # at the known initial place; a textual NPC promise is not one.
    founder=sect_title(cfg,sc)
    if model and old_profile=='sect_founder':need(founder,'宗门创世须保持玩家的真实宗主身份')
    gid=None
    if founder:
        groups=[k for k,g in c.get('groups',{}).items() if g.get('founder')==a and g.get('place')==station and g.get('type')=='religious']
        need(len(groups)==1,'宗主模式需在开局地点定义一个实际宗门（宗教组织），玩家为创立者')
        gid=groups[0]
    sy.update(station=station,generation=2,quest_profile='sect_founder' if founder else 'common',quest_group=gid)
    # The fixed 12 points predate this version. New gifts use the ordinary
    # already allocated location reserve, never rewrite author material inventories.
    need(c.get('reserves',{}).get(station,{}).get(MERIT)==RESERVE,'系统初始贡献金库必须为12')
    m['assumptions'].append('新版系统绑定玩家：预留12贡献点总量；礼包/阶段奖励仅从现有有限储备转移。普通物资用尽时不凭空补发。')
    from .shop_catalog import fund_initial
    fund_initial(m)

def validate_system(sc,sy,cfg=None):
    keys={'enabled','owner','station'}
    if set(sy)==keys:return  # Legacy root/constructor contract.
    need(set(sy)==keys|{'generation','quest_profile','quest_group'} and type(sy['generation'])is int and sy['generation']==2 and sy['enabled'] is True,'系统版本或字段无效')
    kind=sy['quest_profile'];gid=sy['quest_group']
    need(kind in PROFILES,'系统任务分类无效')
    if cfg is not None:need((kind=='sect_founder')==sect_title(cfg,sc),'系统任务分类与创世身份不一致')
    if kind=='common':need(gid is None,'通用系统不能绑定宗门任务')
    else:
        groups=sc['civilization'].get('groups',{})
        g=groups.get(gid)
        need(sum(x.get('type')=='religious' and x.get('founder')==sy['owner'] and x.get('place')==sy['station'] for x in groups.values())==1,
             '宗门绑定须唯一')
        need(isinstance(g,dict) and g.get('type')=='religious' and g.get('founder')==sy['owner'] and
             g.get('members',{}).get(sy['owner'])=='founder' and g.get('place')==sy['station'],'系统绑定的初始宗门不一致')

def root_of(k):
    return k.record_at(1) if hasattr(k,'record_at') else k.records()[0]

def receipts(rows,actor):
    return [e['textworld_receipt'] for e in rows if e.get('kind')=='civ_upgrade' and e.get('textworld_receipt',{}).get('actor')==actor]

def claimed(prev,item):
    return next((r for r in prev if r['command']['operation']=='claim' and r['command']['item']==item),None)

def _seq(result):
    m=re.match(r'b(\d+):',result.get('id',''))
    return int(m.group(1))+1 if m else 0

def _accepted(state,a,kind,match=lambda x:True):
    return [r for r in state['history'].get(a,[]) if r.get('status')=='accepted' and r.get('action',{}).get('kind')==kind and match(r['action'])]

def reward_for(root,item,sy):
    if item!=STARTER:return {MERIT:QUESTS[item][2]}
    initial=root['civilization']['reserves'][sy['station']]
    amount=2 if sy['quest_profile']=='sect_founder' else 1
    wanted={'food':amount,'water':amount}
    if sy['quest_profile']=='sect_founder':wanted['herbs']=2
    # Root fixes reward entitlement; later consumption may make the promised
    # finite stock unavailable and the card will show that instead of minting.
    return {MERIT:2,**{k:min(v,initial.get(k,0)) for k,v in wanted.items() if initial.get(k,0)>0}}

def _task_progress(item,s,a,sy,root):
    gid=sy.get('quest_group');c=s['civilization'];group=c['groups'].get(gid)
    if item==STARTER:return 1,1,None,'绑定后即可领取；未领取前不会增加资产。'
    if item==WATER:proof=_accepted(s,a,'civ_harvest',lambda x:x.get('resource')=='water' and x.get('amount',0)>=1)
    elif item=='common_work':proof=_accepted(s,a,'civ_work')
    elif item=='common_contact':
        proof=_accepted(s,a,'civ_socialize')+_accepted(s,a,'say',lambda x:bool(x.get('targets')))
    elif item in ('sect_supply','sect_recruit','sect_reserve'):
        if not group or group.get('founder')!=a or group.get('members',{}).get(a)!='founder':
            return 0,1,None,'宗门已不存在或创立者资格发生变化。'
        if item=='sect_supply':
            proof=_accepted(s,a,'civ_deposit',lambda x:x.get('group')==gid and x.get('resource')!=MERIT)
        elif item=='sect_recruit':
            initial_members=root['civilization']['groups'][gid]['members']
            proof=[r for b in group['members'] if b!=a and b not in initial_members
                   for r in _accepted(s,b,'civ_join',lambda x:x.get('group')==gid)]
        else:
            proof=[r for b in s['actors'] for r in _accepted(s,b,'civ_deposit',lambda x:x.get('group')==gid and x.get('resource')!=MERIT)]
            total=sum(v for k,v in group['vault'].items() if k!=MERIT)
            proof.sort(key=_seq)
            return min(total,3),3,proof[-1] if len(proof)>=2 and total>=3 else None,'当前库房普通物资：'+str(total)+'；真实入库笔数：'+str(len(proof))+'，至少两笔。'
    else:raise ValueError('unknown quest')
    proof.sort(key=_seq)
    return min(len(proof),1),1,proof[0] if proof else None,('已找到真实事件' if proof else '尚无符合条件的真实事件')

def quest_snapshot(root,meta,s,rows,actor,item=None):
    """Internal read-only snapshot inside the host's transaction."""
    cfg=meta['textworld'];sy=cfg['system']
    if not sy['enabled']:return []
    need(actor==cfg['actor']==sy['owner'],'系统仅绑定玩家本人')
    pr=receipts(rows,actor);rev=len(rows);legacy=sy.get('generation')!=2
    items=(WATER,) if legacy else (STARTER,)+PROFILES[sy['quest_profile']]
    here=s['world']['positions'][actor]==sy['station'] and actor not in s['world']['busy']
    stock=s['civilization']['reserves'][sy['station']]
    cards=[]
    if item is None:
        cards.append({'id':'binding','kind':'binding','title':'系统绑定完成','text':'系统只绑定当前玩家；人物仍自主行动，不会按系统指令强制服从。','status':'已绑定','available':False,'item':None,'operation':None,'rewards':{},'progress':{'current':1,'target':1},'seq':1})
    for task in items:
        if item is not None and task!=item:continue
        rec=claimed(pr,task)
        if task==STARTER:
            title,desc,_,prev='新手礼包','开局有限储备已登记，领取才实际入账。',2,()
        else:title,desc,_,prev=QUESTS[task]
        cur,target,r,detail=_task_progress(task,s,actor,sy,root)
        rewards=reward_for(root,task,sy)
        unlock=all(claimed(pr,x) is not None for x in prev)
        # Keep legacy / optional first_water callable even without new gifts.
        done=(task==STARTER or r is not None)
        affordable=all(stock.get(k,0)>=v for k,v in rewards.items())
        available=bool(not rec and unlock and done and here and affordable)
        status='已领取' if rec else '待解锁' if not unlock else '尚未完成' if not done else '返回补给站领取' if not here else '储备不足' if not affordable else '可领取'
        seq=rec['revision'] if rec else max([1,_seq(r) if r else 1]+[claimed(pr,x)['revision'] for x in prev if claimed(pr,x)])
        evidence=rec.get('evidence') if rec else (r['id'] if r else None)
        cards.append({'id':task,'kind':'gift' if task==STARTER else 'quest','title':title,'text':desc,'status':status,
             'available':available,'item':task,'operation':'claim','rewards':rewards,'progress':{'current':cur,'target':target,'detail':detail,'evidence':evidence},
             'seq':seq,'claimed':bool(rec),'reward_text':'、'.join(str(n)+LABELS.get(k,k) for k,n in rewards.items())})
    if item is not None:need(bool(cards),'未知系统任务')
    return cards

def system_cards(w,actor,after=0):
    """Current cards and committed receipts since a revision cursor; no fabricated chat event."""
    from .adapter import metadata
    k=w.kernel
    with k.db:
        k.db.execute('BEGIN')
        rows=k.system_event_rows() if hasattr(k,'system_event_rows') else k.records()
        meta=metadata(w);cfg=meta['textworld'];need(actor==cfg['actor'],'wrong player binding')
        need(type(after)is int and 0<=after<=len(rows),'invalid system card cursor')
        if not cfg['system']['enabled']:return {'schema':VERSION,'revision':len(rows),'cards':[],'events':[]}
        cards=quest_snapshot(root_of(k),meta,k.state(),rows,actor)
        events=[]
        for c in cards:
            if c['seq']>after and c['kind']=='binding':
                events.append({'id':'binding:1','kind':'binding','seq':1,'title':c['title'],'text':c['text']})
            elif c['seq']>after and not c.get('claimed',False) and c['status']!='待解锁':
                events.append({'id':'card:'+c['id']+':'+str(c['seq']),'kind':c['kind'],'seq':c['seq'],
                               'title':c['title'],'text':c['text'],'status':c['status'],'item':c['item']})
        for r in receipts(rows,actor):
            if r['revision']>after:
                events.append({'id':'receipt:'+str(r['revision']),'seq':r['revision'],'kind':'receipt',
                     'title':{'claim':'已结算领取','buy':'已结算兑换','use':'已使用物品'}[r['command']['operation']],
                     'item':r['command']['item'],'delta':deepcopy(r['player_delta']),'station':r['station'],'evidence':r['evidence'],**({'effect':deepcopy(r['effect'])} if 'effect' in r else {})})
        return {'schema':VERSION,'revision':len(rows),'cards':cards,'events':sorted(events,key=lambda e:(e['seq'],0 if e['kind']=='receipt' else 1,e['id']))}
