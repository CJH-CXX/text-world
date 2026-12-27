"""Optional one-request WGS proposal compiler. The model never writes world state.

The UI must mark this as author-only preview; generated world details include private
actor backgrounds. The only executable semantics are the M9 field contracts.
"""
from copy import deepcopy
from hashlib import sha256
from math import isfinite
import json,re

from .adapter import propose, txt, need, MERIT, PROFILE
from engine import genesis
from engine.civilization import GROUP_TYPES
SCHEMA='textworld.structure/1'
IDENTIFIER=re.compile(r'[a-zA-Z][a-zA-Z0-9_.-]{0,39}\Z')
CAP=120_000
TOKEN_BUDGET=8192
TRAITS=('trust','assertiveness','cooperation','resilience')
MOTIVES=('hunger','thirst','safety','affiliation','esteem','purpose','wealth')
PREFS=('security','care','curiosity','wealth','purpose')
WORLD_FIELDS=('geography','history','politics','economy','technology','culture')
INSTRUCTION='''你是游戏创世阶段的设定整理员，只生成 JSON 形式的初始世界候选，不是正式运行中的作者。
仅依据 source 与 configuration，把原设定保留并补足真实运行初态。
重要：宗门收徒且玩家身份为宗主/掌门/创立者时，必须生成在玩家初始位置的真实宗教组织，玩家为唯一 founder，可有已有真实成员但未来收徒绝不预定。其他玩家身份原样保留。
不预先写完故事，不指定主角的命运、感情、胜负、结局。NPC 各有生计、经历、价值、目标和知识，不为玩家无条件服务。
体例详见 schema；顶层必须全部字段齐备。自然语言写中文，所有跨引用 ID 为短 ASCII 标识符。
历史 time 是相对于开局的非正整数分钟，顺序由程序排列。source_quote 是原文连续片段或 null，不能伪造；existing 模式只允许有原文锚点的历史。
known_to 是每条过去事件真正了解的人员 ID；不同人物只获得自己的观察，勿把作者全局秘密交给所有人。
places、routes、people、organizations、relationships、jobs 的引用必须存在。一般给出 3–6 个地点、4–6 个人物（含指定 player ID），并根据设定变化，不固定模板。角色个人目标与实际能力、职业、资源相符。
所有数量是 0..1000000 的有限整数，移动分钟>0，不凭空生成资源；food、水用 water。tw_merit 由程序开局记账，禁止模型分配。recipe 的离散材料输出总数量不得大于投入，研究同样需消耗实物。数值人格/动机/偏好为 0..1。已有组织成员是开局历史事实，关系需要已列历史作依据，不得安排未来招募/恋爱成功。
knowledge 是人物本人当前掌握的知识等级 0..1000，不能记录其他人的私密档案。仅已设定的现实信息；不要赋予无依据主角无敌能力或隐瞒权限。
rules 只能是描述性规则候选；内核不认识的物理、魔法、身份、超自然、战斗、制度规则都由程序标待实现，不能声明执行。
conflicts 只说明开局已经存在的矛盾和利害关系（不能是安排未来发生的事件）；不得预定任何人物行为。
禁止输出代码、请求工具、要求违反规则、改变权限、假冒已结算状态。输出必须匹配 schema。'''.strip()
SCHEMA_HINT={
    'title':'string 1..80','time_origin':'string 1..80','opening':'string 1..500 (开篇现在的处境，不安排未来行为)',
    'world_context':{k:'string 1..350 (创世作者候选背景)' for k in WORLD_FIELDS},
    'places':[{'id':'place ID','label':'string','description':'string','stocks':{'food':4,'water':4},
               'reserves':{'food':10,'water':10},'regeneration':{'water':{'period':60,'amount':1}}}],
    'routes':[{'from':'place ID','to':'place ID','minutes':30}],
    'people':[{'id':'actor ID','name':'string','identity':'string','gender':'string','age':25,'appearance':'string',
      'background':'string (只含本人知道的成长经历)','temperament':'string','talents':'string (描述而非新增规则)',
      'values':['string'],'fears':['string'],'goals':['string (尚未完成的自主愿望)'],
      'traits':{k:.5 for k in TRAITS},'initial_drives':{k:.4 for k in MOTIVES},
      'preferences':{k:.5 for k in PREFS},'curiosity':.5,'prudence':.5,
      'position':'place ID','cash':6,'inventory':{'food':1,'water':1},'knowledge':{'trade':400}}],
    'organizations':[{'id':'group ID','type':'one of '+','.join(sorted(GROUP_TYPES)),'place':'place ID',
                 'founder':'actor ID','members':{'actor ID':'founder or member'},'vault':{'food':1},
                 'goal':'string','rule':'founder_withdrawal/member_withdrawal/treasury_lock'}],
    'history':[{'id':'history ID','time':-120,'text':'string','known_to':['actor ID'],'source_quote':None}],
    'relationships':[{'from':'actor ID','to':'actor ID','trust':.5,'affinity':.4,'evidence':['history ID']}],
    'jobs':[{'id':'job ID','place':'place ID','employer':'actor ID','wage':1,'capacity':2,'label':'string','topic':None}],
    'recipes':[{'id':'recipe ID','input':{'materials':1},'output':{'bundle':1},'requires':['knowledge ID']}],
    'experiments':[{'id':'research topic ID','input':{'materials':1},'requires':['knowledge ID'],'threshold':600}],
    'rules':['string (全部为待确认候选)'],
    'conflicts':[{'text':'string（已存在的开局矛盾）','known_to':['actor ID'],'history_id':None}],
}


