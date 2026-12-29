"""Bounded, non-executing presentation normalization and paragraph-level checks.
Unrestricted creative prose is NOT mechanically proven true. The caller must
label it editorial and retain the actual world facts separately.
"""
import json,re,socket
from decimal import Decimal,InvalidOperation
from urllib.error import HTTPError,URLError
from copy import deepcopy
from .disciple_guard import unsupported_discipleship,binding_supported
from .archive_org_guard import unsupported_archive_org

MAX_RAW=40000
ID=re.compile(r'(?:[EBISRP][0-9]+(?:\.[0-9]+){0,3})\Z')
Q=re.compile(r'\{\{Q:([A-Z][A-Za-z0-9.]+)\}\}')
QUOTED=re.compile(r'「([^「」]*)」|“([^“”]*)”|『([^『』]*)』|(?<![A-Za-z0-9])"([^"\n]*)"')
NUM=re.compile(r'(?<![A-Za-z0-9])\d+(?:\.\d+)?')
REASONING_TAG=re.compile(r'</?(?:think|analysis|reasoning)\b[^>]*>',re.I)
LEADING_REASONING=re.compile(r'^\s*<(think|analysis|reasoning)>.*?</\1>\s*',re.I|re.S)
FENCED=re.compile(r'^\s*```(?:json|markdown|md|text)?\s*\n?(.*?)\n?\s*```\s*$' ,re.S|re.I)
# New, unrecorded sensory and decisive state claims are treated as high-risk.
# Not a style ban: these phrases may be used with a cited actual source.
RISKY=('淅沥','雨滴','雨声','雨幕','下起雨','下起雪','雪花','阳光','夕阳','月光','风吹','微笑','笑了','皱眉','皱起眉','红了脸','脸颊发红','点点头','摇了摇头','叹了口气','握住','拍了拍','转身离开','递给','掏出','抽出','心跳加快','扑进','拥抱','泪水','眼泪','嘴角')
TRANSITIONS=[
 (r'(?:正式(?:拜入|加入)|拜.{0,6}为师|(?:已|正式|从此)成为.{0,12}弟子|正式收徒)',{'civ_join','org_join','org_create','organization'}),
 (r'(?:成功突破|晋升至|晋升为|突破到|修为(?:暴涨|大进))',{'progression','domain_receipt'}),
 (r'(?:领取了|获得了|换得了|奖励到账|兑换成功|拿到了|入账了)(?:[^。！？；，\n]{0,20})(?:灵石|贡献点|功法|法宝|经验|丹药|奖励|货币)',{'civ_harvest','civ_buy','civ_produce','civ_work','give','goal','system_claim','system_purchase','resource_transfer','domain_receipt','domain_gift_response'}),
 (r'(?:结为道侣|正式成婚|正式订婚|正式确立恋爱关系|突然爱上|忽然爱上|立刻爱上|从此再无戒备|无条件服从|全都归顺)',{'relationship_change','organization','goal'}),
]
NPC_PRIVATE=re.compile(r'(?:他|她|对方|那人)(?:[^。！？；，\n]{0,7})(?:心想|暗自想到|心中决定|心里想着|内心其实|默默决定)')
NEGATION=re.compile(r'(?:没有|没能|尚未|还未|未曾|并未|不是|不代表|不意味着|不能|不曾|不等于|不打算|还没|拒绝|未确认|不必|不要|不可能|未必|并非|并不是|无需|无须|未|不)[^。！？；，\n]{0,8}$')
def _unsupported_transition(text,cited_facts,cited):
    kinds={f.get('kind') for f in cited_facts if f.get('phase')=='current' and not any(x in str(f.get('text','')) for x in ('没有成功','尝试了但','未结算','没有达到','未达到','未通过','没有通过','测试失败','验证失败','未完成'))}
    for pattern,allowed in TRANSITIONS:
        for m in re.finditer(pattern,text):
            if NEGATION.search(text[max(0,m.start()-18):m.start()]):continue
            roster_supported=('正式加入' in m.group() and 'civ_member_change' in kinds and not _unsupported_membership(text,cited_facts))
            disciple_supported=any(x in m.group() for x in ('拜','收徒','弟子','师徒')) and binding_supported(_clause(text,m.start(),m.end()),cited_facts)
            if not roster_supported and not disciple_supported and not kinds&allowed and m.group() not in cited:return True
    for m in NPC_PRIVATE.finditer(text):
        if m.group() not in cited:return True
    return False
