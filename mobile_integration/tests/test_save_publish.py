import errno,hashlib,json,os,sqlite3,subprocess,sys,tempfile,time,unittest,uuid
from pathlib import Path
from unittest.mock import patch
BASE=Path(__file__).resolve().parents[1]
sys.path[:0]=[os.environ['TW_TEST_PACKAGE_ROOT']] if 'TW_TEST_PACKAGE_ROOT' in os.environ else [str(BASE/'assets')]
import save_publish as pub
CHILD_ENV={**os.environ,"PYTHONPATH":str(Path(pub.__file__).resolve().parent)+os.pathsep+os.environ.get("PYTHONPATH","")}

A='a'*32;B='b'*32

def staged(root,label='sample'):
    parent=Path(tempfile.mkdtemp(prefix='.tw-test-',dir=root));p=parent/'world.sqlite'
    with sqlite3.connect(p) as db:
        db.execute('PRAGMA journal_mode=WAL');db.execute('CREATE TABLE log(seq INTEGER PRIMARY KEY,body TEXT,hash TEXT)')
        body=json.dumps({'kind':'root','name':label},sort_keys=True);h=hashlib.sha256(body.encode()).hexdigest();db.execute('INSERT INTO log VALUES(1,?,?)',(body,h));db.commit();tip=pub.seal_sqlite(db)
    db.close();return p,tip

def unsupported(*a,**kw):raise OSError(errno.EPERM,'synthetic prohibited link')
def norename(*a,**kw):raise OSError(errno.ENOSYS,'synthetic missing renameat2')

