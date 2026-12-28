"""Explicit confirmation, append-only versioned domain configuration event.

Live execution and deterministic backup replay use the same pure transition.
Only a validated *portable* root is supported by this writer. No model calls,
rewritten root/state hash, automatic author confirmation or resource minting.
"""
from copy import deepcopy
from hashlib import sha256
import domain_ledger as ledger
from engine.acwk import dump
from .preview import _derive,_base_response,_assets,SCHEMA,ConfigError

EVENT='domain_rule_config'
EVENT_VERSION='textworld.domain-rule-config-event/1'
CMD={'actor','request_id','expected_revision','draft','candidate','confirmed'}

def _need(ok,msg):ledger.need(ok,msg)
def _chain_tip(rows):
    prev=''
    for row in rows:prev=sha256((prev+dump(row)).encode()).hexdigest()
    return (len(rows),prev)

def _project(rows):
    # Only the actual world/civilization/actor fields required by candidate
    # reference verification, including previously verified V3 actor arrivals.
    from domain_spawn import _baseline
    ids,world,civ=_baseline(rows)
    return {'actors':{a:None for a in ids},'world':world,'civilization':civ}

def _supported_root(rows):
    m=rows[0].get('textworld_genesis',{})
    # Native export sanitizes unused model-provider accounting for other
    # genesis classes. A portable root is stable byte-for-byte across replay;
    # never bind a candidate to a root which would be rewritten on export.
    _need(isinstance(m.get('portable_world'),dict) and 'model_initialization' not in m,'configuration commit requires a verified portable root')

