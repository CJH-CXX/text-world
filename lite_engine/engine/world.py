"""M3 deterministic world rules. Integer minutes and minor currency units."""
from copy import deepcopy

def require(ok, reason):
    if not ok: raise ValueError(reason)

def initialize(w, actors):
    w=deepcopy(w)
    require(set(w)=={'places','edges','positions','items','accounts','organizations'},'world schema')
    require(set(w['positions'])==set(actors),'positions')
    require(all(p in w['places'] for p in w['positions'].values()),'unknown place')
    require(all(a in w['accounts'] for a in actors),'missing account')
    require(all(type(v) is int and v>=0 for v in w['accounts'].values()),'invalid balance')
    for e in w['edges']:
        require(e['from'] in w['places'] and e['to'] in w['places'] and type(e['minutes']) is int and e['minutes']>0,'edge')
    for i in w['items'].values():
        require(i['owner'] in w['accounts'] and i['holder'] in actors,'item ownership')
    for o in w['organizations'].values():
        require(o['account'] in w['accounts'] and set(o['members'])<=set(actors),'organization')
    w['busy']={}; return w

def complete(w,t):
    for a,b in list(w['busy'].items()):
        if b['until']<=t:
            w['positions'][a]=b['destination']; del w['busy'][a]

def visible_items(w,a,nearby):
    result={}
    for k,rec in w['items'].items():
        owner=rec.get('owner');holder=rec.get('holder')
        if a in (owner,holder):
            result[k]=deepcopy(rec);continue
        if holder not in nearby:continue
        offer=rec.get('offer') if isinstance(rec.get('offer'),dict) else {}
        targeted=offer.get('buyer')==a
        # Being near a person is not permission to read their bag. Only an
        # explicit public display or the offer actually addressed to the actor
        # reveals limited item facts; never copy arbitrary private metadata.
        if rec.get('public') is not True and not targeted:continue
        result[k]={f:deepcopy(rec[f]) for f in ('owner','holder','label','kind','type','public') if f in rec}
        if targeted:result[k]['offer']={f:deepcopy(offer[f]) for f in ('buyer','price') if f in offer}
        grade=rec.get('public_grade')
        if isinstance(grade,dict) and grade.get('public') is True:
            result[k]['public_grade']={f:deepcopy(grade[f]) for f in ('public','label','source_ref') if f in grade}
    return result

def view(w,a):
    p=w['positions'][a]; busy=w['busy'].get(a)
    nearby=[] if busy else [b for b,q in w['positions'].items() if q==p and b not in w['busy']]
    return deepcopy(dict(place=None if busy else p, busy=busy, routes=[] if busy else [e for e in w['edges'] if e['from']==p], nearby=nearby, balance=w['accounts'][a], items=visible_items(w,a,nearby), invitations={k:o.get('invites',{}).get(a) for k,o in w['organizations'].items() if a in o.get('invites',{})}, memberships={k:o['members'][a] for k,o in w['organizations'].items() if a in o['members']}))

FIELDS={'org_create':{'kind','organization'},'org_invite':{'kind','organization','target'},'org_join':{'kind','organization','sponsor'},'org_leave':{'kind','organization'},'org_role':{'kind','organization','target','role'},'move':{'kind','destination'},'give':{'kind','item','target'},'buy':{'kind','item','seller','price'},'offer':{'kind','item','buyer','price'},'pay':{'kind','target','amount'},'org_pay':{'kind','organization','target','amount'}}
def apply(w,a,x,t):
    k=x['kind']; require(a not in w['busy'] or k=='wait','actor in transit')
    def near(b): return b in w['positions'] and b not in w['busy'] and w['positions'][a]==w['positions'][b] and b!=a
    def transfer(src,dst,n):
        require(type(n) is int and n>0 and src!=dst and dst in w['accounts'] and w['accounts'][src]>=n,'invalid payment')
        w['accounts'][src]-=n; w['accounts'][dst]+=n
    if k=='org_create':
        name=x['organization']; require(isinstance(name,str) and 0<len(name)<=80 and name not in w['organizations'] and 'org:'+name not in w['accounts'],'invalid organization')
        w['accounts']['org:'+name]=0; w['organizations'][name]={'account':'org:'+name,'members':{a:'founder'},'invites':{}}
    elif k in ('org_invite','org_join','org_leave','org_role'):
        o=w['organizations'].get(x['organization']); require(o is not None,'unknown organization'); members=o['members']; invites=o.setdefault('invites',{})
        if k=='org_invite':
            b=x['target']; require(members.get(a)=='founder' and near(b) and b not in members,'invite permission'); invites[b]=a
        elif k=='org_join':
            require(a not in members and invites.get(a)==x['sponsor'] and members.get(x['sponsor'])=='founder','no valid invitation'); members[a]='member'; del invites[a]
        elif k=='org_leave':
            require(a in members and members[a]!='founder','cannot leave'); del members[a]
        else:
            b=x['target']; require(members.get(a)=='founder' and b in members and b!=a and x['role'] in ('member','treasurer'),'role permission'); members[b]=x['role']
    elif k=='move':
        e=next((e for e in w['edges'] if e['from']==w['positions'][a] and e['to']==x['destination']),None); require(e is not None,'no route')
        org=w['places'][x['destination']].get('organization'); require(not org or a in w['organizations'][org]['members'],'access denied')
        w['busy'][a]={'until':t+e['minutes'],'destination':x['destination']}
    elif k in ('give','offer','buy'):
        i=w['items'].get(x['item']); require(i is not None,'unknown item')
        if k=='buy':
            b=x['seller']; require(near(b) and i['owner']==b and i['holder']==b and i.get('offer')=={'buyer':a,'price':x['price']},'no matching offer'); transfer(a,b,x['price']); i.update(owner=a,holder=a); i.pop('offer',None)
        else:
            b=x['target'] if k=='give' else x['buyer']; require(near(b) and i['owner']==a and i['holder']==a,'not authorized')
            if k=='give': i.update(owner=b,holder=b); i.pop('offer',None)
            else:
                require(type(x['price']) is int and x['price']>0,'invalid price'); i['offer']={'buyer':b,'price':x['price']}
    elif k=='pay': transfer(a,x['target'],x['amount'])
    elif k=='org_pay':
        o=w['organizations'].get(x['organization']); require(o and o['members'].get(a)=='treasurer','organization permission'); transfer(o['account'],x['target'],x['amount'])
    elif k=='say': require(all(near(b) for b in x['targets']),'recipient not nearby')
