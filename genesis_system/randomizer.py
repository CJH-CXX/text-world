"""Editable, offline configuration suggestions. No world, model or save is created."""
from copy import deepcopy
from random import Random
import secrets,re
from .adapter import catalogue, need, txt

CHARACTER_FIELDS=('name','gender','age','appearance','personality','background','identity','talents','abilities','extra')
CONFIG_FIELDS=('family','subgenre','title','entry','difficulty','tags','system','book_memory','rebirth_at')
FIELDS=CHARACTER_FIELDS+CONFIG_FIELDS+('source',)
# Short, human-readable candidates are initial descriptions, not numerical game skills.
ROLES={
 '东方仙侠':('宗门杂役','药圃学徒','坊市散修','外门弟子','小宗门执事'),
 '传统玄幻':('行商学徒','边城居民','王庭书记','工坊学徒','山地向导'),
 '玄幻脑洞':('驿站伙计','新到村民','学徒','旅人','杂货铺伙计'),
 '都市日常':('大学生','实习生','社区店员','设计助理','个体商户'),
 '都市脑洞':('大学生','初入职场者','小企业职员','社区经营者'),
 '都市高武':('训练馆学员','场馆助理','普通市民','后勤人员'),
 '科幻':('维修学徒','研发助理','交通站值班员','社区技工','港区工人'),
 '末世':('营地学员','幸存者','仓库管理员','后勤修理工','物资登记员'),
 '历史古代':('书院学生','乡村读书人','典籍抄写员','集市商贩','驿站伙计'),
 '历史脑洞':('工坊学徒','码头职员','工匠','小商户','史料抄写员'),
 '西方奇幻':('魔法学院学徒','工坊学徒','镇民','旅店伙计','行商'),
 '悬疑灵异':('社区居民','书店职员','档案助理','夜班值班员','见习调查员'),
 '游戏竞技':('竞技新人','赛训学员','赛事后勤','装备整理员','游戏玩家'),
 '现代言情':('大学生','职场新人','店员','设计师助理','普通市民'),
 '古代言情':('乡村读书人','客栈伙计','学徒','世家新人','集市商贩'),
 '无限流':('新来旅客','联络站新人','普通行商','补给站学徒','休息区居民'),
 '自定义':('新来者','居民','学徒','手艺人','旅人')
}
SUB_ROLES={
 '宗门收徒':('小宗门创立者','宗门执事','外门弟子','坊市散修'),
 '家族修仙':('家族子弟','药园学徒','家族账房','外来散修'),
 '长生流':('药圃学徒','散修','乡村医师'),
 '校园恋爱':('大学生','高中生'),'青春校园':('大学生','高中生'),
 '魔法学院':('魔法学院学徒','学院助教'),'御兽':('灵兽照料学徒','山地向导'),
 '星际文明':('港区技工','维修学徒','货运文员','研发助理'),
 '领主经营':('领地管理学徒','管事','集市商贩'),'穿越帝王':('宫廷书记','新晋君主','普通百姓'),
 '朝堂权谋':('文书抄写员','年轻官员','书院学生'),'科举':('乡村读书人','书院学生'),
 '电竞人生':('赛训学员','竞技新人','赛事后勤')
}
TITLES={
 '东方仙侠':('山门旧事','青山初见','薄雾入城','一隅修途'),
 '传统玄幻':('边城曙光','旧国来客','旷野之外'),
 '玄幻脑洞':('驿站新客','灯下问路','从今日起'),
 '都市日常':('寻常街巷','新来的那天','城市晨光'),
 '都市脑洞':('重到旧城','第二份日历','新页'),
 '都市高武':('体训新生','临街训练馆','觉醒之前'),
 '科幻':('雨港来客','边站黎明','近未来日常','下一座港口'),
 '末世':('营地清晨','余灯未灭','雨后补给站'),
 '历史古代':('古道书声','城南初雨','县城日记'),
 '历史脑洞':('河港新章','旧城新工坊','陌生年代'),
 '西方奇幻':('林间学园','长街来客','远岸小镇'),
 '悬疑灵异':('夜巷书店','旧街灯影','未解来信'),
 '游戏竞技':('赛场清晨','训练馆新声','新手的一局'),
 '现代言情':('相逢尚早','微风过校园','午后旧巷'),
 '古代言情':('长街新雨','客栈来客','檐下春声'),
 '无限流':('临界休息区','下一扇门','旅人登记处'),
 '自定义':('初到此地','未写完的日历','世界从此刻开始')
}
INTERESTS={
 '东方仙侠':('成长','慢热','苟道','种田','冒险'),'传统玄幻':('成长','群像','冒险','经营','争霸'),
 '玄幻脑洞':('轻松','成长','冒险','日常'),'都市日常':('日常','经营','恋爱','慢热','成长'),
 '都市脑洞':('成长','经营','慢热','权谋','日常'),'都市高武':('成长','冒险','日常','群像'),
 '科幻':('冒险','经营','群像','成长','日常'),'末世':('经营','冒险','群像','种田','黑暗'),
 '历史古代':('权谋','经营','群像','成长','种田'),'历史脑洞':('经营','权谋','群像','成长','争霸'),
 '西方奇幻':('冒险','经营','成长','群像'),'悬疑灵异':('冒险','慢热','群像','黑暗'),
 '游戏竞技':('成长','轻松','冒险','日常','群像'),'现代言情':('恋爱','慢热','日常','成长'),
 '古代言情':('权谋','恋爱','慢热','日常'),'无限流':('冒险','成长','群像','经营'),
 '自定义':('成长','日常','群像','慢热','冒险')
}
SURNAMES=('林','沈','陆','江','顾','许','周','苏','叶','谢','陈','程','宁','唐','温','方','秦','宋','赵','夏','梁','徐')
MALE=('景川','知远','明轩','长宁','清和','予安','文舟','承宇','言之','牧原','星河')
FEMALE=('清妍','知微','语棠','若溪','晚宁','念初','书言','予晴','雨禾','云舒','清澄')
NEUTRAL=('青禾','云舟','安然','清时','亦宁','长川','秋生','知秋','朝雨','月白','清源')
APPEARANCE=('眉目舒展，眼神认真','眼尾略垂，面容清秀','眉眼清晰，笑时显出浅浅酒窝','肤色偏暖，神情平静','眼睛明亮，习惯直视对方','轮廓干净，仪容朴素')
PERSONALITY=('谨慎慢热，待人有礼但保有距离','直率务实，遇到问题会先动手核实','性情温和，遇到争议时坚持自己的判断','外表沉静，内心好奇，不轻易向人许诺','细心敏锐，重视信用和独立选择','乐于学习，偶尔会犹豫但不盲从')
TALENT=('观察细节敏锐','记忆路线和工具编号较快','动手稳当，愿意反复练习','善于倾听和整理信息','遇事能保持耐心','计算和记录较细致')
COMPAT={'男':MALE,'女':FEMALE}

