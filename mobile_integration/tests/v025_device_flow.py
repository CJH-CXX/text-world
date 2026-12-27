"""Short actual offline Android v0.2.5 smoke. No network, paid models, SAF picker or external install."""
from device_flow import snap,state,sh,query,cmd,art
from v022_device_flow import coords
import re,time,xml.etree.ElementTree as ET

def bounds(n):return tuple(map(int,re.findall(r'\d+',n.get('bounds',''))))
def swipe(tree,earlier):
 # Use the actual visible reading viewport, never the fixed composer or nav bar.
 views=[n for n in tree.iter('node') if n.get('class')=='android.widget.ScrollView' and n.get('scrollable')=='true']
 if not views:
  return False
 view=max(views,key=lambda n:(bounds(n)[3]-bounds(n)[1])*(bounds(n)[2]-bounds(n)[0]))
 x,y,X,Y=bounds(view);a=y+int((Y-y)*.23);b=y+int((Y-y)*.8)
 sh('input','swipe',str((x+X)//2),str(a if earlier else b),str((x+X)//2),str(b if earlier else a),'330')
 return True

def locate(predicate,why,steps=18,scroll=False,earlier=False):
 # Both directions: readers initially focus the latest card, while options are below it.
 last=None;stuck=0;direction=earlier
 for _ in range(steps):
  tree=state();found=predicate(tree)
  if found is not None:return found
  if scroll:
   signature=tuple((n.get('bounds'),n.get('text'),n.get('content-desc')) for n in tree.iter('node') if n.get('text') or n.get('content-desc'))
   stuck=stuck+1 if signature==last else 0
   if stuck>=1:direction=not direction;stuck=0
   last=signature
   swipe(tree,direction)
  time.sleep(.5)
 raise AssertionError('Not visible: '+why+'; '+str([n.get('text') for n in tree.iter('node') if n.get('text')])[:1200])

def find(label,steps=18,scroll=False,earlier=False):
 return locate(lambda tree:next(iter(query(tree,label)),None),label,steps,scroll,earlier)
def tap(label,scroll=False,earlier=False):
 coords(find(label,18,scroll,earlier))
def menu(item):tap('打开侧边栏');tap(item)
def first_action():
 return locate(lambda t:next((n for n in t.iter('node') if re.match(r'^[A-Z]，.+，未选$',n.get('content-desc',''))),None),'actual currently selectable action',18,True)
def run():
 find('从哪里开始',20);tap('发现题材');tap('宗门收徒');tap('下一步 · 角色设定',True);tap('预览开篇',True);tap('确认进入')
 # The reader may focus the latest quest rather than the first binding card.
 # Require the actual available gift and its persisted receipt, not a particular scroll offset.
 find('领取新手礼包',22,True,True);snap('00-gift-available');tap('领取新手礼包',True,True)
 find('已结算领取',22,True,True);snap('01-gift-receipt')
 old_clock=locate(lambda t:next((n for n in t.iter('node') if re.search(r'第 \d+ 天\s+\d\d:\d\d',n.get('text',''))),None),'world clock').get('text')
 tap('显示行动建议',True);choice=first_action();label=choice.get('content-desc').split('，',1)[1].rsplit('，',1)[0]
 coords(choice);tap('确认行动',True);tap('执行')
 locate(lambda t:next((n for n in t.iter('node') if re.search(r'第 \d+ 天\s+\d\d:\d\d',n.get('text','')) and n.get('text')!=old_clock),None),'world clock advanced after a real action',22)
 find(label,20,True,True);snap('02-settled-user-message')
 tap('世界意识');find('修改世界或剧情',20,True);tap('修改世界或剧情',True);tap('后续叙事方向')
 edit=locate(lambda t:next((n for n in t.iter('node') if n.get('class')=='android.widget.EditText'),None),'editor field')
 coords(edit);sh('input','text','QuietSceneFixture');tap('预览');find('确认应用这项变更',18);tap('确认应用')
 find('QuietSceneFixture',20,True);snap('03-confirmed-editor')
 tap('撤销此项',True);tap('撤销');find('已撤销',18,True);snap('04-undone-editor')
 tap('剧情互动');find(label,18,True,True);snap('05-return-to-message')
 menu('书架');tap('管理宗门收徒世界',True);tap('移入回收站');tap('移入回收站');find('恢复宗门收徒世界',20,True);snap('06-recycle-bin')
 tap('恢复宗门收徒世界',True);find('管理宗门收徒世界',20,True);tap('宗门收徒世界',True)
 find('剧情互动',16);sh('am','force-stop','com.lumen.textworld.next');sh('am','start','-n','com.lumen.textworld.next/com.lumen.textworld.MainActivity')
 find('剧情互动',22);find(label,20,True,True);snap('07-reloaded-message')
 menu('设置');find('检查更新',20,True);snap('08-update-ui')
 print('PASS: actual APK install, true gift receipt, clock advanced by legal action/message preserved across pages, explicit author edit and undo, soft archive/restore, restart, update controls. No paid online request.',flush=True)
if __name__=='__main__':
 try:run()
 except BaseException:
  try:
   art.joinpath('00-failure.png').write_bytes(cmd('exec-out','screencap','-p'))
   art.joinpath('00-failure.xml').write_bytes(ET.tostring(state(),encoding='utf-8'))
  except Exception:pass
  raise
