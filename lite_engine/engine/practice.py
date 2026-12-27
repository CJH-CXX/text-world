"""Versioned, deterministic skill practice for newly registered worlds only.

The engine stores a private ongoing session with explicit duration and real
material consumption. On the natural scheduler completion boundary we
update only actor-owned knowledge; no invented realm or skill grant.
"""
from copy import deepcopy
import re
VERSION='TW-practice-1'
def require(ok,why):
    if not ok:raise ValueError(why)
def int_range(v,lo,hi):return type(v) is int and lo<=v<=hi
def ident(v):return isinstance(v,str) and re.fullmatch(r'[\w.-]{1,60}',v) is not None

def initialize(spec,actors,world):
    require(isinstance(spec,dict) and set(spec)=={'version','courses'} and spec['version']==VERSION,'unknown practice rule version')
    rows=spec['courses'];require(isinstance(rows,dict) and 1<=len(rows)<=64,'invalid practice courses')
    for topic,c in rows.items():
        require(ident(topic) and isinstance(c,dict) and set(c)=={'label','places','input','minimum','minutes','gain','stages'},'invalid course definition')
        require(isinstance(c['label'],str) and 1<=len(c['label'])<=100,'practice title')
        require(isinstance(c['places'],list) and 1<=len(c['places'])<=32 and len(set(c['places']))==len(c['places']) and all(p in world['places'] for p in c['places']),'course location')
        cost=c['input'];require(isinstance(cost,dict) and 1<=len(cost)<=8 and all(ident(k) and k!='tw_merit' and int_range(v,1,1000) for k,v in cost.items()),'practice must cost ordinary materials')
        require(int_range(c['minimum'],1,1000) and int_range(c['minutes'],15,240) and int_range(c['gain'],1,200),'practice threshold/duration')
        stages=c['stages'];require(isinstance(stages,list) and 1<=len(stages)<=8 and all(int_range(n,c['minimum']+1,1000) for n in stages) and stages==sorted(set(stages)),'invalid practice stages')
    return {'version':VERSION,'courses':deepcopy(rows),'active':{},'records':{a:{} for a in actors}}

def active(s,a):
    return (s.get('progression') or {}).get('active',{}).get(a)
def due_times(s):
    return [v['until'] for v in (s.get('progression') or {}).get('active',{}).values()]
def next_stage(course,level):
    return next((v for v in course['stages'] if v>level),None)
def condition(d):
    return max(d.get('hunger',0),d.get('thirst',0),d.get('safety',0))<.82

def projection(s,a,place):
    p=s.get('progression')
    if not p:return {}
    own=s['knowledge'][a];inv=s['inventories'][a];drv=s['people'][a]['drives']
    out={}
    for t,c in p['courses'].items():
        # No private or remote teacher registry: only known topics and local
        # registered courses. Rules may show the next attainable milestone.
        if t not in own or place not in c['places']:continue
        level=own[t]['understanding'];target=next_stage(c,level)
        status='ready'
        if active(s,a):status='busy'
        elif level<c['minimum']:status='prerequisite'
        elif target is None:status='mastery_limit'
        elif not condition(drv):status='body_need'
        elif any(inv.get(k,0)<n for k,n in c['input'].items()):status='materials'
        out[t]={**deepcopy(c),'understanding':level,'target':target,'status':status,
                'last':deepcopy(p['records'][a].get(t,{}))}
    return {'practice_version':VERSION,'practice_courses':out,'practice_session':deepcopy(active(s,a)),
            'practice_records':deepcopy(p['records'][a])}

def start(s,a,topic,t,place,consume):
    p=s.get('progression');require(p is not None,'practice not enabled in this world version')
    c=projection(s,a,place).get('practice_courses',{}).get(topic)
    require(c is not None and c['status']=='ready','practice prerequisites, materials, body or place unavailable')
    consume(c['input'])
    p['active'][a]={'topic':topic,'started':t,'until':t+c['minutes'],'target':c['target'],
                    'before':c['understanding'],'cost':deepcopy(c['input'])}

def cancel(s,a,t,event):
    require(active(s,a) is not None,'no ongoing practice')
    p=s['progression'];session=p['active'].pop(a);topic=session['topic']
    old=p['records'][a].get(topic,{});rec=dict(attempts=old.get('attempts',0)+1,time=t,status='cancelled',
        before=session['before'],after=s['knowledge'][a][topic]['understanding'],target=session['target'])
    p['records'][a][topic]=rec;event(s,t,a,'practice_result',topic=topic,**{k:v for k,v in rec.items() if k!='time'})

def complete(s,t,event):
    if 'progression' not in s:return
    p=s['progression']
    for a,session in list(sorted(p['active'].items())):
        if session['until']>t:continue
        topic=session['topic'];c=p['courses'][topic];k=s['knowledge'][a][topic];d=s['people'][a]['drives']
        before=k['understanding'];target=session['target']
        status='blocked';after=before
        if before>=target:status='stage_met_elsewhere' # genuine teaching may already get there
        elif condition(d):
            after=min(target,before+c['gain']);status='stage_reached' if after==target else 'progress'
            k['understanding']=after;k['confidence']=max(k['confidence'],after)
            k['last_used']=t;k['last_decay']=t
            k['sources'].append({'kind':'practice','actor':a,'time':t,'from':before,'to':after})
            k['sources']=k['sources'][-50:]
            d['purpose']=max(0,d['purpose']-.13);d['esteem']=max(0,d['esteem']-.03)
        old=p['records'][a].get(topic,{})
        rec={'attempts':old.get('attempts',0)+1,'time':t,'status':status,'before':before,'after':after,'target':target}
        p['records'][a][topic]=rec
        del p['active'][a]
        event(s,t,a,'practice_result',topic=topic,**{k:v for k,v in rec.items() if k!='time'})
