"""Finite factual guard for a confirmed original organization mapping.

The actual administrative mapping grants no new faction, counted recruits,
assets, rank, obedience or reward. Only already permitted source facts and
explicit separate future events may license those claims.
"""
import re
from .disciple_guard import binding_supported

_N=r'(?:\d+|[零〇一二两三四五六七八九十百千万亿]+)'
_NEG=re.compile(r'(?:没有|没能|尚未|还未|未曾|并未|不是|不代表|不意味着|不等于|不能|不曾|未确认|未|不|没)[^。！？；，\n]{0,10}$')
_INTENT=re.compile(r'(?:打算|计划|准备|希望|想要|愿意|可以|能否|是否|可能|若要|如果|需要|将来)[^。！？；，\n]{0,8}$')
_HIST=re.compile(r'(?:原档|历史|旧档|旧记载|原有档案|档案).{0,18}(?:声明|记载|记录|统计|写着|人数|总数|曾有)|(?:原档|历史|旧档)声明')
_NOW=re.compile(r'目前|当前|如今|现在|今日|今天|本轮|此次|眼下|现有|刚刚')
_REGISTER_TIME=re.compile(r'登记时|原登记时|初次登记时|当时登记|确认名单时|迁移时')
_FORM=re.compile(r'(?:新成立|新创宗|新创立|今日成立|今天成立|刚刚成立|新建宗门|开山立宗|今日创建|今天创建|创立了(?:一座|一个|新的)?(?:宗门|组织|书院))')
_JOIN=re.compile(r'(?:新入宗|刚入宗|新招收|新增(?:了)?[^。！？；，\n]{0,12}(?:名|位|个)?(?:弟子|成员|门人)|(?:刚刚|今日|今天|此次)收徒|新收(?:了)?[^。！？；，\n]{0,12}(?:名|位|个)?(?:亲传)?弟子)')
_BIND=re.compile(r'(?:正式收徒|收徒成功|拜[^。！？；，\n]{0,10}为师|(?:成为|成了|已经是|已是|正式成为)[^。！？；，\n]{0,12}(?:亲传弟子|门徒)|(?:师徒关系|亲传绑定)(?:正式|已经|已|实际){0,4}(?:登记|成立|绑定|确立|生效))')
_AFFECT=re.compile(r'(?:承诺效忠|自动效忠|绝对忠诚|无条件服从|誓死效忠|认主了|自动认主|好感(?:提升|增加|飙升)|从此彻底信任|因而爱上)')
_REWARD=re.compile(r'(?:迁移奖励|登记奖励|历史奖励|原档奖励|奖励(?:已)?到账|(?:获得|领取|发放)(?:了)?[^。！？；，\n]{0,15}奖励)')
_TREASURY=re.compile(r'(?:原档)?(?:金库|库房|宗库|库藏|财库)[^。！？；，\n]{0,12}(?:为零|是零|余额为零|余额是零|空无一物|空空如也|一无所有|空了|为空|没有(?:任何)?(?:资产|物资|灵石)|(?:是|为|现有|共有|有|余额(?:是|为)?|转入|到账|入账)\s*'+_N+r'(?:单位|枚|两|块|点)?(?:灵石|银两|铜钱|金币|元|资产|物资)?)')
_COUNT_BEFORE=re.compile(r'('+_N+r')\s*(?:名|位|个|人)\s*(?:已登记|实名|具名|未具名|新的|新)?(?:亲传弟子|内门弟子|外门弟子|弟子|成员|门人|长老)')
_COUNT_AFTER=re.compile(r'(?:具名成员|运行名册人数|实际成员数|成员总数|成员人数|弟子总数|弟子人数|声明总人数|历史人数|总人数)\s*(?:共有|为|是|多达|达到|达|共计|共|已有|现有|有|：|:)?\s*('+_N+r')(?:人|位|名)?')
_COUNT_GENERIC=re.compile(r'(?:宗门|书院|组织|本宗|门派)[^。！？；，\n]{0,12}(?:现有|共有|目前有|现在有|已达|坐拥|拥有|有|共)\s*('+_N+r')\s*(?:名|位|个|人|弟子|成员)')

def _cnt(s):
    from .presentation import _cn_amount
    try:return int(s) if s.isascii() else int(_cn_amount(s))
    except (ValueError,TypeError):return None

def _clause(t,a,b):
    x=max(t.rfind(w,0,a) for w in ('。','！','？','；','\n'))+1
    y=min([k for w in ('。','！','？','；','\n') if (k:=t.find(w,b))>=0]+[len(t)])
    return t[x:y]

def _negative(t,i):return bool(_NEG.search(t[max(0,i-28):i]) or _INTENT.search(t[max(0,i-28):i]))

