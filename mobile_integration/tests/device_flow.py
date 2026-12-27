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
def query(t,s):return [n for n in t.iter('node') if s in n.get('text','') and n.get('bounds')]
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
def bottom():sh('input','swipe','230','690','230','260','400')
try:
 find('走进故事',20);snap('01-discover');tap('进入设定 · 宗门收徒',True)
 tap('预览开篇',True);tap('确认进入');find('系统 · 任务与兑换',15,True);snap('02-reader')
 tap('就地取水',True);find('系统 · 任务与兑换',15,True);tap('系统 · 任务与兑换');find('领取奖励',8,True);tap('领取奖励',True);find('兑换一份',10,True);tap('兑换一份',True);snap('03-system')
 sh('am','force-stop','com.lumen.textworld');sh('am','start','-n','com.lumen.textworld/.MainActivity');find('走进故事',18);tap('我的世界');find('宗门收徒世界',15);tap('宗门收徒世界');find('系统 · 任务与兑换',15,True);snap('04-reload');tap('切换到真实 · 独立 NPC',True);find('真实世界',14);snap('05-independent-mode');print('PASS: android launch, JNI, create, real turn, quest, exchange, process death, reload',flush=True)
except BaseException:
 art.joinpath('failure.png').write_bytes(cmd('exec-out','screencap','-p'));art.joinpath('logcat-failure.txt').write_bytes(cmd('logcat','-d','-t','400'));raise
