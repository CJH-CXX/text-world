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

# Only presentation: no new container, weight, conversion or ledger effect.
_RESOURCE_NAMES={'food':'食物','water':'饮水','水':'饮水','herbs':'药草',
 'wood':'木材','materials':'材料','parts':'零件','tw_merit':'贡献点'}
def resource_quantity(label,amount,currency=None):
    label=_RESOURCE_NAMES.get(label,label)
    if label=='贡献点':return str(amount)+'贡献点'
    if label=='食物' and currency in ('灵石','铜钱','银两'):label='口粮'
    # An abstract inventory count is a portion, not a bottle, cup, gram or
    # physical item. For water/loose material in narrative simply omit count.
    return label+' ×'+str(amount)

def resource_prose(sentence,kind,*,fact_mode=False):
    """Only the collector's controlled amount slots. Never rewrite quotes,
    author prose, arbitrary IDs or stored event text."""
    if kind not in ('civ_buy','civ_offer','civ_harvest','civ_consume','civ_deposit','civ_withdraw','environment','resource_shock','routine_summary'):return sentence
    def replace(m):
        count,label=m.group(1),m.group(2)
        label=_RESOURCE_NAMES.get(label,label)
        if label=='贡献点':return count+'贡献点'
        if not fact_mode and kind in ('civ_harvest','civ_consume','routine_summary') and label in ('饮水','食物','药草','木材','材料'):
            return '一些'+label
        if label=='饮水':return count+'份饮水'
        return count+'份'+label
    sentence=re.sub(r'(\d+)单位([^。；，、：]+)',replace,sentence)
    if not fact_mode and kind in ('civ_harvest','civ_consume'):
        sentence=sentence.replace('收集了一些饮水','取了些水').replace('用掉了一些饮水','喝了些水').replace('用掉了一些食物','吃了些东西')
    # A stock shock is a real change, but its abstract balance is not prose.
    if kind=='resource_shock':
        sentence=re.sub(r'库存明确减少了\d+单位','存量有所减少',sentence)
    if kind=='routine_summary':
        sentence=re.sub(r'在这段时间共有(\d+)次同类已结算日常记录[：:]','这段时间反复',sentence)
        sentence=re.sub(r'这段时间已有(\d+)次同类日常行为记录[：:]','这段时间反复',sentence)
    return sentence
