"""Finite, receipt-specific V5 presentation checks, not semantic proof."""
import re
from decimal import Decimal,InvalidOperation

_BIND=re.compile(r'(?:正式收徒|收徒成功|收[^。！？；，\n]{0,8}为(?:亲传)?弟子|(?:已经|已|正式|当即)拜师|拜[^。！？；，\n]{0,10}为师|拜入[^。！？；，\n]{0,12}师门|(?:成为|成了|已是|已经是|正式成为|仍然是|仍是|重新成为)[^。！？；，\n]{0,14}(?:亲传弟子|门徒|师徒)|(?:师徒(?:关系|登记)|亲传(?:绑定|关系))(?:已经|已|正式|实际|真正|完成){0,4}(?:登记|确立|成立|生效|绑定)|(?:已自主接受|已经接受|接受了)[^。！？；，\n]{0,14}(?:收徒邀请|师徒邀请|师徒关系))')
_REJECT=re.compile(r'(?:拒绝|拒收)[^。！？；，\n]{0,14}(?:收徒邀请|师徒邀请|师徒关系|拜师)')
_CANCEL=re.compile(r'(?:取消|撤回)[^。！？；，\n]{0,24}(?:收徒邀请|师徒邀请)')
_END=re.compile(r'(?:师徒(?:关系|登记)|亲传(?:绑定|关系))[^。！？；，\n]{0,10}(?:失效|解除|终止|结束)|(?:解除|终止|结束)[^。！？；，\n]{0,12}(?:师徒关系|亲传绑定)')
_REWARD=re.compile(r'(?:收徒奖励|收徒[^。！？；，\n]{0,12}(?:获得|发放|领取|到账)|(?:获得|领取|发放)[^。！？；，\n]{0,14}(?:师徒奖励|收徒所得))')
_FEEDBACK=re.compile(r'(?:师徒修习反馈|修习反馈|培养反馈|亲传修习反馈|(?:反馈|返还)[^。！？；，\n]{0,12}(?:到账|增长|修为|培养))')
_AFFECT=re.compile(r'(?:自动效忠|绝对忠诚|无条件服从|当即效忠|承诺效忠|誓死效忠|死心塌地|已经忠于|认主了|自动认主|彻底臣服|好感(?:提升|增加|上涨|飙升)|因此(?:爱上|喜欢上|感激|彻底信任)|一见倾心)')
_RANK=re.compile(r'(?:成为|成了|晋升为|册封为|任命为|已是|正式成为)[^。！？；，\n]{0,12}(?:首席弟子|核心弟子|内门首席|真传首席|长老|宗主|掌门|圣子)')
_REALM=re.compile(r'(?:成功突破(?:到|至)?|突破(?:到|至)筑基|正式晋升|修为暴涨|境界提升|一举(?:突破|晋升))')
_GAIN=re.compile(r'(?:获得了?|领取了?|增加了?|取得了?|提升了?|奖励到账|到账了?|增长了?)[^。！？；\n]{0,22}(?:贡献点|灵石|功法|法宝|丹药|奖励|修为|境界|培养单位)')
_NEG=re.compile(r'(?:没有|没能|尚未|还未|未曾|并未|不是|不代表|不意味着|不等于|不能|不曾|未确认|未|不|没)[^。！？；，\n]{0,7}$')
_INTENT=re.compile(r'(?:打算|计划|准备|希望|想要|愿意|可以|能否|是否|可能|若要|如果|需要|将来)[^。！？；，\n]{0,8}$')
_PAST=re.compile(r'此前|先前|过去|从前|曾经|当时|上次|旧档|之前')
_NOW=re.compile(r'这(?:次|回|一轮|一刻)|今天|刚才|此刻|现在|如今')
_AUTOMATIC=re.compile(r'自动|立刻发放|当即奖励|无需领取|无限返还|默认到账|直接发放')
_N=r'(?:\d+|[零〇一二两三四五六七八九十百千万亿]+)'
_NUM=re.compile(_N)
_POSITIVE=re.compile(r'获得|取得|领取|增加|增长|结算|到账|提升')

def _clause(text,a,b):
    begin=max(text.rfind(x,0,a) for x in ('。','！','？','；','\n'))+1
    end=min([n for x in ('。','！','？','；','\n') if (n:=text.find(x,b))>=0]+[len(text)])
    return text[begin:end]

def _negative(text,pos):return bool(_NEG.search(text[max(0,pos-28):pos]) or _INTENT.search(text[max(0,pos-28):pos]))

