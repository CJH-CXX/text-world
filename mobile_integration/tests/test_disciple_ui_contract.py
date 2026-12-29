"""Narrow V5 UI integration boundaries. Actual behavior tested on JVM."""
from pathlib import Path
import unittest
R=Path(__file__).resolve().parents[1];SRC=R/'app/src/com/lumen/textworld'
def src(x):return (SRC/(x+'.java')).read_text()
def diff():return '\n'.join(src(x) for x in ('RuleConfigProtocol','RuleConfigSheet','AdvisorRuleProtocol','AdvisorRuleFlow','GiftProtocol','GiftFlow','SummonRuleProtocol','WorldPanels','StoryFlow'))
class Contract(unittest.TestCase):
 def test_scope(self):
    self.assertTrue((SRC/'DiscipleFlow.java').is_file() and (SRC/'DiscipleProtocol.java').is_file())
    self.assertNotIn('DiscipleFlow.open',src('StoryFlow'));self.assertIn('DiscipleFlow',src('WorldPanels'))
    self.assertIn("'DiscipleProtocol'",(R/'scripts/public_files.py').read_text())
 def test_explicit_policy_and_source(self):
    d=diff();s=src('DiscipleProtocol')
    self.assertIn('verifyPolicyCandidate(draft,c,inspect)',d);self.assertIn('enable_discipleship',d)
    self.assertIn('DiscipleProtocol.migration(prior,r,pv)',d);self.assertIn('确认收徒许可',d)
    self.assertIn('o.groups.containsKey(returned.group)',s);self.assertIn('o.qualifications.containsKey',s)
    self.assertIn('legacy_rule_blockers',s);self.assertIn('文字境界不能换算',s)
 def test_only_real_eligible_invite_cancel(self):
    s=src('DiscipleProtocol');f=src('DiscipleFlow')
    self.assertIn('eligible_disciple_targets',s);self.assertIn('disciple_bindings',s)
    self.assertIn('static Command invite',s);self.assertIn('static Command cancel',s)
    self.assertNotIn('static Command accept',s);self.assertNotIn('static Command reject',s)
    self.assertNotIn('domain_disciple_response',s+f)
    self.assertIn('确认发出收徒邀约',f);self.assertIn('对方独立决定',f)
 def test_verified_reward_and_status(self):
    s=src('DiscipleProtocol');d=diff()
    self.assertIn('Boolean.TRUE.equals(response.opt("disciple_committed"))',s)
    self.assertIn('eligibleReward(a.view,rule,pointer)',d)
    self.assertIn('DiscipleProtocol.confirmedReward(before,result,rule,(JSONObject)evidence,request)',d)
    self.assertIn('b.acceptedRevision==evidence.optLong("seq")',s);self.assertIn('真实奖励',s)
 def test_existing_gift_and_summon_preserved(self):
    d=diff();s=src('DiscipleProtocol')
    self.assertIn('DiscipleProtocol.giftEnabled',d)
    self.assertIn('DiscipleProtocol.unchangedDisciple',d)
    self.assertIn('gift_locked_inventory',s);self.assertIn('unchangedChapter',s)
 def test_old_and_author_rules_preserved(self):
    d=diff();self.assertIn('discipleship_policy".equals(draft.optString("kind"))',d)
    self.assertIn('set(display,"operation","enable_discipleship")',d)
    self.assertIn('原有赠礼许可保持',d);self.assertNotIn('domain_disciple_response',d)
 def test_no_new_model_network(self):
    s=src('DiscipleFlow')+src('DiscipleProtocol')
    for op in ('HttpURLConnection','Runtime.getRuntime','ProcessBuilder','WebView','DeepSeek','DexClassLoader'):
       self.assertNotIn(op,s)
if __name__=='__main__':unittest.main()
