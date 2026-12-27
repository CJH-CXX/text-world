"""TW-domain-3 explicit, finite, real M9 actor creation (no model or user prose)."""
from copy import deepcopy
import math
VERSION='TW-domain-3'
EVENT='actor_spawn'
def _d():
    import domain_ledger as d
    return d
def _time(rows):return next((e['time'] for e in reversed(rows) if e.get('kind')=='batch'),0)
def _profile(p):
    d=_d()
    d.need(isinstance(p,dict) and set(p)=={'name','occupation','aspirations','personality','values','fears','curiosity','prudence','preferences'},'invalid independent actor profile')
    d.need(d.txt(p['name'],60) and d.txt(p['occupation'],80),'actor name/occupation required')
    for k in ('aspirations','values','fears'):
        d.need(isinstance(p[k],list) and len(p[k])<=12 and all(d.txt(x,200) for x in p[k]),'invalid actor motive list')
    def trait(v):return type(v) in (int,float) and math.isfinite(v) and 0<=v<=1
    d.need(p['aspirations'] and trait(p['curiosity']) and trait(p['prudence']),'invalid actor independent goal/trait')
    d.need(isinstance(p['personality'],dict) and set(p['personality'])<={'trust','assertiveness','cooperation','resilience'} and all(trait(v) for v in p['personality'].values()),'invalid actor personality')
    d.need(isinstance(p['preferences'],dict) and set(p['preferences'])<={'security','care','curiosity','wealth','purpose'} and all(trait(v) for v in p['preferences'].values()),'invalid actor preferences')
    # No relationship, affiliation, member list, control command, access
    # permissions, knowledge, generated profile code or hidden global facts.
    from engine import social
    social.initial(p)
def validate_rule(seed,r):
    d=_d();tr=r['trigger']
    d.need(seed['schema'] in (VERSION,'TW-domain-4','TW-domain-5') and r['once'] is True and set(tr)=={'kind','profile','place','initial_inventory'},'summon must be explicitly single-use registered V3 rule')
    _profile(tr['profile']);d.need(d.key(tr['place']),'summon place must be registered ID')
    inv=tr['initial_inventory'];d.need(isinstance(inv,dict) and len(inv)<=24 and all(isinstance(k,str) and 1<=len(k)<=60 and k!='tw_merit' and type(n)is int and 0<n<=1000 for k,n in inv.items()),'summon inventory must be finite ordinary stock')
    from domain_rules_v2 import _schematic_effects
    _schematic_effects(seed,r['effects'],'cost')

def _baseline(rows):
    # Most recent actual world/civilization records, plus subsequent
    # independently verified actor_spawn events (no forged state snapshot).
    vi=next((i for i in range(len(rows)-1,-1,-1) if 'civilization' in rows[i]),None)
    wi=next((i for i in range(len(rows)-1,-1,-1) if isinstance(rows[i].get('world'),dict)),None)
    d=_d();d.need(vi is not None and wi is not None,'summon requires real civilization and spatial world')
    civ=deepcopy(rows[vi]['civilization']);world=deepcopy(rows[wi]['world']);ids=set(rows[0]['actors'])
    for i,e in enumerate(rows):
        if e.get('kind')!=EVENT:continue
        x=e['spawn'];ids.add(x['id'])
        if i>vi:
            for k,n in x['inventory'].items():civ['reserves'][x['place']][k]-=n
        if i>wi:world['positions'][x['id']]=x['place'];world['accounts'][x['id']]=0
    return ids,world,civ

def spec(s,rows,cmd,r):
    d=_d();t=r['trigger'];actor=s['owner'];d.need(cmd['actor']==actor and cmd['evidence'] is None,'summon owner/command invalid')
    ids,w,c=_baseline(rows);place=t['place'];d.need(len(ids)<200,'world actor capacity reached')
    d.need(place in w['places'] and w['positions'].get(actor)==place and actor not in w['busy'],'owner must be at configured arrival place')
    stable='spawn_'+d.digest([d.seed_at(rows[0]),r['id']])[:20]
    d.need(stable not in ids,'summon already exists')
    d.need(all(c['reserves'].get(place,{}).get(k,0)>=n for k,n in t['initial_inventory'].items()),'finite actor supply reserve exhausted')
    return {'id':stable,'profile':deepcopy(t['profile']),'place':place,'inventory':deepcopy(t['initial_inventory']),'owner':actor,'time':_time(rows),'rule':r['id'],'source':r['source']}

