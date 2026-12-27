"""Short actual offline Android v0.2.5 smoke. No network, paid models, SAF picker or external install."""
from device_flow import tap,find,snap,state,sh,query
from v022_device_flow import coords
import re,time
def menu(item):tap('打开侧边栏');tap(item)
def first_action():
 for _ in range(15):
  t=state()
  n=next((n for n in t.iter('node') if re.match(r'^[A-Z]，.+，未选$',n.get('content-desc',''))),None)
  if n is not None:return n
  sh('input','swipe','245','645','245','270','300');time.sleep(.5)
 raise AssertionError('No actual currently selectable action')
def run():
 find('从哪里开始',20);tap('发现题材');tap('宗门收徒');tap('下一步 · 角色设定',True);tap('预览开篇',True);tap('确认进入')
 find('系统绑定完成',22,True);find('新手礼包',12,True);tap('领取新手礼包',True)
 find('已结算领取',20,True);snap('01-gift-receipt')
 tap('显示行动建议',True);choice=first_action();label=choice.get('content-desc').split('，',1)[1].rsplit('，',1)[0]
 coords(choice);tap('确认行动');tap('执行');find(label,20,True);snap('02-settled-user-message')
 tap('世界意识');find('修改世界或剧情',20,True);tap('修改世界或剧情');tap('后续叙事方向')
 edit=next(n for n in state().iter('node') if n.get('class')=='android.widget.EditText')
 coords(edit);sh('input','text','QuietSceneFixture');tap('预览');find('确认应用这项变更',18);tap('确认应用')
 find('QuietSceneFixture',20,True);snap('03-confirmed-editor')
 tap('撤销此项',True);tap('撤销');find('已撤销',18,True);snap('04-undone-editor')
 tap('剧情互动');find(label,16,True);snap('05-return-to-message')
 menu('书架');tap('管理宗门收徒世界',True);tap('移入回收站');tap('移入回收站');find('回收站',20,True);snap('06-recycle-bin')
 tap('恢复宗门收徒世界',True);find('宗门收徒世界',20,True);tap('宗门收徒世界')
 find('剧情互动',16);sh('am','force-stop','com.lumen.textworld.next');sh('am','start','-n','com.lumen.textworld.next/com.lumen.textworld.MainActivity')
 find('剧情互动',22);find(label,20,True);snap('07-reloaded-message')
 menu('设置');find('检查更新',20,True);snap('08-update-ui')
 print('PASS: actual APK install, true gift receipt, legal settled action/message preserved across pages, explicit author edit and undo, soft archive/restore, restart, update controls. No paid online request.',flush=True)
if __name__=='__main__':run()

