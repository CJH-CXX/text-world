"""Explicit V5 consensual discipleship, separate from organization membership.
All invitations and responses are replayed; no inferred consent, loyalty,
recruitment by narration, or hidden reward issuance.
"""
from copy import deepcopy
from domain_gifts import _world_at,_same,_time
VERSION='TW-domain-5';EVENT='domain_disciple';ACTION='domain_disciple_response'
STATUSES=('pending','accepted','rejected','cancelled','ended')
def _d():
    import domain_ledger as d
    return d

def validate_policy(p,seed):
    d=_d()
    d.need(isinstance(p,dict) and set(p)=={'group','max_pending','max_disciples','qualification'} and d.key(p['group']) and type(p['max_pending'])is int and 1<=p['max_pending']<=32 and type(p['max_disciples'])is int and 1<=p['max_disciples']<=64,'invalid explicit discipleship policy')
    q=p['qualification']
    d.need(isinstance(q,dict) and set(q)=={'kind','key','minimum'} and q['kind'] in ('knowledge','domain_attribute') and d.key(q['key']) and d.integer(q['minimum']) and q['minimum']>0,'invalid explicit master qualification')
    if q['kind']=='knowledge':d.need(q['minimum']<=1000,'knowledge threshold outside actual M9 range')
    else:
        a=seed.get('attributes',{}).get(q['key'],{}) if isinstance(seed.get('attributes'),dict) else {}
        d.need(isinstance(a,dict) and a.get('type') in ('integer','number') and type(a.get('value')) in (int,float),'known numeric master qualification must be confirmed')

def _membership(s,c,target):
    p=s['discipleship_policy'];owner=s['owner'];g=(c or {}).get('groups',{}).get(p['group']) or {}
    return owner!=target and g.get('founder')==owner and g.get('status')=='active' and owner in g.get('members',{}) and target in g.get('members',{})

def _eligible(s,c,w,target):
    owner=s['owner'];p=s['discipleship_policy'];q=p['qualification']
    if not _membership(s,c,target) or not _same(w,owner,target):return False
    group=c['groups'][p['group']]
    if w['positions'][owner]!=group['place']:return False
    if q['kind']=='knowledge':
        v=c.get('knowledge',{}).get(owner,{}).get(q['key'],{}).get('understanding')
    else:v=s['attributes'].get(q['key'],{}).get('value')
    return type(v) in (int,float) and v>=q['minimum']

def _base_civ(rows,t):
    """Actual prior civilization snapshot, including any verified arrivals."""
    from engine import civilization
    i=next(i for i in range(len(rows)-1,-1,-1) if isinstance(rows[i].get('civilization'),dict))
    c=deepcopy(rows[i]['civilization']);w=_world_at(rows,t)
    for e in rows[i+1:]:
        if e.get('kind')!='actor_spawn':continue
        x=e['spawn'];a=x['id'];initial=civilization.initialize({}, {a:x['profile']},w)
        c['people'][a]=initial['people'][a];c['people'][a]['traits_history'][0]['time']=x['time'];c['knowledge'][a]={};c['cash'][a]=0;c['inventories'][a]={}
        if 'progression' in c:c['progression']['records'][a]={}
        for resource,n in x['inventory'].items():
            civilization.add(c['reserves'][x['place']],resource,-n);civilization.add(c['inventories'][a],resource,n)
        civilization.event(c,x['time'],a,'actor_arrived',place=x['place'])
    civilization.advance(c,t)
    return c,w

def prepare(s,rows,cmd):
    d=_d();d.need(s['schema']==VERSION and isinstance(cmd,dict) and cmd.get('actor')==s['owner'] and d.key(cmd.get('request_id')),'invalid owner or discipleship version')
    t=_time(rows);owner=s['owner'];out=deepcopy(s);op=cmd.get('operation')
    if op=='invite':
        d.need(set(cmd)=={'actor','request_id','operation','target'} and d.key(cmd['target']),'invalid disciple invitation')
        target=cmd['target'];c,w=_base_civ(rows,t)
        d.need(_eligible(s,c,w,target),'owner qualification/group membership and verified same scene required')
        p=s['discipleship_policy'];offers=s['disciple_offers'];active=s['disciple_bindings']
        d.need(target not in active,'disciple relationship already registered, cannot force or rebind')
        previous=[g for g in offers.values() if g['target']==target]
        d.need(not any(g['status']=='pending' for g in previous),'already pending invitation')
        d.need(len(previous)<3 and (not previous or t>=previous[-1].get('settled_time',t)+1440),'respect prior rejection/cancellation; retry cooldown or limit')
        pending=sum(g['status']=='pending' for g in offers.values())
        d.need(pending<p['max_pending'] and pending+sum(g['status']=='active' for g in active.values())<p['max_disciples'],'disciple capacity reached')
        out['disciple_counter']+=1
        ident='disciple_'+d.digest([d.seed_at(rows[0]),out['disciple_counter'],owner,target,p['group']])[:24]
        g={'id':ident,'master':owner,'target':target,'group':p['group'],'status':'pending','time':t,'revision':len(rows)+1}
        out['disciple_offers'][ident]=g
    elif op=='cancel':
        d.need(set(cmd)=={'actor','request_id','operation','offer'} and d.key(cmd['offer']),'invalid disciple cancellation')
        g=out['disciple_offers'].get(cmd['offer'])
        d.need(g and g['status']=='pending' and g['master']==owner,'invitation not pending')
        g['status']='cancelled';g['settled_time']=t
    else:raise d.DomainError('owner cannot respond on behalf of another actor')
    r={'schema':'TW-disciple-command-1','offer':g['id'],'master':owner,'target':g['target'],'group':g['group'],'status':g['status'],'time':t,'revision':len(rows)+1,'command':deepcopy(cmd)}
    out['disciple_receipts'].append(r)
    return out,r

