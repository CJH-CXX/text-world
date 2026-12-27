"""Real APK UI acceptance using UIAutomator/ADB; no mock responses, keys or local server."""
import subprocess as sp,os,time,re,sys,xml.etree.ElementTree as ET
from pathlib import Path
A=[os.environ['ADB'],'-P',os.environ.get('ANDROID_ADB_SERVER_PORT','5052'),'-s',os.environ['ANDROID_SERIAL']];art=Path('evidence')
def cmd(*x,tm=120):return sp.check_output([*A,*x],timeout=tm)
def sh(*x):return cmd('shell',*x)
def state():
 last=None
 for attempt in range(5):
  try:
   sh('uiautomator','dump','--compressed','/sdcard/tw-ui.xml'); b=cmd('exec-out','cat','/sdcard/tw-ui.xml');return ET.fromstring(b)
  except (sp.CalledProcessError,sp.TimeoutExpired,ET.ParseError) as e:last=e;time.sleep(2)
 raise last
def query(t,s):
 nodes=[n for n in t.iter('node') if n.get('bounds')]
 def labels(n):return (n.get('text',''),n.get('content-desc',''))
 return [n for n in nodes if s in labels(n)] or [n for n in nodes if any(s in text for text in labels(n))]
def find(s,steps=12,swipe=False):
 for i in range(steps):
  t=state();found=query(t,s)
  if found:return found[0]
  if swipe:sh('input','swipe','250','675','250','270','350')
  time.sleep(1)
 raise AssertionError('Not visible: '+s+'; '+str([n.get('text') for n in t.iter('node') if n.get('text')])[:900])
def tap(s,swipe=False):
 n=find(s,swipe=swipe);x,y,X,Y=map(int,re.findall(r'\d+',n.get('bounds')));sh('input','tap',str((x+X)//2),str((y+Y)//2))
def snap(name):print('VERIFIED',name,flush=True);art.joinpath(name+'.png').write_bytes(cmd('exec-out','screencap','-p'));art.joinpath(name+'.xml').write_bytes(ET.tostring(state(),encoding='utf-8'))
# Run only on the isolated CI install. Never clear an existing app's data.
def run():
 try:
  find('从哪里开始',20);tap('发现题材');find('宗门收徒');snap('01-discover');tap('宗门收徒')
  tap('下一步 · 角色设定',True);tap('预览开篇',True);tap('确认进入')
  find('显示行动建议',18,True);tap('显示行动建议',True);find('当前行动');find('世界意识');snap('02-reader')
  tap('就地取水',True);tap('确认行动');tap('再想想');tap('确认行动');tap('执行')
  find('02:00',18);tap('系统');find('领取奖励',10,True);tap('领取奖励',True)
  tap('兑换一份',True);tap('确认兑换');find('已领取',10,True);snap('03-system')
  sh('am','force-stop','com.lumen.textworld.next')
  sh('am','start','-n','com.lumen.textworld.next/com.lumen.textworld.MainActivity')
  find('宗门收徒世界',18);find('02:00');find('剧情互动');snap('04-reload')
  tap('状态、关系与背包');tap('切换到真实 · 独立 NPC',True);tap('确认切换')
  find('剧情互动');tap('状态、关系与背包');find('真实世界',14,True);snap('05-independent-mode')
  print('PASS: launch, JNI, create, cancel, real turn, quest, exchange, reload and mode',flush=True)
 except BaseException:
  art.joinpath('failure.png').write_bytes(cmd('exec-out','screencap','-p'));art.joinpath('logcat-failure.txt').write_bytes(cmd('logcat','-d','-t','400'));raise

if __name__=='__main__':run()