def transition(s,rows,cmd,r):
    d=_d();d.need(r['id'] not in s['claims'],'summon rule already used')
    d._check_conditions(s,r)
    expected=spec(s,rows,cmd,r)
    from domain_rules_v2 import _asset_changes,_receipt
    out,changes=_asset_changes(s,r['effects']);out['claims'].append(r['id'])
    # Visible receipt identifies actual new actor and location, but does not
    # expose their private motives, attributes, funds or starting inventory.
    return _receipt(out,rows,cmd,r,changes,{'spawned':{'actor_id':expected['id'],'name':expected['profile']['name'],'place':expected['place'],'source':r['source']}})

def apply_m9(state,event):
    """Deterministic M9 reducer. Never mutate the immutable root/event objects."""
    from engine import cognition,memory,social,civilization
    d=_d();x=event.get('spawn');d.need(isinstance(x,dict) and set(x)=={'id','profile','place','inventory','owner','time','rule','source'},'invalid spawn event structure')
    a=x['id'];t=x['time'];p=x['profile'];place=x['place'];owner=x['owner'];_profile(p)
    d.need(d.key(a) and a.startswith('spawn_') and a not in state['actors'] and len(state['actors'])<200 and owner in state['actors'] and t==state['time'],'invalid new actor identity/time')
    world=deepcopy(state['world']);c=deepcopy(state.get('civilization'))
    d.need(isinstance(world,dict) and isinstance(c,dict) and place in world['places'] and world['positions'].get(owner)==place and owner not in world['busy'],'invalid actor arrival state')
    inv=x['inventory'];d.need(isinstance(inv,dict) and all(k!='tw_merit' and type(n)is int and n>0 and c['reserves'].get(place,{}).get(k,0)>=n for k,n in inv.items()),'actor supply not funded')
    # Explicit paid arrival does not imply joining, loyalty or any player's
    # authority over the new person's private decisions.
    state['actors']={**deepcopy(state['actors']),a:deepcopy(p)}
    world['positions'][a]=place;world['accounts'][a]=0
    state['world']=world
    for k in ('inbox','beliefs','history','memory','cognition','social'):
        state[k]=deepcopy(state[k])
    state['inbox'][a]=[];state['beliefs'][a]={};state['history'][a]=[]
    state['memory'][a]=memory.initial()
    state['cognition'][a]=cognition.initial(p);state['cognition'][a]['at']=t
    state['social'][a]=social.initial(p);state['social'][a]['at']=t
    initial=civilization.initialize({}, {a:p}, world)
    c['people'][a]=initial['people'][a];c['people'][a]['traits_history'][0]['time']=t
    c['knowledge'][a]={};c['cash'][a]=0;c['inventories'][a]={}
    if 'progression' in c:c['progression']['records'][a]={}
    for resource,n in inv.items():
        civilization.add(c['reserves'][place],resource,-n);civilization.add(c['inventories'][a],resource,n)
    civilization.event(c,t,a,'actor_arrived',place=place)
    d.need(civilization.conservation(c)['ok'],'spawn material/currency conservation failure')
    state['civilization']=c
    # Direct actual observation of arrival, no speculation/loyalty.
    source_id='spawn:'+str(event['receipt']['revision'])
    location=world['places'][place].get('label',place)
    def observe(viewer,text):
        obs={'id':source_id,'text':text};state['inbox'][viewer].append(obs);memory.observe(state['memory'][viewer],obs,t)
    observe(a,'我现在位于'+str(location)+'，按自己的处境与目标作出决定。')
    observe(owner,str(p['name'])+'已经实际到达'+str(location)+'；尚未因此加入组织或承诺效忠。')
    return state
