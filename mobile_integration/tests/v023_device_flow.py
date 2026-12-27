"""v0.2.3 real Android acceptance: no paid provider, synthetic drafts only."""
from device_flow import tap,find,snap,state,sh,query
from v022_device_flow import coords
def menu(title):tap('打开侧边栏');tap(title)
def test():
 tap('叙事篇幅与节奏',True)
 find('叙事篇幅与节奏');find('篇幅')
 spinner=next(n for n in state().iter('node') if n.get('class')=='android.widget.Spinner' and n.get('content-desc')=='篇幅');coords(spinner);tap('超长');tap('保存')
 menu('新建世界')
 tap('全部随机',True);tap('全部随机')
 find('选择题材',18,True);tap('下一步 · 角色设定',True)
 find('角色姓名',12,True);tap('随机角色姓名',True)
 # Random actions rerender the draft; all existing text remains editable.
 find('角色设定',18,True);tap('角色细节、剧情标签与运行设置',True) if query(state(),'角色细节、剧情标签与运行设置') else None
 tap('剧情标签',True)
 for tag in ('成长','群像'):
  node=find(tag)
  if node.get('checked')!='true':tap(tag)
 tap('完成')
 tap('随机年龄',True);find('角色设定',18,True)
 tap('预览开篇',True);find('确认进入',24);snap('10-random-preview')
 tap('确认进入');find('剧情互动',24);find('显示行动建议',20,True);snap('11-random-world')
 print('PASS: actual length preference dialog, full and per-field random candidates, two distinct tags, confirmed world, and deferred actions.',flush=True)
if __name__=='__main__':test()