# On a migrated save, the source archive may contain old resource
# awards, breakthroughs or promotions. Exact history is not a current
# receipt. This is a conservative pattern guard, not general entailment.
_PORTABLE_RESULT=re.compile(r'(?:(?:成功(?:突破|晋升)|修为(?:暴涨|大进)|正式晋升|突破到|晋升至)|(?:获得(?:了)?|领取(?:了)?|增加(?:了)?|提升(?:了|至|到)?|新增|拿到(?:了)?|扣除(?:了)?|消耗(?:了)?|花费(?:了)?|支出(?:了)?|兑换成功|账上多了)[^。！？；，\n]{0,24}(?:贡献点|修为|境界|灵石|功法|法宝|丹药|奖励|资源)|(?:贡献点|修为|境界|灵石|功法|法宝|丹药|奖励|资源)[^。！？；，\n]{0,18}(?:到账|已到账|增加了|新增了|提升了|提升至|扣除了|减少了|暴涨|突破了|翻倍))')
_PAST_CUES=re.compile(r'此前|过去|从前|曾经|曾|当时|旧档|原档|旧章|第[0-9一二三四五六七八九十百]+章|之前|原先')
_NOW_CUES=re.compile(r'这(?:次|回|一轮|一刻)|今日|今天|刚才|此刻|现在|眼下|如今')
_INTENT_CUES=re.compile(r'(?:打算|计划|准备|希望|想要|想|能够|能否|是否|可能|可以|若要|如果|需要)[^。！？；，\n]{0,8}$')
_RECEIPT_KINDS={'domain_receipt','practice_result','progression','civ_harvest','civ_buy','civ_produce','civ_work','give','system_claim','system_purchase','resource_transfer','goal','domain_gift_response'}
_DOMAIN_LINE=re.compile(r'([^：:；\n「」]+)[：:]\s*(-?\d+(?:\.\d+)?)\s*→\s*(-?\d+(?:\.\d+)?)')
_CN_NUM=re.compile(r'[零〇一二两三四五六七八九十百千万亿]+')
_DIGIT={'零':0,'〇':0,'一':1,'二':2,'两':2,'三':3,'四':4,'五':5,'六':6,'七':7,'八':8,'九':9}
def _cn_amount(t):
    if t=='一':return Decimal(1)
    if all(x in _DIGIT for x in t):return Decimal(''.join(str(_DIGIT[x]) for x in t))
    total=section=num=0
    for x in t:
        if x in _DIGIT:num=_DIGIT[x]
        elif x in '十百千':
            unit={'十':10,'百':100,'千':1000}[x];section+=(num or 1)*unit;num=0
        elif x=='万':total+=(section+num or 1)*10000;section=num=0
        elif x=='亿':total=(total+section+num or 1)*100000000;section=num=0
        else:return None
    return Decimal(total+section+num)
def _domain_changes(facts):
    rows=[]
    for f in facts:
        if f.get('phase')!='current' or f.get('kind')!='domain_receipt':continue
        for m in _DOMAIN_LINE.finditer(str(f.get('text',''))):
            try:
                before,after=Decimal(m[2]),Decimal(m[3])
                rows.append((m[1].strip(),before,after,after-before))
            except InvalidOperation:continue
    return rows
def _amounts(value):
    nums=[Decimal(x) for x in NUM.findall(value)]
    nums.extend(v for x in _CN_NUM.findall(value) if (v:=_cn_amount(x)) is not None)
    return nums
def _unsupported_portable_result(text,facts):
    changes=_domain_changes(facts)
    for m in _PORTABLE_RESULT.finditer(text):
        prefix=text[max(0,m.start()-24):m.start()]
        if NEGATION.search(prefix) or _INTENT_CUES.search(prefix):continue
        # Require an explicit, currently committed source. An old amount,
        # a setting label, or a snapshot may not become a new gain.
        valid=[f for f in facts if f.get('phase')=='current' and f.get('kind') in _RECEIPT_KINDS and (f.get('kind')!='domain_gift_response' or (f.get('settlement') or {}).get('status')=='accepted') and not any(t in str(f.get('text','')) for t in ('未完成','没有达到','未达到','未确认','没有成功','验证失败','没有通过'))]
        match=m.group()
        field=next((x for x in ('贡献点','修为','境界','灵石','功法','法宝','丹药','奖励','资源') if x in match),'')
        if not field and any(x in match for x in ('突破','晋升')):field='境界'
        candidates=[x for x in changes if field and (field in x[0] or field=='境界' and '修为' in x[0])]
        sentence=re.split(r'[。！？；\n]',text[:m.start()])[-1]
        # Permit exact past expressions only with a real past cue and no
        # contradictory present cue. This remains a pattern-level check.
        if _PAST_CUES.search(sentence) and not _NOW_CUES.search(sentence):
            if any(f.get('phase')=='past' and match in str(f.get('text','')) for f in facts):continue
        if candidates:
            # A typed receipt has an observed before/after, so "earned N"
            # must refer to its actual delta rather than the previous balance
            # or current total. Chinese numerals cannot bypass this check.
            tail=re.split(r'[。！？；，\n]',text[m.end():],maxsplit=1)[0][:18]
            claim=match+tail
            loss=any(x in claim for x in ('扣除','消耗','花费','支出','减少'))
            nums=_amounts(claim)
            if any((delta<0 if loss else delta>0) and (not nums or all(v==abs(delta) for v in nums)) for _,before,after,delta in candidates):continue
            return True
        # Unrelated domain receipts, experiments and prior balances do not
        # establish a realm gain or a contribution transaction.
        non_domain=[f for f in valid if f.get('kind')!='domain_receipt']
        if field in ('境界','修为'):
            if any(f.get('kind')=='progression' and (field in str(f.get('text','')) or match in str(f.get('text',''))) for f in non_domain):continue
        elif field and any(field in str(f.get('text','')) for f in non_domain):continue
        return True
    return False

