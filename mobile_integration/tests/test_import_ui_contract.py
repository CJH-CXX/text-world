"""Synthetic static UI-safety contracts; not a handset instrumentation test."""
from pathlib import Path
import re, unittest
BASE=Path(__file__).resolve().parents[1]
SRC=BASE/'app/src/com/lumen/textworld'
FLOW=(SRC/'ImportFlow.java').read_text('utf-8')
READER=(SRC/'ArchiveReader.java').read_text('utf-8')
SCENE=(SRC/'ImportedSceneUi.java').read_text('utf-8')
PROTOCOL=(SRC/'ImportProtocol.java').read_text('utf-8')
MAIN=(SRC/'MainActivity.java').read_text('utf-8')
STORY=(SRC/'StoryFlow.java').read_text('utf-8')

class ImportUiContract(unittest.TestCase):
    def test_distinct_saf_routes_and_no_path_bypass(self):
        self.assertRegex(FLOW,r'PICK_NATIVE=1431,PICK_JSON=1432,PICK_NATURAL=1433')
        self.assertIn('Intent.ACTION_OPEN_DOCUMENT',FLOW)
        self.assertIn('"content".equals(uri.getScheme())',FLOW)
        self.assertIn('openInputStream(uri)',FLOW)
        self.assertNotIn('FileInputStream(uri',FLOW)
        self.assertIn('MAX_BYTES=16*1024*1024',PROTOCOL)
        self.assertIn('CodingErrorAction.REPORT',PROTOCOL)
    def test_true_byte_and_stage_progress(self):
        self.assertIn('progress.received(bytes.size(),total,false)',PROTOCOL)
        self.assertIn('progress.received(bytes.size(),bytes.size(),true)',PROTOCOL)
        self.assertIn('work.stages.phase(stage,event.optString',FLOW)
        self.assertIn('work.panel.status.setText("正在解析第 "',FLOW)
        self.assertNotIn('postDelayed(',FLOW)
        self.assertNotIn('java.util.Timer',FLOW)
        self.assertNotIn('Math.random(',FLOW)
    def test_preview_separate_from_commit(self):
        self.assertEqual(FLOW.count('"op","portable_confirm"'),1)
        self.assertEqual(FLOW.count('"op","portable_preview"'),1)
        self.assertIn('if(preview.canConfirm){',FLOW)
        self.assertIn('confirmed",true',FLOW)
        self.assertIn('"token",preview.token,"source_digest",preview.sourceDigest',FLOW)
        self.assertIn('ImportProtocol.confirmedId(result)',FLOW)
        self.assertIn('if(id.equals(oldWorld))',FLOW)
        self.assertIn('不得自动重复确认。',FLOW)
        self.assertNotIn('"op","create"',FLOW)
        self.assertNotIn('"op","backup_import"',FLOW)
    def test_only_explicit_natural_model_permission(self):
        self.assertIn('允许本次 AI 解析（可能计费）',FLOW)
        self.assertIn('所选文本会分段发送给 DeepSeek',FLOW)
        self.assertIn('if(authorized&&(mode!=ImportProtocol.SourceMode.NATURAL',FLOW)
        self.assertIn('if(authorized)request.put("key",authKey).put("model",authModel)',FLOW)
        self.assertIn('begin(selected,uri,false)',FLOW)
        self.assertIn('仅本机核对',FLOW)
    def test_archived_prose_never_regenerated(self):
        self.assertIn('"op","portable_history"',READER)
        self.assertEqual(READER.count('PythonBridge.invoke('),1)
        self.assertIn('TextView prose=a.text(item.text',READER)
        self.assertIn('prose.setAutoLinkMask(0)',READER)
        self.assertIn('以下仅是导入档案中的摘要',READER)
        self.assertIn('该档案条目没有原文，不生成、不补齐',READER)
        self.assertIn('继续阅读下一页',READER)
        self.assertIn('目录',READER)
        self.assertNotIn('"online"',READER)
        self.assertIn('ArchiveReader.open(a,world)',SCENE)
    def test_imported_pending_only_fills_draft(self):
        self.assertIn('fill.accept(choices.get(i))',SCENE)
        self.assertIn('!world.equals(a.current)',SCENE)
        self.assertIn('ImportProtocol.pendingChoices(a.view).contains',SCENE)
        self.assertIn('pending_not_executed',PROTOCOL)
        self.assertNotIn('PythonBridge.invoke(',SCENE)
        self.assertIn('input.setText(words);input.setSelection(input.length());',STORY)
        self.assertIn('can_continue_import',STORY)
        self.assertIn('if(imports!=null&&imports.onActivityResult(request,result,data))return;',MAIN)
        self.assertIn('请通过导入入口先预览和确认存档。',MAIN)
if __name__=='__main__':unittest.main()
