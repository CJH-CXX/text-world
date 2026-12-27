"""Real M9 creation and both import paths through Android-compatible publication."""
import errno,hashlib,json,os,sqlite3,sys,tempfile,unittest
from pathlib import Path
from contextlib import closing
from unittest.mock import patch
BASE=Path(__file__).resolve().parents[1]
sys.path[:0]=[os.environ['TW_TEST_PACKAGE_ROOT']] if 'TW_TEST_PACKAGE_ROOT' in os.environ else [str(BASE/'assets'),str(BASE.parent),str(BASE.parent/'lite_engine')]
import mobile,save_publish as pub,world_backup as backup
from lite import LiteWorld

def denied(*a,**kw):raise PermissionError(errno.EACCES,'synthetic Android hardlink denial')
def no_wrapper(*a,**kw):raise OSError(errno.ENOSYS,'synthetic Android API29 libc')
def sha(raw):return hashlib.sha256(raw.encode()).hexdigest()
class RealPublication(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
  self.root=Path(self.tmp.name);self.addCleanup(mobile.WORLD_POOL.close)
 def q(self,op,**kw):return mobile.handle({'root':str(self.root),'op':op,**kw})
 def create(self):
  p=self.q('preview',source='合成旧世界',config={'family':'东方仙侠','subgenre':'宗门收徒','system':True})
  return self.q('create',token=p['token'],mode='ultra')['id']
 def preview(self,raw,kind):
  return self.q('portable_preview',kind=kind,content=raw,source_digest=sha(raw))
 def confirm(self,p):
  return self.q('portable_confirm',token=p['token'],source_digest=p['source_digest'],confirmed=True,mode='ultra')
 def records(self,i):
  with closing(LiteWorld(self.root/(i+'.sqlite'),offline=True)) as w:return w.kernel.records()
 def external(self):
  return json.dumps({'schema_version':'1.0','title':'合成远行','player':{'name':'林舟','identity':'旅人'},'save':{'chapter':2,'chapter_title':'渡河','date':'七月初二','location':'南门'},'world':{},'characters':[{'name':'顾竹','role':'朋友','location':'南门'}],'history':[{'chapter':1,'kind':'original','text':'合成原文。'}]},ensure_ascii=False)
 def test_android_capability_fallback_e2e(self):
  # Force both Android API29 absence of renameat2 and untrusted app EACCES
  # on hard links. Actual subordinate publisher reservation path must execute.
  with patch.object(pub.os,'link',side_effect=denied),patch.object(pub,'_rename_noreplace',side_effect=no_wrapper):
   old=self.create();oldrows=self.records(old)
   raw=self.q('backup_export',id=old)['content']
   p=self.preview(raw,'native_backup');native=self.confirm(p)['id']
   self.assertNotEqual(old,native);self.assertEqual(self.records(native),oldrows)
   with self.assertRaises(ValueError):self.confirm(p)
   p=self.preview(self.external(),'external_json');external=self.confirm(p)['id']
   self.assertEqual(self.q('read',id=external)['portable_continuation']['checkpoint']['chapter'],2)
   with self.assertRaises(ValueError):self.confirm(p)
   self.assertEqual(self.records(old),oldrows)
   self.assertEqual({x['id'] for x in self.q('shelf')['worlds']},{old,native,external})
   self.assertFalse(list(self.root.glob('.tw-publish-*.plan')))
   self.assertEqual(self.q('usage')['calls'],0)
 def test_unresolved_reservation_not_read_export_or_deleted(self):
  old=self.create();rows=self.records(old);unknown='1'*32
  # Simulate the exact exclusive-open-before-evidence crash gap.
  target=self.root/(unknown+'.sqlite');target.touch()
  (self.root/('.tw-publish-'+unknown+'.plan')).write_text('{}')
  self.assertTrue(pub.is_publish_pending(self.root,unknown))
  shelf=self.q('shelf');self.assertEqual({x['id'] for x in shelf['worlds']},{old})
  self.assertTrue(any(x['id']==unknown for x in shelf['publication_recovery']))
  for op in ('read','backup_export','world_delete_preview'):
   with self.assertRaises(ValueError):self.q(op,id=unknown)
  with self.assertRaises(ValueError):backup.export_world(self.root,unknown)
  self.assertTrue(target.exists());self.assertEqual(self.records(old),rows)
 def test_cancel_before_publication_preserves_existing(self):
  old=self.create();before=self.records(old);p=self.preview(self.external(),'external_json')
  events=mobile.RequestEvents(cancel=lambda:True)
  with self.assertRaises(ValueError):mobile.handle({'root':str(self.root),'op':'portable_confirm','confirmed':True,'token':p['token'],'source_digest':p['source_digest']},events)
  self.assertEqual({x['id'] for x in self.q('shelf')['worlds']},{old});self.assertEqual(self.records(old),before)
if __name__=='__main__':unittest.main()
