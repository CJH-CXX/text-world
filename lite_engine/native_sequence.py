"""One native chapter for an explicitly authorised M9 sequence.

Run the existing scheduler against an isolated, verified in-memory prefix.
No live world write occurs until the last paragraph, every real receipt
and the prefix have been checked. No model-selected repeat or extra work.
"""
from contextlib import closing
from copy import deepcopy

from ane_engine.native_continuity import envelope, project, visible
from ane_engine.native_scene import (NativeValidationError, create_proposal, native_repairs,
                                     proposal_diagnostic, settlement_diagnostic)
from ane_engine.native_writer import _label
from auto_advance import advance, REPEATABLE, STOPS
from engine import narrative
from engine.acwk import validated_native_scene
from performance import FastWorld

# No model-selected dialogue, purchases, votes, loans, gifts or commitments.
_SEQUENCE = REPEATABLE | {'move','rest','wake','civ_harvest','civ_consume','wait'}
_START = {'move','rest','civ_practice'}
_FAILURE = {'action_conflict','provider_failure','budget','cancelled'}


def supported(action, repeat, goal, choice, plan, follow):
    """Only use explicit authorisations from the existing mobile dispatcher."""
    if goal or repeat>1:
        return True
    if plan:
        return (plan['index']==0 and 1<len(plan['steps'])<=5
                and all(x['action']['kind'] in _SEQUENCE and not x.get('local_step')
                        for x in plan['steps']))
    return bool(follow is True and choice and choice.get('continuation') and action['kind'] in _START)


def _check(cancel):
    if cancel and cancel():
        raise NativeValidationError('provider',['provider_cancelled'],'native sequence cancelled; world unchanged')


def _stop(reason):
    if reason in _FAILURE:
        raise NativeValidationError('settlement',['settlement_rejected'],'native sequence rejected; world unchanged')


def _simulate(trial, player, action, before, repeat, goal, plan, cancel, choices):
    """Never extend a confirmed plan past a decision or changed terms."""
    pending = plan['steps'] if plan else [{'action':action}]
    through = before
    started = trial.view(player)['time']
    completed = 0
    own = []
    done = 0
    for i, step in enumerate(pending):
        _check(cancel)
        if i:
            fresh = choices(trial)
            if not any(all(current.get(k)==step.get(k) for k in
                           ('guard','action','label','detail','risk','requires_confirmation','plan_policy'))
                       for current in fresh['primary']+fresh['more']):
                report.update(stop_reason='new_event',stop_label=STOPS['new_event'])
                break
        capacity = 12 - (through-before)
        minutes = 720 - (trial.view(player)['time']-started)
        if not capacity or minutes<=0:
            reason = 'batch_limit' if not capacity else 'time_limit'
            report.update(stop_reason=reason,stop_label=STOPS[reason])
            break
        report = advance(trial,player,step['action'],through,repeat=repeat,cancel=cancel,
                         until_stage=goal,max_batches=capacity,max_minutes=minutes,continue_teaching=True)
        _check(cancel)
        _stop(report['stop_reason'])
        through = report['through']
        own.extend(report['own_results'])
        completed += report['completed_actions']
        if report['completed_actions']:
            done += 1
        if report['stop_reason'] not in ('completed','target_reached'):
            break
    if through==before or not own:
        raise ValueError('当前条件不允许继续，世界没有推进。')
    return {**report,'before':before,'through':through,'time':trial.view(player)['time'],
            'minutes':trial.view(player)['time']-started,'batches':through-before,
            'committed':True,'calls':1,'model_batches':1,'completed_actions':completed,
            'own_results':own,'plan_done':done}


def _progress(rows, start, end, report, names):
    """Player-visible constraints in chronological order. No NPC snapshots."""
    world = rows[0].get('world') or {}
    places = world.get('places',{})
    cv = start.get('civilization') or {}
    labels = {k:v['label'] for field in ('jobs','practice_courses','recipes','experiments')
              for k,v in cv.get(field,{}).items() if v.get('label')}
    known = {'visible_routes':{k:v.get('label') for k,v in places.items()},'action_labels':labels}
    # Only material the player directly did or received. Do not inject
    # unrelated activity, actor traits or statistical backstory.
    visible=[]
    for row in rows[report['before']:]:
        for r in row['results']:
            if r['status']!='accepted':
                continue
            a=r['action']
            if r['actor']==start['actor'] and a['kind']!='wait':
                visible.append(_label(a,known,'动手尝试'))
            elif a['kind']=='civ_teach' and a['target']==start['actor']:
                subject=labels.get(a['topic'],'这门本事')
                visible.append(names.get(r['actor'],'身旁的人')+'指点了你'+subject)
    at = (end.get('world') or {}).get('place')
    location = places.get(at,{}).get('label')
    if report['stop_reason']=='arrived' and location:
        visible.append('到达'+location)
    elif end.get('world',{}).get('busy'):
        visible.append('仍在途中')
    if report.get('practice_completed'):
        visible.append('完成修习'+str(report['practice_completed'])+'次')
    if (end.get('civilization') or {}).get('practice_session'):
        visible.append('修习还在进行')
    if report['stop_reason']=='new_event':
        visible.append('情况有变，停在此刻')
    return visible or ['等了一阵']