# Spawn arrival is an independently observed presence, never proof of
# organization membership, affection, loyalty, or a cultivation gain.
_SPAWN_JOIN=re.compile(r'(?:正式(?:加入|拜入|入门)|加入了[^。！？；，\n]{1,36}|成为.{0,12}(?:弟子|门徒|成员)|(?:已经是|已是|当即成了|成了|纳为|列为).{0,12}(?:弟子|门徒|成员)|拜.{0,9}为师|正式收徒|自动(?:加入|入宗|拜师))')
_SPAWN_LOYAL=re.compile(r'(?:自动效忠|当即效忠|效忠于|承诺效忠|誓死效忠|认主|臣服于|彻底臣服|死心塌地|无条件服从|绝对忠诚|全心追随|已经忠于)')
_SPAWN_EMOTION=re.compile(r'(?:有了好感|产生了好感|好感(?:飙升|提升|增加)|喜欢上|爱上|一见倾心|彻底信任|毫无保留地信任)')
_SPAWN_GROWTH=re.compile(r'(?:成功突破|晋升至|晋升为|突破到|修为(?:暴涨|大进)|境界提升)')
def _spawn_claim(text,facts,visible_labels):
    if re.search(r'spawn_[a-f0-9]{20}',text):return True
    names={x for x in visible_labels if isinstance(x,str) and x}
    related=any(n in text for n in names) or any(f.get('kind')=='actor_spawn' or f.get('actor') in names for f in facts) or any(x in text for x in ('新人','来客','召来的人','被召来的','未识之人'))
    if not related:return False
    checks=((_SPAWN_JOIN,{'civ_join','org_join'}),
            (_SPAWN_LOYAL,{'relationship_change'}),
            (_SPAWN_EMOTION,{'relationship_change'}),
            (_SPAWN_GROWTH,{'progression'}))
    mentioned={n for n in names if n in text}
    for pattern,allowed in checks:
        for m in pattern.finditer(text):
            prefix=text[max(0,m.start()-24):m.start()]
            if NEGATION.search(prefix) or _INTENT_CUES.search(prefix):continue
            # A verified denial is not a decisive commitment. Preserve the
            # actual receipt's exact absence-of-membership/loyalty statement.
            if any(m.group() in str(f.get('text','')) and '尚未因此加入任何组织或承诺效忠' in str(f.get('text','')) and '尚未因此加入任何组织或承诺效忠' in text for f in facts):continue
            eligible=[f for f in facts if f.get('phase')=='current' and f.get('kind') in allowed and f.get('actor') in names and (not mentioned or f.get('actor') in mentioned)]
            # Prefer literal recorded assertions. A mere contact count,
            # promised action or private/other-person receipt is not enough.
            if pattern is _SPAWN_JOIN:
                if any(x in m.group() for x in ('拜师','拜','弟子','收徒','师徒')) and binding_supported(_clause(text,m.start(),m.end()),facts):continue
                # Exact membership target matters. Joining one group does
                # not imply a different group, rank, apprenticeship or oath.
                if any(m.group() in str(f.get('text','')) for f in eligible):continue
                groups=[]
                for f in eligible:
                    g=re.search(r'(?:加入了|正式加入|拜入了)([^。！？；，\n]{1,36})',str(f.get('text','')))
                    if g:groups.append(g[1])
                if '加入' in m.group() and not any(x in m.group() for x in ('弟子','门徒','拜师')) and any(g in text for g in groups):continue
                return True
            if any(m.group() in str(f.get('text','')) for f in eligible):continue
            return True
    return False

# The same ledger records four distinct gift states; an actual independent
# acceptance is not a return reward or a relationship event.
_GIFT_PAST=re.compile(r'此前|先前|过去|曾经|曾|当时|旧档|上次|上一回|原先')
_GIFT_DELIVER=re.compile(r'(?:已经收下|已收下|收下了?|实际取得|实际转交|完成交付|交付完成|赠送成功|赠给了|送出了|已经送出|已经交给|已自主接受赠礼|接受了(?:赠礼|礼物)|收到了?[^。！？；，\n]{0,18}(?:赠礼|礼物)|获得了?[^。！？；，\n]{0,18}(?:赠礼|礼物))')
_GIFT_REJECT=re.compile(r'(?:已自主拒绝|已经拒绝|拒绝了|明确拒收|已拒收)')
_GIFT_RESTORE=re.compile(r'(?:已取消待回应赠礼|已取消赠礼|取消了待回应赠礼|撤回了赠礼|已撤回赠礼|物品恢复|库存已恢复|锁定库存恢复|已解绑|取回了锁定物品|退回了原物|返还了原物)')
_GIFT_RETURN=re.compile(r'(?:返还到账|触发返还|系统返还|返还奖励|获得了?返还|额外奖励|奖励到账|奖励已发放|已发放奖励|倍率返还|倍返还|返还了?|返利)')
_GIFT_AFFECT=re.compile(r'(?:好感(?:提升|增加|上涨|变高)|产生了好感|有了好感|心生感激|心中感激|因此感激|因此信任|从此信任|终于心动|暗生情愫|因此心头一暖|欣喜若狂|倾心于|自动认主|认主了|承诺效忠|正式入宗|成为.{0,10}亲传弟子|已是.{0,10}亲传弟子|拜.{0,8}为师)')
_AUTOMATIC_CONFIG=re.compile(r'(?:自动(?:完成|触发|领取|发放|返还|突破|升级|召来|召唤|获得)|已自动|配置完成即(?:获得|领取|触发|赠送))')
_GIFT_AMOUNT=r'(?:\d+|[零〇一二两三四五六七八九十百千万亿]+)'

def _clause(text,pos,end):
    a=max([text.rfind(x,0,pos) for x in ('。','！','？','；','\n')])+1
    e=[text.find(x,end) for x in ('。','！','？','；','\n')]
    b=min([x for x in e if x>=0]+[len(text)])
    return text[a:b]

def _gift_amounts_near_label(text,label):
    if not label:return []
    q=re.escape(label);n='('+_GIFT_AMOUNT+')'
    matches=[m[1] for m in re.finditer(q+r'\s*(?:[×xX＊*]\s*)?'+n,text)]
    matches += [m[1] for m in re.finditer(n+r'\s*(?:份|件|本|枚|个|把|套|张|瓶|颗|袋|单位)\s*(?:的)?'+q,text)]
    out=[]
    for x in matches:
        try:
            a=Decimal(x) if x.isascii() else _cn_amount(x)
            if a is not None:out.append(a)
        except InvalidOperation:pass
    return out

