"""Independent V028 multi-world continuation acceptance.

Actual M9/FastWorld settlement and player-visible ANE range rendering. All
actors and model wire replies are synthetic test fixtures, not DeepSeek;
no user key/save, no external model, no paid request. Tests deliberately
do not grant the protagonist unimplemented cultivation/romance powers.
"""
import io,json,os,sys,tempfile,threading,unittest
from pathlib import Path
from contextlib import closing
from unittest.mock import patch
BASE=Path(__file__).resolve().parents[1]
sys.path[:0]=[os.environ['TW_TEST_PACKAGE_ROOT']] if 'TW_TEST_PACKAGE_ROOT' in os.environ else [
    str(BASE/'assets'),str(BASE.parent),str(BASE.parent/'lite_engine')]
from lite import LiteWorld,DeepSeek,RuleAgent
from performance import FastWorld,revision
from genesis_system import propose,initialize,system_command
from engine import narrative,civilization
from intent import action_catalogue,materialize
from auto_advance import advance,REPEATABLE,_next_time
from ane_engine import Studio,Settings
from ane_engine.longform import render_episode,GEN,REVIEW

SCENARIOS={
 'ordinary': {'family':'东方仙侠','subgenre':'凡人修仙','seed':2817,'character':{'name':'合成修士','identity':'宗门杂役'}},
 'sect': {'family':'东方仙侠','subgenre':'宗门收徒','seed':2817,'system':True,'character':{'name':'合成掌门','identity':'宗门创立者'}},
 'urban': {'family':'都市日常','subgenre':'校园恋爱','seed':2817,'entry':'穿书',
           'book_memory':'PRIVATE_BOOK_A_ONLY：我记得原著曾提及某次误会，但未经核实。','character':{'name':'合成学生','identity':'学生'}},
}
SPEECH={
 'ordinary':'药田的事情我还有自己的安排。你先忙自己的吧。',
 'sect':'山下还有账要对，我暂时不考虑入门。',
 'urban':'这件事我自己处理，你不用替我做决定。',
}
def sse(obj):return ('data: '+json.dumps(obj,ensure_ascii=False,separators=(',',':'))+'\r\n\r\n').encode()
def chunk(text=None,finish=None):return sse({'choices':[{'index':0,'delta':{'content':text} if text is not None else {},'finish_reason':finish}]})
DONE=b'data: [DONE]\n\n'
class Split(io.BytesIO):
    def read1(self,n):return self.read(min(7,n))

class ResidentModel:
    """Synthetic independent actors with different actual goals, not player
    control or a model pretending to know the narrator's hidden information."""
    def __init__(self,scene,near,secret):
        self.scene=scene;self.near=near;self.secret=secret;self.sent=False;self.calls=[];self.private_seen=False
    def decision(self,p):
        self.calls.append(p['actor'])
        self_assert(p['actor']!='a','human player reached NPC decision provider')
        text=json.dumps(p,ensure_ascii=False)
        self_assert('PRIVATE_BOOK_A_ONLY' not in text,'player book memory leaked into NPC perception')
        if p['actor']!=self.near:self_assert(self.secret not in text,'one NPC private observation entered another NPC packet')
        elif self.secret in text:self.private_seen=True
        if not self.sent and p['actor']==self.near and 'a' in p.get('world',{}).get('nearby',[]) and self.secret in text:
            self.sent=True
            return {'action':{'kind':'say','targets':['a'],'text':SPEECH[self.scene]},'beliefs':[]}
        return RuleAgent()(p)
    def __call__(self,instruction,payload,limit):
        if 'actor' in payload:return self.decision(payload),{}
        return {'actors':{aid:self.decision(x['private_view']) for aid,x in payload.items()}},{}

def self_assert(ok,message):
    if not ok:raise AssertionError(message)

