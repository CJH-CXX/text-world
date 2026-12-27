"""Build a public release tree under dist/public/, with optional split delivery."""
from pathlib import Path
from hashlib import sha256
import json,shutil,sys
p=Path(__file__).resolve().parents[1];orig=p/'dist/TextWorld_M9_0.2.9_arm64.apk'
if len(sys.argv)>1:orig=Path(sys.argv[1])
out=p/'dist/public/releases-next';out.mkdir(parents=True,exist_ok=True)
name=orig.name; data=orig.read_bytes(); sig=lambda d:sha256(d).hexdigest()
j={'schema':'TW-release-1','package':'com.lumen.textworld.next','versionCode':12,'versionName':'0.2.9-m9','abi':'arm64-v8a','apk':'releases-next/'+name,'size':len(data),'sha256':sig(data),'notes':'原生备份与外部世界档案的真实独立导入、原文/摘要/缺失历史分页、已确认节点继续、领域账本与明确规则交易、保留原有旧档。','chunks':[]}
for i,start in enumerate(range(0,len(data),1024*1024),1):
 x=data[start:start+1024*1024];n=name+'.part'+str(i).zfill(3);(out/n).write_bytes(x);j['chunks'].append({'path':'releases-next/'+n,'size':len(x),'sha256':sig(x)})
(out/'latest.json').write_text(json.dumps(j,indent=2,ensure_ascii=False)+'\n');print(f"{name}: {len(data)} bytes, {sig(data)}, {len(j['chunks'])} parts. Upload either all parts + manifest, or full APK + a manifest with chunks removed.")
