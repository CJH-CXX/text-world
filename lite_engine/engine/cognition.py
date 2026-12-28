"""M2: deterministic physiology, affect and autonomous wake scheduling.
Time unit: minutes. All state changes are replayable from committed batches.
"""
from math import exp, ceil
from copy import deepcopy

def clamp(x): return max(0., min(1., x))

def initial(profile):
    return dict(at=0, hunger=.15, fatigue=.15, valence=0., arousal=.15,
                goals=deepcopy(profile.get('goals', [])), sleeping=False)

def routine_actor(root):
    """Only new, explicitly versioned story worlds opt in. Old logs replay unchanged."""
    meta=root.get('textworld_genesis') or {}
    if meta.get('daily_life')=='story-v1':
        return (meta.get('textworld') or {}).get('actor')
    return None


def advance(state, t, routine=False):
    s=deepcopy(state); dt=t-s['at']; assert dt>=0
    if not routine:
        s['hunger']=clamp(s['hunger']+dt/720)
        s['fatigue']=clamp(s['fatigue']+dt*(-1/480 if s['sleeping'] else 1/960))
    s['valence']*=exp(-dt/180); s['arousal']=.15+(s['arousal']-.15)*exp(-dt/90)
    s['at']=t; return s

def drives(s):
    d={'eat':s['hunger'], 'rest':s['fatigue']}
    for g in s['goals']:
        d['goal:'+g['id']]=clamp(g.get('importance',.5)) if not g.get('done') else 0.
    return d

def next_wake(s):
    if s['sleeping']: return s['at']+max(1,ceil(max(0,s['fatigue']-.15)*480))
    return s['at']+max(1,min(120,ceil(max(0,.65-s['hunger'])*720),ceil(max(0,.7-s['fatigue'])*960)))

def settle(s, action, status, stimulus=0.):
    s=deepcopy(s); s['valence']=max(-1.,min(1.,s['valence']+stimulus))
    s['arousal']=clamp(s['arousal']+abs(stimulus)*.4)
    if status=='accepted':
        k=action['kind']
        if k=='eat': s['hunger']=clamp(s['hunger']-.65)
        if k=='rest': s['sleeping']=True
        if k=='wake': s['sleeping']=False
        if k=='goal':
            for g in s['goals']:
                if g['id']==action['goal']: g['done']=True
    elif status=='conflict': s['valence']=max(-1.,s['valence']-.1); s['arousal']=clamp(s['arousal']+.1)
    return s
