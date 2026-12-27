"""Transactional external import and history bridge. Original native backup unchanged.
The only persistent copy of an imported archive is the validated root of that
world's SQLite event log; deletion/export therefore already share its boundary.
"""
import copy,hashlib,json,os,tempfile,time,uuid,threading
from pathlib import Path
from lite import LiteWorld
from portable_engine import portable as P
from portable_engine.natural_import import parse_natural,NaturalImportError
from domain_ledger import replay as replay_domain
from save_publish import seal_sqlite,publish_new,PublishError

_LOCK=threading.RLock()
_PLANS={}
_EXPIRES=30*60
_MAX_PREVIEWS=3

def _send(events,stage,current=None,total=None):
    if events is None:return
    # Explicit stage only; counts are actual completed segments, not estimates.
    try:
        if hasattr(events,'send'):
            msg={'schema':'tw.mobile.stream/1','type':'phase','stage':stage}
            if type(current)is int:msg['completed']=current
            if type(total)is int:msg['total']=total
            events.send(msg)
        elif callable(events):events(stage,current,total)
    except Exception:pass

def _cancelled(events):
    return bool(events is not None and hasattr(events,'cancelled') and events.cancelled())

def _rootkey(root):return str(Path(root).resolve())

def _native(data):
    return P.parse(data)['source_type']=='native'

def _store(root,plan,source_digest):
    token=uuid.uuid4().hex
    with _LOCK:
        now=time.monotonic()
        for t,v in list(_PLANS.items()):
            if now-v['created']>_EXPIRES:_PLANS.pop(t,None)
        while len(_PLANS)>=_MAX_PREVIEWS:_PLANS.pop(next(iter(_PLANS)))
        _PLANS[token]={'root':_rootkey(root),'plan':copy.deepcopy(plan),'source_digest':source_digest,'created':now}
    return token

def _add_natural_archive(portable,archive):
    value=copy.deepcopy(portable);history=value['historical_archive']
    for row in archive:
        src=row['source'];text=row['text']
        text_hash=hashlib.sha256(text.encode('utf-8')).hexdigest()
        if text_hash!=src['sha256']:raise P.PortableError('source_integrity','原文章节来源校验失败。')
        history['entries'].append({'id':'raw_'+text_hash[:16]+'_'+str(src['start']),
            'chapter':row['number'],'title':row['title'],'kind':'original','text':text,
            'known_to':[],'source_path':'/source_document/source_text','source':src})
    if archive:history['kind']='mixed' if any(x['kind']!='original' for x in history['entries']) else 'original'
    return value

