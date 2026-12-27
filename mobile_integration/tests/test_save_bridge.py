"""Local M9/SAF-bridge integration. All worlds and account counters are synthetic."""
import copy,json,os,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
base=Path(__file__).resolve().parents[1]
sys.path[:0]=[os.environ['TW_TEST_PACKAGE_ROOT']] if 'TW_TEST_PACKAGE_ROOT' in os.environ else [str(base/'assets'),str(base.parent),str(base.parent/'lite_engine')]
import mobile
class SaveBridge(unittest.TestCase):
 def setUp(self):
  t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)
 def op(self,op,**kw):return mobile.handle({'op':op,'root':self.root,**kw})
 def test_independent_import_preserves_true_world_only(self):
  prev=self.op('preview',source='雨港试运营',config={'family':'都市日常','subgenre':'校园恋爱','system':False})
  id=self.op('create',token=prev['token'],mode='ultra')['id']
  v=self.op('read',id=id);v=self.op('act',id=id,revision=v['revision'],intent='等待')
  v=self.op('mode',id=id,mode='multi')
  with patch.object(mobile.DeepSeek,'__call__',return_value=({'answer':'ADVISOR_PRIVATE_SYNTH','refs':[]},{'prompt_tokens':10,'prompt_cache_hit_tokens':8,'prompt_cache_miss_tokens':2,'completion_tokens':3})):
   self.op('world_advisor',id=id,online=True,key='KEY_PRIVATE_SYNTH',question='CHAT_PRIVATE_SYNTH')
  with patch.object(mobile.DeepSeek,'__call__',side_effect=AssertionError('No model in backups')):
   file=self.op('backup_export',id=id)
   for secret in ('ADVISOR_PRIVATE_SYNTH','KEY_PRIVATE_SYNTH','CHAT_PRIVATE_SYNTH'):self.assertNotIn(secret,file['content'])
   self.assertEqual(file['bytes'],len(file['content'].encode('utf8')))
   imported=self.op('backup_import',content=file['content'])
   self.assertNotEqual(imported['id'],id);v2=self.op('read',id=imported['id'])
   for k in ('revision','worldtime','title','mode','panel'):self.assertEqual(v2[k],v[k],k)
   self.assertEqual(self.op('advisor_history',id=imported['id'])['messages'],[])
   self.assertEqual(self.op('usage')['calls'],1);self.assertEqual(len(self.op('shelf')['worlds']),2)
   with self.assertRaises((ValueError,TypeError)):self.op('backup_import',content=file['content'][:-100])
   self.assertEqual(len(self.op('shelf')['worlds']),2)
if __name__=='__main__':unittest.main(verbosity=2)
