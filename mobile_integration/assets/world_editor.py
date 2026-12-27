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
    for k in ('text','target_revision','action'):
        if k in p:out[k]=p[k]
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
    return {'pending':[_dto(r) for r in rows if r['state']=='pending'],
            'edits':[_dto(r) for r in rows if r['state']!='pending'][-100:],
            'author_context':author_context(root,key)}

def preview(root,world_id,w,proposal):
    key=_id(world_id)
    need(isinstance(proposal,dict) and isinstance(proposal.get('kind'),str)
         and proposal['kind'] in _KINDS,'目前不支持该世界修改')
    kind=proposal['kind'];rev=_revision(w);fp=_fingerprint(w,rev)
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
            payload.update(target_revision=seq,target_source=_fingerprint(w,seq))
    need(_revision(w)==rev,'世界已变化，请重新预览')
    token=uuid.uuid4().hex
    with _LOCK,closing(_db(root,True)) as db,db:
        if kind in _NOTES:
            count=db.execute("SELECT count(*) FROM edits WHERE world=? AND kind=? AND state='confirmed'",(key,kind)).fetchone()[0]
            need(count<_NOTE_LIMIT,'当前作者指令太多，请先撤销不再采用的指令')
        # Keep only the latest pending suggestion per world; it prevents stale
        # overlapping proposals, and no world/action has been executed.
        db.execute("UPDATE edits SET state='failed',result=? WHERE world=? AND state='pending'",
                   (_json({'message':'被新的预览取代'}),key))
        db.execute("""INSERT INTO edits(token,world,kind,state,revision,fingerprint,payload,result)
          VALUES(?,?,?,'pending',?,?,?,'{}')""",(token,key,kind,rev,fp,_json(payload)))
        row=db.execute('SELECT * FROM edits WHERE token=?',(token,)).fetchone()
    return _dto(row)

def confirm(root,world_id,w,token,revision,rewriter=None):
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
            if row['state']=='confirmed':return _confirmation(row)
            need(row['state']=='pending','预览已失效或未完成，不能重复执行')
            need(type(revision)is int and revision==row['revision']==_revision(w)
                 and _fingerprint(w,revision)==row['fingerprint'],'世界已变化，请重新预览后确认')
            kind=row['kind'];p=json.loads(row['payload'])
            if kind in _NOTES:
                count=db.execute("SELECT count(*) FROM edits WHERE world=? AND kind=? AND state='confirmed'",(key,kind)).fetchone()[0]
                need(count<_NOTE_LIMIT,'当前作者指令太多，请先撤销不再采用的指令')
            if kind=='rewrite':need(callable(rewriter),'当前没有可用的审核改写服务，未修改正文')
            if kind in ('direction','setting','title'):
                result={'message':'已保存作者指令，后续表达采用；未修改已结算世界事实'}
                if kind=='title':result={'message':'已更改此世界的显示名称'}
                with db:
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
                    need(_target(w)==p['target_revision'] and _fingerprint(w,p['target_revision'])==p['target_source'],
                         '当前正文来源已变化，请重新预览')
                    reviewed=rewriter(w,p['target_revision'],p['text'],author_context(root,key))
                    need(isinstance(reviewed,dict) and reviewed.get('literary_status') in ('reviewed','verified')
                         and reviewed.get('through')==p['target_revision'] and reviewed.get('source_hash')==p['target_source']
                         and isinstance(reviewed.get('text'),str) and 0<len(reviewed['text'].strip())<=20000,
                         '改写未通过当前来源的事实审核；原文已保留')
                    need(_revision(w)==revision and _fingerprint(w,revision)==row['fingerprint'],
                         '世界在改写期间已经变化；原文已保留')
                    visible={k:v for k,v in reviewed.items() if k in ('text','literary_status','literary_reason',
                              'semantic_status','length_chars','target_chars','length_warning','provider_calls','passage_id')}
                    result={'message':'已保存审核后的正文改写，原始世界事件与原正文均保留','rewrite':visible}
                with db:
                    db.execute("UPDATE edits SET state='confirmed',result=?,completed_revision=? WHERE token=?",
                               (_json(result),_revision(w),tok))
                return _confirmation(db.execute('SELECT * FROM edits WHERE token=?',(tok,)).fetchone())
            except Exception:
                # No automatic retry after a billed request or possibly
                # committed action. User may inspect the world and re-preview.
                with db:db.execute("UPDATE edits SET state='failed',result=? WHERE token=?",
                                  (_json({'message':'编辑未得到完成回执；请刷新核对，不能自动重试'}),tok))
                raise

def _confirmation(row):
    dto=_dto(row);r=json.loads(row['result'])
    return {**dto,'status':'confirmed','revision':row['completed_revision'],
            'action_executed':bool(r.get('action_executed')),'message':r.get('message','已确认')}

def undo(root,world_id,w,edit_id,revision):
    key=_id(world_id);tok=_token(edit_id)
    with _LOCK,closing(_db(root,True)) as db:
        row=db.execute('SELECT * FROM edits WHERE token=? AND world=?',(tok,key)).fetchone()
        need(row is not None,'找不到该世界的编辑记录')
        need(type(revision)is int and _revision(w)==revision,'世界已变化，请刷新后撤销')
        need(row['kind']!='act','真实结算的世界行动不能由正文编辑器撤销')
        if row['state']=='undone':return {'id':tok,'status':'undone','revision':revision,'message':'已撤销'}
        need(row['state']=='confirmed','该编辑尚未确认或已失效')
        with db:db.execute("UPDATE edits SET state='undone' WHERE token=?",(tok,))
        return {'id':tok,'kind':row['kind'],'status':'undone','revision':revision,
                'message':'已撤销编辑；此前真实世界事件不受影响'}
