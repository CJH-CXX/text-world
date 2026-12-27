"""Advisor over actual fragmented SSE transport and mobile dispatch (local only).
No real model, external network, user key or paid request.
"""
import io,json,os,sqlite3,sys,tempfile,threading,unittest
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
BASE=Path(__file__).resolve().parents[1]
sys.path[:0]=[os.environ['TW_TEST_PACKAGE_ROOT']] if 'TW_TEST_PACKAGE_ROOT' in os.environ else [
    str(BASE/'assets'),str(BASE.parent),str(BASE.parent/'lite_engine')]
import lite,mobile,world_editor
from lite import LiteWorld,DeepSeek
from genesis_system import initialize,propose
from world_advisor import ask,history,META_MARKER
USAGE={'prompt_tokens':40,'prompt_cache_hit_tokens':30,'prompt_cache_miss_tokens':10,
       'completion_tokens':12,'total_tokens':52}
DONE=b'data: [DONE]\n\n'
def event(obj):return ('data: '+json.dumps(obj,ensure_ascii=False,separators=(',',':'))+'\r\n\r\n').encode()
def chunk(text=None,finish=None,reasoning=None):
    delta={}
    if text is not None:delta['content']=text
    if reasoning is not None:delta['reasoning_content']=reasoning
    return event({'choices':[{'index':0,'delta':delta,'finish_reason':finish}]})
def usage():return event({'choices':[],'usage':USAGE})
class Split(io.BytesIO):
    def read1(self,n):return self.read(min(n,3))

class AdvisorStreamTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)
        self.api=DeepSeek('LOCAL_SYNTHETIC_NO_KEY',timeout=2)
    def world(self,key='synthetic-a'):
        w=LiteWorld(self.root/(key+'.sqlite'),offline=True);self.addCleanup(w.close)
        if not w.kernel.records():
            initialize(w,propose('用于流式隔离测试',{'family':'都市日常','seed':42}),confirmed=True)
        return w
    def fixture(self,wire):
        def read(req,timeout):
            payload=json.loads(req.data)
            self.assertTrue(payload['stream'])
            self.assertNotIn('response_format',payload)
            return Split(wire)
        return patch.object(lite,'open_model',side_effect=read)
    def stream(self,w,wire,rid,delta=None,cancel=None):
        seen=[]
        def emit(s):
            seen.append(s)
            if delta:delta(s)
        with self.fixture(wire) as call:
            result=ask(self.root,'synthetic-a',w,'我现在怎么做？',self.api,rid,on_delta=emit,cancel=cancel)
            self.assertEqual(call.call_count,1)
        return result,seen
    def test_real_split_sse_metadata_only_after_finish_and_dedup(self):
        w=self.world();before=w.kernel.records()
        # Markers and JSON split over many events, UTF8 over byte reads.
        body='你处在居民区。可以自主决定下一步。'
        metadata=json.dumps({'refs':['P.status'],'proposal':{'kind':'direction','text':'后续描写自主选择。'}},ensure_ascii=False)
        parts=[body[:7],body[7:],META_MARKER[:4],META_MARKER[4:11],META_MARKER[11:],
               metadata[:3],metadata[3:17],metadata[17:]]
        wire=chunk(reasoning='PRIVATE_CHAIN_NEVER_DISPLAY')+b''.join(chunk(x) for x in parts)+chunk(finish='stop')+usage()+DONE
        def observe(s):
            self.assertNotIn(META_MARKER,s);self.assertNotIn('PRIVATE_CHAIN',s)
            self.assertEqual(world_editor.status(self.root,'synthetic-a')['pending'],[])
            m=history(self.root,'synthetic-a')['messages'][-1]
            self.assertEqual(m['state'],'streaming')
            self.assertTrue(m['text'])
        r,seen=self.stream(w,wire,'request-1',observe)
        self.assertEqual(''.join(seen),body)
        self.assertEqual(r['status'],'ok');self.assertEqual(r['stream_status'],'completed')
        self.assertEqual(r['answer'],body);self.assertEqual(r['sources'][0]['id'],'P.status')
        self.assertEqual(r['proposal']['kind'],'direction')
        self.assertEqual(world_editor.author_context(self.root,'synthetic-a')['direction'],[])
        self.assertEqual(w.kernel.records(),before)
        self.assertEqual(history(self.root,'synthetic-a')['messages'],r['messages'])
        with patch.object(lite,'open_model',side_effect=AssertionError('duplicate must never send')):
            duplicate=ask(self.root,'synthetic-a',w,'我现在怎么做？',self.api,'request-1',on_delta=lambda s:self.fail('duplicate delta'))
        self.assertEqual(duplicate,r)
        self.assertEqual(len(history(self.root,'synthetic-a')['messages']),2)
        self.assertEqual(world_editor.status(self.root,'synthetic-a')['pending'][0]['token'],r['proposal']['token'])
        world_editor.confirm(self.root,'synthetic-a',w,r['proposal']['token'],r['revision'])
        self.assertEqual(world_editor.author_context(self.root,'synthetic-a')['direction'],['后续描写自主选择。'])
        self.assertEqual(w.kernel.records(),before)

    def test_incomplete_length_bad_metadata_and_no_unsafe_preview(self):
        w=self.world();before=w.kernel.records()
        good=json.dumps({'refs':['P.status'],'proposal':{'kind':'setting','text':'保持日常。'}},ensure_ascii=False)
        invalid_ref=json.dumps({'refs':['E999.999'],'proposal':{'kind':'title','text':'伪造'}},ensure_ascii=False)
        bad_dup='{"refs":[],"refs":[],"proposal":null}'
        cases=[
            (chunk('实际收到一段。')+chunk(META_MARKER[:9])+usage(),'interrupted'),
            (chunk('实际收到一段。')+chunk(META_MARKER+good)+chunk(finish='length')+usage()+DONE,'length'),
            (chunk('实际收到一段。')+chunk(META_MARKER+invalid_ref)+chunk(finish='stop')+usage()+DONE,'invalid_metadata'),
            (chunk('实际收到一段。')+chunk(META_MARKER+bad_dup)+chunk(finish='stop')+usage()+DONE,'invalid_metadata'),
            (chunk('实际收到一段。')+chunk(finish='stop')+usage()+DONE,'invalid_metadata'),
        ]
        for j,(wire,reason) in enumerate(cases):
            with self.subTest(reason=reason,j=j):
                r,seen=self.stream(w,wire,'bad-'+str(j))
                self.assertEqual(''.join(seen),'实际收到一段。')
                self.assertEqual(r['status'],'partial')
                self.assertEqual(r['stream_status'],reason)
                self.assertEqual(r['answer'],'实际收到一段。')
                self.assertEqual(r['sources'],[]);self.assertIsNone(r['proposal'])
                self.assertEqual(r['messages'][-1]['state'],'partial')
                self.assertFalse(r['action_executed'])
        self.assertEqual(world_editor.status(self.root,'synthetic-a')['pending'],[])
        self.assertEqual(w.kernel.records(),before)

    def test_cancel_during_real_delta_and_cached_partial(self):
        w=self.world();before=w.kernel.records();stop=threading.Event()
        raw=chunk('保留这一句。')+chunk('不准显示后续')+chunk(META_MARKER+'{"refs":[],"proposal":null}')+chunk(finish='stop')+usage()+DONE
        r,seen=self.stream(w,raw,'cancelled',lambda d:stop.set(),cancel=stop)
        self.assertEqual(seen,['保留这一句。']);self.assertEqual(r['answer'],'保留这一句。')
        self.assertEqual(r['stream_status'],'cancelled')
        self.assertEqual(r['messages'][-1]['state'],'partial')
        self.assertIsNone(r['proposal'])
        with patch.object(lite,'open_model',side_effect=AssertionError('must not retry')):
            repeat=ask(self.root,'synthetic-a',w,'我现在怎么做？',self.api,'cancelled',on_delta=lambda s:None)
        self.assertEqual(repeat,r);self.assertEqual(w.kernel.records(),before)

    def test_old_history_confirmed_editor_and_structured_compatibility(self):
        w=self.world();before=w.kernel.records()
        old=ask(self.root,'synthetic-a',w,'旧版问题',lambda *a:(
            {'answer':'旧版回答','refs':[],'proposal':{'kind':'direction','text':'原有作者方向。'}},{}),'old')
        world_editor.confirm(self.root,'synthetic-a',w,old['proposal']['token'],old['revision'])
        # A provider that ignores stream framing and returns its old JSON
        # envelope must not show raw JSON; only final validated answer.
        raw=json.dumps({'answer':'保留旧历史。','refs':[],'proposal':None},ensure_ascii=False)
        wire=chunk(raw[:8])+chunk(raw[8:])+chunk(finish='stop')+usage()+DONE
        def read(req,timeout):
            payload=json.loads(req.data)
            packet=json.loads(payload['messages'][1]['content'])
            self.assertEqual(packet['confirmed_author_notes_not_facts']['direction'],['原有作者方向。'])
            self.assertEqual(packet['previous_chat_not_evidence'][-1]['text'],'旧版回答')
            return Split(wire)
        seen=[]
        with patch.object(lite,'open_model',side_effect=read):
            r=ask(self.root,'synthetic-a',w,'新版本问题',self.api,'new',on_delta=seen.append)
        self.assertEqual(seen,['保留旧历史。'])
        self.assertEqual(r['messages'][:2],old['messages'])
        self.assertEqual(r['status'],'ok')
        self.assertEqual(world_editor.author_context(self.root,'synthetic-a')['direction'],['原有作者方向。'])
        self.assertEqual(w.kernel.records(),before)

    def test_interrupted_persisted_attempt_and_cross_world_not_replayed(self):
        w=self.world();before=w.kernel.records()
        # Exercise migration and create a failed/partial attempt as if the app
        # died after checkpointing text in SQLite before terminal receipt.
        self.stream(w,chunk('真实已有前缀。')+usage(),'crash')
        with sqlite3.connect(self.root/'world_advisor.db') as db:
            db.execute("UPDATE advisor_requests SET state='started',result='{}' WHERE request_id='crash'")
            db.execute("UPDATE messages SET state='streaming',stream_status='streaming' WHERE request_id='crash' AND role='advisor'")
        h=history(self.root,'synthetic-a')['messages'][-1]
        self.assertEqual(h['state'],'interrupted')
        with patch.object(lite,'open_model',side_effect=AssertionError('no network after crash')):
            r=ask(self.root,'synthetic-a',w,'我现在怎么做？',self.api,'crash',on_delta=lambda s:None)
        self.assertEqual(r['status'],'partial');self.assertEqual(r['answer'],'真实已有前缀。')
        self.assertEqual(r['stream_status'],'interrupted')
        self.assertEqual(history(self.root,'other-world')['messages'],[])
        self.assertEqual(w.kernel.records(),before)

    def test_mobile_real_loopback_sse_visible_before_completion_accounted_once(self):
        def q(op,**kw):return mobile.handle(dict(op=op,root=str(self.root),**kw))
        q('set_budget',settings={'daily_yuan':'0','turn_yuan':'0','tariff':'custom','custom_model':'deepseek-flash',
           'hit_per_m':'1','miss_per_m':'2','out_per_m':'3'})
        draft=q('preview',source='合成社区移动流式测试',config={'family':'都市日常','seed':5})
        wid=q('create',token=draft['token'],mode='ultra')['id'];before=q('read',id=wid)
        ack=threading.Event();done=threading.Event()
        class Server(ThreadingHTTPServer):daemon_threads=True
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_POST(self):
                payload=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                self.server.received.append(payload)
                self.send_response(200);self.send_header('Content-Type','text/event-stream');self.end_headers()
                self.wfile.write(chunk(reasoning='INTERNAL_ONLY')+chunk('你可以先看看自己的物资。'));self.wfile.flush()
                # No final response exists until first real JNI event delivered.
                if not ack.wait(2):return
                end=chunk('仍由你决定。')+chunk(META_MARKER[:8])+chunk(META_MARKER[8:]+'{"refs":["P.inventory"],"proposal":null}')+chunk(finish='stop')+usage()+DONE
                for i in range(0,len(end),3):self.wfile.write(end[i:i+3]);self.wfile.flush()
                done.set()
        srv=Server(('127.0.0.1',0),Handler);srv.received=[]
        th=threading.Thread(target=srv.serve_forever,daemon=True);th.start()
        self.addCleanup(srv.server_close);self.addCleanup(srv.shutdown)
        events=[]
        def sink(raw):
            e=json.loads(raw)
            if e.get('type')=='advisor_delta':
                events.append(e['text'])
                if not ack.is_set():
                    self.assertFalse(done.is_set())
                    self.assertEqual(history(self.root,wid)['messages'][-1]['state'],'streaming')
                    ack.set()
        req=dict(op='world_advisor',root=str(self.root),id=wid,online=True,key='LOCAL_SYNTHETIC_NO_KEY',
                 question='我能做什么？',request_id='bridge-stream')
        with patch.object(lite,'PROVIDER_URL','http://127.0.0.1:'+str(srv.server_port)+'/chat/completions'):
            one=json.loads(mobile.dispatch(json.dumps(req),sink,lambda:False))
            self.assertTrue(one['ok'],one)
            self.assertEqual(events,['你可以先看看自己的物资。','仍由你决定。'])
            two=json.loads(mobile.dispatch(json.dumps(req),lambda s:None,lambda:False))
        self.assertEqual(len(srv.received),1)
        self.assertTrue(srv.received[0]['stream'])
        self.assertTrue(ack.is_set() and done.is_set())
        r=one['data']
        self.assertEqual(r['answer'],''.join(events))
        self.assertEqual(r['usage']['calls'],1)
        self.assertEqual((r['usage']['input'],r['usage']['output']),(40,12))
        self.assertEqual(two['data']['request_id'],r['request_id'])
        self.assertEqual(two['data']['usage']['calls'],1)
        self.assertEqual(q('read',id=wid)['revision'],before['revision'])
        self.assertEqual(len(q('advisor_history',id=wid)['messages']),2)

if __name__=='__main__':unittest.main(verbosity=2)
