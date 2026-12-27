"""Finite, genre-specific system catalog. Versioned SKU IDs, immutable root funding.
Purchasing transfers material; using consumes an actual item and records a bounded
effect. No historical save is restocked or repriced by upgrading the application.
"""
from dataclasses import dataclass
from copy import deepcopy

@dataclass(frozen=True)
class Product:
    sku: str
    resource: str
    title: str
    category: str
    price: int
    initial_stock: int
    description: str
    tier: str = ''
    effect: tuple = ()
    prerequisite: str = ''
    service: bool = False

# 'ration' and 'water' are historical immutable SKUs and prices.
BASE = (
    Product('ration','food','粮食','日常补给',2,0,'普通食物，随身携带后可以进食。'),
    Product('water','water','清水','日常补给',1,0,'补充饮水，随身携带后可以饮用。'),
)
# The tier is an explicit setting of a new, fictional item, not a rating of characters.
CULTIVATION = (
    Product('tw1_baicao','tw1_baicao','《百草识灵篇》','功法与典籍',2,3,'研读可掌握基础药草知识，解锁符合条件的药田协作和药草加工。','黄阶下品',('study','herbal_knowledge',420)),
    Product('tw1_baicao_adv','tw1_baicao_adv','《百草辨性录》','功法与典籍',4,1,'已掌握基础药草知识后研读，提高药草知识，帮助后续药草研究。','黄阶上品',('study','herbal_knowledge',650),'herbal_knowledge'),
    Product('tw1_array_book','tw1_array_book','《山门阵纹初解》','功法与典籍',4,1,'研读获得基础阵纹知识，可用青纹石制作阵纹标桩；不直接获得护山大阵。','黄阶中品',('study','tw1_array_basics',420)),
    Product('tw1_bigu','tw1_bigu','辟谷丹','丹药',2,6,'服用一枚可降低当前饥饿需求；不能永久免食。','一阶下品',('drive','hunger',0.65)),
    Product('tw1_qinglu','tw1_qinglu','清露丹','丹药',1,6,'服用一枚补充水分，降低口渴需求。','一阶下品',('drive','thirst',0.55)),
    Product('tw1_yangxi','tw1_yangxi','养息散','丹药',3,3,'服用一份缓解当前生存压力；不会凭空治愈重伤。','一阶中品',('drive','safety',0.25)),
    Product('tw1_stone','tw1_stone','青纹石','宗门建设',1,8,'可作为阵纹标桩的制作材料，也可交入自己所属组织的库房。'),
    Product('tw1_timber','tw1_timber','青松木料','宗门建设',1,8,'可作为宗门物资入库；不自动生成建筑。'),
    Product('tw1_herbal','tw1_herbal','干制灵草','修习材料',1,8,'可加工为药草束，需要已掌握药草知识。'),
)
URBAN = (
    Product('tw1_urbanmeal','tw1_urbanmeal','便携营养餐','生活补给',1,8,'食用后降低饥饿需求。','',('drive','hunger',0.60)),
    Product('tw1_urbanwater','tw1_urbanwater','运动饮料','生活补给',1,8,'饮用后降低口渴需求。','',('drive','thirst',0.60)),
    Product('tw1_servicebook','tw1_servicebook','实用服务技能手册','技能学习',2,2,'读完掌握基础服务知识，可用于符合条件的工作与制作。','',('study','service_knowledge',420)),
    Product('tw1_urbanmaterial','tw1_urbanmaterial','手工材料包','工具材料',2,5,'可用于加工制作，或交入本人所属组织。'),
)
HISTORICAL=(
    Product('tw1_histmeal','tw1_histmeal','行路干粮','行李补给',1,8,'食用后降低饥饿需求。','',('drive','hunger',0.65)),
    Product('tw1_histsalves','tw1_histsalves','随行药包','行李补给',2,5,'使用后缓解当前生存压力。','',('drive','safety',0.25)),
    Product('tw1_histbook','tw1_histbook','《工务常识》','典籍',2,2,'研读获得基础工务知识，可制作木制用具。','',('study','tw1_craft_basics',420)),
    Product('tw1_histwood','tw1_histwood','成束木料','工务材料',1,8,'用于加工简单用具，或交入组织仓库。'),
)
FUTURE=(
    Product('tw1_futuremeal','tw1_futuremeal','浓缩能量餐','生存补给',1,8,'食用后降低饥饿需求。','',('drive','hunger',0.65)),
    Product('tw1_futurewater','tw1_futurewater','净化补水包','生存补给',1,8,'使用后降低口渴需求。','',('drive','thirst',0.65)),
    Product('tw1_techbook','tw1_techbook','基础设备维护手册','技术资料',2,2,'学习基础修理知识，可参与相符的维修工作。','',('study','repair_knowledge',420)),
    Product('tw1_techparts','tw1_techparts','标准维修组件','技术材料',1,8,'可用于制作维修工具，需要基础修理知识。'),
)
COMMON=(
    Product('tw1_travelmeal','tw1_travelmeal','耐储口粮','生活补给',1,8,'食用后降低饥饿需求。','',('drive','hunger',0.65)),
    Product('tw1_travelwater','tw1_travelwater','密封水囊','生活补给',1,8,'饮用后降低口渴需求。','',('drive','thirst',0.65)),
    Product('tw1_travelkit','tw1_travelkit','应急物资包','生活补给',2,5,'使用后缓解当前生存压力。','',('drive','safety',0.25)),
)
EXISTING=(
    Product('tw1_existing_herbs','herbs','药草','修习材料',1,0,'可用于已有药草加工或研究规则。'),
    Product('tw1_existing_parts','parts','零件','技术材料',1,0,'用于已有修理或设备加工规则。'),
    Product('tw1_existing_materials','materials','材料','工具材料',1,0,'实际物资，可用于已有工艺或组织入库。'),
)
ALL=BASE+CULTIVATION+URBAN+HISTORICAL+FUTURE+COMMON+EXISTING
RESOURCE_LABELS={p.resource:p.title for p in ALL}
RESOURCE_LABELS.update({'tw1_array_basics':'基础阵纹知识','tw1_array_marker':'阵纹标桩','tw1_herbal_bundle':'干制药草束','tw1_craft_basics':'基础工务知识','tw1_wood_tool':'木制用具','tw1_prepared_goods':'手工加工品','tw1_repair_kit':'维修工具'})
def group(cfg):
    fam=cfg.get('family','');template=cfg.get('template','')
    if template=='cultivation' or fam in ('东方仙侠','传统玄幻','玄幻脑洞','都市高武'):return CULTIVATION
    if fam in ('历史古代','历史脑洞','古代言情'):return HISTORICAL
    if template=='future' or fam=='科幻':return FUTURE
    if template=='urban' or fam in ('都市日常','都市脑洞','现代言情'):return URBAN
    return COMMON

