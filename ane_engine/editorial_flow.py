"""Original local editorial routing, informed by publicly licensed writing methods.

The renderer receives already projected facts. This module is neither a model
nor a world planner: it emits only reference IDs and writing priorities. Its
diagnostics are editorial suggestions, never authorship or semantic proofs.
"""
import re
from collections import Counter
from statistics import pstdev,median

_TRANSITION={'opening','wait','rest','wake','eat','arrival','move','routine_summary','civ_work','civ_harvest','civ_consume'}
_CHANGE={'civ_join','civ_leave','civ_dissolve','organization','civ_rule_propose','civ_rule_vote','resource_shock','innovation_result','system_use','domain_receipt','practice_result','actor_spawn','domain_gift_response','civ_member_change','domain_disciple_response','domain_training'}
_EXCHANGE={'say'}
_PROCESS={'civ_experiment','goal','civ_produce','civ_buy','civ_sell','civ_trade','civ_borrow','give','civ_form','civ_vote','domain_gift','domain_rule_configured','domain_disciple'}
_OPEN_CONTEXT={'location','scene','time','own_identity','profile','visible_people','visible_routes','organization'}
_REF=re.compile(r'^[A-Z][A-Za-z0-9.]{0,80}$')

def _valid(f):
    return isinstance(f,dict) and isinstance(f.get('id'),str) and bool(_REF.fullmatch(f['id']))

def _role(f):
    k=f.get('kind')
    if k in _EXCHANGE:return '对话'
    if k in _CHANGE:return '已结算结果'
    if k in _PROCESS:return '行为与限制'
    if k in _TRANSITION:return '过渡'
    if k in ('observation','known_history_quote'):return '消息'
    return '已知事件'

def scene_brief(facts,*,opening=False):
    """A bounded editorial lens, not an inferred causal graph.

    Equal-category adjacent IDs can be put into one readable passage. All
    facts remain in the caller's original list. In particular, stating a
    desire, reporting an offer, and actually accepting are not interchangeable.
    """
    source=[f for f in facts if _valid(f)]
    current=[f for f in source if f.get('phase')=='current' and f.get('kind')!='opening']
    groups=[]
    for f in current:
        kind=_role(f);rid=f['id']
        if groups and groups[-1]['role']==kind and len(groups[-1]['refs'])<12:
            groups[-1]['refs'].append(rid)
        else:groups.append({'role':kind,'refs':[rid]})
    # A short plan never discards reliable citations; omitted groups remain in
    # facts. Prioritize beginnings/endings instead of a long secondary prompt.
    selected=groups if len(groups)<=8 else groups[:4]+groups[-4:]
    anchors=[f['id'] for f in source if f.get('phase')=='snapshot' and f.get('kind') in _OPEN_CONTEXT][:8]
    historic=[f['id'] for f in source if f.get('phase')=='past'][-6:]
    speech=[f['id'] for f in current if isinstance(f.get('quote'),str) and f['quote']][:20]
    results=[f['id'] for f in current if f.get('kind') in _CHANGE][:12]
    if opening:
        focus='从本人已确认的处境进入：选最能说明今天问题的可知地点、身份或组织事实；只把真实过去作为过去。没有已发生的对白/抉择就不编造第一场冲突。'
    elif results:focus='让已结算结果与此前真实处境相照应。写清尝试、实际代价与结果；勿把并列事实自动连成因果。'
    elif speech:focus='围绕原话真正提出的问题和各人已经给出的回答组织场景；不用把每句话再解释一次。没有真实决策或动作就不要替人物补。'
    elif any(x['role']=='行为与限制' for x in groups):focus='以实际已发生的操作、资源限制和结果组织经过。失败也是结果；不靠补写新困难来制造精彩。'
    else:focus='让已知日常简洁经过；压缩相同已结算事实，保持可读的时间地点交代；安静不等于缺失危机。'
    return {'schema':'tw.ane.editorial_brief/1','focus':focus,'context_refs':anchors,'past_refs':historic,
            'ordered_groups':selected,'omitted_group_count':len(groups)-len(selected),'dialogue_refs':speech,
            'actual_change_refs':results,'end_ref':current[-1]['id'] if current else None,
            'boundary':'这是编辑索引而非情节计划或新证据。仅利用 facts 中实际可见内容；无可证实的欲望、矛盾、选择、后果就不补写。允许真人式静场和不完整回答；停在真实场景末端，不总结人生或擅自向前发展。'}