class Tests(unittest.TestCase):
 def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
 def runpub(self,p,tip,**kw):return pub.publish_new(p,self.root,expected_tip=tip,**kw)
 def checkdb(self,path,tip):
    with sqlite3.connect(path) as db:self.assertEqual(db.execute('SELECT seq,hash FROM log').fetchone(),tip);self.assertEqual(db.execute('PRAGMA integrity_check(1)').fetchone(),('ok',))
 def no_final(self):self.assertFalse(list(self.root.glob('[0-9a-f]*.sqlite')))
 def test_actual_link_and_noreplace_collision(self):
    p,tip=staged(self.root);r=self.runpub(p,tip,preferred='link',_id_factory=lambda:A);self.assertEqual(r['method'],'link');self.checkdb(self.root/(A+'.sqlite'),tip);original=(self.root/(A+'.sqlite')).read_bytes()
    q,t=staged(self.root,'another');ids=iter((A,B));r2=self.runpub(q,t,preferred='rename_noreplace',_id_factory=lambda:next(ids));self.assertIn(r2['method'],('rename_noreplace','link'));self.checkdb(self.root/(B+'.sqlite'),t);self.assertEqual((self.root/(A+'.sqlite')).read_bytes(),original)
    # Prove actual OS no-replace call rejects already existing target, rather
    # than relying only on preflight collision check.
    q,t=staged(self.root,'third')
    try:pub._rename_noreplace(q,self.root/(A+'.sqlite'))
    except OSError as e:self.assertIn(e.errno,{errno.EEXIST,errno.ENOSYS,errno.EINVAL,getattr(errno,'EOPNOTSUPP',95)})
    else:self.fail('renameat2 replaced existing destination')
    self.assertEqual((self.root/(A+'.sqlite')).read_bytes(),original)
 def test_link_denied_rename_fallback_actual(self):
    p,t=staged(self.root)
    with patch.object(pub.os,'link',unsupported):
        r=self.runpub(p,t,preferred='link',_id_factory=lambda:A)
    self.assertEqual(r['method'],'rename_noreplace');self.checkdb(self.root/(A+'.sqlite'),t)
 def test_both_unsupported_no_partial_without_opt_in(self):
    p,t=staged(self.root)
    with patch.object(pub.os,'link',unsupported),patch.object(pub,'_rename_noreplace',norename):
        with self.assertRaises(pub.PublishError) as e:self.runpub(p,t)
    self.assertEqual(e.exception.code,'publication_unsupported');self.no_final();self.assertTrue(p.is_file())
 def test_guarded_reservation_real_commit(self):
    p,t=staged(self.root)
    with patch.object(pub.os,'link',unsupported),patch.object(pub,'_rename_noreplace',norename):
        r=self.runpub(p,t,preferred='rename_noreplace',allow_reservation=True,_id_factory=lambda:A)
    self.assertEqual(r['method'],'reservation_replace');self.checkdb(self.root/(A+'.sqlite'),t);self.assertFalse(pub.is_publish_pending(self.root,A));self.assertFalse(list(self.root.glob('.tw-publish-*.plan')))
 def test_real_two_processes_same_uuid_and_tombstone(self):
    p,t=staged(self.root,'first concurrent');q,u=staged(self.root,'second concurrent');go=self.root/'.test-start';code="""import os,sys,time,json,save_publish as p
root,stage,rev,tip,end,go=sys.argv[1:];ids=iter(('a'*32,end))
while not os.path.exists(go):time.sleep(.005)
print(json.dumps(p.publish_new(stage,root,preferred='reservation',allow_reservation=True,expected_tip=(int(rev),tip),_id_factory=lambda:next(ids))))"""
    procs=[subprocess.Popen([sys.executable,'-B','-c',code,str(self.root),str(stage),str(tip[0]),tip[1],end,str(go)],cwd=Path(__file__).parent,env=CHILD_ENV,stdout=subprocess.PIPE,text=True) for stage,tip,end in [(p,t,B),(q,u,'c'*32)]];go.touch()
    results=[]
    for process,tip in zip(procs,(t,u)):
        stdout,_=process.communicate(timeout=15);self.assertEqual(process.returncode,0);r=json.loads(stdout);results.append(r['id']);self.checkdb(self.root/(r['id']+'.sqlite'),tip)
    self.assertEqual(len(set(results)),2);self.assertIn(A,results)
    p,t=staged(self.root,'tombstone');ids=iter(('d'*32,'e'*32));r=self.runpub(p,t,blocked=lambda id:id=='d'*32,preferred='reservation',allow_reservation=True,_id_factory=lambda:next(ids));self.assertEqual(r['id'],'e'*32);self.assertFalse((self.root/('d'*32+'.sqlite')).exists())
 def test_real_race_existing_target_after_planning_no_clobber(self):
    p,t=staged(self.root,'new');existing,oldtip=staged(self.root,'old');prior=existing.read_bytes();done={'value':False}
    def point(where):
        if where=='planned' and not done['value']:
            done['value']=True;os.link(existing,self.root/(A+'.sqlite'))
    ids=iter((A,B));r=self.runpub(p,t,preferred='reservation',allow_reservation=True,_id_factory=lambda:next(ids),_fault=point);self.assertEqual(r['id'],B);self.assertEqual((self.root/(A+'.sqlite')).read_bytes(),prior);self.checkdb(self.root/(B+'.sqlite'),t)
 def test_cancel_and_invalid_or_unsealed_stage(self):
    p,t=staged(self.root)
    with self.assertRaises(pub.PublishError):self.runpub(p,t,cancel=lambda:True)
    self.no_final()
    with self.assertRaises(pub.PublishError):self.runpub(p,(2,t[1]))
    self.no_final()
    Path(str(p)+'-wal').touch()
    with self.assertRaises(pub.PublishError) as e:self.runpub(p,t)
    self.assertEqual(e.exception.code,'sqlite_sidecar');self.no_final()
 def test_reserved_cancel_cleanup_no_unknown_delete(self):
    p,t=staged(self.root);flag={'cancel':False}
    def point(where):
        if where=='reservation_durable':flag['cancel']=True
    with self.assertRaises(pub.PublishError):self.runpub(p,t,preferred='reservation',allow_reservation=True,_id_factory=lambda:A,cancel=lambda:flag['cancel'],_fault=point)
    self.no_final();self.assertFalse(list(self.root.glob('.tw-publish-*.plan')))
    p,t=staged(self.root)
    def replace_unknown(where):
        if where=='reservation_durable':
            dst=self.root/(A+'.sqlite');dst.unlink();dst.write_bytes(b'UNRELATED')
    with self.assertRaises(pub.PublishError):self.runpub(p,t,preferred='reservation',allow_reservation=True,_id_factory=lambda:A,_fault=replace_unknown)
    self.assertEqual((self.root/(A+'.sqlite')).read_bytes(),b'UNRELATED');self.assertTrue(pub.is_publish_pending(self.root,A));self.assertEqual(pub.recover(self.root)[0]['status'],'unresolved_reservation_kept')
 def test_postcommit_failure_returns_complete_with_warning(self):
    p,t=staged(self.root)
    def point(where):
        if where=='atomic_committed':raise OSError(errno.EIO,'synthetic postcommit')
    res=self.runpub(p,t,preferred='link',_id_factory=lambda:A,_fault=point);self.assertEqual(res['id'],A);self.assertTrue(res['warnings']);self.checkdb(self.root/(A+'.sqlite'),t)
 def test_unsupported_dirsync_precommit_only_for_reservation(self):
    p,t=staged(self.root)
    with patch.object(pub,'_sync_dir',side_effect=OSError(errno.EINVAL,'synthetic unsupported directory fsync')):
        with self.assertRaises(OSError):self.runpub(p,t,preferred='reservation',allow_reservation=True,_id_factory=lambda:A)
    self.no_final()
    p,t=staged(self.root)
    with patch.object(pub,'_sync_dir',side_effect=OSError(errno.EINVAL,'synthetic unsupported directory fsync')):
        r=self.runpub(p,t,preferred='link',_id_factory=lambda:B)
    self.assertFalse(r['directory_synced']);self.assertTrue(r['warnings']);self.checkdb(self.root/(B+'.sqlite'),t)
 def crash(self,point):
    p,t=staged(self.root);code='''import os,sys,save_publish as p\nroot,stage,point,rev,tip=sys.argv[1:]\np.publish_new(stage,root,preferred='reservation',allow_reservation=True,expected_tip=(int(rev),tip),_id_factory=lambda:'a'*32,_fault=lambda s:os._exit(73) if s==point else None)'''
    r=subprocess.run([sys.executable,'-B','-c',code,str(self.root),str(p),point,str(t[0]),t[1]],cwd=Path(__file__).parent,env=CHILD_ENV);self.assertEqual(r.returncode,73);return t
 def test_process_death_after_plan_before_reservation(self):
    self.crash('planned');self.no_final();self.assertEqual(pub.recover(self.root)[0]['status'],'aborted_clean');self.no_final()
 def test_process_death_in_exclusive_gap_never_deletes_unknown(self):
    self.crash('exclusive_open');dst=self.root/(A+'.sqlite');self.assertEqual(dst.stat().st_size,0);self.assertTrue(pub.is_publish_pending(self.root,A));self.assertEqual(pub.recover(self.root)[0]['status'],'unresolved_reservation_kept');self.assertTrue(dst.exists())
 def test_process_death_after_durable_sentinel_clean(self):
    self.crash('reservation_durable');self.assertTrue((self.root/(A+'.sqlite')).exists());self.assertEqual(pub.recover(self.root)[0]['status'],'owned_reservation_removed');self.no_final()
 def test_process_death_after_atomic_replace_keeps_db(self):
    t=self.crash('replacement_committed');self.assertEqual(pub.recover(self.root)[0]['status'],'published_recovered');self.checkdb(self.root/(A+'.sqlite'),t);self.assertFalse(pub.is_publish_pending(self.root,A));self.assertFalse(list(self.root.glob('.tw-publish-*.plan')))

if __name__=='__main__':unittest.main()
