"""Explicit single-world permanent deletion, never a bulk cleanup routine.

All paths/table names are fixed by the application; the only selection is one
32-hex world ID. A durable tombstone is committed after explicit confirmation
and before any deletion. Interrupted cleanup is blocked from normal gameplay
and can only be resumed through the same confirmed ID. No external backup,
billing, credential or global preference is touched.
"""
from contextlib import contextmanager,closing
from pathlib import Path
import hashlib,hmac,json,os,re,secrets,sqlite3,stat,threading,time

_ID=re.compile(r'[0-9a-f]{32}\Z')
_TOKEN=re.compile(r'[0-9a-f]{48}\Z')
_TTL=300
_STATE=threading.Lock()
_ACTIVE=0
_DELETING=False
_PREVIEWS={}
_TOMBSTONE='world-delete.db'
_SIDE_TABLES={
    'submissions.db':(('submissions','world'),),
    'world_advisor.db':(('messages','world_id'),('advisor_requests','world_id')),
    'world_editor.db':(('edits','world'),),
    'world-shelf.db':(('shelf','world'),),
}
_READER='reader.db'
# The Android bridge always obtains root from Context.getFilesDir(), not
# user JSON. The application package is the one declared in the Manifest.
_ANDROID_PACKAGE='com.lumen.textworld.next'
_TRANSCRIPT='story-transcript.db'
_SUFFIXES=('-wal','-shm','-journal')

class DeleteError(ValueError):pass

def need(ok,message):
    if not ok:raise DeleteError(message)

def _id(value):
    need(isinstance(value,str) and _ID.fullmatch(value) is not None,'存档编号无效')
    return value

def _root(root):
    try:p=Path(root).resolve(strict=True)
    except (OSError,TypeError,ValueError):raise DeleteError('本机存档目录不可访问') from None
    need(p.is_dir(),'本机存档目录不可访问')
    return p

def _ledger(root,world):return root/(world+'.sqlite')

def _regular(path,missing=False):
    try:s=path.lstat()
    except FileNotFoundError:
        if missing:return None
        raise DeleteError('找不到这个世界存档') from None
    need(stat.S_ISREG(s.st_mode) and s.st_nlink==1,
         '存档路径不是独立普通文件，拒绝删除或跟随链接')
    return s

def _identity(s):return (s.st_dev,s.st_ino)

def _digest(token):return hashlib.sha256(token.encode('ascii')).hexdigest()

def _matches(digest,token):
    return isinstance(token,str) and _TOKEN.fullmatch(token) is not None and hmac.compare_digest(digest,_digest(token))

@contextmanager
def operation():
    """Every ordinary mobile request acquires this shared process activity."""
    global _ACTIVE
    with _STATE:
        need(not _DELETING,'一个世界正在执行永久删除，请稍后刷新')
        _ACTIVE+=1
    try:yield
    finally:
        with _STATE:_ACTIVE-=1

@contextmanager
def _exclusive():
    """Fail immediately, never queue a destructive request behind live work."""
    global _DELETING
    with _STATE:
        need(not _DELETING and _ACTIVE==0,'有行动、模型请求或备份处理正在运行，请停止并等待完成再删除')
        _DELETING=True
    try:yield
    finally:
        with _STATE:_DELETING=False

def _database_paths(path,missing=False):
    # SQLite may open its journal/WAL by name automatically. Reject every
    # unexpected companion link before SQLite is allowed to touch this path.
    st=_regular(path,missing=missing)
    for suffix in _SUFFIXES:_regular(Path(str(path)+suffix),missing=True)
    return st

def _known_db(path,write=False,create=False):
    exists=_database_paths(path,missing=True)
    if exists is None and not create:return None
    if exists is None:
        db=sqlite3.connect(path,timeout=2)
        try:os.chmod(path,0o600)
        except OSError:db.close();raise
    else:
        uri=path.resolve().as_uri()+('?mode=rw' if write else '?mode=ro')
        db=sqlite3.connect(uri,uri=True,timeout=2)
    db.row_factory=sqlite3.Row
    db.execute('PRAGMA trusted_schema=OFF')
    if write:
        db.execute('PRAGMA foreign_keys=ON')
        db.execute('PRAGMA secure_delete=ON')
    else:db.execute('PRAGMA query_only=ON')
    return db