def _infos(facts,kind,status,clause=''):
    phase='past' if _PAST.search(clause) and not _NOW.search(clause) else 'current'
    return [f['settlement'] for f in facts if f.get('phase')==phase and isinstance(f.get('settlement'),dict) and f['settlement'].get('kind')==kind and f['settlement'].get('status')==status]

def binding_supported(clause,facts,player_name=None):
    """An exact accepted participant receipt licenses only that relationship."""
    xs=_infos(facts,'disciple','accepted',clause)
    if not xs:return False
    for x in xs:
        peer=x.get('counterparty','对方')
        # The counterpart or explicit reciprocal/administrative wording
        # (with no invented named subject) is required for a binding claim.
        # Generic subject-free registration wording is allowed. A named
        # unrelated person's relationship is not licensed by that phrase.
        generic=bool(re.match(r'\s*(?:双方(?:的)?|两人(?:的)?|这段|这次|该)?(?:直接)?(?:师徒(?:关系|登记)|亲传绑定)',clause))
        if peer in clause or '对方' in clause or generic:
            actual_self=player_name or next((f.get('actor') for f in facts if (f.get('settlement') or {}).get('kind')=='disciple' and f.get('actor') not in (None,'我','你','对方')),None)
            selfpart='(?:我|你'+('|' + re.escape(actual_self) if actual_self else '')+')'
            if peer!='对方' and re.search(re.escape(peer)+r'(?:与|和|同)[^。！？；，\n]{1,12}(?:成为师徒|拜师|正式绑定|结为师徒|确立师徒关系)',clause) and not re.search(selfpart,clause):continue
            self_accept=bool(re.search(selfpart+r'(?:已|已经|自主|当场|正式|仍然){0,4}(?:接受|拜[^。！？；，\n]{0,10}为师|拜师|成为[^。！？；，\n]{0,10}弟子|成了[^。！？；，\n]{0,10}弟子)',clause))
            peer_is_master=bool(peer!='对方' and re.search(re.escape(peer)+r'(?:已|已经|自主|当场|正式){0,4}收'+selfpart+r'为(?:亲传)?弟子',clause))
            if peer_is_master and x.get('side')=='master':continue
            if self_accept and x.get('side')=='master':continue
            return True
    return False

def _amount(s):
    if s.isascii():
        try:return Decimal(s)
        except InvalidOperation:return None
    from .presentation import _cn_amount
    return _cn_amount(s)

def _claim_amounts(clause,label):
    n='('+_N+')';key=re.escape(label)
    # Exact before/after text is checked separately, not mistaken for a gain.
    matched=[(m[1],m[2]) for m in re.finditer(key+r'\s*[：:]\s*'+n+r'\s*→\s*'+n,clause)]
    matched += [(m[1],m[2]) for m in re.finditer(key+r'\s*从'+n+r'\s*(?:变为|变成|增加到|提升至)\s*'+n,clause)]
    before_after=[(_amount(a),_amount(b)) for a,b in matched]
    # Numeric amounts directly adjacent to a named asset/unit. Ignore the
    # left side of a typed before→after pair; the pair is authoritative.
    rest=re.sub(key+r'\s*[：:]\s*'+_N+r'\s*→\s*'+_N,'',clause)
    rest=re.sub(key+r'\s*从'+_N+r'\s*(?:变为|变成|增加到|提升至)\s*'+_N,'',rest)
    amounts=[_amount(m[1]) for m in re.finditer(n+r'\s*(?:份|枚|个|本|点|单位)?\s*'+key,rest)]
    amounts += [_amount(m[1]) for m in re.finditer(key+r'\s*(?:增加|增长|到账|提升|获得|取得|领取|[：:×])\s*'+n,rest)]
    return before_after,[a for a in amounts if a is not None]

def _correct_changes(clause,info):
    changes=info.get('changes') or [];recognized=False
    allowed_labels=[x['label'] for x in changes]
    for x in changes:
        pairs,amounts=_claim_amounts(clause,x['label']);recognized=recognized or bool(pairs or amounts)
        if any((a,b)!=(Decimal(x['before']),Decimal(x['after'])) for a,b in pairs):return False
        if any(a!=Decimal(x['delta']) for a in amounts):return False
    if info['kind']=='disciple_feedback':
        _,values=_claim_amounts(clause,info['unit']);recognized=recognized or bool(values)
        allowed_labels.append(info['unit'])
        if any(a!=Decimal(info['credited']) for a in values):return False
    # If a gain is explicitly quantified, it must use the real settled
    # asset/unit; a different currency or old total cannot slip through
    # merely because an unrelated number already exists in the packet.
    for m in re.finditer(_N+r'\s*(?:单位)?\s*(贡献点|灵石|铜钱|银两|金币|信用点|培养单位|元)',clause):
        if not any(label in clause[max(0,m.start()-5):min(len(clause),m.end()+16)] for label in allowed_labels):return False
    quantified=bool(re.search(r'(?:获得|取得|领取|增加|增长|提升)\s*(?:了|到|至)?\s*'+_N,clause))
    if quantified and not recognized:return False
    return bool(changes)

