"""Only a display vocabulary: ordinary currency remains the identical ledger.

The resolver takes trusted root/genesis metadata, not model prose or NPC state.
Explicit short unit names are honored where present in structured world metadata.
"""
import re
from copy import deepcopy
MAP={
 '东方仙侠':'灵石','传统玄幻':'灵石','玄幻脑洞':'灵石',
 '历史古代':'铜钱','历史脑洞':'铜钱','古代言情':'铜钱',
 '都市日常':'元','都市脑洞':'元','都市高武':'元','现代言情':'元',
 '科幻':'信用点','未来社会':'信用点','西方奇幻':'金币',
 '末世':'交易券','游戏竞技':'游戏币','悬疑灵异':'货币','无限流':'积分',
 '自定义':'通用货币','cultivation':'灵石','urban':'元','future':'信用点',
}
def _unit(value):
    return isinstance(value,str) and re.fullmatch(r'[\u3400-\u9fffA-Za-z][\u3400-\u9fffA-Za-z0-9]{0,11}',value) is not None
def currency_label(family,explicit=None):
    return explicit if _unit(explicit) else MAP.get(family,'通用货币')
def currency_for_metadata(meta):
    if not isinstance(meta,dict):return '通用货币'
    if isinstance(meta.get('textworld_genesis'),dict):meta=meta['textworld_genesis']
    cfg=meta.get('textworld') if isinstance(meta.get('textworld'),dict) else {}
    ctx=meta.get('world_context') if isinstance(meta.get('world_context'),dict) else {}
    eco=ctx.get('economy') if isinstance(ctx.get('economy'),dict) else {}
    for source in (cfg,meta,eco):
        for key in ('currency_name','currency_unit','currency'):
            x=source.get(key)
            if _unit(x):return x
    return currency_label(cfg.get('family') or meta.get('genre') or cfg.get('template'))
def organization_label(gid):
    return {'opening_sect':'初建宗门','local_circle':'当地团体'}.get(gid,gid)
ROLE_TEXT={'founder':'创立者','member':'成员','treasurer':'管账人员'}
ORG_STATUS={'proposed':'初建','active':'已形成','inactive':'暂未运行'}
ORG_TYPE={'family':'家族','friend':'友人团体','interest':'兴趣团体','commercial':'商业组织','religious':'宗教／修习组织','political':'政治组织','academic':'学术组织','informal':'非正式团体'}
RULE_TEXT={'founder_withdrawal':'创立者有取用权限','member_withdrawal':'成员有取用权限','treasury_lock':'库房锁定'}
def label_panel(panel,currency):
    """Change only labels on the trusted existing player panel, no balances."""
    p=deepcopy(panel);unit=currency_label(None,currency)
    if not isinstance(p,dict):raise ValueError('invalid panel')
    p['currency_name']=unit
    for block in p.get('panels',[]):
        ident=block.get('id','')
        if ident.startswith('system.'):continue # separately denominated contribution points
        for row in block.get('rows',[]):
            if ident=='status' and row.get('label')=='资产':row['label']='资产（'+unit+'）'
            if ident in ('jobs','trades','loans') and any(k in row for k in ('wage','unit_price','price','repayment','outstanding')):row['currency']=unit
    return p
