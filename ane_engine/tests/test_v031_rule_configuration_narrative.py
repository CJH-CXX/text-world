"""Real append-only configuration and separate execution, synthetic examples.

By default uses integrated V031 rule_config. During independent development,
run ONLY this module in a separate process, optionally specifying the
compatible independent configuration source tree in TEXTWORLD_CONFIG_TREE.
"""
import importlib.util,json,os,sys,tempfile,unittest
from pathlib import Path
# Import this version of ANE before an optional sibling backend fixture path.
from ane_engine import Studio,Settings
from ane_engine.longform import render_episode

class ConfigurationNarrativeTests(unittest.TestCase):
 def setUp(self):
  other=os.environ.get('TEXTWORLD_CONFIG_TREE')
  if other:
   p=Path(other).resolve()
   if not (p/'rule_config'/'commit.py').is_file() or not (p/'lite_engine').is_dir():raise RuntimeError('configuration test backend unavailable')
   # Separate invocation only; the current ANE imports above remain bound.
   sys.path[:0]=[str(p),str(p/'lite_engine'),str(p/'mobile_integration/assets')]
  if importlib.util.find_spec('rule_config') is None:self.skipTest('V031 configuration backend not yet merged; use dedicated configuration integration invocation')
  from rule_config.tests.test_rule_config import author_v1,exchange
  from rule_config import preview_rule,commit_rule
  from performance import FastWorld
  from portable_engine import parse_portable,initialize_portable
  from domain_ledger import apply
  d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup);self.path=Path(d.name)
  self.w=FastWorld(self.path/'config-world.sqlite',offline=True);self.addCleanup(self.w.close)
  initialize_portable(self.w,parse_portable(author_v1()),confirmed=True)
  self.k=self.w.kernel;self.base=len(self.k.records());self.s=Studio(self.path/'reader.sqlite');self.addCleanup(self.s.close)
  self.st=Settings(perspective='第三人称限知',psychology='关闭');self.apply=apply
  draft=exchange(author_note='SECRET_CONFIG_DRAFT_AUTHOR_NOTE',title='CONFIG_TITLE_NOT_NARRATIVE_FACT')
  p=preview_rule(self.k,'a',self.base,draft);self.assertTrue(p['ready_for_confirmation'],p)
  self.c=p['candidate'];self.receipt=commit_rule(self.k,'a','config-for-ane',self.base,draft,self.c,confirmed=True);self.rev=len(self.k.records())
 def forbidden(self,*a,**k):self.fail('Administrative rule configuration must not invoke the literary model')
 def test_configuration_only_is_zero_provider_and_not_a_reward(self):
  prior=self.k.records();d=self.k.verify()['domain']
  self.assertEqual(d['inventory']['guide']['amount'],1);self.assertEqual(d['reserves']['inventory:guide']['amount'],2)
  self.assertEqual(d['balances']['contribution']['amount'],10);self.assertEqual(d['receipts'],[])
  r=render_episode(self.s,self.k,'cfgworld','reader','a',after=self.base,through=self.rev,provider=self.forbidden,force=True,settings=self.st)
  self.assertEqual(r['provider_calls'],0);self.assertEqual(r['literary_reason'],'administrative_config_only',r)
  self.assertEqual(r['renderer'],'verified_configuration_notice');self.assertIn('规则尚未触发',r['text']);self.assertIn('未发放奖励',r['text'])
  self.assertNotIn('SECRET_CONFIG_DRAFT_AUTHOR_NOTE',str(r));self.assertNotIn('CONFIG_TITLE_NOT_NARRATIVE_FACT',str(r))
  self.assertEqual(len(r['settlement_notices']),1);n=r['settlement_notices'][0]
  self.assertEqual(n['status'],'configured');self.assertFalse(n['reward']);self.assertEqual(n['ref'],f'E{self.rev}.1')
  other=next(x for x in self.k.verify()['actors'] if x!='a')
  for mode,actor in [('actor',other),('god',None)]:self.assertFalse(self.k.collect(mode,actor,after=self.base,through=self.rev)['facts'])
  out=self.s.render(self.k,'cfgworld','reader',other,after=self.base,through=self.rev,settings=self.st)
  self.assertNotIn('领域规则',out['text']);self.assertEqual(self.k.records(),prior)
  again=render_episode(self.s,self.k,'cfgworld','reader','a',after=self.base,through=self.rev,provider=self.forbidden,settings=self.st)
  self.assertEqual(again['settlement_notices'],r['settlement_notices'])
 def test_mixed_config_and_actual_rule_execution_never_conflate(self):
  self.apply(self.k,'a','actual-confirmed-exchange',self.rev,self.c['rule']['id']);end=len(self.k.records())
  d=self.k.verify()['domain'];self.assertEqual(d['balances']['contribution']['amount'],8);self.assertEqual(d['inventory']['guide']['amount'],2)
  prior=self.k.records();seen=[];events=[]
  class Provider:
   def presentation_stream(_,i,p,l,on_delta=None,cancel=None):
    seen.append(p)
    config=next(f for f in p['facts'] if (f.get('settlement') or {}).get('status')=='configured')
    paid=next(f for f in p['facts'] if f['kind']=='domain_receipt' and f['phase']=='current')
    self.assertNotIn('SECRET_CONFIG_DRAFT_AUTHOR_NOTE',str(p))
    self.assertNotIn('CONFIG_TITLE_NOT_NARRATIVE_FACT',str(config));self.assertNotIn('candidate',str(config))
    self.assertEqual(config['settlement']['kind'],'configuration')
    rows=[{'refs':[config['id']],'text':config['text']},
          {'refs':[paid['id']],'text':'贡献点由10变为8，示例手册从1变为2。'},
          {'refs':[config['id']],'text':'配置完成即自动领取了奖励。'}]
    raw=json.dumps({'paragraphs':rows},ensure_ascii=False);on_delta(raw)
    return {'content':raw,'finish_reason':'stop'},{}
  r=render_episode(self.s,self.k,'cfgworld','reader','a',after=self.base,through=end,provider=Provider(),on_stream=events.append,settings=self.st)
  self.assertEqual(len(seen),1,r);self.assertEqual(r['provider_calls'],1);self.assertEqual(r['literary_status'],'partial',r)
  self.assertIn('贡献点由10变为8',r['text']);self.assertNotIn('配置完成即自动领取了奖励',r['text']);self.assertNotIn('配置完成即自动领取了奖励',str(events))
  self.assertEqual([x['status'] for x in r['settlement_notices']],['configured'])
  self.assertEqual(self.k.records(),prior)

 def test_true_enable_and_amend_gift_policy_then_separate_invitation(self):
  from rule_config import preview_rule,commit_rule
  try:from domain_gifts import execute
  except ImportError:self.skipTest('requires merged V031 rule configuration plus gift backend')
  before=len(self.k.records());d={'kind':'gift_policy','operation':'enable_gifts','author_note':'synthetic policy authorization','fields':{'max_pending':4,'max_quantity':10}}
  preview=preview_rule(self.k,'a',before,d)
  self.assertTrue(preview['ready_for_confirmation'],preview)
  receipt=commit_rule(self.k,'a','enable-policy',before,d,preview['candidate'],confirmed=True)
  end=len(self.k.records());self.assertEqual(receipt['operation'],'enable_gifts')
  state=self.k.verify()['domain'];self.assertEqual(state['schema'],'TW-domain-4');self.assertEqual(state['gifts'],{})
  self.assertEqual(state['inventory']['guide']['amount'],1);self.assertEqual(state['balances']['contribution']['amount'],10)
  r=render_episode(self.s,self.k,'cfgworld','reader','a',after=before,through=end,provider=self.forbidden,force=True,settings=self.st)
  self.assertIn('已确认开启领域赠礼许可',r['text']);self.assertEqual(r['provider_calls'],0);self.assertEqual(r['settlement_notices'][0]['status'],'configured');self.assertFalse(r['settlement_notices'][0]['reward'])
  target=next(a for a,l in self.k.verify()['world']['positions'].items() if a!='a' and l==self.k.verify()['world']['positions']['a'])
  invitation=execute(self.k,'a','policy-actual-gift',end,'invite',target=target,item='guide',quantity=1);offered=len(self.k.records())
  fact=render_episode(self.s,self.k,'cfgworld','reader','a',after=end,through=offered,provider=None,settings=self.st)
  self.assertEqual([n['status'] for n in fact['settlement_notices']],['pending']);self.assertEqual(fact['provider_calls'],0)
  self.assertEqual(self.k.verify()['domain']['gifts'][invitation['offer']]['status'],'pending')
  modify={'kind':'gift_policy','operation':'amend_gift_policy','author_note':'synthetic policy adjustment','fields':{'max_pending':3,'max_quantity':3}}
  candidate=preview_rule(self.k,'a',offered,modify);self.assertTrue(candidate['ready_for_confirmation'],candidate)
  commit_rule(self.k,'a','amend-policy',offered,modify,candidate['candidate'],confirmed=True)
  last=len(self.k.records());amended=render_episode(self.s,self.k,'cfgworld','reader','a',after=offered,through=last,provider=self.forbidden,settings=self.st)
  self.assertIn('已确认调整领域赠礼许可上限',amended['text']);self.assertEqual(amended['provider_calls'],0)
  self.assertEqual([n['status'] for n in amended['settlement_notices']],['configured'])
  self.assertEqual(self.k.verify()['domain']['gifts'][invitation['offer']]['status'],'pending')

if __name__=='__main__':unittest.main()
