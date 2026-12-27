"""Actual SQLite import, native hash replay, token isolation and no automatic actions.
Synthetic names only. Private real-world evidence is tested separately.
"""
import copy,json,tempfile,unittest,sys,os
from pathlib import Path
HERE=Path(__file__).resolve().parents[2]
sys.path[:0]=[os.environ['TW_TEST_PACKAGE_ROOT']] if 'TW_TEST_PACKAGE_ROOT' in os.environ else [str(HERE),str(HERE/'lite_engine'),str(HERE/'mobile_integration/assets')]
from portable_runtime import preview,confirm,history,export_portable
from portable_engine import PortableError
from world_backup import export_world,import_world,BackupError
from lite import LiteWorld
from genesis_system import propose,initialize
from domain_ledger import replay

class Events:
 def __init__(self,stop=None):self.stop=stop;self.stages=[]
 def send(self,e):self.stages.append(e.get('stage'))
 def phase(self,s,**kw):self.stages.append(s)
 def cancelled(self):return self.stop is not None and self.stop in self.stages

def source():
 return {'schema_version':'1.0','title':'合成山城','save':{'chapter':3,'chapter_title':'相遇','date':'七月初二','location':'北门茶馆','mode':'标准'},
        'world':{'name':'山城','currency':{'普通铜钱':'用于买卖'}},
        'player':{'name':'林禾','age':21,'gender':'男','role':'旅行者','realm':'初阶'},
        'characters':[{'name':'周兰','age':22,'role':'商旅','current_location':'北门茶馆','current_dialogue':'你想去哪里？'}],
        'history':[{'date':'七月初一','event':'双方已经见过面。'}],
        'pending_actions':[{'id':'A','text':'询问路况'}],
        'continuation_instruction':'等待玩家选择，不自动执行行动。'}

class RuntimeTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
 def do_confirm(self,r,** kw):return confirm(self.root,r['token'],confirmed=True,source_digest=r['source_digest'],**kw)
 def old(self):
  ident='b'*32;w=LiteWorld(self.root/(ident+'.sqlite'),offline=True)
  initialize(w,propose('普通生活。',{'family':'都市日常','system':True}),confirmed=True)
  w.close();return ident
 def test_real_external_confirmation_is_atomic_and_replayable(self):
  old=self.old();baseline=(self.root/(old+'.sqlite')).read_bytes()
  p=preview(self.root,source());self.assertTrue(p['can_confirm']);self.assertEqual(p['actor_count'],2)
  self.assertEqual(len(list(self.root.glob('*.sqlite'))),1)
  with self.assertRaises(PortableError):confirm(self.root,p['token'],confirmed=True,source_digest='0'*64)
  with tempfile.TemporaryDirectory() as other:
   with self.assertRaises(PortableError):confirm(other,p['token'],confirmed=True,source_digest=p['source_digest'])
  created=self.do_confirm(p);self.assertNotEqual(created['id'],old)
  with self.assertRaises(PortableError):self.do_confirm(p)
  w=LiteWorld(self.root/(created['id']+'.sqlite'),offline=True)
  before=w.kernel.records();self.assertEqual(history(w)['total'],1);self.assertEqual(w.kernel.state()['actors']['a']['name'],'林禾')
  self.assertFalse(w.kernel.state()['history']['a'])
  port=export_portable(w);w.close()
  self.assertEqual((self.root/(old+'.sqlite')).read_bytes(),baseline)
  p2=preview(self.root,port['content']);new=self.do_confirm(p2)
  w2=LiteWorld(self.root/(new['id']+'.sqlite'),offline=True);self.addCleanup(w2.close)
  self.assertEqual(replay(w2.kernel.records()),replay(before))
  native=export_world(self.root,created['id']);n=preview(self.root,native['content'],'native_backup')
  self.assertEqual(n['current_scene'],'北门茶馆')
  again=self.do_confirm(n);w3=LiteWorld(self.root/(again['id']+'.sqlite'),offline=True);self.addCleanup(w3.close)
  self.assertEqual(w3.kernel.records(),before)
 def test_actual_next_action_export_does_not_restore_old_choices(self):
  r=self.do_confirm(preview(self.root,source()));w=LiteWorld(self.root/(r['id']+'.sqlite'),offline=True);self.addCleanup(w.close)
  near=[x for x in w.view('a')['world']['nearby'] if x!='a'];self.assertTrue(near)
  result=w.player_turn('a',{'kind':'say','targets':[near[0]],'text':'你好。'},len(w.kernel.records()))
  self.assertGreater(result['revision'],r['revision'])
  saved=export_portable(w);data=json.loads(saved['content'])
  self.assertEqual(data['metadata']['provenance'],'runtime_export')
  self.assertFalse(any(x['kind']=='pending_choice' for x in data['pending_events']))
  self.assertTrue(data['extensions']['previous_checkpoint_pending'])
  self.assertTrue(data['extensions']['runtime_checkpoint']['actual_visible_post_import_facts'])
  again=self.do_confirm(preview(self.root,saved['content']));w2=LiteWorld(self.root/(again['id']+'.sqlite'),offline=True);self.addCleanup(w2.close)
  self.assertFalse(any(x['kind']=='pending_choice' for x in w2.kernel.records()[0]['textworld_genesis']['portable_world']['portable']['pending_events']))
 def test_native_corrupt_reject_cancel(self):
  old=self.old();output=export_world(self.root,old);bad=json.loads(output['content']);bad['sha256']='0'*64
  with self.assertRaises(BackupError):preview(self.root,json.dumps(bad),'native_backup')
  with self.assertRaises(PortableError):preview(self.root,output['content'],'external_json')
  p=preview(self.root,output['content'],'native_backup');e=Events('importing')
  with self.assertRaises((PortableError,BackupError)):self.do_confirm(p,events=e)
  self.assertEqual(len(list(self.root.glob('*.sqlite'))),1)
 def test_natural_no_api_is_blocked_and_explicit_provider_has_source_evidence(self):
  text='第一章 初来\n林禾在北门茶馆。七月初二。'
  blocked=preview(self.root,text,'natural');self.assertFalse(blocked['can_confirm']);self.assertFalse(blocked['uses_model'])
  def provider(instruction,packet,max_tokens):
   if 'source_part' in packet:
    return {'facts':[{'module':'player','field':'name','value':'林禾','quote':'林禾在北门茶馆'},
      {'module':'current_state','field':'location','value':'北门茶馆','quote':'林禾在北门茶馆'},
      {'module':'current_state','field':'date','value':'七月初二','quote':'七月初二'}]},{}
   return {'draft':source(),'critical_refs':{'player_name':0,'current_location':1,'current_time':2},'uncertainties':[]},{}
  p=preview(self.root,text,'natural',provider=provider);self.assertTrue(p['uses_model'])
  self.assertTrue(p['can_confirm'],p.get('warnings'));c=self.do_confirm(p)
  w=LiteWorld(self.root/(c['id']+'.sqlite'),offline=True);self.addCleanup(w.close)
  self.assertEqual(history(w)['counts']['original'],1)
  self.assertEqual(history(w)['counts']['summary_only'],1)
  self.assertIn('林禾在北门茶馆',history(w)['items'][-1]['text'])
if __name__=='__main__':unittest.main()
