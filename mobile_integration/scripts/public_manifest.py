"""Generate public update manifest from the actual signed APK identity."""
from pathlib import Path
from hashlib import sha256
import json,os,sys
from release_identity import BASE,PACKAGE as package,VERSION as version,VERSION_NAME as version_name,verify
from release_recovery import _archive_scan

p=Path(__file__).resolve().parents[1]
args=list(sys.argv[1:]);verify_only=bool(args and args[0]=='--verify-only')
if verify_only:args.pop(0)
if len(args)>1:raise SystemExit('Usage: public_manifest.py [--verify-only] [signed APK]')
orig=Path(args[0]) if args else p/'dist'/(BASE+'_arm64.apk')
qa=os.environ.get('TW_QA_ONLY')=='1'
if qa and not verify_only:raise SystemExit('QA builds cannot emit a public update manifest.')
digest,certificate=verify(orig,qa=qa)
print(f'Verified {package} code {version} {version_name} {"QA ONLY" if qa else "production certificate"} {digest}')
data=orig.read_bytes()
if sha256(data).hexdigest()!=digest:raise SystemExit('APK changed after signature verification.')
_archive_scan(data)
if verify_only:raise SystemExit(0)
out=p/'dist/public/releases-next';out.mkdir(parents=True,exist_ok=True)
name=orig.name;sig=lambda d:sha256(d).hexdigest()
j={'schema':'TW-release-1','package':package,'versionCode':version,'versionName':version_name,'abi':'arm64-v8a','apk':'releases-next/'+name,'size':len(data),'sha256':sig(data),'notes':'V2 小说式阅读与纯图标导航，行动选项和结算更精简。新增分类档案与独立世界意识，讨论设定后由你选择采纳或回退。保留原世界和账本。','chunks':[]}
for i,start in enumerate(range(0,len(data),1024*1024),1):
 x=data[start:start+1024*1024];n=name+'.part'+str(i).zfill(3);(out/n).write_bytes(x);j['chunks'].append({'path':'releases-next/'+n,'size':len(x),'sha256':sig(x)})
(out/'latest.json').write_text(json.dumps(j,indent=2,ensure_ascii=False)+'\n')
print(f"{name}: actual code {version}, {version_name}, {len(data)} bytes, {sig(data)}, {len(j['chunks'])} parts.")