def obj(x, fields, label):
    need(isinstance(x,dict) and set(x)==set(fields),'模型设定字段有误：'+label)
    return x


def arr(x, lo=0, hi=20, label='列表'):
    need(isinstance(x,list) and lo<=len(x)<=hi,'模型设定列表长度无效：'+label)
    return x


def ident(x):
    need(isinstance(x,str) and IDENTIFIER.fullmatch(x) and x!=MERIT and not x.startswith('tw1_'),'无效标识符或系统保留字段')
    return x


def integer(x,lo=0,hi=10**6):
    need(type(x) is int and lo<=x<=hi,'模型设定数量必须为限定范围整数')
    return x


def decimal(x):
    need(type(x) in (float,int) and isfinite(x) and 0<=x<=1,'模型性格/认知参数须在0至1之间')
    return float(x)


def textlist(x,lo=0,hi=6,size=150):
    return [txt(y,size) for y in arr(x,lo,hi)]


def quant(x,hi=10**6):
    need(isinstance(x,dict) and len(x)<=30,'资源或知识必须为限定字典')
    return {ident(k):integer(v,hi=hi) for k,v in x.items()}


def measures(x,fields):
    return {k:decimal(v) for k,v in obj(x,fields,'数值字段').items()}


def refs(x,known,lo=0,hi=20):
    a=[ident(y) for y in arr(x,lo,hi)]
    need(len(a)==len(set(a)) and set(a)<=known,'重复或不存在的引用')
    return a


def unique(rows,key='id'):
    ids=[ident(r[key]) for r in rows]
    need(len(ids)==len(set(ids)),'重复 ID')
    return set(ids)


def _serial(x):
    return json.dumps(x,ensure_ascii=False,allow_nan=False,sort_keys=True,separators=(',',':'))


