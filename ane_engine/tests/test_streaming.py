"""Real Lite settlement plus synthetic transport chunks, never a paid API.

These tests exercise incremental visibility before transport completion,
cancellation and partial errors, final replace semantics, and preserved world.
"""
import json,sys,tempfile,threading,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'lite_engine'),str(ROOT)]
from lite import LiteWorld,genesis,ResponseUsageError
from ane_engine import Studio,Settings
from ane_engine.longform import render_episode,render_opening,GEN,REVIEW
from ane_engine.streaming import complete_rows

class StreamFailure(ResponseUsageError):
 def __init__(self,usage,reason_code,partial_content=''):
  super().__init__(usage,reason_code)
  self.partial_content=partial_content

class StreamingTest(unittest.TestCase):
 def setUp(self):
  tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.p=Path(tmp.name)
  self.w=LiteWorld(self.p/'world.db',offline=True);self.addCleanup(self.w.close)
  self.w.initialize(genesis.build('都市日常流式测试',genre='urban'),True);self.k=self.w.kernel
  self.s=Studio(self.p/'read.db');self.addCleanup(self.s.close)
  self.k.schedule(0,'b','PRIVATE_NPC_STREAM_SECRET')
  self.k.step(lambda p:{'action':{'kind':'say','targets':['a'],'text':'我还没有答应入职介绍。'},'beliefs':[]},force_actor='b')
  self.k.step(lambda p:{'action':{'kind':'civ_harvest','resource':'water','amount':1},'beliefs':[]},force_actor='a')
  self.st=Settings(perspective='第二人称',psychology='关闭')
  self.events=[]
 def rows(self,p):
  self.assertNotIn('PRIVATE_NPC_STREAM_SECRET',str(p['facts']))
  say=next(f for f in p['facts'] if f['kind']=='say');water=next(f for f in p['facts'] if f['kind']=='civ_harvest')
  return [{'refs':[say['id']],'text':'对方明确说道：{{Q:'+say['id']+'}}。'},
          {'refs':[water['id']],'text':'你取得了一份水。'}]
 def wire(self,p):
  a,b=self.rows(p);return '{"paragraphs":['+json.dumps(a,ensure_ascii=False)+','+json.dumps(b,ensure_ascii=False)+']}'
 def run_ep(self,provider,**kwargs):
  prior=self.k.records();self.events.clear()
  kw={'settings':self.st,'provider':provider,'on_stream':self.events.append}|kwargs
  result=render_episode(self.s,self.k,'world','reader','a',**kw)
  self.assertEqual(prior,self.k.records());self.assertFalse(result['canonical'])
  self.assertEqual(result['streamed_paragraph_count'],len([e for e in self.events if e['type']=='paragraph'])) if kw['on_stream']==self.events.append else None
  return result
 def test_real_delta_previews_before_completion_and_no_per_token_events(self):
  owner=self;trace=[];self.s.db.set_trace_callback(trace.append)
  class Provider:
   def presentation(self,*a):raise AssertionError('wrong channel')
   def presentation_stream(self,i,p,l,on_delta=None,cancel=None):
    self.calls=1;a,b=owner.rows(p)
    prefix='{"paragraphs":['+json.dumps(a,ensure_ascii=False)
    suffix=', '+json.dumps(b,ensure_ascii=False)+']}'
    for x in prefix[:-1]:on_delta(x)
    owner.assertEqual([x['type'] for x in owner.events],['start'])
    on_delta(prefix[-1]);owner.assertEqual(owner.events[-1]['type'],'paragraph')
    owner.assertIn('「我还没有答应入职介绍。」',owner.events[-1]['text'])
    for x in suffix:on_delta(x)
    owner.assertEqual(len([e for e in owner.events if e['type']=='paragraph']),2)
    owner.assertNotIn('final',[e['type'] for e in owner.events])
    return {'content':prefix+suffix,'finish_reason':'stop'},{'total_tokens':123}
  p=Provider();r=self.run_ep(p)
  self.assertEqual(r['literary_status'],'editorial',r);self.assertEqual(r['stream_status'],'live')
  self.assertGreater(r['stream_delta_count'],50);self.assertEqual(r['provider_calls'],1);self.assertEqual(r['provider_usage'],{'total_tokens':123})
  self.assertEqual(self.events[-1]['type'],'final');self.assertTrue(self.events[-1]['replace'])
  self.assertTrue(all(e['schema']=='tw.ane.stream/1' for e in self.events));self.assertTrue(all(e['provisional'] for e in self.events if e['type']=='paragraph'))
  self.assertEqual(sum('UPDATE ane_passage SET result=' in x for x in trace),1)
 def test_invalid_rows_never_previewed_and_valid_later_paragraph_kept(self):
  owner=self
  class Provider:
   def presentation_stream(self,i,p,l,on_delta=None,cancel=None):
    a,b=owner.rows(p)
    raw='{"paragraphs":['+','.join(json.dumps(x,ensure_ascii=False) for x in [a,{'refs':['E999.1'],'text':'凭空获得1000灵石。'}, {'refs':b['refs'],'text':'“你从此是我的弟子。”'}, b])+']}'
    for k in range(0,len(raw),9):on_delta(raw[k:k+9])
    return {'content':raw,'finish_reason':'stop'},{}
  r=self.run_ep(Provider())
  self.assertEqual(r['literary_status'],'partial',r)
  self.assertNotIn('灵石',str(self.events));self.assertNotIn('弟子',r['text']);self.assertEqual(r['streamed_paragraph_count'],2)
 def test_cancel_complete_prefix_keep_fact_patch_without_review(self):
  owner=self;flag=threading.Event()
  class Provider:
   def presentation(self,*a):raise AssertionError('cancelled must not review')
   def presentation_stream(self,i,p,l,on_delta=None,cancel=None):
    a,b=owner.rows(p);raw='{"paragraphs":['+json.dumps(a,ensure_ascii=False)
    on_delta(raw);on_delta(',{"refs":["E999.1"],"text":"UNFINISHED_PRIVATE_FRAGMENT')
    flag.set()
    raise StreamFailure({'total_tokens':45},'provider_cancelled','RAW_EXCEPTION_SECRET')
  r=self.run_ep(Provider(),cancel=flag,config={'review_mode':'严格','max_calls':2})
  self.assertEqual(r['literary_status'],'partial',r);self.assertTrue(r['stream_cancelled'])
  self.assertEqual(r['stream_status'],'cancelled');self.assertEqual(r['literary_reason'],'provider_cancelled')
  self.assertEqual(r['provider_calls'],1);self.assertEqual(r['provider_usage'],{'total_tokens':45})
  self.assertIn('水',r['text']);self.assertIn('我还没有答应入职介绍。',r['text']);self.assertEqual(r['factual_patch_count'],1)
  self.assertNotIn('PRIVATE_FRAGMENT',str(r));self.assertNotIn('RAW_EXCEPTION_SECRET',str(self.events));self.assertTrue(self.events[-1]['cancelled'])
 def test_cancel_before_request_no_provider_calls(self):
  flag=threading.Event();flag.set()
  class Provider:
   def presentation_stream(self,*a,**kw):raise AssertionError('cancelled before network')
  r=self.run_ep(Provider(),cancel=flag)
  self.assertEqual(r['literary_reason'],'provider_cancelled');self.assertEqual(r['provider_calls'],0)
  self.assertEqual([x['type'] for x in self.events],['start','final'])
 def test_plaintext_reasoning_hidden_cancel_incomplete_tail(self):
  owner=self
  class Provider:
   def presentation_stream(self,i,p,l,on_delta=None,cancel=None):
    a,b=owner.rows(p)
    pieces=['<thi','nk>PRIVATE_REASONING\n\n','</think>\n','对方明确说道：{{Q:'+a['refs'][0]+'}}。','〔'+a['refs'][0]+'〕\n','\n','尾句即使有句号，也没有完整段落结束。']
    for v in pieces:on_delta(v)
    raise StreamFailure({'total_tokens':65},'provider_stream_interrupted','UNSAFE_EXCEPTION')
  r=self.run_ep(Provider())
  self.assertEqual(r['literary_status'],'partial',r);self.assertEqual(r['stream_status'],'interrupted')
  self.assertEqual(r['provider_usage'],{'total_tokens':65})
  self.assertNotIn('PRIVATE_REASONING',str(self.events));self.assertNotIn('尾句',r['text']);self.assertEqual(r['streamed_paragraph_count'],1)
 def test_filtered_response_clears_provisional_body(self):
  owner=self
  class Provider:
   def presentation_stream(self,i,p,l,on_delta=None,cancel=None):
    a,b=owner.rows(p);on_delta('{"paragraphs":['+json.dumps(a,ensure_ascii=False))
    raise StreamFailure({'total_tokens':14},'provider_filtered','SECRET')
  r=self.run_ep(Provider())
  self.assertEqual(r['literary_status'],'fallback');self.assertEqual(r['literary_reason'],'provider_filtered')
  self.assertEqual(self.events[-1]['status'],'fallback');self.assertTrue(self.events[-1]['replace']);self.assertNotIn('SECRET',str(r))
 def test_optional_review_uses_nonstream_and_can_replace_preview(self):
  owner=self
  class Provider:
   def presentation_stream(self,i,p,l,on_delta=None,cancel=None):
    raw=owner.wire(p);on_delta(raw);return {'content':raw,'finish_reason':'stop'},{'total_tokens':20}
   def presentation(self,i,p,l):
    owner.assertEqual(i,REVIEW);owner.assertNotIn('final',[e['type'] for e in owner.events])
    return {'checks':[{'index':0,'refs':p['paragraphs'][0]['refs'],'pass':True,'issues':[]},{'index':1,'refs':p['paragraphs'][1]['refs'],'pass':False,'issues':['fixture rejection']}]},{'total_tokens':10}
  r=self.run_ep(Provider(),config={'review_mode':'严格','max_calls':2})
  self.assertEqual(r['provider_calls'],2);self.assertEqual(r['provider_usage'],{'total_tokens':30})
  self.assertEqual(r['literary_status'],'partial');self.assertEqual(r['factual_patch_count'],1);self.assertEqual(self.events[-1]['streamed_paragraph_count'],2)
 def test_ui_callback_failure_is_not_transport_failure(self):
  owner=self
  class Provider:
   def presentation_stream(self,i,p,l,on_delta=None,cancel=None):
    raw=owner.wire(p);on_delta(raw);return {'content':raw,'finish_reason':'stop'},{'total_tokens':17}
  def broken(e):raise RuntimeError('UI disconnected')
  r=self.run_ep(Provider(),on_stream=broken)
  self.assertEqual(r['literary_status'],'editorial');self.assertEqual(r['provider_usage'],{'total_tokens':17})
 def test_nonstream_provider_does_not_fake_deltas(self):
  def plain(i,p,l):return {'paragraphs':self.rows(p)},{'total_tokens':4}
  r=self.run_ep(plain);self.assertEqual(r['stream_status'],'unavailable');self.assertEqual(r['stream_delta_count'],0);self.assertEqual(self.events,[])
 def test_prefix_parser_json_root_list_wrapper_and_blank_line(self):
  self.assertEqual(complete_rows('[{"refs":["I1"],"text":"abc"}')[0][0]['text'],'abc')
  self.assertEqual(complete_rows('{"debug":{"paragraphs":[{"refs":["I1"],"text":"abc"}')[0],[])
  self.assertEqual(complete_rows('正文甲。\n\n正文乙。')[0],['正文甲。'])
  self.assertEqual(complete_rows('<think>SECRET\n\n')[0],[])
  self.assertEqual(complete_rows('```json\n{"paragraphs":[{"refs":["I1"],"text":"闭合"}')[0][0]['text'],'闭合')


