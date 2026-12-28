"""Bounded, explicitly authorized continuation of real M9 batches.

No new world actions, no hidden mutations, no persistent background work.
One starting action; travel/rest finish automatically. Repetition of a
paid/material-consuming action requires an explicit finite count. Every
subsequent batch is visible in the append-only chronicle and revalidated.
"""
from copy import deepcopy
from intent import action_catalogue, materialize
from performance import revision
from engine import cognition as cog, practice

REPEATABLE={'civ_work','civ_experiment','civ_produce','civ_practice'}
MAX_BATCHES=24
MAX_MINUTES=1440
MAX_REPEAT=12
STOPS={
    'completed':'本次行动已经结算，等待新的决定。',
    'arrived':'已到达选定地点，等待你决定下一步。',
    'rested':'休息已恢复，醒来后等待新的行动。',
    'target_reached':'已完成明确指定的次数或研究目标。',
    'research_bottleneck':'实验未达到条件，暂停继续消耗材料。',
    'practice_bottleneck':'修习未达到条件，暂停继续消耗材料。',
    'stage_plan_limit':'已达到本次确认的修习次数上限，阶段尚未达成。',
    'resource_limit':'材料、工作机会或前置条件不足，暂停。',
    'new_event':'有新的可见事件或接触，需要你决定。',
    'urgent_need':'身体需求已进入紧急范围，暂停。',
    'action_conflict':'行动出现真实结算冲突；未自动改作其他行动。',
    'time_limit':'达到本次自动推进的时间上限。',
    'batch_limit':'达到本次真实结算批次数上限。',
    'model_limit':'达到本次在线模型批次上限。',
    'budget':'预算限制；已结算批次保留。',
    'provider_failure':'模型不可用；未完成的批次没有结算。',
    'cancelled':'已经取消；已结算批次保留。',
}

def _valid_action(p, action):
    for row in action_catalogue(p):
        fixed=row['action'];slots=row['slots']
        if set(action)!=set(fixed)|set(slots) or any(action.get(k)!=v for k,v in fixed.items()):continue
        try:
            if materialize(p,row,{k:action[k] for k in slots})==action:return True
        except (ValueError,TypeError,KeyError):pass
    return False

def _next_time(w, actor):
    # Mirror the existing M9 scheduler for the forced player actor, which
    # selects the next natural event; this is only a preflight upper bound,
    # not an alternative clock or a synthetic time jump.
    s=w.kernel.state()
    wakes=[max(s['time'],cog.next_wake(c),c['at']+30 if 'civilization' in s and not c['sleeping'] else 0)
           for c in s['cognition'].values()]
    future=wakes+[p['time'] for p in s['pending']]+practice.due_times(s.get('civilization',{}))
    if s.get('world') is not None:future += [b['until'] for b in s['world']['busy'].values()]
    return min(future)

def _direct_stimulus_due(w,actor,t):
    # Scheduler may know that a stimulus is due; this never exposes text
    # or hidden facts. The observation becomes public to this actor only
    # after the actual batch has delivered it.
    return any(p.get('actor')==actor and p.get('time')==t for p in w.kernel.state()['pending'])

def _near(p):
    return set((p.get('world') or {}).get('nearby',[]))-{p['actor']}

def _obs(p):
    return {x['id'] for x in p.get('observations',[]) if isinstance(x,dict) and isinstance(x.get('id'),str)}

def _events(p):
    return {x['seq'] for x in p.get('civilization',{}).get('recent_events',[]) if isinstance(x,dict) and type(x.get('seq')) is int}

