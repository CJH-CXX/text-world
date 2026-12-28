"""Closed TW-domain-2 mechanics: finite virtual shop/draw and timed cultivation.
No model calls or arbitrary code; every outcome derives from confirmed rules.
"""
from copy import deepcopy
from hashlib import sha256
import json
VERSION='TW-domain-2'
KINDS={'exchange','draw','training','cultivation_feedback','direct_gift'}
def _d():
    import domain_ledger as ledger
    return ledger
def _at(rows):return next((e['time'] for e in reversed(rows) if e.get('kind')=='batch'),0)
def _world(rows):return next((e['world'] for e in reversed(rows) if isinstance(e.get('world'),dict)),{})
def _entity(s,aid):return s['entities'].get(aid,{}).get('attributes',{})
def _number(a,k):return a.get(k,{}).get('value')
def _unit(a,k):return a.get(k,{}).get('value')
def _schematic_effects(seed,rows,mode):
    d=_d();d.need(isinstance(rows,list) and 2<=len(rows)<=32,'invalid closed asset effects')
    # Each reserve key is a typed escrow counter, not the player's own
    # inventory. No cap or partial payout is legal in a commerce transaction.
    net={};assets={};legs=set()
    for e in rows:
        d.need(isinstance(e,dict) and set(e)=={'target','key','amount','cap'} and e['target'] in ('balances','inventory','reserves') and e['key'] in seed[e['target']] and type(e['amount'])is int and 0<abs(e['amount'])<=d.LIMIT and e['cap'] is None,'invalid closed asset effect')
        target=e['target'];k=e['key'];n=e['amount']
        d.need((target,k) not in legs,'duplicate commerce asset leg');legs.add((target,k))
        asset=k if target=='reserves' else target+':'+k
        if target!='reserves':assets[asset]=assets.get(asset,0)+n
        net[asset]=net.get(asset,0)+n
    d.need(net and all(n==0 for n in net.values()) and assets,'asset effects must exactly conserve owner+reserve')
    d.need(all(n!=0 for n in assets.values()),'empty/circular commerce effects')
    if mode=='cost':
        d.need(all(k.startswith('balances:') and n<0 for k,n in assets.items()),'draw/commerce cost must debit virtual balance')
    elif mode=='reward':d.need(all(n>0 for n in assets.values()),'prizes must transfer funded assets from reserves')
    elif mode=='exchange':
        d.need(any(k.startswith('balances:') and n<0 for k,n in assets.items()) and any(n>0 for n in assets.values()),'exchange requires explicit debit and funded reward')
        d.need(all(n>0 or k.startswith('balances:') for k,n in assets.items()),'exchange cannot implicitly consume unrelated inventory')

def validate_reserves(seed):
    d=_d();d._accounts(seed['reserves'])
    for k,a in seed['reserves'].items():
        scope,sep,id=k.partition(':')
        d.need(sep and scope in ('inventory','balances') and id in seed[scope] and a['amount'] is not None,'reserve must be explicit finite asset escrow')