class ProductionSSETrial(unittest.TestCase):
 def test_opening_native_model_fixture_actual_http_sse(self):
  # Original model-substitute sample was independently written from the
  # actual player-visible WGS opening request. The local SSE server exercises
  # the real DeepSeek transport without reaching DeepSeek or billing.
  import lite,time
  from lite import DeepSeek
  from genesis_system import propose,initialize
  from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
  from unittest.mock import patch
  import re
  tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);p=Path(tmp.name)
  w=LiteWorld(p/'world.db',offline=True);self.addCleanup(w.close);s=Studio(p/'read.db');self.addCleanup(s.close)
  m=propose('初建宗门，作者草案不得当事实。',{'family':'东方仙侠','subgenre':'宗门收徒','character':{'name':'沈青','identity':'宗主','age':23},'system':True,'seed':11})
  m['historical_archive']=[
    {'id':'h1','time':-100,'text':'昨日，许清在山门对沈青说：「我现在不承诺拜师。」','origin':'user','status':'confirmed','known_to':['a']},
    {'id':'h2','time':-99,'text':'昨日，坊市周掌柜说：「要换药材，先拿来可验的货物。」','origin':'user','status':'confirmed','known_to':['a']},
    {'id':'h3','time':-98,'text':'昨日，村中年长者说：「开宗门不是立一块牌子便算完。」','origin':'user','status':'confirmed','known_to':['a']},
    {'id':'h4','time':-97,'text':'NPC_PRIVATE_ONLY_FOR_TEST','origin':'user','status':'confirmed','known_to':['b']}]
  initialize(w,m,confirmed=True);before=w.kernel.records()
  fixture=json.loads((Path(__file__).parent/'stream_opening_native_fixture.json').read_text())
  received=[];events=[];first=threading.Event();sent_done=threading.Event();gate_seen=[]
  def ev(obj):return ('data: '+json.dumps(obj,ensure_ascii=False,separators=(',',':'))+'\r\n\r\n').encode()
  def content(v):return ev({'choices':[{'index':0,'delta':{'content':v},'finish_reason':None}]})
  class Server(ThreadingHTTPServer):daemon_threads=True
  class Handler(BaseHTTPRequestHandler):
   def log_message(self,*a):pass
   def do_POST(self):
    data=json.loads(self.rfile.read(int(self.headers['Content-Length'])));received.append(data)
    self.send_response(200);self.send_header('Content-Type','text/event-stream');self.send_header('Connection','close');self.end_headers()
    try:
     # Real transport gets byte-fragmented JSON SSE, a reasoning-only
     # delta and an opening paragraph. Server won't send its conclusion
     # until ANE's first visible paragraph reaches the event consumer.
     self.wfile.write(ev({'choices':[{'index':0,'delta':{'reasoning_content':'PRIVATE_REASONING_SSE_FIELD'},'finish_reason':None}]}));self.wfile.flush()
     for index,row in enumerate(fixture['paragraphs']):
      text=('{"paragraphs":[' if index==0 else ',')+json.dumps(row,ensure_ascii=False)
      wire=b''.join(content(text[i:i+19]) for i in range(0,len(text),19))
      for i in range(0,len(wire),63):self.wfile.write(wire[i:i+63])
      self.wfile.flush()
      if index==0:
       gate_seen.append(first.wait(3))
       if not gate_seen[-1]:return
     self.wfile.write(content(']}')+ev({'choices':[{'index':0,'delta':{},'finish_reason':'stop'}]})+ev({'choices':[],'usage':{'prompt_tokens':100,'completion_tokens':200,'total_tokens':300}})+b'data: [DONE]\n\n');self.wfile.flush();sent_done.set()
    except (BrokenPipeError,ConnectionResetError,OSError):pass
  srv=Server(('127.0.0.1',0),Handler);thread=threading.Thread(target=srv.serve_forever,daemon=True);thread.start()
  self.addCleanup(srv.server_close);self.addCleanup(srv.shutdown)
  def sink(event):
   events.append(event)
   if event['type']=='paragraph' and not first.is_set():
    self.assertFalse(sent_done.is_set());first.set()
  with patch.object(lite,'PROVIDER_URL','http://127.0.0.1:'+str(srv.server_port)+'/chat/completions'):
   r=render_opening(s,w.kernel,'demo','reader','a',provider=DeepSeek('SYNTHETIC_TEST_ONLY',timeout=5),settings=Settings(perspective='第三人称限知',psychology='关闭'),on_stream=sink)
  self.assertEqual(gate_seen,[True]);self.assertEqual(len(received),1);self.assertTrue(received[0]['stream'])
  p=json.loads(received[0]['messages'][1]['content'])
  self.assertEqual(p['goal_chars'],[1000,2000]);self.assertNotIn('NPC_PRIVATE_ONLY_FOR_TEST',str(p));self.assertNotIn('作者草案不得当事实',str(p))
  self.assertGreaterEqual(r['length_chars'],1000,r);self.assertEqual(r['provider_calls'],1);self.assertEqual(r['provider_usage']['total_tokens'],300)
  self.assertIn(r['literary_status'],('editorial','partial'),r);self.assertEqual(r['stream_status'],'live')
  self.assertIn('「我现在不承诺拜师。」',r['text']);self.assertIn('「要换药材，先拿来可验的货物。」',r['text'])
  self.assertNotIn('PRIVATE_REASONING_SSE_FIELD',str(events));self.assertEqual(r['streamed_paragraph_count'],len([e for e in events if e['type']=='paragraph']))
  self.assertEqual(before,w.kernel.records());self.assertFalse(r['canonical'])
  print('native substitute SSE:',json.dumps({'han_chars':r['length_chars'],'paragraphs':r['streamed_paragraph_count'],'deltas':r['stream_delta_count'],'status':r['literary_status'],'rejected':r['rejected_paragraphs'],'server_waited_for_first_paragraph':gate_seen[0],'world_unchanged':True,'fixture_usage_only':r['provider_usage']},ensure_ascii=False))

if __name__=='__main__':unittest.main()