def _settlement_claim(text,facts,player_name=None):
    current=[f for f in facts if f.get('phase')=='current']
    cs=[f for f in current if (f.get('settlement') or {}).get('kind')=='configuration']
    if cs and all((f.get('settlement') or {}).get('kind')=='configuration' for f in current):
        # Administrative notices are immutable language-level status, not
        # plot beats. Pure configuration normally never calls an editor.
        normalized=lambda t:re.sub(r'\s+','',t).rstrip('。；')
        allowed={normalized(str(f.get('text',''))) for f in cs}
        if len(cs)>1:allowed.add(normalized(''.join(str(f.get('text','')) for f in cs)))
        if normalized(text) not in allowed:return True
    infos=[(f,f.get('settlement')) for f in facts if isinstance(f.get('settlement'),dict) and f['settlement'].get('kind') in ('gift','gift_return','configuration')]
    trigger=bool(infos) or any(w in text for w in ('赠礼','礼物','返还','返利','规则配置','领域规则','锁定库存'))
    if not trigger:return False
    if cs and _AUTOMATIC_CONFIG.search(text):return True
    if re.search(r'规则(?:已|已经|自动)触发|配置完成即(?:获得|领取|触发|赠送)',text):
        if cs or not any(f.get('kind')=='domain_receipt' for f in current):return True

    tests=((_GIFT_DELIVER,{'accepted'}),
           (_GIFT_REJECT,{'rejected'}),
           (_GIFT_RESTORE,{'cancelled','rejected'}),
           (_GIFT_RETURN,{'returned'}))
    for pattern,statuses in tests:
        for m in pattern.finditer(text):
            prefix=text[max(0,m.start()-24):m.start()]
            if NEGATION.search(prefix) or _INTENT_CUES.search(prefix):continue
            words=_clause(text,m.start(),m.end())
            if any(x in words for x in ('收徒','师徒','亲传','修习反馈')) and not any(x in words for x in ('赠礼','礼物','锁定物品','锁定库存','赠送','收下')) and any((f.get('settlement') or {}).get('kind') in ('disciple','disciple_reward','disciple_feedback') for f in facts):
                continue  # separately validated typed V5 claim, never a gift
            if pattern is _GIFT_DELIVER and '邀请' in words and m.group().startswith('收') and not any(t in words for t in ('收下','实际取得','实际转交','已自主接受')):continue
            if pattern is _GIFT_RETURN and any(t in words for t in ('原物','原库存','锁定物品','锁定库存')) and not any(t in words for t in ('奖励','系统返还','返利','倍返还')):
                expected={'cancelled','rejected'}
            else:expected=statuses
            past=bool(_GIFT_PAST.search(words) and not _NOW_CUES.search(words))
            valid=[(f,i) for f,i in infos if i.get('status') in expected and f.get('phase')==('past' if past else 'current')]
            # Existing native accepted give is legitimate, but an invitation
            # or configuration never substitutes for it.
            if not valid:
                if pattern is _GIFT_DELIVER and not past and any(f.get('kind')=='give' and '没有成功' not in f.get('text','') for f in current):continue
                return True
            if pattern is _GIFT_RETURN and any(w in words for w in ('自动返还','倍返还','倍率返还','返利倍数')):return True
            # The receiver decides. A sender cannot write that they
            # personally accepted their own proposed gift.
            who='(?:我|你'+('|' + re.escape(player_name) if player_name else '')+')'
            self_accept=bool(re.search(who+r'(?:已|已经|自主|当场){0,3}(?:接受|收下|取得|拿到)',words))
            other_accept=bool(re.search(r'(?:对方|收礼者|收件人)(?:已|已经|自主|当场){0,3}(?:接受|收下|取得)',words))
            if pattern is _GIFT_DELIVER and not past:
                valid=[(f,i) for f,i in valid if not ((self_accept and i.get('side')=='sender') or (other_accept and i.get('side')=='recipient'))]
                if not valid:return True
            self_reject=bool(re.search(who+r'(?:已|已经|自主|当场){0,3}(?:拒绝|拒收)',words))
            other_reject=bool(re.search(r'(?:对方|收礼者|收件人)(?:已|已经|自主|当场){0,3}(?:拒绝|拒收)',words))
            if pattern is _GIFT_REJECT and not past:
                valid=[(f,i) for f,i in valid if not ((self_reject and i.get('side')=='sender') or (other_reject and i.get('side')=='recipient'))]
                if not valid:return True
            own_cancel=bool(re.search(who+r'(?:已|已经|当场){0,2}(?:取消|撤回|取回)',words))
            if pattern is _GIFT_RESTORE and own_cancel and not past and all(i.get('side')=='recipient' for _,i in valid):return True

            for_success=[]
            for f,i in valid:
                label=i.get('label');quantity=i.get('quantity')
                if label and type(quantity)is int:
                    amounts=_gift_amounts_near_label(words,label)
                    if amounts and any(a!=Decimal(quantity) for a in amounts):continue
                    # Exact item label or a general reference to the
                    # actually recorded gift, never arbitrary new goods.
                    if pattern is _GIFT_DELIVER and label not in words and not any(x in words for x in ('赠礼','礼物','锁定物品','这件物品','这些东西')):continue
                if i.get('status')=='returned':
                    changes=_domain_changes([f])
                    for l,_b,_a,d in changes:
                        if d>0 and any(x!=d for x in _gift_amounts_near_label(words,l)):break
                    else:
                        for_success.append(i);continue
                    continue
                for_success.append(i)
            if not for_success:return True
    for m in _GIFT_AFFECT.finditer(text):
        prefix=text[max(0,m.start()-24):m.start()]
        if NEGATION.search(prefix) or _INTENT_CUES.search(prefix):continue
        if any(x in m.group() for x in ('亲传弟子','为师','拜师')) and binding_supported(_clause(text,m.start(),m.end()),facts,player_name):continue
        if not any(f.get('kind') in ('relationship_change','civ_join','org_join') and m.group() in str(f.get('text','')) for f in current):return True
    return False

