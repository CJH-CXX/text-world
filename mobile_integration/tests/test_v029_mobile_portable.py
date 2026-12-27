"""Real mobile portable/native import, archive isolation, V2 domain effects.
Only repository synthetic fixtures; no user world, external network or paid model."""
import hashlib,json,os,sys,tempfile,unittest,uuid
from pathlib import Path
from contextlib import closing
BASE=Path(__file__).resolve().parents[1]
sys.path[:0]=[os.environ['TW_TEST_PACKAGE_ROOT']] if 'TW_TEST_PACKAGE_ROOT' in os.environ else [str(BASE/'assets'),str(BASE.parent),str(BASE.parent/'lite_engine')]
import mobile
from lite import LiteWorld
from unittest.mock import patch
class Bridge(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name);self.addCleanup(mobile.WORLD_POOL.close)
 def q(self,op,**kw):
  return mobile.handle({'op':op,'root':str(self.root),**kw})
 def preview(self,raw,kind='external_json',**kw):
  return self.q('portable_preview',kind=kind,content=raw,source_digest=hashlib.sha256(raw.encode()).hexdigest(),**kw)
 def confirm(self,p):
  return self.q('portable_confirm',token=p['token'],source_digest=p['source_digest'],mode='ultra',confirmed=True)
 def state(self,i):
  with closing(LiteWorld(self.root/(i+'.sqlite'),offline=True)) as w:return w.kernel.records()
 def fixture(self,name):return (BASE.parent/'portable_engine/examples'/name).read_text('utf-8')
 def test_import_domain_v2_confirmation_idempotent_actual_stock(self):
  raw=self.fixture('synthetic_domain_config_world.json')
  with self.assertRaises(ValueError):self.q('portable_preview',kind='external_json',content=raw,source_digest='f'*64)
  p=self.preview(raw);self.assertTrue(p['can_confirm'],p);self.assertFalse(list(self.root.glob('*.sqlite')))
  c=self.confirm(p);i=c['id'];v=self.q('read',id=i);self.assertTrue(v['portable_world']);self.assertTrue(v['portable_system_enabled'])
  self.assertEqual(v['episode']['literary_status'],'imported_continuation');self.assertEqual(v['domain']['schema'],'TW-domain-2')
  self.assertTrue(v['portable_continuation']['can_continue_import']);self.assertFalse('reader_archive' in v['portable_continuation'])
  self.assertFalse(any('资产' in r['label'] or r['label']=='身体状态' for g in v['panel']['panels'] if g['id']=='status' for r in g['rows']))
  self.assertFalse(any(r['key']=='cash' for x in v['display_cards']['cards'] if x['status']=='self' for r in x['rows']))
  self.assertEqual(v['domain']['balances']['contribution']['amount'],10)
  self.assertIn(None,[x['amount'] for x in v['domain']['balances'].values()])
  before=self.state(i);rev=v['revision'];request=uuid.uuid4().hex
  with self.assertRaises(ValueError):self.q('domain_apply',id=i,revision=rev,rule='shop',request=request)
  self.assertEqual(self.state(i),before)
  x=self.q('domain_apply',id=i,revision=rev,rule='shop',request=request,confirmed=True)
  self.assertTrue(x['domain_committed']);self.assertEqual(x['domain']['balances']['contribution']['amount'],8)
  self.assertEqual(x['domain']['inventory']['guide']['amount'],1)
  self.assertTrue(x['portable_continuation']['can_continue_import'])
  self.assertEqual(x['portable_continuation']['pending_choices'],v['portable_continuation']['pending_choices'])
  self.assertEqual(x['portable_continuation']['pending_threads'],v['portable_continuation']['pending_threads'])
  records=self.state(i)
  again=self.q('domain_apply',id=i,revision=rev,rule='shop',request=request,confirmed=True)
  self.assertFalse(again['domain_committed']);self.assertEqual(self.state(i),records)
  self.assertEqual(again['domain_receipt'],x['domain_receipt'])
  # Real native replay is byte-accurate in events, and receives a new ID.
  backup=self.q('backup_export',id=i);native=self.preview(backup['content'],'native_backup');z=self.confirm(native)
  self.assertNotEqual(z['id'],i);self.assertEqual(self.state(z['id']),records);self.assertEqual(self.q('usage')['calls'],0)
  # Real direct domain commerce commits assets, not the old narrative option.
  for restored in (z['id'],self.confirm(self.preview(self.q('portable_export',id=i)['content']))['id']):
   vv=self.q('read',id=restored);self.assertTrue(vv['portable_continuation']['can_continue_import'])
   self.assertEqual(vv['portable_continuation']['pending_choices'],v['portable_continuation']['pending_choices'])
   self.assertEqual(vv['domain']['balances']['contribution']['amount'],8)
   self.assertEqual(self.state(restored),records)

 def test_archive_original_pending_never_autoexecuted_and_rewrite_guard(self):
  raw=json.dumps({'schema_version':'1.0','title':'合成渡河故事','player':{'name':'林舟','identity':'旅人'},'save':{'chapter':4,'chapter_title':'渡河前','date':'七月初二','location':'南门'},'world':{},'characters':[{'name':'顾竹','role':'朋友','location':'南门'}],'history':[{'chapter':1,'title':'初来','kind':'original','text':'原档真实合成第一章。'},{'chapter':2,'kind':'summary_only','event':'合成摘要而非原文。'},{'chapter':3,'kind':'missing'}],'pending_actions':['向顾竹问候']},ensure_ascii=False)
  p=self.preview(raw);i=self.confirm(p)['id'];r=self.q('read',id=i);before=self.state(i)
  self.assertEqual(r['portable_continuation']['checkpoint']['chapter'],4)
  self.assertTrue(r['portable_continuation']['pending_choices'])
  self.assertNotIn('原档真实合成第一章。',r['text']) # owner archive not indiscriminately character memory
  paged=self.q('portable_history',id=i,offset=0,limit=3)
  self.assertEqual([x['kind'] for x in paged['items']],['original','summary_only','missing'])
  self.assertEqual(paged['items'][0]['text'],'原档真实合成第一章。')
  with self.assertRaises(ValueError):self.q('advisor_preview',id=i,proposal={'kind':'rewrite','text':'改变原文'})
  self.assertEqual(self.state(i),before)
  a=next(row for row in r['actions'] if row['action']['kind']=='say')
  next_turn=self.q('act',id=i,revision=r['revision'],scene_choice_id=a['id'])
  self.assertTrue(next_turn['advance']['committed']);self.assertIsNone(next_turn['portable_continuation'])
  self.assertGreater(next_turn['revision'],r['revision']);self.assertEqual(self.q('portable_history',id=i,offset=0,limit=3)['items'],paged['items'])
  rewriter=self.q('advisor_preview',id=i,proposal={'kind':'rewrite','text':'仅整理已提交的新正文'})
  self.assertEqual(rewriter['target_revision'],next_turn['chapter_through'])
  self.assertEqual(self.q('usage')['calls'],0)
 def test_actual_npc_only_and_rejected_player_batch_keep_pending_but_not_old_prose(self):
  from performance import FastWorld
  raw=json.dumps({'schema_version':'1.0','title':'合成渡河核对','player':{'name':'林舟','identity':'旅人'},'save':{'chapter':4,'chapter_title':'渡河前','date':'七月初二','location':'南门'},'world':{},'characters':[{'name':'顾竹','role':'朋友','location':'南门'}],'pending_actions':['向顾竹问候']},ensure_ascii=False)
  i=self.confirm(self.preview(raw))['id'];before=self.q('read',id=i);pending=before['portable_continuation']['pending_choices'];self.assertTrue(pending)
  mobile.WORLD_POOL.close()
  with closing(FastWorld(self.root/(i+'.sqlite'),offline=True)) as w:
   k=w.kernel;target=next(a for a in k.verify()['actors'] if a!='a')
   act={'kind':'say','targets':['a'],'text':'这里仍可问候。'}
   actual=k.step(lambda p:{'action':act,'beliefs':[]},force_actor=target)
   self.assertEqual([(x['actor'],x['status']) for x in actual],[(target,'accepted')])
  read1=self.q('read',id=i);self.assertEqual(read1['portable_continuation']['pending_choices'],pending)
  self.assertTrue(read1['portable_continuation']['can_continue_import']);self.assertIn('这里仍可问候。',read1['text'])
  self.assertEqual(read1['chapter_through'],read1['revision']);self.assertNotEqual(read1['text'],before['text'])
  mobile.WORLD_POOL.close()
  with closing(FastWorld(self.root/(i+'.sqlite'),offline=True)) as w:
   actual=w.kernel.step(lambda p:{'action':{'kind':'civ_harvest','resource':'food','amount':1},'beliefs':[]},force_actor='a')
   self.assertEqual([(x['actor'],x['status']) for x in actual],[('a','conflict')])
  read2=self.q('read',id=i);self.assertEqual(read2['portable_continuation']['pending_choices'],pending);self.assertTrue(read2['portable_continuation']['can_continue_import'])
  self.assertEqual(read2['chapter_through'],read2['revision'])
  self.assertNotEqual(read2['text'],before['text'])
  # An actually accepted player action alone advances the old decision point.
  choice=next(x for x in read2['actions'] if x['action']['kind']=='say')
  after=self.q('act',id=i,revision=read2['revision'],scene_choice_id=choice['id']);self.assertTrue(after['advance']['committed'])
  self.assertIsNone(after['portable_continuation'])
  snapshot=json.loads(self.q('portable_export',id=i)['content'])
  self.assertFalse(any(x['kind']=='pending_choice' for x in snapshot['pending_events']))
  self.assertEqual([x['id'] for x in snapshot['extensions']['previous_checkpoint_pending']],[x['id'] for x in pending])
  self.assertEqual(self.q('usage')['calls'],0)
 def test_natural_without_explicit_online_key_is_blocked_and_native_wrong_kind(self):
  before=self.q('shelf')
  with patch.object(mobile.DeepSeek,'__call__',side_effect=AssertionError('unapproved network request')):
   x=self.preview('合成原文。当前地点与角色不够明确。','natural')
  self.assertFalse(x['can_confirm']);self.assertTrue(x['requires_input']);self.assertEqual(self.q('shelf'),before)
  p=self.q('preview',source='合成旧存档',config={'family':'都市日常'})
  i=self.q('create',token=p['token'],mode='ultra')['id']
  raw=self.q('backup_export',id=i)['content']
  with self.assertRaises(ValueError):self.preview(raw,'external_json')
  self.assertEqual(self.q('usage')['calls'],0)
if __name__=='__main__':unittest.main(verbosity=2)