def _interrupted(before,after,*,practicing=False):
    # Do not inspect other residents' private data. A newly observed event,
    # direct speech, nearby newcomer or incoming ledger transfer is a real
    # decision point. Never reveal unseen activity to the player.
    if _obs(after)-_obs(before):return True
    if _near(after)-_near(before):return True
    for box in ('gift_inbox','disciple_inbox'):
        old={x.get('id') for x in before.get(box,[]) if isinstance(x,dict)}
        if any(isinstance(x,dict) and x.get('id') not in old for x in after.get(box,[])):return True
    seen=_events(before)
    paid=(after.get('civilization',{}).get('practice_session') or before.get('civilization',{}).get('practice_session')) if practicing else None
    for e in after.get('civilization',{}).get('recent_events',[]):
        if e.get('seq') in seen or e.get('actor')==after['actor']:continue
        action=e.get('action') or {}
        # Knowledge already transmitted in the very course already paid for
        # is a real result, not a new request. Keep it in the chapter; finish
        # that session and let the existing stage/next-cost checks decide.
        if paid and e.get('kind')=='civ_teach' and action=={'kind':'civ_teach','target':after['actor'],'topic':paid['topic']}:continue
        return True
    return False

def _urgent(p):
    d=p.get('civilization',{}).get('drives',{})
    c=p.get('cognition',{})
    return max(d.get('hunger',c.get('hunger',0)),d.get('thirst',0),d.get('safety',0))>=.85 or (
        not c.get('sleeping') and c.get('fatigue',0)>=.88)

def _cancelled(cancel):
    try:return bool(cancel and cancel())
    except Exception:return True

