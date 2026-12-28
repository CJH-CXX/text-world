"""Versioned imported domain ledger, deterministic extensions to the M9 log.

A domain seed is confirmed before the new root is committed. Domain events
store literal typed effects, evidence references, and hashes; every replay
recomputes the result. No eval, models, arbitrary actions, or magical grants.
"""
from copy import deepcopy
from hashlib import sha256
import json,math,re
SCHEMA='TW-domain-1'
SCHEMA_V2='TW-domain-2'
SCHEMA_V3='TW-domain-3'
SCHEMA_V4='TW-domain-4'
SCHEMA_V5='TW-domain-5'
DISCIPLE_EVENT='domain_disciple'
GIFT_EVENT='domain_gift'
CONFIG_EVENT='domain_rule_config'
SPAWN_EVENT='actor_spawn'
EVENT='domain_tx'
LIMIT=10**12
class DomainError(ValueError):pass
def need(ok,msg):
    if not ok:raise DomainError(msg)
def key(v):return isinstance(v,str) and re.fullmatch(r'[A-Za-z0-9_.:-]{1,120}',v) is not None
def txt(v,maxlen=240):return isinstance(v,str) and bool(v.strip()) and len(v)<=maxlen and not any(ord(c)<32 for c in v)
def integer(v):return type(v)is int and 0<=v<=LIMIT
def scalar(v):return v is None or type(v) in (str,bool,int,float) and (type(v) not in (int,float) or math.isfinite(v))
def canon(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
def digest(v):return sha256(canon(v).encode()).hexdigest()
def _bounded_json(v,depth=0):
    if depth>16:raise DomainError('domain JSON depth exceeded')
    if isinstance(v,dict):
        need(len(v)<=512 and all(isinstance(k,str) and len(k)<=240 for k in v),'domain JSON object invalid')
        for x in v.values():_bounded_json(x,depth+1)
    elif isinstance(v,list):
        need(len(v)<=512,'domain JSON list invalid')
        for x in v:_bounded_json(x,depth+1)
    else:need(scalar(v) and (not isinstance(v,str) or len(v)<=4000),'domain JSON scalar invalid')
def _attrs(rows):
    need(isinstance(rows,dict) and len(rows)<=256,'invalid attributes')
    for k,a in rows.items():
        need(key(k) and isinstance(a,dict) and set(a)=={'label','type','value','scope'} and txt(a['label']) and a['scope'] in ('private','public'),'invalid attribute descriptor')
        v=a['value'];t=a['type']
        need(t in ('integer','number','text','boolean','json'),'invalid attribute type')
        if v is None:continue
        if t=='integer':need(type(v)is int and abs(v)<=LIMIT,'invalid integer attribute')
        elif t=='number':need(type(v) in (int,float) and math.isfinite(v) and abs(v)<=LIMIT,'invalid numeric attribute')
        elif t=='text':need(isinstance(v,str) and len(v)<=4000,'invalid textual attribute')
        elif t=='boolean':need(type(v)is bool,'invalid boolean')
        else:_bounded_json(v)
def _accounts(rows):
    need(isinstance(rows,dict) and len(rows)<=512,'invalid balances/inventory')
    for k,a in rows.items():need(key(k) and isinstance(a,dict) and set(a)=={'label','amount'} and txt(a['label']) and (a['amount'] is None or integer(a['amount'])),'invalid quantity or unknown marker')
def initialize(seed):
    base={'schema','owner','attributes','balances','inventory','entities','rules'}
    need(isinstance(seed,dict) and seed.get('schema') in (SCHEMA,SCHEMA_V2,SCHEMA_V3,SCHEMA_V4,SCHEMA_V5) and set(seed)==(base|{'reserves','gift_policy','discipleship_policy'} if seed.get('schema')==SCHEMA_V5 else base|{'reserves','gift_policy'} if seed.get('schema')==SCHEMA_V4 else base|{'reserves'} if seed.get('schema') in (SCHEMA_V2,SCHEMA_V3) else base) and key(seed['owner']),'invalid domain seed')
    if seed['schema'] in (SCHEMA_V2,SCHEMA_V3,SCHEMA_V4,SCHEMA_V5):
        import domain_rules_v2 as v2
        v2.validate_reserves(seed)
    if seed['schema'] in (SCHEMA_V4,SCHEMA_V5):
        import domain_gifts
        domain_gifts.validate_policy(seed['gift_policy'])
    if seed['schema']==SCHEMA_V5:
        from domain_disciples import validate_policy
        validate_policy(seed['discipleship_policy'],seed)
    _attrs(seed['attributes']);_accounts(seed['balances']);_accounts(seed['inventory'])
    es=seed['entities'];need(isinstance(es,dict) and len(es)<=256,'too many domain entities')
    for k,e in es.items():
        need(key(k) and isinstance(e,dict) and set(e)=={'label','kind','attributes'} and txt(e['label']) and e['kind'] in ('character','organization','location','item','other'),'invalid domain entity')
        _attrs(e['attributes'])
    rules=seed['rules'];need(isinstance(rules,list) and len(rules)<=128,'invalid domain rules')
    seen=set()
    for r in rules:
        need(isinstance(r,dict) and set(r)=={'id','title','source','trigger','conditions','effects','once'} and key(r['id']) and r['id'] not in seen and txt(r['title']) and txt(r['source'],512) and type(r['once']) is bool,'invalid/duplicate domain rule')
        seen.add(r['id']);tr=r['trigger']
        need(isinstance(tr,dict),'invalid trigger')
        if tr.get('kind')=='claim':need(set(tr)=={'kind'} and r['once'],'claim must be unique')
        elif tr.get('kind')=='accepted_action':
            if tr.get('action')=='civ_join':need(set(tr)=={'kind','action','group'} and key(tr['group']),'join requires actual group')
            elif tr.get('action')=='give':need(set(tr)=={'kind','action','item','target'} and key(tr['item']) and key(tr['target']),'gift requires actual item and target')
            else:raise DomainError('unsupported action trigger; no inferred consent')
        elif tr.get('kind')=='practice_result':need(set(tr)=={'kind','topic','group'} and isinstance(tr['topic'],str) and len(tr['topic'])<=120 and key(tr['group']),'practice trigger must specify topic and member group')
        elif seed['schema'] in (SCHEMA_V2,SCHEMA_V3,SCHEMA_V4,SCHEMA_V5) and tr.get('kind') in v2.KINDS:
            v2.validate_rule(seed,r)
        elif seed['schema'] in (SCHEMA_V3,SCHEMA_V4,SCHEMA_V5) and tr.get('kind')=='summon':
            import domain_spawn
            domain_spawn.validate_rule(seed,r)
        elif seed['schema']==SCHEMA_V5 and tr.get('kind')=='disciple_accepted':
            from domain_disciples import validate_reward
            validate_reward(seed,r)
        else:raise DomainError('unsupported domain trigger')
        extended=seed['schema'] in (SCHEMA_V2,SCHEMA_V3,SCHEMA_V4,SCHEMA_V5) and (tr.get('kind') in v2.KINDS or tr.get('kind') in ('summon','disciple_accepted'))
        need(isinstance(r['conditions'],list) and len(r['conditions'])<=16 and isinstance(r['effects'],list) and (len(r['effects'])<=32 if extended else 1<=len(r['effects'])<=16),'invalid rule limits')
        for q in r['conditions']:
            need(isinstance(q,dict) and set(q)=={'target','key','op','value'} and q['target'] in ('balances','inventory','attributes') and q['key'] in seed[q['target']] and q['op'] in ('eq','gte') and scalar(q['value']) and q['value'] is not None,'invalid rule condition')
        for e in ([] if extended else r['effects']):
            need(isinstance(e,dict) and set(e)=={'target','key','amount','cap'} and e['target'] in ('balances','inventory','attributes') and e['key'] in seed[e['target']] and type(e['amount'])is int and 0<abs(e['amount'])<=LIMIT and (e['cap'] is None or integer(e['cap'])),'invalid literal rule effect')
            if e['target']=='attributes':
                need(seed['attributes'][e['key']]['type'] in ('integer','number') and e['cap'] is not None,'bounded numeric attributes only')
    need(len(canon(seed).encode())<=524288,'domain seed too large')
    state={**deepcopy(seed),'claims':[],'evidence_used':[],'receipts':[]}
    if seed['schema'] in (SCHEMA_V2,SCHEMA_V3,SCHEMA_V4,SCHEMA_V5):state.update(draw_counts={},active_training={})
    if seed['schema'] in (SCHEMA_V4,SCHEMA_V5):state.update(gifts={},gift_accounts={},gift_counter=0,gift_receipts=[])
    if seed['schema']==SCHEMA_V5:state.update(disciple_offers={},disciple_bindings={},disciple_receipts=[],disciple_counter=0)
    return state
def validate_seed(seed):
    initialize(seed)
    return deepcopy(seed)
def seed_at(root):
    m=root.get('textworld_genesis')
    nested=m.get('portable_world',{}) if isinstance(m,dict) else {}
    low=nested.get('domain_seed') if isinstance(nested,dict) else None
    high=root.get('domain_seed')
    need(low is None or high is None,'duplicate domain seed')
    return low if low is not None else high
def _currency_check(root,state):
    if state['schema']==SCHEMA_V5:need(isinstance(root.get('world'),dict) and isinstance(root.get('civilization'),dict),'discipleship requires actual spatial civilization')
    if 'contribution' in state['balances']:
        c=root.get('civilization') or {}
        need(not any('tw_merit' in m for scope in ('inventories','reserves','stocks') for m in c.get(scope,{}).values()),'duplicate legacy contribution currency')
def attach_root(root,seed):
    need(isinstance(root,dict) and root.get('kind')=='root','invalid domain root')
    existing=seed_at(root)
    need(existing is None or existing==seed,'existing domain seed differs')
    state=initialize(seed);need(state['owner'] in root.get('actors',{}),'domain owner does not exist')
    _currency_check(root,state)
    if existing is not None:return root
    if isinstance(root.get('textworld_genesis'),dict) and isinstance(root['textworld_genesis'].get('portable_world'),dict):
        root['textworld_genesis']['portable_world']['domain_seed']=deepcopy(seed)
    else:root['domain_seed']=deepcopy(seed)
    return root
def _value(s,q):
    row=s[q['target']][q['key']]
    return row['value'] if q['target']=='attributes' else row['amount']
def _check_conditions(s,r):
    for q in r['conditions']:
        v=_value(s,q);goal=q['value'];need(v is not None,'domain condition has unknown value')
        if q['op']=='eq':need(type(v)is type(goal) and v==goal,'domain condition not met')
        else:need(type(v) in (int,float) and type(goal) in (int,float) and v>=goal,'domain numeric condition not met')
def _actual_evidence(rows,tr,ev,owner):
    if tr['kind']=='claim':
        need(ev is None,'claim has no invented evidence');return None
    need(isinstance(ev,dict) and set(ev)=={'seq','id'} and type(ev['seq'])is int and 1<=ev['seq']<=len(rows),'invalid evidence reference')
    row=rows[ev['seq']-1];need(row.get('kind')=='batch','evidence must be actual settled batch')
    if tr['kind']=='accepted_action':
        need(isinstance(ev['id'],str),'invalid action evidence ID')
        found=next((x for x in row.get('results',[]) if x.get('id')==ev['id']),None)
        need(found and found.get('status')=='accepted','action was not accepted')
        a=found['actor'];x=found['action'];need(x.get('kind')==tr['action'],'action kind mismatch')
        if tr['action']=='civ_join':
            # A resident's independent accepted join and actual resulting
            # membership, not a player's instruction or a narrative claim.
            group=tr['group'];g=(row.get('civilization') or {}).get('groups',{}).get(group)
            need(a!=owner and x.get('group')==group and g and a in g.get('members',{}) and owner in g.get('members',{}),'recruit not independently joined bound group')
            previous=next((e['civilization'] for e in reversed(rows[:ev['seq']-1]) if 'civilization' in e),{})
            need(a not in previous.get('groups',{}).get(group,{}).get('members',{}),'recruit evidence was not new')
            return f'join:{group}:{a}'
        else:
            item=tr['item'];target=tr['target'];need(a==owner and target!=owner and x.get('item')==item and x.get('target')==target,'gift not by bound owner/to specified target')
            previous=next((e['world'] for e in reversed(rows[:ev['seq']-1]) if e.get('world')), {})
            now=(row.get('world') or {}).get('items',{}).get(item,{})
            need(previous.get('items',{}).get(item,{}).get('owner')==owner and now.get('owner')==target and now.get('holder')==target,'gift did not transfer ownership')
            return f'gift:{item}:{target}'
    else:
        need(type(ev['id'])is int,'practice evidence requires event number')
        prior=next((e['civilization'].get('event_count',0) for e in reversed(rows[:ev['seq']-1]) if 'civilization' in e),0)
        found=next((x for x in (row.get('civilization') or {}).get('events',[]) if x.get('seq')==ev['id']),None)
        need(found and found.get('seq',0)>prior and found.get('kind')=='practice_result' and found.get('actor')!=owner and found.get('topic')==tr['topic'] and found.get('status') in ('progress','stage_reached') and found.get('after',0)>found.get('before',0),'no actual new nonplayer practice gain')
        members=(row.get('civilization') or {}).get('groups',{}).get(tr['group'],{}).get('members',{})
        need(owner in members and found['actor'] in members,'practice actor not an actual member of bound group')
    return f"{ev['seq']}:{ev['id']}"
def _transition(s,rows,cmd):
    need(isinstance(cmd,dict) and set(cmd)=={'actor','request_id','rule','evidence'} and key(cmd['actor']) and key(cmd['request_id']) and key(cmd['rule']),'invalid domain command/owner')
    r=next((r for r in s['rules'] if r['id']==cmd['rule']),None);need(r is not None,'unregistered rule')
    if s['schema'] in (SCHEMA_V2,SCHEMA_V3,SCHEMA_V4,SCHEMA_V5):
        import domain_rules_v2 as v2
        if r['trigger']['kind'] in v2.KINDS:return v2.transition(s,rows,cmd,r)
        if s['schema'] in (SCHEMA_V3,SCHEMA_V4,SCHEMA_V5) and r['trigger']['kind']=='summon':
            import domain_spawn
            return domain_spawn.transition(s,rows,cmd,r)
    if s['schema']==SCHEMA_V5 and r['trigger']['kind']=='disciple_accepted':
        from domain_disciples import reward
        return reward(s,rows,cmd,r)
    need(cmd['actor']==s['owner'],'invalid domain owner')
    need(not r['once'] or r['id'] not in s['claims'],'rule already claimed')
    evidence=_actual_evidence(rows,r['trigger'],cmd['evidence'],s['owner'])
    if evidence is not None:need(evidence not in s['evidence_used'],'evidence already used')
    _check_conditions(s,r)
    out=deepcopy(s);changes=[]
    for e in r['effects']:
        v=_value(out,e);need(type(v) in (int,float) and v is not None,'cannot spend/increase unknown value')
        new=v+e['amount'];cap=e['cap']
        if cap is not None and e['amount']>0:new=max(v,min(cap,new))
        need(0<=new<=LIMIT and (type(v)is not int or type(new)is int),'out of bounds/insufficient domain balance')
        if e['target']!='attributes':need(integer(new),'invalid new quantity')
        field='value' if e['target']=='attributes' else 'amount'
        out[e['target']][e['key']][field]=new
        changes.append({'target':e['target'],'key':e['key'],'before':v,'after':new,'delta':new-v})
    if r['once']:out['claims'].append(r['id'])
    if evidence is not None:out['evidence_used'].append(evidence)
    receipt={'revision':len(rows)+1,'rule':r['id'],'title':r['title'],'source':r['source'],'request_id':cmd['request_id'],'evidence':deepcopy(cmd['evidence']),'changes':changes,'command':deepcopy(cmd)}
    out['receipts'].append(receipt)
    return out,receipt
def replay(rows):
    need(isinstance(rows,list) and rows and rows[0].get('kind')=='root','invalid domain history')
    seed=seed_at(rows[0])
    if seed is None:
        need(not any(e.get('kind') in (EVENT,SPAWN_EVENT,GIFT_EVENT,CONFIG_EVENT,DISCIPLE_EVENT) or e.get('domain_gift_receipts') or e.get('domain_disciple_receipts') for e in rows[1:]),'orphan domain transaction')
        return None
    state=initialize(seed);need(state['owner'] in rows[0]['actors'],'invalid domain owner');_currency_check(rows[0],state)
    seen=set()
    for i,event in enumerate(rows[1:],1):
        if event.get('kind')=='civ_org_migration':
            rid=(event.get('command') or {}).get('request_id');need(key(rid) and rid not in seen,'duplicate domain/migration request')
            seen.add(rid);continue
        if event.get('kind')==CONFIG_EVENT:
            from rule_config.commit import replay_event
            cmd=event.get('command') or {};need(cmd.get('request_id') not in seen,'duplicate domain request')
            state=replay_event(state,rows[:i],event);seen.add(cmd['request_id']);continue
        if event.get('kind')==DISCIPLE_EVENT:
            from domain_disciples import prepare
            need(state['schema']==SCHEMA_V5 and set(event)=={'kind','version','time','command','previous','next','receipt'} and event['version']==SCHEMA_V5 and event['previous']==digest(state),'invalid disciple event/hash')
            cmd=event['command'];need(cmd.get('request_id') not in seen,'duplicate domain request')
            out,r=prepare(state,rows[:i],cmd)
            need(event['time']==r['time'] and event['receipt']==r and event['next']==digest(out),'disciple event replay mismatch')
            seen.add(cmd['request_id']);state=out;continue
        if event.get('kind')==GIFT_EVENT:
            import domain_gifts
            need(state['schema'] in (SCHEMA_V4,SCHEMA_V5) and set(event)=={'kind','version','time','command','previous','next','receipt'} and event['version']==state['schema'] and event['previous']==digest(state),'invalid gift event/hash')
            cmd=event['command'];need(cmd.get('request_id') not in seen,'duplicate domain request')
            out,r=domain_gifts.prepare(state,rows[:i],cmd)
            need(event['time']==r['time'] and event['receipt']==r and event['next']==digest(out),'gift event replay mismatch')
            seen.add(cmd['request_id']);state=out;continue
        if event.get('kind')=='batch':
            has=bool(event.get('domain_gift_receipts') or any(x.get('action',{}).get('kind')=='domain_gift_response' for x in event.get('results',[])))
            if has:
                need(state['schema'] in (SCHEMA_V4,SCHEMA_V5),'gift response outside configured world')
                import domain_gifts
                state=domain_gifts.replay_batch(state,rows[:i],event)
            if state['schema']==SCHEMA_V5:
                from domain_disciples import replay_batch
                state=replay_batch(state,rows[:i],event)
            else:need(not event.get('domain_disciple_receipts') and not any(x.get('action',{}).get('kind')=='domain_disciple_response' for x in event.get('results',[])),'disciple response outside V5')
        if event.get('kind') not in (EVENT,SPAWN_EVENT):continue
        cmd=event.get('command') or {};r=next((r for r in state['rules'] if r['id']==cmd.get('rule')),None)
        spawning=bool(r and r['trigger']['kind']=='summon')
        fields={'kind','version','time','command','previous','next','receipt'}|({'spawn'} if spawning else set())
        need(set(event)==fields and event['kind']==(SPAWN_EVENT if spawning else EVENT) and event['version']==state['schema'] and event['previous']==digest(state),'invalid domain event/hash')
        if spawning:
            import domain_spawn
            need(event['spawn']==domain_spawn.spec(state,rows[:i],cmd,r),'spawn profile/supply/identity mismatch')
        cmd=event['command'];need(cmd.get('request_id') not in seen,'duplicate domain request')
        at=next((e['time'] for e in reversed(rows[:i]) if e.get('kind')=='batch'),0)
        need(event['time']==at,'domain time mismatch')
        nxt,receipt=_transition(state,rows[:i],cmd)
        need(receipt==event['receipt'] and digest(nxt)==event['next'],'domain receipt/effect mismatch')
        seen.add(cmd['request_id']);state=nxt
    return state
def _readable_conditions(s,r):
    out=[]
    for q in r['conditions']:
        v=_value(s,q);expected=q['value']
        met=(type(v)is type(expected) and v==expected) if q['op']=='eq' else (type(v) in (int,float) and type(expected) in (int,float) and v>=expected)
        out.append({'label':s[q['target']][q['key']]['label'],'op':q['op'],'expected':expected,'current':v,'met':bool(v is not None and met)})
    return out

def _eligible_receipts(s,rows,r):
    # Discover only actual recent committed evidence; never construct a model
    # decision. Try the exact pure transition on a copy to certify availability.
    tr=r['trigger'];kind=tr['kind'];candidates=[]
    if kind=='claim':candidates=[None]
    elif kind in ('accepted_action','direct_gift'):
        action='give' if kind=='direct_gift' else tr['action']
        for i in range(len(rows)-1,max(-1,len(rows)-129),-1):
            e=rows[i]
            if e.get('kind')=='batch':
                if kind=='direct_gift' and s['schema'] in (SCHEMA_V4,SCHEMA_V5) and tr['item'] in s['inventory']:
                    candidates.extend({'seq':i+1,'id':x['offer']} for x in e.get('domain_gift_receipts',[]) if x.get('status')=='accepted' and x.get('item')==tr['item'] and x.get('target')==tr['target'])
                else:candidates.extend({'seq':i+1,'id':x['id']} for x in e.get('results',[]) if x.get('status')=='accepted' and x.get('action',{}).get('kind')==action)
    elif kind=='disciple_accepted':
        b=(s.get('disciple_bindings',{}).get(tr['target']) or {})
        if b.get('status')=='active' and b.get('group')==tr['group']:candidates.append({'seq':b['accepted_revision'],'id':b['offer']})
    elif kind=='cultivation_feedback':
        for e in reversed(rows[-128:]):
            if e.get('kind')=='domain_tx':
                r0=e.get('receipt',{});training=r0.get('training') or {}
                if r0.get('rule')==tr['training_rule'] and training.get('phase')=='completed':candidates.append({'seq':r0['revision'],'id':r0['request_id']})
    elif kind=='practice_result':
        for i in range(len(rows)-1,max(-1,len(rows)-129),-1):
            e=rows[i]
            if e.get('kind')=='batch':
                candidates.extend({'seq':i+1,'id':x['seq']} for x in (e.get('civilization') or {}).get('events',[]) if x.get('kind')=='practice_result' and x.get('topic')==tr['topic'])
    # Bounded validation. Repeated prior snapshots/invalid offers cannot
    # trigger a provider or spend anything.
    result=[];seen=set()
    for ev in candidates[:512]:
        tag=canon(ev)
        if tag in seen:continue
        seen.add(tag)
        try:
            _,rec=_transition(s,rows,{'actor':s['owner'],'request_id':'read-only-preview','rule':r['id'],'evidence':ev})
        except DomainError:continue
        changes=[]
        for x in rec['changes']:
            if x['target'] not in ('attributes','inventory','balances'):continue
            changes.append({'label':s[x['target']][x['key']]['label'],'delta':x['delta']})
        result.append({'evidence':deepcopy(ev),'changes':changes})
        if len(result)>=20:break
    return result

def view(kernel,actor):
    kernel.verify();rows=kernel.records();s=replay(rows)
    if s is None:return None
    need(actor==s['owner'],'domain belongs to another actor')
    # Owner can read own imported personal records. Other entities expose
    # only specifically public attributes and no private inventories.
    es={}
    for eid,e in s['entities'].items():
        visible={k:deepcopy(v) for k,v in e['attributes'].items() if v['scope']=='public'}
        if visible:es[eid]={'label':e['label'],'kind':e['kind'],'attributes':visible}
    if s['schema'] in (SCHEMA_V2,SCHEMA_V3,SCHEMA_V4,SCHEMA_V5):
        import domain_rules_v2 as v2
        rules=[v2.public_rule(s,r) if r['trigger']['kind'] in v2.KINDS else {'id':r['id'],'title':r['title'],'trigger':r['trigger']['kind'],'claimed':r['id'] in s['claims']} for r in s['rules']]
    else:rules=[{'id':r['id'],'title':r['title'],'trigger':r['trigger']['kind'],'claimed':r['id'] in s['claims']} for r in s['rules']]
    for row,r in zip(rules,s['rules']):
        row['source']=r['source'];row['conditions']=_readable_conditions(s,r)
        if row['trigger']=='summon':
            try:
                _,preview=_transition(s,rows,{'actor':s['owner'],'request_id':'read-only-preview','rule':r['id'],'evidence':None});row['available']=True;row['reason']='';row['arrival_preview']={k:deepcopy(preview['spawned'][k]) for k in ('name','place','source')};row['arrival_preview']['status']='not_executed';row['costs']=[{'key':e['key'],'label':s['balances'][e['key']]['label'],'amount':-e['amount'],'owned':s['balances'][e['key']]['amount']} for e in r['effects'] if e['target']=='balances' and e['amount']<0]
            except DomainError:row['available']=False;row['reason']='召唤费用、地点、次数或供给条件不满足'
        elif row['trigger'] not in ('training','exchange','draw'):
            row['eligible_evidence']=_eligible_receipts(s,rows,r);row['available']=bool(row['eligible_evidence']);row['reason']='' if row['available'] else '无可用的已结算凭证或条件未满足'
    # Training rows are private to the executing resident; only actual owner
    # feedback/commerce transactions appear in the player's receipt history.
    receipts=[r for r in s['receipts'] if r['command']['actor']==actor]
    gift_projection={}
    if s['schema'] in (SCHEMA_V4,SCHEMA_V5):
        # Pending escrow must never disappear behind terminal history pagination.
        # Select recent terminal records by actual settlement order, then retain
        # original creation order for the combined bounded owner-facing list.
        gifts=s['gifts'];pending={g['id'] for g in gifts.values() if g['status']=='pending'}
        need(len(pending)<=s['gift_policy']['max_pending'],'pending gift policy mismatch')
        recent=set();locked={}
        for r in reversed(s['gift_receipts']):
            if r['status'] not in ('accepted','rejected','cancelled'):continue
            ident=r['offer']
            need(ident in gifts and gifts[ident]['status']==r['status'],'terminal gift receipt mismatch')
            recent.add(ident)
            if len(recent)>=50:break
        for ident in pending:
            g=gifts[ident];item=g['item'];amount=g['quantity']
            need(g['sender']==actor and item in s['inventory'] and integer(s['inventory'][item]['amount']) and integer(amount) and amount>0,'invalid owner gift escrow')
            locked[item]=locked.get(item,0)+amount
        gift_projection={'gift_policy':deepcopy(s['gift_policy']),'outgoing_gifts':deepcopy([g for g in gifts.values() if g['id'] in pending or g['id'] in recent]),'gift_receipts':deepcopy(s['gift_receipts'][-30:]),'pending_gift_count':len(pending),'gift_locked_inventory':locked}
    if s['schema']==SCHEMA_V5:
        from domain_disciples import owner_view
        gift_projection.update(owner_view(s,rows))
    return {'schema':s['schema'],'owner':actor,'revision':len(rows),
        **{k:deepcopy(s[k]) for k in ('attributes','balances','inventory')},
        'entities':es,'rules':rules,
        'receipts':deepcopy(receipts[-20:]),**gift_projection}
def _apply(kernel,actor,request_id,expected_revision,rule,evidence=None,*,bound_training=False):
    """One atomic ledger event. Idempotent request ID; no reexecution of M9 evidence."""
    need(type(expected_revision)is int and expected_revision>=1,'invalid revision')
    cmd={'actor':actor,'request_id':request_id,'rule':rule,'evidence':deepcopy(evidence)}
    with kernel.db:
        kernel.db.execute('BEGIN IMMEDIATE');kernel.verify();rows=kernel.records();s=replay(rows)
        need(s is not None,'domain unavailable')
        if actor!=s['owner']:
            selected=next((r for r in s['rules'] if r['id']==rule),{})
            need(bound_training and s['schema'] in (SCHEMA_V2,SCHEMA_V3,SCHEMA_V4,SCHEMA_V5) and selected.get('trigger',{}).get('kind')=='training' and selected['trigger']['actor']==actor,'other actor not authorized')
        need(not any(r['request_id']==request_id for r in s.get('config_receipts',[])) and not any((r.get('command') or {}).get('request_id')==request_id for r in s.get('gift_receipts',[])+s.get('disciple_receipts',[])),'request ID already used for other domain transaction')
        prior=next((r for r in s['receipts'] if r['request_id']==request_id),None)
        if prior is not None:need(prior['command']==cmd,'request ID reused');return deepcopy(prior)
        need(expected_revision==len(rows),'stale domain revision')
        nxt,receipt=_transition(s,rows,cmd)
        event={'kind':EVENT,'version':s['schema'],'time':kernel.state()['time'],'command':cmd,'previous':digest(s),'next':digest(nxt),'receipt':receipt}
        selected=next(r for r in s['rules'] if r['id']==rule)
        if s['schema'] in (SCHEMA_V3,SCHEMA_V4,SCHEMA_V5) and selected['trigger']['kind']=='summon':
            import domain_spawn
            event.update(kind=SPAWN_EVENT,spawn=domain_spawn.spec(s,rows,cmd,selected))
        kernel.append(event)
        kernel.verify()
        return deepcopy(receipt)


def apply(kernel,actor,request_id,expected_revision,rule,evidence=None):
    """Player-facing bound owner transaction; cannot impersonate a resident."""
    return _apply(kernel,actor,request_id,expected_revision,rule,evidence)

def apply_actor_training(kernel,actor,request_id,expected_revision,rule,evidence=None):
    """INTERNAL actor-bound scheduler/strict recorded replay only.
    Never route this through an untrusted player/mobile actor ID. This
    function does not instruct other NPCs or bypass actual M9 elapsed time.
    Production scheduler integration remains a separate requirement.
    """
    return _apply(kernel,actor,request_id,expected_revision,rule,evidence,bound_training=True)

def replay_command(kernel,cmd,expected_revision):
    """For strict native backup's deterministic _Replay, not a client API."""
    return _apply(kernel,cmd['actor'],cmd['request_id'],expected_revision,cmd['rule'],cmd['evidence'],bound_training=True)