def _open_tomb(root,write=False):
    db=_known_db(root/_TOMBSTONE,write=write,create=write)
    if db is None:return None
    if write:
        db.execute("""CREATE TABLE IF NOT EXISTS deletions(
          world TEXT PRIMARY KEY,state TEXT NOT NULL CHECK(state IN ('started','deleted')),
          token_hash TEXT NOT NULL,device INTEGER,inode INTEGER,
          started_at INTEGER NOT NULL,updated_at INTEGER NOT NULL,
          reason TEXT NOT NULL DEFAULT '')""")
        db.commit()
    return db

def _tomb(root,world):
    db=_open_tomb(root)
    if db is None:return None
    with closing(db):
        row=db.execute('SELECT * FROM deletions WHERE world=?',(world,)).fetchone()
        return dict(row) if row else None

def is_blocked(root,world):
    """Do not open/archive/restore/reuse IDs once deletion has been confirmed."""
    return _tomb(_root(root),_id(world)) is not None

def guard_world(root,world):
    row=_tomb(_root(root),_id(world))
    if row:raise DeleteError('世界已永久删除' if row['state']=='deleted' else '该世界已确认永久删除，仍待清理，不能再打开')
    from save_publish import is_publish_pending
    if is_publish_pending(root,world):raise DeleteError('世界存档尚待安全发布恢复，当前不能打开。')

def pending(root):
    db=_open_tomb(_root(root))
    if db is None:return []
    with closing(db):
        return [{'id':r['world'],'status':'pending_cleanup','title':'未完成删除 · '+r['world'][:8]}
                for r in db.execute("SELECT world FROM deletions WHERE state='started' ORDER BY updated_at DESC")]

def _table(db,name):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(name,)).fetchone() is not None

def _column(db,table,column):
    # table and column are static application-defined names; never user input.
    need(column in {r[1] for r in db.execute('PRAGMA table_info('+table+')')},'专属数据结构不兼容，未扩大清理范围')
    need(not db.execute("SELECT 1 FROM sqlite_master WHERE type='trigger' AND tbl_name=?",(table,)).fetchone(),
         '专属数据表存在未知触发器，未执行清理')
    for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type='table'"):
        quoted='"'+name.replace('"','""')+'"'
        for fk in db.execute('PRAGMA foreign_key_list('+quoted+')'):
            need(fk[2]!=table or fk[6] in ('NO ACTION','RESTRICT'),
                 '专属数据表存在未知级联修改，拒绝扩大删除范围')

def _title(value):
    if not isinstance(value,str):return ''
    return ''.join(c for c in value.strip() if ord(c)>=32 and not 127<=ord(c)<160)[:80]

def _read_metadata(path):
    """Bind confirmation to actual local identity and monotonic ledger tip.
    A corrupt ledger still can be removed by explicit ID; use file fingerprint
    instead of pretending to know its current title/revision."""
    s=_regular(path);title='';rev=0;tip=None
    db=None
    try:
        db=_known_db(path)
        row=db.execute('SELECT seq,hash FROM log ORDER BY seq DESC LIMIT 1').fetchone()
        root=db.execute('SELECT body FROM log ORDER BY seq LIMIT 1').fetchone()
        if row and type(row['seq']) is int and row['seq']>=1 and isinstance(row['hash'],str):
            rev=row['seq'];tip=row['hash']
        if root:
            value=json.loads(root['body'])
            title=_title(value.get('textworld_genesis',{}).get('title'))
    except (sqlite3.Error,ValueError,TypeError,AttributeError,OverflowError):
        rev=0;tip=None;title=''
    finally:
        if db is not None:db.close()
    sig={'device':s.st_dev,'inode':s.st_ino,'revision':rev,'tip':tip}
    if tip is None:
        sig.update(size=s.st_size,mtime_ns=s.st_mtime_ns)
        for suffix in _SUFFIXES:
            companion=_regular(Path(str(path)+suffix),missing=True)
            if companion:sig[suffix]=[companion.st_ino,companion.st_size,companion.st_mtime_ns]
    return sig,title