def _draft(trial, player, before, start, report, context, provider, cancel):
    from engine.acwk import native_scene_index
    from ane_engine.actor_views import visible_actor_labels
    end = trial.view(player)
    rows = trial.kernel.records()
    last = rows[-1]
    at = end['world'].get('place')
    names = visible_actor_labels(trial.kernel,player,rows=rows,packet=end)
    stage = project(rows[:-1],player,at)
    public = deepcopy(context['public'])
    # Future intentions from a plan are not observed outcomes. Drop them.
    for k in ('player_input','visible_people','visible_routes','current_player_state'):
        public.pop(k,None)
    public.update(scene_progress=_progress(rows,start,end,report,names),
                  location=(rows[0]['world']['places'].get(at) or {}).get('label'),
                  clock=narrative._time(end['time']),local_scene=visible(stage),
                  can_visit=bool(at and not end['cognition']['sleeping']
                                 and not end['civilization'].get('practice_session')))
    scope = {'player':player, 'actors':{}, 'public':public, 'stage':stage,
             'established_facts':native_scene_index(rows[:-1])}
    action = report['own_results'][-1]['action']
    _check(cancel)
    proposal = create_proposal(provider,scope,action=action)
    _check(cancel)
    if proposal['status']!='candidate':
        d = proposal_diagnostic(proposal)
        raise NativeValidationError(d['stage'],d['codes'])
    meta = {'schema':'tw.native-scene/1','player':player,'prose':proposal['draft_prose'],
            'new_facts':proposal['new_facts'],'assertions':proposal['assertions'],
            'claims':[{k:r[k] for k in ('actor','action','status')} for r in last['results']],
            'span':{'schema':'tw.native-span/1','after':before,
                    'steps':[r['id'] for r in report['own_results']]}}
    if proposal.get('patch'):
        meta['continuity'] = envelope(stage, [], proposal['patch'])
    last['native_scene'] = validated_native_scene(meta,last,rows[:-1],player)
    report['validation_repairs'] = native_repairs(proposal['issues'])
    return rows[before:]


def run(world, player, action, revision, *, context, provider, repeat=1, goal=False,
        plan=None, cancel=None, choices=None):
    """A failed proposal, late cancel, stale prefix or write error commits zero rows."""
    _check(cancel)
    kernel = world.kernel
    kernel.verify()
    original = kernel.records()
    if len(original)!=revision or action['kind'] not in _SEQUENCE:
        raise ValueError('场景已改变，请刷新后重选。')
    if plan and (repeat!=1 or not supported(action,repeat,False,None,plan,False)
                 or plan['steps'][0]['action']!=action):
        raise ValueError('多选行动需要重新核对。')
    with closing(FastWorld(':memory:',offline=True,mode=world.mode)) as trial:
        with trial.kernel.db:
            for event in original:
                trial.kernel.append(event)
        trial.kernel.verify()
        start = trial.view(player)
        report = _simulate(trial,player,action,revision,repeat,goal,plan,cancel,choices)
        trial.kernel.verify()
        try:
            events = _draft(trial,player,revision,start,report,context,provider,cancel)
        except NativeValidationError:
            raise
        except (ValueError,TypeError,KeyError) as exc:
            raise settlement_diagnostic(exc) from None
    _check(cancel)
    with kernel.db:
        kernel.db.execute('BEGIN IMMEDIATE')
        kernel.verify()
        if kernel.records()!=original:
            raise NativeValidationError('settlement',['stale_revision'],'native sequence stale; world unchanged')
        for event in events:
            _check(cancel)
            kernel.append(event)
        kernel.verify()
        _check(cancel)
    return report
