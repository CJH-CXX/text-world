"""Integrated V026 stop/error/process-restart regression, actual local HTTP SSE.

The fake provider only serves deterministic, synthetic wire records on loopback.
It does not talk to DeepSeek, use real keys, or read any user history/save.
"""
import json,os,subprocess,sys,tempfile,threading,unittest
from contextlib import closing
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
BASE=Path(__file__).resolve().parents[1]
sys.path[:0]=[os.environ['TW_TEST_PACKAGE_ROOT']] if 'TW_TEST_PACKAGE_ROOT' in os.environ else [
    str(BASE/'assets'),str(BASE.parent),str(BASE.parent/'lite_engine')]
import lite,mobile
from intent import action_catalogue
from lite import LiteWorld
from engine.civilization import conservation

KEY='LOCAL_SYNTHETIC_NOT_A_REAL_KEY'
USAGE={'prompt_tokens':40,'completion_tokens':12,'prompt_cache_hit_tokens':30,'prompt_cache_miss_tokens':10}
DONE=b'data: [DONE]\n\n'
def event(obj):return ('data: '+json.dumps(obj,ensure_ascii=False,separators=(',',':'))+'\r\n\r\n').encode()
def chunk(content=None,finish=None):
    return event({'choices':[{'index':0,'delta':{'content':content} if content is not None else {},'finish_reason':finish}]})
def usage():return event({'choices':[],'usage':USAGE})
def response(content):
    return json.dumps({'choices':[{'finish_reason':'stop','message':{'content':content}}],'usage':USAGE},ensure_ascii=False).encode()

class LocalFixture(ThreadingHTTPServer):
    daemon_threads=True
    def __init__(self):
        super().__init__(('127.0.0.1',0),LocalHandler)
        self.mode='good';self.received=[];self.ack=threading.Event()
        self.url='http://127.0.0.1:'+str(self.server_port)+'/chat/completions'
        threading.Thread(target=self.serve_forever,daemon=True).start()

class LocalHandler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_POST(self):
        payload=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        packet=json.loads(payload['messages'][1]['content'])
        self.server.received.append((payload,packet))
        try:
            if payload.get('stream'):
                self.send_response(200);self.send_header('Content-Type','text/event-stream')
                self.send_header('Connection','close');self.end_headers()
                facts=[f for f in packet['facts'] if f['id'] in packet['current_ref_ids']]
                # A valid rewrite fixture must contain current facts, not
                # an unrelated standalone location snapshot. The latter is
                # intentionally screened by the reader's new recap policy.
                paragraphs=[];seen=set()
                for f in facts:
                    if f['id'] in seen:continue
                    seen.add(f['id']);text=f.get('text','')+('{{Q:'+f['id']+'}}' if 'quote' in f else '')
                    if text.strip():paragraphs.append({'refs':[f['id']],'text':text})
                if self.server.mode=='bad_rewrite':
                    self.wfile.write(chunk('{"paragraphs":[{"refs":["E999.999"],"text":"UNSOURCED_FAKE_EVENT"}]}')+
                                     chunk(finish='stop')+usage()+DONE);self.wfile.flush();return
                assert paragraphs,'fixture expected actual visible current facts'
                prefix='{"paragraphs":['+json.dumps(paragraphs[0],ensure_ascii=False)
                rest=''.join(','+json.dumps(p,ensure_ascii=False) for p in paragraphs[1:])+']}'
                if self.server.mode in ('cancel_sse','crash_sse'):
                    self.wfile.write(usage()+chunk(prefix));self.wfile.flush()
                    self.server.ack.wait(2)
                    self.wfile.write(chunk(rest)+chunk(finish='stop')+DONE);self.wfile.flush();return
                if self.server.mode=='cut_sse':
                    self.wfile.write(usage()+chunk(prefix)+chunk(',{"refs":["NO_SUCH_EVENT"],"text":"UNSAFE_UNFINISHED_TAIL'))
                    self.wfile.flush();return
                wire=chunk(prefix)+chunk(rest)+chunk(finish='stop')+usage()+DONE
                for i in range(0,len(wire),7):self.wfile.write(wire[i:i+7]);self.wfile.flush()
                return
            if isinstance(packet.get('paragraphs'),list):
                content=json.dumps({'checks':[{'index':i,'refs':x['refs'],'pass':True,'issues':[]} for i,x in enumerate(packet['paragraphs'])]})
            elif self.server.mode=='bad_decision':
                content='invalid json'
            elif 'actor' in packet:
                content=json.dumps({'action':{'kind':'wait'},'beliefs':[]})
            else:
                # Independent synthetic resident intents, never the player.
                assert 'a' not in packet
                content=json.dumps({'actors':{aid:{'action':{'kind':'wait'},'beliefs':[]} for aid in packet}})
            raw=response(content)
            self.send_response(200);self.send_header('Content-Type','application/json')
            self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
        except (BrokenPipeError,ConnectionResetError,OSError):pass

