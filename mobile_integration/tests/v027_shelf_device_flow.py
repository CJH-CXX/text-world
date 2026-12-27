"""V027 native shelf + two-stage hard-delete test on an isolated Android emulator.

No user data, credentials, network, providers, test-mode API responses or
production keys. The deliberate failure is a real SQLite trigger installed in
only the fresh synthetic Android transcript DB, so retry must pass the same
production deletion path after an actual process restart.
"""
from device_flow import snap,state,sh,query,cmd,art
from v026_device_flow import locate,find,tap,menu
from v022_device_flow import coords
from pathlib import Path
import os,re,sqlite3,subprocess,tempfile,time,xml.etree.ElementTree as ET

PKG='com.lumen.textworld.next'
DATA='/data/user/0/'+PKG
START=PKG+'/com.lumen.textworld.MainActivity'
A_TITLE='ShelfFixtureA'
A_RENAMED='ShelfFixtureRenamed'
B_TITLE='ShelfFixtureB'
ID=re.compile(r'[0-9a-f]{32}\Z')
TRIGGER='tw_synthetic_delete_retry'

def exact(label,scroll=False,steps=18):
    return locate(lambda tree:next((n for n in tree.iter('node') if n.get('text')==label or n.get('content-desc')==label),None),label,steps,scroll)

def tapx(label,scroll=False):
    coords(exact(label,scroll))

def button(label,scroll=False):
    n=locate(lambda t:next((v for v in t.iter('node') if v.get('class')=='android.widget.Button' and v.get('text')==label and v.get('enabled')=='true'),None),label+' button',18,scroll)
    coords(n)

def visible(label):
    return bool(query(state(),label))

def absent(label):
    for _ in range(10):
        if not visible(label):return
        time.sleep(.5)
    raise AssertionError('Should not be visible: '+label)

def shelf():
    if not visible('本机世界 ·'):
        menu('书架')
    find('本机世界 ·',22)
    # Shelf still loads read-only legacy rows in a serialized request. Avoid
    # tapping a blocked action while that genuine background read finishes.
    time.sleep(1.0)

def text_input(title):
    n=locate(lambda tree:next((x for x in tree.iter('node') if x.get('class')=='android.widget.EditText'),None),'editable fixture name',18,True)
    before=n.get('text','')
    coords(n);sh('input','keyevent','123')
    # Renaming is a native pre-filled editor; setSelectAllOnFocus may select
    # all text. The end + DEL sequence works independent of the IME.
    if before in (A_TITLE,B_TITLE,A_RENAMED):
        for _ in before:sh('input','keyevent','67')
    sh('input','text',title);find(title,15)
    sh('input','keyevent','4')

def create(title,genre):
    menu('发现题材');tap(genre,True);text_input(title)
    tap('下一步 · 角色设定',True);tap('预览开篇',True);tap('确认进入')
    exact('剧情互动',steps=26)
    shelf();exact('管理 '+title,scroll=True)
    snap('shelf-created-'+title)

def manage(title):
    shelf();tapx('管理 '+title,True)
    find('世界管理',18)

def menu_action(label):
    # Explicit row text; if compressed UIAutomator exposes only its accessible
    # parent, use the exact action prefix (not the dialog title).
    n=locate(lambda tree:next((v for v in tree.iter('node') if
          v.get('text')==label or v.get('content-desc','').startswith(label+'，')),None),label,18,True)
    coords(n)

def open_preview(title,archived=False):
    if archived:
        shelf()
        if not visible('管理 '+title):tapx('展开回收站',True)
        tapx('管理 '+title,True)
        find('回收站 · 已隐藏')
    else:
        manage(title)
    menu_action('永久删除');exact('永久删除世界？')
    tapx('核对删除范围')
    exact('最终确认 · 不可恢复',steps=18)
    label=find('世界编号：').get('text','')
    ident=label.removeprefix('世界编号：').strip()
    assert ID.fullmatch(ident),label
    return ident

