"""Actual synthetic V030 mobile bridge or V031 core config fixtures.

No live provider. V031 commit transport is not yet integrated in V030; only
the test wrapper adds an opaque fixture token and read-like response envelope.
All candidate, rule, cost, funding, actor and receipt fields are actual kernel
results, never invented success. Use a separate process for each version.
"""
from pathlib import Path
from contextlib import closing
import copy,hashlib,json,sys,tempfile,uuid
base=Path(sys.argv[1]).resolve();mode=sys.argv[2];out=Path(sys.argv[3])
sys.path[:0]=[str(base/'mobile_integration/assets'),str(base),str(base/'lite_engine'),str(base/'lite_engine/tests')]
from rule_config.tests.test_rule_config import author_v1,exchange,draw
from rule_config import inspect_sources,preview_rule
from lite import LiteWorld
from portable_engine import parse_portable,initialize_portable
import domain_ledger as domain

def encoded(x):return json.dumps(x,ensure_ascii=False,separators=(',',':'))
def sha(t):return hashlib.sha256(t.encode('utf-8')).hexdigest()
def fresh_id():return uuid.uuid4().hex

def input_draft(inspect):
    exact=next(x for x in inspect['sources'] if '每次消耗' in x['description'])
    d=exchange(source_id=exact['id'])
    return d,exact

def v030(root):
    import mobile
    def q(op,**kw):return mobile.handle({'op':op,'root':str(root),**kw})
    raw=encoded(author_v1())
    p=q('portable_preview',kind='external_json',format='json',source_digest=sha(raw),content=raw,online=False)
    assert p['can_confirm']
    world=q('portable_confirm',token=p['token'],source_digest=sha(raw),confirmed=True,mode='ultra')['id']
    view=q('read',id=world);rev=view['revision']
    ins=q('rule_config_inspect',id=world,revision=rev)
    d,exact=input_draft(ins)
    preview=q('rule_config_preview',id=world,revision=rev,draft=d)
    assert preview['ready_for_confirmation'] and not preview['can_commit'] and not preview['committed'] and 'token' not in preview
    missing=q('rule_config_preview',id=world,revision=rev,draft={**d,'funding':[]})
    assert not missing['ready_for_confirmation'] and missing['missing_fields'][0]['shortfall']==1
    try:q('rule_config_confirm',id=world,revision=rev,token=fresh_id(),candidate_sha256=preview['candidate']['candidate_sha256'],confirmed=True,request=fresh_id())
    except ValueError:pass
    else:raise AssertionError('preview-only V030 committed')
    assert q('read',id=world)['revision']==rev
    # Fully registered synthetic summon independent of the preview-only config layer.
    from test_actor_spawn import fixture
    native=fresh_id()
    from portable_engine import portable
    from performance import FastWorld
    with closing(FastWorld(root/(native+'.sqlite'),offline=True,mode='ultra')) as w:
        portable.initialize(w,fixture(),confirmed=True);before=w.kernel.verify()
        actual_before=len(before['actors'])
    prior=q('read',id=native);request=fresh_id()
    rule=next(x for x in prior['domain']['rules'] if x['trigger']=='summon')
    assert rule['arrival_preview']['status']=='not_executed' and 'actor_id' not in rule['arrival_preview']
    try:q('domain_apply',id=native,revision=prior['revision'],rule=rule['id'],request=fresh_id(),confirmed=False,evidence=None)
    except ValueError:pass
    else:raise AssertionError('unconfirmed summon executed')
    result=q('domain_apply',id=native,revision=prior['revision'],rule=rule['id'],request=request,confirmed=True,evidence=None)
    receipt=result['domain_receipt'];actor=receipt['spawned']['actor_id']
    with closing(FastWorld(root/(native+'.sqlite'),offline=True)) as w:
        state=w.kernel.verify()
        assert len(state['actors'])==actual_before+1 and actor in state['actors']
        assert all(actor not in g['members'] for g in state['civilization']['groups'].values())
    assert any(x['id']==actor and x['name']==receipt['spawned']['name'] for x in result['people'])
    after=q('read',id=native)
    assert after['revision']==result['revision']
    print('Actual V030 read-only preview, blocked commit; actual one-shot confirmed summon, independent roster.')
    return {'world':world,'revision':rev,'inspect':ins,'draft':d,'preview':preview,'missing':missing,
            'summonBefore':prior,'summonRule':rule,'summonRequest':request,'summonAfter':result,
            'summonActualRead':after}

with tempfile.TemporaryDirectory(prefix='tw-rule-fixture-') as temp:
    assert mode=='v030'
    out.write_text(json.dumps(v030(Path(temp)),ensure_ascii=False,indent=2),'utf-8')
