import copy
import json
import tempfile
import unittest
from pathlib import Path
from intent import IntentParser, ProposalError, action_catalogue, validate_selected
from lite import LiteWorld, genesis, RuleAgent

def find(data,kind,predicate=lambda c:True):
    return next(c for c in data['candidates'] if c['action']['kind']==kind and predicate(c))
def response(c,args):
    return {'id':c['id'],'args':args}

class Tests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.w=LiteWorld(Path(self.temp.name)/'test.db',offline=True)
        self.w.initialize(genesis.build('都市日常',genre='urban'),True)
        self.p=self.w.view('a');self.rev=len(self.w.kernel.records())
    def tearDown(self):self.w.close();self.temp.cleanup()
    def parser(self,fn):
        def fixture(prompt,payload,max_tokens):
            return fn(payload),{'prompt_tokens':10,'completion_tokens':20,'total_tokens':30,'not_usage':'secret'}
        return IntentParser(fixture)
    def propose(self,fn,text='现在行动'):
        return self.parser(fn).propose(self.p,text,self.rev)
    def commit(self,proposal,index=0):
        a=validate_selected(self.w.view('a'),proposal,index,len(self.w.kernel.records()))
        return self.w.player_turn('a',a,self.rev)
    def test_real_speech(self):
        def mock(d):
            self.assertNotIn('secret',d['private_view'])
            return {'status':'proposal','options':[response(find(d,'say'),{'targets':['b'],'text':'你好，今天还需要帮忙吗？'})]}
        prop=self.propose(mock,'对许宁说：“你好，今天还需要帮忙吗？”')
        self.assertEqual(len(self.w.kernel.records()),self.rev)
        self.assertEqual(prop['usage'],{'prompt_tokens':10,'completion_tokens':20,'total_tokens':30})
        result=self.commit(prop)
        self.assertEqual(result['own_results'][0]['action']['text'],'你好，今天还需要帮忙吗？')
        self.assertIn('你好，今天还需要帮忙吗？',str(self.w.view('b')['observations']))
        self.assertNotIn('你好，今天还需要帮忙吗？',str(self.w.view('c')['observations']))
    def test_plan_only_first_step(self):
        def fixture(d):
            return {'status':'proposal','options':[response(find(d,'move',lambda c:c['action']['destination']=='campus'),{})]}
        prop=self.propose(fixture,'先去校园，然后找顾晓聊天，再工作赚钱')
        result=self.commit(prop)
        self.assertEqual(len(result['own_results']),1)
        self.assertEqual(result['own_results'][0]['action'],{'kind':'move','destination':'campus'})
        self.assertEqual(self.w.kernel.state()['world']['busy']['a']['destination'],'campus')
    def test_independent_alternatives(self):
        def f(d):
            return {'status':'proposal','options':[response(find(d,'rest'),{}),response(find(d,'civ_work'),{})]}
        prop=self.propose(f,'休息或打工')
        self.assertEqual(len(prop['options']),2)
        result=self.commit(prop,1)
        self.assertEqual(len(result['own_results']),1)
        self.assertEqual(result['own_results'][0]['action']['kind'],'civ_work')
        self.assertFalse(self.w.kernel.state()['cognition']['a']['sleeping'])
        with self.assertRaises(ProposalError):validate_selected(self.w.view('a'),prop,0,len(self.w.kernel.records()))
    def test_hidden_state_not_sent(self):
        self.w.kernel.schedule(0,'c','HIDDEN_C_ONLY')
        self.w.step()
        self.p=self.w.view('a');self.rev=len(self.w.kernel.records())
        def f(d):
            self.assertNotIn('HIDDEN_C_ONLY',json.dumps(d))
            self.assertNotIn('c',find(d,'say')['slots']['targets']['values'])
            return {'status':'proposal','options':[response(find(d,'say'),{'targets':['c'],'text':'听说你有秘密'})]}
        with self.assertRaises(ProposalError):self.propose(f)
    def test_hidden_topic(self):
        w=LiteWorld(Path(self.temp.name)/'cult.db',offline=True)
        try:
            w.initialize(genesis.build('修仙',genre='cultivation'),True)
            self.assertFalse(any(c['action']['kind']=='civ_teach' for c in action_catalogue(w.view('a'))))
            self.assertTrue(any(c['action']['kind']=='civ_teach' for c in action_catalogue(w.view('b'))))
        finally:w.close()
    def test_unfunded_and_infinite_resource(self):
        def f(d):
            return {'status':'proposal','options':[response(find(d,'civ_harvest'),{'amount':100})]}
        with self.assertRaises(ProposalError):self.propose(f,'凭空给我一百单位食物')
        self.assertEqual(len(self.w.kernel.records()),self.rev)
    def test_forbid_queue_or_god_fields(self):
        for bad in ({'status':'proposal','options':[],'new_state':{}},
                    {'status':'proposal','options':[{'id':'world-advance-1000','args':{}}]},
                    {'status':'proposal','options':[{'id':'invent','args':{},'after':'next day'}]}):
            with self.assertRaises(ProposalError):self.propose(lambda d,b=bad:b)
    def test_wrong_actor_revision_or_tamper(self):
        prop=self.propose(lambda d:{'status':'proposal','options':[response(find(d,'rest'),{})]})
        for p,idx,rev in ((self.w.view('b'),0,self.rev),(self.p,0,self.rev+1),(self.p,[0,1],self.rev)):
            with self.assertRaises(ProposalError):validate_selected(p,prop,idx,rev)
        changed=copy.deepcopy(prop);changed['options'][0]['action']={'kind':'move','destination':'campus'}
        with self.assertRaises(ProposalError):validate_selected(self.p,changed,0,self.rev)
    def test_clarification_no_mutation(self):
        prop=self.propose(lambda d:{'status':'clarify','options':[]},'帮我搞定一切')
        self.assertEqual(prop['status'],'clarify');self.assertEqual(len(self.w.kernel.records()),self.rev)
        with self.assertRaises(ProposalError):self.commit(prop)
    def test_calls_meter_on_failure(self):
        parser=self.parser(lambda d:{'made_up':1})
        with self.assertRaises(ProposalError):parser.propose(self.p,'休息',self.rev)
        self.assertEqual(parser.last_calls,1);self.assertEqual(parser.last_usage['total_tokens'],30)
        parser=IntentParser(None)
        with self.assertRaises(ProposalError):parser.propose(self.p,'休息',self.rev)
        self.assertEqual(parser.last_calls,0)
    def test_ultra_budget_separate_model_calls(self):
        # No real provider invocation: shared protocol fixture distinguishes parser
        # and world batch. Parser call does not advance world. Confirmation then
        # triggers exactly one NPC coordinator call, separately metered.
        calls=[]
        def mock(system,payload,limit):
            calls.append(payload)
            if 'candidates' in payload:
                return {'status':'proposal','options':[response(find(payload,'wait'),{})]}, {'total_tokens':3}
            return {'actors':{k:RuleAgent()(v['private_view']) for k,v in payload.items()}}, {'total_tokens':5}
        parser=IntentParser(mock);proposal=parser.propose(self.p,'等一会',self.rev)
        self.assertEqual(len(calls),1)
        self.w.offline=False;self.w.client=mock
        self.commit(proposal)
        self.assertEqual(len(calls),2);self.assertEqual(len(self.w.calls),1)
        self.assertEqual(proposal['usage']['total_tokens']+self.w.calls[0]['usage']['total_tokens'],8)
if __name__=='__main__':unittest.main()
