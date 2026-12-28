"""Actual disposable Android native export → picker → verified preview → independent restore."""
from device_flow import sh,state,snap,query,cmd,art
from v026_device_flow import find,tap,menu
from v022_device_flow import picked,saf,coords,same_picker_doc
from v027_shelf_device_flow import create,manage,menu_action,exact,tapx,shelf,button
from v028_creation_transfer_device_flow import qa_only,select_exact_file
from v028_device_flow import nav_contract
import re,time,xml.etree.ElementTree as ET
TITLE='NativeTransfer029'
def run():
 qa_only();exact('从哪里开始？',steps=24);create(TITLE,'人工智能');shelf()
 manage(TITLE);menu_action('导出世界备份');exact('导出完整世界备份')
 find('人物私密信息');find('不包含 API 密钥')
 ident=find('世界编号：').get('text','').split('：',1)[-1].strip()
 assert re.fullmatch('[0-9a-f]{32}',ident)
 button('选择位置')
 name=picked(lambda n:saf(n) and n.get('class')=='android.widget.EditText' and n.get('text','').startswith('textworld-'),'Real SAF export name missing').get('text')
 assert name.startswith('textworld-'+ident[:8])
 coords(picked(lambda n:saf(n) and n.get('text','').strip().lower() in ('save','保存','儲存'),'System Save button missing'))
 find('本机世界 · 1',30);time.sleep(2)
 tapx('从文件导入',True);exact('导入与接续');find('原生存档备份',18)
 button('取消');find('本机世界 · 1')
 tapx('从文件导入',True);tap('原生存档备份')
 node=same_picker_doc(name,8)
 if node is None:
  coords(picked(lambda n:saf(n) and any(x in n.get('content-desc','').lower() for x in ('show roots','open navigation','显示根目录','打开导航','显示位置')),'Actual picker navigation absent'))
  coords(picked(lambda n:saf(n) and n.get('text','').strip().lower() in ('downloads','下载','下载内容'),'Downloads not found'))
  node=same_picker_doc(name,8)
 assert node is not None and node.get('text')==name
 provider_control=select_exact_file(name,allow_internal_storage_control=True)
 exact('核对即将导入的世界',steps=30);find(TITLE,18);find('未导入',18,True);snap('29-native-verified-preview')
 tap('确认导入并继续');find('剧情互动',32);nav_contract(False);snap('v2-nav-no-system')
 shelf();find('本机世界 · 2',26);tree=state()
 assert len([n for n in tree.iter('node') if n.get('content-desc')=='管理 '+TITLE])==2
 snap('29-native-independent-restore')
 if provider_control=='internal_storage_control':
  print('PASS CONTROL ONLY: native Internal Storage/Download exact document, verified preview, explicit confirmation and independent second world.',flush=True)
  raise AssertionError('Downloads picker unresolved; native Internal Storage actual import passed separately')
 print('PASS: actual native SAF export/selection, read-only replay preview, explicit confirm and independent second real save.',flush=True)
if __name__=='__main__':
 try:run()
 except BaseException:
  try:art.joinpath('29-native-failure.png').write_bytes(cmd('exec-out','screencap','-p'));art.joinpath('29-native-failure.xml').write_bytes(ET.tostring(state(),encoding='utf-8'))
  except Exception:pass
  raise
