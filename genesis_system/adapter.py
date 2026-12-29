"""A bounded, offline M9-WGS adapter for TextWorld. Pure stdlib, no model or network."""
import copy
import json
import random
import re
import secrets
from pathlib import Path

# The package containing the original top-level M9 'engine' must be on PYTHONPATH.
from engine import genesis, civilization
from engine.acwk import Kernel
from .genre_templates import public_variants, build_variant

ROOT = Path(__file__).resolve().parent
SHORT_ID = re.compile(r"[A-Za-z0-9_.:-]{1,100}\Z")
MERIT = 'tw_merit'
VERSION = 'textworld.genesis/1'
PROFILE = {'name','gender','age','appearance','personality','background','identity','talents','abilities','extra'}
GOODS = {'ration':('粮食','food',2), 'water':('清水','water',1)}
TASK = 'first_water'
NAMES = ('沈禾','陆青','唐槿','季原','顾晴','柳川','宁远','林溪')


def need(condition, msg):
    if not condition:
        raise ValueError(msg)


def txt(s, size=360):
    need(isinstance(s,str) and 0<len(s.strip())<=size,'invalid or overlong text')
    return s.strip()


def catalogue(path=None):
    raw=json.loads(Path(path or ROOT/'catalog.json').read_text(encoding='utf-8'))
    items={}
    for title,subs,template,places,roles,pending in raw['families']:
        need(title not in items and template in ('cultivation','future','urban','general'),'invalid catalogue')
        items[title]={'subgenres':subs.split('|'),'template':template,'places':places.split('|'),
                      'roles':roles.split('|'),'pending':pending,'variants':public_variants(title)}
    return {**{k:raw[k] for k in ('schema','entry','tags','difficulty')},'families':items}


def _generic(f):
    places=dict(zip(('hub','exchange','worksite'),({'label':x} for x in f['places'])))
    actors={a:{'name':n,'occupation':r,'aspirations':[g],'values':['自己做决定'],
               'preferences':{'purpose':.4+i*.2,'security':.7-i*.1},
               'personality':{'cooperation':.55+i*.1,'trust':.5-i*.08}}
            for i,(a,n,r,g) in enumerate(zip('abc',('林溪','顾晴','季原'),f['roles'],
                                               ('在新地方谋生','维持手里的工作','找到合适的交易机会')))}
    ws={'places':places,'edges':[{'from':x,'to':y,'minutes':20} for x in places for y in places if x!=y],
        'positions':{'a':'hub','b':'hub','c':'exchange'},'items':{},'accounts':dict.fromkeys(actors,0),'organizations':{}}
    civ={'cash':{'a':4,'b':12,'c':18},'inventories':{a:{'food':2,'water':2} for a in actors},
         'stocks':{p:{'food':6,'water':8,'materials':5} for p in places},
         'reserves':{p:{'water':18,'food':16} for p in places},
         'regeneration':{p:{'water':{'amount':1,'period':60}} for p in places},
         'jobs':{'shift':{'place':'hub','employer':'b','wage':1,'capacity':2,'label':'本地短工'}}}
    return dict(actors=actors,world_state=ws,civilization=civ,resources={})