class Recovery(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)
        self.srv=LocalFixture();self.addCleanup(self.srv.server_close);self.addCleanup(self.srv.shutdown)
        self.addCleanup(self.srv.ack.set)
        self.q('set_budget',settings={'daily_yuan':'0','turn_yuan':'0','tariff':'custom','custom_model':'deepseek-flash',
                   'hit_per_m':'1','miss_per_m':'2','out_per_m':'3'})
        self.q('set_episode_settings',settings={'enabled':True,'length':'长','review_mode':'严格'})
    def raw(self,op,**kw):
        return json.dumps({'root':str(self.root),'op':op,**kw},ensure_ascii=False)
    def q(self,op,*,sink=None,cancel=None,**kw):
        r=json.loads(mobile.dispatch(self.raw(op,**kw),sink,cancel))
        self.assertTrue(r['ok'],r);return r['data']
    def fail(self,op,*,sink=None,cancel=None,**kw):
        r=json.loads(mobile.dispatch(self.raw(op,**kw),sink,cancel))
        self.assertFalse(r['ok'],r);return r
    def live(self,**kw):return {'online':True,'key':KEY,'model':'deepseek-flash',**kw}
    def world(self):
        p=self.q('preview',source='仅合成测试社区',config={'family':'都市日常','seed':42})
        wid=self.q('create',token=p['token'],mode='ultra')['id']
        return wid,self.q('read',id=wid)
    def records(self,wid):
        with closing(LiteWorld(self.root/(wid+'.sqlite'),offline=True)) as w:
            self.assertTrue(conservation(w.kernel.verify()['civilization'])['ok'])
            return w.kernel.records()
    def say(self,r):return '对'+r['people'][0]['name']+'说：今天先把自己的事情做好。'
    def child(self,code,raw):
        env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1','TW_TEST_URL':self.srv.url}
        env['PYTHONPATH']=os.pathsep.join([str(Path(mobile.__file__).parent),str(Path(lite.__file__).parent),str(BASE.parent)])
        return subprocess.run([sys.executable,'-c',code],input=raw,text=True,capture_output=True,env=env,timeout=12)
    def restart_read(self,wid):
        p=self.child('import mobile,sys;print(mobile.dispatch(sys.stdin.read()))',self.raw('read',id=wid))
        self.assertEqual(p.returncode,0,p.stderr)
        r=json.loads(p.stdout);self.assertTrue(r['ok'],r);return r['data']
    def ensure_no_replay(self,wid,oldrev,expected):
        old=self.records(wid);n=len(self.srv.received);bills=self.q('usage')['calls']
        with patch.object(lite,'open_model',side_effect=AssertionError('stale retry/read must not contact provider')):
            self.fail('act',**self.live(id=wid,revision=oldrev,intent='等待'))
            reopened=self.restart_read(wid)
            self.assertEqual(reopened['revision'],expected)
            self.assertEqual(self.q('read',id=wid)['revision'],expected)
        self.assertEqual(self.records(wid),old)
        self.assertEqual((len(self.srv.received),self.q('usage')['calls']),(n,bills))

    def test_post_commit_stop_before_presentation_never_replays(self):
        wid,r=self.world();rev=r['revision'];stop=threading.Event();seen=[]
        def sink(raw):
            e=json.loads(raw);seen.append(e)
            if e.get('stage')=='committed':stop.set()
        with patch.object(lite,'PROVIDER_URL',self.srv.url):
            result=self.q('act',sink=sink,cancel=stop.is_set,**self.live(id=wid,revision=rev,intent=self.say(r),display_words='合成用户提交'))
        self.assertEqual(result['revision'],rev+1)
        self.assertEqual(result['outcome'],'行动已结算')
        self.assertEqual(result['submission'],'合成用户提交')
        self.assertTrue(any(x.get('stage')=='committed' for x in seen))
        self.assertEqual(result['episode']['literary_reason'],'provider_cancelled')
        self.assertEqual(len(self.srv.received),1)
        self.assertFalse(self.srv.received[0][0]['stream'])
        self.assertEqual(self.q('usage')['calls'],1)
        self.ensure_no_replay(wid,rev,rev+1)

    def test_post_commit_actual_sse_cancel_and_interrupted_provider(self):
        for mode in ('cancel_sse','cut_sse'):
            with self.subTest(mode=mode):
                wid,r=self.world();rev=r['revision'];stop=threading.Event();seen=[]
                self.srv.mode=mode;self.srv.ack.clear();n=len(self.srv.received);bills=self.q('usage')['calls']
                def sink(raw):
                    e=json.loads(raw);seen.append(e)
                    if mode=='cancel_sse' and e.get('schema')=='tw.ane.stream/1' and e.get('type')=='paragraph':
                        stop.set();self.srv.ack.set()
                with patch.object(lite,'PROVIDER_URL',self.srv.url):
                    result=self.q('act',sink=sink,cancel=stop.is_set,**self.live(id=wid,revision=rev,intent=self.say(r)))
                self.assertEqual(result['revision'],rev+1)
                self.assertEqual(result['outcome'],'行动已结算')
                self.assertTrue(any(x.get('stage')=='committed' for x in seen))
                self.assertTrue(any(x.get('schema')=='tw.ane.stream/1' and x.get('type')=='paragraph' for x in seen))
                self.assertIn(result['episode']['stream_status'],('cancelled','interrupted'))
                self.assertNotIn('UNSAFE_UNFINISHED_TAIL',result['text'])
                self.assertEqual(len(self.srv.received)-n,2)
                self.assertEqual(self.q('usage')['calls']-bills,2)
                self.ensure_no_replay(wid,rev,rev+1)

    def test_real_process_death_mid_presentation_then_original_save(self):
        wid,r=self.world();rev=r['revision'];self.srv.mode='crash_sse';self.srv.ack.clear()
        code="""import json,os,sys,lite,mobile
lite.PROVIDER_URL=os.environ['TW_TEST_URL']
def sink(raw):
 e=json.loads(raw)
 if e.get('schema')=='tw.ane.stream/1' and e.get('type')=='paragraph':os._exit(77)
print(mobile.dispatch(sys.stdin.read(),sink,lambda:False))"""
        p=self.child(code,self.raw('act',**self.live(id=wid,revision=rev,intent=self.say(r),display_words='进程终止前提交')))
        self.srv.ack.set()
        self.assertEqual(p.returncode,77,(p.stdout,p.stderr))
        self.assertEqual(len(self.records(wid)),rev+1)
        reopened=self.restart_read(wid)
        self.assertEqual(reopened['id'],wid)
        self.assertEqual(reopened['revision'],rev+1)
        self.assertEqual(reopened['submission'],'进程终止前提交')
        self.assertTrue(reopened['text'])
        # An already-started presentation is not billed a second time on read.
        self.assertEqual(reopened['episode']['literary_reason'],'interrupted_no_retry')
        self.assertEqual(len(self.srv.received),2)
        self.ensure_no_replay(wid,rev,rev+1)

    def test_decision_failure_has_no_commit(self):
        wid,r=self.world();rev=r['revision'];orig=self.records(wid);seen=[]
        self.srv.mode='bad_decision'
        with patch.object(lite,'PROVIDER_URL',self.srv.url):
            self.fail('act',sink=lambda e:seen.append(json.loads(e)),cancel=lambda:False,
                      **self.live(id=wid,revision=rev,intent=self.say(r)))
        self.assertFalse(any(x.get('stage')=='committed' for x in seen))
        self.assertEqual(self.records(wid),orig)
        self.assertEqual(self.restart_read(wid)['revision'],rev)

    def test_failed_rewrite_preserves_confirmed_edits_and_no_rebill(self):
        wid,r=self.world()
        for kind,text in [('title','已确认标题'),('direction','已经确认叙事方向'),('setting','已确认后续设定补充')]:
            p=self.q('advisor_preview',id=wid,proposal={'kind':kind,'text':text})
            self.q('advisor_confirm',id=wid,token=p['token'],revision=p['revision'])
        # Actual accepted action, then a successful audited rewrite overlay.
        r=self.q('act',id=wid,revision=r['revision'],intent=self.say(r));rev=r['revision']
        first=self.q('advisor_preview',id=wid,proposal={'kind':'rewrite','text':'忠实改写现有正文'})
        with patch.object(lite,'PROVIDER_URL',self.srv.url):
            good=self.q('advisor_confirm',sink=lambda e:None,cancel=lambda:False,
                        **self.live(id=wid,token=first['token'],revision=rev))
        self.assertTrue(good['result']['rewrite']['text']);confirmed=good['view']['text'];orig=self.records(wid)
        bad=self.q('advisor_preview',id=wid,proposal={'kind':'rewrite','text':'再改写但保留事实'})
        self.srv.mode='bad_rewrite'
        with patch.object(lite,'PROVIDER_URL',self.srv.url):
            failed=self.fail('advisor_confirm',sink=lambda e:None,cancel=lambda:False,
                             **self.live(id=wid,token=bad['token'],revision=rev))
        self.assertIn('原文',failed.get('message',''))
        current=self.restart_read(wid)
        self.assertEqual(current['text'],confirmed)
        self.assertEqual(current['title'],'已确认标题')
        self.assertEqual(current['revision'],rev)
        status=self.q('advisor_status',id=wid)
        self.assertEqual(status['author_context'],{'direction':['已经确认叙事方向'],'setting':['已确认后续设定补充']})
        self.assertTrue(any(x['id']==good['id'] and x['status']=='confirmed' for x in status['edits']))
        self.assertEqual(self.records(wid),orig)
        self.assertNotIn('UNSOURCED_FAKE_EVENT',current['text'])
        bills=self.q('usage')['calls'];n=len(self.srv.received)
        with patch.object(lite,'open_model',side_effect=AssertionError('failed rewrite retry must not send')):
            self.fail('advisor_confirm',**self.live(id=wid,token=bad['token'],revision=rev))
        self.assertEqual((self.q('usage')['calls'],len(self.srv.received)),(bills,n))

    def test_cancelled_rewrite_explains_stop_and_preserves_confirmed_edits(self):
        wid,r=self.world();rev=r['revision']
        p=self.q('advisor_preview',id=wid,proposal={'kind':'direction','text':'旧确认方向保留'})
        self.q('advisor_confirm',id=wid,token=p['token'],revision=rev)
        original=self.q('read',id=wid)['text']
        p=self.q('advisor_preview',id=wid,proposal={'kind':'rewrite','text':'取消前未执行的改写'})
        result=self.fail('advisor_confirm',sink=lambda e:None,cancel=lambda:True,
                         **self.live(id=wid,token=p['token'],revision=rev))
        self.assertEqual(self.q('read',id=wid)['text'],original)
        self.assertEqual(self.q('advisor_status',id=wid)['author_context']['direction'],['旧确认方向保留'])
        self.assertTrue(any(word in result.get('message','') for word in ('停止','取消')),result)
        self.assertEqual(self.q('usage')['calls'],0)


    def test_inflight_rewrite_stop_and_network_failure_have_specific_reason(self):
        for mode,words in [('cancel_sse',('停止','取消')),('cut_sse',('中断','不完整','未完整'))]:
            with self.subTest(mode=mode):
                wid,r=self.world()
                note=self.q('advisor_preview',id=wid,proposal={'kind':'direction','text':'确认的旧作者方向'})
                self.q('advisor_confirm',id=wid,token=note['token'],revision=note['revision'])
                r=self.q('act',id=wid,revision=r['revision'],intent=self.say(r))
                rev=r['revision'];orig=r['text'];records=self.records(wid)
                p=self.q('advisor_preview',id=wid,proposal={'kind':'rewrite','text':'重写现有正文，不改事实'})
                self.srv.mode=mode;self.srv.ack.clear();stop=threading.Event();seen=[]
                def sink(raw):
                    e=json.loads(raw);seen.append(e)
                    if mode=='cancel_sse' and e.get('schema')=='tw.ane.stream/1' and e.get('type')=='paragraph':
                        stop.set();self.srv.ack.set()
                with patch.object(lite,'PROVIDER_URL',self.srv.url):
                    failure=self.fail('advisor_confirm',sink=sink,cancel=stop.is_set,
                                      **self.live(id=wid,token=p['token'],revision=rev))
                self.assertTrue(any(e.get('type')=='paragraph' for e in seen))
                self.assertTrue(any(word in failure.get('message','') for word in words),failure)
                self.assertIn('原文',failure['message'])
                self.assertEqual(self.q('read',id=wid)['text'],orig)
                self.assertEqual(self.records(wid),records)
                status=self.q('advisor_status',id=wid)
                self.assertEqual(status['author_context']['direction'],['确认的旧作者方向'])
                failed=next(e for e in status['edits'] if e['id']==p['token'])
                self.assertEqual(failed['status'],'failed')
                self.assertTrue(any(word in failed['result']['message'] for word in words),failed)


    def test_pre_cancelled_advisor_action_never_settles(self):
        wid,r=self.world();rev=r['revision']
        with closing(LiteWorld(self.root/(wid+'.sqlite'),offline=True)) as w:
            c=next(x for x in action_catalogue(w.view('a')) if x['action'].get('resource')=='water'
                   and x['action']['kind']=='civ_harvest')
            # Seed a genuine legacy preview, since V2's mobile author route must
            # reject actor proposals before they can even become pending.
            import world_editor
            proposal={'kind':'act','candidate_id':c['id'],'args':{'amount':1}}
            p=world_editor.preview(self.root,wid,w,proposal)
        self.fail('advisor_preview',id=wid,proposal=proposal)
        self.fail('advisor_confirm',id=wid,token=p['token'],revision=rev)
        orig=self.records(wid)
        result=json.loads(mobile.dispatch(self.raw('advisor_confirm',id=wid,token=p['token'],revision=rev),
                                         lambda e:None,lambda:True))
        self.assertEqual(self.records(wid),orig,result)
        self.assertFalse(result['ok'],result)
        self.assertEqual(self.q('usage')['calls'],0)

if __name__=='__main__':unittest.main(verbosity=2)