# A roster delta visible to a member proves no personal relationship or
# promotion. Do not use this narrow evidence to grant apprenticeship or
# change the group, actor, or direction. This is a finite claim guard, not
# general proof of all possible Chinese prose.
_MEMBER_RANK=re.compile(r'(?:正式收徒|拜[^。！？；，\n]{0,10}为师|(?:成为|成了|已是|已成为)[^。！？；，\n]{0,12}(?:亲传弟子|门徒|首席弟子|长老)|纳为[^。！？；，\n]{0,8}弟子|认主|承诺效忠|无条件服从|因而(?:爱上|喜欢上)|好感(?:提升|增加))')
_MEMBER_JOIN=re.compile(r'(?:正式加入|实际加入|已加入|加入了|正式退出|实际退出|已退出|退出了)')
def _unsupported_membership(text,facts):
    cur=[f for f in facts if f.get('phase')=='current']
    members=[f.get('membership') for f in cur if isinstance(f.get('membership'),dict)]
    if not members:return False
    for m in _MEMBER_RANK.finditer(text):
        if NEGATION.search(text[max(0,m.start()-20):m.start()]) or _INTENT_CUES.search(text[max(0,m.start()-20):m.start()]):continue
        if any(x in m.group() for x in ('弟子','为师','收徒','门徒')) and binding_supported(_clause(text,m.start(),m.end()),facts):continue
        if not any(f.get('kind') in ('relationship_change','org_join') and m.group() in str(f.get('text','')) for f in cur):return True
    for m in _MEMBER_JOIN.finditer(text):
        if NEGATION.search(text[max(0,m.start()-20):m.start()]) or _INTENT_CUES.search(text[max(0,m.start()-20):m.start()]):continue
        status='joined' if '加入' in m.group() else 'left'
        phrase=_clause(text,m.start(),m.end())
        # A true new member of another group is not licensed by this one.
        if not any(v.get('status')==status and v.get('member','') in phrase and (v.get('group','') in phrase or any(x in phrase for x in ('该组织','这个组织','该宗门','此宗门'))) for v in members):return True
    return False

class PresentationError(ValueError):pass

def safe_error(exc):
    """No raw exception strings, model body, credentials or header details leave here."""
    if isinstance(exc,HTTPError):
        return {400:'provider_bad_request',401:'provider_auth',402:'provider_balance',403:'provider_forbidden',404:'provider_model_missing',429:'provider_rate_limit'}.get(exc.code,'provider_unavailable' if 500<=exc.code<=599 else 'provider_http')
    if isinstance(exc,(TimeoutError,socket.timeout)):return 'provider_timeout'
    if isinstance(exc,URLError):
        return 'provider_timeout' if isinstance(exc.reason,(TimeoutError,socket.timeout)) else 'provider_network'
    kind=type(exc).__name__
    if kind=='BudgetError':return 'provider_budget'
    if kind in ('ResponseUsageError','StreamFailure'):
        reason=getattr(exc,'reason_code',None)
        if reason=='provider_http' and type(getattr(exc,'http_status',None))==int:
            code=exc.http_status
            return {400:'provider_bad_request',401:'provider_auth',402:'provider_balance',403:'provider_forbidden',404:'provider_model_missing',429:'provider_rate_limit'}.get(code,'provider_unavailable' if 500<=code<=599 else 'provider_http')
        return reason if reason in ('provider_empty','provider_truncated','provider_filtered','provider_format','provider_invalid_finish','provider_cancelled','provider_stream_interrupted','provider_stream_incomplete','provider_stream_format','provider_stream_mismatch','provider_timeout','provider_network','provider_stream_cancelled','provider_stream_disconnect','provider_stream_error','provider_callback_failed','provider_http') else 'provider_format_or_empty'
    if isinstance(exc,(json.JSONDecodeError,UnicodeDecodeError)):return 'provider_format'
    if isinstance(exc,OSError):return 'provider_network'
    return 'provider_failure'

def _ids(x):
    if isinstance(x,str):x=re.split(r'[,，、;；\s]+',x.strip())
    if not isinstance(x,list) or any(not isinstance(i,str) or not ID.fullmatch(i.strip()) for i in x):return None
    return list(dict.fromkeys(i.strip() for i in x))

def _plain_refs(text):
    refs=[]
    # Only citation-shaped brackets stripped; other prose punctuation preserved.
    def take(m):
        ids=_ids(m.group(1))
        if ids is None or not ids:return m.group(0)
        refs.extend(ids);return ''
    text=re.sub(r'[〔\[]\s*((?:[EBISRP]\d+(?:\.\d+){0,3})(?:\s*[,，、;；]\s*[EBISRP]\d+(?:\.\d+){0,3})*)\s*[〕\]]',take,text)
    return text.strip(),list(dict.fromkeys(refs))

# A terminal citation followed by a newline is an explicit paragraph
# boundary. Many providers omit the extra Markdown blank line. The same
# boundary routine serves completed streaming prefixes and final parsing.
_PLAIN_CITATION_END=re.compile(r'[〔\[]\s*[EBISRP]\d+(?:\.\d+){0,3}(?:[ \t]*[,，、;；][ \t]*[EBISRP]\d+(?:\.\d+){0,3})*[ \t]*[〕\]][ \t]*$')
_PLAIN_NEWLINE=re.compile(r'\r?\n')
def plain_completed_chunks(text):
    """Return (completed chunks, unclosed tail). Never guess at partial prose.

    A blank line or a terminal explicit reference plus newline completes a
    paragraph. Arbitrary '\n' inside a paragraph is kept. The caller must
    still validate every reference and claim before showing or storing it.
    """
    chunks=[];start=0
    for m in _PLAIN_NEWLINE.finditer(text):
        raw=text[start:m.start()]
        # A blank line after any nonempty content is the usual Markdown
        # boundary; an explicitly cited single line needs no second newline.
        tail=raw.rsplit('\n',1)[-1].rstrip('\r')
        if _PLAIN_CITATION_END.search(tail) or (not tail.strip() and raw.strip()):
            if raw.strip():chunks.append(raw.strip())
            start=m.end()
        elif not raw.strip():
            start=m.end()
    return chunks,text[start:]