def practice_preview(packet,topic):
    """No request/charge: preview one fixed, existing knowledge stage.
    Already-paid active sessions are never charged again; the returned
    allowance covers only *new* starts. A plan is finite and never promises
    success or changes a completed stage's target.
    """
    c=packet.get('civilization',{});course=c.get('practice_courses',{}).get(topic)
    session=c.get('practice_session');active=bool(session)
    if not isinstance(topic,str) or not course or (
        active and (session.get('topic')!=topic or course.get('status')!='busy')
    ) or (not active and course.get('status')!='ready'):
        raise ValueError('practice unavailable')
    level=course['understanding'];target=session['target'] if active else course['target']
    if type(target)is not int or type(level)is not int or target<=0:raise ValueError('practice stage unavailable')
    remaining=max(0,(target-level+course['gain']-1)//course['gain'])
    needed=max(0,remaining-(1 if active else 0))
    funded=min(c['inventory'].get(k,0)//n for k,n in course['input'].items())
    cap=min(MAX_REPEAT,needed,funded)
    if not active and cap<1:raise ValueError('insufficient materials')
    time_left=max(0,session['until']-packet['time']) if active else 0
    return {'schema':'TW-stage-preview-1','topic':topic,'label':course['label'],'current':level,'target':target,
            'max_sessions':cap,'max_new_sessions':cap,'already_paid_session':active,
            'active_remaining_minutes':time_left,
            'max_training_minutes':time_left+cap*course['minutes'],
            'max_materials':{k:n*cap for k,n in course['input'].items() if cap},
            'can_reach_with_initial_budget':cap>=needed,
            'action':{'kind':'wait'} if active else {'kind':'civ_practice','topic':topic}}

def advance(w,actor,action,expected_revision,*,repeat=1,max_batches=12,max_minutes=720,cancel=None,on_commit=None,max_model_batches=4,until_stage=False,step_batch=None,failed_calls=None):
    """Execute an authorized immediate action and only its mechanically safe sequel.

    Caller binds actor to actual player session and verifies the revision.
    Explicit repeat count is a ceiling (not a guarantee); no new goal, buy,
    harvest, social act, money spend or resource acquisition is invented.
    The internal step_batch hook may propose a native scene for the same
    exact action, without changing stop guards or the finite allowance.
    """
    if type(expected_revision)is not int or revision(w.kernel)!=expected_revision:raise ValueError('stale revision; refresh before retrying')
    if not isinstance(action,dict) or not isinstance(action.get('kind'),str):raise ValueError('invalid action')
    if type(repeat)is not int or not 1<=repeat<=MAX_REPEAT or type(max_batches)is not int or not 1<=max_batches<=MAX_BATCHES or type(max_minutes)is not int or not 1<=max_minutes<=MAX_MINUTES or type(max_model_batches)is not int or not 1<=max_model_batches<=MAX_BATCHES:
        raise ValueError('advance bounds invalid')
    first=w.view(actor);kind=action['kind']
    if type(until_stage)is not bool:raise ValueError('until_stage must be explicit boolean')
    practicing=kind=='civ_practice' or (kind=='wait' and bool(first.get('civilization',{}).get('practice_session')))
    topic=action.get('topic') if kind=='civ_practice' else (first.get('civilization',{}).get('practice_session') or {}).get('topic')
    stage=None;new_starts=0
    if until_stage:
        if not practicing:raise ValueError('stage progression requires practice action or already-paid session')
        stage=practice_preview(first,topic)
        if action!=stage['action']:raise ValueError('stage action does not match actual active course')
    practice_completed=0
    baseline_attempts=first.get('civilization',{}).get('practice_records',{}).get(topic,{}).get('attempts',0)
    if repeat>1 and kind not in REPEATABLE:raise ValueError('this action cannot be repeated automatically')
    if not _valid_action(first,action):raise ValueError('action not in current visible catalogue')
    travel=kind=='move' or (kind=='wait' and bool((first.get('world') or {}).get('busy')))
    resting=kind=='rest' or (kind=='wait' and bool(first.get('cognition',{}).get('sleeping')))
    destination=action.get('destination') if kind=='move' else ((first.get('world') or {}).get('busy') or {}).get('destination')
    base=expected_revision;through=base;initial_time=first['time'];current=first
    batches=0;model_batches=0;done=0;calls=0;issues={};route_counts={};own=[];repairs=set();stop='completed'
    next_action=deepcopy(action)
    while True:
        if _cancelled(cancel):stop='cancelled';break
        if batches>=max_batches:stop='batch_limit';break
        if model_batches>=max_model_batches:stop='model_limit';break
        next_time=_next_time(w,actor)
        if next_time>initial_time+max_minutes:stop='time_limit';break
        if batches and _urgent(current):stop='urgent_need';break
        action_now=next_action
        if (batches or stage is not None) and _direct_stimulus_due(w,actor,next_time):
            # Deliver a known due stimulus without automatically spending
            # materials or completing an extra work/learning action first.
            action_now={'kind':'wait'}
        if not _valid_action(current,action_now):stop='resource_limit';break
        before=current
        try:
            # Ordinary continuation may use a clearly labelled local-rule batch
            # only if the trusted scheduler sees no important active resident.
            report=(step_batch(actor,action_now,through,bool(batches)) if step_batch is not None else
                    w.step(actor,action_now,expected_revision=through,routine=bool(batches)))
        except Exception as exc:
            # Meter and transport own cost reservation/settlement; never invent
            # successful actions, usage or retry after provider failure.
            if revision(w.kernel)!=through:raise
            # Failed requests can be billed; count actual local provider
            # invocations (not claimed HTTP responses or tokens), including
            # failed attempts. Meter remains responsible for billed usage.
            n=failed_calls() if callable(failed_calls) else len(getattr(w,'calls',[]));calls+=n;model_batches+=bool(n)
            if w.offline and not _cancelled(cancel):raise
            if _cancelled(cancel) or getattr(exc,'reason_code',None)=='provider_cancelled':stop='cancelled'
            elif type(exc).__name__=='BudgetError' or 'provider_budget' in (getattr(exc,'diagnostic',{}) or {}).get('codes',[]):stop='budget'
            else:stop='provider_failure'
            break
        through=report['through'];batches+=1;current=w.view(actor)
        n=len(report.get('calls',[]));calls+=n;model_batches+=bool(n)
        repairs.update(report.get('validation_repairs',[]))
        for route in report.get('routes',{}).values():route_counts[route]=route_counts.get(route,0)+1
        for key,value in report.get('decision_issues',{}).items():
            if type(value)is int and value>=0:issues[key]=issues.get(key,0)+value
        own_rows=[{'id':x['id'],'action':deepcopy(x['action']),'status':x['status']} for x in report['results'] if x['actor']==actor]
        own.extend(own_rows)
        if callable(on_commit):
            try:on_commit({'before':base,'through':through,'time':current['time'],'batches':batches})
            except Exception:pass
        if len(own_rows)!=1 or own_rows[0]['status']!='accepted':stop='action_conflict';break
        if action_now==action:done+=1
        if action_now.get('kind')=='civ_practice':new_starts+=1
        if _cancelled(cancel):stop='cancelled';break
        # Arrival is a real end point, even if there are new faces.
        if practicing:
            completed=current.get('civilization',{}).get('practice_records',{}).get(topic,{})
            practice_completed=max(0,completed.get('attempts',0)-baseline_attempts)
            if practice_completed and completed.get('status') in ('stage_reached','stage_met_elsewhere'):stop='target_reached';break
            if practice_completed and completed.get('status') in ('blocked','cancelled'):stop='practice_bottleneck';break
        if travel and not (current.get('world') or {}).get('busy'):
            stop='arrived' if (current.get('world') or {}).get('place')==destination else 'action_conflict';break
        if resting and not current.get('cognition',{}).get('sleeping'):
            stop='rested';break
        if _interrupted(before,current,practicing=practicing):stop='new_event';break
        if _urgent(current):stop='urgent_need';break
        if practicing:
            if current.get('civilization',{}).get('practice_session'):
                next_action={'kind':'wait'}
            elif stage is not None:
                course=current.get('civilization',{}).get('practice_courses',{}).get(topic,{})
                # A new start is always tied to the exact previewed stage.
                # A classmate's teaching may have legitimately completed it.
                level=course.get('understanding')
                if type(level)is int and level>=stage['target']:stop='target_reached';break
                if course.get('status')!='ready' or course.get('target')!=stage['target']:
                    stop='resource_limit';break
                if new_starts>=stage['max_new_sessions']:
                    stop='stage_plan_limit';break
                next_action={'kind':'civ_practice','topic':topic}
            elif kind=='wait' or done>=repeat:
                stop='completed';break
            else:
                next_action=deepcopy(action)
        elif travel:
            next_action={'kind':'wait'}
        elif resting:
            next_action={'kind':'wake'} if current['cognition']['fatigue']<=.16 else {'kind':'wait'}
        elif kind=='civ_experiment':
            attempt=current.get('civilization',{}).get('experiments_tried',{}).get(action['topic'],{})
            if attempt.get('last_success') is True:stop='target_reached';break
            if attempt.get('last_success') is False:stop='research_bottleneck';break
            if done>=repeat:stop='completed';break
        elif kind in REPEATABLE:
            if done>=repeat:stop='target_reached' if repeat>1 else 'completed';break
            next_action=deepcopy(action)
        else:
            stop='completed';break
    return {'schema':'TW-advance-1','before':base,'through':through,'time':current['time'],
            'minutes':current['time']-initial_time,'batches':batches,'committed':through>base,
            'completed_actions':done,'practice_completed':practice_completed,'stop_reason':stop,'stop_label':STOPS[stop],
            'mode':w.mode,'offline':w.offline,'calls':calls,'model_batches':model_batches,
            'routes':route_counts,'decision_issues':issues,'own_results':own,
            **({'validation_repairs':sorted(repairs)} if step_batch is not None else {}),
            **({'practice_goal':{'topic':stage['topic'],'label':stage['label'],'target':stage['target'],'initial':stage['current'],'current':current.get('civilization',{}).get('knowledge',{}).get(topic,{}).get('understanding'),'new_sessions':new_starts,'authorized_new_sessions':stage['max_new_sessions'],'already_paid_session':stage['already_paid_session'],'active':bool(current.get('civilization',{}).get('practice_session'))}} if stage else {})}