def validate_rule(seed,r):
    d=_d();t=r['trigger'];kind=t['kind']
    d.need(seed['schema'] in (VERSION,'TW-domain-3','TW-domain-4','TW-domain-5') and not r['once'],'V2 triggers are explicit repeatable mechanics')
    if kind=='exchange':
        d.need(set(t)=={'kind'},'invalid exchange trigger')
        _schematic_effects(seed,r['effects'],'exchange')
    elif kind=='draw':
        d.need(set(t)=={'kind','prizes'} and isinstance(t['prizes'],list) and 1<=len(t['prizes'])<=64,'invalid draw pool')
        _schematic_effects(seed,r['effects'],'cost')
        seen=set()
        for p in t['prizes']:
            d.need(isinstance(p,dict) and set(p)=={'id','title','weight','effects'} and d.key(p['id']) and p['id'] not in seen and d.txt(p['title']) and type(p['weight'])is int and 1<=p['weight']<=10**9,'invalid prize')
            seen.add(p['id']);_schematic_effects(seed,p['effects'],'reward')
    elif kind=='direct_gift':
        d.need(set(t)=={'kind','item','target','direct_attribute'} and d.key(t['item']) and d.key(t['target']) and t['target']!=seed['owner'] and t['target'] in seed['entities'],'gift return requires a known direct recipient')
        a=_entity(seed,t['target']);dynamic=seed['schema']=='TW-domain-5' and t['direct_attribute']=='registered_disciple'
        d.need(dynamic if seed['schema']=='TW-domain-5' else (a.get(t['direct_attribute'],{}).get('type')=='text' and _number(a,t['direct_attribute'])==seed['owner']),'gift return requires explicitly confirmed direct-disciple relationship')
        _schematic_effects(seed,r['effects'],'reward')
    elif kind=='training':
        d.need(set(t)=={'kind','actor','attribute','unit_attribute','unit','minutes','gain','cap'} and d.key(t['actor']) and t['actor']!=seed['owner'] and t['actor'] in seed['entities'] and seed['entities'][t['actor']]['kind']=='character','training actor must be actual named private entity')
        a=_entity(seed,t['actor'])
        d.need(t['attribute'] in a and a[t['attribute']]['type']=='integer' and d.integer(_number(a,t['attribute'])) and a.get(t['unit_attribute'],{}).get('type')=='text' and d.txt(t['unit'],64) and _unit(a,t['unit_attribute'])==t['unit'],'training requires explicitly confirmed known numeric cultivation unit')
        d.need(type(t['minutes'])is int and 15<=t['minutes']<=1440 and type(t['gain'])is int and 1<=t['gain']<=d.LIMIT and d.integer(t['cap']) and t['cap']>=_number(a,t['attribute']),'invalid training rate/cap')
        d.need(r['effects']==[] and r['conditions']==[],'training has no user-defined arbitrary effects')
    elif kind=='cultivation_feedback':
        d.need(set(t)=={'kind','actor','training_rule','owner_attribute','owner_unit_attribute','unit','direct_attribute','group','multiplier','cap'} and d.key(t['actor']) and t['actor']!=seed['owner'] and t['actor'] in seed['entities'] and d.key(t['training_rule']) and d.key(t['group']),'invalid feedback trigger')
        a=_entity(seed,t['actor']);own=seed['attributes']
        dynamic=seed['schema']=='TW-domain-5' and t['direct_attribute']=='registered_disciple' and t['group']==seed['discipleship_policy']['group']
        d.need(dynamic if seed['schema']=='TW-domain-5' else (a.get(t['direct_attribute'],{}).get('type')=='text' and _number(a,t['direct_attribute'])==seed['owner']),'feedback requires explicitly confirmed direct-disciple relationship')
        d.need(own.get(t['owner_attribute'],{}).get('type')=='integer' and d.integer(_number(own,t['owner_attribute'])) and own.get(t['owner_unit_attribute'],{}).get('type')=='text' and d.txt(t['unit'],64) and _unit(own,t['owner_unit_attribute'])==t['unit'],'feedback requires same known cultivation unit')
        training=next((x for x in seed['rules'] if x.get('id')==t['training_rule']),None)
        tr=training.get('trigger',{}) if isinstance(training,dict) else {}
        d.need(tr.get('kind')=='training' and tr.get('actor')==t['actor'] and tr.get('unit')==t['unit'],'feedback not linked to exact domain training rule')
        d.need(type(t['multiplier'])is int and 1<=t['multiplier']<=100 and d.integer(t['cap']) and t['cap']>=_number(own,t['owner_attribute']) and r['effects']==[],'invalid bounded feedback effect')

