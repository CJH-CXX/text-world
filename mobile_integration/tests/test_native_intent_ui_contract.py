"""Ensure the native input UI uses the validated, one-shot result protocol."""
from pathlib import Path
import unittest
R=Path(__file__).resolve().parents[1]
P=R/'app/src/com/lumen/textworld/StoryFlow.java'
class Contract(unittest.TestCase):
 def test_native_noncommit_no_cached_turn_or_view_assignment(self):
    d=P.read_text();s=d[d.index('private void submitNative('):d.index('private void checkAction(')]
    self.assertIn('if(result.committed)try{log.record',s)
    noncommit=s[s.index('if(!result.committed){'):s.index('nativeNotice="";\n            //')]
    self.assertNotIn('a.view=r',noncommit);self.assertNotIn('turns.add',noncommit);self.assertNotIn('input.setText',noncommit)
    self.assertIn('return;',noncommit);self.assertIn('p.nativeDraft=true',s)
    self.assertIn('pendingBubble(waiting,actionPending,!actionPending.nativeDraft)',d)
 def test_exact_offline_confirmation_and_no_retry(self):
    d=P.read_text();s=d[d.index('private void submitNative('):d.index('private void checkAction(')]
    confirm=s[s.index('request=preview.confirmRequest'):s.index('nativeNotice="";draft=words;')]
    self.assertNotIn('a.online(',confirm)
    self.assertIn('if(preview==null)',s);self.assertIn('if(!a.online(request))return;',s)
    self.assertIn('result.display',s);self.assertIn('result.riskNotice()',s)
    self.assertIn('if(p.nativeDraft){actionPending=null;nativeNotice=',d)
    self.assertIn('核对世界，不重复发送',d)
 def test_direct_and_extra_menu_share_native_call(self):
    d=P.read_text()
    self.assertIn('else if(NativeIntentProtocol.enabled(a.view))submitNative(words,null);',d)
    s=d[d.index('private void propose(){'):d.index('// Ordinary questions are read-only.')]
    self.assertLess(s.index('submitNative(t,null);return;'),s.index('"propose_action"'))
    self.assertIn('NativeIntentProtocol', (R/'scripts/public_files.py').read_text())
if __name__=='__main__':unittest.main()