def _title_archived(root,world,base):
    title=base;archived=False
    db=_known_db(root/'world-shelf.db')
    if db is not None:
        with closing(db):
            if _table(db,'shelf'):
                r=db.execute('SELECT title,archived FROM shelf WHERE world=?',(world,)).fetchone()
                if r:title=_title(r['title']) or title;archived=bool(r['archived'])
    db=_known_db(root/'world_editor.db')
    if db is not None:
        with closing(db):
            if _table(db,'edits'):
                r=db.execute("SELECT payload FROM edits WHERE world=? AND kind='title' AND state='confirmed' ORDER BY seq DESC LIMIT 1",(world,)).fetchone()
                if r:title=_title(json.loads(r['payload']).get('text')) or title
    return title or '无法读取标题 · '+world[:8],archived

def _issue(root,world,sig,title,archived,retry):
    token=secrets.token_hex(24)
    now=time.monotonic()
    # Expire previous tokens without ever deleting an unconfirmed save.
    for k,v in list(_PREVIEWS.items()):
        if v['until']<now:_PREVIEWS.pop(k,None)
    _PREVIEWS[(str(root),world)]={'digest':_digest(token),'until':now+_TTL,
                                 'sig':sig,'title':title,'archived':archived,'retry':retry}
    confirm_text=('这个世界此前已确认永久删除。继续完成尚未完成的本机清理；'
                  if retry else '确认后永久删除该世界及其专属剧情、聊天、作者编辑、记录；应用内无法恢复。')
    confirm_text+='其他世界、计费记录、密钥、全局偏好及已导出的备份文件不会删除。'
    return {'id':world,'title':title,'token':token,'revision':sig['revision'] if sig else 0,
            'archived':archived,'status':'pending_cleanup' if retry else 'preview',
            'expires_in_s':_TTL,'confirmation_text':confirm_text,'requires_confirmation':True,
            'external_backups_preserved':True,'global_preferences_preserved':True}

def preview(root,world,evict=None):
    key=_id(world);root=_root(root)
    with _exclusive():
        row=_tomb(root,key)
        if row:
            if row['state']=='deleted':return _completed(key)
            return _issue(root,key,None,'未完成删除 · '+key[:8],False,True)
        from save_publish import is_publish_pending
        need(not is_publish_pending(root,key),'世界存档尚待安全发布恢复，不能删除。')
        path=_ledger(root,key);_database_paths(path)
        if callable(evict):evict(path)
        sig,base=_read_metadata(path)
        title,archived=_title_archived(root,key,base)
        # Check all exact companion paths for unexpected links before issuing
        # destruction consent. Do not inspect/modify a user export.
        for suffix in _SUFFIXES:_regular(Path(str(path)+suffix),missing=True)
        return _issue(root,key,sig,title,archived,False)

def _check_preview(root,key,token,retry):
    p=_PREVIEWS.get((str(root),key))
    need(p is not None and p['retry']==retry and _matches(p['digest'],token) and p['until']>=time.monotonic(),
         '删除确认已失效或与这个世界不匹配，请重新查看确认')
    return p

def _validate_pending_identity(root,key,row):
    s=_regular(_ledger(root,key),missing=True)
    if s is not None:
        need(_identity(s)==(row['device'],row['inode']),'待清理的存档文件身份已变化，未删除这个新文件')
    for suffix in _SUFFIXES:_regular(Path(str(_ledger(root,key))+suffix),missing=True)

def _checkpoint(db):
    row=db.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchone()
    need(row is None or row[0]==0,'存档数据库当前仍在使用，请停止其它操作后重试清理')

def _quiesce(path):
    # A corrupt non-database can be removed by explicit ID; a busy database
    # cannot. Never follow symlinks or SQLite attachments.
    if _regular(path,missing=True) is None:return
    try:
        with closing(_known_db(path,write=True)) as db:
            db.execute('BEGIN EXCLUSIVE');db.rollback()
            _checkpoint(db)
    except sqlite3.DatabaseError as e:
        if getattr(e,'sqlite_errorcode',None) not in (sqlite3.SQLITE_NOTADB,sqlite3.SQLITE_CORRUPT):
            raise

def _delete_rows(db,table,column,key):
    if not _table(db,table):return
    _column(db,table,column)
    db.execute('DELETE FROM '+table+' WHERE '+column+'=?',(key,))
    need(not db.execute('SELECT 1 FROM '+table+' WHERE '+column+'=? LIMIT 1',(key,)).fetchone(),
         '专属数据清理未完成')

def _cleanup_sidecar(root,name,tables,key):
    db=_known_db(root/name,write=True)
    if db is None:return
    with closing(db):
        with db:
            db.execute('BEGIN IMMEDIATE')
            for table,column in tables:_delete_rows(db,table,column,key)
        _checkpoint(db)