def preview(root,content,kind='external_json',*,archive=None,provider=None,events=None):
    """Preview with exact immutable plan, not a caller-controlled confirm payload."""
    _send(events,'reading')
    if _cancelled(events):raise P.PortableError('cancelled','已取消，原有世界未修改。')
    try:parsed=P.parse(content,'auto')
    except P.PortableError as exc:
        if kind!='natural' or exc.code!='unrecognized_json':raise
        document,raw,source_hash,size=P._decode(content,'auto')
        parsed={'source_type':'natural','source_format':'json_text','source_digest':source_hash,'source_bytes':size,'canonical_sha256':P.digest(document),'document':document,'content_text':raw}
    initial={k:parsed[k] for k in ('source_type','source_format','source_digest')}
    def stages(migrate='done',validate='done'):
        return [{'id':'read','status':'done'},{'id':'parse','status':'done'},{'id':'migrate','status':migrate},{'id':'validate','status':validate}]
    def blocked(msg,fields=None,uses_model=False,override=None):
        return {**initial,**(override or {}),'can_confirm':False,'requires_input':True,'requires_confirmation':True,
            'missing_fields':fields or [msg],'warnings':[msg],'uses_model':uses_model,'stages':stages('blocked','blocked')}
    if parsed['source_type']=='native':
        if kind!='native_backup':raise P.PortableError('native_required','这是原生备份，请使用原生存档恢复，不能绕过哈希与事件链校验。')
        from world_backup import _load,_verify_envelope,_replay
        _send(events,'parsing');obj=_load(content);_verify_envelope(obj)
        _send(events,'validating')
        root=Path(root);root.mkdir(exist_ok=True,parents=True)
        with tempfile.TemporaryDirectory(prefix='.twnative-preview-',dir=root) as tmp:
            stage=Path(tmp)/'checked.sqlite';_replay(stage,obj)
            checked=LiteWorld(stage,offline=True,mode=obj['mode'])
            try:verified=checked.kernel.verify()
            finally:checked.close()
        if _cancelled(events):raise P.PortableError('cancelled','已取消，原有世界未修改。')
        first=obj['events'][0]['event'];meta=first['textworld_genesis'];ext=meta.get('portable_world');player=first['actors']['a'];current={}
        archive_count=None;counts={'original':None,'summary_only':None,'missing':None,'unknown':None}
        if ext:
            current=copy.deepcopy(ext['portable']['current_state']);counts=P._hist_counts(ext['portable']);count=counts['original']
            archive_count=len(ext['portable']['historical_archive']['entries'])
        else:count=None
        location=verified['world']['positions']['a'];loc=verified['world']['places'][location]
        if not loc.get('portable_unlocated'):current['location']=loc.get('label','位置待确认')
        current['elapsed_minutes']=verified['time']
        current['has_post_import_events']=bool(ext and obj['revision']>P.initial_revision(ext['portable']))
        people=[{'name':v.get('name',k),'role':v.get('occupation')} for k,v in verified['actors'].items() if k!='a'][:8]
        token=_store(root,{'native_content':content,'native_sha256':obj['sha256']},initial['source_digest'])
        _send(events,'ready')
        return {**initial,'can_confirm':True,'requires_input':False,'requires_confirmation':True,'stages':stages('skipped','done'),'token':token,'title':meta['title'],
            'player_name':player.get('name'),'player':player.get('name'),'actor_count':len(first['actors']),'character_count':len(first['actors']),
            'chapter_count':count,'current':current,'current_scene':current.get('location'),'history_count':archive_count,'history_counts':counts,'major_people':people,
            'revision':obj['revision'],'mode':obj['mode'],'warnings':['已通过原生哈希及实际临时事件重放验证。'],'uses_model':False}
    if kind=='native_backup':raise P.PortableError('native_format','所选文件不是原生 TextWorld 备份；请选择外部 JSON 或自然语言导入。')
    _send(events,'parsing')
    natural=None
    if kind=='natural':
        if provider is None:
            return blocked('原始文件已读取，尚未调用模型。',['明确启用 DeepSeek 语义解析'],override={'source_type':'natural'})
        raw=parsed.get('content_text',content)
        natural=parse_natural(raw,provider,phase=lambda s,i,t:_send(events,s,i,t),cancel=lambda:_cancelled(events))
        parsed=P.parse(natural['draft'])
    elif parsed['source_type']=='natural':
        return blocked('原文保留在所选文件，未虚构角色或创建存档。',['请选择自然语言导入或提供结构化世界 JSON'])
    elif kind!='external_json':
        raise P.PortableError('import_mode','未知导入模式。')
    _send(events,'mapping')
    normalized=P.normalize(parsed)
    if natural is not None:normalized=_add_natural_archive(normalized,natural['archive'])
    if P.requires_event_replay(normalized):
        if kind!='external_json' or archive is not None or natural is not None:
            raise P.PortableError('runtime_replay_mode','带运行事件链的可携带存档请直接使用外部JSON导入，不能合并新原文或重新语义提取。')
        from portable_runtime_replay import verify_capsule
        _send(events,'validating');native,obj,state=verify_capsule(root,parsed['document'],cancel=lambda:_cancelled(events))
        dto={**P._preview_info(normalized,parsed),**initial,'requires_confirmation':True}
        token=_store(root,{'native_content':native,'native_sha256':obj['sha256'],'portable_replay':True},initial['source_digest'])
        _send(events,'ready')
        return {**dto,'token':token,'can_confirm':True,'requires_input':False,'portable_replay':True,
            'chapter_count':dto['history_counts']['original'],'character_count':len(state['actors']),'actor_count':len(state['actors']),
            'player':dto['player_name'],'current_scene':dto['current'].get('location'),'revision':obj['revision'],'mode':obj['mode'],
            'warnings':dto['warnings']+['已逐事件重演校验完整内部因果链；待回应赠礼继续保持锁定，不会自动执行或重复扣发。'],'stages':stages()}
    if archive is not None:
        # Independent, source-verified private original chapter evidence.
        from portable_engine import merge_archive
        normalized=merge_archive(normalized,archive)
    dto={**P._preview_info(normalized,parsed),**initial,'requires_confirmation':True}
    if natural is not None:
        dto['uses_model']=True;dto['source_type']='natural';dto['warnings']+=natural['uncertainties']
    _send(events,'validating')
    if _cancelled(events):raise P.PortableError('cancelled','已取消，原有世界未修改。')
    try:plan=P.compile(normalized)
    except P.PortableError as exc:
        return {**dto,'can_confirm':False,'requires_input':True,'error_code':exc.code,
            'missing_fields':[str(exc)],'warnings':dto['warnings']+[str(exc)],'stages':stages('done','blocked')}
    if natural is not None and not natural['can_confirm']:
        return {**dto,'can_confirm':False,'requires_input':True,'missing_fields':['主角或当前地点缺少能核实的原文依据'],'stages':stages('done','blocked')}
    token=_store(root,plan,initial['source_digest']);_send(events,'ready')
    return {**dto,'token':token,'can_confirm':True,'requires_input':False,
        'chapter_count':dto['history_counts']['original'],'character_count':dto['actor_count'],
        'player':dto['player_name'],'current_scene':dto['current'].get('location'),
        'plan_sha256':plan['plan_sha256'],'warnings':dto['warnings']+plan.get('warnings',[])[:4],'stages':stages()}

