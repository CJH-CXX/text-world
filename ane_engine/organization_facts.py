"""Actor-visible changes in the viewer's actual own group roster.

M9's private action collector deliberately omits other people's unrelated
actions. A real accepted membership action and its persisted roster delta
inside an organization in which the viewer was and remains a member is a
separate legally visible result. No private motivations, profile, balance,
or unjoined group's roster is included. No fabricated cause or rank.
"""
from .actor_views import visible_actor_labels,UNKNOWN_CONTACT
from .archive_org import include_archive_registration

def _groups(state):
    c=state.get('civilization') or {}
    g=c.get('groups') or {}
    return g if isinstance(g,dict) else {}
def _label(group,verified_label=None):
    from presentation_units import organization_label
    name=verified_label if isinstance(verified_label,str) and verified_label.strip() else organization_label(group)
    return name[:80] if isinstance(name,str) and any('\u3400'<=x<='\u9fff' for x in name) else '本人所属组织'

def visible_membership_facts(kernel,rows,viewer,after,through):
    if viewer is None or after>=through:return []
    # Cheap window preflight: ordinary wait/dialogue/transactions do not
    # query extra state. Sparse FastKernel row arrays are supported.
    candidates={}
    for seq,row in enumerate(rows[after:through],after+1):
        if row.get('kind')!='batch':continue
        found=[]
        for j,r in enumerate(row.get('results',[]),1):
            x=r.get('action') or {};a=r.get('actor')
            if r.get('status')=='accepted' and a!=viewer and isinstance(a,str) and x.get('kind') in ('civ_join','civ_leave') and isinstance(x.get('group'),str):
                found.append((j,a,x['kind'],x['group']))
        if found:candidates[seq]=found
    if not candidates:return []
    prior=_groups(kernel.state(through=after)) if after else _groups(rows[0]);out=[]
    for seq,row in enumerate(rows[after:through],after+1):
        if not isinstance(row.get('civilization'),dict):continue
        current=_groups(row)
        if seq in candidates:
            names=None
            for j,a,kind,gid in candidates[seq]:
                old=prior.get(gid,{}) or {};new=current.get(gid,{}) or {}
                om=old.get('members') or {};nm=new.get('members') or {}
                # Roster is visible only to a player actually belonging to
                # this group both at the instant before and after the event.
                if viewer not in om or viewer not in nm:continue
                joined=kind=='civ_join' and a not in om and a in nm
                left=kind=='civ_leave' and a in om and a not in nm
                if not (joined or left):continue
                if names is None:
                    # Revision-bound entitlement; do not disclose names of
                    # unknown spawned actors or names learned only later.
                    names=visible_actor_labels(kernel,viewer,through=seq)
                known=names.get(a)
                if not isinstance(known,str) or not known or known==UNKNOWN_CONTACT or known==a:
                    safe_actor=None;name='一名成员'
                else:safe_actor=a;name=known
                group=_label(gid,new.get('label') or old.get('label'));event='加入' if joined else '退出'
                sentence=f'{name}在{group}的登记中实际{event}；这是组织成员身份变化，不代表拜师、亲传、忠诚或感情变化。'
                ix=85000+j;rid=f'E{seq}.{ix}'
                out.append({'id':rid,'seq':seq,'index':ix,'time':row['time'],'kind':'civ_member_change','actor':safe_actor,'sentence':sentence,'weight':9,
                    'membership':{'status':'joined' if joined else 'left','group':group,'member':name},
                    'locator':{'row':seq,'source':'verified_own_group_membership_delta','result_index':j,'ref':rid}})
        prior=current
    return out

def include_membership(kernel,rows,facts,viewer,after,through):
    facts=include_archive_registration(rows,facts,viewer,after,through)
    added=visible_membership_facts(kernel,rows,viewer,after,through)
    return sorted(facts+added,key=lambda f:(f['seq'],f['index'])) if added else facts
