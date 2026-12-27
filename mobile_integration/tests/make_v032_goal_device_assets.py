"""Synthetic native prep for actual device JNI testing; genuine M9 only."""
import sys,tempfile,json,uuid
from pathlib import Path
from contextlib import closing
base=Path(sys.argv[1]).resolve();out=Path(sys.argv[2]);out.mkdir(parents=True,exist_ok=True)
sys.path[:0]=[str(base/'mobile_integration/assets'),str(base),str(base/'lite_engine')]
from genesis_system import propose,initialize
from performance import FastWorld
from world_backup import export_world
def make(root,family,subgenre,name,paid=False,event=False):
    wid=uuid.uuid4().hex;m=propose(subgenre,{'family':family,'subgenre':subgenre,'seed':4,'system':False})
    sc=m['scenario'];c=sc['civilization'];place=sc['world_state']['positions']['a']
    other=next(k for k in sc['world_state']['places'] if k!=place)
    for a in sc['actors']:
        if a!='a':sc['world_state']['positions'][a]=other
    courses=c.get('progression',{}).get('courses',{});topic=next(iter(courses),None)
    if topic:
        resource=next(iter(courses[topic]['input']));c['inventories']['a'][resource]=4
        c['knowledge'].setdefault('a',{})[topic]=180
    with closing(FastWorld(root/(wid+'.sqlite'),mode='multi',offline=True)) as w:
        initialize(w,m,confirmed=True)
        if paid:w.step('a',{'kind':'civ_practice','topic':topic},expected_revision=w.kernel.revision())
        if event:w.kernel.schedule(w.view('a')['time'],'a','合成来客提出需要玩家决定的事件。')
    content=export_world(root,wid)['content'];(out/('qa-v032-'+name+'.json')).write_text(content,'utf-8')
with tempfile.TemporaryDirectory(prefix='tw-v032-device-assets-') as td:
    root=Path(td)
    make(root,'东方仙侠','凡人修仙','paid',paid=True)
    make(root,'科幻','科技发展','sci',paid=True)
    make(root,'东方仙侠','凡人修仙','event',event=True)
    make(root,'都市日常','职场人生','urban')
print('Four genuine synthetic V032 native backups generated; no provider or private world.')
