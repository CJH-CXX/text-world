"""Static boundaries; behavior uses actual V033 bridge DTO JVM tests."""
from pathlib import Path
import unittest
R=Path(__file__).resolve().parents[1];S=R/'app/src/com/lumen/textworld'
def src(n):return (S/(n+'.java')).read_text()
def patch():return src('StoryFlow')+'\n'+src('RuleConfigSheet')
class Contract(unittest.TestCase):
 def test_narrow_scope(self):
    self.assertTrue((S/'AdvisorRuleFlow.java').is_file() and (S/'AdvisorRuleProtocol.java').is_file())
    self.assertIn('AdvisorRuleFlow',src('StoryFlow'));self.assertIn('AdvisorRuleProtocol',src('RuleConfigSheet'))
    self.assertIn("'AdvisorRuleFlow'",(R/'scripts/public_files.py').read_text())
 def test_local_by_default(self):
    f=src('AdvisorRuleFlow')
    self.assertIn('send(world,revision,draft,false)',f)
    self.assertIn('if(allowModel&&!a.online(query))',f)
    self.assertIn('确认使用模型分段',f);self.assertIn('proposal.modelEligible',f)
    self.assertNotIn('"world_advisor"',f);self.assertNotIn('"rule_config_confirm"',f)
 def test_raw_retained_and_exact_hash(self):
    f=src('AdvisorRuleFlow');p=src('AdvisorRuleProtocol')
    self.assertIn('raw.setText(draft.raw)',f);self.assertIn('draft.raw=updated;draft.last=null',f)
    self.assertIn('原话保留',f);self.assertIn('input_sha256',p);self.assertIn('raw.equals(text)',p)
    self.assertIn('canonical.equals(response.opt("input_text"))',p)
 def test_model_only_segmentation_and_cancel(self):
    f=src('AdvisorRuleFlow');p=src('AdvisorRuleProtocol')
    self.assertIn('session.cancel()',f);self.assertIn('session.cancelled()',f);self.assertIn('progress.primary.setOnClickListener',f)
    self.assertIn('!allowModel&&(attempted||usedModel)',p);self.assertIn('model_segmented_exact_text',p)
    self.assertIn('!input.contains(quote)',p);self.assertIn('verifyQuotedValue',p)
 def test_existing_actual_confirmation_only(self):
    p=src('AdvisorRuleProtocol');d=patch()
    self.assertIn('!same(candidate,inner.opt("candidate"))',p);self.assertIn('new Preview(envelope,inspect,form(draft,candidate,inspect))',p)
    self.assertIn('proposal.handoff',d);self.assertIn('describeCandidate(p,pv,null)',d);self.assertIn('p.close();commit(pv);',d)
    self.assertIn('确认登记规则',d);self.assertIn('proposal.current(world,revision,currentRaw.get())',d)
 def test_display_only_dsl(self):
    p=src('AdvisorRuleProtocol')
    self.assertIn('left.remove("source");right.remove("source")',p)
    self.assertIn('display.remove("definition")',p)
    self.assertIn('当前确认界面无法逐项显示该结构',p)
    self.assertNotIn('rule_config_confirm',p)
 def test_no_extra_network_or_execution(self):
    s=src('AdvisorRuleProtocol')+src('AdvisorRuleFlow')
    for op in ('HttpURLConnection','Runtime.getRuntime','ProcessBuilder','WebView','DexClassLoader','domain_apply'):
      self.assertNotIn(op,s)
if __name__=='__main__':unittest.main()
