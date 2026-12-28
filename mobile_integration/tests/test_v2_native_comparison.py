"""Experimental native/legacy A/B through real mobile.handle and M9 saves.

Synthetic deterministic provider only: the fixture is not DeepSeek and does
not measure online quality/tokens. Both modes receive the same explicit input
sequence from byte-identical imported initial native saves; real settled
receipts, persisted prose, provider invocation counts and local duration are
compared. Run TW_NATIVE_BASELINE=1 only for the pre-native legacy baseline.
"""
import json,os,sys,re,time,tempfile,unittest,statistics
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[os.environ['TW_TEST_PACKAGE_ROOT']] if 'TW_TEST_PACKAGE_ROOT' in os.environ else [str(ROOT/'mobile_integration/assets'),str(ROOT/'lite_engine'),str(ROOT)]
import mobile
from lite import LiteWorld
from engine.civilization import conservation

# Same exact prompts and action parameters for both engines, not same
# scene-choice IDs (which are revision/world-bound). The synthetic persona
# picks answers only from actual incoming utterance and visible own profile.
INPUTS=[
 ('问名字',{'kind':'say','targets':['b'],'text':'你叫什么名字？'}),
 ('问工作',{'kind':'say','targets':['b'],'text':'药田协作有什么安排？'}),
 ('相识',{'kind':'civ_socialize','target':'b'}),
 ('取药草',{'kind':'civ_harvest','resource':'herbs','amount':1}),
 ('取水',{'kind':'civ_harvest','resource':'water','amount':1}),
 ('饮水',{'kind':'civ_consume','resource':'water','amount':1}),
 ('吃饭',{'kind':'civ_consume','resource':'food','amount':1}),
 ('帮工',{'kind':'civ_work','job':'herb_care'}),
 ('道谢',{'kind':'say','targets':['b'],'text':'谢谢，我先按自己的打算学点本事。'}),
 ('修习',{'kind':'civ_practice','topic':'herbal_knowledge'}),
 ('等修习',{'kind':'wait'}),
 ('继续等修习',{'kind':'wait'}),
 ('继续等修习',{'kind':'wait'}),
 ('继续等修习',{'kind':'wait'}),
 ('继续等修习',{'kind':'wait'}),
 ('取药草',{'kind':'civ_harvest','resource':'herbs','amount':1}),
 ('加工药草',{'kind':'civ_produce','recipe':'herbal_bundle'}),
 ('前往坊市',{'kind':'move','destination':'market'}),
 ('沿途等待',{'kind':'wait'}),
 ('返回庭院',{'kind':'move','destination':'outer_court'}),
 ('沿途等待',{'kind':'wait'}),
 ('问未知消息',{'kind':'say','targets':['b'],'text':'远方有一座从没见过的秘境，你知道具体位置吗？'}),
 ('取食物',{'kind':'civ_harvest','resource':'food','amount':1}),
 ('等待',{'kind':'wait'}),
 ('询问打算',{'kind':'say','targets':['b'],'text':'你接下来有什么打算？不必马上决定。'}),
 ('自然推进',{'kind':'wait'}),
]
NAMES={'food':'食物','water':'水','herbs':'药草','materials':'材料'}
PLACES={'market':'山下坊市','outer_court':'外门院落'}
ZERO_USAGE={} # local test calls are not real billable model tokens
class FixtureProvider:
 def __init__(self):self.calls=[];self.mode='normal';self.native_turns=0;self.public_seen=[]
 def decision(self,p):
  speech=p.get('pending_speech')
  if speech:
   text=speech['text'];who=speech['speaker'];name=p.get('profile',{}).get('name','')
   if '名字' in text:reply='我叫'+name+'。' if name else '先不用称呼我。'
   elif '药田' in text:
    jobs=[x['label'] for x in speech.get('own_jobs',[]) if x.get('open')]
    reply='眼下可以做'+jobs[0]+'，名额得按实际情况看。' if jobs else '这件事我拿不准，你先别急。'
   elif '秘境' in text:reply='那地方我也没去过，不能给你乱指路。'
   elif '打算' in text:reply='我还有自己的事要处理，晚些再谈吧。'
   else:reply='好，按你自己的想法来。'
   return {'action':{'kind':'say','targets':[who],'text':reply},'beliefs':[]}
  # The real simulation progresses independently. Choose one actual available
  # consumption for residents who need it; otherwise they may wait.
  cv=p.get('civilization',{});drives=cv.get('drives',{});inv=cv.get('inventory',{})
  if not p.get('world',{}).get('busy') and not p.get('cognition',{}).get('sleeping') and not cv.get('practice_session'):
   for resource,need in [('water','thirst'),('food','hunger')]:
    if drives.get(need,0)>.7 and inv.get(resource,0)>0:return {'action':{'kind':'civ_consume','resource':resource,'amount':1},'beliefs':[]}
  return {'action':{'kind':'wait'},'beliefs':[]}
 def scene_text(self,a,actors,packets):
  kind=a['kind'];text={
   'civ_socialize':'你走过来，和眼前的人打了招呼。',
   'civ_work':'你做完了药田协作的活计。',
   'civ_practice':'你拿出练习所需的药草，开始修习。',
   'civ_produce':'你将实际持有的药草加工成束。',
   'wait':'你留出了一段时间，让日程自然往前走。',
  }.get(kind,'')
  if kind=='say':text='你开口说：「'+a['text']+'」'
  if kind=='move':text='你动身前往'+PLACES.get(a['destination'],a['destination'])+'。'
  if kind=='civ_harvest':text='你取了些'+NAMES.get(a['resource'],a['resource'])+'。'
  if kind=='civ_consume':text='你喝了些水。' if a['resource']=='water' else '你吃了些东西。'
  for aid,entry in actors.items():
   act=entry['action']
   if act['kind']=='say' and 'a' in act['targets']:
    label=packets[aid].get('profile',{}).get('name') or '对方';text+='\n\n'+label+'说：「'+act['text']+'」'
  return text or '你做了这件事。'
 def __call__(self,inst,p,limit):
  route='native' if p.get('schema')=='tw.ane.native_scene/1' else 'legacy-presentation' if 'facts' in p and 'current_ref_ids' in p else 'legacy-review' if 'paragraphs' in p and 'current_ref_ids' in p else 'legacy-decision'
  self.calls.append({'route':route,'request_chars':len(inst)+len(json.dumps(p,ensure_ascii=False)), 'max_output_limit':limit})
  if route=='native':
   self.native_turns+=1;public=p.get('public',{});self.public_seen.append(public)
   actors={aid:self.decision(packet) for aid,packet in p['actors'].items()};a=p['action']
   out={'prose':self.scene_text(a,actors,p['actors']),'actors':actors,'new_facts':[],'assertions':[]}
   if self.native_turns==1:
    out['new_facts']=[{'key':'scene.qa_notice_board','category':'established','value':'庭院的一块木牌暂时空着。'}]
    out['prose']+='\n\n庭院的一块木牌暂时空着。'
   if self.mode=='bad-assertion':out['assertions']=[{'key':'cash','value':999999999}]
   if self.mode=='bad-canon':out['new_facts']=[{'key':'scene.qa_notice_board','category':'established','value':'木牌从来不存在。'}]
   if self.mode=='bad-player':out['actors'][p['player']]={'action':{'kind':'move','destination':'market'},'beliefs':[]}
   if self.mode=='bad-prose':out['prose']='你获得9999999灵石。「我已经把全部的钱给你了。」'
   return out,ZERO_USAGE
  if route=='legacy-review':return {'checks':[{'index':i,'refs':v['refs'],'pass':True,'issues':[]} for i,v in enumerate(p['paragraphs'])]},ZERO_USAGE
  if route=='legacy-presentation':
   facts=[f for f in p['facts'] if f['id'] in p['current_ref_ids']]
   rows=[]
   for f in facts:
    text=f['text']
    if 'quote' in f:text+='{{Q:'+f['id']+'}}'
    rows.append({'refs':[f['id']],'text':text})
   return {'paragraphs':rows},ZERO_USAGE
  if 'actor' in p:return self.decision(p),ZERO_USAGE
  return {'actors':{aid:self.decision(value['private_view']) for aid,value in p.items()}},ZERO_USAGE
 def presentation(self,inst,p,limit):return self(inst,p,limit)

