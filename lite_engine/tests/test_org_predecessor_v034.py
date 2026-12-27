"""Explicit deceased predecessor vs uncertain competing leader, synthetic only."""
import unittest,copy
import test_org_migration_v034 as base
ID=base.ID
from organization_migration import inspect_sources,preview,execute,MigrationError,candidate,replay_command,LEGACY_VERSION,VERSION
from world_backup import export_world,import_world
from portable_runtime import export_portable,preview as portable_preview,confirm as portable_confirm
from performance import FastKernel
class HistoricalPredecessor(unittest.TestCase):
    def setup(self,**kw):
        # Compose original synthetic test setup without inheriting old tests.
        fixture=base.OrganizationMigration();fixture.addCleanup=self.addCleanup
        w,root,f=fixture.setup(**kw)
        return w,root,fixture
    def test_explicit_past_death_archived_not_live_native_portable(self):
        w,root,f=self.setup(founder='晨雾书院第六代宗主',predecessor='六月初三坐化')
        old=w.kernel.records();oldstate=w.kernel.verify()
        info=inspect_sources(w.kernel,'a')['organizations'][0]
        self.assertTrue(info['available'],info)
        hist=info['historical_members'];self.assertEqual(len(hist),1)
        h=hist[0];self.assertEqual(h['actor'],f.other);self.assertEqual(h['status_evidence'],'六月初三坐化')
        self.assertEqual(h['status_source_path'],'/characters/1/status');self.assertEqual(h['current_source_date'],'创历三年六月初五')
        self.assertEqual(info['declared_member_count'],500)
        self.assertNotIn(f.other,[x['actor'] for x in info['members']])
        with self.assertRaises(MigrationError):preview(w.kernel,'a',f.group,['a',f.other],w.kernel.revision())
        rev=w.kernel.revision();chosen=['a',f.target]
        c=preview(w.kernel,'a',f.group,chosen,rev)['candidate']
        self.assertEqual(c['historical_members'],hist);self.assertEqual(c['schema'],VERSION)
        r=execute(w.kernel,'a','v2-old',rev,f.group,chosen,c['candidate_sha256'],c['source_digest'],confirmed=True)
        s=w.kernel.verify();self.assertEqual(s['actors'],oldstate['actors']);self.assertEqual(s['world'],oldstate['world'])
        self.assertEqual(s['civilization']['groups'][f.group]['members'],{'a':'founder',f.target:'member'})
        self.assertIn(f.other,s['actors']);self.assertEqual(r['historical_members'],hist);self.assertEqual(w.kernel.records()[:len(old)],old)
        native=export_world(root,ID)['content'];new=import_world(root,native);k=FastKernel(root/(new['id']+'.sqlite'));self.addCleanup(k.db.close);self.assertEqual(k.verify(),s);self.assertEqual(k.records(),w.kernel.records())
        ex=export_portable(w);p=portable_preview(root,ex['content'],kind='external_json');new=portable_confirm(root,p['token'],confirmed=True,mode='multi',source_digest=p['source_digest'])
        kk=FastKernel(root/(new['id']+'.sqlite'));self.addCleanup(kk.db.close);self.assertEqual(kk.verify(),s)
    def test_two_living_or_uncertain_leaders_still_block(self):
        for status,loc in [('仍在任',None),('据说六月初三坐化',None),('尚未坐化',None),('六月初六坐化',None),('六月初五坐化',None),('六月初三坐化','清谈厅'),('五月初三坐化',None)]:
            with self.subTest(status=status,location=loc):
                w,_,f=self.setup(founder='晨雾书院第六代宗主',predecessor=status,predecessor_location=loc)
                o=inspect_sources(w.kernel,'a')['organizations'][0]
                self.assertFalse(o['available']);self.assertIn('多个领导者',o['reason']);self.assertFalse(o.get('historical_members'))
                with self.assertRaises(MigrationError):preview(w.kernel,'a',f.group,['a'],w.kernel.revision())
    def test_existing_legacy_migration_event_still_exact_replay(self):
        w,root,f=self.setup();rev=w.kernel.revision();st=w.kernel.verify()
        c=candidate(st,w.kernel.records()[0],'a',f.group,['a',f.target],rev,LEGACY_VERSION)
        cmd={'actor':'a','request_id':'legacy-migration','org_id':f.group,'selected':['a',f.target],'candidate_sha256':c['candidate_sha256'],'source_digest':c['source_digest'],'base_revision':rev}
        replay_command(w.kernel,cmd,rev,LEGACY_VERSION)
        self.assertEqual(w.kernel.records()[-1]['version'],LEGACY_VERSION)
        result=base.handle({'root':str(root),'id':ID,'op':'read'})
        notices=[n for n in result['settlement_notices'] if n['kind']=='organization_migration']
        self.assertEqual(len(notices),1);self.assertEqual(notices[0]['revision'],rev+1)
        self.assertFalse(notices[0]['reward']);self.assertEqual(notices[0]['operational_member_count'],2)

        content=export_world(root,ID)['content'];new=import_world(root,content);k=FastKernel(root/(new['id']+'.sqlite'));self.addCleanup(k.db.close)
        self.assertEqual(k.verify(),w.kernel.verify());self.assertEqual(k.records(),w.kernel.records())
if __name__=='__main__':unittest.main()