def confirm(root,token,*,confirmed=False,mode='ultra',source_digest=None,events=None):
    if confirmed is not True:raise P.PortableError('confirmation_required','请先确认迁移预览。')
    root=Path(root);root.mkdir(exist_ok=True,parents=True)
    if mode not in ('ultra','multi'):raise P.PortableError('mode','世界运行模式无效。')
    with _LOCK:
        v=_PLANS.get(token)
        if not v or v['root']!=_rootkey(root) or time.monotonic()-v['created']>_EXPIRES:
            raise P.PortableError('expired','迁移预览已失效，请重新读取原文件。')
        if source_digest!=v['source_digest']:raise P.PortableError('source_changed','确认的原文件与迁移预览不一致。')
        # Serialized confirm avoids duplicate imports on concurrent taps.
        if _cancelled(events):raise P.PortableError('cancelled','已取消，原有世界未修改。')
        _send(events,'importing')
        if 'native_content' in v['plan']:
            from world_backup import import_world
            if _cancelled(events):raise P.PortableError('cancelled','已取消，原有世界未修改。')
            result=import_world(root,v['plan']['native_content'],cancel=lambda:_cancelled(events))
            _PLANS.pop(token,None)
            if hasattr(events,'phase'):events.phase('world_created',revision=result['revision'],world=result['id'])
            else:_send(events,'world_created')
            return {**result,'status':'imported','native_backup':True,'portable_replay':bool(v['plan'].get('portable_replay'))}
        td=tempfile.TemporaryDirectory(prefix='.twportable-import-',dir=root)
        pub=None
        try:
            stage=Path(td.name)/'world.sqlite'
            w=LiteWorld(stage,offline=True,mode=mode)
            try:
                out=P.initialize(w,v['plan'],confirmed=True)
                w.kernel.verify()
                tip=seal_sqlite(w.kernel.db)
                if tip[0]!=out['revision']:raise P.PortableError('sqlite_tip','迁移后的事件游标不一致。')
            finally:w.close()
            if _cancelled(events):raise P.PortableError('cancelled','已取消，原有世界未修改。')
            from world_delete import is_blocked
            try:
                pub=publish_new(stage,root,blocked=lambda identifier:is_blocked(root,identifier),
                                cancel=lambda:_cancelled(events),preferred='rename_noreplace',
                                allow_reservation=True,expected_tip=tip)
            except PublishError as exc:
                raise P.PortableError(exc.code,str(exc)) from None
            identifier=pub['id']
            _PLANS.pop(token,None)
        finally:
            try:td.cleanup()
            except OSError:
                if pub is None:raise
                pub['warnings'].append('已保存完整新世界，隐藏暂存文件暂未清理。')
        if hasattr(events,'phase'):events.phase('world_created',revision=out['revision'],world=identifier)
        else:_send(events,'world_created')
        return {**out,'id':identifier,'mode':mode,'status':'imported','no_replay_of_source_history':True,'publication_warnings':pub['warnings']}

def portable_state(world):
    root=world.kernel.record_at(1) if hasattr(world.kernel,'record_at') else world.kernel.records()[0]
    ext=root.get('textworld_genesis',{}).get('portable_world')
    if not isinstance(ext,dict):return None
    P.verify_root_extension(ext)
    return copy.deepcopy(ext['portable'])

def history(world,offset=0,limit=20):
    p=portable_state(world)
    if p is None:raise P.PortableError('not_portable','该世界没有外部历史档案。')
    return P.history_page(p,offset,limit)

