"""Bounded author editing. Pending suggestions have no effect until confirmed.
Author notes and revised presentation are distinct from the immutable kernel.
No arbitrary code, historical rewriting, hidden NPC access or resource grants.
"""
from contextlib import closing
from pathlib import Path
import json,re,sqlite3,threading,uuid
from engine import narrative
from intent import action_catalogue,materialize

_LOCK=threading.RLock()
_KINDS={'direction','setting','title','rewrite','act'}
_NOTES={'direction','setting'}
_NOTE_LIMIT=8
_MAX_TEXT=600
_STATUS_LABEL={'pending':'待确认','executing':'处理中','confirmed':'已确认','undone':'已撤销','failed':'未完成'}

def need(ok,why):
    if not ok:raise ValueError(why)


# Only host-owned ANE reason codes are translated. Never expose model text,
# raw exceptions or credentials as a supposed rewrite error.
_REWRITE_REASONS={
    'provider_cancelled':'已停止本次改写；原文已保留',
    'provider_stream_cancelled':'已停止本次改写；原文已保留',
    'provider_timeout':'改写模型响应超时，未完成审核；原文已保留',
    'provider_network':'改写时网络连接失败；原文已保留',
    'provider_stream_interrupted':'改写的流式响应中断，未完成审核；原文已保留',
    'provider_stream_incomplete':'改写的流式响应不完整，未完成审核；原文已保留',
    'provider_stream_disconnect':'改写时连接中断，未完成审核；原文已保留',
    'provider_stream_error':'改写的模型响应中断；原文已保留',
    'provider_stream_format':'改写的流式回执格式不完整；原文已保留',
    'provider_stream_mismatch':'改写流式正文与最终回执不一致；原文已保留',
    'provider_format':'改写模型回执格式无效；原文已保留',
    'provider_format_or_empty':'改写模型没有给出可用的完整回执；原文已保留',
    'provider_invalid_finish':'改写模型没有正常结束；原文已保留',
    'provider_truncated':'改写达到模型输出上限，未完成审核；原文已保留',
    'provider_filtered':'改写响应被服务过滤；原文已保留',
    'provider_empty':'改写没有收到可用正文；原文已保留',
    'provider_budget':'改写请求超出已设置的模型费用预算；原文已保留',
    'input_budget':'改写素材超出本次允许的输入范围；原文已保留',
    'review_budget':'改写未完成独立审核；原文已保留',
    'provider_auth':'改写服务密钥验证失败；原文已保留',
    'provider_balance':'改写服务余额不足；原文已保留',
    'provider_forbidden':'改写服务拒绝访问；原文已保留',
    'provider_model_missing':'改写模型不可用；原文已保留',
    'provider_rate_limit':'改写服务请求过于频繁；原文已保留',
    'provider_bad_request':'改写服务拒绝本次请求；原文已保留',
    'provider_unavailable':'改写服务暂不可用；原文已保留',
    'provider_http':'改写服务返回 HTTP 错误；原文已保留',
    'local_presentation_failure':'本机改写处理失败；原文已保留',
    'no_new_facts':'当前没有足够的已确认正文素材可供改写；原文已保留',
    'source_changed':'正文来源或世界进度已经变化，请重新预览；原文已保留',
    'partial_factual_completion':'改写只有部分段落通过事实检查，未完成完整审核；原文已保留',
    'review_rejected':'改写未通过独立事实审核；原文已保留',
    'source_ref':'改写出现未确认的事实引用；原文已保留',
    'draft_shape':'改写正文结构无效；原文已保留',
    'paragraph_shape':'改写段落结构无效；原文已保留',
    'review_shape':'独立审核回执结构无效；原文已保留',
}
class _RewriteFailure(ValueError):
    def __init__(self,reason):
        self.reason=reason if isinstance(reason,str) and reason in _REWRITE_REASONS else 'review_rejected'
        super().__init__(_REWRITE_REASONS[self.reason])

