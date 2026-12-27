"""V033 proposal path: synthetic inputs, real kernel, isolated provider doubles."""
import copy
import hashlib
import json
import os
import sys
import tempfile
import unittest
import uuid
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
BASE=Path(__file__).resolve().parents[1]
sys.path[:0]=[os.environ['TW_TEST_PACKAGE_ROOT']] if 'TW_TEST_PACKAGE_ROOT' in os.environ else [str(BASE/'assets'),str(BASE.parent),str(BASE.parent/'lite_engine')]
import mobile, lite, domain_ledger
from advisor_rule import propose
from performance import FastWorld
from rule_config import inspect_sources, preview_rule, verify_candidate
from portable_engine import initialize_portable,parse_portable

RAW=BASE.parent/'portable_engine/examples/synthetic_domain_config_world.json'
EXCHANGE='设置商城规则「手册兑换」：每次消耗2贡献点，获得1份示例手册，从本人库存转入2份示例手册作为储备。'
SEGMENTS=['设置商城规则「手册兑换」','每次消耗2贡献点','获得1份示例手册','从本人库存转入2份示例手册作为储备']
COMPLEX=''.join(SEGMENTS)
DRAW='设置抽奖规则「有限奖池」；每次消耗1贡献点；奖项「晶石」权重2奖励1示例晶石；奖项「矿石」权重1奖励1示例矿石；从本人库存转入2示例晶石作为储备；从本人库存转入1示例矿石作为储备。'
GIFT='设置赠礼上限；待回应上限4份；单次上限10件'
USAGE={'prompt_tokens':12,'completion_tokens':7,'prompt_cache_hit_tokens':0,'prompt_cache_miss_tokens':12,'total_tokens':19}

