"""Revision-bound display names for actual, dynamically spawned M9 actors.

Names are not a license to read their profile, inventory, location history
or internal decisions. The caller receives only an actor-safe label map.
"""
from copy import deepcopy
from collections.abc import Mapping
import re

UNKNOWN_CONTACT='未识之人'
_COUNTERPART_FIELDS={
    'give':('target',),'pay':('target',),'org_invite':('target',),
    'org_join':('sponsor',),'org_role':('target',),'org_pay':('target',),
    'buy':('seller',),'offer':('buyer',),
    'civ_buy':('seller',),'civ_borrow':('lender',),'civ_repay':('lender',),
    'civ_teach':('target',),'civ_socialize':('target',),'civ_loan_offer':('target',)
}
_DYNAMIC_ID=re.compile(r'spawn_[a-f0-9]{20}\Z')

def spawn_enabled(root):
    if not isinstance(root,Mapping):return False
    meta=root.get('textworld_genesis') or {}
    portable=meta.get('portable_world') or {} if isinstance(meta,Mapping) else {}
    seed=root.get('domain_seed') or (portable.get('domain_seed') if isinstance(portable,Mapping) else None)
    return isinstance(seed,Mapping) and seed.get('schema') in ('TW-domain-1','TW-domain-2','TW-domain-3','TW-domain-4','TW-domain-5')

def _labels_of(state):
    actors=state.get('actors') or {}
    return {a:str(p.get('name') or a)[:60] for a,p in actors.items() if isinstance(a,str) and isinstance(p,Mapping)}

def _known_counterpart(viewer,results):
    """Only accepted actions where the player is actually involved."""
    own=set()
    for r in results:
        if not isinstance(r,Mapping) or r.get('status')!='accepted':continue
        a=r.get('actor');x=r.get('action')
        if not isinstance(a,str) or not isinstance(x,Mapping):continue
        if x.get('kind')=='say':
            peers={b for b in x.get('targets',[]) if isinstance(b,str)} if isinstance(x.get('targets'),list) else set()
        else:peers={x.get(f) for f in _COUNTERPART_FIELDS.get(x.get('kind'),()) if isinstance(x.get(f),str)}
        if a==viewer:own.update(peers-{viewer})
        elif viewer in peers:own.add(a)
    return own

def visible_actor_labels(kernel,viewer,*,through=None,rows=None,state=None,packet=None):
    """Use a real checked revision's actor table and committed contact history.

    A non-owner who merely sees a new resident at the same location gets an
    anonymous label, never their private name. The summoner who actually
    observed the paid arrival, the new actor about themself, and participants
    in real direct interactions may know their name. Unknown distant dynamic
    people are omitted. viewer=None is reserved for a trusted observer path.
    """
    rows=kernel.records() if rows is None else rows
    if not isinstance(rows,list) or not rows:raise ValueError('world unavailable')
    bound=len(rows) if through is None else through
    if type(bound)is not int or not 1<=bound<=len(rows):raise ValueError('invalid actor display revision')
    if state is None:state=kernel.state(through=bound)
    actors=state.get('actors') or {};initial=set(rows[0].get('actors',{}))
    if viewer is None:return _labels_of(state)
    if viewer not in actors:raise PermissionError('actor not present at this revision')
    if packet is None:packet=kernel.packet(state,viewer)
    if not isinstance(packet,Mapping) or packet.get('actor')!=viewer:raise PermissionError('actor projection mismatch')
    world=packet.get('world') or {};civil=packet.get('civilization') or {}
    near={a for a in world.get('nearby',[]) if isinstance(a,str)}
    contacts={a for a in (civil.get('relations') or {}) if isinstance(a,str)}
    heard={o.get('speaker') for o in packet.get('observations',[]) if isinstance(o,Mapping) and isinstance(o.get('speaker'),str)}
    traded={o.get('buyer') if o.get('seller')==viewer else o.get('seller') for o in civil.get('known_trades',[]) if isinstance(o,Mapping) and viewer in (o.get('buyer'),o.get('seller'))}
    witnessed={viewer};encountered=set();dynamic=set(actors)-initial
    def name(a):
        # Call only once a viewer's entitlement to this name is established.
        return str(actors[a].get('name') or a)[:60]
    for row in rows[:bound]:
        if row.get('kind')=='actor_spawn':
            r=row.get('receipt') or {};x=r.get('spawned') or {};a=x.get('actor_id')
            if a in dynamic and (row.get('command') or {}).get('actor')==viewer and x.get('name')==name(a):
                witnessed.add(a)
        elif row.get('kind')=='domain_gift':
            g=row.get('receipt') or {}
            if viewer==g.get('sender'):encountered.add(g.get('target'))
            elif viewer==g.get('target'):encountered.add(g.get('sender'))
        elif row.get('kind')=='domain_disciple':
            g=row.get('receipt') or {}
            if viewer==g.get('master'):encountered.add(g.get('target'))
            elif viewer==g.get('target'):encountered.add(g.get('master'))
        elif row.get('kind')=='batch':
            encountered.update(_known_counterpart(viewer,row.get('results',[])))
            for g in row.get('domain_gift_receipts',[]):
                if viewer==g.get('sender'):encountered.add(g.get('target'))
                elif viewer==g.get('target'):encountered.add(g.get('sender'))
            for g in row.get('domain_disciple_receipts',[]):
                if viewer==g.get('master'):encountered.add(g.get('target'))
                elif viewer==g.get('target'):encountered.add(g.get('master'))
    known_static={viewer}|near|contacts|heard|traded|encountered
    out={a:name(a) for a in sorted(known_static&initial&set(actors))}
    dynamic_known=(witnessed|encountered)&dynamic
    out.update({a:name(a) for a in sorted(dynamic_known)})
    out.update({a:UNKNOWN_CONTACT for a in sorted((near&dynamic)-dynamic_known)})
    out[viewer]=name(viewer)
    return out

def dynamic_visible_context(root,state,labels):
    dynamic=set(state.get('actors',{}))-set(root.get('actors',{}))
    return bool(dynamic),tuple(sorted({labels[a] for a in dynamic if a in labels and labels[a]!=UNKNOWN_CONTACT}))

def display_dynamic_fact(f,labels,viewer):
    """Map only known trusted structural subject/target slots. Direct speech
    and arbitrary fact contents (e.g. goals, topics) are never text-replaced.
    """
    out=deepcopy(f);a=f.get('actor')
    if not isinstance(a,str):return out
    sent=f.get('sentence')
    if not isinstance(sent,str):return out
    if _DYNAMIC_ID.fullmatch(a):
        alias='我' if a==viewer else labels.get(a,UNKNOWN_CONTACT)
        if a!=viewer and sent.startswith(a):sent=alias+sent[len(a):]
        if a!=viewer and sent.startswith(alias):out['display_name']=alias
    patterns={
        'civ_socialize':('与','发生了一次交往'),
        'civ_teach':('向','传授了'),
        'civ_buy':('从','手中买下'),
        'civ_borrow':('从','处接受了'),
        'civ_repay':('向','偿还了'),
        'civ_loan_offer':('向','提出借贷条件'),
    }
    slot=patterns.get(f.get('kind'))
    if slot:
        left,right=slot
        for aid,label in labels.items():
            if aid==viewer or not _DYNAMIC_ID.fullmatch(aid):continue
            token=left+aid+right
            if token in sent:sent=sent.replace(token,left+label+right,1)
    out['sentence']=sent
    return out