def root_emulator():
    # This test performs fixture fault-injection on app-private files; only a
    # disposable CI emulator, never a user's connected mobile device, qualifies.
    assert os.environ.get('TW_QA_ONLY')=='1','QA only'
    assert os.environ.get('ANDROID_SERIAL','').startswith('emulator-'),'QA emulator serial only'
    assert sh('getprop','ro.kernel.qemu').decode().strip()=='1'
    assert sh('getprop','ro.build.type').decode().strip() in ('eng','userdebug')
    cmd('root');cmd('wait-for-device')
    assert sh('id','-u').decode().strip()=='0','AOSP emulator root not available; not a passing test'
    # No production data: this script itself creates the only worlds it will
    # modify, and checks their exact IDs/counts before fault injection.
    canonical=sh('readlink','-f',DATA).decode().strip()
    assert canonical.endswith('/'+PKG),canonical
    sh('settings','put','secure','show_ime_with_hard_keyboard','1')

def stop():
    sh('am','force-stop',PKG);time.sleep(.3)

def start():
    sh('am','start','-W','-n',START)
    locate(lambda t:t if query(t,'剧情互动') or query(t,'从哪里开始') else None,'app boot',26)

def exists(path):
    # test -f is a pure read; distinguish absence from inaccessible app dir.
    try:sh('test','-f',path);return True
    except subprocess.CalledProcessError:return False

def copy_database(remote,local):
    assert exists(remote),remote
    for suffix in ('','-wal','-shm'):
        if exists(remote+suffix):cmd('pull',remote+suffix,str(local)+suffix)
    return local

def snapshot():
    with tempfile.TemporaryDirectory(prefix='tw-v027-native-log-') as d:
        doc=copy_database(DATA+'/databases/story-transcript.db',Path(d)/'native.db')
        with sqlite3.connect(doc) as db:
            db.execute('PRAGMA query_only=ON')
            cols=[r[1] for r in db.execute('PRAGMA table_info(turns)')]
            assert 'world' in cols and 'rev' in cols and 'prose' in cols,cols
            rows=db.execute('SELECT * FROM turns ORDER BY world,rev').fetchall()
    return rows

def tombstone(ident,state_value):
    with tempfile.TemporaryDirectory(prefix='tw-v027-tomb-') as d:
        p=copy_database(DATA+'/files/m9-worlds/world-delete.db',Path(d)/'tomb.db')
        with sqlite3.connect(p) as db:
            row=db.execute('SELECT state FROM deletions WHERE world=?',(ident,)).fetchone()
            assert row==(state_value,),row

def rewrite_synthetic_db(a,b,block):
    """Real SQLite fault-path, isolated app stopped, validated synthetic IDs.

    The source DB is backed up via sqlite backup (includes WAL rows), updated
    using standard SQLite, and copied back to the *same exact test DB* only.
    No real save ledger, private user data, or production device is touched.
    """
    assert a!=b and ID.fullmatch(a) and ID.fullmatch(b)
    remote=DATA+'/databases/story-transcript.db'
    with tempfile.TemporaryDirectory(prefix='tw-v027-fault-') as d:
        root=Path(d);src=copy_database(remote,root/'original.db');fixed=root/'fixture.db'
        with sqlite3.connect(src) as db,sqlite3.connect(fixed) as alt:
            rows=db.execute('SELECT DISTINCT world FROM turns').fetchall()
            ids={x[0] for x in rows};assert ids=={a,b},ids
            db.backup(alt);alt.execute('PRAGMA journal_mode=DELETE')
            if block:alt.execute('CREATE TRIGGER '+TRIGGER+' BEFORE DELETE ON turns BEGIN SELECT RAISE(ABORT,\'synthetic cleanup blocked\'); END')
            else:alt.execute('DROP TRIGGER '+TRIGGER)
            alt.commit();assert alt.execute('PRAGMA integrity_check').fetchone()==('ok',)
        tmp='/data/local/tmp/tw-shelf-fixture-'+a+'.db'
        cmd('push',str(fixed),tmp)
        # Original destination already exists and retains its ownership/mode.
        sh('cp',tmp,remote)
        sh('rm','-f',tmp,remote+'-wal',remote+'-shm',remote+'-journal')

