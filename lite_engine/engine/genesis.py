"""M9 WGS: author-owned source, explicit proposal, deterministic compilation."""
from copy import deepcopy
from hashlib import sha256
import json,re,math
from . import world,civilization,social,cognition
VERSION='WGS-1';CLASSES=('hard_rules','initial_facts','creative_tendencies','open_variables')
HARD_SUPPORTED={'private_actor','causal_single_writer','finite_material','spatial_access'}
MODES={'auto','specified','existing'};ORIGINS={'user','user_confirmed','system_assumption','model_proposal','kernel'}
ID=re.compile(r'^[A-Za-z0-9_.\-]{1,80}$')
def _hash(text):return sha256(text.encode('utf-8')).hexdigest()
def _item(text,origin='system_assumption',status='proposed',**kw):return dict(text=text,origin=origin,status=status,**kw)
def _genre(s):
    if any(x in s for x in ('修仙','宗门','筑基','灵根','功法','仙侠')):return 'cultivation'
    if any(x in s for x in ('人工智能','未来','2076','科幻','智力生产','星际','赛博')):return 'future'
    return 'urban'
def _template(genre):
    # Explicit bounded offline template, not semantic extraction; no predetermined future events.
    if genre=='cultivation':
        title='待定 · 修仙世界';places={'outer_court':{'label':'外门院落','description':'宗门弟子日常活动的院落'},'market':{'label':'山下坊市'},'herb_field':{'label':'药田'}}
        people=[('a','陆青','outer_court','习得技艺','宗门杂役'),('b','许清','outer_court','维持药田','药田照料者'),('c','周掌柜','market','维持生计','商贩')];tech='herbal_knowledge';product='herbal_bundle';matter='herbs';opening='外门院落开放，弟子可以自行安排活动；不预定晋升或结局。'
    elif genre=='future':
        title='待定 · 未来社会';places={'residence':{'label':'居民区'},'job_center':{'label':'就业服务点','description':'公开登记求职的场所'},'workshop':{'label':'公共工作间'}}
        people=[('a','周岑','job_center','寻找谋生机会','求职者'),('b','沈禾','job_center','维持工作间运转','技工'),('c','林远','residence','维持社区生活','居民')];tech='repair_knowledge';product='repair_kit';matter='parts';opening='就业服务点正在开放，求职者与其他人物自主决定行动；制度细节仍待作者核定。'
    else:
        title='待定 · 都市世界';places={'residence':{'label':'居民区','description':'人们日常生活及相遇的居民区'},'campus':{'label':'校园'},'shop':{'label':'社区店铺'}}
        people=[('a','林舟','residence','找到立足之地','青年'),('b','许宁','residence','维持生计','店员'),('c','顾晓','campus','完成学习与生活','学生')];tech='service_knowledge';product='prepared_goods';matter='materials';opening='居民区、校园与商铺可通行，各人物从其起始地点自主行动，不预设感情发展。'
    ids=[x[0] for x in people];loc=list(places);actors={a:{'name':name,'aspirations':[goal],'occupation':job,'background':{'system_assumption':'普通生活经历，已进入当前社会身份；出生、教育及家庭详情待确认'},'personality':{'cooperation':.42+i*.08,'trust':.55-i*.06},'values':['保持自主选择'],'fears':[],'curiosity':.35+i*.15,'preferences':{'care':.6 if a=='b' else .5,'purpose':.65 if a=='a' else .5}} for i,(a,name,p,goal,job) in enumerate(people)}
    edges=[{'from':p,'to':q,'minutes':15} for p in loc for q in loc if p!=q]
    ws={'places':places,'edges':edges,'positions':{a:p for a,n,p,g,j in people},'items':{},'accounts':{a:0 for a in ids},'organizations':{}}
    civ={'stocks':{p:{'food':8,'water':10,matter:8} for p in loc},'reserves':{p:{'food':24,'water':24} for p in loc},'regeneration':{p:{'food':{'period':60,'amount':1},'water':{'period':60,'amount':1}} for p in loc},'inventories':{a:{'food':1 if a=='a' else 4,'water':2,matter:2 if a=='b' else 0} for a in ids},'cash':{a:8 for a in ids},'knowledge':{'b':{tech:850}},'recipes':{product:{'input':{matter:1},'output':{product:1},'requires':[tech]}},'experiments':{tech+'_refined':{'input':{matter:1},'requires':[tech],'threshold':600}}}
    if genre=='urban':
        actors['a'].update(initial_drives={'affiliation':.77,'wealth':.62,'purpose':.30},preferences={'care':.9,'security':.55,'wealth':.6},background={'system_assumption':'刚进入社区，经济不稳定，尚未建立亲密关系'})
        actors['b'].update(initial_drives={'affiliation':.67,'purpose':.25},preferences={'care':.85,'purpose':.5},background={'system_assumption':'在社区店铺工作，有个人生活边界'})
        actors['c'].update(initial_drives={'purpose':.7},preferences={'purpose':.9,'curiosity':.7})
        civ['knowledge']={};civ['recipes']={};civ['experiments']={};civ['cash']={'a':4,'b':25,'c':12}
        civ['jobs']={'shop_help':{'place':'residence','employer':'b','wage':2,'capacity':2,'label':'社区临时帮工'}}
        civ['relations']={'a':{'b':{'trust':.45,'affinity':.35,'interactions':0}},'b':{'a':{'trust':.4,'affinity':.3,'interactions':0}}}
    elif genre=='cultivation':
        actors['a'].update(initial_drives={'purpose':.90,'affiliation':.56,'wealth':.25},curiosity=.82,preferences={'curiosity':.97,'purpose':.85,'care':.62})
        actors['b'].update(initial_drives={'purpose':.75,'affiliation':.7},curiosity=.72,preferences={'care':.9,'curiosity':.8})
        civ['inventories']['a'][matter]=2;civ['stocks']['outer_court'][matter]=4;civ['stocks']['herb_field'][matter]=25
        civ['cash']={'a':2,'b':10,'c':30};civ['jobs']={'herb_care':{'place':'outer_court','employer':'b','wage':1,'capacity':2,'topic':'herbal_knowledge','label':'药田协作'}}
    else:
        actors['a'].update(initial_drives={'wealth':.86,'safety':.65,'purpose':.55},preferences={'wealth':.95,'security':.9,'care':.3},background={'system_assumption':'无稳定工作，现金与个人材料有限'})
        actors['b'].update(initial_drives={'purpose':.65,'wealth':.3},curiosity=.65,preferences={'purpose':.8,'care':.65})
        actors['c'].update(initial_drives={'affiliation':.45,'wealth':.25},preferences={'care':.4,'wealth':.6})
        civ['cash']={'a':1,'b':40,'c':90};civ['inventories']['a']={'food':0,'water':1};civ['inventories']['b']['parts']=10
        civ['stocks']['job_center']['food']=2;civ['stocks']['job_center']['water']=5
        civ['jobs']={'repair_shift':{'place':'job_center','employer':'b','wage':3,'capacity':1,'topic':'repair_knowledge','label':'修理岗位'},'casual_task':{'place':'residence','employer':'c','wage':2,'capacity':2,'label':'社区临时服务'}}
    return title,{'actors':actors,'resources':{},'world_state':ws,'civilization':civ},opening
