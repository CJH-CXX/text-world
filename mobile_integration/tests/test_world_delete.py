"""Permanent-deletion regression on isolated, entirely synthetic saves.
No real user files, keys, history, network or paid model requests.
"""
import json,os,sqlite3,subprocess,sys,tempfile,unittest,uuid
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
BASE=Path(__file__).resolve().parents[1]
sys.path[:0]=[os.environ['TW_TEST_PACKAGE_ROOT']] if 'TW_TEST_PACKAGE_ROOT' in os.environ else [
    str(BASE/'assets'),str(BASE.parent),str(BASE.parent/'lite_engine')]
import mobile,lite,world_delete as deletion,world_backup,world_advisor,world_editor
from lite import LiteWorld
from ane_engine import Studio
from billing import reserve,settle
from mobile_episode import setup as episode_setup,source as episode_source

class DeleteTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)
        self.addCleanup(mobile.WORLD_POOL.close)
        self.q('set_budget',settings={'daily_yuan':'0','turn_yuan':'0','tariff':'custom',
                  'custom_model':'deepseek-flash','hit_per_m':'1','miss_per_m':'2','out_per_m':'3'})
    def q(self,op,**kw):return mobile.handle(dict(op=op,root=str(self.root),**kw))
    def raw(self,op,**kw):return json.dumps(dict(op=op,root=str(self.root),**kw),ensure_ascii=False)
    def new(self,label):
        p=self.q('preview',source='合成删除隔离测试'+label,
                 config={'family':'都市日常','seed':42,'title':'合成世界'+label})
        return self.q('create',token=p['token'],mode='ultra')['id']
    def facts(self,ident):
        with closing(LiteWorld(self.root/(ident+'.sqlite'),offline=True)) as w:return w.kernel.records()
    def enrich(self,ident,tag):
        v=self.q('read',id=ident)
        v=self.q('act',id=ident,revision=v['revision'],intent='取水',display_words='SUBMISSION_'+tag)
        self.q('world_rename',id=ident,title='SHELF_'+tag)
        for kind,text in [('title','TITLE_'+tag),('direction','DIRECTIVE_'+tag)]:
            p=self.q('advisor_preview',id=ident,proposal={'kind':kind,'text':text})
            self.q('advisor_confirm',id=ident,token=p['token'],revision=p['revision'])
        with closing(LiteWorld(self.root/(ident+'.sqlite'),offline=True)) as w:
            result=world_advisor.ask(self.root,ident,w,'CHAT_'+tag,lambda *a:(
                {'answer':'ANSWER_'+tag,'refs':[]},{}),'request-'+tag)
            self.assertEqual(result['answer'],'ANSWER_'+tag)
            with closing(Studio(self.root/'reader.db')) as st:
                episode_setup(st)
                cur=st.render(w.kernel,ident,mobile.PLAYER,'a',after=v['revision']-1)
                self.assertTrue(cur['text'])
                review=st.feedback(mobile.PLAYER,cur['passage_id'],'手动改写',
                    revision='PRIVATE_EXAMPLE_'+tag,approve_example=True)
                self.assertTrue(review['example_id'])
                with st.db:
                    st.db.execute('INSERT OR REPLACE INTO mobile_episode_cache VALUES(?,?,?,?,?)',
                                  (ident,v['revision'],episode_source(w.kernel,v['revision']),'completed',
                                   json.dumps({'text':'EPISODE_'+tag})))
                return cur['passage_id'],review['example_id']
    def rows(self,name,table,where='',params=()):
        p=self.root/name
        if not p.exists():return []
        with closing(sqlite3.connect(p)) as db:
            if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(table,)).fetchone():return []
            return db.execute('SELECT * FROM '+table+(' WHERE '+where if where else ''),params).fetchall()
    def assert_clean(self,ident,passage,example):
        for suffix in ('','-wal','-shm','-journal'):
            self.assertFalse((self.root/(ident+'.sqlite'+suffix)).exists())
        for name,table,col in (
            ('submissions.db','submissions','world'),('world_advisor.db','messages','world_id'),
            ('world_advisor.db','advisor_requests','world_id'),('world_editor.db','edits','world'),
            ('world-shelf.db','shelf','world'),('reader.db','mobile_episode_cache','world'),
            ('reader.db','mobile_render_cache','world'),('reader.db','ane_passage','world'),
            ('reader.db','ane_feedback','passage'),('reader.db','ane_example','id'),
            ('reader.db','ane_fts','rowid')):
            val=passage if col=='passage' else example if table in ('ane_example','ane_fts') else ident
            self.assertEqual(self.rows(name,table,col+'=?',(val,)),[],(name,table))
    def child(self,code,payload):
        env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1'}
        env['PYTHONPATH']=os.pathsep.join([str(Path(mobile.__file__).parent),str(Path(lite.__file__).parent),str(BASE.parent)])
        return subprocess.run([sys.executable,'-c',code],input=json.dumps(payload),text=True,capture_output=True,env=env,timeout=15)

    def test_permanent_target_only_real_data_and_external_export(self):
        a,b=self.new('A'),self.new('B')
        ap,ae=self.enrich(a,'A');bp,be=self.enrich(b,'B')
        backup=self.q('backup_export',id=a)['content']
        export=self.root/('textworld-'+a+'.twbackup.json');export.write_text(backup)
        credential=self.root/'synthetic-device-settings.json';credential.write_text('NOT_A_REAL_KEY_GLOBAL_PREFS')
        req=reserve(self.root,'deepseek-flash','synthetic-billing',100,10)
        settle(self.root,req,{'prompt_tokens':40,'prompt_cache_hit_tokens':30,'prompt_cache_miss_tokens':10,'completion_tokens':5})
        before_b=self.facts(b);before_a=self.facts(a)
        global_tables={t:self.rows('reader.db',t) for t in ('ane_profile','ane_weight','ane_skill','ane_active','mobile_episode_profile')}
        global_examples=self.rows('reader.db','ane_example','scope=?',('',))
        bills=self.q('usage')
        target_rows=self.rows('world_editor.db','edits','world=?',(a,))
        other={
            ('submissions.db','submissions','world'):self.rows('submissions.db','submissions','world=?',(b,)),
            ('world_advisor.db','messages','world_id'):self.rows('world_advisor.db','messages','world_id=?',(b,)),
            ('world_advisor.db','advisor_requests','world_id'):self.rows('world_advisor.db','advisor_requests','world_id=?',(b,)),
            ('world_editor.db','edits','world'):self.rows('world_editor.db','edits','world=?',(b,)),
            ('world-shelf.db','shelf','world'):self.rows('world-shelf.db','shelf','world=?',(b,)),
            ('reader.db','mobile_episode_cache','world'):self.rows('reader.db','mobile_episode_cache','world=?',(b,)),
            ('reader.db','mobile_render_cache','world'):self.rows('reader.db','mobile_render_cache','world=?',(b,)),
            ('reader.db','ane_passage','world'):self.rows('reader.db','ane_passage','world=?',(b,)),
        }
        other_feedback=self.rows('reader.db','ane_feedback','passage=?',(bp,))
        other_example=self.rows('reader.db','ane_example','id=?',(be,))
        other_fts=self.rows('reader.db','ane_fts','rowid=?',(be,))
        self.q('world_archive',id=a,confirmed=True)
        p=self.q('world_delete_preview',id=a)
        self.assertEqual((p['id'],p['title'],p['archived']),(a,'TITLE_A',True))
        self.assertIn('无法恢复',p['confirmation_text'])
        self.assertTrue((self.root/(a+'.sqlite')).is_file())
        self.assertEqual(self.facts(a),before_a)
        self.assertEqual(self.rows('world_editor.db','edits','world=?',(a,)),target_rows)
        with self.assertRaises(ValueError):
            self.q('world_delete_confirm',id=a,token=p['token'],confirmed=False)
        with self.assertRaises(ValueError):
            self.q('world_delete_confirm',id=b,token=p['token'],confirmed=True)
        self.assertFalse(deletion.is_blocked(self.root,a))
        with patch.object(lite,'open_model',side_effect=AssertionError('delete must not call provider')):
            result=self.q('world_delete_confirm',id=a,token=p['token'],confirmed=True)
        self.assertTrue(result['deleted'],result)
        self.assertEqual(result['status'],'deleted')
        self.assert_clean(a,ap,ae)
        self.assertEqual(self.facts(b),before_b)
        for (name,table,col),rows in other.items():
            self.assertEqual(self.rows(name,table,col+'=?',(b,)),rows,(name,table))
        self.assertEqual(self.rows('reader.db','ane_feedback','passage=?',(bp,)),other_feedback)
        self.assertEqual(self.rows('reader.db','ane_example','id=?',(be,)),other_example)
        self.assertEqual(self.rows('reader.db','ane_fts','rowid=?',(be,)),other_fts)
        self.assertEqual({t:self.rows('reader.db',t) for t in global_tables},global_tables)
        self.assertEqual(self.rows('reader.db','ane_example','scope=?',('',)),global_examples)
        self.assertEqual(self.q('usage'),bills)
        self.assertEqual(export.read_text(),backup)
        self.assertEqual(credential.read_text(),'NOT_A_REAL_KEY_GLOBAL_PREFS')
        self.assertEqual([v['id'] for v in self.q('shelf')['worlds']],[b])
        self.assertEqual(self.q('shelf')['archived_worlds'],[])
        self.assertEqual(self.q('shelf')['pending_cleanup_worlds'],[])
        for op in ('read','world_restore','backup_export','advisor_history'):
            with self.assertRaises(ValueError):self.q(op,id=a)
        self.assertEqual(self.q('world_delete_confirm',id=a,token=p['token'],confirmed=True),result)
        self.assertNotIn((self.root/(a+'.sqlite')).resolve(),mobile.WORLD_POOL.cache)
        # Permanent app deletion leaves no title or story content in tombstone.
        tomb=self.rows('world-delete.db','deletions','world=?',(a,))
        self.assertEqual(len(tomb),1)
        self.assertNotIn('TITLE_A',str(tomb));self.assertNotIn('CHAT_A',str(tomb))
        # New imports never reuse a tombstoned identifier.
        new=uuid.uuid4()
        with patch.object(world_backup.uuid,'uuid4',side_effect=[uuid.UUID(hex=a),new]):
            imported=self.q('backup_import',content=backup)
        self.assertEqual(imported['id'],new.hex)
        self.assertEqual(self.facts(b),before_b)

    def test_stale_confirmation_wrong_token_path_and_links(self):
        a,b=self.new('A'),self.new('B')
        before_b=self.facts(b);v=self.q('read',id=a)
        p=self.q('world_delete_preview',id=a)
        for bad in ('../billing.db','a'*31,'A'*32):
            with self.assertRaises(ValueError):self.q('world_delete_preview',id=bad)
        with self.assertRaises(ValueError):self.q('world_delete_confirm',id=a,token='0'*48,confirmed=True)
        self.q('act',id=a,revision=v['revision'],intent='取水')
        with self.assertRaises(ValueError):self.q('world_delete_confirm',id=a,token=p['token'],confirmed=True)
        self.assertFalse(deletion.is_blocked(self.root,a))
        p=self.q('world_delete_preview',id=a)
        self.q('world_rename',id=a,title='更新后的显示名称')
        with self.assertRaises(ValueError):self.q('world_delete_confirm',id=a,token=p['token'],confirmed=True)
        alias='f'*32;(self.root/(alias+'.sqlite')).symlink_to(self.root/(b+'.sqlite'))
        with self.assertRaises(ValueError):self.q('world_delete_preview',id=alias)
        self.assertEqual(self.facts(b),before_b)
        (self.root/(alias+'.sqlite')).unlink()
        p=self.q('world_delete_preview',id=a)
        # Unexpected companion link is never followed or removed.
        companion=self.root/(a+'.sqlite-wal')
        if companion.exists():companion.unlink()
        companion.symlink_to(self.root/(b+'.sqlite'))
        with self.assertRaises(ValueError):self.q('world_delete_confirm',id=a,token=p['token'],confirmed=True)
        self.assertTrue(companion.is_symlink());self.assertEqual(self.facts(b),before_b)
        companion.unlink()
        self.assertFalse(deletion.is_blocked(self.root,a))

    def test_inflight_host_request_and_expired_confirmation_no_delete(self):
        a=self.new('A');v=self.q('read',id=a);p=self.q('world_delete_preview',id=a)
        before=self.facts(a)
        with deletion.operation():
            with self.assertRaisesRegex(ValueError,'正在运行'):self.q('world_delete_preview',id=a)
            with self.assertRaisesRegex(ValueError,'正在运行'):self.q('world_delete_confirm',id=a,token=p['token'],confirmed=True)
        self.assertEqual(self.facts(a),before)
        seen=[]
        def sink(raw):
            e=json.loads(raw)
            if e.get('stage')=='settling':
                seen.append(json.loads(mobile.dispatch(self.raw('world_delete_confirm',id=a,token=p['token'],confirmed=True))))
        r=json.loads(mobile.dispatch(self.raw('act',id=a,revision=v['revision'],intent='取水'),sink,lambda:False))
        self.assertTrue(r['ok'],r)
        self.assertEqual(len(seen),1);self.assertFalse(seen[0]['ok'])
        p=self.q('world_delete_preview',id=a)
        with patch.object(deletion.time,'monotonic',return_value=10**20):
            with self.assertRaises(ValueError):self.q('world_delete_confirm',id=a,token=p['token'],confirmed=True)
        self.assertFalse(deletion.is_blocked(self.root,a))

    def test_partial_cleanup_retry_tombstone_blocks_world(self):
        a,b=self.new('A'),self.new('B');ap,ae=self.enrich(a,'A');before_b=self.facts(b)
        p=self.q('world_delete_preview',id=a)
        with patch.object(deletion,'_cleanup_reader',side_effect=OSError('synthetic interrupted disk')):
            partial=self.q('world_delete_confirm',id=a,token=p['token'],confirmed=True)
        self.assertEqual(partial['status'],'pending_cleanup');self.assertFalse(partial['deleted'])
        self.assertTrue((self.root/(a+'.sqlite')).exists())
        self.assertTrue(deletion.is_blocked(self.root,a))
        self.assertEqual([x['id'] for x in self.q('shelf')['pending_cleanup_worlds']],[a])
        for op in ('read','world_restore','world_archive','backup_export','advisor_history'):
            with self.assertRaises(ValueError):self.q(op,id=a)
        deletion._PREVIEWS.clear()
        retry=self.q('world_delete_preview',id=a)
        self.assertEqual(retry['status'],'pending_cleanup');self.assertEqual(retry['revision'],0)
        self.assertTrue(self.q('world_delete_confirm',id=a,token=retry['token'],confirmed=True)['deleted'])
        self.assert_clean(a,ap,ae);self.assertEqual(self.facts(b),before_b)


    def android_layout(self):
        # Real Android path shape, entirely under this test's temp directory.
        app=self.root/'com.lumen.textworld.next'
        self.root=app/'files'/'m9-worlds';self.root.mkdir(parents=True)
        target=app/'databases'/'story-transcript.db';target.parent.mkdir()
        return target

    def transcript_db(self,target,a,b,version=2):
        with closing(sqlite3.connect(target)) as db,db:
            db.execute('CREATE TABLE turns(world TEXT NOT NULL, rev INTEGER NOT NULL, player TEXT, prose TEXT, clock INTEGER, outcome TEXT'
                       + (", editorial TEXT DEFAULT ''" if version>=2 else '')
                       + (", cards TEXT DEFAULT ''" if version>=3 else '')
                       + (", chapter_through INTEGER DEFAULT 0, chapter_refs TEXT DEFAULT ''" if version>=4 else '')
                       + ', PRIMARY KEY(world,rev))')
            db.execute('PRAGMA user_version='+str(version))
            db.executemany('INSERT INTO turns(world,rev,player,prose,clock,outcome) VALUES(?,?,?,?,?,?)',
                           [(a,1,'PLAYER_A','PRIVATE_PROSE_A',1,'A'),
                            (a,2,'PLAYER_A2','PRIVATE_PROSE_A2',2,'A'),
                            (b,1,'PLAYER_B','PRIVATE_PROSE_B',1,'B')])
            if version>=3:
                db.execute("UPDATE turns SET cards=? WHERE world=?",('[{"id":"CARD_A"}]',a))
                db.execute("UPDATE turns SET cards=? WHERE world=?",('[{"id":"CARD_B"}]',b))

            if version>=4:
                db.execute("UPDATE turns SET chapter_through=rev,chapter_refs=? WHERE world=?",('["CARD_A"]',a))
                db.execute("UPDATE turns SET chapter_through=rev,chapter_refs=? WHERE world=?",('["CARD_B"]',b))

    def test_android_transcript_exact_target_cleanup_v1_v2_v3_v4(self):
        for version in (1,2,3,4):
            with self.subTest(version=version),tempfile.TemporaryDirectory() as d:
                original=self.root
                try:
                    self.root=Path(d)
                    target=self.android_layout()
                    a,b=self.new('A'),self.new('B');self.transcript_db(target,a,b,version)
                    with closing(sqlite3.connect(target)) as db:
                        before_b=db.execute('SELECT * FROM turns WHERE world=?',(b,)).fetchall()
                    p=self.q('world_delete_preview',id=a)
                    with closing(sqlite3.connect(target)) as db:
                        self.assertEqual(db.execute('SELECT count(*) FROM turns WHERE world=?',(a,)).fetchone()[0],2)
                    self.assertTrue(self.q('world_delete_confirm',id=a,token=p['token'],confirmed=True)['deleted'])
                    with closing(sqlite3.connect(target)) as db:
                        self.assertEqual(db.execute('SELECT * FROM turns WHERE world=?',(a,)).fetchall(),[])
                        self.assertEqual(db.execute('SELECT * FROM turns WHERE world=?',(b,)).fetchall(),before_b)
                    self.assertTrue(target.is_file())
                finally:
                    mobile.WORLD_POOL.close();self.root=original

    def test_android_transcript_trigger_blocks_cleanup_and_retry_exact_id(self):
        target=self.android_layout()
        a,b=self.new('A'),self.new('B');self.transcript_db(target,a,b,4)
        with closing(sqlite3.connect(target)) as db,db:
            # Unknown trigger would delete unrelated rows; host must refuse.
            db.execute("CREATE TRIGGER unknown_delete AFTER DELETE ON turns BEGIN DELETE FROM turns WHERE world!=OLD.world; END")
            before=db.execute('SELECT * FROM turns ORDER BY world,rev').fetchall()
        p=self.q('world_delete_preview',id=a)
        pending=self.q('world_delete_confirm',id=a,token=p['token'],confirmed=True)
        self.assertEqual(pending['status'],'pending_cleanup')
        self.assertFalse(pending['deleted'])
        self.assertTrue((self.root/(a+'.sqlite')).is_file())
        self.assertEqual([x['id'] for x in self.q('shelf')['pending_cleanup_worlds']],[a])
        with closing(sqlite3.connect(target)) as db,db:
            self.assertEqual(db.execute('SELECT * FROM turns ORDER BY world,rev').fetchall(),before)
            db.execute('DROP TRIGGER unknown_delete')
        retry=self.q('world_delete_preview',id=a)
        self.assertTrue(self.q('world_delete_confirm',id=a,token=retry['token'],confirmed=True)['deleted'])
        with closing(sqlite3.connect(target)) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM turns WHERE world=?',(a,)).fetchone()[0],0)
            self.assertEqual(db.execute('SELECT count(*) FROM turns WHERE world=?',(b,)).fetchone()[0],1)

    def test_android_v3_migrated_v4_rows_pending_wrong_schema_then_retry(self):
        target=self.android_layout()
        a,b=self.new('A'),self.new('B');self.transcript_db(target,a,b,3)
        with closing(sqlite3.connect(target)) as db,db:
            legacy=db.execute('SELECT * FROM turns ORDER BY world,rev').fetchall()
            # Exact LogBook onUpgrade statements; no fabricated historical refs.
            db.execute('ALTER TABLE turns ADD COLUMN chapter_through INTEGER DEFAULT 0')
            db.execute("ALTER TABLE turns ADD COLUMN chapter_refs TEXT DEFAULT ''")
            db.execute('PRAGMA user_version=4')
            self.assertEqual(db.execute('SELECT * FROM turns ORDER BY world,rev').fetchall(),
                             [x+(0,'') for x in legacy])
            db.execute("UPDATE turns SET chapter_through=rev+1,chapter_refs=? WHERE world=?",('["VERIFIED_A"]',a))
            db.execute("UPDATE turns SET chapter_through=rev+1,chapter_refs=? WHERE world=?",('["VERIFIED_B"]',b))
            other=db.execute('SELECT * FROM turns WHERE world=?',(b,)).fetchall()
            db.execute('PRAGMA user_version=5')
        preview=self.q('world_delete_preview',id=a)
        p=self.q('world_delete_confirm',id=a,token=preview['token'],confirmed=True)
        self.assertEqual(p['status'],'pending_cleanup')
        with closing(sqlite3.connect(target)) as db,db:
            self.assertEqual(db.execute('SELECT count(*) FROM turns WHERE world=?',(a,)).fetchone()[0],2)
            self.assertEqual(db.execute('SELECT * FROM turns WHERE world=?',(b,)).fetchall(),other)
            db.execute('PRAGMA user_version=4')
        mobile.WORLD_POOL.close();deletion._PREVIEWS.clear()
        retry=self.q('world_delete_preview',id=a)
        self.assertEqual(retry['status'],'pending_cleanup');self.assertEqual(retry['revision'],0)
        self.assertTrue(self.q('world_delete_confirm',id=a,token=retry['token'],confirmed=True)['deleted'])
        with closing(sqlite3.connect(target)) as db:
            self.assertEqual(db.execute('SELECT * FROM turns WHERE world=?',(a,)).fetchall(),[])
            self.assertEqual(db.execute('SELECT * FROM turns WHERE world=?',(b,)).fetchall(),other)

    def test_android_transcript_missing_and_symlink_external_never_created_or_followed(self):
        target=self.android_layout()
        a,b=self.new('A'),self.new('B')
        p=self.q('world_delete_preview',id=a)
        self.assertTrue(self.q('world_delete_confirm',id=a,token=p['token'],confirmed=True)['deleted'])
        self.assertFalse(target.exists())
        external=target.parent.parent/'external-synthetic.db';self.transcript_db(external,b,'f'*32)
        target.symlink_to(external)
        p=self.q('world_delete_preview',id=b)
        pnd=self.q('world_delete_confirm',id=b,token=p['token'],confirmed=True)
        self.assertEqual(pnd['status'],'pending_cleanup')
        self.assertTrue(target.is_symlink())
        with closing(sqlite3.connect(external)) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM turns').fetchone()[0],3)
        target.unlink()
        retry=self.q('world_delete_preview',id=b)
        self.assertTrue(self.q('world_delete_confirm',id=b,token=retry['token'],confirmed=True)['deleted'])
        self.assertFalse(target.exists())
        with closing(sqlite3.connect(external)) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM turns').fetchone()[0],3)


    def test_real_process_exit_after_ledger_unlink_can_resume(self):
        a,b=self.new('A'),self.new('B');ap,ae=self.enrich(a,'A');before_b=self.facts(b)
        # Close cached target handles before an independent process accesses
        # this synthetic test root; actual app has a single process/idle gate.
        mobile.WORLD_POOL.close()
        code="""import json,os,sys,mobile,world_delete
q=json.loads(sys.stdin.read());root=q['root'];wid=q['id'];old=world_delete._unlink
def crash(p):
 old(p)
 if p.name==wid+'.sqlite':os._exit(77)
world_delete._unlink=crash
p=mobile.handle({'root':root,'op':'world_delete_preview','id':wid})
mobile.handle({'root':root,'op':'world_delete_confirm','id':wid,'token':p['token'],'confirmed':True})
"""
        proc=self.child(code,{'root':str(self.root),'id':a})
        self.assertEqual(proc.returncode,77,(proc.stdout,proc.stderr))
        self.assertFalse((self.root/(a+'.sqlite')).exists())
        child=self.child('import mobile,sys;print(mobile.dispatch(sys.stdin.read()))',
                         {'root':str(self.root),'op':'shelf'})
        self.assertEqual(child.returncode,0,child.stderr)
        self.assertEqual([x['id'] for x in json.loads(child.stdout)['data']['pending_cleanup_worlds']],[a])
        retry=self.q('world_delete_preview',id=a)
        self.assertTrue(self.q('world_delete_confirm',id=a,token=retry['token'],confirmed=True)['deleted'])
        self.assert_clean(a,ap,ae);self.assertEqual(self.facts(b),before_b)
        self.assertEqual(self.q('shelf')['pending_cleanup_worlds'],[])

if __name__=='__main__':unittest.main(verbosity=2)