def run():
    root_emulator()
    # This module creates its *own* two fixture saves. Run after a FRESH QA
    # install (no baseline world). Destructive tests never target old worlds.
    exact('从哪里开始？',steps=22)
    create(A_TITLE,'宗门收徒');create(B_TITLE,'人工智能')
    shelf();manage(A_TITLE);menu_action('重命名');exact('重命名世界')
    text_input(A_RENAMED);tapx('保存');exact('管理 '+A_RENAMED,True);snap('shelf-renamed')

    manage(A_RENAMED);menu_action('移入回收站');exact('移入回收站')
    # Menu row and confirmation share the label; here the actual confirmation
    # is a BUTTON with the exact text, never the management-row text.
    button('移入回收站');find('回收站 · 1',22,True)
    absent('管理 '+A_RENAMED)
    tapx('展开回收站',True);exact('管理 '+A_RENAMED,True);snap('shelf-trash-expanded')
    tapx('管理 '+A_RENAMED,True);find('回收站 · 已隐藏');menu_action('恢复到书架')
    exact('管理 '+A_RENAMED,True);find('回收站 · 0',22,True);snap('shelf-restored')

    # Cancel both confirmations, independently, then record exact ID of target
    # and bystander through ordinary previews; no destruction occurs here.
    manage(A_RENAMED);menu_action('永久删除');exact('永久删除世界？')
    tapx('取消');exact('管理 '+A_RENAMED,True)
    a=open_preview(A_RENAMED);snap('shelf-final-cancel');tapx('取消')
    b=open_preview(B_TITLE);tapx('取消');assert a!=b
    stop();before=snapshot();assert {x[0] for x in before}=={a,b}
    assert exists(DATA+'/files/m9-worlds/'+a+'.sqlite')
    assert exists(DATA+'/files/m9-worlds/'+b+'.sqlite')
    b_rows=[x for x in before if x[0]==b]
    # Fault injection: keep all native rows while one real cleanup is blocked.
    rewrite_synthetic_db(a,b,True);start()
    assert open_preview(A_RENAMED)==a;tapx('永久删除')
    exact('删除尚未完成',steps=22);snap('shelf-delete-pending-confirmed');tapx('取消')
    find('仍待清理',18,True);absent('管理 '+A_RENAMED)
    exact('管理 '+B_TITLE,True);snap('shelf-pending-list')
    stop();tombstone(a,'started')
    assert [x for x in snapshot() if x[0]==b]==b_rows
    assert any(x[0]==a for x in snapshot()),'Blocked native cleanup must not be hidden as success'
    # Remove deliberate blocker from the real native DB while the app is stopped.
    rewrite_synthetic_db(a,b,False);start();shelf()
    find('仍待清理',24,True);tapx('核对并重试清理',True)
    exact('继续清理已确认删除的世界？');tapx('核对删除范围')
    exact('确认继续清理');ident=find('世界编号：').get('text','').removeprefix('世界编号：').strip()
    assert ident==a;tapx('继续清理')
    find('本机世界 · 1',22);absent('仍待清理');exact('管理 '+B_TITLE,True)
    snap('shelf-retry-success')
    stop();tombstone(a,'deleted')
    assert not exists(DATA+'/files/m9-worlds/'+a+'.sqlite')
    for suffix in ('-wal','-shm','-journal'):
        assert not exists(DATA+'/files/m9-worlds/'+a+'.sqlite'+suffix)
    assert exists(DATA+'/files/m9-worlds/'+b+'.sqlite')
    assert snapshot()==b_rows,'Native Android log rows for deleted world must be absent; bystander intact'
    start();shelf();find('本机世界 · 1',22);exact('管理 '+B_TITLE,True)
    absent('仍待清理');absent('管理 '+A_RENAMED);snap('shelf-restart-persisted')
    print('PASS: real native shelf, rename, collapsible archive/restore, both cancellation paths, exact IDs, real blocked Android transcript cleanup, durable pending, explicit retry after restart, ledger and native log target-only deletion, other world intact.',flush=True)

if __name__=='__main__':
    try:run()
    except BaseException:
        try:
            art.joinpath('shelf-failure.png').write_bytes(cmd('exec-out','screencap','-p'))
            art.joinpath('shelf-failure.xml').write_bytes(ET.tostring(state(),encoding='utf-8'))
        except Exception:pass
        raise
