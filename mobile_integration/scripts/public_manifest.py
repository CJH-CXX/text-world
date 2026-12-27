"""Generate public update manifest from the actual signed APK identity."""
from pathlib import Path
from hashlib import sha256
import json,os,re,subprocess,sys,shutil,xml.etree.ElementTree as ET
p=Path(__file__).resolve().parents[1]
ns='{http://schemas.android.com/apk/res/android}'
source=ET.parse(p/'app/AndroidManifest.xml').getroot()
package=source.get('package');version_name=source.get(ns+'versionName')
version=int(source.get(ns+'versionCode','0'))
if package!='com.lumen.textworld.next' or not version_name or not re.fullmatch(r'\d+\.\d+\.\d+-m9',version_name) or version<=0:
    raise SystemExit('Invalid source Android release identity.')
current=re.search(r'\bCURRENT\s*=\s*(\d+)\s*;', (p/'app/src/com/lumen/textworld/GithubUpdate.java').read_text('utf-8'))
if not current or int(current.group(1))!=version:raise SystemExit('Updater CURRENT disagrees with AndroidManifest.')
orig=Path(sys.argv[1]) if len(sys.argv)==2 else p/'dist'/('TextWorld_M9_'+version_name.removesuffix('-m9')+'_arm64.apk')
if len(sys.argv)>2:raise SystemExit('Usage: public_manifest.py [signed APK]')
aapt=Path(os.environ.get('BUILD_TOOLS',str(p.parent/'toolchain/sdk/android-15')))/'aapt2'
if not aapt.is_file():
    candidate=shutil.which('aapt2')
    if candidate:aapt=Path(candidate)
if not aapt.is_file():raise SystemExit('Actual APK identity verification needs Android aapt2 (BUILD_TOOLS).')
badging=subprocess.run([str(aapt),'dump','badging',str(orig)],check=True,capture_output=True,text=True).stdout
actual=re.search(r"^package: name='([^']+)' versionCode='(\d+)' versionName='([^']+)'",badging,re.M)
if not actual or (actual[1],int(actual[2]),actual[3])!=(package,version,version_name):
    raise SystemExit('Actual APK package/version mismatches AndroidManifest; no update files were written.')
if orig.name!='TextWorld_M9_'+version_name.removesuffix('-m9')+'_arm64.apk':
    raise SystemExit('Unexpected release APK filename.')
out=p/'dist/public/releases-next';out.mkdir(parents=True,exist_ok=True)
name=orig.name;data=orig.read_bytes();sig=lambda d:sha256(d).hexdigest()
j={'schema':'TW-release-1','package':package,'versionCode':version,'versionName':version_name,'abi':'arm64-v8a','apk':'releases-next/'+name,'size':len(data),'sha256':sig(data),'notes':'真实阶段修习授权与安全自动推进，已付恢复不重复扣材料，重要场景依据真实因果和独立人物事实生成；保留原有世界、Key与阅读设置。','chunks':[]}
for i,start in enumerate(range(0,len(data),1024*1024),1):
 x=data[start:start+1024*1024];n=name+'.part'+str(i).zfill(3);(out/n).write_bytes(x);j['chunks'].append({'path':'releases-next/'+n,'size':len(x),'sha256':sig(x)})
(out/'latest.json').write_text(json.dumps(j,indent=2,ensure_ascii=False)+'\n')
print(f"{name}: actual code {version}, {version_name}, {len(data)} bytes, {sig(data)}, {len(j['chunks'])} parts.")