def _bounds(role):
    if any(x in role for x in ('幼儿','孩童','幼童')):return 5,12
    if '高中' in role:return 15,18
    if '大学' in role:return 17,26
    if any(x in role for x in ('宗主','创立者','掌门','君主','官员','执事','管理','经营','技工','工匠','设计师','医师','管事')):return 23,62
    if any(x in role for x in ('学徒','学员','学生','新人','实习','子弟','书院')):return 13,26
    if any(x in role for x in ('老人','长者','退休')):return 60,90
    return 18,65

def _role(family,sub,age,rng):
    from .genre_templates import get_variant
    variant=get_variant(family,sub)
    options=(variant['roles'][0],) if variant else SUB_ROLES.get(sub,ROLES.get(family,ROLES['自定义']))
    if type(age)is int:
        viable=[r for r in options if _bounds(r)[0]<=age<=_bounds(r)[1]]
        if viable:return rng.choice(viable)
        if age<13:return '当地孩童'
        if age<18:return '见习学员'
        if age>=60:return '当地长者'
    return rng.choice(options)

def _ability(family,role):
    if any(x in role for x in ('孩童','学生','学员','学徒','新人','实习')):
        return '掌握所学领域的基础知识，能在允许范围内完成简单事务；仍需实际练习与经验。'
    text={
      '东方仙侠':'熟悉日常杂务、辨识常见药材或基础技艺；灵力与功法须由世界规则验证。',
      '科幻':'能整理工具、观察常见设备和完成分配的基础事务；专业检修与特殊技术需满足实际条件。',
      '末世':'会清点补给、整理住处与辨认常见生活物资；不存在无条件生存能力。',
      '西方奇幻':'熟悉所在学园或工坊的基础知识；法术和魔力效果仍由世界规则决定。',
      '都市高武':'知道常见训练方法，具备与当前身份相称的日常技能；觉醒或进化尚须实际规则。',
      '游戏竞技':'了解日常训练与装备整理；级别和职业能力须通过实际游戏规则获得。'
    }
    return text.get(family,'能完成与当前身份相称的普通生活或工作事务；专业能力须经真实事件验证。')

