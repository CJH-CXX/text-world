"""M5: bounded experience-driven traits and directed social ties."""
from copy import deepcopy
from math import exp
TRAITS=('trust','assertiveness','cooperation','resilience')
def initial(profile):
    base=profile.get('personality',{})
    if any(k not in TRAITS or type(v) not in (int,float) or not 0<=v<=1 for k,v in base.items()): raise ValueError('invalid personality')
    return {'traits':{k:base.get(k,.5) for k in TRAITS},'ties':{},'experience':0,'at':0}
def clamp(x): return min(1.,max(0.,x))
def evolve(s, actor, other, effect, time):
    s=deepcopy(s)
    if time<s['at']: raise ValueError('time reversal')
    tie=s['ties'].setdefault(other,{'trust':.5,'affinity':.5,'interactions':0,'at':time})
    # Relationship evidence is faster than personality adaptation.
    for k in ('trust','affinity'):
        tie[k]=clamp(.5+(tie[k]-.5)*exp(-(time-tie['at'])/43200)+effect*.06)
    tie['interactions']+=1; tie['at']=time
    for k,weight in [('trust',1),('cooperation',.5),('resilience',-.25)]:
        s['traits'][k]=clamp(s['traits'][k]+effect*.002*weight)
    s['experience']+=1; s['at']=time
    return s

def settle(states, results, time):
    states=deepcopy(states)
    for r in results:
        if r['status']!='accepted': continue
        a=r['actor']; x=r['action']; k=x['kind']
        # Only objectively settled transfers create positive interaction evidence.
        if k in ('give','pay','buy','org_invite','org_join'):
            b=x.get('target',x.get('seller',x.get('sponsor')))
            if b in states and b!=a:
                states[a]=evolve(states[a],a,b,.5,time)
                states[b]=evolve(states[b],b,a,1.,time)
    return states