def _legacy_export_portable(world):
    """Exchange protocol: reflect actual current domain balances and state.
    For lossless post-import M9 event replay use the native backup mode instead.
    """
    p=portable_state(world)
    if p is None:raise P.PortableError('not_portable','该世界尚无独立领域交换档案；请导出原生备份。')
    records=world.kernel.records();state=world.kernel.verify();d=replay_domain(records)
    initial=P.initial_revision(p)
    # A pristine migrated world round-trips its original canonical facts exactly,
    # including the original evidence binding. Do not alter it gratuitously.
    if len(records)==initial:
        content=P.canonical(p)
        return {'content':content,'filename':'textworld-portable.json','bytes':len(content.encode('utf-8')),'title':p['metadata'].get('title'),'revision':len(records)}
    # This is a new user-confirmed exchange snapshot, not a statement that
    # the current gameplay fields still match the original external file.
    p['metadata']['provenance']='runtime_export'
    if d:
        for target,rows in (('balances',p['resources']['balances']),('inventory',p['inventory'])):
            for item in rows:
                val=d[target].get(item['id'])
                if item['owner']=='a' and val and type(val.get('amount'))is int:
                    item['quantity']=val['amount'];item['quantity_state']='known'
                    if target=='inventory' and type(item.get('reserved_quantity'))is int:item['reserved_quantity']=min(item['reserved_quantity'],val['amount'])
        for name in list(p['player']['attributes']):
            key=name if P.IDENT.fullmatch(name) else P._id('attr',name)
            if key in d['attributes']:p['player']['attributes'][name]=copy.deepcopy(d['attributes'][key]['value'])
        for sys in p['systems']:
            for name in list(sys.get('attributes',{})):
                key='system_'+name if P.IDENT.fullmatch(name) and len(name)<=65 else P._id('system_attr',name)
                if key in d['attributes']:sys['attributes'][name]=copy.deepcopy(d['attributes'][key]['value'])
            currency=sys.get('currency_id')
            if currency in d['balances'] and isinstance(sys.get('attributes'),dict):
                if 'contribution_points' in sys['attributes']:sys['attributes']['contribution_points']=d['balances'][currency]['amount']
    # Current location/scene reflects real M9 positions. Internal unlocated
    # placeholders are not external geographical facts.
    w=state['world'];place=w['positions']['a']
    if w['places'][place].get('portable_unlocated') is not True and place in {x['id'] for x in p['locations']}:
        p['player']['location_id']=place;p['current_state']['location_id']=place;p['current_state']['location']=w['places'][place]['label']
        ids=['a']
        for char in p['characters']:
            loc=w['positions'].get(char['id'])
            if loc and loc in {x['id'] for x in p['locations']}:
                char['location_id']=loc
                if loc==place:ids.append(char['id'])
        p['current_state']['scene_actor_ids']=ids
    p['current_state']['elapsed_minutes_since_import']=p['current_state'].get('elapsed_minutes_since_import',0)+state['time']
    # Preserve the earlier decision list as history, not as live choices after
    # a new explicit player action. Open story threads are retained.
    own_action=any(row.get('actor')=='a' and row.get('status')=='accepted'
       for e in records[initial:] if e.get('kind')=='batch' for row in e.get('results',[]))
    if own_action:
        older=p['extensions'].setdefault('previous_checkpoint_pending',[])
        older.extend(copy.deepcopy(x) for x in p['pending_events'] if x.get('kind')=='pending_choice')
        p['pending_events']=[x for x in p['pending_events'] if x.get('kind')!='pending_choice']
        p['current_state']['continuation_instruction']='继续最新已结算场景，旧存档待选已归档；未执行的开放事件仍由实际行动决定。'
    from engine.narrative import collect as narrative_collect
    latest=narrative_collect(world.kernel,mode='actor',actor='a',after=initial,through=len(records))
    p['extensions']['runtime_checkpoint']={'schema':'textworld.runtime-checkpoint/1','revision':len(records),
        'domain_receipts':copy.deepcopy(d['receipts']) if d else [],
        'actual_visible_post_import_facts':copy.deepcopy(latest),
        'note':'这是交换快照。完整后续M9事件链、NPC暂态和已结算动作复现请使用原生备份；未把导入前历史当作本轮事件。'}
    content=P.canonical(p)
    if not P.validate(p)['ok']:raise P.PortableError('export_validation','当前交换档案字段未通过校验。')
    return {'content':content,'filename':'textworld-portable.json','bytes':len(content.encode('utf-8')),'title':p['metadata'].get('title'),'revision':len(records)}


def export_portable(world):
    from portable_runtime_replay import build_capsule_export
    return build_capsule_export(world)
