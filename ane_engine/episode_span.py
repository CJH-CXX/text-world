"""Prepare a bounded literary source from actual already-settled actor facts.

This module never advances the simulation. Repeated routine rows are collapsed
only inside a segment between meaningful events. Every synthetic R reference
retains its exact underlying event IDs, row numbers and count.
"""
from copy import deepcopy

ROUTINE_COMPACT=frozenset(('civ_harvest','civ_consume','rest','wake','eat','civ_work','civ_socialize','wait'))
MAX_CURRENT_FACTS=56
def _routine(f):
    return f.get('kind') in ROUTINE_COMPACT and 'quote' not in f and not any(x in f.get('sentence','') for x in ('没有成功','未成功','失败','未完成'))

def prepare_interval(facts,base_refs,*,viewer,after,through,batch_count):
    raw=sorted((f for f in facts if not(batch_count>0 and f.get('kind')=='opening')),key=lambda f:(f['seq'],f['index']))
    # Current M9 collector may repeat an innovation result in one batch if
    # the same actor tested the same topic earlier at identical world time.
    # One actor has only one action per batch; identical result rows are
    # projection aliases, not two experiments. Preserve alias provenance.
    ordered=[];result_keys={};projection_alias_count=0
    for f in raw:
        if f.get('kind')=='innovation_result':
            key=(f['seq'],f.get('actor'),f.get('sentence'))
            if key in result_keys:
                earlier=result_keys[key];earlier.setdefault('locator',{'row':earlier['seq'],'source':'innovation_result','ref':earlier['id']}).setdefault('projection_aliases',[]).append(f['id']);projection_alias_count+=1;continue
            f=deepcopy(f);result_keys[key]=f
        ordered.append(f)
    if batch_count<=1:
        chosen=[f for f in ordered if f['id'] in base_refs or f.get('weight',0)>=3 or ('quote' in f and f.get('kind')!='opening')]
        return chosen,{'after':after,'through':through,'batch_count':batch_count,'visible_fact_count':len(ordered),'selected_fact_count':len(chosen),'compressed_routine_count':0,'routine_groups':0,'projection_alias_count':projection_alias_count}
    # Only collapse routine blocks before/after different significant events.
    # Critical decisions, refusals, exact quotes, observations, failed steps,
    # movements and experiment results survive unmodified and in source order.
    selected=[];block=[];group_index=0;collapsed=0;raw_count=0
    def flush():
        nonlocal group_index,collapsed
        by={}
        for f in block:
            key=(f.get('actor'),f.get('kind'),f.get('sentence'))
            by.setdefault(key,[]).append(f)
        for same in by.values():
            first=same[0]
            if len(same)==1:selected.append(first);continue
            group_index+=1;collapsed+=len(same)-1
            sent=first['sentence'];actor=first.get('actor')
            if actor==viewer and sent.startswith('我'):sentence=f'我在这段时间共有{len(same)}次同类已结算日常记录：'+sent[1:]
            else:sentence=f'这段时间已有{len(same)}次同类日常行为记录：'+sent
            selected.append({'id':f'R{through}.{group_index}','seq':first['seq'],'index':first['index'],
                'time':first['time'],'actor':actor,'kind':'routine_summary','sentence':sentence,'weight':2,
                'compression':{'actual_count':len(same),'source_refs':[f['id'] for f in same]},
                'locator':{'source':'compressed_real_batch_events','rows':[f['seq'] for f in same],
                  'source_refs':[f['id'] for f in same],'actual_count':len(same),'window':[after,through]}})
        block.clear()
    for f in ordered:
        if f.get('kind')=='wait' and 'quote' not in f:continue
        raw_count+=1
        if _routine(f):block.append(f)
        else:
            flush();selected.append(f)
    flush()
    return selected,{'after':after,'through':through,'batch_count':batch_count,'visible_fact_count':raw_count,
        'selected_fact_count':len(selected),'compressed_routine_count':collapsed,'routine_groups':group_index,'projection_alias_count':projection_alias_count}