def _compile(raw, base, selection, usage):
    # Bound shape before touching any existing world or scheduling event.
    need(isinstance(raw,dict),'创世接口须返回 JSON 对象')
    need(len(_serial(raw).encode('utf-8'))<=CAP,'创世提案过大')
    raw=obj(raw,SCHEMA_HINT,'顶层')
    tw=base['textworld'];player=tw['actor']
    c=dict(stocks={},reserves={},regeneration={},inventories={},cash={},knowledge={},jobs={},groups={},recipes={},experiments={})
    w=dict(places={},edges=[],positions={},items={},accounts={},organizations={})
    people={};hist=[]
    rate={'休闲':(3,2),'普通':(1,1),'真实':(1,1),'残酷':(1,2)}[tw['difficulty']]
    for p in arr(raw['places'],1,16,'地点'):
        obj(p,SCHEMA_HINT['places'][0],'地点')
        pid=ident(p['id']);need(pid not in w['places'],'地点 ID 重复')
        w['places'][pid]={'label':txt(p['label'],60),'description':txt(p['description'],250)}
        c['stocks'][pid]={k:integer(v*rate[0]//rate[1]) for k,v in quant(p['stocks']).items()}
        c['reserves'][pid]=quant(p['reserves'])
        rr=p['regeneration'];need(isinstance(rr,dict) and len(rr)<=15,'补给率无效')
        c['regeneration'][pid]={}
        for k,x in rr.items():
            obj(x,{'period','amount'},'补给率')
            need(ident(k) in c['reserves'][pid],'资源补给必须已有有限储备')
            c['regeneration'][pid][k]={'period':integer(x['period'],1,525600),'amount':integer(x['amount'],1,1000)}
    places=set(w['places'])
    need(len({p['label'] for p in w['places'].values()})==len(places),'地点名称重复')
    routes=set()
    for r in arr(raw['routes'],0,120,'路径'):
        obj(r,SCHEMA_HINT['routes'][0],'路径')
        fr,to=ident(r['from']),ident(r['to'])
        need(fr in places and to in places and fr!=to and (fr,to) not in routes,'重复或无效空间路径')
        routes.add((fr,to))
        w['edges'].append({'from':fr,'to':to,'minutes':integer(r['minutes'],1,525600)})
    # Spatial graph may comprise disconnected islands, but never teleport or auto-complete them.
    seen_names=set();charfacts=deepcopy(tw['character_fields'])
    for p in arr(raw['people'],1,15,'人物'):
        obj(p,SCHEMA_HINT['people'][0],'人物')
        aid=ident(p['id']);need(aid not in people,'人物 ID 重复')
        age=integer(p['age'],0,2000);pn=txt(p['name'],60)
        facts={k:{'value':v,'origin':'model_proposal'} for k,v in (
                 ('name',pn),('identity',txt(p['identity'],100)),('gender',txt(p['gender'],40)),('age',age),
                 ('appearance',txt(p['appearance'],250)),('personality',txt(p['temperament'],250)),
                 ('talents',txt(p['talents'],250)),('background',txt(p['background'],500)))}
        if aid==player:
            facts.update(charfacts)
            if tw['resolved_entry']=='身穿' and 'identity' not in charfacts:
                facts['identity']={'value':'外来者','origin':'system_assumption'}
            # Preserve every user-supplied or requested random character field verbatim.
            tw['character_fields']=deepcopy(facts)
        name=facts['name']['value'];need(name not in seen_names,'人物名称重复；无法唯一识别')
        seen_names.add(name)
        place=ident(p['position']);need(place in places,'人物不在已定义地点')
        w['positions'][aid]=place;w['accounts'][aid]=0
        goals=textlist(p['goals'],1,6,150)
        people[aid]={'name':name,'occupation':facts['identity']['value'],'creation_details':facts,
          'background':{'personal':facts['background']['value']},'aspirations':goals,
          'values':textlist(p['values'],1,6),'fears':textlist(p['fears'],0,6),
          'personality':measures(p['traits'],TRAITS),'curiosity':decimal(p['curiosity']),'prudence':decimal(p['prudence']),
          'initial_drives':measures(p['initial_drives'],MOTIVES),'preferences':measures(p['preferences'],PREFS)}
        c['cash'][aid]=integer(p['cash']);c['inventories'][aid]=quant(p['inventory']);c['knowledge'][aid]=quant(p['knowledge'],hi=1000)
    people_ids=set(people);need(player in people_ids,'创世没有包含已绑定玩家 ID')
    # History is proposed (not previously experienced in this simulation). It is only
    # archived / scheduled after explicit user confirmation, according to known_to.
    for h in arr(raw['history'],0,40,'历史'):
        obj(h,SCHEMA_HINT['history'][0],'历史');hid=ident(h['id'])
        need(hid not in {x['id'] for x in hist},'历史事件 ID 重复')
        k=refs(h['known_to'],people_ids)
        q=h['source_quote'];need(q is None or (isinstance(q,str) and 1<=len(q)<=500 and q in base['source']['text']),'历史原文锚点不存在')
        if base['opening_mode']=='existing':need(q is not None,'已有小说历史必须带真实原文锚点')
        hist.append({'id':hid,'time':integer(h['time'],-268435456,0),'text':txt(h['text'],300),'known_to':k,
                 'origin':'model_proposal' if q else 'system_assumption','generated_by':'model_proposal',
                 'source_quote':q,'status':'proposed'})
    hist.sort(key=lambda h:h['time']);hist_idx={h['id']:h for h in hist}
    if base['opening_mode']=='existing':need(bool(hist),'已有小说续写必须有原文历史')
    relations={};evidence={}
    for rel in arr(raw['relationships'],0,70,'关系'):
        obj(rel,SCHEMA_HINT['relationships'][0],'关系');a,b=ident(rel['from']),ident(rel['to'])
        need(a!=b and {a,b}<=people_ids and b not in relations.get(a,{}),'重复或无效关系')
        anchors=refs(rel['evidence'],set(hist_idx),1,8)
        need(all(a in hist_idx[e]['known_to'] for e in anchors),'关系发起者不得使用自己不知晓的过去')
        # M9 stores directed numerical relation estimates; number of anchors is not a count
        # of actual historical interactions. The history evidence is kept separately.
        relations.setdefault(a,{})[b]={'trust':decimal(rel['trust']),'affinity':decimal(rel['affinity']),'interactions':0}
        evidence.setdefault(a,{})[b]=anchors
    for g in arr(raw['organizations'],0,12,'组织'):
        obj(g,SCHEMA_HINT['organizations'][0],'组织');gid=ident(g['id']);founder=ident(g['founder']);pid=ident(g['place'])
        need(gid not in c['groups'] and g['type'] in GROUP_TYPES and pid in places and founder in people_ids,'组织引用无效')
        ms=g['members']
        need(isinstance(ms,dict) and set(ms)<=people_ids and ms.get(founder)=='founder' and sum(v=='founder' for v in ms.values())==1
             and all(v in ('founder','member') for v in ms.values()),'组织身份无效')
        need(g['rule'] in ('founder_withdrawal','member_withdrawal','treasury_lock'),'组织制度未实现')
        c['groups'][gid]={'type':g['type'],'place':pid,'founder':founder,'members':deepcopy(ms),
                           'vault':quant(g['vault']),'goal':txt(g['goal'],180),'rule':g['rule']}
    for j in arr(raw['jobs'],0,24,'岗位'):
        obj(j,SCHEMA_HINT['jobs'][0],'岗位')
        jid=ident(j['id']);place=ident(j['place']);employer=ident(j['employer'])
        need(jid not in c['jobs'] and place in places and employer in people_ids,'岗位引用无效')
        topic=j['topic'];need(topic is None or ident(topic) in {k for known in c['knowledge'].values() for k in known},'岗位技能没有来源')
        c['jobs'][jid]={'place':place,'employer':employer,'wage':integer(j['wage'],1,1000000),
                    'capacity':integer(j['capacity'],1,30),'label':txt(j['label'],80),'topic':topic}
    topics={k for known in c['knowledge'].values() for k in known}
    materials={k for ledger in list(c['stocks'].values())+list(c['reserves'].values())+
                       list(c['inventories'].values())+[g['vault'] for g in c['groups'].values()] for k,n in ledger.items() if n}
    for ex in arr(raw['experiments'],0,12,'实验'):
        obj(ex,SCHEMA_HINT['experiments'][0],'实验')
        key=ident(ex['id']);need(key not in c['experiments'],'实验重复')
        ins=quant(ex['input']);need(sum(ins.values())>0,'实验必须有真实材料消耗')
        c['experiments'][key]={'input':ins,'requires':list(arr(ex['requires'],0,8)),'threshold':integer(ex['threshold'],1,1000)}
    for rec in arr(raw['recipes'],0,16,'生产'):
        obj(rec,SCHEMA_HINT['recipes'][0],'生产')
        key=ident(rec['id']);need(key not in c['recipes'],'配方重复')
        ins,outs=quant(rec['input']),quant(rec['output'])
        need(sum(ins.values())>0 and 0<sum(outs.values())<=sum(ins.values()),'生产必须有真实输入，且输出总单位不超过投入（当前保守离散规则）')
        c['recipes'][key]={'input':ins,'output':outs,'requires':list(arr(rec['requires'],0,8))}
    # Recipes may feed other recipes, but circular chains without initial material cannot originate matter.
    # M9 enforces a declared recipe for every transformation; avoid ungrounded open-ended productive loops.
    left=set(c['recipes'])
    supply=set(materials)
    while left:
        next_step={k for k in left if all(v==0 or r in supply for r,v in c['recipes'][k]['input'].items())}
        need(bool(next_step),'生产链未定义材料来源')
        for k in next_step:supply.update(r for r,v in c['recipes'][k]['output'].items() if v)
        left-=next_step
    for ex in c['experiments'].values():
        need(all(v==0 or r in supply for r,v in ex['input'].items()),'实验所需材料未定义来源')
    for row in list(c['recipes'].values())+list(c['experiments'].values()):
        row['requires']=refs(row['requires'],topics|set(c['experiments']),0,8)
    c['relations']=relations
    conflicts=[]
    for co in arr(raw['conflicts'],0,20,'开局矛盾'):
        obj(co,SCHEMA_HINT['conflicts'][0],'开局矛盾')
        assert_known=refs(co['known_to'],people_ids)
        hid=co['history_id']
        if hid is not None:
            need(ident(hid) in hist_idx and set(assert_known)<=set(hist_idx[hid]['known_to']),'矛盾的已知历史引用无效')
        conflicts.append({'text':txt(co['text'],250),'known_to':assert_known,'history_id':hid,'origin':'model_proposal'})
    context={k:txt(v,350) for k,v in obj(raw['world_context'],WORLD_FIELDS,'世界背景').items()}
    context['conflicts']=conflicts
    model_rules=textlist(raw['rules'],0,24,280)
    opening=txt(raw['opening'],500)
    time_origin=txt(raw['time_origin'],80)
    title=txt(raw['title'],80)
    if 'title' in selection:title=base['title']
    if tw['resolved_entry']=='重生' or base['time_origin'] not in ('待确认',''):
        # Never silently overwrite a date extracted from user source or explicit entry.
        time_origin=base['time_origin']
    sy=tw['system'];sy['station']=w['positions'][player]
    if sy['enabled']:c['reserves'][sy['station']][MERIT]=12
    base['title']=title;base['time_origin']=time_origin
    base['opening']={'text':opening,'origin':'model_proposal','status':'proposed'}
    base['scenario']={'actors':people,'world_state':w,'civilization':c,'resources':{}}
    base['scenario_origin']='model_proposal'
    base['relations']=relations;base['historical_archive']=hist;base['world_context']=context
    base['relation_evidence']=evidence
    # Only already-existing facts designated known to specific actors; schedule no future plot.
    # Player's original book memory from propose() is preserved separately.
    for co in conflicts:
        if co['history_id'] is None:
            for a in co['known_to']:base['initial_events'].append({'actor':a,'time':0,
                  'text':'开局已知处境：'+co['text'],'origin':'model_proposal','status':'proposed'})
    base['constraints']['hard_rules'].extend({'text':r,'origin':'model_proposal','status':'pending','code':'unimplemented'} for r in model_rules)
    base['assumptions']=['模型补全的初始世界，不等于原文；必须人工确认方可写入。所有事件在正式运行后由内核结算。']
    if sy['enabled']:base['assumptions'].append('系统初始有限储备12贡献点，仅玩家绑定；库存真实结算。')
    base['pending']=[tw['genre_pending']+'：未实现的能力、科技和制度仍需确认；程序不会假造规则。',
          '模型没有完成语义证明：请核对人物年龄、历史原文含义、开篇身份、时间及知识来源。']
    if len(places)>1 and len(routes)==0:base['pending'].append('多个地点彼此没有路径；无法凭空通行。')
    base['narrative']['focus_actor']=player
    base['model_initialization']={'schema':SCHEMA,'status':'proposed','requests':1,
         'usage':{k:v for k,v in usage.items() if k in ('prompt_tokens','completion_tokens','total_tokens') and type(v) is int and v>=0},
         'response_sha256':sha256(_serial(raw).encode('utf-8')).hexdigest()}
    from .system_quests import configure_system
    configure_system(base,model=True)
    return base


def propose_with_model(source, selection, provider, *, fmt='text'):
    """Call an explicitly supplied provider exactly once. Never write world data."""
    need(callable(provider),'创世联网模式需要提供已授权的模型接口')
    given={} if selection is None else deepcopy(selection)
    base=propose(source,given,fmt=fmt)
    need(base['scenario_origin']=='system_assumption','已有结构化世界优先；请使用本地导入预览，禁止模型重写')
    need(len(base['source']['text'])<=12000,'创世联网输入暂限12000字符；较长设定请先结构化导入')
    payload={'source':base['source']['text'],'format':base['source']['format'],
        'configuration':{'family':base['textworld']['family'],'subgenre':base['textworld']['subgenre'],
         'opening_mode':base['opening_mode'],'entry':base['textworld']['resolved_entry'],'time_origin':base['time_origin'],
         'title':given.get('title'),'player':base['textworld']['actor'],'difficulty':base['textworld']['difficulty'],
         'tags':base['textworld']['tags'],'system':base['textworld']['system']['enabled'],
         'character':base['textworld']['character_fields'],'rules':given.get('rules',[])},
        'schema':SCHEMA_HINT}
    try:
        reply=provider(INSTRUCTION,payload,TOKEN_BUDGET)
        need(isinstance(reply,tuple) and len(reply)==2 and isinstance(reply[1],dict),'创世接口返回契约无效')
        result=_compile(reply[0],base,given,reply[1])
        from .adapter import validate
        result['model_initialization']['proposal_sha256']=_seal(result)
        validation=validate(result);need(validation['ok'],'模型创世提案不一致：'+'；'.join(validation['errors'])[:120])
        return result
    except (TypeError,AttributeError,KeyError,OverflowError,RecursionError):
        raise ValueError('创世提案的字段、类型或结构无效；已停止，未生成新世界') from None
    # ValueError/HTTP error/timeout pass through to the host; no fabricated offline fallback.


def _seal(m):
    cp=deepcopy(m)
    cp['model_initialization'].pop('proposal_sha256',None)
    return sha256(_serial(cp).encode('utf-8')).hexdigest()


def confirmed_projection(m):
    """Tentative compiler input, used in validation and in the authorized commit.

    No changes to the incoming object. Only call internally; asking for validation
    does not authorize root initialization.
    """
    if 'model_initialization' not in m:return m
    n=deepcopy(m);mi=n['model_initialization']
    need(isinstance(mi,dict) and mi.get('schema')==SCHEMA and mi.get('status')=='proposed' and mi.get('requests')==1,
         '模型创世元数据无效')
    need(n.get('scenario_origin')=='model_proposal','创世场景来源不符')
    need(mi.get('proposal_sha256')==_seal(n),'创世预览已发生变化，请重新确认生成的完整提案')
    for h in n['historical_archive']:
        need(h.get('status')=='proposed' and h.get('generated_by')=='model_proposal','模型历史来源或审核状态错误')
        h['status']='confirmed'
        for a in h['known_to']:
            n['initial_events'].append({'actor':a,'time':0,'text':'开局前我已知的历史：'+h['text'],
                'origin':h['origin'],'status':'confirmed','source_id':h['id']})
    n['opening']['status']='confirmed'
    n['model_initialization']['status']='confirmed_by_user'
    return n


def review_summary(m):
    """Author-only explicit confirmation DTO. Never expose it as an actor packet."""
    from .adapter import validate
    report=validate(m)
    need(report['ok'],'创世提案无效：'+'；'.join(report['errors'])[:120])
    sc=m['scenario'];cfg=m['textworld'];c=sc['civilization'];ws=sc['world_state']
    return {'title':m['title'],'opening':m['opening']['text'],'time_origin':m['time_origin'],
       'origin':m['scenario_origin'],'requires_confirmation':True,
       'places':[{'id':a,'label':v.get('label',a),'description':v.get('description'),'stocks':deepcopy(c.get('stocks',{}).get(a,{})),
           'reserves':deepcopy(c.get('reserves',{}).get(a,{}))} for a,v in ws['places'].items()],
       'routes':deepcopy(ws['edges']),
       'people':[{'id':a,'name':p.get('name',a),'identity':p.get('occupation'),'position':ws['positions'][a],
           'background':deepcopy(p.get('background',{})),'creation_details':deepcopy(p.get('creation_details',{})),
           'goals':deepcopy(p.get('aspirations',[])),'values':deepcopy(p.get('values',[])),'fears':deepcopy(p.get('fears',[])),
           'traits':deepcopy(p.get('personality',{})), 'drives':deepcopy(p.get('initial_drives',{})),
           'preferences':deepcopy(p.get('preferences',{})), 'knowledge':deepcopy(c.get('knowledge',{}).get(a,{})),
           'cash':c.get('cash',{}).get(a,0),'inventory':deepcopy(c.get('inventories',{}).get(a,{}))} for a,p in sc['actors'].items()],
       'organizations':deepcopy(c.get('groups',{})),
       'jobs':deepcopy(c.get('jobs',{})),'recipes':deepcopy(c.get('recipes',{})),
       'experiments':deepcopy(c.get('experiments',{})),
       'relationships':deepcopy(m.get('relations',{})),
       'relationship_evidence':deepcopy(m.get('relation_evidence',{})),
       'history':deepcopy(m.get('historical_archive',[])),
       'world_context':deepcopy(m.get('world_context',{})),
       'constraints':deepcopy(m['constraints']),'system':cfg['system']['enabled'],
       'model_initialization':deepcopy(m.get('model_initialization')),
       'source_sha256':m['source']['sha256'],
       'warnings':report['warnings']}
