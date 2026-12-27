"""V027 actual Android UI: cards, history, IME, real action. No paid API."""
from device_flow import snap,state,sh,query,cmd,art
from v022_device_flow import coords
import re,time,xml.etree.ElementTree as ET
def bounds(n):return tuple(map(int,re.findall(r'\d+',n.get('bounds',''))))
def swipe(tree,earlier):
 views=[n for n in tree.iter('node') if n.get('class')=='android.widget.ScrollView' and n.get('scrollable')=='true']
 if not views:return False
 view=max(views,key=lambda n:(bounds(n)[3]-bounds(n)[1])*(bounds(n)[2]-bounds(n)[0]))
 x,y,X,Y=bounds(view);a=y+int((Y-y)*.23);b=y+int((Y-y)*.8)
 sh('input','swipe',str((x+X)//2),str(a if earlier else b),str((x+X)//2),str(b if earlier else a),'330')
 return True
def locate(predicate,why,steps=18,scroll=False,earlier=False):
 last=None;stuck=0;direction=earlier
 for _ in range(steps):
  tree=state();found=predicate(tree)
  if found is not None:return found
  if scroll:
   signature=tuple((n.get('bounds'),n.get('text'),n.get('content-desc')) for n in tree.iter('node') if n.get('text') or n.get('content-desc'))
   stuck=stuck+1 if signature==last else 0
   if stuck>=1:direction=not direction;stuck=0
   last=signature;swipe(tree,direction)
  time.sleep(.5)
 raise AssertionError('Not visible: '+why+'; '+str([n.get('text') for n in tree.iter('node') if n.get('text')])[:1400])
def find(label,steps=18,scroll=False,earlier=False):
 return locate(lambda tree:next(iter(query(tree,label)),None),label,steps,scroll,earlier)
def tap(label,scroll=False,earlier=False):coords(find(label,18,scroll,earlier))
def menu(item):tap('打开侧边栏');tap(item)
def action():
 return locate(lambda t:next((n for n in t.iter('node') if re.match(r'^[A-Z]，.+，未选$',n.get('content-desc',''))),None),'actual current unselected action',18,True)
def clock(t):return next((re.search(r'第 \d+ 天\s+\d\d:\d\d',n.get('text','')).group() for n in t.iter('node') if re.search(r'第 \d+ 天\s+\d\d:\d\d',n.get('text',''))),None)
def keyboard():
 sh('settings','put','secure','show_ime_with_hard_keyboard','1')
 edit=locate(lambda t:next((n for n in t.iter('node') if n.get('class')=='android.widget.EditText'),None),'player composer')
 coords(edit);sh('input','text','ImeFixture')
 # Keyboard has to actually be visible; merely hiding the bottom tabs is not enough.
 for _ in range(15):
  xml=state();dump=sh('dumpsys','input_method').decode(errors='replace')
  if 'mInputShown=true' in dump and not query(xml,'剧情互动') and not query(xml,'世界意识'):
   break
  time.sleep(.5)
 else:raise AssertionError('IME not actually visible or bottom game navigation still visible')
 find('ImeFixture');snap('00-ime-nav-hidden')
 sh('input','keyevent','4');find('剧情互动',18);find('ImeFixture',8);snap('01-ime-nav-restored')
 # Clear synthetic unsent draft without submitting any extra action.
 edit=locate(lambda t:next((n for n in t.iter('node') if n.get('class')=='android.widget.EditText'),None),'retained composer')
 coords(edit);sh('input','keyevent','123')
 for _ in range(len('ImeFixture')):sh('input','keyevent','67')
 sh('input','keyevent','4');find('剧情互动',18)
def run():
 find('从哪里开始',20);tap('发现题材');tap('宗门收徒')
 tap('选择世界题材',True);find('下滑关闭选择面板',18);find('88 种原型',12);snap('00-genre-sheet')
 tap('确定 · 宗门收徒');tap('下一步 · 角色设定',True);tap('预览开篇',True);tap('确认进入')
 find('领取新手礼包',22,True,True);snap('01-gift-available');tap('领取新手礼包',True,True)
 find('已结算领取',22,True,True);snap('02-gift-receipt')
 keyboard()
 old_clock=clock(state());assert old_clock
 tap('显示行动建议',True);first=action();first_label=first.get('content-desc').split('，',1)[1].rsplit('，',1)[0];coords(first)
 second=action();second_label=second.get('content-desc').split('，',1)[1].rsplit('，',1)[0];assert first_label!=second_label;coords(second)
 tap('确认行动',True);tap('执行')
 locate(lambda t:t if clock(t) and clock(t)!=old_clock and not query(t,'停止生成') else None,'world clock advanced and real request finished',25)
 bubble="已确认行动计划（按顺序逐项结算）"
 row=find(bubble,20,True,True);words=row.get('text','')
 assert first_label in words and second_label in words,(first_label,second_label,words)
 snap('03-grouped-action-bubble')
 find('当前已知详情',22,True);find('稀有度未评定',20,True);snap('03-actual-card-neutral-grade')
 tap('世界意识');find('修改世界或剧情',20,True);tap('修改世界或剧情',True);tap('后续叙事方向')
 edit=locate(lambda t:next((n for n in t.iter('node') if n.get('class')=='android.widget.EditText'),None),'editor field')
 coords(edit);sh('input','text','QuietSceneFixture');tap('预览');find('确认应用这项变更',18);tap('确认应用')
 find('QuietSceneFixture',20,True);snap('04-confirmed-editor')
 tap('撤销此项',True);tap('撤销');find('已撤销',18,True);snap('05-undone-editor')
 tap('剧情互动');find(bubble,18,True,True);snap('06-return-to-message')
 # Full shelf and real hard-delete are separately exercised on fresh QA app data.
 find('剧情互动',16);sh('am','force-stop','com.lumen.textworld.next');sh('am','start','-n','com.lumen.textworld.next/com.lumen.textworld.MainActivity')
 find('剧情互动',22);find(bubble,20,True,True);find('本回合详情 · 历史快照',24,True,True);snap('08-reloaded-message-and-card-history')
 menu('设置');tap('外观与配色',True);find('浅色，选择此预设',16,True);tap('浅色，选择此预设',True)
 tap('保存并应用配色',True);find('浅色，已选择预览',22,True);snap('09-light-theme')
 sh('am','force-stop','com.lumen.textworld.next');sh('am','start','-n','com.lumen.textworld.next/com.lumen.textworld.MainActivity')
 find('剧情互动',22);menu('设置');find('外观与配色 · 浅色',18,True);find('检查更新',20,True);snap('10-theme-persisted-update-ui')
 print('PASS: modern 88-genre sheet, real gift, actual IME hides/restores nav, multi-select one persisted bubble and real turn, editor confirm/undo, historical card snapshot/restart, theme persists, update UI. Offline only.',flush=True)
if __name__=='__main__':
 try:run()
 except BaseException:
  try:
   art.joinpath('00-failure.png').write_bytes(cmd('exec-out','screencap','-p'))
   art.joinpath('00-failure.xml').write_bytes(ET.tostring(state(),encoding='utf-8'))
  except Exception:pass
  raise
