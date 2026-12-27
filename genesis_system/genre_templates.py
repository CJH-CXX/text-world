"""Original expanded WGS starting worlds. No external stories, characters or text.
Genre inspiration (public categories only, verified 2026-12-28):
https://fanqienovel.com/writer/zone/article/7711205840270655550
https://fanqienovel.com/writer/zone/article/7281251618199175225
Every row supplies real physical/social/economic initial conditions; unsupported
magic, disaster and institutional mechanics remain explicitly pending.
"""
from copy import deepcopy

# family, subtype; locations; occupations; independent goals; base raw/finished/skill;
# job labels; scarce convenience stock (food, water, raw); balances; wage;
# two physical path duration; concrete opening problem; rules not simulated; group type
ROWS=[
('东方仙侠','灵药山庄','山庄药房|晾药庭|溪畔药田','药房学徒|管药师|采药人','辨识药草并挣取口粮|整理散乱药材|维持溪畔采集','鲜药草|晒制药材|晾药技艺','整理药柜|晒药协作',(4,7,3),(4,16,9),2,(8,24),'药房干粮不多，新鲜药材正在等人整理；晾药庭有按次结算的协作事务。','药效、炼丹与修炼突破未建立','commercial'),
('东方仙侠','海岛问道','岛上小院|潮边药圃|木石码头','海岛借住者|岛民管事|码头工','学会岛上谋生技艺|保持补给稳定|维持码头收入','海木|竹木用具|木工手艺','补给清点|码头木工',(3,4,5),(3,12,16),1,(18,35),'小院饮水储备偏少；药圃和码头之间有可步行的道路。','潮汐、渡海、灵气及海兽未实现','informal'),
('传统玄幻','边城武馆','武馆前院|练习棚|补给街','练习者|馆务师|装备商','学会整理练习器具|维持武馆日常|从合法交换中获利','木料|练习器材|器械保养','整理场地|修整器材',(5,8,2),(6,20,25),2,(10,20),'练习棚有待整理的木料，馆务师需要短工；晋级不在开局承诺。','战斗、武道境界与战力数值未实现','academic'),
('传统玄幻','山海商队','商队驿舍|货物堆场|边镇市场','随队助手|账房|边镇行商','积累商旅信用|保持账目和物资平衡|建立稳定报价','布料|补给包|打包技艺','点货搬运|货物包装',(6,6,4),(4,28,22),3,(14,28),'驿舍和堆场之间有货物整理机会，远处市场可以到达。','远距离商路、战斗与异兽行动未实现','commercial'),
('玄幻脑洞','遗迹工匠','遗迹外营|零件房|临时工棚','新到工匠|旧物管事|修理者','寻找可用材料|维护有限储备|通过修理积累口碑','残旧构件|修复工具|构件整理','分类登记|辅助手工修理',(4,6,6),(3,17,11),2,(11,22),'营地只有少量饮水和残旧构件；先整理、交易，遗迹效果未被证明。','遗迹机关、金手指与超常奖励未实现',None),
('玄幻脑洞','秘境经营','山间前站|简易材料棚|邻村集市','前站协助者|前站管事|邻村商人','让小站有收入|控制支出|完成真实买卖','石材|储物器具|石材整理','前站清点|器具制作',(3,5,7),(4,18,26),2,(13,31),'前站可整理材料、处理现有补给，旁边集市有自己的商人。','秘境副本、开挂产出、签到返利未实现','commercial'),
('都市日常','大学社团','校园活动室|教学楼|创业街','大学新生|活动管理员|街边店员','安排课外学习与社交|维持公共活动|挣得工作收入','纸材|活动用品|版面整理','布置活动室|资料整理',(5,8,5),(7,19,23),2,(6,15),'活动室有待整理的资料和纸材；社团关系需要实际往来形成。','学分考核、课程与互联网活动系统未实现','academic'),
('都市日常','小店创业','街角铺面|备货间|社区市场','店铺帮工|铺主|供应商','攒下经营资金|控制库存与开支|建立回头客','包装材|包装商品|货品包装','接班理货|商品包装',(4,9,6),(6,32,18),3,(5,14),'街角店主现有资金可以支付一次理货，备货间的材料有真实数量。','租赁、工商注册与现代税务未实现','commercial'),
('都市日常','返乡工作室','村口工作室|材料田|乡镇集市','返乡青年|本地合作者|摊主','试着建立稳定生计|维持协作收入|经营当地货摊','藤材|手工编织件|藤编技艺','临时协作|藤编帮工',(7,5,4),(8,21,13),2,(17,27),'工作室工具待整理，材料田和集市各有真实资源与人物。','现代物流、线上销售与土地制度未实现','commercial'),
('都市脑洞','穿书打工人','合租楼|工作间|社区便利店','新入职员工|项目管事|便利店主','维持收入并判断自己掌握的信息|完成项目事务|按自己的经营计划工作','纸材|文件册|文档整理','项目资料协作|文件整理',(3,7,5),(3,29,17),3,(8,16),'合租楼日常物资紧张，工作间有短期协作岗位；原书记忆若导入也须实际验证。','原著剧情推断、角色命运与超自然穿书机制未实现',None),
('都市脑洞','重返毕业季','毕业生宿舍|就业服务厅|餐饮街','待毕业学生|就业点职员|小店经营者','寻找合适工作|维持当地服务|保持店面收入','纸件|求职资料册|资料编辑','登记资料协助|资料编排',(5,6,4),(4,18,25),2,(7,18),'毕业生有有限生活费和就业资料可整理；职业去向仍取决于实际选择。','时间重置、预知未来与就业制度未实现',None),
('都市高武','民间训练馆','报名区|器材间|商铺','训练新人|器材管理员|便利摊主','学习基础训练常识|维护器材与资金|经营普通商品','旧零件|保养器件|器材维护','清点器械|设备保养',(4,7,3),(5,16,19),2,(5,13),'报名区尚需整理器械，现有工作可支付报酬；觉醒未自动发生。','灵气、战斗、觉醒与修炼进化未实现',None),
('科幻','近地空间站','生活舱|维护舱|交换节点','站务新人|维修技师|物资协调员','熟悉空间站日常|维护器件|管理有限供给','维护零件|维修件|接口检修','库存登记|维修辅助',(3,4,7),(5,23,28),3,(7,19),'生活舱水和食物有限；维护舱零件可以实际取得，但不存在无条件生命保障。','真空航行、氧气和轨道力学未实现','informal'),
('科幻','月面基地','居住模块|采样舱|补给站','基地记录员|材料技师|补给管事','学习材料整理|完成物资维护|稳定补充库存','月面样品|标记样品|样本处理','登记样本|材料筛理',(3,5,8),(3,19,22),2,(12,25),'居住模块饮水偏少，采样舱有有限样品；补给站并非无限仓库。','月球重力、辐射、氧气和采矿未实现','academic'),
('科幻','边缘拓殖点','拓殖营地|公共工坊|交换港','拓殖居民|工坊技师|港口商人','建设稳定生计|维持工坊运转|管理到港物资','合金料|备用构件|合金加工','营地整理|工坊协作',(4,5,5),(4,25,31),3,(19,35),'营地有有限材料和补给，工坊需要协作；跨星航线只是背景。','星际航线、行星人口与舰队未实现','commercial'),
('科幻','AI社区工坊','居民服务点|维修间|商业接口区','普通技能劳动者|维修员|服务经营者','在劳动市场中获得收入|维持维修服务|经营本地业务','通用部件|检修工具|部件检修','服务台整理|部件检查',(6,7,4),(3,30,27),3,(9,16),'服务点当前工作机会有限，维修间有实际工具材料；垄断制度尚未建模。','人工智能自治、智力垄断与自动化生产未实现','commercial'),
('末世','停电城市','临时楼道|水池边|应急库房','求生居民|库房值守者|邻里修理员','找到可靠生活物资|维持库房秩序|修整可用器具','旧木板|简易木箱|木器修理','库房清点|木器修补',(2,3,5),(3,11,15),1,(12,24),'楼道食水偏少，水池和库房各有有限储备；没有预设灾难或敌人出现。','供电网络、灾害演化及伤病未实现','informal'),
('末世','洪水之后','高地营地|临时水站|材料棚','避难居民|补给管事|搬运者','保障基本生存|安排库存保管|赚取协作报酬','漂流木|木制储物箱|木材处理','整理补给|材料搬运',(3,2,6),(2,14,10),1,(15,30),'高地营地食水紧张，水站库存独立；需要实际移动、补给和交易。','水位、洪灾伤害与救援系统未实现','informal'),
('末世','寒潮营地','临时暖屋|储水点|材料仓','安置居民|后勤值守者|手工维修者','保有食水与合作关系|守住供给|利用材料开展维修','布料|保暖用品|布料加工','整理暖屋|加工布料',(2,4,3),(2,12,9),1,(10,29),'暖屋库存少、仓库有限；能否度过寒潮仍取决于实际物资。','温度、冻伤、建筑供暖未实现',None),
('历史古代','县学书院','县学院落|书坊|集市','县学书生|书坊管事|集市商户','积累知识与生活费|经营书坊|保持物资交易','纸张|誊写册|誊抄技艺','整理书案|誊抄协作',(5,8,4),(4,18,20),2,(9,18),'县学邻近书坊，书案需要整理；学习和谋生互有代价。','科举制度、官阶与真实历史考据未实现','academic'),
('历史古代','县城小吏','县署外厅|档案房|街巷集市','县署见习|档案吏|街巷商人','学习登记与谋生|维护档案|经营日常铺面','纸张|登记册|誊录技艺','清点文书|档案誊录',(5,7,5),(3,21,15),2,(8,21),'县署外厅有一批登记事务，档案房材料有限，未授予主角司法权。','司法、税制和官僚权责未实现',None),
('历史古代','驿站经商','旧驿厅|货棚|河边市集','驿路行客|驿站伙计|河边商人','取得合法收入|维持驿站事务|建立互惠交易','竹材|货篮|编织技艺','协助驿站|货篮制作',(4,8,5),(5,22,19),2,(18,32),'旧驿厅正在清点待用物资，货棚有真实库存；商路需亲自走。','跨城运输、关税与驿传制度未实现','commercial'),
('历史脑洞','工坊改革','手工作坊|料仓|市集铺面','工坊新人|作坊管事|铺面商人','积累材料加工经验|维持作坊账本|寻求可兑现报价','铁料|修整工具|手工锻造','工坊整理|加工辅助',(5,7,6),(5,24,30),3,(12,22),'工坊有少量铁料和短工机会；尚未自行建立工业体系。','热力、机器效率与工业扩张未实现','commercial'),
('历史脑洞','海港贸易','海港驿舍|码头堆场|集散市集','港口学徒|码头账房|杂货商','学习计价与运输准备|保持货运登记|维持可持续交易','绳材|货物包扎件|绳结打包','码头点货|包装协作',(6,6,5),(5,27,33),3,(13,24),'堆场货物需要实际包装与整理，远洋贸易仍未开启。','海运航线、国际外交、殖民与关税制度未实现','commercial'),
('西方奇幻','边陲领地','领地公所|木工场|边镇市场','领地新居民|公所管事|边镇商人','在有限资源中建立生计|维持领地物资|自主完成交易','木料|木制器具|木工制作','公共清点|木工协作',(4,7,6),(4,26,22),2,(14,30),'公所现有库存和雇主资金有限，木工场与市场可实际到达。','封地征税、军队、法术及领土扩张未实现','informal'),
('西方奇幻','学院工坊','学院外院|器具工坊|学园商店','学院学徒|工坊教师|商店主管','学习普通工坊技艺|维护器具|维持商品供应','玻璃胚|器具|玻璃处理','工坊整理|器具制作',(6,8,4),(4,18,25),2,(8,17),'外院布置普通工坊课题，工坊材料可领用或交易；法术不以文字宣称生效。','魔法、咒语、法力和学院考核未实现','academic'),
('悬疑灵异','夜班规约','夜班前厅|值班档案处|旧街补给点','临时夜班员|值班负责人|旧街店主','理解值班要求并保护个人安全|维持值班安排|完成普通交易','记录纸|值班记录册|记录整理','值班资料整理|档案分类',(4,5,5),(3,17,13),2,(9,22),'前厅有明确日常岗位和文件整理机会；异常规约是待核实的线索，非预定怪物触发。','超自然规则、生死判定、怪谈惩罚及调查系统未实现',None),
('悬疑灵异','档案室疑云','档案接待处|文件库|邻街茶铺','档案助理|文件管理员|茶铺经营者','核实已知观察信息|妥善管理文件|维持自身生计','档案纸|整理文件册|文件编目','档案登记|分类协助',(5,7,6),(5,22,18),2,(7,16),'接待处有待整理文件，管理员知道自己的核对方法；未预先确定事件真相。','犯罪侦查、物证推理与结案系统未实现','academic'),
('游戏竞技','职业训练营','训练大厅|后勤库房|赛前补给区','训练新人|后勤负责人|用品商','熟悉训练流程|维护设备和补给|完成普通供货','器材零件|维护用品|器材检查','后勤清点|设备整理',(5,8,4),(5,21,24),2,(5,12),'训练大厅需要后勤整备，后勤库房资源有限；比赛成绩不会自动产生。','赛事匹配、比赛判定与职业能力树未实现',None),
('现代言情','合租生活','合租客厅|公共工作区|社区商铺','合租住户|公共区管理员|店员','取得稳定收入并尊重同住者边界|维护公共事务|经营小铺','清洁布材|整理用品|布料加工','公共区整理|用品整理',(6,7,4),(7,22,19),2,(6,12),'合租客厅和公共区各有日常事务，邻近人物有自己的目标与生活。','租约、婚姻制度及情感承诺不可自动达成',None),
('现代言情','毕业留城','学生公寓|毕业展厅|社区咖啡铺','毕业生|展厅协作者|咖啡铺店员','完成可以实际参与的事务并寻找工作|维护展厅安排|完成经营日常','展板材料|展示资料|展览整理','整理展厅|资料布置',(5,8,5),(4,18,22),2,(7,19),'毕业展厅尚有整理工作，校园关系在相处中继续变化；未来去向开放。','毕业考核、正式就业、感情发展不预设',None),
('古代言情','药铺学徒','药铺前堂|药材庭|坊间市集','药铺学徒|药铺师傅|坊间商户','练习普通药材识别|维持药铺库存|完成换购','干药草|药材包|药材晾晒','整理药柜|晾晒协作',(4,7,6),(4,21,16),2,(9,18),'前堂药材有待整理，药材庭能实际取材；医术疗效和关系并未预设。','医疗、疾病处理、婚姻与社会制度未实现','commercial'),
('古代言情','商户世家','商户外堂|账房|临街铺面','商户见习者|账房管事|店铺伙计','学习登记并减少经济依赖|维持账目秩序|保有工作收入','账纸|账册|账目整理','清点账册|誊录协作',(6,7,4),(7,30,16),3,(8,15),'外堂有整理账册事务，账房与铺面之间能实际往来；不规定婚约或权力归属。','继承、宅院等级与婚姻制度未实现','commercial'),
('无限流','补给中转站','中转大厅|临时库房|交换间','新抵达者|库房协助者|交换商','保有食水并了解实际环境|维护仓储|按既有报价交换','废旧零件|应急工具|器具整理','仓储清点|器具修整',(3,4,5),(3,16,22),2,(7,15),'大厅补给有限，库房与交换间是实际地点，没有预定传送或副本奖励。','跨世界传送、副本、死亡返还和任务生成未实现',None),
('自定义','岛屿聚落','岛上广场|手工作坊|海边市集','新来居民|手艺人|市集商贩','寻找谋生方式|维持手工作坊|形成独立交易安排','岛木|木制用具|木材手艺','广场整理|手工协作',(5,6,6),(4,20,18),2,(15,26),'岛上补给分布不均，手工作坊与市集拥有真实库存及岗位。','船舶、气象、海洋生态仍需实际规则验证','informal')
]

