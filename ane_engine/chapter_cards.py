"""Deterministic chapter card selection: never show a whole state dump.

The complete trusted catalogue remains available for explicit state queries.
Only real chapter triggers can be selected; no model selects priority/layout.
"""
from card_protocol import validate_catalogue,ref_for

def _row(c,key):
    return next((v.get('value') for v in c.get('rows',[]) if v.get('key')==key),None)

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
    # First arrival of actual system quests only; do not list generic local jobs.
    if opening:
        tasks=[c for c in cards.values() if c['kind']=='task' and c['status'] in ('task_ready','task_open') and _row(c,'task_state') is not None and _row(c,'claimed') is False]
        for c in sorted(tasks,key=lambda c:(0 if c['status']=='task_ready' else 1,c['ref']))[:2]:add(c['ref'])
    # Historic and current own private-view snapshots. The actor's own
    # organization's membership and current visible implemented experimental
    # results are eligible only if actual state changed in this interval.
    if after>=1:
        try:
            old=kernel.packet(kernel.state(through=after),viewer).get('civilization') or {}
            new=kernel.packet(kernel.state(through=through),viewer).get('civilization') or {}
        except (ValueError,KeyError,TypeError,AttributeError):return picked
        oldgroups=old.get('groups') or {};newgroups=new.get('groups') or {}
        for gid,g in sorted(newgroups.items()):
            prior=oldgroups.get(gid,{})
            members=g.get('members') or {};previous=prior.get('members') or {}
            if viewer in members or viewer in previous:
                # This is actual known group state, not a model's guess at
                # whether dialogue about joining constitutes enrollment.
                if (members,g.get('status'))!=(previous,prior.get('status')):
                    add(ref_for('organization',gid))
        oldexp=old.get('experiments_tried') or {};newexp=new.get('experiments_tried') or {}
        for topic,exp in sorted(newexp.items()):
            previous=oldexp.get(topic,{})
            # First actual attempt or newly changed validated success status;
            # repeating identical work/failure is not another featured card.
            if type(exp.get('last_success')) is bool and exp.get('attempts',0)>previous.get('attempts',0) and (not previous or exp['last_success']!=previous.get('last_success')):
                add(ref_for('skill','experiment:'+topic))
    return picked

