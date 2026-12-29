"""Static wiring guards; actual parser/receipt behavior is tested on JVM."""
from pathlib import Path
import unittest
R=Path(__file__).resolve().parents[1]
S=R/'app/src/com/lumen/textworld'
def src(name):return (S/(name+'.java')).read_text()
class Contract(unittest.TestCase):
    def test_precise_scope(self):
        self.assertTrue(all((S/(n+'.java')).is_file() for n in ('GiftFlow','GiftProtocol','RuleConfigProtocol','RuleConfigSheet','SummonRuleProtocol')))
        self.assertIn('GiftFlow.open(a',src('WorldPanels'));self.assertNotIn('GiftFlow.open(a',src('StoryFlow'))
        self.assertIn("'GiftFlow'",(R/'scripts/public_files.py').read_text())
    def test_true_confirmation(self):
        s=src('RuleConfigProtocol')
        self.assertIn('Boolean.TRUE.equals(response.opt("rule_config_committed"))',s)
        self.assertIn('!inspect.world.equals(response.optString("id"))',s)
        self.assertIn('integer(response.opt("revision"),1,Integer.MAX_VALUE,"预览世界进度")!=inspect.revision',s)
        self.assertIn('canCommit&&!token(token)',s)
        self.assertIn('!c.isNull("rule")',s)
    def test_owner_only_invite_cancel_and_no_auto_retry(self):
        s=src('GiftProtocol');u=src('GiftFlow')
        self.assertIn('Boolean.TRUE.equals(response.opt("gift_committed"))',s)
        self.assertIn('static Command invite',s);self.assertIn('static Command cancel',s)
        self.assertNotIn('static Command accept',s);self.assertNotIn('static Command reject',s)
        self.assertNotIn('domain_gift_response',u);self.assertNotIn('domain_gift_response',s)
        self.assertIn('GiftProtocol.confirmed(result,command,request)',u)
        self.assertIn('不自动重试',u)
    def test_actual_pending_projection(self):
        s=src('GiftProtocol')
        self.assertIn('pending_gift_count',s);self.assertIn('gift_locked_inventory',s)
        self.assertIn('pendingRows!=pendingCount',s);self.assertIn('未完整',s)
        self.assertNotIn('"gift_accounts"',s)
    def test_real_returns_only(self):
        s=src('GiftProtocol');p=src('WorldPanels')
        self.assertIn('Boolean.TRUE.equals(response.opt("domain_committed"))',s)
        self.assertIn('GiftProtocol.confirmedReturn(before,result,rule,(JSONObject)evidence,request)',p)
        self.assertIn('勿自动重试',p)
    def test_no_api_or_runtime_code(self):
        s='\n'.join(src(n) for n in ('GiftFlow','GiftProtocol','RuleConfigProtocol','RuleConfigSheet','SummonRuleProtocol'))
        for word in ('Runtime.getRuntime','ProcessBuilder','WebView','HttpURLConnection','deepseek-flash','Class.forName','DexClassLoader'):
            self.assertNotIn(word,s)
if __name__=='__main__':unittest.main()
