"""V4 actual player offer escrow and independently accepted M9 responses.
No fictitious narrative transfers. Gift accounting remains separate from
native item ownership; only the recipient's private packet carries the offer.
"""
from copy import deepcopy
VERSION='TW-domain-4'
EVENT='domain_gift'
ACTION='domain_gift_response'
def _d():
    import domain_ledger as d
    return d
def validate_policy(policy):
    d=_d();d.need(isinstance(policy,dict) and set(policy)=={'max_pending','max_quantity'} and type(policy['max_pending'])is int and 1<=policy['max_pending']<=32 and type(policy['max_quantity'])is int and 1<=policy['max_quantity']<=1000,'invalid explicit domain gift policy')
def _world_at(rows,t=None):
    from engine import world
    i=next(i for i in range(len(rows)-1,-1,-1) if isinstance(rows[i].get('world'),dict))
    w=deepcopy(rows[i]['world'])
    for e in rows[i+1:]:
        if e.get('kind')=='actor_spawn':
            x=e['spawn'];w['positions'][x['id']]=x['place'];w['accounts'][x['id']]=0
    if t is not None:world.complete(w,t)
    return w
def _time(rows):return next((r['time'] for r in reversed(rows) if r.get('kind')=='batch'),0)
def _same(w,a,b):
    return a!=b and a in w['positions'] and b in w['positions'] and a not in w['busy'] and b not in w['busy'] and w['positions'][a]==w['positions'][b]
def _total(s,item):
    d=_d();v=s['inventory'][item]['amount'];d.need(d.integer(v),'unknown gift inventory')
    return v+sum(g['quantity'] for g in s['gifts'].values() if g['item']==item and g['status']=='pending')+sum(v.get(item,{}).get('amount',0) for v in s['gift_accounts'].values())
def _check_conserved(prior,out,item):
    _d().need(_total(prior,item)==_total(out,item),'domain gift not conserved')
def prepare(s,rows,cmd):
    """Pure invitation/cancel transaction; actor fixed by trusted owner binding."""
    d=_d();d.need(s['schema'] in (VERSION,'TW-domain-5') and isinstance(cmd,dict) and d.key(cmd.get('request_id')) and cmd.get('actor')==s['owner'],'invalid gift owner/version')
    actor=cmd['actor'];op=cmd.get('operation');t=_time(rows);w=_world_at(rows)
    out=deepcopy(s)
    if op=='invite':
        d.need(set(cmd)=={'actor','request_id','operation','target','item','quantity'} and d.key(cmd['target']) and d.key(cmd['item']) and type(cmd['quantity'])is int and 1<=cmd['quantity']<=s['gift_policy']['max_quantity'],'invalid gift invitation')
        target=cmd['target'];item=cmd['item'];n=cmd['quantity']
        d.need(_same(w,actor,target),'gift recipient not actually nearby')
        d.need(sum(g['status']=='pending' for g in s['gifts'].values())<s['gift_policy']['max_pending'],'too many pending gifts')
        v=s['inventory'].get(item,{}).get('amount');d.need(d.integer(v) and v>=n,'known available gift inventory insufficient')
        ident='gift_'+d.digest([d.seed_at(rows[0]),s['gift_counter']+1,actor,target,item])[:24]
        d.need(ident not in s['gifts'],'gift already exists')
        out['gift_counter']+=1;out['inventory'][item]['amount']-=n
        g={'id':ident,'sender':actor,'target':target,'item':item,'label':s['inventory'][item]['label'],'quantity':n,'status':'pending','created_revision':len(rows)+1,'time':t}
        out['gifts'][ident]=g
    elif op=='cancel':
        d.need(set(cmd)=={'actor','request_id','operation','offer'} and d.key(cmd['offer']),'invalid gift cancellation')
        ident=cmd['offer'];g=out['gifts'].get(ident)
        d.need(g and g['sender']==actor and g['status']=='pending','gift unavailable or already settled')
        item=g['item'];n=g['quantity'];g['status']='cancelled';out['inventory'][item]['amount']+=n
    else:raise d.DomainError('unknown gift operation')
    _check_conserved(s,out,g['item'])
    receipt={'schema':'TW-gift-receipt-1','revision':len(rows)+1,'time':t,'offer':g['id'],'sender':actor,'target':g['target'],'item':g['item'],'label':g['label'],'quantity':g['quantity'],'status':g['status'],'command':deepcopy(cmd)}
    out['gift_receipts'].append(receipt)
    return out,receipt

def answer(s,actor,x,time,live_world,frozen_world):
    """Pure batch-local response for the actual recipient actor only."""
    d=_d();d.need(s['schema'] in (VERSION,'TW-domain-5') and set(x)=={'kind','offer','accept'} and x['kind']==ACTION and d.key(x['offer']) and type(x['accept'])is bool,'invalid gift response')
    out=deepcopy(s);g=out['gifts'].get(x['offer'])
    d.need(g and g['status']=='pending' and g['target']==actor and actor!=s['owner'],'gift not addressed to responding actor')
    d.need(_same(frozen_world,g['sender'],actor) and _same(live_world,g['sender'],actor),'gift response requires actual same scene')
    item=g['item'];n=g['quantity']
    if x['accept']:
        account=out['gift_accounts'].setdefault(actor,{})
        row=account.setdefault(item,{'label':g['label'],'amount':0});row['amount']+=n
        d.need(d.integer(row['amount']),'gift recipient capacity')
        g['status']='accepted'
    else:
        out['inventory'][item]['amount']+=n;g['status']='rejected'
    _check_conserved(s,out,item)
    receipt={'schema':'TW-gift-response-1','offer':g['id'],'sender':g['sender'],'target':actor,'item':item,'label':g['label'],'quantity':n,'status':g['status'],'time':time}
    out['gift_receipts'].append(receipt)
    return out,receipt