def _asset_changes(s,effects):
    d=_d();delta={};order=[]
    for e in effects:
        k=(e['target'],e['key'])
        if k not in delta:delta[k]=0;order.append(k)
        delta[k]+=e['amount']
    result=deepcopy(s);changes=[]
    for scope,k in order:
        n=delta[(scope,k)];v=result[scope][k]['amount'];d.need(d.integer(v),'unknown asset cannot transfer')
        after=v+n;d.need(d.integer(after),'insufficient virtual balance/finite reserve')
        result[scope][k]['amount']=after;changes.append({'target':scope,'key':k,'before':v,'after':after,'delta':n})
    return result,changes

def _draw_options(after_cost,r):
    d=_d();options=[]
    for prize in r['trigger']['prizes']:
        try:_asset_changes(after_cost,prize['effects'])
        except d.DomainError:continue
        options.append(prize)
    return options

def _sample(seed,r,index,eligible):
    d=_d();total=sum(x['weight'] for x in eligible)
    # Exact rejection sampling over 256-bit words removes modulo bias. The
    # entropy depends only on immutable seed/rule and completed draw count.
    # Request IDs, timestamps, failed draws, retry order never affect it.
    material={'seed_sha256':d.digest(seed),'rule':r['id'],'index':index,
              'eligible':[(p['id'],p['weight']) for p in eligible]}
    top=2**256-(2**256%total);nonce=0
    while True:
        proof=sha256(d.canon([material,nonce]).encode()).hexdigest();value=int(proof,16)
        if value<top:break
        nonce+=1
    ticket=value%total
    for prize in eligible:
        if ticket<prize['weight']:return prize,{'index':index,'proof':proof,'rejections':nonce,'eligible':[{'id':p['id'],'weight':p['weight']} for p in eligible],'prize':prize['id'],'title':prize['title']}
        ticket-=prize['weight']
    raise AssertionError('draw ticket outside pool')

def _receipt(s,rows,cmd,r,changes,extra=None):
    out={'revision':len(rows)+1,'rule':r['id'],'title':r['title'],'source':r['source'],'request_id':cmd['request_id'],'evidence':deepcopy(cmd['evidence']),'changes':changes,'command':deepcopy(cmd)}
    if extra:out.update(extra)
    s['receipts'].append(out)
    return s,out

def _training(s,rows,cmd,r):
    d=_d();t=r['trigger'];actor=cmd['actor'];w=_world(rows);now=_at(rows);a=_entity(s,actor)
    d.need(actor==t['actor'] and actor in rows[0]['actors'] and actor in w.get('positions',{}),'actor not authorized for domain training')
    d.need(_unit(a,t['unit_attribute'])==t['unit'],'training unit changed')
    val=_number(a,t['attribute']);d.need(d.integer(val),'unknown domain cultivation amount')
    out=deepcopy(s);active=out['active_training'].get(actor);ev=cmd['evidence']
    if ev is None:
        d.need(active is None and actor not in w.get('busy',{}) and val<t['cap'],'training unavailable/at cap')
        record={'actor':actor,'rule':r['id'],'unit':t['unit'],'attribute':t['attribute'],'started':now,'until':now+t['minutes'],'place':w['positions'][actor],'start_revision':len(rows)+1,'start_request':cmd['request_id'],'before':val}
        out['active_training'][actor]=record
        return _receipt(out,rows,cmd,r,[],{'training':{'phase':'started',**record}})
    d.need(isinstance(ev,dict) and set(ev) in ({'seq','id'},{'seq','id','cancel'}) and active and active['rule']==r['id'] and ev['seq']==active['start_revision'] and ev['id']==active['start_request'] and type(ev.get('cancel',False)) is bool,'training start evidence mismatch')
    cancel=ev.get('cancel',False)
    d.need(cancel or now>=active['until'],'real training time has not elapsed')
    # A real M9 accepted non-wait action by this NPC, or movement, prevents
    # successful domain practice. We do NOT interpret herb study as cultivation.
    interrupted=cancel or w.get('positions',{}).get(actor)!=active['place'] or actor in w.get('busy',{}) or any(
        x.get('actor')==actor and x.get('status')=='accepted' and (x.get('action') or {}).get('kind')!='wait'
        for e in rows[active['start_revision']:] if e.get('kind')=='batch' for x in e.get('results',[]))
    changes=[];growth=0;after=val
    if not interrupted:
        after=min(t['cap'],val+t['gain']);growth=after-val
        out['entities'][actor]['attributes'][t['attribute']]['value']=after
        changes=[{'target':'entity_attribute','entity':actor,'key':t['attribute'],'before':val,'after':after,'delta':growth}]
    out['active_training'].pop(actor)
    return _receipt(out,rows,cmd,r,changes,{'training':{'phase':'interrupted' if interrupted else 'completed','actor':actor,'unit':t['unit'],'attribute':t['attribute'],'started':active['started'],'completed_at':now,'before':val,'after':after,'growth':growth,'start_revision':active['start_revision']}})