class NativeComparison(unittest.TestCase):
 def setUp(self):
  td=tempfile.TemporaryDirectory(prefix='tw-native-comparison-');self.addCleanup(td.cleanup);self.root=Path(td.name);self.addCleanup(mobile.WORLD_POOL.close)
  fail=patch('lite.open_model',side_effect=AssertionError('live provider forbidden in QA'));fail.start();self.addCleanup(fail.stop)
 def q(self,op,**kw):return mobile.handle({'root':str(self.root),'op':op,**kw})
 def snap(self,i):
  with closing(LiteWorld(self.root/(i+'.sqlite'),offline=True)) as w:
   st=w.kernel.verify();self.assertTrue(conservation(st['civilization'])['ok']);return w.kernel.records(),st
 def initial(self):
  p=self.q('preview',source='虚构对照场景',config={'family':'东方仙侠','subgenre':'凡人修仙','seed':23,'system':True,'title':'合成同档叙事对照','character':{'name':'陈澜'}})
  i=self.q('create',token=p['token'],mode='ultra')['id'];r=self.q('read',id=i)
  for op,item in [('claim','starter'),('buy','tw1_baicao'),('use','tw1_baicao')]:
   r=self.q('system',id=i,revision=r['revision'],request='fixture-'+op+'-'+item,operation=op,item=item)
  initial=self.snap(i);raw=self.q('backup_export',id=i)['content'];return raw,initial
 def request(self,i,r,words,a):
  base={'id':i,'revision':r['revision'],'display_words':words,'online':True,'key':'SYNTHETIC_NOT_REAL','confirmed':True}
  if a['kind']=='say':return {**base,'say':a['text'],'target':a['targets'][0]}
  choice=next((x for x in r['actions'] if x['action']==a),None)
  # A rejected or unavailable intent is counted; never replace it with a
  # different player's choice merely to improve the comparison's success rate.
  if not choice:raise ValueError('unavailable exact scene action: '+str(a))
  return {**base,'scene_choice_id':choice['id']}
 def run_mode(self,mode,raw,initial):
  i=self.q('backup_import',content=raw)['id'];self.assertEqual(self.snap(i),initial)
  r=self.q('read',id=i);fixture=FixtureProvider();results=[];model_turns=[];started=time.monotonic()
  if not os.environ.get('TW_NATIVE_BASELINE'):
   with patch.object(mobile,'Meter',return_value=fixture):
    r=self.q('narrative_mode',id=i,revision=r['revision'],mode=mode)
   self.assertEqual(r['narrative_mode'],mode);self.assertEqual(self.snap(i),initial)
  with patch.object(mobile,'Meter',return_value=fixture):
   for n,(words,a) in enumerate(INPUTS,1):
    rev=r['revision'];old,state0=self.snap(i);calls=len(fixture.calls);tick=time.monotonic()
    try:rr=self.q('act',**self.request(i,r,words,a))
    except ValueError as exc:
     self.assertEqual(self.snap(i),(old,state0),('rejected turn mutated state',mode,n))
     results.append({'turn':n,'input':a,'accepted':False,'reason':str(exc),'calls':len(fixture.calls)-calls});continue
    updated,state1=self.snap(i);delta=updated[rev:];self.assertEqual(updated[:rev],old);self.assertGreater(len(updated),rev)
    own=[x for e in delta for x in e.get('results',[]) if x['actor']=='a'];npc=[x for e in delta for x in e.get('results',[]) if x['actor']!='a']
    accepted=any(x['action']==a and x['status']=='accepted' for x in own)
    self.assertTrue(all(x['action']==a or x['action']['kind'] in ('wait','wake') for x in own),('player authority',mode,n,own))
    reply=[x['action']['text'] for x in npc if x['action']['kind']=='say' and x['status']=='accepted' and 'a' in x['action']['targets']]
    for speech in reply:self.assertIn(speech,rr['text'])
    if mode=='native':
     self.assertEqual(len(delta),1);self.assertIn('native_scene',delta[0]);meta=delta[0]['native_scene']
     self.assertEqual(meta['prose'],rr['text']);self.assertEqual(meta['claims'],[{k:x[k] for k in ('actor','action','status')} for x in delta[0]['results']]);self.assertEqual(len(fixture.calls)-calls,1)
    else:self.assertTrue(all('native_scene' not in e for e in delta))
    results.append({'turn':n,'input':a,'accepted':accepted,'revision':rr['revision'],'time':state1['time'],'calls':len(fixture.calls)-calls,'local_ms':round((time.monotonic()-tick)*1000,1),'chars':len(rr['text']),'actual_npc_reply':reply,'text':rr['text']})
    r=rr
    # Pure read doesn't call provider or modify world, and reload persists prose.
    cc=len(fixture.calls);self.assertEqual(self.q('read',id=i)['text'],r['text']);self.assertEqual(len(fixture.calls),cc);self.assertEqual(self.snap(i)[0],updated)
   gameplay_calls=list(fixture.calls);final=self.snap(i);mobile.WORLD_POOL.close();cc=len(fixture.calls);self.assertEqual(self.q('read',id=i)['text'],r['text']);self.assertEqual(len(fixture.calls),cc)
   j=self.q('backup_import',content=self.q('backup_export',id=i)['content'])['id'];self.assertEqual(self.snap(j),final)
   if mode=='native':
    self.assertTrue(fixture.public_seen and any('合成同档叙事对照' in json.dumps(x,ensure_ascii=False) for x in fixture.public_seen),'world context missing from real native payload')
    scenes=[e['native_scene'] for e in final[0] if 'native_scene' in e];self.assertTrue(scenes)
    self.assertTrue(any(f['key']=='scene.qa_notice_board' and f['category']=='established' for s in scenes for f in s['new_facts']))
    # Each false structured assertion/contradiction/agency violation must roll
    # back. A malicious presentation-only claim is checked separately; if not
    # rejected it is a P0 gap, not certification of natural-language safety.
    for code in ('bad-assertion','bad-canon','bad-player','bad-prose'):
     fixture.mode=code;before=self.snap(i);p=self.q('read',id=i)
     try:self.q('act',**self.request(i,p,'拒绝测试',{'kind':'wait'}))
     except ValueError:self.assertEqual(self.snap(i),before)
     else:self.fail('native invalid candidate was committed: '+code)
  elapsed=round(sum(x.get('local_ms',0) for x in results),1);used=[x for x in results if x['accepted']];ask=[x for x in used if x['input']['kind']=='say']
  summary={'mode':mode,'attempted':len(results),'committed_exact_player_actions':len(used),'asks_answered':sum(bool(x.get('actual_npc_reply')) for x in ask),'asks_committed':len(ask),'callback_counts':{k:sum(x['route']==k for x in gameplay_calls) for k in {x['route'] for x in gameplay_calls}},'total_fixture_calls':len(gameplay_calls),'negative_test_calls':len(fixture.calls)-len(gameplay_calls),'elapsed_local_ms':elapsed,'mean_prose_chars':round(statistics.mean(x['chars'] for x in used),1) if used else 0,'rejected':[{k:v for k,v in x.items() if k in ('turn','reason','input')} for x in results if not x['accepted']]}
  print('COMPARISON',json.dumps(summary,ensure_ascii=False));return summary,results
 def test_identical_initial_and_inputs(self):
  raw,initial=self.initial();a,ar=self.run_mode('legacy',raw,initial)
  if os.environ.get('TW_NATIVE_BASELINE'):
   self.assertGreaterEqual(a['committed_exact_player_actions'],20);return
  b,br=self.run_mode('native',raw,initial)
  self.assertEqual([x['input'] for x in ar],[x['input'] for x in br]);self.assertGreaterEqual(a['committed_exact_player_actions'],20);self.assertGreaterEqual(b['committed_exact_player_actions'],20)
  self.assertGreaterEqual(b['asks_answered'],1);self.assertLess(b['callback_counts'].get('legacy-presentation',0),a['callback_counts'].get('legacy-presentation',0));self.assertEqual(self.q('usage')['calls'],0)
  if os.environ.get('TW_NATIVE_REPORT'):Path(os.environ['TW_NATIVE_REPORT']).write_text(json.dumps({'summary':[a,b],'legacy':ar,'native':br},ensure_ascii=False,indent=2))

if __name__=='__main__':unittest.main(verbosity=2)