def answer(s,a,x,t,w,c,frozen_w,frozen_c,seq):
    d=_d()
    d.need(s['schema']==VERSION and set(x)=={'kind','offer','accept'} and x['kind']==ACTION and d.key(x['offer']) and type(x['accept'])is bool,'invalid explicit response')
    out=deepcopy(s);g=out['disciple_offers'].get(x['offer']);owner=s['owner']
    d.need(g and g['status']=='pending' and g['target']==a and a!=owner,'response must come from actual addressed actor')
    d.need(_eligible(s,frozen_c,frozen_w,a) and _eligible(s,c,w,a),'disciple response qualification/group or locality changed')
    d.need(a not in out['disciple_bindings'],'already registered disciple')
    g['status']='accepted' if x['accept'] else 'rejected';g['settled_time']=t
    if x['accept']:
        out['disciple_bindings'][a]={'master':owner,'target':a,'group':g['group'],'offer':g['id'],'status':'active','accepted_revision':seq,'accepted_time':t}
    r={'schema':'TW-disciple-response-1','offer':g['id'],'master':owner,'target':a,'group':g['group'],'status':g['status'],'time':t,'revision':seq}
    out['disciple_receipts'].append(r)
    return out,r

def reconcile(s,c,t,seq):
    # The actual independent group departure or dissolution ends the
    # confirmed direct relationship. Rejoining alone cannot restore it.
    out=deepcopy(s);rs=[]
    for a,b in out['disciple_bindings'].items():
        if b['status']=='active' and not _membership(out,c,a):
            b['status']='ended';b['ended_revision']=seq;b['ended_time']=t
            g=out['disciple_offers'][b['offer']];g['status']='ended';g['settled_time']=t
            r={'schema':'TW-disciple-response-1','offer':b['offer'],'master':s['owner'],'target':a,'group':b['group'],'status':'ended','time':t,'revision':seq}
            out['disciple_receipts'].append(r);rs.append(r)
    return out,rs

def replay_batch(s,rows,row):
    from engine import world,civilization
    d=_d();t=row['time'];seq=len(rows)+1
    # If no response was accepted, the only possible ledger effect is
    # ending membership from the actual final organization state.
    actual=[r for r in row.get('results',[]) if r.get('status')=='accepted' and r.get('action',{}).get('kind')==ACTION]
    out=s;rs=[]
    if actual:
        c,w=_base_civ(rows,t);fc=deepcopy(c);fw=deepcopy(w)
        for r in row.get('results',[]):
            if r['status']!='accepted':continue
            a=r['actor'];x=r['action'];kind=x['kind']
            if kind==ACTION:
                out,z=answer(out,a,x,t,w,c,fw,fc,seq);rs.append(z)
            elif kind in civilization.FIELDS:civilization.apply(c,a,x,t,w)
            elif kind=='move':world.apply(w,a,x,t)
    out,ended=reconcile(out,row.get('civilization',{}),t,seq);rs+=ended
    d.need(rs==row.get('domain_disciple_receipts',[]),'disciple batch receipt mismatch')
    return out

def packet(s,a,w,c):
    if not isinstance(s,dict) or s.get('schema')!=VERSION:return {}
    incoming=[{k:g[k] for k in ('id','master','group')} for g in s['disciple_offers'].values() if g['status']=='pending' and g['target']==a and _eligible(s,c,w,a)]
    own=[deepcopy(b) for b in s['disciple_bindings'].values() if a in (b['master'],b['target'])]
    return {'disciple_inbox':incoming,'own_disciple_bindings':own}

def _observe(state,r):
    from engine import memory
    messages={'pending':('已提出收徒邀请，对方尚未作出决定。','收到实际收徒邀请；有权接受或拒绝。'),'cancelled':('已取消待回应收徒邀请。','对方取消了收徒邀请。'),'accepted':('对方已自主接受，师徒关系实际登记。并不等于效忠或好感。','你已自主接受师徒关系；仍独立决定自己的行为。'),'rejected':('对方拒绝收徒邀请，未登记师徒关系。','你已拒绝收徒邀请。'),'ended':('实际组织关系终止，师徒登记失效。','实际组织关系终止，师徒登记失效。')}
    sid='disciple:'+str(r['revision'])+':'+r['offer']
    for a,msg in zip((r['master'],r['target']),messages[r['status']]):
        obs={'id':sid,'text':msg};state['inbox'][a].append(obs);memory.observe(state['memory'][a],obs,r['time'])