def build(source,fmt='text',genre='auto',opening_mode='auto'):
    fmt=fmt.lower().lstrip('.');fmt={'txt':'text','md':'markdown','yml':'yaml'}.get(fmt,fmt)
    if opening_mode not in MODES:raise ValueError('invalid opening mode')
    if fmt not in {'text','markdown','json','yaml'}:raise ValueError('unsupported source format')
    text=json.dumps(source,ensure_ascii=False,sort_keys=True,indent=2) if isinstance(source,dict) else source
    if not isinstance(text,str) or not text.strip() or len(text)>2_000_000:raise ValueError('source must be nonempty text, <=2MB characters')
    data=None
    if fmt=='json':data=json.loads(text)
    elif fmt=='yaml':
        try:import yaml
        except ImportError:raise ValueError('YAML import requires PyYAML')
        try:
            data=yaml.safe_load(text);raw=json.dumps(data,ensure_ascii=False,allow_nan=False)
            if len(raw)>4_000_000:raise ValueError('YAML expanded data too large')
        except (TypeError,ValueError,RecursionError,yaml.YAMLError):raise ValueError('YAML must contain ordinary finite JSON-compatible data')
    if data is not None and not isinstance(data,dict):raise ValueError('structured source must be an object')
    if genre=='auto':genre=(data or {}).get('genre') or _genre(text)
    if genre not in {'urban','cultivation','future'}:raise ValueError('invalid genre')
    title,scenario,opening=_template(genre)
    year=re.search(r'\b(1[89]\d\d|20\d\d|21\d\d|22\d\d)年',text)
    manifest={'schema':VERSION,'title':title,'genre':genre,'opening_mode':opening_mode,'source':{'text':text,'format':fmt,'sha256':_hash(text),'origin':'user'},'status':'draft','time_origin':year.group(0) if year else '待确认','assumptions':['题材模板为系统补全候选，人物、地点、资源、关系及开篇均需确认；并未语义解析原文。'],'constraints':{k:[] for k in CLASSES},'scenario':scenario,'scenario_origin':'system_assumption','initial_events':[],'historical_archive':[],'relations':deepcopy(scenario.get('civilization',{}).get('relations',{})),'opening':{'text':opening,'origin':'system_assumption','status':'proposed'},'narrative':{'perspective':'third_limited','focus_actor':'a','tone':'待作者确认','chapter_event_limit':20},'pending':['世界制度、人物成长史、真实背景和具体约束需作者确认或通过模型结构化生成。']}
    if genre=='cultivation':manifest['pending'].append('修仙境界、灵气及飞剑等超自然硬规则非当前内核能力；药草技术只是可运行候选机制。')
    if genre=='future':manifest['pending'].append('资本与智力垄断的制度机制尚未建模；候选仅体现初始资产差异和有限岗位。')
    if opening_mode=='auto':
        s2=deepcopy(scenario);loc=list(s2['world_state']['places']);s2['world_state']['positions']['a']=loc[-1]
        s3=deepcopy(scenario);s3['civilization']['inventories']['a']['food']=0;s3['civilization']['cash']['a']=2
        manifest['opening_candidates']=[{'title':'日常起点','text':opening,'scenario':deepcopy(scenario),'origin':'system_assumption'},{'title':'从另一地点开始','text':'主角从另一处初始地点开始，不指定之后遇见谁。','scenario':s2,'origin':'system_assumption'},{'title':'生存资源较紧张','text':'主角初始食物和现金较少，后续选择仍开放。','scenario':s3,'origin':'system_assumption'}]
    manifest['constraints']['hard_rules']=[_item(t,'kernel','enforced',code=c) for c,t in [('private_actor','人物私有信息不能自动公开'),('causal_single_writer','仅内核提交真实事件'),('finite_material','资源来源必须记账'),('spatial_access','空间可达性与同地交流')]]
    manifest['constraints']['initial_facts']=[_item('用户原文保留于 source；需结构化确认具体事实。','user','pending')]
    manifest['constraints']['open_variables']=[_item('人物命运、感情、社会变革、技术结果和结局不预定。','system_assumption','open')]
    if opening_mode=='specified':manifest['pending'].append('用户指定开篇的时间/地点/行为必须显式写入 scenario 与 initial_events；原文未经语义抽取。')
    if opening_mode=='existing':manifest['pending'].append('已有小说原文仅作为档案；需输入已确认历史事件及对应最新世界状态，否则拒绝初始化。')
    if data is not None:
        if 'scenario' in data:structured=data['scenario']
        elif {'actors','resources','world_state'}<=set(data):structured={k:data[k] for k in ('actors','resources','secret','world_state','civilization') if k in data}
        else:structured=None
        if structured is not None:
            manifest['scenario']=deepcopy(structured);manifest['scenario_origin']='user';manifest['assumptions']=[];manifest['pending']=[];manifest['relations']=deepcopy((structured.get('civilization') or {}).get('relations',{})) if isinstance(structured,dict) else {}
        for k in ('title','opening','narrative','initial_events','historical_archive','relations','constraints','assumptions','pending','time_origin','opening_mode'):
            if k in data:manifest[k]=deepcopy(data[k])
    return manifest