def _cleanup_android_transcript(root,key):
    """Clean the Android LogBook database outside m9-worlds, using its
    fixed app-private location only. No path comes from caller/model input.
    Desktop/host roots not matching the Android layout are intentionally
    untouched. The Java worker closes LogBook before invoking confirmation.
    """
    if root.name!='m9-worlds' or root.parent.name!='files' or root.parent.parent.name!=_ANDROID_PACKAGE:
        return
    directory=root.parent.parent/'databases'
    try:st=directory.lstat()
    except FileNotFoundError:return  # Never create absent app databases.
    need(stat.S_ISDIR(st.st_mode) and not stat.S_ISLNK(st.st_mode),
         '手机剧情日志目录不是独立应用目录，拒绝跟随链接')
    db=_known_db(directory/_TRANSCRIPT,write=True)
    if db is None:return
    with closing(db):
        with db:
            db.execute('BEGIN IMMEDIATE')
            need(_table(db,'turns'),'手机剧情日志表结构不兼容，未执行清理')
            columns={r['name']:r for r in db.execute('PRAGMA table_info(turns)')}
            v1={'world','rev','player','prose','clock','outcome'}
            v2=v1|{'editorial'}
            v3=v2|{'cards'}
            v4=v3|{'chapter_through','chapter_refs'}
            # Only the four known LogBook schemas. V028 adds chapter bounds
            # and selected card refs on the same existing world/revision row.
            version=db.execute('PRAGMA user_version').fetchone()[0]
            allowed={0:(v1,v2,v3),1:(v1,),2:(v2,),3:(v3,),4:(v4,)}
            need(version in allowed and set(columns) in allowed[version]
                 and all(r['type'].upper()==('INTEGER' if k in ('rev','clock','chapter_through') else 'TEXT')
                         for k,r in columns.items())
                 and columns['world']['notnull']==1 and columns['rev']['notnull']==1
                 and columns['world']['pk']==1 and columns['rev']['pk']==2
                 and all(r['pk']==0 for k,r in columns.items() if k not in ('world','rev')),
                 '手机剧情日志表结构不兼容，未执行清理')
            _delete_rows(db,'turns','world',key)
        _checkpoint(db)


def _scope_key(world,lens,source):
    return hashlib.sha256(json.dumps([world,lens,source],ensure_ascii=False,separators=(',',':'),sort_keys=True).encode()).hexdigest()

def _cleanup_reader(root,key):
    db=_known_db(root/_READER,write=True)
    if db is None:return
    with closing(db):
        with db:
            db.execute('BEGIN IMMEDIATE')
            # Scope keys are program-derived from each *this world's* passage,
            # not wildcard LIKE, text matching, owner-wide deletion or all FTS.
            if _table(db,'ane_passage'):
                _column(db,'ane_passage','world')
                passages=db.execute('SELECT id,owner,scope,source_hash FROM ane_passage WHERE world=?',(key,)).fetchall()
                if _table(db,'ane_example'):
                    _column(db,'ane_example','scope')
                    examples=set()
                    keys={(r['owner'],_scope_key(key,r['scope'],r['source_hash'])) for r in passages}
                    for owner,scope in keys:
                        examples.update(ex['id'] for ex in db.execute('SELECT id FROM ane_example WHERE owner=? AND scope=?',(owner,scope)))
                    for passage in passages:
                        examples.update(ex['id'] for ex in db.execute('SELECT id FROM ane_example WHERE owner=? AND source=?',
                                         (passage['owner'],'玩家主动收藏/'+passage['id'])))
                    for eid in examples:
                        if _table(db,'ane_fts'):db.execute('DELETE FROM ane_fts WHERE rowid=?',(eid,))
                        db.execute('DELETE FROM ane_example WHERE id=?',(eid,))
                if _table(db,'ane_feedback'):
                    _column(db,'ane_feedback','passage')
                    db.execute('DELETE FROM ane_feedback WHERE passage IN (SELECT id FROM ane_passage WHERE world=?)',(key,))
                _delete_rows(db,'ane_passage','world',key)
            _delete_rows(db,'mobile_episode_cache','world',key)
            _delete_rows(db,'mobile_render_cache','world',key)
            # Do not touch ane_profile, ane_weight, global examples/skills,
            # episode settings, other worlds or billing.
        _checkpoint(db)