def propose(source, selection=None, *, fmt='text', catalog=None):
    """Draft, never a paid request. A proposal is not an initialized world."""
    c=catalog or catalogue()
    given={} if selection is None else copy.deepcopy(selection)
    fields={'family','subgenre','title','character','entry','difficulty','tags','system','player',
            'book_memory','rebirth_at','rules','random_profile','seed','opening_mode','randomized_values'}
    need(isinstance(given,dict) and not (set(given)-fields),'unknown setup field')
    from .randomizer import provenance_for,CONFIG_FIELDS,CHARACTER_FIELDS
    random_meta=given.get('randomized_values',{})
    need(isinstance(random_meta,dict) and set(random_meta)<=set(CONFIG_FIELDS)|{'character.'+k for k in CHARACTER_FIELDS},'randomized_values 无效')
    family=given.get('family','自定义');need(family in c['families'],'unknown family')
    f=c['families'][family]; subtype=given.get('subgenre',f['subgenres'][0])
    need(subtype in f['subgenres'],'unknown subgenre')
    seed=given.get('seed',secrets.randbits(52));need(type(seed) is int and 0<=seed<2**53,'invalid random seed')
    rng=random.Random(seed);entry=given.get('entry','原住民')
    need(entry in c['entry'],'unknown entry')
    # Random excludes entry modes requiring the user's timeline/book memories when inputs are absent.
    actual_entry=rng.choice([e for e in ('魂穿','身穿','原住民','重生','穿书') if
                             (e!='重生' or given.get('rebirth_at')) and (e!='穿书' or given.get('book_memory'))]) if entry=='随机穿越' else entry
    diff=given.get('difficulty','普通');need(diff in c['difficulty'],'unknown difficulty')
    tags=given.get('tags',[]);need(isinstance(tags,list) and len(tags)<=30,'invalid tags')
    tags=list(dict.fromkeys(txt(t,24) for t in tags))
    flag=given.get('system','系统' in tags);need(type(flag) is bool,'system must be boolean')
    # System is a feature toggle, not a tone/permission carried implicitly by model text.
    need('system' not in given or flag or '系统' not in tags,'system tag conflicts with explicit off')
    who=given.get('player','a');need(isinstance(who,str) and SHORT_ID.fullmatch(who),'invalid player identifier')
    m=genesis.build(source,fmt=fmt,genre='urban' if f['template']=='general' else f['template'],
                    opening_mode=given.get('opening_mode','auto'))
    imported=m['scenario_origin']!='system_assumption'
    variant=None
    if not imported:
        variant=build_variant(family,subtype,who)
        if variant:
            m['scenario']=variant['scenario'];m['relations']=copy.deepcopy(m['scenario']['civilization'].get('relations',{}))
            m['opening']={'text':variant['opening'],'origin':'system_assumption','status':'proposed'}
            m['initial_events'].append(variant['event'])
            m['assumptions'].append('原创细分题材候选：实际地点、行走时间、人物独立意愿、库存、资金、岗位、技艺与组织初始分布采用该题材专属配置。')
        elif f['template']=='general':
            m['scenario']=_generic(f);m['relations']={};m['opening']={'text':'从'+f['places'][0]+'开始；人物各自有生活和目标。',
            'origin':'system_assumption','status':'proposed'}
    # Underlying WGS candidate variants precede these edits. Never expose stale pre-edit scenarios.
    m.pop('opening_candidates',None)
    sc=m['scenario'];need(isinstance(sc,dict) and who in sc['actors'],'player not in scenario')
    prof=sc['actors'][who]; values=given.get('character',{})
    need(isinstance(values,dict) and set(values)<=PROFILE,'invalid character fields')
    rnd=given.get('random_profile',False);need(type(rnd) is bool,'invalid random_profile')
    randomized={} if not rnd else dict(name=rng.choice([n for n in NAMES if not any(x.get('name')==n for x in sc['actors'].values())] or NAMES),
            gender=rng.choice(('男','女')),age=rng.randint(18,43),appearance=rng.choice(('眉骨偏高','眼尾微垂','肤色稍深')),
            personality=rng.choice(('慢热而谨慎','直率，好奇心重','不爱承诺，重视信用')),background='在普通人家长大',
            identity=prof.get('occupation','新到者'),talents=rng.choice(('记路很快','手稳','擅长观察')),extra='暂无补充')
    charfacts={}
    for k,v in {**randomized,**values}.items():
        if k=='age':need(type(v) is int and 0<=v<=2000,'invalid age')
        else:v=txt(v,600)
        charfacts[k]={'value':v,'origin':provenance_for(given,'character.'+k,v) if k in values else 'system_assumption'}
        if k=='name':prof['name']=v
        elif k=='identity':prof['occupation']=v
    if charfacts:prof['creation_details']=copy.deepcopy(charfacts)
    if 'background' in charfacts:prof.setdefault('background',{})['entry_background']=charfacts['background']['value']
    if actual_entry=='身穿' and not imported and 'identity' not in charfacts:
        prof['occupation']='外来者'
    if actual_entry=='重生':
        point=txt(given.get('rebirth_at'),80)
        need(m['time_origin'] in ('待确认',point) or not imported,'rebirth point conflicts with imported chronology')
        m['time_origin']=point
        m['constraints']['initial_facts'].append({'text':'重新开局的时间锚点：'+point,'origin':provenance_for(given,'rebirth_at',point),'status':'confirmed'})
    if actual_entry=='穿书':
        memory=txt(given.get('book_memory'),800)
        m['initial_events'].append({'actor':who,'time':0,'text':'我记得书中写过（未经现实验证）：'+memory,'status':'confirmed','origin':provenance_for(given,'book_memory',memory)})
    if given.get('title'):m['title']=txt(given['title'],80)
    elif not imported:m['title']=subtype+'世界'
    rules=given.get('rules',[])
    need(isinstance(rules,list) and len(rules)<=30,'invalid hard rule list')
    for rule in rules:
        m['constraints']['hard_rules'].append({'text':txt(rule),'origin':'user','status':'pending','code':'unimplemented'})
    m['constraints']['creative_tendencies'].extend({'text':t,'origin':provenance_for(given,'tags',tags),'status':'preference'} for t in tags if t!='系统')
    pending=variant['pending'] if variant else f['pending']
    m['pending'].append(pending+'：题材设定不等于已执行机制。')
    need(isinstance(sc.get('civilization'),dict),'TextWorld panels require a civilization world')
    civ=sc['civilization'];place=sc['world_state']['positions'][who]
    if not imported:
        # A change to initial stocks across locations, not special plot armor for the protagonist.
        rate={'休闲':(3,2),'普通':(1,1),'真实':(1,1),'残酷':(1,2)}[diff]
        for p,stock in civ.get('stocks',{}).items():
            for res,n in stock.items():stock[res]=n*rate[0]//rate[1]
        m['narrative']['focus_actor']=who
        if family=='东方仙侠' and subtype=='宗门收徒':
            # The family is not a reason to promote a player whose chosen identity says otherwise.
            chosen_identity=values.get('identity')
            founder=(who if chosen_identity is None or any(t in chosen_identity for t in ('宗主','掌门','创立者','创始人'))
                     else next(a for a in sc['actors'] if a!=who))
            if chosen_identity is None:prof['occupation']='宗门创立者'
            if founder!=who:sc['actors'][founder]['occupation']='宗门创立者'
            members={founder:'founder'}
            if founder!=who and any(t in chosen_identity for t in ('本宗弟子','本门弟子')):members[who]='member'
            civ.setdefault('groups',{})['opening_sect']={'type':'religious','place':place,'founder':founder,
            'members':members,'rule':'founder_withdrawal','goal':'维持山门运作','vault':{}}
    if flag:
        # Reserve the new resource ID; imported quantities must never be overwritten or actively minted.
        need(MERIT not in json.dumps(civ,ensure_ascii=False),'reserved system resource ID conflict')
        civ.setdefault('reserves',{}).setdefault(place,{})[MERIT]=12
        m['assumptions'].append('系统创世储备：在起点封存12点贡献；不再增发。商店与环境共用有限食水储备。')
    m['textworld']={'schema':VERSION,'family':family,'subgenre':subtype,'template':f['template'],'actor':who,
       'entry':entry,'resolved_entry':actual_entry,'entry_note':{'魂穿':'继承开局档案身份','身穿':'保留自填身体与背景，以外来者进入',
       '原住民':'使用原有身份和位置','穿书':'原著记忆仅成为玩家的未证实观察','重生':'从指定初始时间重新建世界，不会倒改旧存档'}[actual_entry],
       'difficulty':diff,'difficulty_effect':'导入的原状态优先' if imported else '仅调整各地点初始库存；无主角保护',
       'tags':tags,'system':{'enabled':flag,'owner':who,'station':place},'random_seed':seed,
       'character_fields':charfacts,'source_sha256':m['source']['sha256'],'genre_pending':pending,
       'provenance':{k:(provenance_for(given,k,given[k]) if k in given else 'system_assumption') for k in ('family','subgenre','title','entry','difficulty','system','tags')}}
    from .system_quests import configure_offline_sect,configure_system
    configure_offline_sect(m)
    configure_system(m)
    from .progression import configure as configure_progression
    configure_progression(m)
    return m