def validate(m):
    errors=[];warnings=[]
    def err(x):errors.append(x)
    if not isinstance(m,dict) or m.get('schema')!=VERSION:return {'ok':False,'errors':['invalid manifest schema'],'warnings':[]}
    source=m.get('source',{})
    if not isinstance(source,dict) or not isinstance(source.get('text'),str) or source.get('sha256')!=_hash(source.get('text','')):err('原始输入或来源校验失败')
    if m.get('opening_mode') not in MODES:err('开篇模式无效')
    if not isinstance(m.get('title'),str) or not m['title'].strip():err('缺少标题')
    opening=m.get('opening',{});narrative=m.get('narrative',{})
    if not isinstance(opening,dict) or not isinstance(opening.get('text'),str) or opening.get('origin') not in ORIGINS:err('开篇预览缺少原文或来源')
    if not isinstance(narrative,dict):err('叙事配置格式无效')
    constraints=m.get('constraints',{})
    if not isinstance(constraints,dict) or set(constraints)!=set(CLASSES):err('设定约束必须四类独立')
    else:
        for group,items in constraints.items():
            if not isinstance(items,list):err('约束列表格式无效 '+group);continue
            for x in items:
                if not isinstance(x,dict) or not isinstance(x.get('text'),str) or x.get('origin') not in ORIGINS:err('无效约束 provenance '+group);continue
                if group=='hard_rules' and x.get('code') not in HARD_SUPPORTED:
                    if x.get('status') in ('enforced','confirmed','required'):err('硬规则内核尚未实现：'+x['text'][:120])
                    else:warnings.append('待确认/待实现硬规则：'+x['text'][:120])
                if group=='creative_tendencies' and x.get('status')=='enforced':err('创作倾向不得成为硬行为约束')
    sc=m.get('scenario');actors={};ws={};civ={}
    if not isinstance(sc,dict) or set(sc)-{'actors','resources','secret','world_state','civilization'} or not {'actors','resources','world_state'}<=set(sc):err('scenario 必须是 Kernel.init 有效字段')
    else:
        actors=sc.get('actors',{});ws=sc.get('world_state',{});civ=sc.get('civilization',{})
        if not isinstance(actors,dict) or not actors or len(actors)>200:err('人物必须为 1–200 个有效档案');actors={}
        if any(not isinstance(a,str) or not ID.fullmatch(a) or not isinstance(p,dict) for a,p in actors.items()):err('人物 ID/档案无效')
        for a,p in actors.items():
            forbidden={'author','narrative','plot','global_secret','god','ending','all_characters','constraints'}
            def has_global(o,depth=0):
                if depth>24:return True
                if isinstance(o,dict):return bool(set(o)&forbidden) or any(has_global(v,depth+1) for v in o.values())
                if isinstance(o,list):return any(has_global(v,depth+1) for v in o)
                return False
            if isinstance(p,dict) and has_global(p):err('人物档案混入作者/全局信息：'+a)
        if not isinstance(sc.get('resources'),dict) or any(type(v) is not int or v<0 for v in sc.get('resources',{}).values()):err('原资源池必须为非负整数')
        try:
            if not isinstance(ws,dict):raise ValueError('world state object required')
            w=world.initialize(ws,actors)
            for p in actors.values():social.initial(p);cognition.initial(p)
            if civ is not None and 'civilization' in sc:civilization.initialize(civ,actors,w)
        except (ValueError,KeyError,TypeError,AttributeError,OverflowError) as e:err('世界/人物/资源一致性：'+str(e)[:160])
    rel=m.get('relations',{})
    if not isinstance(rel,dict):err('关系图格式无效')
    else:
        for a,targets in rel.items():
            if a not in actors or not isinstance(targets,dict):err('关系发起人物无效');continue
            for b,v in targets.items():
                if b==a or b not in actors or not isinstance(v,dict):err('关系目标无效');continue
                if set(v)!={'trust','affinity','interactions'} or any(type(v.get(k)) not in (float,int) or not math.isfinite(v[k]) or not 0<=v[k]<=1 for k in ('trust','affinity')) or type(v.get('interactions')) is not int or v['interactions']<0:err('关系状态无效')
    arch=m.get('historical_archive',[]);seen=set();authorized={};last=-float('inf');confirmed_arch=0
    if not isinstance(arch,list):err('历史档案必须列表');arch=[]
    for x in arch:
        if not isinstance(x,dict) or not isinstance(x.get('id'),str) or not ID.fullmatch(x['id']) or x['id'] in seen or type(x.get('time')) is not int or x['time']>0 or x['time']<last or not isinstance(x.get('text'),str):err('历史事件 ID/时间顺序/原文无效');continue
        seen.add(x['id']);last=x['time']
        if x.get('origin') not in ORIGINS:err('历史缺少来源')
        known=x.get('known_to',[])
        if not isinstance(known,list) or any(not isinstance(a,str) or a not in actors for a in known):err('历史获知人物范围无效');continue
        if x.get('origin')=='model_proposal' and (not x.get('source_quote') or x['source_quote'] not in source.get('text','')):err('模型历史缺少原文锚点')
        if x.get('status')=='confirmed':confirmed_arch+=1;authorized[x['id']]=set(known)
        else:warnings.append('未确认历史不会写入运行状态：'+x['id'])
    if m.get('opening_mode')=='existing' and (m.get('scenario_origin') not in ('user','user_confirmed','model_proposal') or not confirmed_arch):err('已有小说续写必须提供结构化确认历史与最新世界状态')
    if m.get('opening_mode')=='specified' and m.get('scenario_origin')=='system_assumption':err('指定开篇必须结构化确认时间、人物及地点；不可直接使用模板代替')
    events=m.get('initial_events',[])
    if not isinstance(events,list):err('初始事件队列必须列表');events=[]
    for e in events:
        if not isinstance(e,dict) or set(e)-{'actor','time','text','origin','status','source_id'} or e.get('actor') not in actors or type(e.get('time')) is not int or e['time']<0 or not isinstance(e.get('text'),str) or e.get('origin') not in ORIGINS:err('初始事件必须指定有效接收人物、非负时间及来源');continue
        if e.get('source_id') is not None and e.get('actor') not in authorized.get(e['source_id'],set()):err('历史事件未确认或该人物未获知')
    if m.get('scenario_origin') not in ORIGINS:err('世界场景来源无效')
    for x in m.get('pending',[]) if isinstance(m.get('pending'),list) else []:warnings.append(str(x)[:160])
    if m.get('scenario_origin')=='system_assumption':warnings.append('离线模板是候选，不是原文事实；需用户确认后才初始化。')
    return {'ok':not errors,'errors':errors,'warnings':warnings}
def compile_manifest(manifest,confirmed=False):
    if confirmed is not True:raise ValueError('必须明确确认世界初始条件')
    result=validate(manifest)
    if not result['ok']:raise ValueError('; '.join(result['errors']))
    scenario=deepcopy(manifest['scenario']);relations=manifest.get('relations',{})
    if relations:
        if 'civilization' not in scenario:raise ValueError('初始关系需要 M8 文明状态')
        scenario['civilization']['relations']=deepcopy(relations)
    observations=[{k:e[k] for k in ('time','actor','text')} for e in manifest.get('initial_events',[]) if e.get('status') in ('confirmed','proposed')]
    return scenario,observations
def initialize(kernel,manifest,confirmed=False):
    sc,queue=compile_manifest(manifest,confirmed)
    kernel.init(**sc)
    for e in queue:kernel.schedule(e['time'],e['actor'],e['text'])
    return kernel.verify()
