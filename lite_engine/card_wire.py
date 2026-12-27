"""Optional bounded card attachment to an existing literary provider request.

No provider call, world mutation, billing operation or UI code occurs here.
Cards are enriched only from a fully terminated JSON response, never partial SSE.
"""
from copy import deepcopy
import json
from card_protocol import model_context, apply_model_cards, validate_catalogue

OUTPUT_CONTRACT = (
    '只在完整JSON根对象的paragraphs数组之后可选输出cards数组，最多三张；'
    '不需要时省略cards。只能选择card_context中已有ref，'
    '各条只含ref、basis（本卡已有row key列表）及允许的style/explanation纯文本槽。'
    '不要给卡片添加界面代码、等级、属性、数值、装备、奖励、行动或更新状态；'
    '卡片解说仅是非权威文字，设定类须标明“设定参考：”。'
    '优先保证正文，不足预算直接省略cards。'
)

def attach_card_request(payload,catalogue):
    """Return a copy; this does not trigger any request."""
    request=deepcopy(payload)
    if catalogue is None:return request
    context=model_context(catalogue)
    if context['cards']:
        request['card_context']=context
        request['card_output_contract']=OUTPUT_CONTRACT
    return request

def _strict_pairs(pairs):
    out={}
    for k,v in pairs:
        if k in out:raise ValueError('duplicate JSON member')
        out[k]=v
    return out

def _bad_number(_):raise ValueError('nonfinite JSON number')

def _root(raw):
    # The real provider transport emits this exact content/finish pair.
    if isinstance(raw,dict) and 'content' in raw:
        if raw.get('finish_reason')!='stop':return None
        raw=raw['content']
    if isinstance(raw,str):
        if len(raw)>40000:return None
        raw=json.loads(raw,object_pairs_hook=_strict_pairs,parse_constant=_bad_number)
    if not isinstance(raw,dict) or set(raw)!={'paragraphs','cards'} or not isinstance(raw['paragraphs'],list):return None
    return raw

def accept_card_response(raw,catalogue):
    """Accept optional whole JSON cards, otherwise unchanged deterministic base.

    Caller invokes ONLY after its literary checks pass, and only if the
    card attachment was actually sent in that request. No hidden retry.
    """
    base=validate_catalogue(catalogue)
    try:
        envelope=_root(raw)
        if envelope is None:return base
        cards=envelope['cards']
        if type(cards)is not list or len(cards)>3:return base
        return apply_model_cards(base,{'cards':cards})
    except (ValueError,TypeError,KeyError,AttributeError,RecursionError):
        return base

def safe_display_cards(base,cached):
    """Render fresh snapshot unless same-revision cached display is valid."""
    base=validate_catalogue(base)
    if cached is None:return base
    try:return validate_catalogue(cached,base)
    except (ValueError,TypeError,KeyError,AttributeError,RecursionError):return base
