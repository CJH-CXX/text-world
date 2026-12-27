"""Assembly only; read the PSF Android embeddable archives. No code downloaded at runtime."""
import os,sys,zipfile
from pathlib import Path
from shutil import copyfile
root=Path(__file__).resolve().parents[1];cache=root/'cache';built=root/'built';assets=built/'assets';assets.mkdir(parents=True,exist_ok=True)
def filezip(out,pairs,compressed=True):
 with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED if compressed else zipfile.ZIP_STORED) as z:
  for member,file in sorted(pairs):z.write(file,member)
for d,abi in [('arm','arm64-v8a'),('x86','x86_64')]:
 p=cache/d/'prefix/lib'; std=p/'python3.14';libs=built/'native/lib'/abi;libs.mkdir(parents=True,exist_ok=True)
 for f in ['libpython3.14.so','libssl_python.so','libcrypto_python.so','libsqlite3_python.so']:copyfile(p/f,libs/f)
 dyn=[(f.name,f) for f in (std/'lib-dynload').glob('*.so')]
 filezip(assets/(abi+'.zip'),dyn)
std=cache/'arm/prefix/lib/python3.14'
pairs=[(str(f.relative_to(std)),f) for f in std.rglob('*.py') if not set(f.relative_to(std).parts)&{'__pycache__','test','tests','turtledemo','idlelib','tkinter','ensurepip','venv','lib2to3','site-packages'}]
other=cache/'x86/prefix/lib/python3.14'
pairs+=[(f.name,f) for f in other.glob('_sysconfigdata*.py') if f.name not in {k for k,v in pairs}]
filezip(assets/'stdlib.zip',pairs,False)
lite=Path(os.environ.get('LITE_ENGINE',str(root.parent/'lite_engine')))
from public_files import GAME
def src(n):
 if n in ('advisor_rule.py','save_publish.py','portable_runtime_replay.py','actor_projection.py','portable_runtime.py','portable_projection.py','world_delete.py','world_shelf.py','world_editor.py','mobile.py','mobile_episode.py','billing.py','world_advisor.py','world_backup.py'):return root/'assets'/n
 if n.startswith('notices/'):return root/n
 if n.startswith(('genesis_system/','ane_engine/','portable_engine/','rule_config/')):return lite.parent/n
 return lite/n
filezip(assets/'game.zip',[(n,src(n)) for n in GAME],False)
