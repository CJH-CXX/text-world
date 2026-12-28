"""Private standard Portable snapshot carrying a lossless, verified native event chain.
A capsule is bounded plain UTF-8 JSON (no executable data or compression).
Its verified replay must project the exact outside snapshot. All pending and
accepted domain gifts, consumed receipts, configuration, and M9 actors survive.
"""
import copy,json,tempfile
from pathlib import Path
from portable_engine import portable as P
from lite import LiteWorld
from engine.acwk import dump
from world_backup import _load,_seal,_verify_envelope,_replay

SCHEMA='textworld.runtime-replay/1'
CHUNK=400_000
KEYS={'schema','native_chunks','native_bytes','native_sha256','chain_sha256','snapshot_sha256','state_sha256','revision'}

def snapshot(world):
    from portable_runtime import _legacy_export_portable,portable_state
    p=json.loads(_legacy_export_portable(world)['content']);rows=world.kernel.records();state=world.kernel.verify();d=state.get('domain')
    orig=portable_state(world);initial=P.initial_revision(orig)
    advanced=bool(len(rows)>initial and d and (d['schema'] in ('TW-domain-2','TW-domain-3','TW-domain-4','TW-domain-5') or d.get('receipts') or d.get('config_receipts') or d.get('gift_receipts') or state.get('organization_migrations') or any(e.get('kind')=='civ_org_migration' for e in rows)))
    if not advanced:return p,rows,state,False
    p['resources']['domain_version']=d['schema'];p['resources']['domain_reserves']=copy.deepcopy(d.get('reserves',{}))
    if d['schema']=='TW-domain-5':p['resources']['discipleship_policy']=copy.deepcopy(d['discipleship_policy'])
    if d['schema'] in ('TW-domain-4','TW-domain-5'):p['resources']['gift_policy']=copy.deepcopy(d['gift_policy'])
    known_place={x['id'] for x in p['locations']}
    if d['schema'] in ('TW-domain-3','TW-domain-4','TW-domain-5'):
        p['resources']['m9_reserves']={loc:{k:n for k,n in stock.items() if k!='tw_merit'} for loc,stock in state['civilization'].get('reserves',{}).items() if loc in known_place and not state['world']['places'][loc].get('portable_unlocated')}
    p['rules']=[r for r in p['rules'] if r.get('kind')!='domain_rule']+[
        {'kind':'domain_rule','text':r['title'],'source_path':'/extensions/runtime_checkpoint/domain_rules/'+str(i),'execution':'author_configured','definition':copy.deepcopy(r)} for i,r in enumerate(d['rules'])]
    # Only actually arrived identities, never authors' future templates or
    # fabricated unlisted participants. Internal unknown locations stay null.
    known_actor={x['id'] for x in p['characters']}|{'a'}
    for aid,person in state['actors'].items():
        if aid in known_actor:continue
        loc=state['world']['positions'].get(aid);loc=loc if loc in known_place and not state['world']['places'][loc].get('portable_unlocated') else None
        p['characters'].append({'id':aid,'name':person['name'],'role':person.get('occupation'),'attributes':{},'location_id':loc,'reported_location_id':loc,
            'position_status':'runtime_confirmed' if loc else 'unknown','source_path':'/extensions/runtime_checkpoint/actual_actor_arrivals','position_evidence':[]})
    place=p['current_state']['location_id'];p['current_state']['scene_actor_ids']=['a']+[x['id'] for x in p['characters'] if place is not None and x['location_id']==place and x['id'] not in state['world'].get('busy',{})]
    rt=p['extensions']['runtime_checkpoint'];rt.update(requires_event_replay=True,**({'organization_migrations':copy.deepcopy(state['organization_migrations'])} if state.get('organization_migrations') else {}),configuration_history=copy.deepcopy(d.get('config_receipts',[])),
        gift_receipts=copy.deepcopy(d.get('gift_receipts',[])),gifts=copy.deepcopy(d.get('gifts',{})),gift_accounts=copy.deepcopy(d.get('gift_accounts',{})),gift_counter=d.get('gift_counter',0),
        **({'discipleship_policy':copy.deepcopy(d['discipleship_policy']),'disciple_offers':copy.deepcopy(d['disciple_offers']),'disciple_bindings':copy.deepcopy(d['disciple_bindings']),'disciple_receipts':copy.deepcopy(d['disciple_receipts']),'disciple_counter':d['disciple_counter']} if d['schema']=='TW-domain-5' else {}),
        domain_rules=copy.deepcopy(d['rules']),actual_actor_arrivals=[e['receipt']['spawned'] for e in rows if e.get('kind')=='actor_spawn'],domain_state_sha256=P.digest(d),
        note='必须逐事件重演内部原生链以恢复配置、暂定礼物和已结算凭证；历史原文不是新事件，不会重新发放。')
    if not P.validate(p)['ok']:raise P.PortableError('export_validation','当前先进领域交换快照字段未通过校验。')
    return p,rows,state,True