def _checked_rewrite(reviewed,p):
    if not isinstance(reviewed,dict):raise _RewriteFailure('provider_format')
    if reviewed.get('literary_status') not in ('reviewed','verified'):
        reason='provider_cancelled' if reviewed.get('stream_cancelled') is True else (
            reviewed.get('stream_error') or reviewed.get('literary_reason'))
        raise _RewriteFailure(reason)
    if reviewed.get('through')!=p['target_revision'] or reviewed.get('source_hash')!=p['target_source']:
        raise _RewriteFailure('source_changed')
    if not isinstance(reviewed.get('text'),str) or not 0<len(reviewed['text'].strip())<=20000:
        raise _RewriteFailure('provider_empty')
    return reviewed


def _id(value):
    need(isinstance(value,str) and re.fullmatch(r'[A-Za-z0-9_-]{1,80}',value) is not None,'世界编辑编号无效')
    return value

def _token(value):
    need(isinstance(value,str) and re.fullmatch(r'[a-f0-9]{32}',value) is not None,'编辑预览编号无效')
    return value

def _path(root):return Path(root)/'world_editor.db'

def _json(value):return json.dumps(value,ensure_ascii=False,allow_nan=False,separators=(',',':'))

def _db(root,write=False):
    path=_path(root)
    if write:
        path.parent.mkdir(parents=True,exist_ok=True)
        db=sqlite3.connect(path);db.row_factory=sqlite3.Row
        db.execute("""CREATE TABLE IF NOT EXISTS edits(
          seq INTEGER PRIMARY KEY AUTOINCREMENT,token TEXT UNIQUE NOT NULL,world TEXT NOT NULL,
          kind TEXT NOT NULL,state TEXT NOT NULL CHECK(state IN ('pending','executing','confirmed','undone','failed')),
          revision INTEGER NOT NULL,fingerprint TEXT NOT NULL,payload TEXT NOT NULL,result TEXT NOT NULL,
          completed_revision INTEGER)""")
        db.execute('CREATE INDEX IF NOT EXISTS editor_world_seq ON edits(world,seq)')
        db.commit()
        return db
    if not path.is_file():return None
    db=sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True);db.row_factory=sqlite3.Row
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='edits'").fetchone():
        db.close();return None
    return db

def _rows(root,key):
    db=_db(root)
    if db is None:return []
    with closing(db):
        return [dict(r) for r in db.execute('SELECT * FROM edits WHERE world=? ORDER BY seq',(key,))]

def _revision(w):
    k=w.kernel
    return k.revision() if hasattr(k,'revision') else len(k.records())

def _fingerprint(w,seq):
    k=w.kernel
    return k.prefix_digest(seq) if hasattr(k,'prefix_digest') else narrative.digest(k.records()[:seq])

def _target(w):
    k=w.kernel;rows=k.records()
    latest=max((i for i,row in enumerate(rows,1) if row.get('kind')=='batch'),default=0)
    if latest:return latest
    # Confirmed opening is presentation too; only root+initial schedules.
    for i,row in enumerate(rows[1:],2):
        if row.get('kind')!='schedule':return i-1
    return len(rows)

def _candidate(w,candidate_id,args):
    p=w.view('a');rows={x['id']:x for x in action_catalogue(p)}
    need(isinstance(candidate_id,str) and candidate_id in rows,'此行动不是当前可见的合法候选')
    c=rows[candidate_id]
    return materialize(p,c,args),c['label']

def _display(kind,p):
    labels={'direction':'后续叙事方向（不保证未来事件）','setting':'作者设定补充（不直接改变世界事实）',
            'title':'显示名称','rewrite':'改写当前小说正文（不改已结算事实）','act':'结算一个当前合法玩家行动'}
    if kind=='act':return labels[kind]+'：'+p['label']+' '+_json(p['args'])
    return labels[kind]+'：'+p['text']

def _dto(row):
    p=json.loads(row['payload']);r=json.loads(row['result'])
    out={'id':row['token'],'token':row['token'],'kind':row['kind'],'revision':row['revision'],
         'status':row['state'],'status_label':_STATUS_LABEL[row['state']],
         'display':_display(row['kind'],p),'undoable':row['state']=='confirmed' and row['kind']!='act'}
    for k in ('text','target_revision','target_source','action'):
        if k in p:out[k]=p[k]
    for k in ('replaces','revises','review','scope'):
        if k in p:out[k]=p[k]
    if r.get('disposition') in ('replaced','discarded','revised'):
        out['disposition']=r['disposition']
        out['status_label']={'replaced':'已替换','discarded':'已放弃','revised':'已修改'}[r['disposition']]
    if r:out['result']=r
    if row['completed_revision'] is not None:out['completed_revision']=row['completed_revision']
    return out

