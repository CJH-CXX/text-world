"""Actual V034 organization migration mobile DTOs from synthetic source only."""
import json,sys,uuid,copy
from pathlib import Path
from contextlib import closing
base=Path(sys.argv[1]).resolve();out=Path(sys.argv[2]);sys.path[:0]=[str(base/'mobile_integration/assets'),str(base),str(base/'lite_engine'),str(base/'lite_engine/tests')]
from test_org_migration_v034 import OrganizationMigration,ID
from organization_migration import candidate,replay_command,LEGACY_VERSION
from performance import FastKernel,FastWorld
from world_backup import export_world,import_world
from portable_runtime import export_portable,preview as ppreview,confirm as pconfirm
import mobile
def uid():return uuid.uuid4().hex
def run(*,owner_only=False,legacy=False,**options):
    f=OrganizationMigration();w,root,agent=f.setup(**options);path=root/(ID+'.sqlite')
    def q(op,**kw):return mobile.handle(dict(op=op,root=str(root),id=ID,**kw))
    try:
        oldrecords=copy.deepcopy(w.kernel.records());oldstate=w.kernel.verify()
        if legacy:
            c=candidate(oldstate,oldrecords[0],'a',f.group,['a',f.target],w.kernel.revision(),LEGACY_VERSION)
            cmd={'actor':'a','request_id':'legacy','org_id':f.group,'selected':['a',f.target],'candidate_sha256':c['candidate_sha256'],'source_digest':c['source_digest'],'base_revision':c['base_revision']}
            replay_command(w.kernel,cmd,c['base_revision'],LEGACY_VERSION)
        w.close();before=q('read');rev=before['revision'];ins=q('organization_import_inspect',revision=rev)
        org=ins['organizations'][0];result={'before':before,'inspect':ins,'org':f.group,'target':f.target,'other':f.other}
        if legacy:
            assert not org['available'] and ins['migrations'][0]['schema']==LEGACY_VERSION
            return result
        if not org['available']:
            try:q('organization_import_preview',revision=rev,org_id=f.group,members=['a'])
            except ValueError:pass
            else:raise AssertionError('blocked source organization migrated')
            assert q('read')['revision']==rev;return result
        selected=['a'] if owner_only else ['a',f.target]
        for wrong in (['a','imagined'],[f.target],['a','a']):
            try:q('organization_import_preview',revision=rev,org_id=f.group,members=wrong)
            except ValueError:pass
            else:raise AssertionError('unverified possible member')
        if org.get('historical_members'):
            try:q('organization_import_preview',revision=rev,org_id=f.group,members=['a',f.other])
            except ValueError:pass
            else:raise AssertionError('historical predecessor selected')
        p=q('organization_import_preview',revision=rev,org_id=f.group,members=selected)
        assert q('read')==before
        c=p['candidate'];assert c['operational_member_count']==len(selected) and c['declared_member_count']==500
        args=dict(revision=rev,token=p['token'],request=uid(),candidate_sha256=c['candidate_sha256'],source_digest=c['source_digest'],confirmed=True)
        for wrong in ({**args,'confirmed':False},{**args,'candidate_sha256':'0'*64},{**args,'source_digest':'0'*64},{**args,'revision':rev+1}):
            try:q('organization_import_confirm',**wrong)
            except ValueError:pass
            else:raise AssertionError('unsafe migration confirmation')
            assert q('read')['revision']==rev
        after=q('organization_import_confirm',**args);retry=q('organization_import_confirm',**args)
        assert after['organization_migration_committed'] and not retry['organization_migration_committed']
        assert after['revision']==rev+1 and after['organization_migration_receipt']['new_join_count']==0 and after['organization_migration_receipt']['reward_issued'] is False
        notes=[n for n in after['settlement_notices'] if n.get('kind')=='organization_migration']
        assert len(notes)==1,notes
        n=notes[0];assert (n['status'],n['revision'],n['name'],n['operational_member_count'],n['declared_member_count'],n['reward'])==('registered',rev+1,org['name'],len(selected),500,False)
        assert n['treasury_status']=='unknown_archive_no_native_assets_transferred' and f.other not in str(n)
        group_row=next(x for g in after['panel']['panels'] if g['id']=='organizations' for x in g['rows'] if x['id']==f.group)
        assert group_row['archive_existing'] is True and group_row['label']==org['name'] and group_row['own_role_text']=='已确认现任管理者' and group_row['known_members']==len(selected)
        cards=after['display_cards']['cards'];card=next(x for x in cards if x.get('kind')=='organization' and x['title']==org['name'])
        values={r['key']:r.get('value') for r in card['rows']}
        assert values['role']=='已确认现任管理者' and any('未知' in str(v) for v in values.values())
        assert not q('organization_import_inspect',revision=after['revision'])['organizations'][0]['available']
        try:q('organization_import_confirm',**{**args,'request':uid()})
        except ValueError:pass
        else:raise AssertionError('duplicate migration another request')
        assert q('read')['revision']==after['revision']
        mobile.WORLD_POOL.evict(path)
        with closing(FastWorld(path,offline=True)) as live:
            state=live.kernel.verify();records=live.kernel.records()
            assert records[:-1]==oldrecords and state['actors']==oldstate['actors'] and state['world']==oldstate['world']
            assert state['domain']==oldstate['domain']
            group=state['civilization']['groups'][f.group];assert set(group['members'])==set(selected) and group['vault']=={}
            portable_backup=export_portable(live)
        native=export_world(root,ID)['content'];restored=import_world(root,native)
        a=FastKernel(root/(restored['id']+'.sqlite'))
        try:assert a.verify()==state and a.records()==records
        finally:a.db.close()
        pport=ppreview(root,portable_backup['content'],kind='external_json')
        clone=pconfirm(root,pport['token'],confirmed=True,mode='multi',source_digest=pport['source_digest'])
        a=FastKernel(root/(clone['id']+'.sqlite'))
        try:assert a.verify()==state and a.records()==records
        finally:a.db.close()
        reread=mobile.handle({'op':'read','root':str(root),'id':restored['id']})
        result.update(selected=selected,preview=p,request=args['request'],after=after,duplicate=retry,restored=reread,afterInspect=q('organization_import_inspect',revision=after['revision']))
        assert mobile.handle({'root':str(root),'op':'usage'})['calls']==0
        return result
    finally:
        try:mobile.WORLD_POOL.evict(path)
        except Exception:pass
        f.doCleanups()
output={'ordinary':run(reward=True),'historical':run(founder='晨雾书院第六代宗主',predecessor='六月初三坐化'),
        'ownerOnly':run(owner_only=True),'unknownLocation':run(place=None),'unknownLeader':run(founder='普通旅者'),
        'uncertain':run(founder='晨雾书院第六代宗主',predecessor='据说六月初三坐化'),
        'presentConflict':run(founder='晨雾书院第六代宗主',predecessor='六月初三坐化',predecessor_location='清谈厅'),
        'legacy':run(legacy=True)}
out.write_text(json.dumps(output,ensure_ascii=False,indent=2),'utf-8')
mobile.WORLD_POOL.close()
print('Actual V034 mobile: named source explicit selected, historical predecessor excluded, proposed owner-only, blocked unknown/conflict, strict token/digests, no new join/reward, native/portable exact replay, legacy V1 read.')
