"""V2 real Android reader acceptance, all data synthetic and offline."""
from device_flow import snap,state,sh,query,cmd,art
from v022_device_flow import coords
from v027_device_flow import locate,find,tap,menu,clock,keyboard
import re,time,xml.etree.ElementTree as ET
NAV=('剧情互动','系统','世界意识')
def nav_node(tree,name):
 return next((n for n in tree.iter('node') if n.get('content-desc')==name and
              n.get('class')=='android.widget.ImageButton' and n.get('enabled')=='true'),None)
def nav_contract(has_system,active='剧情互动'):
 tree=state();expected=NAV if has_system else (NAV[0],NAV[2]);actual=[nav_node(tree,n) for n in expected]
 assert all(n is not None for n in actual),('Missing exact accessible Icon tab',expected)
 assert all(n.get('text','')=='' for n in actual),'Bottom navigation displayed text labels'
 assert sum(n.get('selected')=='true' for n in actual)==1
 assert nav_node(tree,active).get('selected')=='true'
 if not has_system:assert nav_node(tree,'系统') is None
 for node in actual:
  x,y,X,Y=map(int,re.findall(r'\d+',node.get('bounds','')))
  assert X-x>=48 and Y-y>=48,('undersized tab',node.get('bounds'))
def reader_end():
 coords(locate(lambda t:nav_node(t,'剧情互动'),'real reader icon',20))
 time.sleep(.25)
def archive_tab(name):
 coords(locate(lambda t:next((n for n in t.iter('node') if n.get('text')==name and n.get('clickable')=='true'),None),'archive tab '+name,20))
 locate(lambda t:next((n for n in t.iter('node') if n.get('text')==name and n.get('selected')=='true'),None),'selected archive tab '+name,20)
def archive(name):
 coords(locate(lambda t:next((n for n in t.iter('node') if n.get('content-desc')=='人物与世界档案'),None),'actual archive toolbar',20))
 archive_tab(name)
def editor_input(value):
 field=locate(lambda t:next((n for n in t.iter('node') if n.get('class')=='android.widget.EditText'),None),'native editor field')
 coords(field);sh('input','keyevent','123')
 # Existing text must remain editable without inventing a new proposal.
 for _ in value[0]:sh('input','keyevent','67')
 sh('input','text',value[1]);time.sleep(.25)
 if 'mInputShown=true' in sh('dumpsys','input_method').decode(errors='replace'):sh('input','keyevent','4')
def author_lifecycle():
 old=panel_time()
 tap('世界意识');nav_contract(True,'世界意识')
 for section in ('自由讨论','世界设定','变更记录'):find(section,18)
 assert query(state(),'一起完善这个世界')
 snap('v2-advisor-discussion')
 tap('世界设定');find('正式设定',18);tap('叙事方向')
 editor_input(('', 'QuietSceneFixture'));tap('预览设定')
 find('讨论中的提案',20);find('QuietSceneFixture',20,True);find('采纳设定',20,True)
 # Draft must not change time; prove preview remains pending on a real round trip.
 tap('剧情互动');assert panel_time()==old
 tap('世界意识');tap('世界设定');find('讨论中的提案',20,True)
 tap('修改提案',True);editor_input(('QuietSceneFixture','QuietSceneRevised'));tap('预览设定')
 find('QuietSceneRevised',18,True);tap('采纳设定',True);find('正式设定',20,True)
 snap('28-07-confirmed-editor')
 tap('变更记录');find('QuietSceneRevised',20,True);tap('撤销此项',True)
 find('撤销此项？',18);tap('撤销此项')
 find('已撤销',18,True);snap('28-08-undone-editor')
 tap('剧情互动');assert panel_time()==old,'Author settings changed the historical world clock'
def rows(tree,mode,words=()):
 return [n for n in tree.iter('node') if re.match(r'^[A-Z0-9]+，.+，'+mode+'$',n.get('content-desc',''))
         and '需确认' not in n.get('content-desc','') and (not words or any(x in n.get('content-desc','') for x in words))]
def choice(mode,words=(),excluded=()):
 # Always scan upward from the real action footer, never from old prose.
 # After selecting a row StoryFlow rebuilds the weighted layout; its scroll
 # offset can otherwise land in the historical opening while choices are below.
 reader_end()
 for attempt in range(8):
  tree=state()
  more=next((n for n in tree.iter('node') if n.get('text')=='更多行动'),None)
  if more is not None and attempt>0:
   coords(more);reader_end();time.sleep(.4)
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
   if query(tree,'下一步') and sig in seen:break
   seen.add(sig)
   from v027_device_flow import swipe
   if not swipe(tree,True):break
   time.sleep(.5)
  reader_end()
 raise AssertionError('No actual ordinary current choice '+mode+' '+str(words)+' excluding '+str(excluded))
def label(node):return node.get('content-desc').split('，',1)[1].rsplit('，',1)[0]
def wait_settled():
 # Reader intentionally hides clocks/debug stats by default. Wait for the
 # actual operation to release its stop control; verify the resulting bubble
 # and independent current world time through the explicit state screen.
 return locate(lambda t:t if not query(t,'停止生成') and nav_node(t,'剧情互动') is not None else None,'real operation returned',24)

def panel_time():
 archive('世界')
 node=locate(lambda t:next((n for n in t.iter('node') if re.search(r'第\d+日\s+\d\d:\d\d',n.get('text',''))),None),'actual world-time state',18,True)
 value=node.get('text','');tap('返回剧情');return value
def quiet(tree):
 alltext='\n'.join(n.get('text','') for n in tree.iter('node'))
 assert '小说化表达 ·' not in alltext and '稀有度未评定' not in alltext and '程序筛选的小说表达' not in alltext,alltext[:1300]
 assert not query(tree,'当前已知详情'), 'expanded full catalogue was not requested'