def author_context(root,world_id):
    key=_id(world_id);result={'direction':[],'setting':[]}
    for r in _rows(root,key):
        if r['state']=='confirmed' and r['kind'] in _NOTES:
            result[r['kind']].append(json.loads(r['payload'])['text'])
    return {k:v[-_NOTE_LIMIT:] for k,v in result.items()}

def title(root,world_id,default):
    for r in reversed(_rows(root,_id(world_id))):
        if r['state']=='confirmed' and r['kind']=='title':return json.loads(r['payload'])['text']
    return default

def rewrite_override(root,world_id,target_revision,source_hash):
    for r in reversed(_rows(root,_id(world_id))):
        if r['state']!='confirmed' or r['kind']!='rewrite':continue
        p=json.loads(r['payload'])
        if p.get('target_revision')==target_revision and p.get('target_source')==source_hash:
            return json.loads(r['result']).get('rewrite')
    return None

def status(root,world_id):
    key=_id(world_id);rows=_rows(root,key)
    edits=[];pending=[];active=[]
    for version,row in enumerate(rows,1):
        dto=_dto(row)
        dto['version']=version
        if row['state']=='pending':pending.append(dto)
        else:edits.append(dto)
        if row['state']=='confirmed' and row['kind'] in _NOTES:active.append(dto)
    return {'pending':pending,'edits':edits[-100:],'active':active,
            'author_context':{k:[x['text'] for x in active if x['kind']==k][-_NOTE_LIMIT:]
                              for k in ('direction','setting')}}


def discard(root,world_id,token):
    """Discard author drafts only. No kernel operation and no mutation on duplicate requests."""
    key=_id(world_id);tok=_token(token)
    with _LOCK,closing(_db(root,True)) as db,db:
        row=db.execute('SELECT * FROM edits WHERE world=? AND token=?',(key,tok)).fetchone()
        need(row is not None,'没有找到提案')
        if row['state']=='failed' and json.loads(row['result']).get('disposition')=='discarded':
            return _dto(row)
        need(row['state']=='pending','提案已经处理，请刷新设定')
        db.execute("UPDATE edits SET state='failed',result=? WHERE token=? AND world=?",
                   (_json({'disposition':'discarded','message':'已放弃'}),tok,key))
        return _dto(db.execute('SELECT * FROM edits WHERE token=?',(tok,)).fetchone())


def _norm(text):
    return re.sub(r'[\s，。！!；;、,\.]+','',text.strip()).casefold()


def _topic(text):
    # An explicit "topic: rule" gives a stable, author-chosen identity.
    m=re.match(r'^\s*([^：:\n]{1,24})[：:](.+)$',text,re.S)
    return _norm(m[1]) if m else ''


def _review(db,key,w,kind,payload):
    """Bounded deterministic checks, not a claim to infer every narrative contradiction."""
    old=payload.get('replaces')
    active=[dict(r) for r in db.execute(
        "SELECT token,payload FROM edits WHERE world=? AND kind=? AND state='confirmed'",(key,kind))]
    if old:
        need(kind in _NOTES and any(r['token']==old for r in active),'原设定已变化，请重新选择要替换的版本')
    text=payload['text'];normalized=_norm(text);topic=_topic(text)
    blocked=[];scope='仅影响后续叙述，保留历史、角色记忆与已结算资源。'
    if kind=='title':scope='仅改变书架与阅读页中的世界名称。'
    if kind in _NOTES:
        for r in active:
            if r['token']==old:continue
            other=json.loads(r['payload'])['text']
            if normalized==_norm(other):blocked.append('已有相同的正式设定。')
            elif topic and topic==_topic(other):blocked.append('同一主题已有设定，请从原条目选择修改。')
        if re.search(r'(改写|修改|重置|删除|撤销|抹去|重构|篡改|回溯).{0,12}(历史|过去|已发生|上回合|既有事实|已结算|经历|记忆)|从未发生|追溯生效',text):
            blocked.append('这会改动已发生的历史。请改成从现在起生效的设定，或另建世界。')
        if re.search(r'(直接|立刻|强制|凭空|自动).{0,10}(给我|增加|扣除|获得|发放|到账|服从|授予|加入)|修改.{0,6}(余额|库存|好感度|账本)',text):
            blocked.append('不能用设定发放资源、指定人物意愿或修改账本。')
        # Compare explicit claims only against the current player's own projection.
        profile=w.view('a').get('profile') or {}
        if topic in ('主角姓名','角色姓名','主角身份','当前身份'):
            value=profile.get('name' if '姓名' in topic else 'occupation')
            if value and _norm(re.split('[:：]',text,1)[1])!=_norm(str(value)):
                blocked.append('与角色档案中的当前身份或姓名不符。请保留既有事实。')
        if re.search('价格|消耗|奖励|抽奖|商城|兑换|倍率|系统规则|结算|货币|经验值',text):
            scope='仅作叙事约定。实际价格、消耗与奖励仍以已登记的可执行规则为准。'
    return {'allowed':not blocked,'issues':list(dict.fromkeys(blocked)),'impact':scope}


