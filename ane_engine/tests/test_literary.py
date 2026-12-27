"""Contract tests with real M9 causal receipts and controlled protocol fixtures, not DeepSeek."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'lite_engine'))
from lite import LiteWorld,genesis
from ane_engine import Studio,Settings
from ane_engine.literary import render_literary
from engine import civilization
from engine.acwk import Kernel

class LiteraryTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name);self.s=Studio(self.root/'read.db');self.addCleanup(self.s.close)
        self.w=LiteWorld(self.root/'world.db',offline=True);self.addCleanup(self.w.close);self.w.initialize(genesis.build('城市',genre='urban'),True)
        self.k=self.w.kernel
        self.k.schedule(0,'a','可以开始');self.k.schedule(0,'b','B_PRIVATE_ONLY_987')
        self.k.step(lambda p:{'action':({'kind':'say','targets':['a'],'text':'不必等我，我先去店里。'} if p['actor']=='b' else {'kind':'civ_harvest','resource':'water','amount':1} if p['actor']=='a' else {'kind':'wait'}),'beliefs':[]})
        self.style=Settings(perspective='第二人称',psychology='关闭')
    def render(self,provider=None,**kwargs):
        return render_literary(self.s,self.k,'world','player','a',settings=self.style,provider=provider,**kwargs)
    def valid(self,inst,payload,limit):
        self.assertNotIn('B_PRIVATE_ONLY_987',json.dumps(payload))
        facts=payload['facts']
        def expr(f):return {'observation':'你得到一条未经证实的消息：','civ_harvest':'你取到水一份','say':'「不必等我，我先去店里。」对方道。'}[f['kind']]+('「'+f['syntax']['quote']+'」' if f['kind']=='observation' else '')
        text='；'.join(expr(f) for f in facts)
        return {'paragraphs':[{'refs':[f['ref'] for f in facts],'text':text}]}, {'total_tokens':120}
    def test_natural_text_verified_and_saved(self):
        before=self.k.records();r=self.render(self.valid)
        self.assertEqual(r['literary_status'],'verified',r)
        self.assertEqual(r['provider_calls'],1)
        self.assertIn('你取到水一份',r['text']);self.assertIn('对方道',r['text']);self.assertNotEqual(r['factual_text'],r['text'])
        self.assertEqual(self.k.records(),before);self.assertTrue(civilization.conservation(self.k.verify()['civilization'])['ok'])
        self.assertEqual(r['provider_usage'],{'total_tokens':120})
        self.assertFalse(r['canonical'])
        saved=json.loads(self.s.db.execute('SELECT result FROM ane_passage WHERE id=?',(r['passage_id'],)).fetchone()[0]);self.assertEqual(saved['text'],r['text'])
        self.s.feedback('player',r['passage_id'],'喜欢这段文风')
    def test_reject_fabrication_quote_and_ref(self):
        def altered(original,change):
            def call(inst,p,lim):
                res,usage=original(inst,p,lim);return change(res),usage
            return call
        def append(res,extra):res['paragraphs'][0]['text']+=extra;return res
        for bad in ('你立刻爱上了她。','你收到了隐藏物品。','天空下起了暴雨。','对方说：「我要加入。」','B_PRIVATE_ONLY_987','你掏出五百灵石。'):
            r=self.render(altered(self.valid,lambda x:append(x,bad)))
            self.assertEqual(r['literary_status'],'fallback')
            self.assertEqual(r['text'],r['factual_text']);self.assertNotIn(bad,r['text'])
        for wrong,replacement in [('水一份','水两份'),('去店里','去医院'),('未经证实','已经证实')]:
            def swap(x):x['paragraphs'][0]['text']=x['paragraphs'][0]['text'].replace(wrong,replacement);return x
            self.assertEqual(self.render(altered(self.valid,swap))['literary_status'],'fallback')
        def unknown(x):x['paragraphs'][0]['refs'].append('B99.1.1');return x
        def omitted(x):x['paragraphs'][0]['refs'].pop();return x
        for fn in (unknown,omitted):self.assertEqual(self.render(altered(self.valid,fn))['literary_status'],'fallback')
    def test_fallback_meter_and_no_extra_request(self):
        calls=[]
        def denied(i,p,l):calls.append(l);raise RuntimeError('KEY-DO-NOT-LOG')
        r=self.render(denied,max_output_tokens=128)
        self.assertEqual(r['provider_calls'],1);self.assertEqual(calls,[128]);self.assertNotIn('KEY-DO-NOT-LOG',str(r));self.assertEqual(r['literary_reason'],'provider_or_protocol_failure')
        self.assertEqual(self.render()['provider_calls'],0)
        r=self.render(denied,max_input_chars=512)
        self.assertEqual(r['literary_reason'],'input_budget');self.assertEqual(r['provider_calls'],0);self.assertEqual(calls,[128])
    def test_viewer_permission_does_not_widen(self):
        with self.assertRaises(PermissionError):render_literary(self.s,self.k,'w','p','a',settings=Settings(perspective='上帝视角'),provider=self.valid)
        r=render_literary(self.s,self.k,'w','p','a',observer=True,settings=Settings(perspective='上帝视角'),provider=self.valid)
        self.assertEqual(r['literary_reason'],'observer_style_not_supported');self.assertEqual(r['provider_calls'],0)
    def test_private_favorite_never_prompts(self):
        r=self.render(self.valid);self.s.feedback('player',r['passage_id'],'手动改写',revision='SECRET_PERSONAL_STYLE_TEXT',approve_example=True)
        def checked(i,p,l):
            self.assertNotIn('SECRET_PERSONAL_STYLE_TEXT',str(p));return self.valid(i,p,l)
        self.assertEqual(self.render(checked)['literary_status'],'verified')
    def test_subject_omission_only_inside_same_person_group(self):
        # Canonical fact order, but quotation is speaker b's, not player's.
        def wrong(inst,p,lim):
            r,u=self.valid(inst,p,lim);r['paragraphs'][0]['text']=r['paragraphs'][0]['text'].replace('对方道','你道');return r,u
        self.assertEqual(self.render(wrong)['literary_status'],'fallback')

    def test_untrue_time_prefix_rejected(self):
        def wrong(i,p,l):
            out,u=self.valid(i,p,l)
            out['paragraphs'][0]['text']='晚上九点，'+out['paragraphs'][0]['text']
            return out,u
        self.assertEqual(self.render(wrong)['literary_reason'],'unsupported_claim_or_expression')
    def test_time_transition_cannot_invent_sequence_in_same_batch(self):
        def wrong(i,p,l):
            out,u=self.valid(i,p,l)
            out['paragraphs'][0]['text']=out['paragraphs'][0]['text'].replace('；你取到','；后来，你取到')
            return out,u
        self.assertEqual(self.render(wrong)['literary_reason'],'unsupported_claim_or_expression')
