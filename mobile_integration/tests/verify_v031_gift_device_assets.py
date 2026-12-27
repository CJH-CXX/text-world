"""Verify fixture and every required underlying bridge transition before device QA."""
from pathlib import Path
import tempfile,sys,json,uuid,subprocess
from hashlib import sha256
base=Path(sys.argv[1]).resolve()
sys.path[:0]=[str(base/'mobile_integration/assets'),str(base),str(base/'lite_engine')]
import mobile
def uid():return uuid.uuid4().hex
with tempfile.TemporaryDirectory(prefix='tw-gift-device-host-check-') as td:
    root=Path(td)/'worlds';assetdir=Path(td)/'assets'
    subprocess.run([sys.executable,'-B',str(Path(__file__).with_name('make_v031_gift_device_assets.py')),str(base),str(assetdir)],check=True)
    def q(op,**kwargs):return mobile.handle(dict(op=op,root=str(root),**kwargs))
    def read(id):return q('read',id=id)
    def config(id,op,max_pending,max_quantity):
        old=read(id);rev=old['revision']
        draft={'kind':'gift_policy','operation':op,'author_note':'合成作者明确许可范围，仅测试实际规则','fields':{'max_pending':max_pending,'max_quantity':max_quantity}}
        p=q('rule_config_preview',id=id,revision=rev,draft=draft)
        assert read(id)['domain']==old['domain']
        if not p['can_commit']:return p
        result=q('rule_config_confirm',id=id,revision=rev,request=uid(),token=p['token'],candidate_sha256=p['candidate']['candidate_sha256'],confirmed=True)
        assert result['rule_config_committed'] and result['revision']==rev+1
        return result
    old=q('backup_import',content=(assetdir/'qa-v031-old-native.json').read_text())['id'];old_backup=q('backup_export',id=old)['content']
    c=(assetdir/'qa-v031-gift-policy.json').read_text();digest=sha256(c.encode()).hexdigest()
    p=q('portable_preview',kind='external_json',format='json',content=c,source_digest=digest,online=False)
    id=q('portable_confirm',token=p['token'],source_digest=digest,confirmed=True,mode='multi')['id']
    r=read(id);hist=q('portable_history',id=id,offset=0,limit=50);assert len(hist['items'])==3
    before=r;guide=r['domain']['inventory']['guide']['amount'];target=r['people'][0]['id'];assert len(r['people'])==1 and guide==8
    r=config(id,'enable_gifts',4,10);assert r['domain']['inventory']==before['domain']['inventory']
    lock=q('domain_gift',id=id,revision=r['revision'],request=uid(),confirmed=True,operation='invite',target=target,item='guide',quantity=2)
    assert lock['domain']['inventory']['guide']['amount']==guide-2 and lock['domain']['gift_locked_inventory']=={'guide':2} and lock['domain']['pending_gift_count']==1
    blocked=config(id,'amend_gift_policy',4,1);assert blocked['can_commit'] is False
    cancel=q('domain_gift',id=id,revision=lock['revision'],request=uid(),confirmed=True,operation='cancel',offer=lock['gift_receipt']['offer'])
    assert cancel['domain']['inventory']['guide']['amount']==guide and cancel['domain']['gift_locked_inventory']=={}
    amended=config(id,'amend_gift_policy',5,12)
    assert amended['domain']['gift_policy']=={'max_pending':5,'max_quantity':12} and amended['revision']==before['revision']+4
    for k in ('chapter_after','chapter_through','chapter_source','worldtime'):assert before[k]==amended[k],k
    assert q('portable_history',id=id,offset=0,limit=50)==hist and q('backup_export',id=old)['content']==old_backup
    metadata=json.loads((assetdir/'qa-v031-gift-expect.json').read_text());content=(assetdir/'qa-v031-gift-responses.json').read_text();assert sha256(content.encode()).hexdigest()==metadata['sha256']
    independent=q('backup_import',content=content)['id'];r=read(independent);history=q('portable_history',id=independent,offset=0,limit=50)
    assert r['revision']==metadata['revision'] and r['domain']['inventory']['gem']['amount']==metadata['gem'] and len(r['domain']['receipts'])==0
    assert {x['id']:x['status'] for x in r['domain']['outgoing_gifts']}=={metadata['accepted']:'accepted',metadata['rejected']:'rejected'}
    reg=next(x for x in r['domain']['rules'] if x['id']==metadata['rule']);assert reg['eligible_evidence'][0]['evidence']==metadata['evidence']
    paid=q('domain_apply',id=independent,revision=r['revision'],request=uid(),confirmed=True,rule=metadata['rule'],evidence=metadata['evidence'])
    assert paid['domain_committed'] and paid['domain']['inventory']['gem']['amount']==metadata['gem']+1
    assert paid['domain_receipt']['evidence']['id']==metadata['accepted']
    assert not next(x for x in paid['domain']['rules'] if x['id']==metadata['rule']).get('eligible_evidence')
    for k in ('chapter_after','chapter_through','chapter_source','worldtime'):assert r[k]==paid[k],k
    assert q('portable_history',id=independent,offset=0,limit=50)==history
    assert q('portable_history',id=id,offset=0,limit=50)==hist and q('backup_export',id=old)['content']==old_backup
    assert q('usage')['calls']==0
    mobile.WORLD_POOL.close()
print('PASS actual merged V031 host bridge: prepared device fixture and transitions, independent NPC callback, local calls=0. Not a device run.')