def validate(m):
    if isinstance(m,dict) and 'model_initialization' in m:
        try:
            from .structured import confirmed_projection
            candidate=confirmed_projection(m)
            report=genesis.validate(candidate)
            report['warnings'].append('模型生成的背景、历史和初始条件都是候选；仅在明确确认后写入。')
        except (ValueError,KeyError,TypeError,AttributeError,OverflowError,RecursionError):
            return {'ok':False,'errors':['模型创世提案字段或来源无效'],'warnings':[]}
    else:report=genesis.validate(m)
    cfg=m.get('textworld',{}) if isinstance(m,dict) else {}
    try:
        sc=m['scenario'];a=cfg['actor'];sy=cfg['system'];p=sc['world_state']['positions'][a]
        need(cfg['schema']==VERSION and cfg['source_sha256']==m['source']['sha256'],'invalid TextWorld source or schema')
        need(type(sy['enabled']) is bool and sy['owner']==a and sy['station']==p,'invalid system binding')
        if sy['enabled']:need(sc['civilization']['reserves'][p][MERIT]==12,'system reserve not funded at genesis')
        from .system_quests import validate_system
        validate_system(sc,sy,cfg)
    except (KeyError,TypeError,ValueError) as e:report['errors'].append(str(e))
    report['ok']=not report['errors']
    return report