def _feedback(s,rows,cmd,r):
    d=_d();t=r['trigger'];owner=s['owner'];ev=cmd['evidence']
    d.need(cmd['actor']==owner and isinstance(ev,dict) and set(ev)=={'seq','id'} and type(ev['seq'])is int and 1<=ev['seq']<=len(rows),'feedback requires actual domain training completion receipt')
    event=rows[ev['seq']-1];rec=event.get('receipt') or {};train=rec.get('training') or {}
    d.need(event.get('kind')=='domain_tx' and rec.get('request_id')==ev['id'] and rec.get('rule')==t['training_rule'] and train.get('phase')=='completed' and train.get('actor')==t['actor'] and train.get('unit')==t['unit'] and d.integer(train.get('growth')) and train['growth']>0,'no actual matching domain cultivation growth')
    pair=f'domain-training:{ev["seq"]}:{ev["id"]}'
    d.need(pair not in s['evidence_used'],'cultivation feedback already received')
    a=_entity(s,t['actor']);own=s['attributes'];v=_number(own,t['owner_attribute'])
    if s['schema']=='TW-domain-5' and t['direct_attribute']=='registered_disciple':
        from domain_disciples import bound
        direct=bound(s,t['actor'],t['group'],train.get('start_revision',0))
    else:direct=_number(a,t['direct_attribute'])==owner
    d.need(direct and _unit(own,t['owner_unit_attribute'])==t['unit'] and d.integer(v),'direct-disciple/unit confirmation lost')
    civ=next((e['civilization'] for e in reversed(rows) if 'civilization' in e),{})
    members=civ.get('groups',{}).get(t['group'],{}).get('members',{})
    old_civ=next((e['civilization'] for e in reversed(rows[:ev['seq']-1]) if 'civilization' in e),{})
    old_members=old_civ.get('groups',{}).get(t['group'],{}).get('members',{})
    d.need(owner in members and t['actor'] in members and owner in old_members and t['actor'] in old_members,'disciple not in actual assigned group at training completion and claim')
    growth=train['growth']*t['multiplier'];new=max(v,min(t['cap'],v+growth))
    d.need(new>v,'cultivation feedback cap reached')
    out=deepcopy(s);out['attributes'][t['owner_attribute']]['value']=new;out['evidence_used'].append(pair)
    changes=[{'target':'attributes','key':t['owner_attribute'],'before':v,'after':new,'delta':new-v}]
    return _receipt(out,rows,cmd,r,changes,{'feedback':{'unit':t['unit'],'multiplier':t['multiplier'],'training_gain':train['growth'],'gross':growth,'credited':new-v,'capped':growth-(new-v)}})

