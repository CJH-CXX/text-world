"""Atomic publication of a closed, already causally verified SQLite world.
No ordinary overwrite rename for a fresh save. Advanced reservation fallback
requires cooperating app-private readers/writers and shared advisory lock.
"""
import contextlib,ctypes,errno,fcntl,hashlib,json,os,re,sqlite3,stat,uuid
from pathlib import Path

ID=re.compile(r'[0-9a-f]{32}\Z');HASH=re.compile(r'[0-9a-f]{64}\Z')
SCHEMA='textworld.save-publication/1';LOCK='.tw-publish.lock';PREFIX='.tw-publish-'
UNSUPPORTED={errno.EPERM,errno.EACCES,errno.ENOSYS,errno.EINVAL,errno.EXDEV,getattr(errno,'ENOTSUP',95),getattr(errno,'EOPNOTSUPP',95)}
O_NOFOLLOW=getattr(os,'O_NOFOLLOW',0);O_CLOEXEC=getattr(os,'O_CLOEXEC',0);O_DIRECTORY=getattr(os,'O_DIRECTORY',0)
class PublishError(ValueError):
    def __init__(self,code,message,*,cause_errno=None):self.code=code;self.cause_errno=cause_errno;super().__init__(message)

def need(ok,code,msg):
    if not ok:raise PublishError(code,msg)

def _cancel(cancel):
    if callable(cancel) and cancel():raise PublishError('cancelled','已取消，原有存档未修改。')

def _one(db,sql):
    cur=db.execute(sql)
    try:return cur.fetchone()
    finally:cur.close()

def seal_sqlite(db):
    """Only after the caller's real kernel.verify and committed transaction.
    Consume all PRAGMA cursors, require a complete checkpoint and DELETE mode.
    Caller still has to close every connection before invoking publish_new."""
    need(not db.in_transaction,'sqlite_transaction','存档仍有事务未结束，不能发布。')
    mode=_one(db,'PRAGMA journal_mode')
    if mode and str(mode[0]).lower()=='wal':
        row=_one(db,'PRAGMA wal_checkpoint(TRUNCATE)')
        need(isinstance(row,tuple) and len(row)==3 and row[0]==0 and row[1]==row[2],'sqlite_checkpoint','数据库WAL未完全合并，不能发布。')
    row=_one(db,'PRAGMA journal_mode=DELETE')
    need(row is not None and str(row[0]).lower()=='delete','sqlite_journal_mode','未切换至已封存的DELETE日志模式。')
    need(_one(db,'PRAGMA integrity_check(1)')==('ok',),'sqlite_integrity','迁移数据库完整性校验失败。')
    tip=_one(db,'SELECT seq,hash FROM log ORDER BY seq DESC LIMIT 1')
    need(tip is not None and type(tip[0]) is int and tip[0]>0 and isinstance(tip[1],str) and HASH.fullmatch(tip[1]),'sqlite_tip','封存的事件链末端无效。')
    return tip

def _regular(s):return stat.S_ISREG(s.st_mode)
def _same_inode(a,b):return (a.st_dev,a.st_ino)==(b.st_dev,b.st_ino)
def _sync_dir(path):
    fd=os.open(os.fspath(path),os.O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC)
    try:os.fsync(fd)
    finally:os.close(fd)

def _digest_fd(fd):
    h=hashlib.sha256();os.lseek(fd,0,os.SEEK_SET)
    while True:
        b=os.read(fd,256*1024)
        if not b:break
        h.update(b)
    return h.hexdigest()

def _read_exact(path,limit=8192):
    fd=os.open(os.fspath(path),os.O_RDONLY|O_NOFOLLOW|O_CLOEXEC)
    try:
        st=os.fstat(fd);need(_regular(st) and st.st_size<=limit,'publication_marker','发布标记无效。')
        v=os.read(fd,limit+1);need(len(v)<=limit,'publication_marker','发布标记过大。');return st,v
    finally:os.close(fd)