def observe(state,event):_observe(state,event['receipt'])
def observe_responses(state,event):
    for r in event.get('domain_disciple_receipts',[]):_observe(state,r)

def execute(kernel,actor,request_id,expected_revision,operation,*,target=None,offer=None):
    d=_d();d.need(type(expected_revision)is int and expected_revision>=1,'invalid revision')
    cmd={'actor':actor,'request_id':request_id,'operation':operation}
    if operation=='invite':cmd['target']=target
    elif operation=='cancel':cmd['offer']=offer
    else:raise d.DomainError('owner cannot accept on behalf of NPC')
    return replay_command(kernel,cmd,expected_revision)

def replay_command(kernel,cmd,expected_revision):
    d=_d()
    with kernel.db:
        kernel.db.execute('BEGIN IMMEDIATE');kernel.verify();rows=kernel.records();s=d.replay(rows)
        d.need(s is not None and s['schema']==VERSION and cmd.get('actor')==s['owner'],'discipleship unavailable')
        rid=cmd.get('request_id');d.need(not any(r.get('request_id')==rid for r in s.get('config_receipts',[])+s['receipts']) and not any((r.get('command') or {}).get('request_id')==rid for r in s.get('gift_receipts',[])),'request ID already used')
        prior=next((r for r in s['disciple_receipts'] if (r.get('command') or {}).get('request_id')==rid),None)
        if prior:d.need(prior['command']==cmd,'request ID reused');return deepcopy(prior)
        d.need(expected_revision==len(rows),'stale revision')
        out,r=prepare(s,rows,cmd)
        kernel.append({'kind':EVENT,'version':VERSION,'time':r['time'],'command':deepcopy(cmd),'previous':d.digest(s),'next':d.digest(out),'receipt':r})
        kernel.verify();return deepcopy(r)

def bound(s,target,group,seq=None):
    b=s.get('disciple_bindings',{}).get(target) or {}
    return b.get('status')=='active' and b.get('master')==s['owner'] and b.get('group')==group and (seq is None or b['accepted_revision']<seq)

def validate_reward(seed,r):
    d=_d();t=r['trigger'];p=seed['discipleship_policy']
    d.need(r['once'] is True and set(t)=={'kind','target','group'} and d.key(t['target']) and t['target']!=seed['owner'] and t['group']==p['group'],'reward requires explicitly bound actual disciple/group')
    from domain_rules_v2 import _schematic_effects
    _schematic_effects(seed,r['effects'],'reward')

def reward(s,rows,cmd,r):
    d=_d();t=r['trigger'];ev=cmd['evidence'];owner=s['owner']
    d.need(cmd['actor']==owner and r['id'] not in s['claims'] and bound(s,t['target'],t['group']),'disciple not actually registered or reward already claimed')
    d.need(isinstance(ev,dict) and set(ev)=={'seq','id'} and type(ev['seq'])is int and 1<ev['seq']<=len(rows) and d.key(ev['id']),'actual acceptance evidence required')
    actual=next((x for x in rows[ev['seq']-1].get('domain_disciple_receipts',[]) if x['status']=='accepted' and x['offer']==ev['id'] and x['target']==t['target'] and x['master']==owner and x['group']==t['group']),None)
    b=s['disciple_bindings'][t['target']]
    d.need(actual and b['offer']==ev['id'] and b['accepted_revision']==ev['seq'],'no actual matching acceptance')
    canonical='disciple:'+t['group']+':'+t['target']
    d.need(canonical not in s['evidence_used'],'accepted disciple reward already claimed')
    d._check_conditions(s,r)
    from domain_rules_v2 import _asset_changes,_receipt
    out,changes=_asset_changes(s,r['effects']);out['claims'].append(r['id']);out['evidence_used'].append(canonical)
    return _receipt(out,rows,cmd,r,changes,{'disciple_reward':{'offer':ev['id'],'target':t['target'],'group':t['group']}})

def owner_view(s,rows):
    pending=[g for g in s['disciple_offers'].values() if g['status']=='pending']
    recent=[g for g in s['disciple_offers'].values() if g['status']!='pending'][-50:]
    c,w=_base_civ(rows,_time(rows));eligible=[]
    for a in sorted(w['positions']):
        if not _eligible(s,c,w,a):continue
        try:prepare(s,rows,{'actor':s['owner'],'request_id':'read-only-preview','operation':'invite','target':a})
        except _d().DomainError:continue
        eligible.append(a)
    return {'eligible_disciple_targets':eligible,'discipleship_policy':deepcopy(s['discipleship_policy']),'disciple_offers':deepcopy(pending+recent),'disciple_bindings':deepcopy(s['disciple_bindings']),'disciple_receipts':deepcopy(s['disciple_receipts'][-30:])}