def unsupported_discipleship(text,facts,player_name=None):
    # The canonical projection itself is a trusted, already-validated
    # receipt. It cannot license adjoining unsupported assertions.
    exact=[str(f.get('text','')).strip() for f in facts if (f.get('settlement') or {}).get('kind') in ('disciple','disciple_reward','disciple_feedback','domain_training')]
    if text.strip() in exact:return False
    relevant=any((f.get('settlement') or {}).get('kind') in ('disciple','disciple_reward','disciple_feedback','domain_training') for f in facts) or any(x in text for x in ('收徒','师徒','亲传','拜师','培养反馈','修习反馈'))
    if not relevant:return False
    for m in _BIND.finditer(text):
        if _negative(text,m.start()):continue
        if not binding_supported(_clause(text,m.start(),m.end()),facts,player_name):return True
    for pattern,status in ((_REJECT,'rejected'),(_CANCEL,'cancelled'),(_END,'ended')):
        for m in pattern.finditer(text):
            if _negative(text,m.start()):continue
            clause=_clause(text,m.start(),m.end());valid=_infos(facts,'disciple',status,clause)
            if not valid:return True
            if status in ('rejected','cancelled'):
                selfpart='(?:我|你'+('|' + re.escape(player_name) if player_name else '')+')'
                own=bool(re.search(selfpart+r'(?:已经|已|自主|当场){0,3}(?:拒绝|取消|撤回)',clause))
                other=bool(re.search(r'对方(?:已经|已|自主|当场){0,3}(?:拒绝|取消|撤回)',clause))
                own_side='disciple' if status=='rejected' else 'master'
                if all((own and x['side']!=own_side) or (other and x['side']==own_side) for x in valid):return True
    for pattern,kind,status in ((_REWARD,'disciple_reward','rewarded'),(_FEEDBACK,'disciple_feedback','credited')):
        for m in pattern.finditer(text):
            if _negative(text,m.start()):continue
            clause=_clause(text,m.start(),m.end())
            # Mere invitation, accepted binding or potential future effect is
            # not a grant. A distinct actual receipt must be cited.
            if pattern is _FEEDBACK and any(x in clause for x in ('赠礼','礼物')) and _infos(facts,'gift_return','returned',clause):continue
            valid=_infos(facts,kind,status,clause)
            if _AUTOMATIC.search(clause) or not any(_correct_changes(clause,x) for x in valid):return True
    for m in _GAIN.finditer(text):
        if _negative(text,m.start()):continue
        clause=_clause(text,m.start(),m.end())
        current=[f for f in facts if f.get('phase')=='current']
        actual=[x for kind,status in (('disciple_reward','rewarded'),('disciple_feedback','credited')) for x in _infos(facts,kind,status,clause)]
        if any(_correct_changes(clause,x) for x in actual):continue
        own_training=_infos(facts,'domain_training','training_completed',clause)
        if any(x['growth']>=0 and all(v==Decimal(x['growth']) for v in _claim_amounts(clause,x['unit'])[1]) and x['unit'] in clause for x in own_training):continue
        if any(x in clause for x in ('赠礼','礼物')) and _infos(facts,'gift_return','returned',clause):continue
        # No unrelated existing gift/ordinary job transaction can be
        # reattributed to the disciple. A plain independently supported
        # receipt has its own original guard.
        if any(f.get('kind') in ('give','civ_work','civ_harvest','civ_buy','system_use','domain_receipt') and not f.get('settlement') and m.group() in str(f.get('text','')) for f in current):continue
        return True
    for m in _AFFECT.finditer(text):
        if _negative(text,m.start()):continue
        if not any(f.get('phase')=='current' and f.get('kind')=='relationship_change' and m.group() in str(f.get('text','')) for f in facts):return True
    for m in _RANK.finditer(text):
        if _negative(text,m.start()):continue
        if not any(f.get('phase')=='current' and f.get('kind') in ('progression','organization','org_role') and m.group() in str(f.get('text','')) for f in facts):return True
    for m in _REALM.finditer(text):
        if _negative(text,m.start()):continue
        if not any(f.get('phase')=='current' and f.get('kind')=='progression' and m.group() in str(f.get('text','')) for f in facts):return True
    return False