_QUOTED=re.compile(r'「[^」]*」|『[^』]*』|“[^”]*”|\{\{Q:[A-Z][A-Za-z0-9.]+\}\}')
_EXPLAIN=('这意味着','这充分说明','这也让人明白','这无疑表明','这从另一个层面','这一行为')
_CLOSURE=('一切才刚刚开始','新的篇章就此开启','未来的路还很长','命运的齿轮','谁也不知道','属于他的传奇','属于她的传奇')
_LEADS=('就在这时','这一刻','仿佛','与此同时','他缓缓','她缓缓','此时此刻','只见')

def prose_profile(paragraphs):
    """Counts only. This is not an AI detector or grade."""
    texts=[str(p.get('text','')) for p in paragraphs if isinstance(p,dict)]
    plain=[_QUOTED.sub('',p) for p in texts]
    units=[len(re.findall(r'[\u3400-\u9fffA-Za-z0-9]',s)) for p in plain for s in re.split(r'[。！？!?；;\n]+',p)]
    n=[x for x in units if x>=4]
    visible=sum(len(re.findall(r'[\u3400-\u9fffA-Za-z0-9]',s)) for s in texts)
    narrator=sum(len(re.findall(r'[\u3400-\u9fffA-Za-z0-9]',s)) for s in plain)
    return {'paragraph_count':len(texts),'narrator_sentence_count':len(n),'median_sentence_chars':int(median(n)) if n else 0,
            'sentence_length_spread':round(pstdev(n),2) if len(n)>=2 else None,
            'dialogue_share':round((visible-narrator)/visible,3) if visible else None}

def check_editorial_flow(paragraphs,scene=''):
    """Paragraph-located diagnoses; exact dialogue excluded, no hard ban."""
    ps=[p for p in paragraphs if isinstance(p,dict)]
    plain=[_QUOTED.sub('',str(p.get('text',''))) for p in ps]
    issues=[]
    def warning(issue,reason,where):
        issues.append({'issue':issue,'reason':reason,'paragraphs':where[:8]})
    if len(ps)>=4:
        leads=Counter(w for t in plain for w in _LEADS if t.lstrip().startswith(w))
        match=next((k for k,v in leads.most_common() if v>=3),None)
        if match:warning('起笔趋同','多段用相同承接语起笔；若事实没有同时发生，直接承接各自的问题和实际变化，不必另造转场。',[i+1 for i,t in enumerate(plain) if t.lstrip().startswith(match)])
    if scene not in ('报告','课堂','议事','学术讨论','庭审'):
        explanatory=[i+1 for i,p in enumerate(plain) if any(w in p for w in _EXPLAIN)]
        if len(explanatory)>=3:warning('释义重复','几段先说事实再替读者归纳意义；可留实际结果和原话，不必每段下结论。',explanatory)
        if len(plain)>=3 and explanatory and any(t in plain[-1] for t in _CLOSURE) and len(plain[-1])<=160:
            warning('空泛章尾','最后一段从现场转到泛化的未来预言。优先停在已有真实动作、回答或未决问题；静场无需用假悬念。',[len(plain)])
    profile=prose_profile(paragraphs)
    # Short quips or one intentionally rhythmic passage are not diagnosed.
    if len(ps)>=4 and profile['narrator_sentence_count']>=8 and profile['sentence_length_spread'] is not None and profile['sentence_length_spread']<2 and profile['median_sentence_chars']>=8:
        warning('句长过齐','多段旁白的句长高度相似，检查是否按同一公式反复复述。保留作者有意节奏和人物原话。',list(range(1,len(ps)+1)))
    return issues
