"""Actual external JSON picker, continuation, archive and rule panel on clean QA emulator.
All imported material is generated from the repository's synthetic V2 fixture."""
import json,os,tempfile,time,re,xml.etree.ElementTree as ET
from pathlib import Path
from device_flow import sh,state,snap,query,cmd,art
from v027_device_flow import locate,find,tap,menu
from v028_device_flow import reader_end,archive,nav_contract
from v022_device_flow import picked,saf,coords,same_picker_doc
from v028_creation_transfer_device_flow import qa_only,select_exact_file
NAME='textworld-v029-synthetic-domain.json';TITLE='V029合成导入验收'
ORIGINAL='这是合成档案的原文句子。此段必须逐字保留。'
SUMMARY='这一条是合成历史摘要，不是原始章节。'
def confirm_button(label):coords(locate(lambda t:next((n for n in t.iter('node') if n.get('text')==label and n.get('class')=='android.widget.Button' and n.get('enabled')=='true'),None),label,18,True))
def run():
 qa_only();find('从哪里开始',24)
 fixture=Path(__file__).resolve().parents[2]/'portable_engine/examples/synthetic_domain_config_world.json'
 doc=json.loads(fixture.read_text('utf-8'));doc['title']=TITLE
 doc['history']=[{'chapter':1,'title':'原文例','kind':'original','text':ORIGINAL},
                 {'chapter':2,'title':'摘要例','kind':'summary_only','event':SUMMARY},
                 {'chapter':3,'title':'缺失例','kind':'missing'}]
 provider_control=None
 if os.environ.get('TW_EXTERNAL_QA_PROVIDER')=='1':
  from qa_provider_device_flow import open_fixture
  menu('书架');tap('从文件导入',True);find('导入与接续',20);tap('外部 JSON 档案')
  open_fixture('textworld-qa-external.json')
 else:
  with tempfile.TemporaryDirectory() as d:
   path=Path(d)/NAME;path.write_text(json.dumps(doc,ensure_ascii=False),'utf8')
   sh('mkdir','-p','/sdcard/Download');cmd('push',str(path),'/sdcard/Download/'+NAME)
   # System's real document picker sees an actual file, not an injected URI.
   sh('am','broadcast','-a','android.intent.action.MEDIA_SCANNER_SCAN_FILE','-d','file:///sdcard/Download/'+NAME)
  menu('书架');tap('从文件导入',True);find('导入与接续',20);tap('外部 JSON 档案')
  node=same_picker_doc(NAME,8)
  if node is None:
   coords(picked(lambda n:saf(n) and any(x in n.get('content-desc','').lower() for x in ('show roots','open navigation','显示根目录','打开导航','显示位置')),'Picker roots absent'))
   coords(picked(lambda n:saf(n) and n.get('text','').strip().lower() in ('downloads','下载','下载内容'),'Downloads location absent'))
   node=same_picker_doc(NAME,8)
  assert node is not None and node.get('text')==NAME
  provider_control=select_exact_file(NAME,allow_internal_storage_control=True)
 find('核对即将导入的世界',26);find(TITLE,18);find('未导入',18,True);snap('29-external-verified-preview')
 tap('确认导入并继续');find('剧情互动',32);find('接续档案',20,True,True)
 snap('29-imported-continuation-no-new-opening')
 reader_end();tap('历史档案',True,True)
 find('导入历史档案',20);find(ORIGINAL,20,True);find(SUMMARY,20,True)
 find('该档案条目没有原文',20,True);snap('29-archive-exact-original-summary-missing')
 tap('返回场景');reader_end()
 # Exact new folded picker label: avoid clicking the noninteractive prose
 # '原档待选择尚未执行' which happens to share its prefix.
 choice_link=locate(lambda t:next((n for n in t.iter('node') if n.get('text')=='原档待选 1 项' and n.get('enabled')=='true'),None),'exact pending option link',20,True)
 coords(choice_link);find('原档中未执行的选择',20)
 option=locate(lambda t:next((n for n in t.iter('node') if n.get('text')=='询问周样的意见。' and n.get('enabled')=='true'),None),'exact archived option on choice sheet',18,True)
 coords(option)
 # Selecting a previous option merely fills draft; no automatic execution.
 edit=locate(lambda t:next((n for n in t.iter('node') if n.get('class')=='android.widget.EditText' and n.get('text')=='询问周样的意见。'),None),'actual pending choice draft',18)
 find('原档待选 1 项',18,True);snap('29-original-choice-not-executed')
 tap('系统');find('示例计分板',20,True);find('系统绑定余额',20,True)
 find('兑换一份示例手册',20,True);confirm_button('确认兑换');find('实际消耗',18,True)
 confirm_button('确认兑换')
 find('已结算领域记录',20,True);snap('29-actual-domain-exchange')
 tap('剧情互动');archive('背包');find('原档随身物品',20,True);find('示例手册',20,True)
 find('未知（不按零计算）',20,True);snap('29-domain-owned-and-unknown')
 tap('返回剧情');reader_end();tap('历史档案',True);find(ORIGINAL,20,True)
 tap('返回场景')
 if provider_control=='internal_storage_control':
  print('PASS CONTROL ONLY: external Internal Storage/Download exact file, real preview/confirm, archive and domain exchange.',flush=True)
  raise AssertionError('Downloads picker unresolved; external Internal Storage actual import/domain flow passed separately')
 print('PASS: actual external JSON import preview/confirm, original/summary/missing archive, pending option draft only, true domain exchange/unknown and original history after settlement.',flush=True)
if __name__=='__main__':
 try:run()
 except BaseException:
  try:art.joinpath('29-portable-failure.png').write_bytes(cmd('exec-out','screencap','-p'));art.joinpath('29-portable-failure.xml').write_bytes(ET.tostring(state(),encoding='utf-8'))
  except Exception:pass
  raise
