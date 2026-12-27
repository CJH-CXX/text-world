from pathlib import Path
import zipfile,io,json,hashlib
from public_files import GAME,SOURCE,EXTRA
base=Path(__file__).resolve().parents[1];dist=base/'dist';name=dist/'TextWorld_M9_0.2.1_src.zip'
with zipfile.ZipFile(name,'w',zipfile.ZIP_DEFLATED) as out,zipfile.ZipFile(dist/'TextWorld_M9_0.2.1.apk') as apk:
 out.write(base/'ci/android-smoke.workflow.yml','.github/workflows/android-smoke.yml')
 for n in SOURCE:out.write(base/n,'mobile_integration/'+n)
 for n in EXTRA:
  t=(base.parent/n).read_text('utf8').replace('陈长生','林岫').replace('青玄宗','溪原学堂')
  if n.endswith('README.md'):
   for heading in ('## 验证','### 实测范围','真实测试结果见'):
    t=t.split(heading,1)[0].rstrip()+'\n'
   t+='\n发布版只附合成回归。演示日志和开发过程中的历史私有数据不分发。\n'
  if n=='ane_engine/tests/test_ane.py':
   t=t.replace("str(ROOT/'M9_original'/'Lumen_V4.1_ACWK_M9_WGS') if (ROOT/'M9_original').exists() else str(ROOT/'lite_engine')","str(ROOT/'lite_engine')")
  out.writestr(n,t.encode('utf8'))
 with zipfile.ZipFile(io.BytesIO(apk.read('assets/game.zip'))) as game:
  assert set(game.namelist())==set(GAME)
  for n in GAME:
   if n.startswith('notices/'):continue
   path=('mobile_integration/assets/mobile.py' if n=='mobile.py' else n if n.startswith(('genesis_system/','ane_engine/')) else 'lite_engine/'+n)
   out.writestr(path,game.read(n))
print(name.name,name.stat().st_size)