def _exclusive(path,body):
    fd=os.open(os.fspath(path),os.O_WRONLY|os.O_CREAT|os.O_EXCL|O_NOFOLLOW|O_CLOEXEC,0o600)
    try:
        view=memoryview(body)
        while view:
            n=os.write(fd,view);need(n>0,'publication_write','写入发布标记失败。');view=view[n:]
        os.fsync(fd);return os.fstat(fd)
    finally:os.close(fd)

def _json_body(value):return json.dumps(value,sort_keys=True,separators=(',',':')).encode('ascii')
def _read_marker(path):
    _,raw=_read_exact(path);return json.loads(raw)

def _root(root):
    p=Path(root).resolve(strict=True);need(p.is_dir(),'publication_root','存档目录无效。');return p

def _stage(stage,root,expected_tip):
    stage=Path(stage);need(not stage.is_symlink(),'publication_stage','拒绝符号链接存档。')
    p=stage.resolve(strict=True)
    need(p.parent.parent==root and p.parent.name.startswith('.') and p.name=='world.sqlite' and not stage.parent.is_symlink(),'publication_stage','暂存库须在同一私有存档目录的隐蔽暂存子目录。')
    need(not any(os.path.lexists(str(p)+ext) for ext in ('-wal','-shm','-journal')),'sqlite_sidecar','暂存数据库仍存在WAL/SHM/journal，须关闭并正确封存。')
    fd=os.open(os.fspath(p),os.O_RDONLY|O_NOFOLLOW|O_CLOEXEC)
    try:
        s=os.fstat(fd);need(_regular(s) and s.st_dev==root.stat().st_dev and s.st_size>0 and _same_inode(s,p.lstat()),'publication_stage','暂存库文件身份或文件系统不一致。')
        os.fchmod(fd,0o600)
        # Verify actual SQLite header, integrity and canonical event chain in
        # a closed immutable read-only connection. Causal verify must already
        # have occurred in the caller before sealing.
        db=sqlite3.connect(p.as_uri()+'?mode=ro&immutable=1',uri=True)
        try:
            db.execute('PRAGMA query_only=ON');db.execute('PRAGMA trusted_schema=OFF')
            need(_one(db,'PRAGMA integrity_check(1)')==('ok',),'sqlite_integrity','闭库后数据库完整性校验失败。')
            prev='';count=0
            for n,body,dig in db.execute('SELECT seq,body,hash FROM log ORDER BY seq'):
                need(n==count+1 and isinstance(body,str) and isinstance(dig,str) and HASH.fullmatch(dig) and hashlib.sha256((prev+body).encode()).hexdigest()==dig,'sqlite_chain','闭库后事件哈希或序号不一致。')
                if n==1:need(json.loads(body).get('kind')=='root','sqlite_root','闭库后缺少根事件。')
                count=n;prev=dig
            need(count>0 and (expected_tip is None or tuple(expected_tip)==(count,prev)),'sqlite_tip','封存时和闭库后的事件末端不同。')
        finally:db.close()
        os.fsync(fd);sha=_digest_fd(fd);s2=os.fstat(fd);need(_same_inode(s,s2) and s.st_size==s2.st_size and _same_inode(s2,p.lstat()),'publication_stage','暂存库在校验中发生变化。')
        return p,{'dev':s2.st_dev,'ino':s2.st_ino,'size':s2.st_size,'sha256':sha,'revision':count,'tip':prev}
    finally:os.close(fd)

@contextlib.contextmanager
def _lock(root):
    fd=os.open(os.fspath(root/LOCK),os.O_RDWR|os.O_CREAT|O_NOFOLLOW|O_CLOEXEC,0o600)
    try:
        need(_regular(os.fstat(fd)),'publication_lock','发布锁无效。');fcntl.flock(fd,fcntl.LOCK_EX);yield
    finally:
        try:fcntl.flock(fd,fcntl.LOCK_UN)
        finally:os.close(fd)