def show_choices():
 reader_end()
 node=query(state(),'显示行动建议')
 if node:coords(node[0])
 find('下一步',20,True)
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
 find('系统商城',20,True);tap('剧情互动');archive('技能')
 find('药草知识',20,True);snap('28-02b-actual-study-unlocked')
 tap('返回剧情')
def run():
 find('从哪里开始',20);tap('发现题材');tap('宗门收徒')
 tap('选择世界题材',True);find('下滑关闭选择面板',18);find('88 种原型',12);snap('28-00-genre-sheet')
 tap('确定 · 宗门收徒');tap('下一步 · 角色设定',True);tap('预览开篇',True);tap('确认进入')
 nav_contract(True);snap('v2-nav-reader')
 # The folded row is an actual claimable gift; only unfolding reveals its button.
 find('新手礼包 · 可领取',25,True,True);snap('28-01-gift-available')
 tap('新手礼包 · 可领取',True,True);tap('领取奖励',True,True)
 delta=find('贡献点 +2',25,True,True)
 assert all(x in (delta.get('text','')+' '+delta.get('content-desc','')) for x in ('食物 +2','药草 +2','水 +2')),'Starter receipt must be actual ledger delta'
 coords(delta);find('已结算领取',20,True,True);snap('28-02-gift-receipt')
 tap('系统');nav_contract(True,'系统')
 find('已领取 · 奖励 2 贡献点',20,True)
 tap('剧情互动')
 actual_shop()
 keyboard()
 # Ordinary current choice sends directly: no blanket confirmation.
 old=panel_time();show_choices()
 first=choice('执行',('取水','取食物','收集药草','采集药草'))
 words=label(first);coords(first)
 result=wait_settled()
 assert not query(result,'确认这项行动') and not query(result,'执行行动')
 quiet(result);snap('28-03-direct-action-no-confirm')
 find(words,20,True,True)
 assert panel_time()!=old,'ordinary selected action did not change the actual displayed world time'
 # Explicit multi-selection is previewed and bound to actual current terms.
 old=panel_time();show_choices();tap('多选',True)
 first=choice('未选',('收集药草','采集药草','与许清商议','协作'));one=label(first);coords(first)
 # A non-conflicting second CURRENT ordinary action may be a real
 # conversation or job rather than another material stock. Never demand
 # that a particular guessed resource exists. Server still performs the
 # exact ordered action+resource conflict preview.
 second=choice('未选',('取水','取食物'),excluded=(one,));two=label(second);assert one!=two;coords(second)
 reader_end();tap('执行 2 项',True);find('确认 2 项行动',20);snap('28-04-confirm-plan')
 tap('执行计划');result=wait_settled();quiet(result)
 bubble=find('行动计划',24,True,True);text=bubble.get('text','') or bubble.get('content-desc','')
 assert one in text and two in text,(one,two,text[:500])
 snap('28-05-multi-actual-bubble')
 assert panel_time()!=old,'selected plan did not change displayed world time'
 # Complete current state is still available on demand, not repeated in prose.
 archive('人物');find('人物档案',20);snap('28-06-state-on-demand')
 own_person=locate(lambda t:next((n for n in t.iter('node') if n.get('content-desc','').endswith('，展开详情') and n.get('clickable')=='true'),None),'actual character detail row',20,True)
 coords(own_person);find('收起详情',20,True)
 archive_tab('背包');find('随身物品',20);assert not query(state(),'人物档案')
 archive_tab('技能');find('药草知识',20,True);assert not query(state(),'随身物品')
 archive_tab('组织');find('初建宗门',20,True)
 archive_tab('世界');find('世界时间',20);snap('v2-categorized-archive')
 tap('返回剧情')
 author_lifecycle()
 tap('剧情互动');find('行动计划',22,True,True)
 sh('am','force-stop','com.lumen.textworld.next');sh('am','start','-n','com.lumen.textworld.next/com.lumen.textworld.MainActivity')
 find('剧情互动',22);find('行动计划',22,True,True);quiet(state());snap('28-09-read-reloaded-quiet')
 menu('设置');tap('叙事风格与篇幅',True);find('写作风格与篇幅',20)
 find('正文文风，轻松日常',20,True);tap('正文文风，轻松日常',True)
 find('正文文风，轻松日常，已选',18);tap('保存偏好',True)
 tap('叙事风格与篇幅',True);find('正文文风，轻松日常，已选',18,True)
 snap('28-10-style-persisted');tap('完成',True)
 tap('外观与配色',True);find('浅色，选择此预设',16,True);tap('浅色，选择此预设',True)
 tap('保存并应用配色',True);find('浅色，已选择预览',22,True);snap('28-11-light-theme')
 sh('am','force-stop','com.lumen.textworld.next');sh('am','start','-n','com.lumen.textworld.next/com.lumen.textworld.MainActivity')
 find('剧情互动',22);menu('设置');find('外观与配色 · 浅色',18,True);find('检查更新',20,True);snap('28-12-theme-persisted-update-ui')
 print('PASS: V2 real Android icon navigation, gift/receipt, funded shop study, actual IME, ordinary single action, scoped multi-action plan, categorized archive, three author pages/preview/adopt/rollback without advancing clock, restart, style and theme. Offline only.',flush=True)
if __name__=='__main__':
 try:run()
 except BaseException:
  try:
   art.joinpath('28-failure.png').write_bytes(cmd('exec-out','screencap','-p'))
   art.joinpath('28-failure.xml').write_bytes(ET.tostring(state(),encoding='utf-8'))
  except Exception:pass
  raise
