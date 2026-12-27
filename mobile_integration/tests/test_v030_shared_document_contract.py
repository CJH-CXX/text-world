"""Verify production manifest/share-source safety contract; actual grant is
only claimed after the separate disposable Android instrumentation passes."""
import unittest,xml.etree.ElementTree as ET
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
JAVA=ROOT/'app/src/com/lumen/textworld'
NS='{http://schemas.android.com/apk/res/android}'
class SharedFileContract(unittest.TestCase):
 def test_narrow_manifest_single_content_file_only(self):
  root=ET.parse(ROOT/'app/AndroidManifest.xml').getroot()
  perms={x.get(NS+'name') for x in root.findall('uses-permission')}
  self.assertFalse(perms&{'android.permission.MANAGE_EXTERNAL_STORAGE','android.permission.READ_EXTERNAL_STORAGE','android.permission.WRITE_EXTERNAL_STORAGE','android.permission.READ_MEDIA_IMAGES','android.permission.READ_MEDIA_VIDEO'})
  gateway=next(a for a in root.findall('application/activity') if a.get(NS+'name').endswith('SharedDocumentActivity'))
  acts={a.get(NS+'name') for a in gateway.findall('intent-filter/action')}
  self.assertEqual(acts,{'android.intent.action.VIEW','android.intent.action.SEND'})
  self.assertFalse(any(x.get(NS+'mimeType')=='*/*' for x in gateway.findall('intent-filter/data')))
 def test_real_grant_no_public_path_and_existing_confirmation(self):
  source=(JAVA/'SharedDocumentActivity.java').read_text()
  self.assertIn('FLAG_GRANT_READ_URI_PERMISSION',source)
  self.assertIn('checkUriPermission',source);self.assertIn('clip.getItemCount()!=1',source)
  self.assertIn('!chosen.equals(raw)',source);self.assertIn('"content".equals(uri.getScheme())',source)
  self.assertNotIn('openInputStream',source);self.assertNotIn('FileInputStream',source)
  flow=(JAVA/'ImportFlow.java').read_text()
  section=flow.split('boolean showShared(Uri uri){',1)[1].split('private void pick(',1)[0]
  self.assertIn('SharedDocumentActivity.granted(a,uri)',section)
  self.assertIn('naturalPermission(uri)',section);self.assertIn('begin(mode,uri,false)',section)
  self.assertNotIn('portable_confirm',section);self.assertIn('取消',section)
  main=(JAVA/'MainActivity.java').read_text()
  self.assertIn('pendingSharedDocument=null;sharedHandler.removeCallbacksAndMessages(null)',main)
  self.assertNotIn('state.putParcelable("shared',main)
if __name__=='__main__':unittest.main()
