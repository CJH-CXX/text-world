"""Build a public release tree under dist/public/, with optional split delivery."""
from pathlib import Path
from hashlib import sha256
import json,shutil,sys
p=Path(__file__).resolve().parents[1];orig=p/'dist/TextWorld_M9_0.2.2_arm64.apk'
if len(sys.argv)>1:orig=Path(sys.argv[1])
out=p/'dist/public/releases-next';out.mkdir(parents=True,exist_ok=True)
name=orig.name; data=orig.read_bytes(); sig=lambda d:sha256(d).hexdigest()
j={'schema':'TW-release-1','package':'com.lumen.textworld.next','versionCode':5,'versionName':'0.2.2-m9','abi':'arm64-v8a','apk':'releases-next/'+name,'size':len(data),'sha256':sig(data),'notes':'文字世界新版独立安装，可和旧版共存。新增剧情/系统/世界意识导航、存档备份、可选设备加密凭据与人民币预算。旧版存档不自动迁移。','chunks':[]}
for i,start in enumerate(range(0,len(data),1024*1024),1):
 x=data[start:start+1024*1024];n=name+'.part'+str(i).zfill(3);(out/n).write_bytes(x);j['chunks'].append({'path':'releases-next/'+n,'size':len(x),'sha256':sig(x)})
(out/'latest.json').write_text(json.dumps(j,indent=2,ensure_ascii=False)+'\n');print(f"{name}: {len(data)} bytes, {sig(data)}, {len(j['chunks'])} parts. Upload either all parts + manifest, or full APK + a manifest with chunks removed.")