class _RootPort:
    """Delegate the actual Kernel.init transaction; attach immutable metadata and valid M9 schedules before its commit."""
    def __init__(self,kernel,meta,queue):
        self.db=kernel.db;self.records=kernel.records;self.kernel=kernel;self.meta=meta;self.queue=queue
    def append(self,root):
        need(root['kind']=='root','unexpected event during initialization')
        root['textworld_genesis']=self.meta;self.kernel.append(root)
        for i,e in enumerate(self.queue,start=1):
            self.kernel.append({'kind':'schedule','id':'e'+str(i),**e})


def initialize(world, manifest, *, confirmed=False, daily_life=None):
    result=validate(manifest)
    need(result['ok'],'；'.join(result['errors']))
    need(confirmed is True,'必须明确确认世界初始条件')
    from .structured import confirmed_projection
    manifest=confirmed_projection(manifest)
    sc,queue=genesis.compile_manifest(manifest,confirmed)
    # Store author sources outside profile packets. Existing M9 replay ignores unknown root keys.
    meta={k:copy.deepcopy(manifest[k]) for k in ('textworld','title','source','constraints','pending','assumptions','opening',
                                                'historical_archive','time_origin','scenario_origin','world_context',
                                                'relation_evidence','model_initialization') if k in manifest}
    if daily_life is not None:
        need(daily_life in ('story-v1','survival-v1'),'起居规则无效')
        meta['daily_life']=daily_life
    Kernel.init(_RootPort(world.kernel,meta,queue),**sc)
    world.kernel.verify()
    return {'actor':manifest['textworld']['actor'],'revision':len(world.kernel.records()),'warnings':result['warnings']}


def metadata(world):
    row=world.kernel.db.execute('SELECT body FROM log ORDER BY seq LIMIT 1').fetchone()
    if not row:raise ValueError('not initialized')
    meta=json.loads(row[0]).get('textworld_genesis')
    need(isinstance(meta,dict) and meta.get('textworld',{}).get('schema')==VERSION,'legacy save has no TextWorld genesis metadata')
    return meta


def _ops(rows, actor):
    return [e['textworld_receipt'] for e in rows if e.get('kind')=='civ_upgrade' and
            e.get('textworld_receipt',{}).get('actor')==actor]


def _water_evidence(rows, actor):
    for e in rows:
        if e.get('kind')!='batch':continue
        for r in e['results']:
            action=r['action']
            if (r['actor']==actor and r['status']=='accepted' and action['kind']=='civ_harvest'
                and action.get('resource')=='water' and action.get('amount',0)>=1):
                return r['id']
    return None