def _rename_noreplace(src,dst):
    try:fn=ctypes.CDLL(None,use_errno=True).renameat2
    except (AttributeError,OSError):raise OSError(errno.ENOSYS,'renameat2 unavailable') from None
    fn.argtypes=[ctypes.c_int,ctypes.c_char_p,ctypes.c_int,ctypes.c_char_p,ctypes.c_uint];fn.restype=ctypes.c_int
    if fn(-100,os.fsencode(src),-100,os.fsencode(dst),1)!=0:
        code=ctypes.get_errno() or errno.EIO;raise OSError(code,os.strerror(code))

def _name(root,id,kind):return root/(PREFIX+id+'.'+kind)
def _target(root,id):return root/(id+'.sqlite')
def _sentinel(token):return ('TW-PUBLISH-RESERVATION/1\n'+token+'\n').encode('ascii')
def _valid_plan(p,id):
    return isinstance(p,dict) and set(p)=={'schema','id','token','stage','expected'} and p['schema']==SCHEMA and p['id']==id and isinstance(p['token'],str) and HASH.fullmatch(p['token']) and isinstance(p['stage'],str) and re.fullmatch(r'\.[A-Za-z0-9_.-]{1,120}/world\.sqlite',p['stage']) and isinstance(p['expected'],dict) and set(p['expected'])=={'dev','ino','size','sha256','revision','tip'} and all(type(p['expected'][k])is int and p['expected'][k]>0 for k in ('dev','ino','size','revision')) and all(isinstance(p['expected'][k],str) and HASH.fullmatch(p['expected'][k]) for k in ('sha256','tip'))

def _valid_reservation(p,plan):
    return isinstance(p,dict) and set(p)=={'schema','id','token','dev','ino'} and p['schema']==SCHEMA and p['id']==plan['id'] and p['token']==plan['token'] and type(p['dev'])is int and p['dev']>0 and type(p['ino'])is int and p['ino']>0

def _published(path,info):
    try:
        fd=os.open(os.fspath(path),os.O_RDONLY|O_NOFOLLOW|O_CLOEXEC)
    except (FileNotFoundError,OSError):return False
    try:
        s=os.fstat(fd);return _regular(s) and (s.st_dev,s.st_ino,s.st_size)==(info['dev'],info['ino'],info['size']) and _digest_fd(fd)==info['sha256'] and _same_inode(s,path.lstat())
    except OSError:return False
    finally:os.close(fd)

def _is_sentinel(path,plan,res):
    try:s,raw=_read_exact(path,1024);return _valid_reservation(res,plan) and (s.st_dev,s.st_ino)==(res['dev'],res['ino']) and raw==_sentinel(plan['token']) and _same_inode(s,path.lstat())
    except (OSError,ValueError,TypeError,KeyError):return False

def _sqlite_header(path):
    try:
        fd=os.open(os.fspath(path),os.O_RDONLY|O_NOFOLLOW|O_CLOEXEC)
        try:return _regular(os.fstat(fd)) and os.read(fd,16)==b'SQLite format 3\x00'
        finally:os.close(fd)
    except OSError:return False

def _remove_markers(root,id):
    # Only well-formed, caller-owned marker names under the same lock.
    for kind in ('reserve','plan'):
        path=_name(root,id,kind)
        try:path.unlink()
        except FileNotFoundError:pass
    _sync_dir(root)

def _recover_one(root,id):
    planfile=_name(root,id,'plan');resfile=_name(root,id,'reserve');dst=_target(root,id)
    try:plan=_read_marker(planfile)
    except (OSError,ValueError,TypeError):return {'id':id,'status':'unresolved_marker','visible':False}
    if not _valid_plan(plan,id):return {'id':id,'status':'unresolved_marker','visible':False}
    res=None
    if os.path.lexists(resfile):
        try:res=_read_marker(resfile)
        except (OSError,ValueError,TypeError):return {'id':id,'status':'unresolved_marker','visible':_sqlite_header(dst)}
        if not _valid_reservation(res,plan):return {'id':id,'status':'unresolved_marker','visible':_sqlite_header(dst)}
    try:
        if _published(dst,plan['expected']):
            # A committed complete target always wins; never retry the write.
            _sync_dir(root);_remove_markers(root,id);return {'id':id,'status':'published_recovered','visible':True}
        if not os.path.lexists(dst):
            _remove_markers(root,id);return {'id':id,'status':'aborted_clean','visible':False}
        if res is not None and _is_sentinel(dst,plan,res):
            dst.unlink();_sync_dir(root);_remove_markers(root,id);return {'id':id,'status':'owned_reservation_removed','visible':False}
        # Crash between O_EXCL and durable inode evidence is intentionally
        # conservative: cannot prove unknown empty/partial inode belongs to us.
        # Keep it hidden and never unlink, even if its contents look similar.
        if _sqlite_header(dst):return {'id':id,'status':'unknown_existing_kept','visible':True}
        return {'id':id,'status':'unresolved_reservation_kept','visible':False}
    except OSError:return {'id':id,'status':'recovery_io_pending','visible':_published(dst,plan['expected']) or _sqlite_header(dst)}