def _transition(s,rows,cmd):
    _need(isinstance(cmd,dict) and set(cmd)==CMD and cmd.get('confirmed') is True and ledger.key(cmd.get('request_id')) and cmd.get('actor')==s['owner'],'explicit owner confirmation and unique request required')
    _need(type(cmd['expected_revision'])is int and cmd['expected_revision']==len(rows),'stale configuration revision')
    _supported_root(rows)
    rid=cmd['request_id']
    _need(not any(r['request_id']==rid for r in s['receipts']) and not any(r['request_id']==rid for r in s.get('config_receipts',[])) and not any((r.get('command') or {}).get('request_id')==rid for r in s.get('gift_receipts',[])+s.get('disciple_receipts',[])),'configuration request id already used')
    try:r=_derive(_project(rows),rows,s,_chain_tip(rows),cmd['actor'],len(rows),cmd['draft'],_base_response())
    except (ConfigError,ValueError,TypeError,KeyError,AttributeError,OverflowError,RecursionError):raise ledger.DomainError('configuration candidate failed deterministic validation') from None
    c=r.get('candidate');_need(r.get('ready_for_confirmation') is True and isinstance(c,dict) and c==cmd['candidate'],'configuration candidate stale, altered or incomplete')
    out=deepcopy(s)
    old_schema=s['schema'];new_schema=c['target_schema']
    if old_schema!=new_schema:
        _need((old_schema,new_schema) in {('TW-domain-1','TW-domain-2'),('TW-domain-1','TW-domain-3'),('TW-domain-2','TW-domain-3'),('TW-domain-1','TW-domain-4'),('TW-domain-2','TW-domain-4'),('TW-domain-3','TW-domain-4'),('TW-domain-1','TW-domain-5'),('TW-domain-2','TW-domain-5'),('TW-domain-3','TW-domain-5'),('TW-domain-4','TW-domain-5')},'unsupported configuration schema transition')
        out['schema']=new_schema
        # Introduce new audit fields only in this event, preserving every
        # previous V1 event digest and every existing V2/V3 receipt/counter.
        out.setdefault('reserves',{});out.setdefault('draw_counts',{});out.setdefault('active_training',{})
    _need(out['schema'] in ('TW-domain-2','TW-domain-3','TW-domain-4','TW-domain-5'),'configuration unsupported schema')
    if old_schema!='TW-domain-4' and new_schema=='TW-domain-4':
        _need(c['operation']=='enable_gifts' and c.get('rule') is None,'V4 requires explicit gift policy')
        out.update(gifts={},gift_accounts={},gift_counter=0,gift_receipts=[])
    if c['operation']=='enable_discipleship':
        _need(old_schema!='TW-domain-5' and new_schema=='TW-domain-5' and c.get('rule') is None and not c['funding_transfers'] and not c['reserves'],'V5 requires an explicit unfunded policy confirmation')
        # No existing history becomes a new acceptance. V1–3 expressly
        # authorize gift limits in this same confirmed candidate; V4 preserves
        # all gift offers/accounts/counters, including locked pending assets.
        if old_schema!='TW-domain-4':
            _need('gift_policy' not in s and 'gifts' not in s,'unexpected legacy gift state')
            out.update(gift_policy=deepcopy(c['gift_policy']),gifts={},gift_accounts={},gift_counter=0,gift_receipts=[])
        else:
            _need(s['gift_policy']==c['gift_policy'],'V4 gift policy must remain unchanged')
        out.update(discipleship_policy=deepcopy(c['discipleship_policy']),disciple_offers={},disciple_bindings={},disciple_receipts=[],disciple_counter=0)
        base={k:deepcopy(out[k]) for k in ('schema','owner','attributes','balances','inventory','entities','rules','reserves','gift_policy','discipleship_policy')}
        ledger.validate_seed(base)
        receipt={'revision':len(rows)+1,'request_id':rid,'actor':cmd['actor'],'operation':c['operation'],'rule_id':'discipleship_policy','candidate_sha256':c['candidate_sha256'],'command_sha256':ledger.digest(cmd),'source_id':c['source_id'],'source_digest':c['source_digest'],'from_schema':old_schema,'to_schema':new_schema,'previous_rule_sha256':None,'new_rule_sha256':ledger.digest(out['discipleship_policy']),'changes':[]}
        out.setdefault('config_receipts',[]).append(receipt);return out,receipt
    if c['operation'] in ('enable_gifts','amend_gift_policy'):
        old=deepcopy(s.get('gift_policy'));out['gift_policy']=deepcopy(c['gift_policy'])
        base={k:deepcopy(out[k]) for k in ('schema','owner','attributes','balances','inventory','entities','rules','reserves','gift_policy')}
        if out['schema']=='TW-domain-5':base['discipleship_policy']=deepcopy(out['discipleship_policy'])
        ledger.validate_seed(base)
        receipt={'revision':len(rows)+1,'request_id':rid,'actor':cmd['actor'],'operation':c['operation'],'rule_id':'gift_policy','candidate_sha256':c['candidate_sha256'],'command_sha256':ledger.digest(cmd),'source_id':c['source_id'],'source_digest':c['source_digest'],'from_schema':old_schema,'to_schema':new_schema,'previous_rule_sha256':ledger.digest(old) if old is not None else None,'new_rule_sha256':ledger.digest(out['gift_policy']),'changes':[]}
        out.setdefault('config_receipts',[]).append(receipt);return out,receipt
    assets=_assets(s,rows);changes=[]
    for item in c['reserves']:
        key=item['asset']
        if key not in out['reserves']:out['reserves'][key]={'label':assets[key]['label']+'专用储备','amount':0}
    for f in c['funding_transfers']:
        asset=f['asset'];scope,k=asset.split(':',1);q=f['quantity'];account=out[scope][k];reserve=out['reserves'][asset]
        _need(ledger.integer(q) and q>0 and account['amount']==f['owner_before'] and reserve['amount']==f['reserve_before'] and assets[asset]['fundable']>=q,'configuration funding mismatch or reserved asset')
        total=account['amount']+reserve['amount'];account['amount']-=q;reserve['amount']+=q
        _need(ledger.integer(account['amount']) and ledger.integer(reserve['amount']) and account['amount']==f['owner_after'] and reserve['amount']==f['reserve_after'] and account['amount']+reserve['amount']==total,'configuration funding violates asset conservation')
        changes.extend([{'target':scope,'key':k,'before':f['owner_before'],'after':f['owner_after'],'delta':-q},{'target':'reserves','key':asset,'before':f['reserve_before'],'after':f['reserve_after'],'delta':q}])
    _need(all(out['reserves'][x['asset']]['amount']==x['after_funding'] for x in c['reserves']),'configuration reserve projection mismatch')
    rule=c['rule'];old=next((x for x in s['rules'] if x['id']==rule['id']),None)
    if old is None:_need(c['operation']=='add','invalid new rule operation')
    else:
        _need(c['operation']=='replace_unexecuted' and rule['id'] not in s['claims'] and not any(x['rule']==rule['id'] for x in s['receipts']) and not any(x.get('rule')==rule['id'] for x in s.get('active_training',{}).values()),'cannot rewrite previously used rule or evidence')
    out['rules']=[x for x in out['rules'] if old is None or x['id']!=old['id']]+[deepcopy(rule)]
    base={k:deepcopy(out[k]) for k in ('schema','owner','attributes','balances','inventory','entities','rules','reserves')}
    if out['schema'] in ('TW-domain-4','TW-domain-5'):base['gift_policy']=deepcopy(out['gift_policy'])
    if out['schema']=='TW-domain-5':base['discipleship_policy']=deepcopy(out['discipleship_policy'])
    ledger.validate_seed(base)
    # Preserve existing receipt history, consumed evidence, draw indices and
    # independent active training. Config receipts are distinct from reward
    # receipts; only actual resource transfers are represented in changes.
    receipt={'revision':len(rows)+1,'request_id':rid,'actor':cmd['actor'],'operation':c['operation'],'rule_id':rule['id'],'candidate_sha256':c['candidate_sha256'],
             'command_sha256':ledger.digest(cmd),'source_id':c['source_id'],'source_digest':c['source_digest'],'from_schema':old_schema,'to_schema':new_schema,
             'previous_rule_sha256':ledger.digest(old) if old is not None else None,'new_rule_sha256':ledger.digest(rule),'changes':changes}
    out.setdefault('config_receipts',[]).append(receipt)
    return out,receipt

