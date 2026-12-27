"""Real mobile world/catalogue/episode cache boundary using synthetic responses.
No external model, hidden facts or user material."""
import copy,json,os,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from contextlib import closing
base=Path(__file__).resolve().parents[1]
sys.path[:0]=[os.environ['TW_TEST_PACKAGE_ROOT']] if 'TW_TEST_PACKAGE_ROOT' in os.environ else [str(base/'assets'),str(base.parent),str(base.parent/'lite_engine')]
import mobile
from card_protocol import validate_catalogue
from card_wire import safe_display_cards
from ane_engine import Studio
from lite import LiteWorld
USAGE={'prompt_tokens':40,'prompt_cache_hit_tokens':20,'prompt_cache_miss_tokens':20,'completion_tokens':12,'total_tokens':52}
class Test(unittest.TestCase):
 def setUp(self):
  t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name);self.events=[]
 def q(self,op,emit=False,**kw):
  payload=json.dumps(dict(root=str(self.root),op=op,**kw),ensure_ascii=False)
  r=json.loads(mobile.dispatch(payload,lambda s:self.events.append(json.loads(s))) if emit else mobile.dispatch(payload))
  self.assertTrue(r['ok'],r);return r['data']
 def new(self,system=True,**kw):
  prev=self.q('preview',source='全新合成世界，只依据现有档案。',config={'family':'东方仙侠','subgenre':'宗门收徒','system':system,'character':{'name':'林七'}})
  return self.q('create',token=prev['token'],mode='ultra',**kw)['id']
 def test_offline_catalogue_claim_receipt_displays_actual_deltas(self):
  wid=self.new();v=self.q('read',id=wid);cat=v['display_cards'];self.assertEqual(cat['revision'],v['revision'])
  self.assertEqual(validate_catalogue(cat),cat);self.assertEqual(v['usage']['calls'],0)
  gift=v['card_refs']['starter'];g=next(x for x in cat['cards'] if x['ref']==gift)
  self.assertEqual(g['status'],'task_ready');self.assertNotEqual(g['kind'],'reward')
  r=self.q('system',id=wid,revision=v['revision'],request='synthetic-first-gift',operation='claim',item='starter')
  item=next(c for c in r['display_cards']['cards'] if c['ref']==r['card_refs']['receipt:'+str(r['revision'])])
  self.assertEqual(item['status'],'committed');self.assertGreater(r['revision'],v['revision'])
  deltas=[x for x in item['rows'] if x['key'].startswith('delta:')]
  self.assertTrue(deltas);self.assertTrue(all(type(i['value']) is int for i in deltas))
  self.assertEqual(self.q('read',id=wid)['display_cards'],r['display_cards'])
  self.assertEqual(r['usage']['calls'],0)
 def provider(self,i,p,n,on_delta=None,cancel=None):
  self.assertIn('card_context',p)
  facts=[f for f in p['facts'] if f['id'] in p['current_ref_ids']]
  facts += [f for f in p['facts'] if f.get('kind') in ('location','place','own_identity','time','identity','visible_people','nearby')]
  rows=[];seen=set()
  for f in facts:
   if f['id'] in seen:continue
   seen.add(f['id']);text=f['text']+('{{Q:'+f['id']+'}}' if 'quote' in f else '')
   if text.strip():rows.append({'refs':[f['id']],'text':text})
  self.assertFalse(any(x['status']=='self' for x in p['card_context']['cards']))
  c=next(x for x in p['card_context']['cards'] if x['kind']=='task' and any(r['key']=='task_state' for r in x['rows']))
  candidate={'ref':c['ref'],'basis':['task_state'],'explanation':'任务条件以真实记录为准。'}
  if self.bad:candidate['rarity_tier']='legendary'
  raw=json.dumps({'paragraphs':rows,'cards':[candidate]},ensure_ascii=False)
  for i in range(0,len(raw),13):on_delta(raw[i:i+13])
  return {'content':raw,'finish_reason':'stop'},USAGE
 def test_same_stream_once_enrichment_cached_and_stale_rejected(self):
  self.bad=False
  with patch.object(mobile.DeepSeek,'presentation_stream',side_effect=self.provider) as model,patch.object(mobile.DeepSeek,'__call__',side_effect=AssertionError('no extra card call')):
   wid=self.new(emit=True,online=True,key='SYNTHETIC_KEY_027',write_opening=True);v=self.q('read',id=wid)
   self.assertEqual(model.call_count,1);self.assertEqual(v['usage']['calls'],1);self.assertEqual(v['episode']['cards_status'],'enriched',v['episode'])
   q=next(c for c in v['display_cards']['cards'] if c['model_text_status']=='unverified_explanation')
   self.assertEqual(q['model_text']['explanation'],'任务条件以真实记录为准。')
   self.assertIn(q['ref'],v['chapter_card_refs']);self.assertNotIn('任务条件以真实记录',str(self.events))
   r=self.q('read',id=wid);self.assertEqual(r['display_cards'],v['display_cards'])
   self.assertEqual(model.call_count,1)
   # Real commit advances the revision. Old model-text attachment may not be
   # assigned to new facts solely because the title/ref appears unchanged.
   a=self.q('system',id=wid,revision=v['revision'],request='claim-starter-after-opening',operation='claim',item='starter')
   self.assertGreater(a['revision'],v['revision'])
   self.assertTrue(all(not c['model_text'] for c in a['display_cards']['cards']))
   self.assertEqual(model.call_count,1)
   self.assertEqual(a['usage']['calls'],1)
 def test_bad_model_card_ignored_prose_and_cost_one(self):
  self.bad=True
  with patch.object(mobile.DeepSeek,'presentation_stream',side_effect=self.provider) as model:
   wid=self.new(emit=True,online=True,key='SYNTHETIC_KEY_BAD',write_opening=True);r=self.q('read',id=wid)
   self.assertEqual(model.call_count,1)
   self.assertTrue(r['text']);self.assertTrue(all(not c['model_text'] for c in r['display_cards']['cards']))
   with closing(LiteWorld(self.root/(wid+'.sqlite'),offline=True)) as world:
    self.assertEqual(r['display_cards'],mobile.card_catalogue(world))
   self.assertEqual(r['usage']['calls'],1)
if __name__=='__main__':unittest.main(verbosity=2)