def _count_supported(clause,number,facts,token):
    infos=[(f,f['archive_org']) for f in facts if isinstance(f.get('archive_org'),dict)]
    positive_now=any(not _negative(clause,m.start()) for m in _NOW.finditer(clause))
    historical=bool(_HIST.search(clause)) and not positive_now
    if '未具名' in token or '未登记' in token:return False
    if historical:
        return any(x.get('declared_member_count')==number for _,x in infos)
    if '弟子' in token or '门人' in token or '长老' in token:
        # Confirmed roster includes a founder and ordinary members; it is
        # not a disciple count. A single real new accepted binding is a
        # different event, with a visible named participant.
        accepted=[f for f in facts if f.get('phase')=='current' and (f.get('settlement') or {}).get('kind')=='disciple' and f['settlement'].get('status')=='accepted']
        return number==len(accepted)==1 and any(x in clause for x in ('新收','接受','师徒','亲传')) and binding_supported(clause,facts)
    recorded=bool(_REGISTER_TIME.search(clause)) and not positive_now
    if recorded:
        return any(f.get('kind')=='civ_org_migration' and x.get('operational_member_count')==number for f,x in infos)
    current=[x for f,x in infos if f.get('phase')=='snapshot']
    if not current:current=[x for f,x in infos if f.get('kind')=='civ_org_migration' and f.get('phase')=='current']
    names={x.get('name') for x in current if isinstance(x.get('name'),str)}
    mentioned={name for name in names if name in clause}
    return any(x.get('operational_member_count')==number and (not mentioned or x.get('name') in mentioned) for x in current)

def unsupported_archive_org(text,facts,known_names=()):
    exact=[str(f.get('text','')).strip() for f in facts if isinstance(f.get('archive_org'),dict)]
    if text.strip() in exact:return False
    names={n for n in known_names if isinstance(n,str) and n}
    names.update(f['archive_org'].get('name') for f in facts if isinstance(f.get('archive_org'),dict) and isinstance(f['archive_org'].get('name'),str))
    if not names:return False
    def relevant(clause):
        return any(n in clause for n in names) or any(w in clause for w in ('宗门','组织','原档','迁移','登记','具名','金库','库房','本宗','成员','弟子','拜师','亲传','收徒','奖励','忠诚','效忠','好感','门人'))
    current=[f for f in facts if f.get('phase')=='current']
    for m in _FORM.finditer(text):
        if _negative(text,m.start()):continue
        clause=_clause(text,m.start(),m.end())
        if not relevant(clause):continue
        # Genuine new-group formation can be separately described only if
        # explicitly recorded; never reuse a historical mapping event.
        named_migration=any(n in clause for n in names)
        if named_migration or not any(f.get('kind')=='organization' and '实际成立' in str(f.get('text','')) for f in current):return True
    for m in _JOIN.finditer(text):
        if _negative(text,m.start()):continue
        clause=_clause(text,m.start(),m.end())
        if not relevant(clause):continue
        if not any(f.get('kind') in ('civ_join','org_join') or (f.get('membership') or {}).get('status')=='joined' or ((f.get('settlement') or {}).get('kind')=='disciple' and f['settlement'].get('status')=='accepted') for f in current):return True
    for m in _BIND.finditer(text):
        if _negative(text,m.start()):continue
        clause=_clause(text,m.start(),m.end())
        if relevant(clause) and not binding_supported(clause,facts):return True
    for m in _AFFECT.finditer(text):
        if _negative(text,m.start()):continue
        clause=_clause(text,m.start(),m.end())
        if relevant(clause) and not any(f.get('kind')=='relationship_change' and m.group() in str(f.get('text','')) for f in current):return True
    for m in _REWARD.finditer(text):
        if _negative(text,m.start()):continue
        clause=_clause(text,m.start(),m.end())
        if not relevant(clause):continue
        if any(x in clause for x in ('迁移奖励','历史奖励','原档奖励','登记奖励')):return True
        if not any((f.get('settlement') or {}).get('status') in ('rewarded','credited','returned') or f.get('kind') in ('system_claim','domain_receipt') for f in current):return True
    for m in _TREASURY.finditer(text):
        # '金库没有任何资产' is itself an unsupported definitive zero,
        # not a negated claim. Only an external preceding denial licenses it.
        if _negative(text,m.start()):continue
        if relevant(_clause(text,m.start(),m.end())):return True
    for pattern in (_COUNT_BEFORE,_COUNT_AFTER,_COUNT_GENERIC):
        for m in pattern.finditer(text):
            if _negative(text,m.start()):continue
            clause=_clause(text,m.start(),m.end())
            if not relevant(clause):continue
            number=_cnt(m[1])
            if number is None or not _count_supported(clause,number,facts,m.group()):return True
    return False