def _same_state(obj,expected):
    # Native export/import retain every event; validate in a fresh temporary
    # SQLite database, never query a private backup as an external database.
    with tempfile.TemporaryDirectory(prefix='.twportable-export-') as tmp:
        path=Path(tmp)/'checked.sqlite';_replay(path,obj);w=LiteWorld(path,offline=True,mode=obj['mode'])
        try:return w.kernel.verify()==expected
        finally:w.close()

def build_capsule_export(world):
    p,rows,state,advanced=snapshot(world)
    if advanced:
        obj=_seal(rows,world.mode);_verify_envelope(obj);native=dump(obj);raw=native.encode('utf-8')
        if len(raw)>P.MAX_BYTES or obj['chain_sha256']!=world.kernel.db.execute('SELECT hash FROM log ORDER BY seq DESC LIMIT 1').fetchone()[0]:
            raise P.PortableError('runtime_replay_size','运行事件链不适合嵌入当前可携档案或世界已发生变化；请用原生备份。')
        if not _same_state(obj,state):raise P.PortableError('runtime_replay_invalid','导出前实际事件重演与当前状态不一致。')
        p['extensions']['runtime_replay']={'schema':SCHEMA,'native_chunks':[native[i:i+CHUNK] for i in range(0,len(native),CHUNK)],'native_bytes':len(raw),'native_sha256':P.sha(raw),
            'chain_sha256':obj['chain_sha256'],'snapshot_sha256':P.digest(p),'state_sha256':P.digest(state),'revision':len(rows)}
    text=P.canonical(p);size=len(text.encode('utf-8'))
    if size>P.MAX_BYTES or not P.validate(p)['ok']:raise P.PortableError('export_validation','完整可携档案超出容量或字段校验；请使用原生备份保留实际事件链。')
    return {'content':text,'filename':'textworld-portable.json','bytes':size,'title':p['metadata'].get('title'),'revision':len(rows),'portable_replay':advanced}

def verify_capsule(root,supplied,*,cancel=None):
    if callable(cancel) and cancel():raise P.PortableError('cancelled','已取消，未创建世界。')
    cap=supplied.get('extensions',{}).get('runtime_replay')
    if not isinstance(cap,dict) or set(cap)!=KEYS or cap.get('schema')!=SCHEMA:
        raise P.PortableError('runtime_replay_missing','此运行快照缺少完整已验证事件链；请导入原生备份，不能重新初始化已领或锁定资产。')
    chunks=cap['native_chunks']
    if not isinstance(chunks,list) or not 1<=len(chunks)<=64 or not all(isinstance(x,str) and 0<len(x)<=CHUNK for x in chunks):raise P.PortableError('runtime_replay_invalid','内部事件链分片无效。')
    text=''.join(chunks);raw=text.encode('utf-8')
    if len(raw)>P.MAX_BYTES or type(cap['native_bytes'])is not int or len(raw)!=cap['native_bytes'] or P.sha(raw)!=cap['native_sha256']:raise P.PortableError('runtime_replay_invalid','内部事件链内容或哈希不一致。')
    outside=copy.deepcopy(supplied);outside['extensions'].pop('runtime_replay')
    if P.digest(outside)!=cap['snapshot_sha256'] or not outside['extensions'].get('runtime_checkpoint',{}).get('requires_event_replay'):
        raise P.PortableError('runtime_replay_invalid','外层快照与所携事件链不匹配。')
    obj=_load(text);_verify_envelope(obj)
    if obj['revision']!=cap['revision'] or obj['chain_sha256']!=cap['chain_sha256']:raise P.PortableError('runtime_replay_invalid','内部事件链版本或尾部哈希不一致。')
    root=Path(root);root.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(prefix='.twportable-replay-',dir=root) as tmp:
        path=Path(tmp)/'checked.sqlite';_replay(path,obj);w=LiteWorld(path,offline=True,mode=obj['mode'])
        try:
            expected,rows,state,advanced=snapshot(w)
            if not advanced or len(rows)!=cap['revision'] or expected!=outside or P.digest(state)!=cap['state_sha256']:
                raise P.PortableError('runtime_replay_invalid','真实重演后的配置、礼物、状态或外层快照不一致。')
        finally:w.close()
    if callable(cancel) and cancel():raise P.PortableError('cancelled','已取消，未创建世界。')
    return text,obj,state