def system_command(w, actor, request_id, expected_revision, operation, item, quantity=1):
    """One immutable civ_upgrade event. The HTTP/UI caller binds actor from its session."""
    need(isinstance(request_id,str) and SHORT_ID.fullmatch(request_id),'invalid request ID')
    need(type(expected_revision) is int and expected_revision>=1,'invalid revision')
    need(operation in ('buy','claim','use') and isinstance(item,str),'invalid operation')
    need(type(quantity) is int and 1<=quantity<=30,'invalid quantity')
    cmd=dict(operation=operation,item=item,quantity=quantity);k=w.kernel
    with k.db:
        k.db.execute('BEGIN IMMEDIATE')
        rows=k.system_event_rows() if hasattr(k,'system_event_rows') else k.records();meta=metadata(w);sy=meta['textworld']['system']
        need(sy['enabled'],'system not enabled');need(actor==sy['owner'],'private system; actor not bound')
        prev=_ops(rows,actor)
        prior=next((r for r in prev if r['request_id']==request_id),None)
        if prior is not None:
            need(prior['command']==cmd,'request ID already used for different command')
            return prior
        need(expected_revision==len(rows),'stale revision; refresh')
        s=k.state();c=s['civilization'];before= civilization.conservation(c)
        need(before['ok'],'previous ledger invalid')
        place=sy['station']
        if operation!='use':need(s['world']['positions'][actor]==place and actor not in s['world']['busy'],'必须到达补给站')
        vault=c['reserves'][place];inv=c['inventories'][actor];evidence=None;effect=None
        if operation=='claim':
            need(quantity==1,'unknown quest')
            from .system_quests import root_of,quest_snapshot
            card=quest_snapshot(root_of(k),meta,s,rows,actor,item=item)[0]
            need(card['available'],card['status']+'：'+card['title'])
            evidence=card['progress']['evidence'];delta=copy.deepcopy(card['rewards'])
            need(all(type(n) is int and n>=0 and vault.get(r,0)>=n for r,n in delta.items()),'insufficient reward reserve')
            for resource,amount in delta.items():
                civilization.add(vault,resource,-amount);civilization.add(inv,resource,amount)
        else:
            from .shop_catalog import products,lock_reason,use_item,apply_effect
            from .system_quests import root_of
            catalog=products(root_of(k),meta['textworld'])
            need(item in catalog,'未知商城商品')
            product=catalog[item]
            if operation=='buy':
                reason=lock_reason(product,c,actor);need(not reason,reason)
                resource,price=product.resource,product.price;cost=quantity*price
                need(inv.get(MERIT,0)>=cost,'贡献点不足')
                if product.service:need(quantity==1,'系统指导按次购买')
                else:need(vault.get(resource,0)>=quantity,'库存不足')
                civilization.add(inv,MERIT,-cost);civilization.add(vault,MERIT,cost)
                if product.service:
                    effect=apply_effect(product,s,actor);delta={MERIT:-cost}
                else:
                    civilization.add(vault,resource,-quantity);civilization.add(inv,resource,quantity)
                    delta={MERIT:-cost,resource:quantity}
            else:
                delta,effect=use_item(product,s,actor,quantity)
        receipt={'schema':'tw.receipt/1','actor':actor,'request_id':request_id,'command':cmd,
                 'evidence':evidence,'station':place,'time':s['time'],'revision':len(rows)+1,
                 'player_delta':delta,'reserve_delta':({} if operation=='use' else {key:-v for key,v in delta.items()})}
        if effect is not None:receipt['effect']=effect
        civilization.event(c,s['time'],actor,'tw_'+operation,resource=item,transfer=delta,evidence=evidence,**({'effect':effect} if effect is not None else {}))
        after=civilization.conservation(c)
        need(after['ok'] and after['currency']==before['currency'] and
             all(after['material'].get(key,0)==before['material'].get(key,0)+(delta.get(key,0) if operation=='use' else 0) for key in set(after['material'])|set(before['material'])),
             'transfer is not conserved')
        k.append({'kind':'civ_upgrade','time':s['time'],'extension':VERSION,'textworld_receipt':receipt,'civilization':c})
        k.verify()
        return receipt


from .shop_catalog import RESOURCE_LABELS as SHOP_LABELS
LABELS={**SHOP_LABELS,'food':'食物','water':'清水','herbs':'药草','materials':'材料','parts':'零件',MERIT:'贡献点'}
COMPONENTS=('stats','inventory','relations','organization','tasks','shop','progress','profile')
def _panel(i,c,title,rows,scope='world'):
    assert c in COMPONENTS
    return dict(id=i,component=c,title=title,scope=scope,rows=rows)
def _line(k,v):return {'label':k,'value':v}


