"""Real M9 save metadata tests: no deletion, no model calls, immutable ledger."""
import os,sys,tempfile,unittest
from pathlib import Path
from hashlib import sha256
from contextlib import closing
from unittest.mock import patch
base=Path(__file__).resolve().parents[1]
sys.path[:0]=[os.environ['TW_TEST_PACKAGE_ROOT']] if 'TW_TEST_PACKAGE_ROOT'in os.environ else [str(base/'assets'),str(base.parent),str(base.parent/'lite_engine')]
import mobile
from lite import LiteWorld
class ShelfTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
 def q(self,op,**kw):return mobile.handle(dict(root=str(self.root),op=op,**kw))
 def new(self):
  p=self.q('preview',source='雨港创世',config={'family':'科幻','subgenre':'人工智能'})
  return self.q('create',token=p['token'],mode='ultra')['id']
 def facts(self,i):
  with closing(LiteWorld(self.root/(i+'.sqlite'),offline=True)) as w:return w.kernel.records(),w.kernel.verify()['time']
 def test_real_rename_trash_restore_and_hold_other_world(self):
  a,b=self.new(),self.new();r=self.q('read',id=a);r=self.q('act',id=a,revision=r['revision'],intent='取水');before=self.facts(a);other=self.facts(b)
  with patch.object(mobile.DeepSeek,'__call__',side_effect=AssertionError('management must not prompt AI')):
   updated=self.q('world_rename',id=a,title='我的新书名');self.assertEqual(updated['title_override'],'我的新书名')
   self.assertEqual(self.q('read',id=a)['title'],'我的新书名');self.assertEqual(self.facts(a),before)
   with self.assertRaises(ValueError):self.q('world_archive',id=a)
   self.q('world_archive',id=a,confirmed=True)
   s=self.q('shelf');self.assertEqual([w['id'] for w in s['worlds']],[b]);self.assertEqual([w['id'] for w in s['archived_worlds']],[a])
   self.assertTrue((self.root/(a+'.sqlite')).is_file())
   with self.assertRaises(ValueError):self.q('read',id=a)
   with self.assertRaises(ValueError):self.q('act',id=a,revision=r['revision'],intent='等待')
   mobile.WORLD_POOL.close();self.q('world_restore',id=a)
   self.assertEqual(self.q('read',id=a)['revision'],r['revision']);self.assertEqual(self.q('read',id=a)['title'],'我的新书名')
  self.assertEqual(self.facts(a),before);self.assertEqual(self.facts(b),other);self.assertEqual(self.q('usage')['calls'],0)
  self.assertEqual(self.q('shelf')['archived_worlds'],[])
 def test_validation_invalid_names_and_ids_no_data_loss(self):
  i=self.new();before=self.facts(i)
  for s in ('','a'*81,'bad\nname','\x00test'):
   with self.assertRaises(ValueError):self.q('world_rename',id=i,title=s)
  with self.assertRaises(ValueError):self.q('world_archive',id='../evil',confirmed=True)
  with self.assertRaises(ValueError):self.q('world_restore',id='0'*32)
  self.assertEqual(self.facts(i),before);self.assertEqual(len(self.q('shelf')['worlds']),1)
if __name__=='__main__':unittest.main(verbosity=2)

