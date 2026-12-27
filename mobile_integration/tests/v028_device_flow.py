"""V028 real Android reader acceptance, all private data synthetic and offline."""
from device_flow import snap,state,sh,query,cmd,art
from v022_device_flow import coords
from v027_device_flow import locate,find,tap,menu,clock,keyboard
import re,time,xml.etree.ElementTree as ET
def rows(tree,mode,words=()):
 return [n for n in tree.iter('node') if re.match(r'^[A-Z0-9]+，.+，'+mode+'$',n.get('content-desc',''))
         and '需确认' not in n.get('content-desc','') and (not words or any(x in n.get('content-desc','') for x in words))]
def choice(mode,words=(),excluded=()):
 # Always scan upward from the real action footer, never from old prose.
 # After selecting a row StoryFlow rebuilds the weighted layout; its scroll
 # offset can otherwise land in the historical opening while choices are below.
 tap('回到阅读末尾')
 expanded=False
 for attempt in range(2):
  tree=state()
  more=next((n for n in tree.iter('node') if re.search(r'展开其余 \d+ 项',n.get('text',''))),None)
  if more is not None and not expanded:
   coords(more);expanded=True;tap('回到阅读末尾');time.sleep(.4)
  seen=set()
  for _ in range(14):
   tree=state()
   options=rows(tree,mode,words)
   for n in options:
    name=label(n)
    if name in excluded or (mode=='未选' and re.search(r'^(前往|休息|短暂等待|等待|醒来|继续赶路|继续休息)',name)):
     continue
    print('Actual current ordinary choice',name,n.get('bounds'),flush=True);return n
   sig=tuple((n.get('content-desc'),n.get('bounds')) for n in rows(tree,mode))
   if query(tree,'接下来') and sig in seen:break
   seen.add(sig)
   from v027_device_flow import swipe
   if not swipe(tree,True):break
   time.sleep(.5)
  tap('回到阅读末尾')
 raise AssertionError('No actual ordinary current choice '+mode+' '+str(words)+' excluding '+str(excluded))
def label(node):return node.get('content-desc').split('，',1)[1].rsplit('，',1)[0]
def wait_settled():
 # Reader intentionally hides clocks/debug stats by default. Wait for the
 # actual operation to release its stop control; verify the resulting bubble
 # and independent current world time through the explicit state screen.
 return locate(lambda t:t if not query(t,'停止生成') and query(t,'回到阅读末尾') else None,'real operation returned',24)
def panel_time():
 tap('状态、关系与背包')
 node=locate(lambda t:next((n for n in t.iter('node') if re.search(r'第\d+日\s+\d\d:\d\d',n.get('text',''))),None),'actual world-time state',18,True)
 value=node.get('text','');tap('返回剧情');return value
def quiet(tree):
 alltext='\n'.join(n.get('text','') for n in tree.iter('node'))
 assert '小说化表达 ·' not in alltext and '稀有度未评定' not in alltext and '程序筛选的小说表达' not in alltext,alltext[:1300]
 assert not query(tree,'当前已知详情'), 'expanded full catalogue was not requested'
def show_choices():
 tap('回到阅读末尾')
 node=query(state(),'显示行动建议')
 if node:coords(node[0])
 find('接下来',20,True)
def shop_button(product,verb):
 node=find(product,20,True)
 tree=state();nodes=list(tree.iter('node'))
 # Match the actual clickable button in the visible product row.
 matches=[n for n in nodes if n.get('text')==verb and n.get('class')=='android.widget.Button' and n.get('enabled')=='true']
 targets=[n for n in nodes if n.get('text')==product]
 if not targets:raise AssertionError('Actual product label not visible: '+product)
 parent={child:item for item in nodes for child in item}
 for target in targets:
  probe=target
  while probe in parent:
   probe=parent[probe]
   candidates=[n for n in probe.iter('node') if n in matches]
   if len(candidates)==1:
    button=candidates[0];box=tuple(map(int,re.findall(r'\d+',button.get('bounds',''))))
    assert box[2]-box[0]>=90,('Wrapped/undersized shop button',box)
    return button
   if len(candidates)>1:break
 # Compressed UIAutomator may flatten non-important containers; nearest
 # visible button is only accepted if the next confirmation names the exact product.
 def center(n):
  y,Y=tuple(map(int,re.findall(r'\d+',n.get('bounds',''))))[1::2];return (y+Y)/2
 if matches:
  button=min(matches,key=lambda n:min(abs(center(n)-center(t)) for t in targets))
  box=tuple(map(int,re.findall(r'\d+',button.get('bounds',''))))
  assert box[2]-box[0]>=90;return button
 raise AssertionError('Actual product action button missing: '+product+' '+verb)
