"""Deterministic chapter card selection: never show a whole state dump.

The complete trusted catalogue remains available for explicit state queries.
Only real chapter triggers can be selected; no model selects priority/layout.
"""
from card_protocol import validate_catalogue,ref_for

def _row(c,key):
    return next((v.get('value') for v in c.get('rows',[]) if v.get('key')==key),None)

_GROUP_ACTIONS={'civ_form','civ_join','civ_leave','civ_dissolve','civ_vote_close','civ_rule_propose','civ_rule_vote','org_create','org_invite','org_join','org_leave','org_role'}
def _may_change(kernel,viewer,after,through):
    """Skip two costly historical-state reconstructions only if actual
    verified rows contain no relevant mutation. Unknown record type fails
    back to the original comparison, not silent omission.
    """
    try:
        records=kernel.records_range(after,through) if hasattr(kernel,'records_range') else kernel.records()[after:through]
        if len(records)!=through-after:return True,True
        group=experiment=False
        for row in records:
            if row.get('kind')=='schedule':continue
            if row.get('kind')!='batch':return True,True
            results=row.get('results')
            if not isinstance(results,list):return True,True
            for result in results:
                if not isinstance(result,dict) or result.get('status') not in ('accepted','rejected'):return True,True
                if result['status']!='accepted':continue
                a=result.get('action')
                if not isinstance(a,dict) or not isinstance(a.get('kind'),str):return True,True
                if a['kind'] in _GROUP_ACTIONS:group=True
                if a['kind']=='civ_experiment' and result.get('actor')==viewer:experiment=True
        return group,experiment
    except (ValueError,TypeError,KeyError,AttributeError):return True,True

def chapter_card_refs(catalogue,kernel,viewer,after,through,opening=False):
    try:cat=validate_catalogue(catalogue)
    except (ValueError,TypeError,KeyError,AttributeError):return []
    if cat['actor']!=viewer or cat['revision']!=through or type(after)is not int or type(through)is not int or not 0<=after<through:return []
    cards={c['ref']:c for c in cat['cards']};picked=[]
    def add(ref):
        if ref in cards and ref not in picked and len(picked)<4:picked.append(ref)
    # Actual receipt only, not reward estimates or current inventory snapshot.
    for c in sorted(cards.values(),key=lambda x:(_row(x,'receipt') if type(_row(x,'receipt')) is int else 10**12,x['ref'])):
        seq=_row(c,'receipt')
        if c['kind']=='reward' and c['status']=='committed' and type(seq)is int and after<seq<=through:add(c['ref'])
    # A real owner-visible paid arrival may feature the new person once.
    # No character profile/inventory is copied; the already legal card
    # projection supplies the current visible label and contact state.
    try:
        rows=kernel.records_range(after,through) if hasattr(kernel,'records_range') else kernel.records()[after:through]
        for seq,row in enumerate(rows,after+1):
            if row.get('kind')!='actor_spawn' or (row.get('command') or {}).get('actor')!=viewer:continue
            receipt=row.get('receipt') or {};spawned=receipt.get('spawned') or {};aid=spawned.get('actor_id')
            if receipt.get('revision')!=seq or not isinstance(aid,str):continue
            ref=ref_for('character',aid)
            if ref in cards and cards[ref].get('status') in ('observed','known_contact'):add(ref)
    except (ValueError,KeyError,TypeError,AttributeError):pass
    # First arrival of actual system quests only; do not list generic local jobs.
    if opening:
        tasks=[c for c in cards.values() if c['kind']=='task' and c['status'] in ('task_ready','task_open') and _row(c,'task_state') is not None and _row(c,'claimed') is False]
        for c in sorted(tasks,key=lambda c:(0 if c['status']=='task_ready' else 1,c['ref']))[:2]:add(c['ref'])
    # Historic and current own private-view snapshots. The actor's own
    # organization's membership and current visible implemented experimental
    # results are eligible only if actual state changed in this interval.
    if after>=1:
        group_changed,experiment_changed=_may_change(kernel,viewer,after,through)
        if not group_changed and not experiment_changed:return picked
        try:
            old=kernel.packet(kernel.state(through=after),viewer).get('civilization') or {}
            new=kernel.packet(kernel.state(through=through),viewer).get('civilization') or {}
        except (ValueError,KeyError,TypeError,AttributeError):return picked
        oldgroups=old.get('groups') or {};newgroups=new.get('groups') or {}
        for gid,g in sorted(newgroups.items()) if group_changed else []:
            prior=oldgroups.get(gid,{})
            members=g.get('members') or {};previous=prior.get('members') or {}
            if viewer in members or viewer in previous:
                # This is actual known group state, not a model's guess at
                # whether dialogue about joining constitutes enrollment.
                if (members,g.get('status'))!=(previous,prior.get('status')):
                    add(ref_for('organization',gid))
        oldexp=old.get('experiments_tried') or {};newexp=new.get('experiments_tried') or {}
        for topic,exp in sorted(newexp.items()) if experiment_changed else []:
            previous=oldexp.get(topic,{})
            # First actual attempt or newly changed validated success status;
            # repeating identical work/failure is not another featured card.
            if type(exp.get('last_success')) is bool and exp.get('attempts',0)>previous.get('attempts',0) and (not previous or exp['last_success']!=previous.get('last_success')):
                add(ref_for('skill','experiment:'+topic))
    return picked