def fund_initial(manifest):
    """Only an unconfirmed, original generated root may receive initial assets."""
    cfg=manifest['textworld']; sy=cfg['system']
    if not sy['enabled'] or manifest.get('scenario_origin') not in ('system_assumption','model_proposal'):return
    civ=manifest['scenario']['civilization']; station=sy['station']; vault=civ['reserves'][station]
    selected=group(cfg)
    # Never overwrite authored items or previously populated allocations.
    for p in selected:
        if p.resource not in vault:vault[p.resource]=p.initial_stock
    recipes=civ.setdefault('recipes',{})
    def recipe(k,input,output,requires):
        recipes.setdefault(k,dict(input=input,output=output,requires=requires))
    if selected is CULTIVATION:
        recipe('tw1_array_marker',{'tw1_stone':1},{'tw1_array_marker':1},['tw1_array_basics'])
        recipe('tw1_herbal_bundle',{'tw1_herbal':1},{'tw1_herbal_bundle':1},['herbal_knowledge'])
    elif selected is HISTORICAL:recipe('tw1_wood_tool',{'tw1_histwood':1},{'tw1_wood_tool':1},['tw1_craft_basics'])
    elif selected is FUTURE:recipe('tw1_repair_kit',{'tw1_techparts':1},{'tw1_repair_kit':1},['repair_knowledge'])
    elif selected is URBAN:recipe('tw1_prepared_goods',{'tw1_urbanmaterial':1},{'tw1_prepared_goods':1},['service_knowledge'])
    manifest['assumptions'].append('创世时封存与题材对应的商城物资；商品数量计入初始守恒，使用与兑换才实际变动。')