def _unlink(path):
    if _regular(path,missing=True) is not None:path.unlink()

def _sync(root):
    fd=os.open(root,os.O_RDONLY|getattr(os,'O_DIRECTORY',0))
    try:os.fsync(fd)
    finally:os.close(fd)

def _completed(key):
    return {'id':key,'status':'deleted','deleted':True,'external_backups_preserved':True,
            'global_preferences_preserved':True,
            'message':'已永久删除本机的这个世界；应用内不可恢复。已导出的备份副本不受影响。'}

def _pending(key,reason):
    return {'id':key,'status':'pending_cleanup','deleted':False,'reason':reason,
            'external_backups_preserved':True,'global_preferences_preserved':True,
            'message':'删除已确认，本世界不能再打开；部分本机清理尚未完成，请从待清理列表明确重试。'}

def _cleanup(root,key,row,evict):
    path=_ledger(root,key)
    # Verify *before* touching sidecars that this is still the same save.
    _validate_pending_identity(root,key,row)
    if callable(evict):evict(path)
    _validate_pending_identity(root,key,row)
    _quiesce(path)
    _cleanup_android_transcript(root,key)
    _cleanup_reader(root,key)
    for name,tables in _SIDE_TABLES.items():_cleanup_sidecar(root,name,tables,key)
    _validate_pending_identity(root,key,row)
    for suffix in _SUFFIXES:_unlink(Path(str(path)+suffix))
    _unlink(path)
    _sync(root)
    need(all(_regular(x,missing=True) is None for x in [path]+[Path(str(path)+s) for s in _SUFFIXES]),
         '存档主文件或日志文件尚未清除')

def confirm(root,world,token,confirmed=False,evict=None):
    key=_id(world);root=_root(root)
    need(confirmed is True,'永久删除必须明确二次确认，尚未删除任何内容')
    with _exclusive():
        row=_tomb(root,key)
        if row and row['state']=='deleted':
            need(_matches(row['token_hash'],token),'删除确认与这个世界不匹配')
            return _completed(key)
        if row:
            if not _matches(row['token_hash'],token):
                p=_check_preview(root,key,token,True)
                with closing(_open_tomb(root,True)) as db,db:
                    db.execute("UPDATE deletions SET token_hash=?,updated_at=? WHERE world=? AND state='started'",
                               (p['digest'],int(time.time()),key))
                row=_tomb(root,key)
            _PREVIEWS.pop((str(root),key),None)
        else:
            p=_check_preview(root,key,token,False)
            from save_publish import is_publish_pending
            need(not is_publish_pending(root,key),'世界存档尚待安全发布恢复，不能删除。')
            path=_ledger(root,key);_database_paths(path)
            if callable(evict):evict(path)
            sig,base=_read_metadata(path)
            title,archived=_title_archived(root,key,base)
            if sig!=p['sig'] or title!=p['title'] or archived!=p['archived']:
                _PREVIEWS.pop((str(root),key),None)
                raise DeleteError('世界存档或显示名称已变化，请重新查看确认；尚未删除')
            for suffix in _SUFFIXES:_regular(Path(str(path)+suffix),missing=True)
            # Durable authorization for this exact save. All subsequent
            # operations (even after crash) are cleanup of this ID only.
            now=int(time.time())
            with closing(_open_tomb(root,True)) as db,db:
                db.execute('INSERT INTO deletions VALUES(?,?,?,?,?,?,?,?)',
                           (key,'started',p['digest'],sig['device'],sig['inode'],now,now,''))
            _PREVIEWS.pop((str(root),key),None)
            row=_tomb(root,key)
        try:
            _cleanup(root,key,row,evict)
            with closing(_open_tomb(root,True)) as db,db:
                db.execute("UPDATE deletions SET state='deleted',device=NULL,inode=NULL,updated_at=?,reason='' WHERE world=?",
                           (int(time.time()),key))
            return _completed(key)
        except (DeleteError,OSError,sqlite3.Error,ValueError,TypeError,KeyError,AttributeError):
            # Do not expose source text/path or silently claim successful
            # deletion. Any prior committed deletions are idempotent on retry.
            with closing(_open_tomb(root,True)) as db,db:
                db.execute("UPDATE deletions SET updated_at=?,reason='cleanup_incomplete' WHERE world=?",
                           (int(time.time()),key))
            return _pending(key,'cleanup_incomplete')