def actual_shop():
 tap('系统');find('系统商城',22,True);find('功法与典籍',18,True)
 product='《百草识灵篇》'
 coords(shop_button(product,'兑换一份'));find('兑换 '+product,18)
 find('消耗 2 贡献点',12);snap('28-02a-shop-real-confirm')
 tap('确认兑换');find('随身可用',22,True)
 coords(shop_button(product,'研读'));find('确认研读 '+product,18);tap('确认研读')
 # Actual backend already asserts immutable funded SKU accounting and 420
 # knowledge unlock. The device checks the real resulting player panel.
 find('系统商城',20,True);tap('状态、关系与背包')
 find('药草知识',20,True);snap('28-02b-actual-study-unlocked')
 tap('返回剧情')
def run():
 find('从哪里开始',20);tap('发现题材');tap('宗门收徒')
 tap('选择世界题材',True);find('下滑关闭选择面板',18);find('88 种原型',12);snap('28-00-genre-sheet')
 tap('确定 · 宗门收徒');tap('下一步 · 角色设定',True);tap('预览开篇',True);tap('确认进入')
 find('领取新手礼包',25,True,True);snap('28-01-gift-available');tap('领取新手礼包',True,True)
 find('已结算领取',25,True,True);snap('28-02-gift-receipt')
 actual_shop()
 keyboard()
 # Ordinary current choice sends directly: no blanket confirmation.
 old=panel_time();show_choices()
 first=choice('执行',('就地取水','取食物','采集药草'))
 words=label(first);coords(first)
 result=wait_settled()
 assert not query(result,'确认这项行动') and not query(result,'执行行动')
 quiet(result);snap('28-03-direct-action-no-confirm')
 find(words,20,True,True)
 assert panel_time()!=old,'ordinary selected action did not change the actual displayed world time'
 # Explicit multi-selection is previewed and bound to actual current terms.
 old=panel_time();show_choices();tap('多选',True)
 first=choice('未选');one=label(first);coords(first)
 # A non-conflicting second CURRENT ordinary action may be a real
 # conversation or job rather than another material stock. Never demand
 # that a particular guessed resource exists. Server still performs the
 # exact ordered action+resource conflict preview.
 second=choice('未选',excluded=(one,));two=label(second);assert one!=two;coords(second)
 tap('回到阅读末尾');tap('执行 2 项',True);find('确认 2 项行动',20);snap('28-04-confirm-plan')
 tap('执行计划');result=wait_settled();quiet(result)
 bubble=find('行动计划',24,True,True);text=bubble.get('text','') or bubble.get('content-desc','')
 assert one in text and two in text,(one,two,text[:500])
 snap('28-05-multi-actual-bubble')
 assert panel_time()!=old,'selected plan did not change displayed world time'
 # Complete current state is still available on demand, not repeated in prose.
 tap('状态、关系与背包');find('人物、技能、物品及世界详情',20,True);snap('28-06-state-on-demand')
 tap('返回剧情')
 tap('世界意识');find('修改世界或剧情',20,True);tap('修改世界或剧情',True);tap('后续叙事方向')
 edit=locate(lambda t:next((n for n in t.iter('node') if n.get('class')=='android.widget.EditText'),None),'editor field')
 coords(edit);sh('input','text','QuietSceneFixture');tap('预览');find('确认应用这项变更',18);tap('确认应用')
 find('QuietSceneFixture',20,True);snap('28-07-confirmed-editor')
 tap('撤销此项',True);tap('撤销');find('已撤销',18,True);snap('28-08-undone-editor')
 tap('剧情互动');find('行动计划',22,True,True)
 sh('am','force-stop','com.lumen.textworld.next');sh('am','start','-n','com.lumen.textworld.next/com.lumen.textworld.MainActivity')
 find('剧情互动',22);find('行动计划',22,True,True);quiet(state());snap('28-09-read-reloaded-quiet')
 menu('设置');tap('叙事风格与篇幅',True);find('叙事个性化',20)
 tap('小说文风选择',True);find('轻松日常',12);tap('轻松日常',True);tap('确定 · 轻松日常')
 find('轻松日常',12,True);tap('保存叙事偏好',True)
 menu('设置');tap('叙事风格与篇幅',True);find('轻松日常',15,True)
 snap('28-10-style-persisted');tap('取消',True)
 tap('外观与配色',True);find('浅色，选择此预设',16,True);tap('浅色，选择此预设',True)
 tap('保存并应用配色',True);find('浅色，已选择预览',22,True);snap('28-11-light-theme')
 sh('am','force-stop','com.lumen.textworld.next');sh('am','start','-n','com.lumen.textworld.next/com.lumen.textworld.MainActivity')
 find('剧情互动',22);menu('设置');find('外观与配色 · 浅色',18,True);find('检查更新',20,True);snap('28-12-theme-persisted-update-ui')
 print('PASS: real modern genre, system gift/receipt, actual funded shop study, actual IME, ordinary single action without confirm, scoped confirmed plan, one bubble, quiet reader, explicit world detail, editor confirm/undo, restart, style and theme. Offline only.',flush=True)
if __name__=='__main__':
 try:run()
 except BaseException:
  try:
   art.joinpath('28-failure.png').write_bytes(cmd('exec-out','screencap','-p'))
   art.joinpath('28-failure.xml').write_bytes(ET.tostring(state(),encoding='utf-8'))
  except Exception:pass
  raise