def _record(row):
    (family,sub,places,roles,goals,materials,jobs,stock,cash,wage,mins,opening,pending,group)=row
    return {'family':family,'subgenre':sub,'places':places.split('|'),'roles':roles.split('|'),'goals':goals.split('|'),'materials':materials.split('|'),'jobs':jobs.split('|'),'stock':stock,'cash':cash,'wage':wage,'minutes':mins,'opening':opening,'pending':pending,'group':group}
VARIANTS={(x['family'],x['subgenre']):x for x in map(_record,ROWS)}
assert len(VARIANTS)==len(ROWS)

def public_variants(family):
    return {s:{k:deepcopy(v[k]) for k in ('places','roles','opening','pending')} for (f,s),v in VARIANTS.items() if f==family}
def get_variant(family,subgenre):
    v=VARIANTS.get((family,subgenre));return deepcopy(v) if v else None

def build_variant(family,subgenre,who='a'):
    d=get_variant(family,subgenre)
    if d is None:return None
    # All numerical effects are actual M9 fields; no custom simulation or
    # privileged player identity. Actors b/c have independent goals and skills.
    loc=('hub','worksite','exchange');ids=('a','b','c');raw,product,skill=d['materials'];food,water,material=d['stock']
    # Stable original names, distinct across genre selections, no references
    # to published fictional characters. User may replace their own profile.
    pool=('许澄','岑若','周棠','江屿','林知','顾临','陆槐','苏砚','唐禾','沈芷','陈栖','钟远','季宁','宋晴','梁执','温庭','程序','孟笙')
    if family=='西方奇幻':pool=('伊诺','阿芙','洛安','艾洛','塞恩','诺拉','莱特','维娅','米恩')
    shift=sum(ord(ch) for ch in subgenre)%len(pool)
    names=tuple(pool[(shift+i*3)%len(pool)] for i in range(3))
    actors={}
    for i,a in enumerate(ids):
        g=d['goals'][i]
        actors[a]={'name':names[i],'occupation':d['roles'][i],'aspirations':[g],'values':['保持自主选择','按真实交换和能力办事'],
            'personality':{'cooperation':(.48,.56,.43)[i],'trust':(.51,.47,.59)[i]},'curiosity':(.54,.72,.38)[i],
            'preferences':{'purpose':(.72,.66,.46)[i],'wealth':(.66,.52,.82)[i],'security':(.75 if food<=3 or water<=4 else .52,.50,.58)[i],'care':(.55,.63,.48)[i]},
            'initial_drives':{'hunger':.5 if food<=3 and a=='a' else .25,'thirst':.55 if water<=4 and a=='a' else .25,'wealth':.7 if d['cash'][i]<=4 else .35,'purpose':.65 if a=='b' else .55}}
    # Connected, not a universal teleport map: hub -> worksite -> exchange.
    edges=[]
    for i,(x,y) in enumerate(zip(loc,loc[1:])):
        edges.extend([{'from':x,'to':y,'minutes':d['minutes'][i]},{'from':y,'to':x,'minutes':d['minutes'][i]}])
    world={'places':{p:{'label':n,'description':n+'，实际可到达的场所；资源和活动由账本记录。'} for p,n in zip(loc,d['places'])},
           'edges':edges,'positions':{'a':'hub','b':'hub','c':'exchange'},'items':{},'accounts':{a:0 for a in ids},'organizations':{}}
    stocks={'hub':{'food':food,'water':water,raw:material},
            'worksite':{'food':max(1,food//2),'water':max(1,water//2),raw:material+3},
            'exchange':{'food':food+4,'water':water+3,raw:max(1,material-2)}}
    reserves={p:{'food':8+food//2,'water':8+water,'{}'.format(raw):material//2} for p in loc}
    # Resource regeneration transfers from a finite stock, not magic creation.
    civ={'stocks':stocks,'reserves':reserves,'regeneration':{'worksite':{'water':{'period':120,'amount':1}}},
         'inventories':{'a':{'food':1 if food<=3 else 2,'water':1 if water<=4 else 2,raw:1},
                        'b':{'food':3,'water':3,raw:3},'c':{'food':3,'water':2,raw:2}},
         'cash':dict(zip(ids,d['cash'])),'knowledge':{'b':{skill:800}},
         'recipes':{product:{'input':{raw:2},'output':{product:1},'requires':[skill]}},
         'experiments':{skill+'改良':{'input':{raw:1},'requires':[skill],'threshold':650}},
         'jobs':{'local_work':{'label':d['jobs'][0],'place':'hub','employer':'b','wage':d['wage'],'capacity':2},
                 'skilled_work':{'label':d['jobs'][1],'place':'worksite','employer':'c','wage':d['wage']+1,'capacity':1,'topic':skill}},
         'relations':{'a':{'b':{'trust':.45,'affinity':.40,'interactions':0}},'b':{'a':{'trust':.48,'affinity':.38,'interactions':0}}}}
    if d['group']:
        civ['groups']={'local_circle':{'type':d['group'],'place':'hub','founder':'b','members':{'b':'founder'},'vault':{},'rule':'founder_withdrawal','goal':d['goals'][1]}}
    if who!='a':
        # Existing player selector can choose b/c; do not rewrite their roles.
        if who not in ids:raise ValueError('player not in scenario')
    sc={'actors':actors,'resources':{},'world_state':world,'civilization':civ}
    # A local arrival observation, explicitly a system-assumption candidate.
    # No forced emotional response, completed actions, scripted future or hero privilege.
    place=world['positions'][who]
    visible=stocks[place]
    # No distant stock levels, other character thoughts, or author plot in a
    # private inbox (the author's preview can describe the wider premise).
    event={'actor':who,'time':0,'text':'开局可见处境：你位于'+world['places'][place]['label']+'。当前地点可见库存：'+
        '、'.join(str(k)+' '+str(n)+'单位' for k,n in visible.items())+'。各人物具有独立生活与选择。',
        'status':'proposed','origin':'system_assumption'}
    return {'scenario':sc,'opening':d['opening'],'pending':d['pending'],'event':event,'definition':d}