def panels(w, actor):
    """Versioned, read-only, player-scoped JSON. Components are an enum, never executable HTML/JS."""
    k=w.kernel
    with k.db:
        k.db.execute('BEGIN')
        rows=k.system_event_rows() if hasattr(k,'system_event_rows') else k.records();meta=metadata(w);cfg=meta['textworld'];need(actor==cfg['actor'],'wrong player binding')
        s=k.state();p=k.packet(s,actor);v=p['civilization'];loc=p['world']['place']; sy=cfg['system']
        show_system=sy['enabled'] and sy['owner']==actor
        placenames={pid:str(data.get('label',pid)) for pid,data in s['world']['places'].items()}
        ps=[_panel('status','stats','当前处境',[
            _line('世界时间',str(meta.get('time_origin','待确认'))+' · 第'+str(s['time']//1440+1)+'日 %02d:%02d'%((s['time']//60)%24,s['time']%60)),
            _line('地点',placenames.get(loc,'移动途中')),_line('身份',p['profile'].get('occupation','未设定')),
            _line('资产',v['cash']),_line('身体状态','休息中' if p['cognition']['sleeping'] else '清醒')]),
            _panel('needs','progress','生理需要',[{'label':name,'value':round(v['drives'][key]*100),'max':100}
                                              for key,name in [('hunger','饥饿'),('thirst','口渴')]]),
            _panel('profile','profile','人物档案',[_line('姓名',p['profile'].get('name',actor))]+[
                _line({'gender':'性别','age':'年龄','appearance':'外貌','personality':'性格','background':'背景',
                'talents':'天赋描述（非规则权限）','abilities':'能力描述（非规则权限）','extra':'补充'}.get(k,k),r['value']) for k,r in cfg['character_fields'].items() if k not in ('name','identity')]),
            _panel('inventory','inventory','随身物资',[_line(LABELS.get(k,k),n) for k,n in v['inventory'].items() if n>0])]
        # Only one's own observed interactions; never expose numeric trust/affinity or others' mental states.
        ps.append(_panel('relations','relations','我的来往记录',[
            {'label':s['actors'][other].get('name',other),'interactions':rel['interactions'],'source':'自己的交往记录或已确认开局关系'}
            for other,rel in v['relations'].items() if other in s['actors']]))
        ps.append(_panel('organizations','organization','身边的组织',[
            {'label':g.get('label') or ('初建宗门' if gid=='opening_sect' else '绑定宗门' if gid==sy.get('quest_group') else gid),
             'id':gid,'status':g['status'],'status_text':{'proposed':'初建','active':'已形成'}.get(g['status'],g['status']),
             'own_role':g.get('members',{}).get(actor),**({'own_role_text':('已确认现任管理者' if g.get('members',{}).get(actor)=='founder' else None),'archive_existing':True} if g.get('archive_existing') is True else {}),
             'known_members':len(g.get('members',{})),'goal':g.get('goal','')}
            for gid,g in v['groups'].items()]))
        ps.append(_panel('jobs','tasks','当地工作',[{'label':job['label'],'item':jid,
            'wage':job['wage'],'remaining':job['remaining'],'requires_knowledge':job.get('topic')}
            for jid,job in v['jobs'].items()]))
        if cfg['family']=='东方仙侠':
            ps.append(_panel('learning','stats','已掌握的技艺',[
                _line(LABELS.get(topic,topic),k['understanding']) for topic,k in v['knowledge'].items()]))
        if show_system:
            from .system_quests import quest_snapshot,root_of
            here=loc==sy['station']
            tasks=[{**card,'label':card['title'],'reward':card['rewards'].get(MERIT,0),'evidence':card['progress'].get('evidence'),'action':'claim'}
                   for card in quest_snapshot(root_of(k),meta,s,rows,actor) if card['kind']!='binding']
            from .shop_catalog import rows as shop_rows
            ps.extend([_panel('system.account','stats','专属系统',[_line('绑定人物',p['profile'].get('name',actor)),
                      _line('贡献点',v['inventory'].get(MERIT,0)),_line('补给站',placenames[sy['station']])],'system'),
                    _panel('system.tasks','tasks','系统任务',tasks,'system'),
                    _panel('system.shop','shop','系统商城',shop_rows(root_of(k),cfg,s,actor),'system')])
        return {'schema':'tw.panels/1','revision':len(rows),'system_enabled':show_system,'panels':ps,
                'pending_rules':list(dict.fromkeys([cfg['genre_pending']]+[r['text'] for r in meta.get('constraints',{}).get('hard_rules',[])
                     if r.get('status')=='pending'])),'safety':'text-data-only'}