def preview(root,world_id,w,proposal,expected_revision=None,*,coauthor=False,replaces=None,revises=None):
    key=_id(world_id)
    need(isinstance(proposal,dict) and isinstance(proposal.get('kind'),str)
         and proposal['kind'] in _KINDS,'目前不支持该世界修改')
    kind=proposal['kind'];rev=_revision(w)
    if coauthor:
        need(kind in ('direction','setting','title'),'角色行动与正文重写请在剧情页操作')
        if replaces is not None:_token(replaces)
        if revises is not None:_token(revises)
    need(expected_revision is None or (type(expected_revision)is int and expected_revision==rev),
         '世界已变化，请重新预览')
    fp=_fingerprint(w,rev)
    if kind=='act':
        need(set(proposal)=={'kind','candidate_id','args'},'当前行动预览字段无效')
        action,label=_candidate(w,proposal['candidate_id'],proposal['args'])
        payload={'candidate_id':proposal['candidate_id'],'args':proposal['args'],'action':action,'label':label}
    else:
        need(set(proposal)=={'kind','text'},'作者编辑字段无效')
        text=proposal['text'];limit=80 if kind=='title' else _MAX_TEXT
        need(isinstance(text,str) and 0<len(text.strip())<=limit,'作者编辑内容为空或过长')
        payload={'text':text.strip()}
        if kind=='rewrite':
            seq=_target(w)
            need(seq>=1,'当前没有可改写正文')
            from ane_engine.portable_history import continuation_revision,is_portable_root
            from performance import record
            anchor=continuation_revision(w.kernel) if is_portable_root(record(w.kernel,1)) else None
            need(anchor is None or seq>anchor,'原始导入档案不可改写。完成真实后续行动后才能重写新的小说段落。')
            payload.update(target_revision=seq,target_source=_fingerprint(w,seq))
    need(_revision(w)==rev,'世界已变化，请重新预览')
    token=uuid.uuid4().hex
    with _LOCK,closing(_db(root,True)) as db,db:
        if coauthor:
            payload['scope']='author'
            if replaces:payload['replaces']=replaces
            if revises:
                draft=db.execute("SELECT kind,state,payload FROM edits WHERE token=? AND world=?",(revises,key)).fetchone()
                need(draft and draft['kind']==kind and draft['state']=='pending','提案已有变化，请重新打开')
                need(json.loads(draft['payload']).get('replaces')==replaces,'原设定版本不匹配')
                payload['revises']=revises
            payload['review']=_review(db,key,w,kind,payload)
            count=db.execute("SELECT count(*) FROM edits WHERE world=? AND state='pending'",(key,)).fetchone()[0]
            need(revises or count<12,'待处理提案较多，请先处理已有提案')
            if revises:
                db.execute("UPDATE edits SET state='failed',result=? WHERE world=? AND token=?",
                           (_json({'disposition':'revised','by':token}),key,revises))
        else:
            # Legacy preview is still single-slot, but cannot supersede coauthor drafts.
            if kind in _NOTES:
                count=db.execute("SELECT count(*) FROM edits WHERE world=? AND kind=? AND state='confirmed'",(key,kind)).fetchone()[0]
                need(count<_NOTE_LIMIT,'当前作者指令太多，请先撤销不再采用的指令')
            for pending in db.execute("SELECT token,payload FROM edits WHERE world=? AND state='pending'",(key,)).fetchall():
                if json.loads(pending['payload']).get('scope')!='author':
                    db.execute("UPDATE edits SET state='failed',result=? WHERE token=?",
                               (_json({'message':'被新的预览取代'}),pending['token']))
        db.execute("""INSERT INTO edits(token,world,kind,state,revision,fingerprint,payload,result)
          VALUES(?,?,?,'pending',?,?,?,'{}')""",(token,key,kind,rev,fp,_json(payload)))
        row=db.execute('SELECT * FROM edits WHERE token=?',(token,)).fetchone()
    return _dto(row)