def _source(family,sub,profile,rng,catalog):
    family_spec=catalog['families'][family]
    variant=family_spec.get('variants',{}).get(sub)
    places=variant['places'] if variant else family_spec['places']
    first=places[0];others='、'.join(places[1:]);name=profile.get('name','玩家角色');role=profile.get('identity','新来者')
    if variant:return f'这是原创{sub}世界，{variant["opening"]}{name}目前身份是{role}。可以实际到达{others}；人物保有各自选择，不预定胜负、情感或任务结果。'
    atmos=rng.choice(('清晨的街道刚有了人声','细雨初歇，附近的道路仍有些潮湿','傍晚将至，忙碌的人们各自安排接下来的事情','一天的工作刚开始，周围已有居民在处理自己的事务'))
    concern=rng.choice(('资源与生活成本','工作和物资分配','人与人之间的边界','有限的工作机会和个人选择'))
    return (f'这是一个以{sub}为题材的世界。{atmos}。开局从{first}附近开始，{others or "周围其他地区"}也有自己的居民与日常活动。'
            f'{name}目前的身份是{role}，正在面对与自己生活有关的普通事务。'
            f'当地居民各自有生活来源、兴趣、人情关系和未完成的目标，{concern}是目前可能影响日常生活的现实条件。'
            '开局不指定必然发生的相遇、信任、情感或胜负；人物是否来往、建立合作或者改变计划，由之后的实际经历决定。')