class Multiverse(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)
    def world(self,scene):
        path=self.root/(scene+'.sqlite')
        w=FastWorld(path,offline=True,mode='multi' if scene=='urban' else 'ultra')
        self.addCleanup(w.close)
        m=propose('完全虚构的多世界连续验收，作者私密设定 AUTHOR_PRIVATE_DO_NOT_SEND',SCENARIOS[scene])
        initialize(w,m,confirmed=True)
        return w
    def choices(self,w):
        return action_catalogue(w.view('a'))
    def candidate(self,w,kind,**fixed):
        return next((x for x in self.choices(w) if x['action']['kind']==kind and all(x['action'].get(k)==v for k,v in fixed.items())),None)
    def exact(self,w,c):
        args={}
        for k,s in c['slots'].items():
            typ=s['type']
            if typ=='integer':args[k]=s['min']
            elif typ=='enum':args[k]=s['values'][0]
            elif typ=='boolean':args[k]=False
            elif typ=='people':args[k]=[s['values'][0]]
            elif typ=='text':args[k]='我先按眼前情况做决定。'
            elif typ=='identifier':args[k]='synthetic_group'
            else:raise AssertionError(typ)
        # Price/repayment minima are bounded by the real visible action.
        if 'repayment' in args:args['repayment']=max(args['repayment'],args.get('amount',1))
        return materialize(w.view('a'),c,args)
    def checked(self,w,act,repeat=1,cancel=None,on_commit=None):
        before=w.kernel.records();base=len(before);pre=w.view('a');time=pre['time']
        result=advance(w,'a',act,base,repeat=repeat,max_batches=10,max_minutes=720,cancel=cancel,on_commit=on_commit)
        after=w.kernel.records()
        self.assertEqual(after[:base],before)
        self.assertEqual(result['before'],base)
        self.assertEqual(result['through'],len(after))
        self.assertEqual(result['batches'],len(after)-base)
        self.assertEqual(result['committed'],bool(after[base:]))
        self.assertTrue(all(r['kind']=='batch' for r in after[base:]))
        self.assertGreaterEqual(result['time'],time)
        self.assertLessEqual(result['minutes'],720)
        self.assertTrue(civilization.conservation(w.kernel.verify()['civilization'])['ok'])
        allowed={act['kind']}
        if act['kind']=='move':allowed.add('wait')
        elif act['kind']=='rest' or (act['kind']=='wait' and pre['cognition'].get('sleeping')):
            allowed.update(('wait','wake'))
        elif repeat>1:allowed.add('wait')  # an actual due observation may interrupt
        own=[r for e in after[base:] for r in e['results'] if r['actor']=='a']
        self.assertTrue(all(r['action']['kind'] in allowed for r in own),(act,result,own))
        for item in own:
            if item['action']['kind']==act['kind'] and item['action']['kind'] not in ('wait','wake'):
                self.assertEqual(item['action'],act)
        if act['kind'] in REPEATABLE:
            self.assertLessEqual(sum(r['action']==act and r['status']=='accepted' for r in own),repeat)
        self.assertIn(result['stop_reason'],('completed','arrived','rested','target_reached','research_bottleneck',
            'resource_limit','new_event','urgent_need','action_conflict','time_limit','batch_limit','model_limit',
            'budget','provider_failure','cancelled'))
        return result
    def scene_options(self,w):
        # Use actual mobile choice catalogue rather than hard-coded generic
        # gameplay descriptions. Generator may add metadata in later builds.
        import mobile
        return mobile.scene(w)
    def chapter(self,w,scene,after,through,secret):
        st=Studio(self.root/(scene+'-reader.db'));self.addCleanup(st.close)
        events=[];calls=[];drafts=[]
        api=DeepSeek('LOCAL_SYNTHETIC_V028_NOT_REAL',timeout=2)
        def open_model(req,timeout):
            body=json.loads(req.data);packet=json.loads(body['messages'][1]['content'])
            calls.append((body['stream'],packet))
            raw=json.dumps(packet,ensure_ascii=False)
            self.assertNotIn(secret,raw)
            self.assertNotIn('AUTHOR_PRIVATE_DO_NOT_SEND',raw)
            if 'paragraphs' in packet and 'current_ref_ids' in packet and not body['stream']:
                content=json.dumps({'checks':[{'index':i,'refs':p['refs'],'pass':True,'issues':[]} for i,p in enumerate(packet['paragraphs'])]},ensure_ascii=False)
                return Split(json.dumps({'choices':[{'finish_reason':'stop','message':{'content':content}}],'usage':{}},ensure_ascii=False).encode())
            self.assertTrue(body['stream'])
            current=[f for f in packet['facts'] if f['id'] in packet['current_ref_ids']]
            self.assertTrue(current)
            # Synthetic author uses only actual selected events, grouped into
            # natural chronological paragraphs. No invention to reach length.
            rows=[];refs=[];lines=[]
            for fact in current:
                text=fact['text']
                if 'quote' in fact:
                    if fact['kind']=='observation':
                        text='收到一条尚未证实的消息：{{Q:'+fact['id']+'}}。'
                    else:text=text+'{{Q:'+fact['id']+'}}'
                refs.append(fact['id']);lines.append(text)
                if len(refs)==3:
                    rows.append({'refs':refs,'text':' '.join(lines)});refs=[];lines=[]
            if refs:rows.append({'refs':refs,'text':' '.join(lines)})
            drafts.append(rows)
            content=json.dumps({'paragraphs':rows},ensure_ascii=False)
            wire=b''.join(chunk(content[i:i+11]) for i in range(0,len(content),11))+chunk(finish='stop')+DONE
            return Split(wire)
        records=w.kernel.records()
        settings=Settings(psychology='关闭')
        with patch('lite.open_model',side_effect=open_model):
            out=render_episode(st,w.kernel,scene,'reader','a',after=after,through=through,
                 settings=settings,provider=api,force=True,on_stream=events.append,
                 config={'review_mode':'严格','max_calls':2})
        self.assertEqual(w.kernel.records(),records)
        self.assertFalse(out.get('canonical',False))
        self.assertEqual(out['through'],through)
        self.assertEqual(out['source_hash'],narrative.digest(records[:through]))
        self.assertTrue(out['text'])
        self.assertNotIn(secret,out['text'])
        self.assertNotIn('AUTHOR_PRIVATE_DO_NOT_SEND',out['text'])
        self.assertTrue(calls)
        self.assertGreater(len(drafts[0]),0)
        # No fabricated lower-bound padding: shorter real material is allowed
        # with reason/warning. Upper target must come from the real config.
        self.assertLessEqual(out['length_chars'],max(2200,out['target_chars'][-1] if out['target_chars'] else 0)+600)
        self.assertTrue(any(e.get('type')=='final' for e in events))
        return out
    def test_three_worlds_real_multi_round_autonomy_and_grouped_chapters(self):
        labels=[]
        for scene in SCENARIOS:
            with self.subTest(scene=scene):
                w=self.world(scene)
                # Actual new private NPC stimulus, not visible author narration.
                near=next(a for a in w.view('a')['world']['nearby'] if a!='a')
                secret='NPC_PRIVATE_CANARY_'+scene
                w.kernel.schedule(w.view('a')['time'],near,secret)
                start=revision(w.kernel)
                model=ResidentModel(scene,near,secret);w.client=model;w.offline=False
                options=self.scene_options(w)
                labels.append({x['label'] for x in options['primary']})
                # The first real stimulus delivers the NPC's chosen reply.
                first=self.checked(w,{'kind':'wait'})
                self.assertEqual(first['stop_reason'],'new_event',first)
                self.assertTrue(model.sent and model.private_seen)
                self.assertTrue(any(SPEECH[scene]==x['text'] for x in w.view('a')['observations']))
                self.assertNotIn(secret,json.dumps(w.view('a'),ensure_ascii=False))
                if scene=='sect':
                    system_command(w,'a','synthetic-starter',revision(w.kernel),'claim','starter')
                    group=next(iter(w.view('a')['civilization']['groups']))
                    self.assertEqual(w.view('a')['civilization']['groups'][group]['members'],{'a':'founder'})
                    c=self.candidate(w,'civ_deposit',group=group)
                    if c:self.checked(w,self.exact(w,c))
                # A fresh explicit action is needed after stopping at the NPC
                # response; never force a decision or resume the old request.
                old=revision(w.kernel)
                with self.assertRaises(ValueError):
                    advance(w,'a',{'kind':'wait'},first['before'])
                self.assertEqual(revision(w.kernel),old)
                choices=self.choices(w)
                harvest=self.candidate(w,'civ_harvest',resource='water')
                if harvest:
                    with self.assertRaises(ValueError):advance(w,'a',self.exact(w,harvest),revision(w.kernel),repeat=2)
                    self.checked(w,self.exact(w,harvest))
                work=self.candidate(w,'civ_work')
                if work:self.checked(w,self.exact(w,work),repeat=2)
                # A move/rest naturally continues only its authorized scope.
                move=self.candidate(w,'move')
                if move:self.checked(w,self.exact(w,move))
                # Explicit resume of currently authorized physical condition.
                if w.view('a')['world'].get('busy'):self.checked(w,{'kind':'wait'})
                rest=self.candidate(w,'rest')
                if rest:self.checked(w,self.exact(w,rest))
                # Several further real player decisions, using fresh actor
                # catalogue and distinct available actions; each settles once.
                for _ in range(12):
                    batches=sum(e['kind']=='batch' for e in w.kernel.records()[start:])
                    if batches>=8:break
                    current=self.choices(w)
                    if w.view('a')['cognition']['sleeping'] or w.view('a')['world'].get('busy'):
                        selected=next(c for c in current if c['action']['kind']=='wait')
                    else:
                        preferred=['civ_consume','civ_socialize','civ_work','civ_harvest','say','wait']
                        selected=next(c for kind in preferred for c in current if c['action']['kind']==kind)
                    self.checked(w,self.exact(w,selected))
                end=revision(w.kernel);records=w.kernel.records()
                batches=[e for e in records[start:] if e['kind']=='batch']
                self.assertGreaterEqual(len(batches),8,(scene,end,start))
                npc=[r for e in batches for r in e['results'] if r['actor']!='a' and r['status']=='accepted']
                self.assertGreaterEqual(len({r['actor'] for r in npc}),2)
                self.assertTrue(any(r['action']['kind']!='wait' for r in npc))
                kinds={r['action']['kind'] for e in batches for r in e['results'] if r['actor']=='a'}
                self.assertGreaterEqual(len(kinds),3,(scene,kinds))
                out=self.chapter(w,scene,start,end,secret)
                # Reopen durable ledger, prove no hidden replay/extra advance.
                with closing(FastWorld(self.root/(scene+'.sqlite'),offline=True)) as reopen:
                    self.assertEqual(reopen.kernel.records(),records)
                print('V028 scenario',scene,'batches',len(batches),'player decision kinds',sorted(kinds),
                      'npc actions',len(npc),'chapter chars',out['length_chars'],'target',out['target_chars'],
                      'status',out['literary_status'],'reason',out.get('literary_reason'))
        self.assertGreater(len({frozenset(x) for x in labels}),1,'all worlds returned identical option labels')


    @staticmethod
    def wait_residents(inst,packet,limit):
        if 'actor' in packet:
            self_assert(packet['actor']!='a','player leaked to private route')
            return {'action':{'kind':'wait'},'beliefs':[]},{}
        self_assert('a' not in packet,'player leaked to ultra route')
        return {'actors':{aid:{'action':{'kind':'wait'},'beliefs':[]} for aid in packet}},{}
    def test_mid_macro_new_visible_stimulus_stops_before_extra_paid_work(self):
        w=self.world('urban');w.offline=False;w.client=self.wait_residents
        self.checked(w,{'kind':'wait'})  # Deliver opening book-memory first.
        work=self.candidate(w,'civ_work')
        self.assertIsNotNone(work,'urban world needs a real local job')
        action=self.exact(w,work);p=w.view('a');cash=p['civilization']['cash']
        wage=p['civilization']['jobs'][action['job']]['wage']
        # First work is at natural time t. The new visible observation is
        # due at t+1 – the continuation must deliver it without extra work.
        t=_next_time(w,'a');w.kernel.schedule(t+1,'a','现在有一条新消息，需要先了解情况。')
        before=revision(w.kernel);r=self.checked(w,action,repeat=3)
        self.assertEqual(r['stop_reason'],'new_event',r)
        self.assertEqual(r['batches'],2,r)
        self.assertEqual(r['completed_actions'],1)
        self.assertEqual([o['action']['kind'] for o in r['own_results']],['civ_work','wait'])
        self.assertEqual(w.view('a')['civilization']['cash'],cash+wage)
        self.assertTrue(any('需要先了解' in x['text'] for x in w.view('a')['observations']))
        end=revision(w.kernel);records=w.kernel.records()
        with self.assertRaises(ValueError):advance(w,'a',action,before,repeat=3)
        self.assertEqual(revision(w.kernel),end);self.assertEqual(w.kernel.records(),records)

    def test_cancelled_real_travel_resume_after_reopen_not_duplicate(self):
        w=self.world('ordinary')
        move=self.candidate(w,'move');self.assertIsNotNone(move)
        action=self.exact(w,move);base=revision(w.kernel);stop=threading.Event()
        r=self.checked(w,action,on_commit=lambda _:stop.set(),cancel=stop.is_set)
        self.assertEqual(r['stop_reason'],'cancelled');self.assertEqual(r['batches'],1)
        records=w.kernel.records();through=revision(w.kernel)
        self.assertTrue(w.view('a')['world']['busy'])
        w.close()
        with closing(FastWorld(self.root/'ordinary.sqlite',offline=True)) as reopen:
            self.assertEqual(reopen.kernel.records(),records)
            with self.assertRaises(ValueError):advance(reopen,'a',action,base)
            self.assertEqual(revision(reopen.kernel),through)
            result=self.checked(reopen,{'kind':'wait'})
            self.assertTrue(all(o['action']['kind']=='wait' for o in result['own_results']))
            if result['stop_reason']=='arrived':
                self.assertEqual(reopen.view('a')['world']['place'],action['destination'])
            self.assertEqual(reopen.kernel.records()[:through],records)

    def test_online_failure_during_authorized_continuation_keep_committed_batch(self):
        w=self.world('ordinary');w.offline=False
        near=next(x for x in w.view('a')['world']['nearby'] if x!='a')
        t=w.view('a')['time']
        w.kernel.schedule(t,near,'Synthetic NPC first natural stimulus.')
        w.kernel.schedule(t+1,near,'Synthetic NPC next natural stimulus.')
        calls=[]
        def fixture(i,p,n):
            calls.append(1)
            if len(calls)>1:raise TimeoutError('synthetic provider interruption')
            return self.wait_residents(i,p,n)
        w.client=fixture
        move=self.candidate(w,'move');self.assertIsNotNone(move)
        action=self.exact(w,move);before=revision(w.kernel)
        result=self.checked(w,action)
        self.assertEqual(result['stop_reason'],'provider_failure',result)
        self.assertEqual(result['batches'],1,result)
        self.assertEqual(len(calls),2)
        self.assertTrue(w.view('a')['world']['busy'])
        self.assertEqual(revision(w.kernel),before+1)
        records=w.kernel.records()
        with self.assertRaises(ValueError):advance(w,'a',action,before)
        self.assertEqual(w.kernel.records(),records)

    def test_cancel_after_real_batch_never_repeat_or_invent(self):
        w=self.world('ordinary');base=revision(w.kernel)
        stop=threading.Event()
        report=self.checked(w,{'kind':'wait'},cancel=stop.is_set,on_commit=lambda _:stop.set())
        self.assertEqual(report['stop_reason'],'cancelled')
        self.assertEqual(report['batches'],1)
        records=w.kernel.records()
        with self.assertRaises(ValueError):advance(w,'a',{'kind':'wait'},base)
        self.assertEqual(w.kernel.records(),records)

if __name__=='__main__':unittest.main(verbosity=2)