def confirm(root,world_id,w,token,revision,rewriter=None,*,allow_action=True,author_only=False):
    """Commit exactly one preview. Safe duplicate confirm returns receipt.
    For rewrite: caller-supplied ANE callback must return reviewed/verified
    presentation text; the regular episode cache is not overwritten here.
    For act: real LiteWorld.player_turn (with host Meter) settles the action.
    """
    key=_id(world_id);tok=_token(token)
    with _LOCK:
        db=_db(root,True)
        with closing(db):
            row=db.execute('SELECT * FROM edits WHERE token=? AND world=?',(tok,key)).fetchone()
            need(row is not None,'找不到这个世界的编辑预览')
            need(allow_action or row['kind']!='act','请从剧情页选择并执行行动')
            need(not author_only or row['kind'] in ('direction','setting','title'),'只可采纳世界设定')
            if row['state']=='confirmed':return _confirmation(row)
            need(row['state']=='pending','预览已失效或未完成，不能重复执行')
            need(type(revision)is int and revision==row['revision']==_revision(w)
                 and _fingerprint(w,revision)==row['fingerprint'],'世界已变化，请重新预览后确认')
            kind=row['kind'];p=json.loads(row['payload'])
            if p.get('scope')=='author' or author_only:
                review=_review(db,key,w,kind,p)
                need(review['allowed'],' '.join(review['issues']))
                if p.get('scope')=='author':
                    need(author_only and p.get('review')==review,'提案已变化，请重新核对影响')
            if kind in _NOTES:
                count=db.execute("SELECT count(*) FROM edits WHERE world=? AND kind=? AND state='confirmed'",(key,kind)).fetchone()[0]
                need(count<_NOTE_LIMIT or p.get('replaces'),'当前设定已满，请修改或撤销已有设定')
            if kind=='rewrite':need(callable(rewriter),'当前没有可用的审核改写服务，未修改正文')
            if kind in ('direction','setting','title'):
                result={'message':'已保存作者指令，后续表达采用；未修改已结算世界事实'}
                if kind=='title':result={'message':'已更改此世界的显示名称'}
                with db:
                    if p.get('replaces'):
                        changed=db.execute("UPDATE edits SET state='undone',result=? WHERE token=? AND world=? AND kind=? AND state='confirmed'",
                                           (_json({'disposition':'replaced','by':tok}),p['replaces'],key,kind))
                        need(changed.rowcount==1,'原设定已变化，未执行替换')
                    db.execute("UPDATE edits SET state='confirmed',result=?,completed_revision=? WHERE token=?",
                               (_json(result),revision,tok))
                return _confirmation(db.execute('SELECT * FROM edits WHERE token=?',(tok,)).fetchone())
            with db:
                db.execute("UPDATE edits SET state='executing' WHERE token=?",(tok,))
            try:
                if kind=='act':
                    action,_=_candidate(w,p['candidate_id'],p['args'])
                    need(action==p['action'],'行动预览不一致')
                    receipt=w.player_turn('a',action,revision)
                    statuses=[r['status'] for r in receipt.get('own_results',[])]
                    result={'message':'当前玩家行动已结算' if statuses==['accepted'] else '当前玩家行动已结算但未成功',
                            'statuses':statuses,'action_executed':True,'world_revision':receipt['revision']}
                else:
                    if _target(w)!=p['target_revision'] or _fingerprint(w,p['target_revision'])!=p['target_source']:
                        raise _RewriteFailure('source_changed')
                    reviewed=_checked_rewrite(rewriter(w,p['target_revision'],p['text'],author_context(root,key)),p)
                    if _revision(w)!=revision or _fingerprint(w,revision)!=row['fingerprint']:
                        raise _RewriteFailure('source_changed')
                    visible={k:v for k,v in reviewed.items() if k in ('text','literary_status','literary_reason',
                              'semantic_status','length_chars','target_chars','length_warning','provider_calls','passage_id')}
                    result={'message':'已保存审核后的正文改写，原始世界事件与原正文均保留','rewrite':visible}
                with db:
                    db.execute("UPDATE edits SET state='confirmed',result=?,completed_revision=? WHERE token=?",
                               (_json(result),_revision(w),tok))
                return _confirmation(db.execute('SELECT * FROM edits WHERE token=?',(tok,)).fetchone())
            except Exception as exc:
                # No automatic retry after a billed request or possibly
                # committed action. Never persist unchecked model text or
                # arbitrary exception messages. For rewrite only, record the
                # concrete host-owned failure, keeping earlier edits intact.
                safe=exc if isinstance(exc,_RewriteFailure) else None
                if kind=='rewrite' and safe is None:
                    code=getattr(exc,'reason_code',None)
                    if isinstance(exc,TimeoutError):code='provider_timeout'
                    elif type(exc).__name__=='BudgetError':code='provider_budget'
                    if isinstance(code,str) and code in _REWRITE_REASONS:safe=_RewriteFailure(code)
                result={'message':str(safe),'reason':safe.reason} if safe else {
                    'message':'编辑未得到完成回执；请刷新核对，不能自动重试'}
                with db:db.execute("UPDATE edits SET state='failed',result=? WHERE token=?",(_json(result),tok))
                if safe is not None and safe is not exc:raise safe from None
                raise

