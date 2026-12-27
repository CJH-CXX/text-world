"""Actual V032 mobile.handle and synthetic M9 practice fixtures, no model."""
from pathlib import Path
from contextlib import closing
import json,sys,tempfile,uuid
base=Path(sys.argv[1]).resolve();out=Path(sys.argv[2]);sys.path[:0]=[str(base/'mobile_integration/assets'),str(base),str(base/'lite_engine')]
from genesis_system import propose,initialize
from performance import FastWorld,FastKernel
from engine import civilization
from world_backup import export_world,import_world
import mobile

def scenario(root,family,subgenre,materials=4,paid=False,event=False,cancel=False):
    wid=uuid.uuid4().hex
    m=propose(subgenre,{'family':family,'subgenre':subgenre,'seed':4,'system':False})
    sc=m['scenario'];c=sc['civilization'];place=sc['world_state']['positions']['a']
    other=next(k for k in sc['world_state']['places'] if k!=place)
    for a in sc['actors']:
        if a!='a':sc['world_state']['positions'][a]=other
    courses=c.get('progression',{}).get('courses',{});topic=next(iter(courses),None);resource=None
    if topic:
        resource=next(iter(courses[topic]['input']));c['knowledge'].setdefault('a',{})[topic]=180
        c['inventories']['a'][resource]=materials
    path=root/(wid+'.sqlite')
    with closing(FastWorld(path,mode='multi',offline=True)) as w:
        initialize(w,m,confirmed=True)
        if paid:w.step('a',{'kind':'civ_practice','topic':topic},expected_revision=w.kernel.revision())
        if event:w.kernel.schedule(w.view('a')['time'],'a','合成来客有需要玩家亲自决定的事。')
    def q(op,**kwargs):return mobile.handle(dict(op=op,root=str(root),id=wid,**kwargs))
    before=q('read');rev=before['revision']
    if not topic:
        assert before['practice_goals']==[]
        try:q('practice_goal_preview',revision=rev,topic='imagined_rank')
        except ValueError:pass
        else:raise AssertionError('ordinary world fabricated practice')
        return {'before':before}
    def stock():
        mobile.WORLD_POOL.evict(path)
        with closing(FastWorld(path,offline=True)) as w:return w.view('a')['civilization']['inventory'].get(resource,0)
    initial=stock();p=q('practice_goal_preview',revision=rev,topic=topic,online=True,key='invalid-test-only')
    assert q('read')['revision']==rev and stock()==initial and p['goal'] in before['practice_goals']
    def denied(**kwargs):
        try:q('act',**kwargs)
        except ValueError:pass
        else:raise AssertionError('unsafe goal accepted')
        assert q('read')['revision']==rev and stock()==initial
    denied(revision=rev,practice_goal_token=p['token'])
    denied(revision=rev,practice_goal_token='0'*32,confirmed=True)
    denied(revision=rev,practice_goal_token=p['token'],confirmed=True,say='other')
    denied(revision=rev+1,practice_goal_token=p['token'],confirmed=True)
    if paid:
        old=p;p=q('practice_goal_preview',revision=rev)
        denied(revision=rev,practice_goal_token=old['token'],confirmed=True)
    if cancel:
        flag=[False]
        def sink(raw):
            e=json.loads(raw)
            if e.get('stage')=='committed':flag[0]=True
        after=mobile.handle({'op':'act','root':str(root),'id':wid,'revision':rev,'practice_goal_token':p['token'],'confirmed':True},events=mobile.RequestEvents(sink,lambda:flag[0]))
    else:after=q('act',revision=rev,practice_goal_token=p['token'],confirmed=True)
    final=stock();g=after['advance']['practice_goal']
    assert after['advance']['committed'] and g['new_sessions']<=p['goal']['max_new_sessions']
    assert initial-final<=p['goal']['max_materials'].get(resource,0)
    try:q('act',revision=rev,practice_goal_token=p['token'],confirmed=True)
    except ValueError:pass
    else:raise AssertionError('stale/reused token executed')
    assert stock()==final and q('read')['revision']==after['revision']
    restore=import_world(root,export_world(root,wid)['content'])['id']
    a=FastKernel(path);b=FastKernel(root/(restore+'.sqlite'))
    try:assert a.records()==b.records() and a.verify()==b.verify() and civilization.conservation(a.verify()['civilization'])['ok']
    finally:a.db.close();b.db.close()
    recovered=q('read');assert recovered['advance']['practice_goal']==g
    result={'before':before,'preview':p,'result':after,'recovered':recovered,'resource':resource,'initialStock':initial,'finalStock':final}
    if cancel:
        assert g['new_sessions']==1 and g['active'] and after['advance']['stop_reason']=='cancelled' and final==initial-1
        # Reopen and authorize a new token only for the now already-paid session.
        resumedBefore=q('read');resumed=q('practice_goal_preview',revision=resumedBefore['revision'])
        assert resumed['goal']['already_paid_session'] and resumed['goal']['max_new_sessions']==1
        settled=q('act',revision=resumedBefore['revision'],practice_goal_token=resumed['token'],confirmed=True)
        assert settled['advance']['practice_goal']['new_sessions']==1 and stock()==final-1
        result['resume']={'before':resumedBefore,'preview':resumed,'result':settled,'recovered':q('read')}
    mobile.WORLD_POOL.evict(path)
    return result
with tempfile.TemporaryDirectory(prefix='tw-stage-ui-fixtures-') as tmp:
    root=Path(tmp);output={
     'fresh':scenario(root,'东方仙侠','凡人修仙'),
     'paid':scenario(root,'东方仙侠','凡人修仙',paid=True),
     'sci':scenario(root,'科幻','科技发展',paid=True),
     'event':scenario(root,'东方仙侠','凡人修仙',event=True),
     'budget':scenario(root,'东方仙侠','凡人修仙',materials=1,paid=True),
     'cancel':scenario(root,'东方仙侠','凡人修仙',cancel=True),
     'urban':scenario(root,'都市日常','职场人生')}
    assert output['paid']['initialStock']==3 and output['paid']['finalStock']==2
    assert output['paid']['result']['advance']['practice_goal']['new_sessions']==1
    assert output['event']['result']['advance']['stop_reason']=='new_event' and output['event']['initialStock']==output['event']['finalStock']
    assert output['budget']['result']['advance']['stop_reason']=='resource_limit' and output['budget']['initialStock']==output['budget']['finalStock']==0
    assert mobile.handle({'root':str(root),'op':'usage'})['calls']==0
    out.write_text(json.dumps(output,ensure_ascii=False,indent=2),'utf-8')
    mobile.WORLD_POOL.close()
print('Actual V032 seven scenarios: fresh, paid resume, sci-fi, new event before spend, zero new materials, actual streamed stop/resume, ordinary urban absent. No model calls.')
