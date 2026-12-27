"""Generate only synthetic QA inputs via genuine integrated V031 kernel.
No private world, external model, production changes or forged receipt.
Usage: python tests/make_v031_gift_device_assets.py V031_ROOT ASSET_DIR
"""
import sys, tempfile, json, uuid, gzip
from pathlib import Path
from contextlib import closing
base=Path(sys.argv[1]).resolve()
out=Path(sys.argv[2]);out.mkdir(parents=True,exist_ok=True)
sys.path[:0]=[str(base/'mobile_integration/assets'),str(base),str(base/'lite_engine')]
from rule_config.tests.test_v4_merged import source, policy, Provider
from portable_engine import portable as P
from rule_config import preview_rule,commit_rule
from performance import FastWorld
from domain_gifts import execute
from domain_ledger import view
from world_backup import export_world
from hashlib import sha256

def uid():return uuid.uuid4().hex
raw=source();raw['title']='V031合成赠礼许可验收'
raw['history']=[{'chapter':1,'title':'保留原文','kind':'original','text':'这是一段合成历史正文。实际规则配置与赠礼不得改变此句。'},
                {'chapter':2,'title':'独立摘要','kind':'summary_only','event':'合成旧章摘要。'},
                {'chapter':3,'title':'明确缺失','kind':'missing'}]
(out/'qa-v031-gift-policy.json').write_text(json.dumps(raw,ensure_ascii=False),'utf-8')
# This old fixture is a real pre-V031 native event stream from the app's
# existing regression suite; identical native re-export is asserted on device.
(out/'qa-v031-old-native.json').write_bytes(gzip.decompress((base/'mobile_integration/tests/backup_v024_fixture.json.gz').read_bytes()))
with tempfile.TemporaryDirectory(prefix='tw-v031-gift-device-') as td:
    dst=Path(td);ident=uid();provider=Provider(accept=True)
    with closing(FastWorld(dst/(ident+'.sqlite'),offline=False,mode='multi',model_client=provider)) as w:
        replay=source();replay['title']='V031合成真实回应验收';replay['history']=raw['history']
        P.initialize(w,P.compile(P.normalize(P.parse(replay))),confirmed=True)
        k=w.kernel;root=k.records()[0]
        actors=k.verify()['actors'];place=k.verify()['world']['positions']['a']
        target=next(x for x in actors if x!='a' and k.verify()['world']['positions'].get(x)==place)
        def config(d):
            rev=k.revision();p=preview_rule(k,'a',rev,d);assert p['can_commit'],p
            receipt=commit_rule(k,'a',uid(),rev,d,p['candidate'],confirmed=True)
            return receipt
        config(policy())
        rule=config({'kind':'direct_gift','title':'合成已接受赠礼有限返还','author_note':'合成作者明确原档直属关系及有限储备',
                     'fields':{'item':'guide','target':target,'direct_attribute':'master',
                               'rewards':[{'asset':'inventory:gem','quantity':1}]},
                     'funding':[{'asset':'inventory:gem','quantity':2,'source':'owner'}]})['rule_id']
        def respond(accept):
            provider.accept=accept
            invite=execute(k,'a',uid(),k.revision(),'invite',target=target,item='guide',quantity=1)
            offer=invite['offer']
            for _ in range(6):
                w.step('a',{'kind':'wait'})
                state=k.verify()['domain']['gifts'][offer]['status']
                if state!='pending':break
            assert state==('accepted' if accept else 'rejected')
            return offer
        accepted=respond(True);rejected=respond(False);d=view(k,'a')
        rewards=next(r for r in d['rules'] if r['id']==rule)
        assert rewards['available'] and len(rewards['eligible_evidence'])==1
        assert rewards['eligible_evidence'][0]['evidence']['id']==accepted
        assert not d['receipts'] and d['pending_gift_count']==0 and d['gift_locked_inventory']=={}
        assert k.records()[0]==root
        meta={'accepted':accepted,'rejected':rejected,'rule':rule,'target':target,'target_name':actors[target]['name'],
              'item':'guide','item_label':d['inventory']['guide']['label'],'guide':d['inventory']['guide']['amount'],
              'reward_item':'gem','gem':d['inventory']['gem']['amount'],'reward_quantity':1,'revision':k.revision(),
              'evidence':rewards['eligible_evidence'][0]['evidence']}
    # Real causal/hash/world verification, no native envelope fabricated.
    backup=export_world(dst,ident)
    (out/'qa-v031-gift-responses.json').write_text(backup['content'],'utf-8')
    meta['sha256']=sha256(backup['content'].encode()).hexdigest()
    (out/'qa-v031-gift-expect.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2),'utf-8')
print('Synthetic V031 device assets: real legacy native backup, external policy source, independent actual accepted+rejected native event stream, finite unclaimed return.')