def recover(root):
    root=_root(root);out=[]
    with _lock(root):
        for path in sorted(root.glob(PREFIX+'*.plan')):
            id=path.name[len(PREFIX):-5]
            if ID.fullmatch(id):out.append(_recover_one(root,id))
    return out

def is_publish_pending(root,id):
    """Must gate both shelf enumeration and direct world opens if fallback enabled."""
    if not isinstance(id,str) or not ID.fullmatch(id):return True
    root=_root(root)
    with _lock(root):
        planfile=_name(root,id,'plan');dst=_target(root,id)
        if not os.path.lexists(planfile):return os.path.lexists(_name(root,id,'reserve')) and not _sqlite_header(dst)
        info=_recover_one(root,id)
        return not info['visible'] and os.path.lexists(dst)

def _check_stage_identity(p,info):
    s=p.lstat();need(_regular(s) and (s.st_dev,s.st_ino,s.st_size)==(info['dev'],info['ino'],info['size']),'publication_stage','已验证暂存库在发布前发生变化。')

def _fault_call(fault,point):
    if callable(fault):fault(point)

def _done(root,p,dst,info,method,warning=None):
    # Once the target is published, return success even if optional postcommit
    # durability or hidden staging cleanup fails. Never invite a duplicate.
    need(_published(dst,info),'publication_uncertain','原子发布已执行，但暂无法复验完成文件；请先刷新书架核对，不要重复导入。')
    warnings=[warning] if warning else [];synced=True
    try:_sync_dir(root)
    except OSError as e:synced=False;warnings.append('存档已完整发布；该文件系统目录fsync未确认（errno '+str(e.errno)+'），不能承诺瞬时掉电持久。')
    source_synced=None
    if method!='link':
        try:_sync_dir(p.parent);source_synced=True
        except OSError:source_synced=False;warnings.append('已发布；暂存目录的清理持久性未确认，可能保留隐藏副本。')
    if method=='reservation_replace' and synced:
        try:_remove_markers(root,dst.stem)
        except OSError:warnings.append('已发布；隐藏恢复标记暂留，下次可安全清理。')
    return {'id':dst.stem,'method':method,'directory_synced':synced,'staging_directory_synced':source_synced,'warnings':warnings}

