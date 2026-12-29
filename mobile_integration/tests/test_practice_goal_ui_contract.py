"""Narrow V032 UI static wiring. Actual protocol behavior covered by JVM fixtures."""
from pathlib import Path
import unittest
R=Path(__file__).resolve().parents[1];SRC=R/'app/src/com/lumen/textworld'
def src(n):return (SRC/(n+'.java')).read_text()
def patch():return src('StoryFlow')+'\n'+src('ReadingPolicy')+'\n'+src('MainActivity')
class Contract(unittest.TestCase):
 def test_scope(self):
    self.assertTrue((SRC/'PracticeGoalFlow.java').is_file() and (SRC/'PracticeGoalProtocol.java').is_file())
    self.assertIn('PracticeGoalFlow',src('StoryFlow'));self.assertIn('practicePending()',src('MainActivity'))
    self.assertIn("'PracticeGoalFlow'",(R/'scripts/public_files.py').read_text())
 def test_stage_entry_visible_independent_of_ordinary_choices(self):
    d=src('StoryFlow');f=src('PracticeGoalFlow')
    self.assertIn('static String entryLabel(MainActivity a)',f)
    self.assertIn('new PracticeGoalProtocol.Catalogue(a.view,a.current)',f)
    self.assertIn('if(c.goals.isEmpty())return "";',f)
    self.assertIn('g.paid?"继续已支付修习":"阶段目标"',f)
    self.assertIn('catch(RuntimeException invalid){return "";}',f)
    options=d[d.index('private void options()'):d.index('private void fillImportedChoice(')]
    self.assertLess(options.index('PracticeGoalFlow.entryLabel(a)'),options.index('if(items.length()==0)return;'))
    self.assertLess(options.index('PracticeGoalFlow.entryLabel(a)'),options.index('if(quiet)return;'))
    self.assertLess(options.index('PracticeGoalFlow.entryLabel(a)'),options.index('if(!showChoices&&selected.isEmpty())'))
    self.assertIn('PracticeGoalFlow.open(a,this::practiceAllowed,this::startPracticeGoal)',options)
    self.assertNotIn('labels.add("阶段修习")',d)
 def test_real_catalogue_and_local_preview(self):
    p=src('PracticeGoalProtocol');f=src('PracticeGoalFlow')
    self.assertIn('practice_goals',p);self.assertIn('catalogue.goals.isEmpty()',f)
    self.assertIn('json("op","practice_goal_preview","id",world,"revision",revision,"topic",goal.topic)',p)
    self.assertIn('p.lines(online)',f);self.assertIn('p.matches(a.view,a.current)',f)
 def test_explicit_finite_one_shot(self):
    s=src('PracticeGoalProtocol');d=patch()
    self.assertIn('requires_confirmation',s);self.assertIn('used=true;return json("practice_goal_token",token,"confirmed",true)',s)
    self.assertIn('args.has("practice_goal_token")!=(goal!=null)',d);self.assertIn('args.length()!=2',d)
    self.assertIn('goal.verifyResponse(r)',d);self.assertIn('max_new_sessions',s);self.assertIn('max_materials',s)
 def test_no_mixed_or_retry(self):
    d=patch()
    self.assertIn('multiMode||!selected.isEmpty()',d);self.assertIn('unsent.trim().isEmpty()',d)
    self.assertIn('旧阶段授权不再发送',d);self.assertIn('刷新世界，重新预览阶段',d)
    self.assertIn('if(p.args.has("practice_goal_token"))',d)
 def test_true_paid_and_time_bounds(self):
    s=src('PracticeGoalProtocol')
    self.assertIn('继续不重复扣材料',s);self.assertIn('修习课时最多',s);self.assertIn('世界时间最多',s)
    self.assertIn('每批可能有多个请求',s);self.assertIn('可能另有计费',s)
    self.assertIn('new_sessions",0,authorized',s)
 def test_stop_and_persisted_actual_notice(self):
    d=patch();s=src('PracticeGoalProtocol')
    self.assertIn('停止修习',d);self.assertIn('PracticeGoalProtocol.recoveredNotice(r)',d)
    self.assertIn('chapter_through',s);self.assertIn('出现新事件',s);self.assertIn('已停止，已结算部分保留',s)
 def test_no_provider_call_or_arbitrary_exec(self):
    s=src('PracticeGoalFlow')+src('PracticeGoalProtocol')
    for op in ('HttpURLConnection','DeepSeek','Runtime.getRuntime','ProcessBuilder','WebView','DexClassLoader'):
        self.assertNotIn(op,s)
if __name__=='__main__':unittest.main()