def transition(s,rows,cmd,r):
    d=_d();kind=r['trigger']['kind']
    if kind=='training':return _training(s,rows,cmd,r)
    d.need(cmd['actor']==s['owner'],'not domain owner')
    d._check_conditions(s,r)
    if kind=='cultivation_feedback':return _feedback(s,rows,cmd,r)
    if kind=='direct_gift':
        t=r['trigger'];a=_entity(s,t['target'])
        if s['schema']=='TW-domain-5' and t['direct_attribute']=='registered_disciple':
            from domain_disciples import bound
            direct=isinstance(cmd['evidence'],dict) and type(cmd['evidence'].get('seq'))is int and bound(s,t['target'],s['discipleship_policy']['group'],cmd['evidence']['seq'])
        else:direct=_number(a,t['direct_attribute'])==s['owner']
        d.need(direct,'recipient no longer confirmed direct disciple')
        if s['schema'] in ('TW-domain-4','TW-domain-5') and t['item'] in s['inventory']:
            from domain_gifts import return_evidence
            ident=return_evidence(s,rows,cmd['evidence'],t)
        else:
            ident=d._actual_evidence(rows,{'kind':'accepted_action','action':'give','item':t['item'],'target':t['target']},cmd['evidence'],s['owner'])
        d.need(ident not in s['evidence_used'],'same gift already returned')
        out,changes=_asset_changes(s,r['effects']);out['evidence_used'].append(ident)
        return _receipt(out,rows,cmd,r,changes,{'gift_return':{'actual_item':t['item'],'recipient':t['target']}})
    d.need(cmd['evidence'] is None,'commerce does not accept arbitrary evidence')
    after,cost=_asset_changes(s,r['effects'])
    if kind=='exchange':return _receipt(after,rows,cmd,r,cost)
    eligible=_draw_options(after,r);d.need(bool(eligible),'no funded prize in draw pool')
    index=s['draw_counts'].get(r['id'],0);prize,proof=_sample(d.seed_at(rows[0]),r,index,eligible)
    final,reward=_asset_changes(after,prize['effects']);final['draw_counts'][r['id']]=index+1
    return _receipt(final,rows,cmd,r,cost+reward,{'draw':proof})

def _stock(s,effects):
    # Number of fully funded units of the positive reward; owner funds are
    # separate. Coin prizes can be funded by explicit collected cost at draw.
    counts=[s['reserves'][e['key']]['amount']//(-e['amount']) for e in effects if e['target']=='reserves' and e['amount']<0]
    return min(counts) if counts else 0

def public_rule(s,r):
    d=_d();kind=r['trigger']['kind'];row={'id':r['id'],'title':r['title'],'trigger':kind,'claimed':False,'source':r['source']}
    if kind in ('exchange','draw'):
        row['available']=False;row['reason']='当前余额、库存或条件尚不允许'
        row['costs']=[{'key':e['key'],'amount':-e['amount'],'label':s['balances'][e['key']]['label'],'owned':s['balances'][e['key']]['amount']} for e in r['effects'] if e['target']=='balances' and e['amount']<0]
        if kind=='exchange':
            row['rewards']=[{'key':e['key'],'amount':e['amount'],'label':s[e['target']][e['key']]['label']} for e in r['effects'] if e['target'] in ('inventory','balances') and e['amount']>0]
            row['stock']=_stock(s,r['effects'])
        else:
            row['prizes']=[{'id':p['id'],'title':p['title'],'weight':p['weight'],'stock':_stock(s,p['effects'])} for p in r['trigger']['prizes']]
            row['eligible']=[]
        try:
            d._check_conditions(s,r);after,_=_asset_changes(s,r['effects'])
            row['available']=True
            if kind=='draw':
                opts=_draw_options(after,r);row['available']=bool(opts);row['eligible']=[{'id':p['id'],'weight':p['weight'],'stock':_stock(after,p['effects'])} for p in opts]
            if row['available']:row['reason']=''
            elif kind=='draw':row['reason']='没有已供给的可用奖项'
        except d.DomainError:pass
    elif kind=='training':
        row['available']=False;row['reason']='人物专属内部训练；不能由玩家代为执行'
    else:row['available']=False;row['reason']='等待可验证的实际事件凭证'
    return row
