"""Real synthetic V033 native test worlds; no real provider/private archive."""
from pathlib import Path
import json,sys,uuid
from contextlib import closing
base=Path(sys.argv[1]).resolve();out=Path(sys.argv[2]);out.mkdir(parents=True,exist_ok=True)
sys.path[:0]=[str(base/'mobile_integration/assets'),str(base),str(base/'lite_engine')]
from rule_config.tests.test_v033_discipleship_upgrade import Tests,ID,POLICY
from domain_disciples import execute
from domain_ledger import view
from world_backup import export_world
t=Tests()
try:
    w,root,agent,target,_=t.world(4);t.join(w,target)
    before=export_world(root,ID);(out/'qa-v033-disciple-unconfigured.json').write_text(before['content'],'utf-8')
    policy=t.draft(4)
    name=w.kernel.verify()['actors'][target]['name']
    t.apply_conf(w,policy,'qa-policy')
    reward={'kind':'disciple_accepted','id':'qa-disciple-reward','title':'合成自主接受实际有限奖励','author_note':'合成作者明确实际组织和有限奖励',
            'fields':{'target':target,'group':POLICY['group'],'rewards':[{'asset':'inventory:gem','quantity':1}]},
            'funding':[{'asset':'inventory:gem','quantity':1,'source':'owner'}]}
    t.apply_conf(w,reward,'qa-reward')
    invited=execute(w.kernel,'a','qa-invite',w.kernel.revision(),'invite',target=target)
    assert invited['status']=='pending' and not view(w.kernel,'a')['disciple_bindings']
    agent.accept=True
    for _ in range(8):
        w.step('a',{'kind':'wait'})
        if w.kernel.verify()['domain']['disciple_bindings']:break
    actual=view(w.kernel,'a')
    binding=actual['disciple_bindings'][target]
    assert binding['status']=='active'
    rule=next(x for x in actual['rules'] if x['id']=='qa-disciple-reward')
    evidence=rule['eligible_evidence'][0]['evidence']
    assert not actual['receipts'] and evidence['id']==invited['offer']
    native=export_world(root,ID);(out/'qa-v033-disciple-accepted.json').write_text(native['content'],'utf-8')
    meta={'target':target,'name':name,'policy':json.dumps(policy,ensure_ascii=False),'accepted_revision':native['revision'],
          'reward_rule':rule['id'],'evidence':evidence,'gem':actual['inventory']['gem']['amount'],'offer':invited['offer']}
    (out/'qa-v033-disciple-meta.json').write_text(json.dumps(meta,ensure_ascii=False),'utf-8')
finally:t.doCleanups()
print('Synthetic V033 disciple worlds: unconfigured native real member; accepted native includes genuine independent actor callback and valid single finite reward evidence, no live provider.')