def legacy_lessons(cfg):
    """No new stock for old worlds: funded knowledge instruction is a service, not an item."""
    selected=group(cfg)
    if selected is CULTIVATION:
        return (
            Product('tw1_lesson_herbal','', '百草入门指导','系统传承',2,0,'一次基础药草知识指导；解锁实际药草相关规则，不发放虚构秘籍。','',('study','herbal_knowledge',420),service=True),
            Product('tw1_lesson_herbal_adv','', '药性精研指导','系统传承',4,0,'已有基础后进阶学习，提高实际知识水平。','',('study','herbal_knowledge',650),'herbal_knowledge',True),
        )
    if selected is URBAN:return (Product('tw1_lesson_service','','实用服务技能指导','技能学习',2,0,'获得基础服务知识；不会虚构收入或工作资格。','',('study','service_knowledge',420),service=True),)
    if selected is FUTURE:return (Product('tw1_lesson_repair','','设备维护指导','技术学习',2,0,'获得基础维修知识。','',('study','repair_knowledge',420),service=True),)
    return ()

def products(root,cfg):
    """Only immutable root-funded goods; old saves keep old stock, never mint."""
    sy=cfg['system'];initial=root['civilization']['reserves'][sy['station']]
    selected=group(cfg)
    catalog=[p for p in (*selected,*EXISTING,*BASE) if p in BASE or initial.get(p.resource,0)>0]
    if not any(initial.get(p.resource,0)>0 for p in selected):catalog=list(legacy_lessons(cfg))+catalog
    return {p.sku:p for p in catalog}

def lock_reason(p,c,actor):
    if p.prerequisite and c['knowledge'][actor].get(p.prerequisite,{}).get('understanding',0)<400:return '先掌握基础知识'
    if p.effect and p.effect[0]=='study' and c['knowledge'][actor].get(p.effect[1],{}).get('understanding',0)>=p.effect[2]:return '已经掌握'
    return ''

def rows(root,cfg,s,actor):
    sy=cfg['system']; c=s['civilization'];stock=c['reserves'][sy['station']];inv=c['inventories'][actor]
    here=s['world']['positions'][actor]==sy['station'] and actor not in s['world']['busy']
    busy=actor in s['world']['busy']
    offers=[]
    for p in products(root,cfg).values():
        lock=lock_reason(p,c,actor)
        remaining=(0 if lock=='已经掌握' else 1) if p.service else stock.get(p.resource,0)
        reason=lock or ('售罄' if remaining<=0 else '需返回补给站' if not here else '贡献点不足' if inv.get('tw_merit',0)<p.price else '')
        offers.append(dict(item=p.sku,label=p.title,category=p.category,description=p.description,rarity=p.tier,
            price=p.price,currency='贡献点',stock=remaining,owned=inv.get(p.resource,0),action='buy',available=not reason,reason=reason,delivery='service' if p.service else 'item'))
        if p.effect and not p.service and inv.get(p.resource,0)>0:
            offers.append(dict(item=p.sku,label=p.title,category='随身可用',description=p.description,rarity=p.tier,owned=inv[p.resource],action='use',
                available=not busy and not lock,reason=lock or ('移动途中' if busy else ''),verb='研读' if p.effect[0]=='study' else '使用'))
    return offers

def use_item(p,s,actor,quantity):
    """Actual one-item consumption; knowledge and need state change, never NPC decisions."""
    from engine import civilization as civ
    c=s['civilization'];inv=c['inventories'][actor]
    if quantity!=1 or not p.effect or inv.get(p.resource,0)<1:raise ValueError('没有可用的该物品')
    if actor in s['world']['busy']:raise ValueError('移动中无法使用该物品')
    reason=lock_reason(p,c,actor)
    if reason:raise ValueError(reason)
    civ.add(inv,p.resource,-1);civ.add(c['destroyed'],p.resource,1)
    return {p.resource:-1},apply_effect(p,s,actor)

def apply_effect(p,s,actor):
    """Record a bounded, explicit fictional learning or consumable outcome."""
    from engine import civilization as civ
    c=s['civilization'];typ,key,value=p.effect
    if typ=='study':
        old=c['knowledge'][actor].get(key,{'confidence':0,'understanding':0,'sources':[]})
        old['understanding']=max(old['understanding'],value);old['confidence']=max(old['confidence'],value)
        old['sources']=(old.get('sources',[])+[{'kind':'system_lesson' if p.service else 'system_manual','actor':actor,'time':s['time'],'item':p.sku}])[-50:]
        old.update(last_used=s['time'],last_decay=s['time']);c['knowledge'][actor][key]=old
        return {'kind':'knowledge','topic':key,'understanding':old['understanding']}
    d=c['people'][actor]['drives'];before=d[key];d[key]=civ.clamp(before-value)
    return {'kind':'need','need':key,'before':before,'after':d[key]}
