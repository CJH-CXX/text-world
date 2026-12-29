"""Test-only local dispatcher, real synthetic worlds; no network/model/personal data."""
import contextlib, json, os, sys, tempfile
from pathlib import Path

repo=Path(os.environ['TW_SOURCE']).resolve()
sys.path[:0]=[str(repo/'mobile_integration/assets'),str(repo),str(repo/'lite_engine')]
import mobile,lite
assert Path(mobile.__file__).is_relative_to(repo)
def locked(event,args):
    if event in ('socket.connect','socket.getaddrinfo'):raise AssertionError('Network disabled')
sys.addaudithook(locked)
def emit(row):print(json.dumps(row,ensure_ascii=False),flush=True)
with tempfile.TemporaryDirectory() as d:
    def offline(op,**kwargs):return mobile.handle(dict(root=d,op=op,**kwargs))
    def create(family,subgenre,title,name,system):
        conf=dict(family=family,subgenre=subgenre,title=title,system=system,character={'name':name},seed=42)
        preview=offline('preview',config=conf,source='合成档案测试')
        return offline('create',mode='ultra',token=preview['token'])['id']
    first=create('东方仙侠','宗门收徒','松风门','顾南',True)
    other=create('都市脑洞','穿书反派','明天见','苏言',False)
    def ledger():
        result={}
        for world in (first,other):
            with contextlib.closing(lite.LiteWorld(Path(d)/(world+'.sqlite'),offline=True)) as w:
                result[world]=w.kernel.records()
        return result
    before=ledger()
    for raw in sys.stdin:
        env=json.loads(raw)
        if env.get('close'):
            assert before==ledger()
            emit(dict(ledger_equal=True,provider_calls=0,worlds=2))
            break
        q=env['args']
        assert not q.get('online') and 'key' not in q and 'root' not in q
        assert q['op'] in ('catalog','shelf','read','advisor_history','advisor_status','episode_settings','usage','budget_settings','history'),q['op']
        if q.get('id') is not None:assert q['id'] in (first,other)
        if q['op']=='shelf':
            result=offline('shelf');result['worlds'].sort(key=lambda x:0 if x['id']==first else 1)
            result={'ok':True,'data':result}
        else:
            q['root']=d;result=json.loads(mobile.dispatch(json.dumps(q,ensure_ascii=False)))
        assert before==ledger()
        emit(dict(result=result,wire=0))
