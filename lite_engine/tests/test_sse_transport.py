"""Actual loopback HTTP SSE and split-byte fixtures; no external provider/Key."""
import io,json,socket,threading,time,unittest
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from unittest.mock import patch
import lite
from lite import DeepSeek,StreamFailure
USAGE={'prompt_tokens':40,'prompt_cache_hit_tokens':30,'prompt_cache_miss_tokens':10,'completion_tokens':12,'total_tokens':52}
def ev(obj):
 return ('data: '+json.dumps(obj,ensure_ascii=False,separators=(',',':'))+'\r\n\r\n').encode()
def chunk(text=None,finish=None,reasoning=None):
 d={}
 if text is not None:d['content']=text
 if reasoning is not None:d['reasoning_content']=reasoning
 return ev({'choices':[{'index':0,'delta':d,'finish_reason':finish}]})
def usage(v=USAGE):return ev({'choices':[],'usage':v})
DONE=b'data: [DONE]\n\n'
class Split(io.BytesIO):
 def __init__(self,value,step=1):
  super().__init__(value);self.step=step
 def read1(self,n):return self.read(min(n,self.step))

class SSE(unittest.TestCase):
 def setUp(self):self.api=DeepSeek('TEST_NO_REAL_KEY',timeout=2)
 def fixture(self,body,step=1):
  def open_(req,timeout):
   payload=json.loads(req.data)
   self.assertTrue(payload['stream'])
   self.assertEqual(payload['stream_options'],{'include_usage':True})
   self.assertNotIn('response_format',payload)
   self.assertEqual(req.get_header('Accept'),'text/event-stream')
   return Split(body,step)
  return patch('lite.open_model',open_)
 def test_utf8_and_crlf_split_multiline_hidden_reasoning(self):
  # Multi-line data; utf-8 splits, comments, heartbeat and mixed delimiters.
  multi=b':heartbeat\r\ndata: {"choices":\r\ndata: [{"index":0,"delta":{"content":"'+ '山门'.encode()+b'"}}]}\r\n\r\n'
  wire=b'\xef\xbb\xbf'+chunk(reasoning='PRIVATE_CHAIN_NOT_VISIBLE')+multi+chunk('前。')+chunk(finish='stop')+usage()+DONE
  out=[]
  with self.fixture(wire):answer,actual=self.api.presentation_stream('narrate',{},100,on_delta=out.append)
  self.assertEqual(out,['山门','前。']);self.assertEqual(answer,{'content':'山门前。','finish_reason':'stop'})
  self.assertEqual(actual,USAGE);self.assertNotIn('PRIVATE',str(out))
 def test_cumulative_usage_not_summed_and_length(self):
  first={**USAGE,'completion_tokens':2}
  wire=chunk('完整一段。')+usage(first)+chunk('半句',finish='length')+usage()+DONE
  with self.fixture(wire,7):r,u=self.api.presentation_stream('n',{},100)
  self.assertEqual(r['finish_reason'],'length');self.assertEqual(r['content'],'完整一段。半句');self.assertEqual(u,USAGE)
 def test_missing_done_or_missing_finish_or_bad_json(self):
  cases=[(chunk('已收到。')+chunk(finish='stop')+usage(),'provider_stream_incomplete'),
         (chunk('已收到。')+usage()+DONE,'provider_stream_incomplete'),
         (chunk('已收到。')+usage()+b'data: {broken\n\n'+DONE,'provider_format')]
  for wire,code in cases:
   with self.subTest(code=code),self.fixture(wire),self.assertRaises(StreamFailure) as caught:self.api.presentation_stream('n',{},100)
   self.assertEqual(caught.exception.reason_code,code)
   self.assertEqual(caught.exception.partial_content,'已收到。');self.assertEqual(caught.exception.usage,USAGE)
 def test_filtered_and_unterminated_event(self):
  with self.fixture(chunk('可见前句')+usage()+chunk(finish='content_filter')+DONE),self.assertRaises(StreamFailure) as ex:self.api.presentation_stream('n',{},100)
  self.assertEqual(ex.exception.reason_code,'provider_filtered');self.assertEqual(ex.exception.usage,USAGE)
  with self.fixture(chunk('完整。')+b'data: {"choices":[{"delta":{"content":"UNTERMINATED"}}]}\n'),self.assertRaises(StreamFailure) as ex:self.api.presentation_stream('n',{},100)
  self.assertEqual(ex.exception.partial_content,'完整。')
 def test_no_content_and_no_usage_never_guess(self):
  with self.fixture(chunk(reasoning='hidden')+chunk(finish='stop')+DONE),self.assertRaises(StreamFailure) as e:self.api.presentation_stream('n',{},100)
  self.assertEqual(e.exception.reason_code,'provider_empty');self.assertEqual(e.exception.usage,{})
  with self.fixture(chunk('已收到正文。')+chunk(finish='stop')+DONE),self.assertRaises(StreamFailure) as e:
   self.api.presentation_stream('n',{},100,on_delta=lambda d:(_ for _ in ()).throw(RuntimeError('private callback')))
  self.assertEqual(e.exception.reason_code,'provider_callback_failed');self.assertNotIn('private callback',str(e.exception))
 def test_cancel_after_delta_keeps_usage_already_delivered_without_more_text(self):
  wire=chunk('收到前缀')+chunk('不可再显示')+usage()+chunk(finish='stop')+DONE
  event=threading.Event();seen=[]
  def callback(s):seen.append(s);event.set()
  with self.fixture(wire,4096),self.assertRaises(StreamFailure) as e:
   self.api.presentation_stream('n',{},100,on_delta=callback,cancel=event)
  self.assertEqual(seen,['收到前缀']);self.assertEqual(e.exception.partial_content,'收到前缀')
  self.assertEqual(e.exception.usage,USAGE);self.assertEqual(e.exception.reason_code,'provider_cancelled')
 def test_pre_cancel_never_sends(self):
  e=threading.Event();e.set()
  with patch('lite.open_model',side_effect=AssertionError('must not send')) as m,self.assertRaises(StreamFailure) as ex:self.api.presentation_stream('n',{},100,cancel=e)
  self.assertEqual(m.call_count,0);self.assertEqual(ex.exception.reason_code,'provider_cancelled')
  self.assertEqual(ex.exception.usage,{})
 def _server(self,send):
  class Server(ThreadingHTTPServer):daemon_threads=True
  class Handler(BaseHTTPRequestHandler):
   def log_message(self,*args):pass
   def do_POST(self):
    n=int(self.headers['Content-Length']);self.server.received.append(json.loads(self.rfile.read(n)))
    self.send_response(200);self.send_header('Content-Type','text/event-stream');self.send_header('Connection','close');self.end_headers()
    try:send(self)
    except (BrokenPipeError,ConnectionResetError,OSError):pass
  srv=Server(('127.0.0.1',0),Handler);srv.received=[]
  t=threading.Thread(target=srv.serve_forever,daemon=True);t.start()
  self.addCleanup(srv.server_close);self.addCleanup(srv.shutdown)
  return srv,'http://127.0.0.1:'+str(srv.server_port)+'/chat/completions'
 def test_real_http_delivers_before_provider_done(self):
  acknowledged=threading.Event()
  def send(h):
   h.wfile.write(chunk('第一段。'));h.wfile.flush()
   # Provider cannot finish until the client visibly receives first actual
   # delta; this would deadlock with buffered read-until-response or fake typing.
   if not acknowledged.wait(1):return
   wire=chunk('第二段。')+chunk(finish='stop')+usage()+DONE
   for i in range(0,len(wire),3):h.wfile.write(wire[i:i+3]);h.wfile.flush()
  srv,url=self._server(send);events=[]
  def cb(s):
   events.append(s);acknowledged.set()
  with patch.object(lite,'PROVIDER_URL',url):
   value,u=self.api.presentation_stream('real SSE fixture',{},100,on_delta=cb)
  self.assertEqual(len(srv.received),1);self.assertEqual(events,['第一段。','第二段。'])
  self.assertEqual(value['content'],'第一段。第二段。');self.assertEqual(u,USAGE)
 def test_real_http_cancel_while_blocked_does_not_wait_for_end(self):
  ready=threading.Event();release=threading.Event();cancel=threading.Event();self.addCleanup(release.set)
  def send(h):
   h.wfile.write(chunk('保留前缀。')+usage());h.wfile.flush();ready.set();release.wait(5)
   h.wfile.write(chunk('禁止继续显示')+chunk(finish='stop')+DONE);h.wfile.flush()
  srv,url=self._server(send);events=[]
  def cb(s):events.append(s)
  def later():
   ready.wait(1)
   # Allow usage-only event to be consumed, then stop while socket read blocks.
   time.sleep(.15);cancel.set()
  t=threading.Thread(target=later,daemon=True);t.start();start=time.monotonic()
  with patch.object(lite,'PROVIDER_URL',url),self.assertRaises(StreamFailure) as e:self.api.presentation_stream('n',{},100,on_delta=cb,cancel=cancel)
  elapsed=time.monotonic()-start;release.set()
  self.assertLess(elapsed,1.5)
  self.assertEqual(e.exception.reason_code,'provider_cancelled');self.assertEqual(e.exception.partial_content,'保留前缀。')
  self.assertEqual(e.exception.usage,USAGE);self.assertEqual(events,['保留前缀。']);self.assertEqual(len(srv.received),1)
 def test_real_http_timeout_keeps_received_usage(self):
  release=threading.Event();self.addCleanup(release.set)
  def send(h):
   h.wfile.write(chunk('收到。')+usage());h.wfile.flush();release.wait(4)
  srv,url=self._server(send);d=DeepSeek('TEST_NO_REAL_KEY',timeout=.3);start=time.monotonic()
  with patch.object(lite,'PROVIDER_URL',url),self.assertRaises(StreamFailure) as e:d.presentation_stream('n',{},100,is_cancelled=lambda:False)
  release.set();self.assertLess(time.monotonic()-start,1.5)
  self.assertEqual(e.exception.reason_code,'provider_timeout');self.assertEqual(e.exception.usage,USAGE)
  self.assertEqual(e.exception.partial_content,'收到。')
if __name__=='__main__':unittest.main()
