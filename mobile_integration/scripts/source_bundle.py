from pathlib import Path
import sys,zipfile,io
from release_identity import BASE,VERSION_NAME
from public_files import GAME,SOURCE,EXTRA
base=Path(__file__).resolve().parents[1]
dev=sys.argv[1:]==['--dev-checkpoint']
if sys.argv[1:] and not dev: raise SystemExit('Supported switch: --dev-checkpoint')
dist=base/'dist';dist.mkdir(exist_ok=True);name=dist/(f'TextWorld_{VERSION_NAME}-dev_source.zip' if dev else BASE+'_src.zip')
def path_for(n):
 if n in ('advisor_rule.py','save_publish.py','portable_runtime_replay.py','actor_projection.py','portable_runtime.py','portable_projection.py','world_delete.py','world_shelf.py','world_editor.py','mobile.py','mobile_episode.py','billing.py','world_advisor.py','world_backup.py'):return 'mobile_integration/assets/'+n
 if n.startswith(('genesis_system/','ane_engine/','portable_engine/','rule_config/')):return n
 return 'lite_engine/'+n
def public_extra(n):
 t=(base.parent/n).read_text('utf8').replace('陈长生','林岫').replace('青玄宗','溪原学堂')
 if n.endswith('README.md'):
  for heading in ('## 验证','### 实测范围','真实测试结果见'):t=t.split(heading,1)[0].rstrip()+'\n'
  t+='\n发布版只附合成回归。演示日志和开发过程中的历史私有数据不分发。\n'
 if n=='ane_engine/tests/test_ane.py':
  t=t.replace("str(ROOT/'M9_original'/'Lumen_V4.1_ACWK_M9_WGS') if (ROOT/'M9_original').exists() else str(ROOT/'lite_engine')","str(ROOT/'lite_engine')")
 return t
def checkpoint(n):
 parent,name=n.split('/',1)
 return (base/name if parent=='mobile_integration' else base.parent/n).read_bytes()
with zipfile.ZipFile(name,'w',zipfile.ZIP_DEFLATED) as out:
 out.write(base/'ci/android-smoke.workflow.yml','.github/workflows/android-smoke.yml')
 for n in SOURCE:out.write(base/n,'mobile_integration/'+n)
 for n in EXTRA:out.writestr(n,public_extra(n).encode())
 if dev:
  for n in GAME:
   if not n.startswith('notices/'):out.writestr(path_for(n),checkpoint(path_for(n)))
  out.writestr('DEVELOPMENT-SNAPSHOT.txt','Development source only. No signing keys, APK, or public update manifest. Not a production release.\n')
 else:
  with zipfile.ZipFile(dist/(BASE+'.apk')) as apk,zipfile.ZipFile(io.BytesIO(apk.read('assets/game.zip'))) as game:
   assert set(game.namelist())==set(GAME)
   for n in GAME:
    if not n.startswith('notices/'):out.writestr(path_for(n),game.read(n))
print(name.name,name.stat().st_size)