def synthetic():
    r=json.loads(RAW.read_text());r.pop('domain_config')
    r['inventory']['items'][0]['quantity']=3
    r['inventory']['items'][1]['quantity']=2
    r['inventory']['items'][2]['quantity']=1
    r['system']['constraints']+=['每次消耗2贡献点，获得1份示例手册。','高级物品存在，权重不明。']
    # Deliberate private field sentinel, never sent to proposal provider.
    r['characters'][0]['secret_synthetic']='DO_NOT_TRANSMIT_PRIVATE_SENTINEL'
    return r

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.addCleanup(mobile.WORLD_POOL.close)
    def world(self,raw=None):
        w=lite.LiteWorld(':memory:',offline=True);self.addCleanup(w.close)
        initialize_portable(w,parse_portable(synthetic() if raw is None else raw),confirmed=True)
        return w
    def q(self,op,**kw):return mobile.handle({'root':str(self.root),'op':op,**kw})
    def rev(self,w):return len(w.kernel.records())
    def local(self,w,text,**kwargs):
        return propose(w.kernel,'a',self.rev(w),text,**kwargs)
    def assert_ready(self,r):
        self.assertTrue(r['ready_for_confirmation'],r)
        self.assertTrue(r['can_commit'],r)
        self.assertFalse(r['committed']);self.assertFalse(r['action_executed'])
    def assert_block(self,r,code=None):
        self.assertFalse(r['ready_for_confirmation'],r)
        self.assertFalse(r['can_commit'],r)
        self.assertFalse(r['committed']);self.assertFalse(r['action_executed'])
        self.assertIsNone(r['candidate']);self.assertNotIn('token',r)
        if code:self.assertIn(code,[e['code'] for e in r['errors']],r)
    def test_natural_exchange_and_actual_immutable_preview(self):
        w=self.world();k=w.kernel;records=copy.deepcopy(k.records());state=k.verify()
        r=self.local(w,EXCHANGE,allow_model=True,provider=lambda *a: self.fail('local exact phrase must not call model'))
        self.assert_ready(r);self.assertFalse(r['uses_model']);self.assertEqual(r['input_method'],'local_text')
        self.assertEqual(r['draft']['fields']['costs'],[{'asset':'balances:contribution','quantity':2}])
        self.assertEqual(r['candidate']['funding_transfers'][0]['owner_before'],3)
        self.assertEqual(r['candidate']['funding_transfers'][0]['owner_after'],1)
        self.assertEqual(r['candidate']['funding_transfers'][0]['reserve_after'],2)
        self.assertEqual(r['candidate'],verify_candidate(k,'a',self.rev(w),r['draft'],r['candidate']))
        self.assertEqual(k.records(),records);self.assertEqual(k.verify(),state)
    def test_incomplete_and_unknown_do_not_call(self):
        w=self.world();fail=lambda *a:self.fail('missing amounts, unknown assets and state are not model tasks')
        for text,code in [('设置商城规则「手册」；每次消耗2贡献点',None),
                          ('设置商城规则「手册」；每次消耗2贡献点；获得1示例手册','insufficient_reserve'),
                          ('设置商城规则「手册」；每次消耗2贡献点；获得1神造物','unknown_or_ambiguous_asset'),
                          ('设置商城规则「手册」；每次消耗2上品灵石；获得1示例手册','unknown_quantity'),
                          (EXCHANGE.replace('转入2份','转入4份'),'insufficient_owner_stock'),
                          ('设置抽奖规则「稀有奖池」；每次消耗1贡献点',None),
                          ('设置赠礼许可；待回应上限4份',None)]:
            r=self.local(w,text,allow_model=True,provider=fail);self.assert_block(r,code)
            self.assertFalse(r['model_attempted'])
        r=self.local(w,'设置商城规则「手册」；每次消耗2贡献点')
        self.assertIn('fields.rewards',[x['field'] for x in r['missing_fields']])
        r=self.local(w,'设置商城规则「手册」；每次消耗2贡献点；获得1示例手册')
        self.assertEqual(r['missing_fields'][0]['shortfall'],1)
    def test_gift_draw_and_json_for_complex(self):
        w=self.world();self.assert_ready(self.local(w,DRAW))
        gift=self.local(w,GIFT);self.assert_ready(gift)
        self.assertEqual(gift['candidate']['gift_policy'],{'max_pending':4,'max_quantity':10})
        self.assertEqual(gift['candidate']['funding_transfers'],[])
        d=self.local(w,EXCHANGE)['draft']
        self.assert_ready(self.local(w,'规则草案JSON：'+json.dumps(d,ensure_ascii=False)))
        for bad in ('{"kind":"exchange","kind":"draw"}','{"fields":{"cost":NaN}}','{"kind":}',):
            r=self.local(w,bad,allow_model=True,provider=lambda *a:self.fail('invalid JSON must not call'))
            self.assert_block(r);self.assertFalse(r['model_attempted'])
        law=copy.deepcopy(d);law['fields']['costs'][0]['quantity']=True
        self.assert_block(self.local(w,json.dumps(law)), 'invalid_quantity')
    def test_source_exact_and_conflict(self):
        w=self.world();sources=inspect_sources(w.kernel,'a',self.rev(w))['sources']
        exact=next(x for x in sources if x['determinate_fields'])
        vague=next(x for x in sources if '权重不明' in x['description'])
        q='设置商城规则「依据原文兑换」；来源规则='+exact['id']+'；沿用原文明确的费用和奖励；从本人库存转入2示例手册作为储备'
        r=self.local(w,q);self.assert_ready(r)
        self.assertEqual(r['source']['id'],exact['id'])
        self.assertEqual({e['source'] for e in r['evidence']},{'author_input','verified_original_rule'})
        self.assert_block(self.local(w,q.replace(exact['id'],vague['id'])),'ambiguous_source')
        self.assert_block(self.local(w,q+'；每次消耗9贡献点'),'conflicting_source')
        self.assert_block(self.local(w,q.replace(exact['id'],'invented')),'unknown_source')
    def test_strict_model_segment_only_explicit(self):
        w=self.world();before=w.kernel.records();calls=[]
        def provider(ins,packet,limit):
            calls.append(packet)
            self.assertEqual(packet,{'text':COMPLEX});self.assertIn('不进行语义补写',ins)
            self.assertLessEqual(limit,1200)
            self.assertNotIn('DO_NOT_TRANSMIT_PRIVATE_SENTINEL',json.dumps(packet))
            return {'segments':SEGMENTS},USAGE
        r=self.local(w,COMPLEX,provider=provider);self.assert_block(r,'unsupported_clause');self.assertFalse(calls)
        r=self.local(w,COMPLEX,allow_model=True,provider=provider);self.assert_ready(r)
        self.assertEqual(r['input_method'],'model_segmented_exact_text');self.assertEqual(len(calls),1)
        self.assertEqual(r['draft']['fields']['costs'][0]['quantity'],2)
        self.assertEqual(w.kernel.records(),before)
    def test_model_wrong_value_or_omitted_condition_no_token(self):
        w=self.world();before=w.kernel.records()
        proposals=[({'segments':[SEGMENTS[0],'每次消耗1贡献点',*SEGMENTS[2:]]},'model_changed_text'),
                   ({'segments':SEGMENTS[:-1]},'model_omitted_text'),
                   ({'segments':SEGMENTS,'confirmed':True},'invalid_model_schema'),
                   ({'draft':{'kind':'gift_policy','fields':{'max_pending':4,'max_quantity':10}}},'invalid_model_schema')]
        for value,code in proposals:
            self.assert_block(self.local(w,COMPLEX,allow_model=True,provider=lambda *a:(value,USAGE)),code)
        extra=COMPLEX+'如果能免费则不要扣费'
        self.assert_block(self.local(w,extra,allow_model=True,provider=lambda *a:({'segments':SEGMENTS},USAGE)),'model_omitted_text')
        # Even an exact partition containing the conditional cannot silently
        # simplify it to an unconditional reward.
        self.assert_block(self.local(w,extra,allow_model=True,provider=lambda *a:({'segments':SEGMENTS+['如果能免费则不要扣费']},USAGE)),'unsupported_clause')
        self.assertEqual(w.kernel.records(),before)
    def test_model_cancel_failure_and_stale(self):
        w=self.world();calls=[];cancel=[False]
        def model(*args):
            calls.append(1);cancel[0]=True;return {'segments':SEGMENTS},USAGE
        self.assert_block(self.local(w,COMPLEX,allow_model=True,provider=model,cancel=lambda:cancel[0]),'cancelled')
        self.assertEqual(len(calls),1)
        def fail(*args):
            calls.append(2);raise TimeoutError('private raw error')
        r=self.local(w,COMPLEX,allow_model=True,provider=fail)
        self.assert_block(r,'model_failed');self.assertNotIn('private raw error',str(r));self.assertEqual(calls,[1,2])
        def stale(*args):
            w.player_turn('a',{'kind':'wait'},self.rev(w));return {'segments':SEGMENTS},USAGE
        self.assert_block(self.local(w,COMPLEX,allow_model=True,provider=stale),'stale_revision')
    def test_explicit_multiple_and_conflicts(self):
        w=self.world()
        self.assert_block(self.local(w,EXCHANGE+'；每次消耗2贡献点'),'duplicate_asset')
        self.assert_block(self.local(w,EXCHANGE+'；不额外转入储备'),'conflicting_funding')
        self.assert_block(self.local(w,EXCHANGE+'；若对方拒绝则强制获得'),'unsupported_clause')
        self.assert_block(self.local(w,GIFT.replace('4份','50份')),'gift_policy_limits')
        self.assert_block(self.local(w,'设置抽奖规则「未知」；每次消耗1贡献点；奖项「甲」权重1奖励1无此物'),'unknown_or_ambiguous_asset')
    def import_data(self):
        raw=json.dumps(synthetic(),ensure_ascii=False);sha=hashlib.sha256(raw.encode()).hexdigest()
        p=self.q('portable_preview',kind='external_json',content=raw,source_digest=sha)
        self.assertTrue(p['can_confirm'],p)
        return self.q('portable_confirm',token=p['token'],source_digest=p['source_digest'],mode='multi',confirmed=True)['id']
    def records(self,i):
        with closing(FastWorld(self.root/(i+'.sqlite'),offline=True)) as w:return w.kernel.records()
    def test_real_mobile_token_no_mutation_until_confirmation(self):
        i=self.import_data();other=self.import_data();before=self.records(i);rev=len(before)
        before_view=self.q('read',id=i);pending=before_view['portable_continuation']['pending_choices'];self.assertTrue(pending)
        with patch.object(lite.DeepSeek,'__call__',side_effect=AssertionError('local proposed rule paid call')):
            r=self.q('advisor_rule_preview',id=i,revision=rev,text=EXCHANGE,online=True,allow_model=True) # no Key needed for local exact text
            self.assert_ready(r);self.assertRegex(r['token'],'^[a-f0-9]{32}$')
            self.assertEqual(self.records(i),before)
            args=dict(id=i,revision=rev,token=r['token'],candidate_sha256=r['candidate']['candidate_sha256'],request='author_confirm_'+uuid.uuid4().hex,confirmed=True)
            for bad in ({**args,'id':other},{**args,'confirmed':False},{**args,'candidate_sha256':'0'*64}):
                with self.assertRaises(ValueError):self.q('rule_config_confirm',**bad)
                self.assertEqual(self.records(i),before)
            committed=self.q('rule_config_confirm',**args)
            self.assertTrue(committed['rule_config_committed'])
            self.assertEqual(committed['domain']['inventory']['guide']['amount'],1)
            self.assertEqual(self.records(i)[:-1],before)
            self.assertEqual(self.records(i)[-1]['kind'],'domain_rule_config')
            self.assertTrue(committed['portable_continuation']['can_continue_import'])
            self.assertEqual(committed['portable_continuation']['pending_choices'],pending)
            self.assertEqual(committed['portable_continuation']['pending_threads'],before_view['portable_continuation']['pending_threads'])
            for kind,content in [('native_backup',self.q('backup_export',id=i)['content']),('external_json',self.q('portable_export',id=i)['content'])]:
                p=self.q('portable_preview',kind=kind,content=content,source_digest=hashlib.sha256(content.encode()).hexdigest())
                z=self.q('portable_confirm',token=p['token'],source_digest=p['source_digest'],mode='multi',confirmed=True)['id']
                v=self.q('read',id=z);self.assertTrue(v['portable_continuation']['can_continue_import'])
                self.assertEqual(v['portable_continuation']['pending_choices'],pending);self.assertEqual(v['chapter_source'],before_view['chapter_source'])
            self.assertEqual(self.q('usage')['calls'],0)
            again=self.q('rule_config_confirm',**args);self.assertFalse(again['rule_config_committed'])
            self.assertEqual(self.records(i)[-1]['kind'],'domain_rule_config')
            # The reward is a distinct actual execution, never done by preview or config.
            self.assertEqual(committed['domain']['balances']['contribution']['amount'],10)
    def test_real_mobile_meter_only_when_explicit(self):
        i=self.import_data();before=self.records(i);rev=len(before);calls=[]
        def substitute(self_,instruction,packet,limit):
            calls.append(packet)
            return {'segments':SEGMENTS},USAGE
        with patch.object(lite.DeepSeek,'__call__',substitute):
            initial=self.q('advisor_rule_preview',id=i,revision=rev,text=COMPLEX,online=True,key='TEST-ONLY')
            self.assert_block(initial,'unsupported_clause');self.assertFalse(calls)
            no_connection=self.q('advisor_rule_preview',id=i,revision=rev,text=COMPLEX,allow_model=True)
            self.assert_block(no_connection,'model_not_available');self.assertFalse(calls)
            r=self.q('advisor_rule_preview',id=i,revision=rev,text=COMPLEX,allow_model=True,online=True,key='TEST-ONLY',model='deepseek-flash')
            self.assert_ready(r);self.assertEqual(calls,[{'text':COMPLEX}]);self.assertEqual(self.records(i),before)
            self.assertEqual(self.q('usage')['calls'],1)  # synthetic metered receipt, NOT real money
if __name__=='__main__':unittest.main()