def replay_event(s,rows_before,event):
    """Pure replay hook; rejects altered evidence, previous/next hash, time,
    source/draft/candidate, rule usage or funding. No SQLite/model writes."""
    _need(isinstance(event,dict) and set(event)=={'kind','version','time','command','previous','next','receipt'} and event.get('kind')==EVENT and event.get('version')==EVENT_VERSION,'invalid configuration event schema')
    _need(event['previous']==ledger.digest(s),'configuration previous state hash mismatch')
    at=next((e['time'] for e in reversed(rows_before) if e.get('kind')=='batch'),0)
    _need(type(event['time']) is int and event['time']==at,'configuration world time mismatch')
    out,receipt=_transition(s,rows_before,event['command'])
    _need(event['receipt']==receipt and event['next']==ledger.digest(out),'configuration receipt or next state mismatch')
    return out

def commit_rule(kernel,actor,request_id,expected_revision,draft,candidate,*,confirmed=False):
    """Commit one author-confirmed configuration transaction. Caller MUST
    bind actor and author confirmation to trusted local UI/session, not model
    output. This function is not itself an authentication/confirmation UI."""
    _need(confirmed is True and ledger.key(actor) and ledger.key(request_id) and type(expected_revision)is int and expected_revision>=1,'explicit author confirmation required')
    _need(isinstance(candidate,dict) and candidate.get('schema')==SCHEMA,'complete candidate required')
    cmd={'actor':actor,'request_id':request_id,'expected_revision':expected_revision,'draft':deepcopy(draft),'candidate':deepcopy(candidate),'confirmed':True}
    # Bounded author form before reserving a write transaction. Full pure
    # derivation validates it again using the state at the exact revision.
    from .preview import _bounded
    _bounded(draft);_bounded(candidate)
    _need(len(ledger.canon(cmd).encode())<=256*1024,'configuration command too large')
    with kernel.db:
        kernel.db.execute('BEGIN IMMEDIATE')
        state=kernel.verify();rows=kernel.records();s=state.get('domain')
        _need(isinstance(s,dict) and actor==s['owner'],'configuration owner/domain mismatch')
        prior=next((x for x in s.get('config_receipts',[]) if x['request_id']==request_id),None)
        if prior is not None:
            _need(prior['command_sha256']==ledger.digest(cmd),'configuration request id reused for different command')
            return deepcopy(prior)
        _need(not any(x['request_id']==request_id for x in s['receipts']) and not any((x.get('command') or {}).get('request_id')==request_id for x in s.get('gift_receipts',[])+s.get('disciple_receipts',[])),'request id already used for a domain settlement/gift/disciple')
        _need(expected_revision==len(rows),'stale configuration revision')
        nxt,receipt=_transition(s,rows,cmd)
        event={'kind':EVENT,'version':EVENT_VERSION,'time':state['time'],'command':cmd,'previous':ledger.digest(s),'next':ledger.digest(nxt),'receipt':receipt}
        kernel.append(event)
        verified=kernel.verify();_need(verified['domain']==nxt,'committed configuration state mismatch')
        return deepcopy(receipt)

def replay_command(kernel,cmd,expected_revision):
    _need(isinstance(cmd,dict) and set(cmd)==CMD and cmd['expected_revision']==expected_revision and cmd['confirmed'] is True,'invalid replay configuration command')
    return commit_rule(kernel,cmd['actor'],cmd['request_id'],expected_revision,cmd['draft'],cmd['candidate'],confirmed=True)