def _confirmation(row):
    dto=_dto(row);r=json.loads(row['result'])
    return {**dto,'status':'confirmed','revision':row['completed_revision'],
            'action_executed':bool(r.get('action_executed')),'message':r.get('message','已确认')}

def undo(root,world_id,w,edit_id,revision,*,author_only=False):
    key=_id(world_id);tok=_token(edit_id)
    with _LOCK,closing(_db(root,True)) as db:
        row=db.execute('SELECT * FROM edits WHERE token=? AND world=?',(tok,key)).fetchone()
        need(row is not None,'找不到该世界的编辑记录')
        need(type(revision)is int and _revision(w)==revision,'世界已变化，请刷新后撤销')
        need(row['kind']!='act','真实结算的世界行动不能由正文编辑器撤销')
        need(not author_only or row['kind'] in ('setting','direction','title'),'重写请在剧情页撤销')
        need(author_only or json.loads(row['payload']).get('scope')!='author','请在设定变更记录确认回退')
        target={}
        if row['kind']=='rewrite':
            p=json.loads(row['payload']);seq=p.get('target_revision');source=p.get('target_source')
            # The current-view endpoint cannot faithfully render an older
            # chapter. Reject before changing editor state, never substitute
            # present prose into a previous chapter's native history row.
            need(type(seq)is int and seq==_target(w) and source==_fingerprint(w,seq),
                 '旧章节改写暂不支持在当前页撤销；原历史正文和编辑记录均未修改。')
            target={'target_revision':seq,'target_source':source}
        if row['state']=='undone':return {'id':tok,'kind':row['kind'],'status':'undone','revision':revision,**target,'message':'已撤销'}
        need(row['state']=='confirmed','该编辑尚未确认或已失效')
        with db:
            previous=json.loads(row['payload']).get('replaces')
            if previous:
                prior=db.execute('SELECT * FROM edits WHERE world=? AND token=? AND kind=?',(key,previous,row['kind'])).fetchone()
                need(prior and prior['state']=='undone' and json.loads(prior['result']).get('by')==tok,
                     '旧版设定的状态已变化，请重新核对。')
                payload={'text':json.loads(prior['payload'])['text'],'replaces':tok}
                review=_review(db,key,w,row['kind'],payload)
                need(review['allowed'],' '.join(review['issues']))
                db.execute("UPDATE edits SET state='confirmed',result=? WHERE token=?",
                           (_json({'message':'已恢复此版设定'}),previous))
            db.execute("UPDATE edits SET state='undone' WHERE token=?",(tok,))
        return {'id':tok,'kind':row['kind'],'status':'undone','revision':revision,**target,
                'message':'已撤销编辑；此前真实世界事件不受影响'}
