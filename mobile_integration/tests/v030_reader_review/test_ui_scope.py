"""Static rebase scope and action-boundary checks; no real Android interaction claimed."""
from pathlib import Path
import unittest,re
BASE=Path(__file__).resolve().parents[2]
SOURCE=BASE/'app/src/com/lumen/textworld'
class Scope(unittest.TestCase):
    def test_exact_integrated_rewrite_guard_and_whitelist(self):
        story=(SOURCE/'StoryFlow.java').read_text()
        manifest=(BASE/'scripts/public_files.py').read_text()
        for name in ['RewriteReceipt','ImportFlow','ImportProtocol','ArchiveReader','ImportedSceneUi','RewriteTarget','ReaderSheet','RewriteSheet','WritingProfile','WritingStyleSheet']:
            self.assertIn("'"+name+"'",manifest)
        self.assertIn('boolean rewrite(JSONObject receipt,JSONObject data)',story)
        self.assertIn('if(!RewriteReceipt.canApply(world,receipt,snapshot))',story)
        self.assertIn('if(rewrite(receipt,snapshot))',story)
        self.assertNotIn('snapshot.put("target_revision"',story)
    def test_only_user_consent_sends_rewrite(self):
        s=(SOURCE/'RewriteSheet.java').read_text()
        self.assertIn('action(replace?"替换预览并重写":"开始重写"',s)
        self.assertIn('target.preview(words)',s)
        self.assertIn('target.confirmation(preview,words)',s)
        self.assertIn('target.checked(response,preview,false)',s)
        self.assertIn('stream.cancel()',s)
        self.assertIn('已发送的请求可能计费',s)
        self.assertIn('callback.apply(result,result.getJSONObject("view")',s)
        self.assertNotIn('"op","act"',s)
    def test_initial_import_is_not_mutable(self):
        s=(SOURCE/'RewriteTarget.java').read_text()
        self.assertIn('till>anchor&&from>=anchor',s)
        self.assertIn('chapterSource.equals(row.opt("target_source"))',s)
        self.assertIn('RewriteReceipt.canApply(world,receipt,view)',s)
        self.assertNotIn('view.put("target_revision"',s)
        self.assertIn('if(!Boolean.TRUE.equals(view.opt("portable_world")))return true;',s)
    def test_preferences_only_save_explicit_patch_and_protect_scope(self):
        s=(SOURCE/'WritingStyleSheet.java').read_text()
        self.assertIn('profile.changes(draft())',s)
        self.assertIn('profile.accepted(result,delta)',s)
        self.assertNotIn('"online"',s)
        p=(SOURCE/'WritingProfile.java').read_text()
        self.assertIn('for (Map.Entry<String,Object> field:initial.entrySet())',p)
        self.assertIn('protectedPerspective',p)
        self.assertIn('innerWhenEnabled',p)
    def test_old_historical_undo_path_not_restored(self):
        story=(SOURCE/'StoryFlow.java').read_text()
        self.assertIn('!RewriteReceipt.sameChapter(world,c,a.view)',story)
        self.assertIn('当前章之前的版本，可在重写面板逐次恢复。',story)
        self.assertIn('if(last!=null&&c.optString("id").equals(last.optString("id")))',story)
        self.assertNotIn('else if("rewrite".equals(kind)&&view!=null)',story)
if __name__=='__main__':unittest.main()
