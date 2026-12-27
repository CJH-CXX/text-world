"""Additional real offline Android UI coverage. Uses ONLY clean emulator synthetic saves."""
from device_flow import state,tap,find,sh,snap
import time,re

def picked(test,why,steps=20):
 for i in range(steps):
  for n in state().iter('node'):
   if test(n):return n
  time.sleep(.5)
 raise AssertionError(why)
def coords(n):
 x,y,X,Y=map(int,re.findall(r'\d+',n.get('bounds')));sh('input','tap',str((x+X)//2),str((y+Y)//2))
def select_doc(prefix):
 # Real Android 30 UI shows a focusable, non-clickable item_root under RecyclerView.
 # Do not climb to the entire screen when the row itself has no clickable flag.
 tree=state();view=next((n for n in tree.iter('node') if saf(n) and n.get('content-desc')=='List view'),None)
 if view is not None:coords(view);time.sleep(.8)
 for attempt in range(4):
  tree=state();matches=[n for n in tree.iter('node') if saf(n) and n.get('text','').startswith(prefix)]
  if not matches:
   if any(n.get('package')=='com.lumen.textworld.next' and n.get('text')=='剧情互动' for n in tree.iter('node')):return
   time.sleep(1);continue
  if len(matches)!=1:raise AssertionError('Ambiguous synthetic backup filename')
  node=matches[0];parents={kid:par for par in tree.iter('node') for kid in par};candidate=node
  while candidate is not None and not candidate.get('resource-id','').endswith(':id/item_root'):
   candidate=parents.get(candidate)
  if candidate is None or not saf(candidate) or candidate.get('enabled')!='true':
   raise AssertionError('Exact DocumentsUI item_root missing')
  print('Selecting actual synthetic document item_root',candidate.get('bounds'),flush=True)
  coords(candidate);time.sleep(1)
  after=state()
  if any(n.get('package')=='com.lumen.textworld.next' and n.get('text')=='剧情互动' for n in after.iter('node')):return
  confirm=next((n for n in after.iter('node') if saf(n) and n.get('text','').strip().lower() in ('open','打开','開啟','select','选择','選取') and n.get('enabled')=='true'),None)
  if confirm is not None:coords(confirm);time.sleep(1)
 snap('07-picker-followup')
def exact(v):
 return picked(lambda n:n.get('text')==v,'Missing '+v)
def scroll_top():
 for _ in range(5):sh('input','swipe','200','225','200','665','220')
def inapp(t):
 return {n.get('text') for n in t.iter('node') if n.get('package')=='com.lumen.textworld.next'}
def go_back():sh('input','keyevent','4');time.sleep(.7)
def saf(n):
 return 'documentsui' in n.get('package','') and n.get('bounds')
def menu(item):
 tap('打开侧边栏');tap(item)
def same_picker_doc(prefix,steps=3):
 for i in range(steps):
  for n in state().iter('node'):
   if saf(n) and n.get('text','').startswith(prefix):return n
  time.sleep(.6)
 return None
def test():
 # device_flow.run left the real save on its status panel.
 tap('返回剧情');tap('世界意识');find('只读建议');snap('06-world-advisor')
 tap('剧情互动');tap('状态、关系与背包');coords(find('导出本世界备份',26,True));tap('选择位置')
 name=picked(lambda n:saf(n) and n.get('class')=='android.widget.EditText' and n.get('text','').startswith('textworld-'),'No export name in system picker').get('text')
 prefix=re.match(r'textworld-[0-9a-f]{8}',name).group()
 coords(picked(lambda n:saf(n) and n.get('text','').strip().lower() in ('save','保存','儲存'),'System Save button not found'))
 find('返回剧情',24);tap('返回剧情');menu('书架');tap('从文件导入世界',True);tap('选择文件')
 node=same_picker_doc(prefix)
 if node is None:
  coords(picked(lambda n:saf(n) and any(v in n.get('content-desc','').lower() for v in ('show roots','open navigation','显示根目录','打开导航','显示位置')),'No picker navigation'))
  coords(picked(lambda n:saf(n) and n.get('text','').strip().lower() in ('downloads','下载','下载内容'),'No Downloads location'))
  node=same_picker_doc(prefix,8)
 if node is None:raise AssertionError('Expected THIS exported synthetic file: '+prefix)
 select_doc(prefix);find('剧情互动',28);find('02:00',24);snap('07-imported-world')
 menu('书架');find('宗门收徒世界',20)
 assert len([n for n in state().iter('node') if n.get('text')=='宗门收徒世界'])==2,'Import must create an additional save'
 menu('发现题材');tap('人工智能',True);tap('下一步 · 角色设定',True);tap('预览开篇',True);tap('确认进入');find('剧情互动',24)
 labels=inapp(state());assert '世界意识' in labels and '剧情互动' in labels and '系统' not in labels,'Non-system worlds must not get 系统 nav'
 snap('08-world-without-system');menu('设置');find('预算与用量',24,True);find('填 0 表示不限额',24,True);snap('09-budget')
 print('PASS: two/three game tabs, read-only advisor, SAF save and independent import, budget with no provider key.',flush=True)
if __name__=='__main__':test()
