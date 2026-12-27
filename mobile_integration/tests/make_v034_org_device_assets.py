"""Synthetic public example only; validate actual local raw external import through mobile.handle before device use."""
from pathlib import Path
from tempfile import TemporaryDirectory
import sys,json,uuid,copy,hashlib
base=Path(sys.argv[1]).resolve();out=Path(sys.argv[2]);out.mkdir(parents=True,exist_ok=True)
sys.path[:0]=[str(base/'mobile_integration/assets'),str(base),str(base/'lite_engine')]
import mobile
source=json.loads((base/'portable_engine/examples/synthetic_domain_config_world.json').read_text('utf-8'))
metadata={}
for tag,history in [('historical','六月初三坐化'),('ordinary',None),('uncertain','据说六月初三坐化')]:
    raw=copy.deepcopy(source);raw.pop('domain_config',None)
    raw['player']['role']='晨雾书院第六代宗主' if history else '晨雾书院宗主'
    raw['player']['level_count']=12;raw['world']['sect_location']='清谈厅';raw['sect']['disciples']['total']=500
    if history:
        raw['characters'][1]['role']='晨雾书院第五代宗主、前辈';raw['characters'][1]['status']=history
    content=json.dumps(raw,ensure_ascii=False,indent=2);sha=hashlib.sha256(content.encode()).hexdigest()
    with TemporaryDirectory() as directory:
        def q(op,**args):return mobile.handle(dict(root=directory,op=op,**args))
        p=q('portable_preview',kind='external_json',format='json',content=content,source_digest=sha,online=False)
        assert p['can_confirm'] and p['source_digest']==sha
        w=q('portable_confirm',mode='multi',token=p['token'],source_digest=p['source_digest'],confirmed=True);id=w['id']
        before=q('read',id=id);rev=before['revision'];ins=q('organization_import_inspect',id=id,revision=rev);org=ins['organizations'][0]
        assert org['name']=='晨雾书院' and org['declared_member_count']==500
        assert org['available']==(tag!='uncertain')
        target=next(m for m in org['members'] if m['name']=='周样')['actor']
        assert any(m['actor']=='a' and m['name']=='林试' for m in org['members'])
        if tag=='historical':assert len(org['historical_members'])==1 and org['historical_members'][0]['name']=='顾例'
        if tag=='uncertain':
            assert org['reason']=='来源存在多个领导者声明，须核对当前宗主。'
            assert q('read',id=id)==before
        else:
            selected=['a',target] if tag=='historical' else ['a']
            v=q('organization_import_preview',id=id,revision=rev,org_id=org['id'],members=selected)
            assert q('read',id=id)==before
            c=v['candidate'];after=q('organization_import_confirm',id=id,revision=rev,token=v['token'],candidate_sha256=c['candidate_sha256'],source_digest=c['source_digest'],request=uuid.uuid4().hex,confirmed=True)
            receipt=after['organization_migration_receipt'];assert after['organization_migration_committed'] and after['revision']==rev+1
            assert receipt['operational_member_count']==len(selected) and receipt['new_join_count']==0 and receipt['reward_issued'] is False
            assert all(after[x]==before[x] for x in ('people','worldtime','chapter_after','chapter_through','chapter_source')), {x:(before[x],after[x]) for x in ('people','worldtime','chapter_after','chapter_through','chapter_source') if after[x]!=before[x]}
            assert all(after['domain'].get(x)==before['domain'].get(x) for x in ('schema','owner','attributes','balances','inventory','entities','receipts','gift_policy','outgoing_gifts','gift_receipts','pending_gift_count','gift_locked_inventory','discipleship_policy','disciple_offers','disciple_bindings','disciple_receipts'))
            assert any(n['kind']=='organization_migration' and n['status']=='registered' and not n['reward'] for n in after['settlement_notices'])
            assert receipt['operational_status']==('active' if tag=='historical' else 'proposed')
            assert after['portable_continuation']['can_continue_import']
            assert after['portable_continuation']['pending_choices']==before['portable_continuation']['pending_choices'] and before['portable_continuation']['pending_choices']
            assert after['portable_continuation']['pending_threads']==before['portable_continuation']['pending_threads'] and before['portable_continuation']['pending_threads']

        assert q('usage')['calls']==0
        mobile.WORLD_POOL.close()
    (out/f'qa-v034-org-{tag}.json').write_text(content,'utf-8')
    metadata[tag]={'org':org['id'],'target':target,'owner_name':'林试','target_name':'周样','historical_name':'顾例','declared_count':500}
(out/'qa-v034-org-meta.json').write_text(json.dumps(metadata,ensure_ascii=False),'utf-8')
print('3 synthetic external device worlds validated through actual local import, explicit named mapping, owner-only proposed and uncertain source blocked; zero provider calls.')