def _plain(text,truncated):
    items=[]
    done,tail=plain_completed_chunks(text.lstrip())
    blocks=done+([tail.strip()] if tail.strip() else [])
    if truncated and tail.strip():
        partial,_=_plain_refs(tail)
        if not re.search(r'[。！？」』）]$',partial):blocks.pop()
    for p in blocks:
        p=p.strip()
        if not p or re.fullmatch(r'(?:#{1,6}\s*)?(?:正文|小说正文|文本|改写|小说片段|开篇)(?:[：:]?)',p):continue
        para,refs=_plain_refs(p)
        if para:items.append({'refs':refs,'text':para,'refs_inferred':not bool(refs)})
    return items

def _recover_json_prefix(text,field='paragraphs'):
    """Only complete objects in an explicitly labelled paragraphs array."""
    m=re.search(r'[" ]'+re.escape(field)+r'"\s*:\s*\[',text)
    if not m:return []
    i=m.end();parsed=[];dec=json.JSONDecoder()
    while i<len(text) and len(parsed)<40:
        while i<len(text) and text[i] in ' \r\n\t,':i+=1
        if i>=len(text) or text[i]==']':break
        if text[i]!='{':break
        try:obj,end=dec.raw_decode(text,i)
        except (ValueError,RecursionError):break
        if not isinstance(obj,dict):break
        parsed.append(obj);i=end
    return parsed

def normalize_response(raw):
    """Return canonical paragraph candidates + transport flags.
    Never reveal content from reasoning/debug fields or malformed JSON tail.
    """
    flags={'truncated':False,'format':'json','invalid_rows':0}
    def normalize(x,depth=0):
        if depth>5:raise PresentationError('draft_shape')
        if isinstance(x,dict):
            if 'choices' in x and 'paragraphs' not in x:
                try:
                    choice=x['choices'][0];return normalize({'content':choice['message']['content'],'finish_reason':choice.get('finish_reason','stop')},depth+1)
                except (IndexError,KeyError,TypeError):raise PresentationError('provider_empty') from None
            if 'content' in x and ('finish_reason' in x or set(x)<= {'content','metadata'}):
                finish=x.get('finish_reason','stop')
                if finish not in ('stop','length',None):raise PresentationError('provider_filtered')
                if finish=='length':flags['truncated']=True
                return normalize(x['content'],depth+1)
            if isinstance(x.get('paragraphs'),list):return x['paragraphs']
            if isinstance(x.get('paragraphs'),str):return normalize(x['paragraphs'],depth+1)
            if isinstance(x.get('text'),str):
                return [x] if 'refs' in x else _plain(x['text'],flags['truncated'])
            for k in ('result','output','data','response','chapter','draft'):
                if k in x and isinstance(x[k],(dict,list,str)):return normalize(x[k],depth+1)
            raise PresentationError('draft_shape')
        if isinstance(x,list):return x
        if not isinstance(x,str) or not x.strip():raise PresentationError('provider_empty')
        if len(x)>MAX_RAW:raise PresentationError('provider_format')
        x=x.strip().lstrip('\ufeff')
        while re.match(r'^\s*<(?:think|analysis|reasoning)>',x,re.I):
            m=LEADING_REASONING.match(x)
            if m is None:raise PresentationError('provider_format')
            x=x[m.end():].strip()
        if not x:raise PresentationError('provider_empty')
        fenced=FENCED.fullmatch(x)
        if fenced:x=fenced.group(1).strip();flags['format']='markdown_json'
        elif x.startswith('```'):
            x=re.sub(r'^```(?:json|markdown|md|text)?\s*','',x,count=1,flags=re.I)
            x=re.sub(r'\s*```$','',x,count=1);flags['format']='markdown'
        if re.match(r'^\[[EBISRP]\d+(?:\.\d+)*\]',x):
            flags['format']='plaintext';return _plain(x,flags['truncated'])
        if x.startswith(('{','[','"')) or ('"paragraphs"' in x and '{' in x[:100]):
            # Allow a harmless heading before a JSON object; no trailing content accepted.
            if not x.startswith(('{','[','"')):x=x[x.index('{'):]
            try:return normalize(json.loads(x),depth+1)
            except (json.JSONDecodeError,RecursionError):
                partial=_recover_json_prefix(x)
                if partial:flags['truncated']=True;flags['format']='json_prefix';return partial
                raise PresentationError('provider_truncated' if flags['truncated'] else 'provider_format') from None
        flags['format']='plaintext';return _plain(x,flags['truncated'])
    rows=normalize(raw)
    out=[]
    for item in rows[:40]:
        if isinstance(item,str):
            out.extend(_plain(item,False));continue
        if not isinstance(item,dict):flags['invalid_rows']+=1;continue
        t=item.get('text',item.get('paragraph',item.get('content')))
        refs=item.get('refs',item.get('references',item.get('sources',[])))
        if not isinstance(t,str) or not t.strip():flags['invalid_rows']+=1;continue
        ids=_ids(refs)
        if ids is None:flags['invalid_rows']+=1;continue
        t,inline=_plain_refs(t);ids=list(dict.fromkeys(ids+inline))
        if t:out.append({'refs':ids,'text':t,'refs_inferred':not bool(ids)})
    if not out:raise PresentationError('draft_shape')
    return out,flags

def _trigrams(t):
    segments=re.findall(r'[\u3400-\u9fff]{3,}',t)
    return {seg[i:i+3] for seg in segments for i in range(len(seg)-2)}

