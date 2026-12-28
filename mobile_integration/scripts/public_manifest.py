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
args=list(sys.argv[1:]);verify_only=bool(args and args[0]=='--verify-only')
if verify_only:args.pop(0)
if len(args)>1:raise SystemExit('Usage: public_manifest.py [--verify-only] [signed APK]')
orig=Path(args[0]) if args else p/'dist'/('TextWorld_M9_'+version_name.removesuffix('-m9')+'_arm64.apk')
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
if verify_only:
    print(f'Verified actual APK {package} code {version} {version_name}; no update manifest written.')
    raise SystemExit(0)
out=p/'dist/public/releases-next';out.mkdir(parents=True,exist_ok=True)
name=orig.name;data=orig.read_bytes();sig=lambda d:sha256(d).hexdigest()
j={'schema':'TW-release-1','package':package,'versionCode':version,'versionName':version_name,'abi':'arm64-v8a','apk':'releases-next/'+name,'size':len(data),'sha256':sig(data),'notes':'新增原档组织具名名单核对和明确确认，历史总人数与实际运行成员分开，未知金库不转资产、不自动招募或奖励；原先收徒、阶段与旧档保留。','chunks':[]}
for i,start in enumerate(range(0,len(data),1024*1024),1):
 x=data[start:start+1024*1024];n=name+'.part'+str(i).zfill(3);(out/n).write_bytes(x);j['chunks'].append({'path':'releases-next/'+n,'size':len(x),'sha256':sig(x)})
(out/'latest.json').write_text(json.dumps(j,indent=2,ensure_ascii=False)+'\n')
print(f"{name}: actual code {version}, {version_name}, {len(data)} bytes, {sig(data)}, {len(j['chunks'])} parts.")