def replay_batch(s,rows,row):
    """Redo response validation and asset transfer in recorded actor order."""
    d=_d();from engine import world
    out=s;receipts=[];w=_world_at(rows,row['time']);frozen=deepcopy(w)
    for r in row.get('results',[]):
        x=r.get('action',{});a=r['actor'];k=x.get('kind')
        if r.get('status')!='accepted':continue
        if k==ACTION:
            out,receipt=answer(out,a,x,row['time'],w,frozen);receipts.append(receipt)
        elif k=='move':world.apply(w,a,x,row['time'])
    d.need(row.get('domain_gift_receipts',[])==receipts,'gift batch receipt mismatch')
    return out

def observe(state,event):
    """Actual receipt on the M9 ledger becomes only participants' memories."""
    from engine import memory
    r=event['receipt'];sid='gift:'+str(r['revision'])
    if r['status']=='pending':
        text=f"收到一份实际待回应的赠礼邀请：{r['label']} ×{r['quantity']}；可以自行接受或拒绝，尚未转移。"
        recipients=((r['target'],text),(r['sender'],f"已提出赠礼邀请：{r['label']} ×{r['quantity']}，本人库存已锁定，等待对方决定。"))
    else:
        recipients=((r['sender'],f"已取消赠礼邀请，{r['label']} ×{r['quantity']}已解绑。"),(r['target'],'此前的赠礼邀请已经取消。'))
    for a,words in recipients:
        state['inbox'][a].append({'id':sid,'text':words})
        memory.observe(state['memory'][a],{'id':sid,'text':words},event['time'])

def packet(s,a,w):
    # No owner wallet, other pending gifts, private recipient assets, or raw
    # portable archive is visible to the wrong actor.
    if not isinstance(s,dict) or s.get('schema') not in (VERSION,'TW-domain-5'):return {}
    incoming=[]
    for g in s['gifts'].values():
        if g['status']=='pending' and g['target']==a and _same(w,g['sender'],a):
            incoming.append({k:deepcopy(g[k]) for k in ('id','sender','label','quantity')})
    return {'gift_inbox':incoming,'domain_received_assets':deepcopy(s['gift_accounts'].get(a,{}))}

def execute(kernel,actor,request_id,expected_revision,operation,*,target=None,item=None,quantity=None,offer=None):
    """Player owner-only invite/cancel. No player accept operation exists."""
    d=_d();d.need(type(expected_revision)is int and expected_revision>=1,'invalid gift revision')
    cmd={'actor':actor,'request_id':request_id,'operation':operation}
    if operation=='invite':cmd.update(target=target,item=item,quantity=quantity)
    elif operation=='cancel':cmd.update(offer=offer)
    else:raise d.DomainError('player cannot respond on behalf of recipient')
    return replay_command(kernel,cmd,expected_revision)
def replay_command(kernel,cmd,expected_revision):
    d=_d()
    with kernel.db:
        kernel.db.execute('BEGIN IMMEDIATE');kernel.verify();rows=kernel.records();s=d.replay(rows)
        d.need(s is not None and s['schema'] in (VERSION,'TW-domain-5') and cmd.get('actor')==s['owner'],'domain gifts unavailable/other owner')
        d.need(not any(r['request_id']==cmd.get('request_id') for r in s.get('config_receipts',[])+s['receipts']+[(r.get('command') or {}) for r in s.get('disciple_receipts',[]) if r.get('command')]),'request ID already used for other domain transaction')
        prior=next((r for r in s['gift_receipts'] if (r.get('command') or {}).get('request_id')==cmd.get('request_id')),None)
        if prior:d.need(prior['command']==cmd,'request ID reused');return deepcopy(prior)
        d.need(expected_revision==len(rows),'stale gift revision')
        out,r=prepare(s,rows,cmd)
        kernel.append({'kind':EVENT,'version':s['schema'],'time':_time(rows),'command':deepcopy(cmd),'previous':d.digest(s),'next':d.digest(out),'receipt':r})
        kernel.verify()
        return deepcopy(r)

def return_evidence(s,rows,ev,trigger):
    """Only actual accepted response, never an invitation, rejection or fiction.
    Match one canonical reward per recipient + item, even across split/repeated gifts.
    """
    d=_d();d.need(isinstance(ev,dict) and set(ev)=={'seq','id'} and type(ev['seq'])is int and 1<ev['seq']<=len(rows) and d.key(ev['id']),'invalid accepted domain gift evidence')
    row=rows[ev['seq']-1]
    d.need(row.get('kind')=='batch','gift not accepted in actual batch')
    match=next((r for r in row.get('domain_gift_receipts',[]) if r['offer']==ev['id'] and r['status']=='accepted' and r['sender']==s['owner'] and r['target']==trigger['target'] and r['item']==trigger['item']),None)
    d.need(match is not None,'no matching actual accepted domain gift receipt')
    return f"gift:{trigger['item']}:{trigger['target']}"

def observe_responses(state,event):
    """Participants learn the actual outcome, not another owner's account."""
    from engine import memory
    for r in event.get('domain_gift_receipts',[]):
        sid='gift-response:'+r['offer'];item=f"{r['label']} ×{r['quantity']}"
        messages=(('已实际接受，物品已转移：','你已接受并取得：') if r['status']=='accepted' else ('对方已拒绝，锁定库存恢复：','你已拒绝赠礼，未取得：'))
        for a,msg in ((r['sender'],messages[0]+item),(r['target'],messages[1]+item)):
            obs={'id':sid,'text':msg};state['inbox'][a].append(obs);memory.observe(state['memory'][a],obs,event['time'])