def infer_refs(text,source):
    """Heuristic source links only, NOT proof of semantics. Never links to unknown state."""
    grams=_trigrams(text);scores=[]
    for f in source:
        quote=f.get('quote');q=quote if isinstance(quote,str) else ''
        fact=str(f.get('text',''))
        if q and q in text:scores.append((100,f['id']));continue
        overlap=len(grams&_trigrams(fact))
        if overlap>=2:scores.append((overlap,f['id']))
        elif len(fact)>=4 and fact.rstrip('。') in text:scores.append((5,f['id']))
    return [i for _,i in sorted(scores,key=lambda p:(-p[0],p[1]))[:6]]

def _replace_exact_quotes(text,known,refs):
    def substitute(m):
        q=next(x for x in m.groups() if x is not None)
        matches=[i for i,f in known.items() if f.get('quote')==q]
        # Verbatim commonplace lines like 好。 may appear repeatedly in one
        # world. A uniquely explicit matching event ref disambiguates them.
        # Without that exact evidence, ambiguity remains a hard rejection.
        explicit=[i for i in matches if i in refs]
        if len(explicit)==1:i=explicit[0]
        elif len(matches)==1:i=matches[0]
        else:raise PresentationError('unrecorded_direct_speech')
        if i not in refs:refs.append(i)
        return '{{Q:'+i+'}}'
    return QUOTED.sub(substitute,text)

def _echoes_unconfirmed_notes(bare,cited,notes):
    for note in notes:
        pieces=re.findall(r'[\u3400-\u9fff]{12,}|[A-Za-z0-9_-]{10,}',note)
        for part in pieces:
            if part.isascii():
                if part in bare and part not in cited:return True
            else:
                if any(part[i:i+12] in bare and part[i:i+12] not in cited for i in range(len(part)-11)):return True
    return False