def _reservation(root,p,dst,info,cancel,fault):
    id=dst.stem;token=uuid.uuid4().hex+uuid.uuid4().hex;plan={'schema':SCHEMA,'id':id,'token':token,'stage':p.relative_to(root).as_posix(),'expected':info}
    planfile=_name(root,id,'plan');resfile=_name(root,id,'reserve');committed=False
    need(not os.path.lexists(planfile) and not os.path.lexists(resfile),'publication_marker','该ID存在恢复标记。')
    try:
        _exclusive(planfile,_json_body(plan));_sync_dir(root) # durable *before* sentinel
        _cancel(cancel);_fault_call(fault,'planned')
        try:fd=os.open(os.fspath(dst),os.O_WRONLY|os.O_CREAT|os.O_EXCL|O_NOFOLLOW|O_CLOEXEC,0o600)
        except FileExistsError:
            _remove_markers(root,id);raise
        try:
            _fault_call(fault,'exclusive_open')
            body=_sentinel(token);need(os.write(fd,body)==len(body),'publication_marker','写入唯一预留标记失败。');os.fsync(fd);s=os.fstat(fd)
        finally:os.close(fd)
        res={'schema':SCHEMA,'id':id,'token':token,'dev':s.st_dev,'ino':s.st_ino};_exclusive(resfile,_json_body(res));_sync_dir(root)
        _fault_call(fault,'reservation_durable');_cancel(cancel);_check_stage_identity(p,info)
        need(_is_sentinel(dst,plan,res),'reservation_changed','预留路径存在未知文件或已被替换，拒绝覆盖。')
        # All same-app writers share this advisory lock; final placeholder is
        # never considered a world by gated readers. No atomic inode-CAS exists
        # on filesystems lacking no-replace; do not enable this fallback for
        # uncooperative/malicious same-UID writers.
        os.replace(p,dst);committed=True
        try:_fault_call(fault,'replacement_committed')
        except Exception:return _done(root,p,dst,info,'reservation_replace','发布后附加步骤失败；已核实完整存档。')
        return _done(root,p,dst,info,'reservation_replace')
    except BaseException:
        if committed or _published(dst,info):return _done(root,p,dst,info,'reservation_replace','发布后附加步骤异常；已核实完整存档。')
        # Recovery only deletes proven owned sentinel, never unknown zero
        # inode or a valid destination created by someone else.
        if os.path.lexists(planfile):_recover_one(root,id)
        raise

def publish_new(stage,root,*,blocked=None,cancel=None,preferred='link',allow_reservation=False,expected_tip=None,_fault=None,_id_factory=None):
    """Return exact published id/method/durability. Call only on verified closed
    staging DB. `blocked(id)` checks deletion tombstones. `allow_reservation`
    requires all writers use this lock and all direct/shelf reads are gated.
    No cancel is checked after atomic publication; it is already committed.
    """
    root=_root(root);_cancel(cancel);p,info=_stage(stage,root,expected_tip);factory=_id_factory or (lambda:uuid.uuid4().hex)
    need(preferred in ('link','rename_noreplace','reservation'),'publication_method','未知存档发布方法。')
    order=['link','rename_noreplace'] if preferred=='link' else ['rename_noreplace','link'] if preferred=='rename_noreplace' else []
    if allow_reservation:order.append('reservation_replace')
    last_errno=None
    with _lock(root):
        for _ in range(12):
            _cancel(cancel);id=factory();need(isinstance(id,str) and ID.fullmatch(id),'publication_id','存档ID无效。');dst=_target(root,id)
            if callable(blocked) and blocked(id) or os.path.lexists(dst) or os.path.lexists(_name(root,id,'plan')) or os.path.lexists(_name(root,id,'reserve')):continue
            collided=False
            for method in order:
                _cancel(cancel);_check_stage_identity(p,info)
                if method=='reservation_replace':
                    try:return _reservation(root,p,dst,info,cancel,_fault)
                    except FileExistsError:collided=True;break
                try:
                    if method=='link':os.link(p,dst)
                    else:_rename_noreplace(p,dst)
                except FileExistsError:collided=True;break
                except OSError as e:
                    if _published(dst,info):return _done(root,p,dst,info,method,'发布系统调用异常但已核实完整存档。')
                    last_errno=e.errno
                    if e.errno in UNSUPPORTED:continue
                    raise PublishError('publication_io','发布存档失败，原有存档未修改（errno '+str(e.errno)+'）。',cause_errno=e.errno) from None
                try:_fault_call(_fault,'atomic_committed')
                except Exception:return _done(root,p,dst,info,method,'发布后附加步骤异常；已核实完整存档。')
                return _done(root,p,dst,info,method)
            if collided:continue
            raise PublishError('publication_unsupported','此文件系统不支持安全无覆盖发布；没有创建未验证的世界（errno '+str(last_errno)+'）。',cause_errno=last_errno)
    raise PublishError('publication_collision','未能分配新存档ID；已有存档保持原样。')
