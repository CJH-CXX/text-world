"""Confirmed historical organization registration is an administrative fact.

Only the imported owner who explicitly confirmed the original source's
named roster receives this projection. No original private archive, names
of excluded/unconfirmed members, source role details, asset transfer,
raw IDs, command or author note are forwarded to a literary provider.
"""
from copy import deepcopy
EVENT='civ_org_migration';VERSIONS=('TW-org-migration-1','TW-org-migration-2')

def _count(x):
    return x if type(x)is int and 0<=x<=10**12 else None
def _name(x):
    return x[:120] if isinstance(x,str) and x.strip() else None

def _validated(row,seq,viewer):
    if row.get('kind')!=EVENT or row.get('version') not in VERSIONS or viewer is None:return None
    r=row.get('receipt') or {}
    if r.get('schema')!=row.get('version') or r.get('owner')!=viewer or r.get('revision')!=seq or r.get('status')!='historical_organization_registered' or r.get('new_join_count')!=0 or r.get('reward_issued') is not False or r.get('treasury_status')!='unknown_archive_no_native_assets_transferred':return None
    count=_count(r.get('operational_member_count'));selected=r.get('selected_members');name=_name(r.get('name'))
    group=(row.get('civilization') or {}).get('groups',{}).get(r.get('org_id'),{})
    ms=group.get('members') or {}
    if not name or count is None or count<1 or not isinstance(selected,list) or count!=len(selected) or count!=len(ms) or group.get('founder')!=viewer or group.get('label')!=r.get('name') or viewer not in ms:return None
    if any(not isinstance(x,dict) or x.get('actor') not in ms or ms[x['actor']]!=x.get('operational_role') for x in selected):return None
    # No selected/excluded identities or historical rank descriptions cross
    # the narration boundary. The verified count and typed state suffice.
    return {'name':name,'operational_member_count':count,'declared_member_count':_count(r.get('declared_member_count')),
        'treasury_status':'unknown_archive_no_native_assets_transferred','status':r.get('operational_status')}

def _counts_text(info):
    decl=info.get('declared_member_count')
    return '原档声明总人数'+str(decl)+'，不是运行名册人数。' if decl is not None else '原档声明总人数未确认；不得以运行名册人数代替。'

def include_archive_registration(rows,facts,viewer,after,through):
    """Only the actual committed registration event is an administrative receipt."""
    old={f['seq']:f for f in facts if f.get('kind')==EVENT}
    out=[f for f in facts if f.get('kind')!=EVENT]
    if viewer is None:return out
    for seq in range(after+1,through+1):
        row=rows[seq-1];info=_validated(row,seq,viewer)
        if info is None:continue
        existing=old.get(seq);index=existing['index'] if existing else 1
        rid=f'E{seq}.{index}'
        text=f"原档组织{info['name']}已按用户确认的名单登记。登记时运行名册有{info['operational_member_count']}位具名成员。"+_counts_text(info)+'原档金库未知，未转移为当前资产，不代表金库为零。此次是原有组织档案映射，不是今日新创宗、新入宗、收徒、师徒绑定或历史奖励结算。'
        out.append({'id':rid,'seq':seq,'index':index,'time':row['time'],'actor':viewer,'kind':EVENT,'weight':9,'sentence':text,
             'archive_org':deepcopy(info),
             'settlement':{'kind':'organization_migration','status':'registered',**{k:v for k,v in info.items() if k!='status'}},
             'locator':{'row':seq,'source':'verified_historical_org_registration','ref':rid}})
    return sorted(out,key=lambda f:(f['seq'],f['index'])) if old or len(out)!=len(facts) else out

def owner_archive_snapshots(state,viewer):
    # Current named roster count is the verified actual state, not the
    # original declared total or the original number at registration.
    rows=[];groups=(state.get('civilization') or {}).get('groups') or {}
    for gid,r in sorted((state.get('organization_migrations') or {}).items()):
        if not isinstance(r,dict) or r.get('owner')!=viewer:continue
        g=groups.get(gid) or {};ms=g.get('members') or {};name=_name(g.get('label'))
        if g.get('founder')!=viewer or viewer not in ms or not name:continue
        state_label={'active':'运行','proposed':'尚未运行','dissolved':'已解散','inactive':'暂未运行'}.get(g.get('status'),'状态待确认')
        info={'name':name,'operational_member_count':len(ms),'declared_member_count':_count(r.get('declared_member_count')),
              'treasury_status':'unknown_archive_no_native_assets_transferred','status':g.get('status')}
        text=f"本人所属已登记原档组织{name}；当前状态{state_label}，当前实际具名成员{len(ms)}位。"+_counts_text(info)+'原档金库仍属未知档案，不是零余额。此处只是已核验快照，不是本轮新成立或新招收。'
        rows.append((text,info))
    return rows[:8]