def screen_paragraphs(rows,source,current,flags,target,protected_notes=(),*,player_name=None,psychology=None,portable_context=False,spawn_context=False,spawned_labels=(),settlement_context=False,disciple_context=False,archive_org_labels=()):
    """Drop only invalid paragraphs; identify omissions for factual patching."""
    known={f['id']:f for f in source};cur={f['id']:i for i,f in enumerate(current)}
    player_names=['我','你']+([re.escape(player_name)] if isinstance(player_name,str) and player_name else [])
    player_prefix='(?:'+'|'.join(dict.fromkeys(player_names))+')'
    player_stance=re.compile(player_prefix+r'(?:自己|心里|已经|终于|从此|突然|当即|毫不犹豫地|不由得|默默|暗自){0,3}(爱上|喜欢上|彻底原谅|原谅了|认定.{0,8}(?:道侣|恋人)|决定.{0,5}(?:表白|答应婚事|结为道侣)|发誓.{0,8}(?:永远|一生)|下定决心.{0,8}(?:爱|娶|嫁))')
    player_inner=re.compile(player_prefix+r'(?:自己|不由得|暗自|默默|忽然){0,2}(?:心想|心里想着|心中想道|内心其实|心里其实|暗自想到|心中决定)')
    npc_names={f.get('actor') for f in source if isinstance(f.get('actor'),str) and f.get('actor') not in ('我','你',player_name)}
    npc_named=re.compile('(?:'+'|'.join(re.escape(n) for n in sorted(npc_names,key=len,reverse=True))+r')(?:暗自|默默|忽然){0,2}(?:心想|心里想着|心中决定|内心其实)') if npc_names else None
    npc_prefix='(?:他|她|对方|那人'+('|'+'|'.join(re.escape(n) for n in sorted(npc_names,key=len,reverse=True)) if npc_names else '')+')'
    npc_asset=re.compile(npc_prefix+r'[^。！？；，\n]{0,9}(?:账上|账户|资产|财产|存款|余额|积蓄|全部身家|现金|手头还有|拥有|持有)[^。！？；，\n]{0,10}(?:\d|[零一二两三四五六七八九十百千万亿]+)(?:[^。！？；，\n]{0,5})(?:灵石|元|银两|铜钱|金币|信用点|货币|交易券|游戏币|积分|钱)')
    used_quote=set();used_current=set();accepted=[];bad=[];last=-1;texts=set();total=0
    for ix,p in enumerate(rows):
        try:
            refs=list(p['refs']);t=p['text'].strip()
            if not t or len(t)>3200 or len(refs)>24 or any(i not in known for i in refs):raise PresentationError('source_ref')
            # Recover explicit exact quotes even if markup omitted their reference.
            t=_replace_exact_quotes(t,known,refs)
            qs=Q.findall(t)
            for q in qs:
                if q not in known or 'quote' not in known[q]:raise PresentationError('quote_ref')
                if q not in refs:refs.append(q)
            if not refs:refs=infer_refs(t,source)
            if not refs:raise PresentationError('unlinked_prose')
            bare=Q.sub('',t)
            if REASONING_TAG.search(bare):raise PresentationError('reasoning_not_prose')
            if re.search(r'[「」『』“”"{}\x00-\x08\x0e-\x1f]',bare):raise PresentationError('new_direct_quote_or_control')
            if re.search(r'(?:说道|答道|问道|应道|回答|说|问)[：:](?!\s*\{\{Q:)',t):raise PresentationError('unrecorded_direct_speech')
            if len(qs)!=len(set(qs)) or any(q in used_quote for q in qs):raise PresentationError('duplicate_quote')
            cited=' '.join(str(known[i].get('text',''))+' '+str(known[i].get('quote','')) for i in refs)
            allowed_nums=set(NUM.findall(cited))
            if portable_context:
                # A real typed domain amount delta is arithmetic on the
                # verified receipt, not a model's inferred gain.
                for _,_before,_after,delta in _domain_changes([known[i] for i in refs]):
                    number=format(abs(delta),'f')
                    if '.' in number:number=number.rstrip('0').rstrip('.')
                    allowed_nums.add(number)

            if any(n not in allowed_nums for n in NUM.findall(bare)):raise PresentationError('unknown_numeric')
            if any(term in bare and term not in cited for term in RISKY):raise PresentationError('unsupported_observation')
            cited_facts=[known[i] for i in refs]
            from .style_quality import mechanical_prose_reason,repair_scene_recaps
            # Only remove optional standalone recaps, after numeric/observation
            # checks. All consequential claims still face the guards below.
            t=repair_scene_recaps(t,cited_facts,current,player_name)
            if not t:raise PresentationError('scene_recap_only')
            bare=Q.sub('',t)
            if problem:=mechanical_prose_reason(bare,cited_facts):raise PresentationError(problem)
            if unsupported_archive_org(bare,cited_facts,archive_org_labels):raise PresentationError('unsettled_historical_org_claim')
            if disciple_context and unsupported_discipleship(bare,cited_facts,player_name):raise PresentationError('unsettled_discipleship_claim')
            if _unsupported_membership(bare,cited_facts):raise PresentationError('unsettled_membership_claim')
            if _unsupported_transition(bare,cited_facts,cited):raise PresentationError('unsupported_transition')
            if portable_context and _unsupported_portable_result(bare,cited_facts):raise PresentationError('portable_unsettled_result')
            if spawn_context and _spawn_claim(bare,cited_facts,spawned_labels):raise PresentationError('spawn_unsettled_decision')
            if settlement_context and _settlement_claim(bare,cited_facts,player_name):raise PresentationError('unsettled_domain_gift_or_configuration')
            for match in player_stance.finditer(bare):
                if NEGATION.search(bare[max(0,match.start()-18):match.start()]):continue
                # A narration editor cannot invent a player stance. Explicit
                # current own belief may be rendered only if psychology allows
                # and the actual stance phrase exists there. Original spoken
                # commitments are inserted unchanged through quote placeholders.
                if psychology=='关闭' or not any(f.get('kind')=='private_belief' and f.get('actor')==player_name and match.group(1) in str(f.get('text','')) for f in cited_facts):raise PresentationError('unsupported_player_stance')
            if player_inner.search(bare):
                if psychology=='关闭':raise PresentationError('psychology_disabled')
                # A psychology preference permits only a recorded own belief,
                # never grants the model the player's emotional decisions.
                if not any(f.get('kind')=='private_belief' and f.get('phase')=='current'
                        and f.get('actor') in ('我','你',player_name)
                        for f in cited_facts):raise PresentationError('unsupported_player_inner')
            if npc_named and any(m.group() not in cited for m in npc_named.finditer(bare)):raise PresentationError('unsupported_npc_inner')
            # An actor's private wealth is not a relation/status fact. Exact
            # received quotes remain unchanged; cannot take the viewer's own
            # balance or a public price and re-attribute it to another actor.
            if any(m.group() not in cited for m in npc_asset.finditer(bare)):raise PresentationError('unverified_npc_assets')
            if _echoes_unconfirmed_notes(bare,cited,protected_notes):raise PresentationError('author_note_not_evidence')
            pos=sorted({cur[i] for i in refs if i in cur})
            if pos and pos[0]<last:raise PresentationError('source_order')
            rendered=Q.sub(lambda m:'「'+known[m[1]]['quote']+'」',t)
            if rendered in texts:raise PresentationError('duplicate_paragraph')
            count=len(re.findall(r'[\u3400-\u9fff]',rendered))
            if total+count>target[1]+max(300,target[1]//3):raise PresentationError('length_over_budget')
            if pos:last=max(last,pos[-1])
            refs=list(dict.fromkeys(refs));used_current.update(i for i in refs if i in cur);used_quote.update(qs)
            total+=count;texts.add(rendered)
            accepted.append({'refs':refs,'text':rendered,'review_text':t,'quotes':qs,'provenance':'linked_editorial','original_index':ix,'refs_inferred':bool(p['refs_inferred'])})
        except PresentationError as exc:bad.append({'paragraph':ix,'reason':str(exc)})
    return accepted,bad,used_current,used_quote

def parse_review(reply,paragraphs):
    """Keep individually approved reviewer rows even from complete prefix."""
    def unpack(x,depth=0):
        if depth>4:return {}
        if isinstance(x,str):
            f=FENCED.fullmatch(x)
            if f:x=f.group(1)
            try:return unpack(json.loads(x),depth+1)
            except (ValueError,TypeError,RecursionError):return {'checks':_recover_json_prefix(x,'checks')}
        if not isinstance(x,dict):return {}
        if isinstance(x.get('checks'),list):return x
        if 'choices' in x:
            try:return unpack(x['choices'][0]['message']['content'],depth+1)
            except (KeyError,IndexError,TypeError):return {}
        for p in ('content','result','output','data','response'):
            if p in x:return unpack(x[p],depth+1)
        return {}
    reply=unpack(reply)
    if not isinstance(reply.get('checks'),list):return [],list(range(len(paragraphs)))
    checks={};duplicates=set()
    for row in reply['checks']:
        if not isinstance(row,dict) or type(row.get('index'))!=int:continue
        i=row['index']
        if i in checks:duplicates.add(i)
        checks[i]=row
    good=[];bad=[]
    for i,p in enumerate(paragraphs):
        r=checks.get(i)
        if i not in duplicates and isinstance(r,dict) and set(r.get('refs',[]) if isinstance(r.get('refs'),list) and all(isinstance(x,str) for x in r['refs']) else [])==set(p['refs']) and r.get('pass') is True and r.get('issues')==[]:good.append(p)
        else:bad.append(i)
    return good,bad
