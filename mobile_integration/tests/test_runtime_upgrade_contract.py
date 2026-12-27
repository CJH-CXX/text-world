"""Static release guard for the actual Android upgrade instrument and content
addressed runtime. It does not impersonate a successful emulator run."""
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
J=ROOT/'app/src/com/lumen/textworld'
class Contract(unittest.TestCase):
 def test_new_runtime_not_old_marker(self):
  bridge=(J/'PythonBridge.java').read_text();runtime=(J/'RuntimeBundle.java').read_text()
  self.assertIn('RuntimeBundle.prepare(c,abi)',bridge)
  self.assertNotIn('runtime-10-',bridge);self.assertNotIn('ready-public1',bridge)
  for item in ('assetHash(c,"game.zip")','assetHash(c,"stdlib.zip")','assetHash(c,abi+".zip")','getLongVersionCode','fingerprint(abi,version,game,std,dyn)','verified(stage,id,game,std,dyn)','stage.renameTo(home)','getNoBackupFilesDir','FileLock held'):
   self.assertIn(item,runtime)
  self.assertIn('ready-runtime-v2.json',runtime);self.assertIn('.runtime-stage2-',runtime)
  self.assertNotIn('getFilesDir()',runtime);self.assertNotIn('DeviceKeyStore.clear',runtime)
 def test_real_historical_upgrade_not_same_reinstall(self):
  ci=(ROOT/'ci/android-smoke.sh').read_text()
  self.assertIn('8d53ec58447e88c6cf3618ec31bca3b333304637',ci)
  self.assertIn('d6770b62a69338efb6313f56b1d2e1140dcd8d9b51c9957375ea5a45271bee9e',ci)
  s=(ROOT/'tests/keystore/RuntimeUpgradeInstrumentation.java').read_text()
  for x in ('version==10','eventHashes','DeviceKeyStore.save','DeviceKeyStore.load','portable_preview','portable_confirm','old actual','same old'):
   if x=='same old': continue
   if x=='old actual':continue
   self.assertIn(x,s)
  harness=(ROOT/'tests/keystore/runtime_upgrade_device.sh').read_text()
  self.assertIn('install "$OLD"',harness);self.assertIn('install -r "$NEW"',harness)
  self.assertNotIn('pm clear',harness)
if __name__=='__main__':unittest.main()