def randomize(config=None,fields=None,*,source='',seed=None,overwrite=False):
    """Return {config,source,changed,warnings,seed}; never mutates the input or creates a save.
    Single-field button passes overwrite=True. All-defaults mode fills only blank fields;
    all+overwrite rerolls profile/options but retains the selected genre unless explicitly requested.
    """
    need(type(overwrite)is bool,'overwrite 必须布尔')
    given={} if config is None else deepcopy(config)
    need(isinstance(given,dict) and isinstance(given.get('character',{}),dict),'随机设定配置无效')
    need(isinstance(given.get('tags',[]),list),'标签必须为多选列表')
    need(isinstance(source,str) and len(source)<=12000,'初始设定须为不超12000字文本')
    need(seed is None or (type(seed)is int and 0<=seed<2**53),'随机种子无效')
    seed=secrets.randbits(52) if seed is None else seed;rng=Random(seed);c=catalogue()
    if fields is None:fields=['all']
    need(isinstance(fields,(list,tuple)) and len(fields)>0 and all(isinstance(x,str) for x in fields),'随机字段必须为列表')
    need(set(fields)<=set(FIELDS)|{'all'},'未知随机字段')
    targets=set(fields)
    if 'all'in targets:
        targets.update(set(CHARACTER_FIELDS+CONFIG_FIELDS+('source',))-{'family','subgenre','book_memory','rebirth_at'})
        if not given.get('family'):targets.add('family')
    char=given.setdefault('character',{})
    prior=given.pop('randomized_values',{})
    need(isinstance(prior,dict),'随机来源格式无效')
    def present(v):return v is not None and v!='' and v!=[]
    provenance={k:deepcopy(v) for k,v in prior.items() if
                (k.startswith('character.') and given['character'].get(k[10:])==v) or
                (k in CONFIG_FIELDS and given.get(k)==v)}
    changed=[];warnings=[]
    def put(key,val):
        if key in CHARACTER_FIELDS:
            char[key]=val;provenance['character.'+key]=deepcopy(val)
        else:
            given[key]=val;provenance[key]=deepcopy(val)
        if key not in changed:changed.append(key)
    def wanted(key,current):
        return key in targets and (overwrite or not present(current))
    old_family=given.get('family')
    if wanted('family',old_family):
        put('family',rng.choice(tuple(c['families'])))
    family=given.get('family') or '自定义'
    need(family in c['families'],'未知题材')
    if not given.get('family'):put('family',family)
    subs=c['families'][family]['subgenres']
    old_sub=given.get('subgenre')
    if wanted('subgenre',old_sub) or not old_sub or ('family'in changed and old_sub not in subs):
        put('subgenre',rng.choice(subs))
    need(given['subgenre'] in subs,'所选子题材不属于当前分类')
    sub=given['subgenre']
    if wanted('gender',char.get('gender')):put('gender',rng.choice(('男','女')))
    age=char.get('age')
    if age is not None and age!='':need(type(age)is int and 0<=age<=2000,'年龄须为0–2000整数')
    if wanted('identity',char.get('identity')):
        put('identity',_role(family,sub,age if not wanted('age',age) else None,rng))
    role=char.get('identity') or c['families'][family]['roles'][0]
    if wanted('age',age):
        lo,hi=_bounds(role);put('age',rng.randint(lo,hi))
    age=char.get('age')
    if type(age)is int and char.get('identity') and not _bounds(role)[0]<=age<=_bounds(role)[1]:
        warnings.append('已填写的年龄和身份与常见候选范围不同；均保留，需在创世确认时自行核查。')
    if wanted('name',char.get('name')):
        put('name',rng.choice(SURNAMES)+rng.choice(COMPAT.get(char.get('gender'),NEUTRAL)))
    if wanted('appearance',char.get('appearance')):put('appearance',rng.choice(APPEARANCE))
    if wanted('personality',char.get('personality')):put('personality',rng.choice(PERSONALITY))
    if wanted('talents',char.get('talents')):put('talents',rng.choice(TALENT))
    if wanted('abilities',char.get('abilities')):put('abilities',_ability(family,role))
    if wanted('background',char.get('background')):
        if role=='当地孩童' or (type(age)is int and age<13):
            background='在当地生活和学习，对附近道路及日常事物有一定了解；照料与选择符合当前年龄。'
        else:
            background=rng.choice((
             f'在当地成长，当前以{role}的身份生活；熟悉附近的日常环境，希望逐步形成自己的生活方向。',
             f'前段时间进入目前的生活环境，正在适应{role}的日常事务。已有的个人经历使其重视独立选择，但具体关系尚未预设。',
             f'早年受到普通家庭与社区经历的影响，现为{role}。目前有自己的生计与生活目标，需要通过实际经历逐步发展。'))
        put('background',background)
    if wanted('extra',char.get('extra')):put('extra','个人命运、成长、关系与未来选择均保持开放。')
    if wanted('title',given.get('title')):put('title',rng.choice(TITLES.get(family,TITLES['自定义'])))
    if wanted('entry',given.get('entry')):
        put('entry',rng.choice(c['entry']))
    entry=given.get('entry')
    if entry=='穿书' and (wanted('book_memory',given.get('book_memory')) or (('entry'in targets or 'all'in fields) and not present(given.get('book_memory')))):
        clue=source.strip()[:120].rstrip('。；，')
        memory=('只记得原著开篇涉及以下处境：'+clue+'。其余细节模糊，不能确信本世界会按原著发展。' if clue
             else f'只记得原著开篇涉及{sub}背景下的当地日常。人物的真实动机和后来的事情并不清楚。')
        put('book_memory',memory)
    elif entry!='穿书' and 'book_memory'in fields:warnings.append('书中记忆只在“穿书”模式生效；其他方式的原输入保持不动。')
    if entry=='重生' and (wanted('rebirth_at',given.get('rebirth_at')) or (('entry'in targets or 'all'in fields) and not present(given.get('rebirth_at')))):
        match=re.search(r'((?:19|20|21|22)[0-9]{2}年(?:初冬|春|夏|秋|冬)?(?:[0-9]{1,2}月(?:[0-9]{1,2}日)?)?)',source)
        anchor=match.group(1) if match else ('2072年初秋' if family=='科幻' else '初元三年仲春' if family in ('东方仙侠','传统玄幻','玄幻脑洞','历史古代','历史脑洞','古代言情','西方奇幻') else '2027年初春')
        put('rebirth_at',anchor)
    elif entry!='重生' and 'rebirth_at'in fields:warnings.append('重生时间只在“重生”模式生效；其他方式的原输入保持不动。')
    if wanted('difficulty',given.get('difficulty')):put('difficulty',rng.choice(c['difficulty']))
    if wanted('system',given.get('system')):
        # False is a real user value. Never turn it on merely by filling blanks.
        put('system',True if '系统' in given.get('tags',[]) and not present(given.get('system')) else bool(rng.choice((False,False,True))))
    if wanted('tags',given.get('tags')):
        options=list(INTERESTS.get(family,INTERESTS['自定义']))
        chosen=rng.sample(options,min(len(options),rng.randint(2,4)))
        if given.get('system') is True:chosen.append('系统')
        put('tags',chosen)
    tags=given.get('tags',[])
    need(isinstance(tags,list) and len(tags)<=30 and all(isinstance(x,str) and x.strip() for x in tags),'标签必须为多选列表')
    # When system is rerolled alone, preserve manually chosen tags; warn if conflicts need user edit.
    if given.get('system') is False and '系统' in tags:
        if 'tags' in changed:put('tags',[t for t in tags if t!='系统'])
        else:warnings.append('系统已关闭，但标签仍包含“系统”；请手动取消该标签或开启系统。')
    if wanted('source',source):
        source=_source(family,sub,char,rng,c);changed.append('source')
    given['randomized_values']=provenance
    return {'config':given,'source':source,'changed':changed,'warnings':warnings,'seed':seed}

def provenance_for(config,key,value):
    table=config.get('randomized_values',{})
    return 'system_assumption' if key in table and table[key]==value else 'user'
