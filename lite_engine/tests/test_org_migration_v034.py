"""Real archive-to-M9 migration and consent, synthetic independent fixtures."""
import copy,json,sys,tempfile,unittest,os
from pathlib import Path
BASE=Path(__file__).resolve().parents[2];sys.path.insert(0,os.environ.get('TW_TEST_PACKAGE_ROOT',str(BASE/'mobile_integration/assets')))
from portable_engine import portable
from performance import FastWorld,FastKernel
from engine import civilization
from organization_migration import inspect_sources,preview,execute,MigrationError,candidate,replay_command,LEGACY_VERSION
from world_backup import export_world,import_world,_seal,_verify_envelope,_replay,BackupError
from portable_runtime import export_portable,preview as portable_preview,confirm as portable_confirm
from mobile import handle
from domain_ledger import apply,DomainError
from domain_disciples import execute as invite
from rule_config import preview_rule,commit_rule
ID='b'*32
class NPC:
    def __init__(self):self.target=None;self.group=None;self.leave=False;self.packets=[]
    def __call__(self,ins,p,limit):
        self.packets.append(copy.deepcopy(p));a={'kind':'wait'}
        if p['actor']==self.target:
            if p.get('disciple_inbox'):a={'kind':'domain_disciple_response','offer':p['disciple_inbox'][0]['id'],'accept':True}
            elif self.leave and self.group in p.get('civilization',{}).get('groups',{}):a={'kind':'civ_leave','group':self.group}
        return {'action':a,'beliefs':[]},{}
class OrganizationMigration(unittest.TestCase):
    def setup(self,founder='晨雾书院宗主',place='清谈厅',reward=False,predecessor=None,predecessor_location=None):
        td=tempfile.TemporaryDirectory();self.addCleanup(td.cleanup);root=Path(td.name)
        raw=json.loads((BASE/'portable_engine/examples/synthetic_domain_config_world.json').read_text())
        raw.pop('domain_config',None);raw['player']['role']=founder;raw['player']['level_count']=12
        if place is None:raw['world'].pop('sect_location',None)
        else:raw['world']['sect_location']=place
        if predecessor is not None:
            raw['characters'][1]['role']='晨雾书院第五代宗主、前辈'
            raw['characters'][1]['status']=predecessor
            if predecessor_location is not None:raw['characters'][1]['current_location']=predecessor_location
        raw['sect']['disciples']['total']=500
        # Source aggregate is intentionally inaccurate as a roster; preserve
        # it without creating hundreds of people or overwriting true IDs.
        p=portable.normalize(portable.parse(json.dumps(raw,ensure_ascii=False)))
        org=p['organizations'][0]['id'];target=p['characters'][0]['id'];other=p['characters'][1]['id'];self.group=org;self.target=target;self.other=other
        if reward:
            raw['domain_config']={'schema':'TW-domain-1','reserves':{},'rules':[{'id':'new_join','title':'真实新入门奖励','source':'合成确认','once':True,'trigger':{'kind':'accepted_action','action':'civ_join','group':org},'conditions':[],'effects':[{'target':'balances','key':'contribution','amount':2,'cap':None}]}]}
            p=portable.normalize(portable.parse(json.dumps(raw,ensure_ascii=False)))
        f=NPC();f.target=target;f.group=org
        w=FastWorld(root/(ID+'.sqlite'),mode='multi',model_client=f,offline=False);self.addCleanup(w.close)
        portable.initialize(w,portable.compile(p),confirmed=True);return w,root,f
    def candidate(self,w):
        rev=w.kernel.revision();return preview(w.kernel,'a',self.group,['a',self.target],rev)['candidate']
    def migrate(self,w,rid='migrate'):
        c=self.candidate(w);return execute(w.kernel,'a',rid,c['base_revision'],self.group,['a',self.target],c['candidate_sha256'],c['source_digest'],confirmed=True)
    def test_real_named_members_no_assets_no_new_join_and_native_portable(self):
        w,root,f=self.setup(reward=True);s=w.kernel.verify();old=w.kernel.records();tip=w.kernel.prefix_digest(w.kernel.revision())
        self.assertEqual(s['civilization']['groups'],{})
        inspect=inspect_sources(w.kernel,'a')['organizations'][0];self.assertTrue(inspect['available'])
        self.assertEqual(inspect['declared_member_count'],500);self.assertEqual(len(inspect['members']),3)
        self.assertEqual(next(x for x in inspect['members'] if x['actor']==self.target)['association'],'source_role_requires_user_confirmation')
        c=self.candidate(w);r=self.migrate(w);after=w.kernel.verify();g=after['civilization']['groups'][self.group]
        self.assertEqual(g['members'],{'a':'founder',self.target:'member'});self.assertEqual(g['label'],'晨雾书院')
        self.assertEqual(g['archive_roles'][self.target],'亲传弟子');self.assertEqual(w.view(self.target)['civilization']['groups'][self.group]['archive_roles'],{self.target:'亲传弟子'});self.assertEqual(g['vault'],{});self.assertEqual(g['rule'],'treasury_lock')
        self.assertEqual(r['new_join_count'],0);self.assertFalse(r['reward_issued'])
        self.assertEqual(after['civilization']['organization_history'][-1]['event'],'portable_migration')
        self.assertEqual(after['actors'],s['actors']);self.assertEqual(after['world'],s['world']);self.assertEqual(after['social'],s['social']);self.assertEqual(after['domain'],s['domain'])
        for k in s['civilization']:
            if k not in ('groups','organization_history'):self.assertEqual(after['civilization'][k],s['civilization'][k],k)
        self.assertEqual(w.kernel.records()[:len(old)],old);self.assertEqual(w.kernel.prefix_digest(len(old)),tip)
        self.assertTrue(civilization.conservation(after['civilization'])['ok'])
        with self.assertRaises(DomainError):apply(w.kernel,'a','fakejoin',w.kernel.revision(),'new_join',{'seq':r['revision'],'id':self.target})
        self.assertEqual(execute(w.kernel,'a','migrate',c['base_revision'],self.group,['a',self.target],c['candidate_sha256'],c['source_digest'],confirmed=True),r)
        self.assertFalse(inspect_sources(w.kernel,'a')['organizations'][0]['available'])
        with self.assertRaises(MigrationError):self.migrate(w,'different-id')
        native=export_world(root,ID)['content'];new=import_world(root,native);k=FastKernel(root/(new['id']+'.sqlite'));self.addCleanup(k.db.close);self.assertEqual(k.verify(),after)
        ex=export_portable(w);self.assertTrue(ex['portable_replay'])
        q=portable_preview(root,ex['content'],kind='external_json');new=portable_confirm(root,q['token'],confirmed=True,mode='multi',source_digest=q['source_digest'])
        kk=FastKernel(root/(new['id']+'.sqlite'));self.addCleanup(kk.db.close);self.assertEqual(kk.verify(),after)
    def test_unknown_member_founder_location_and_stale_confirmation(self):
        for founder,place in [('晨雾书院曾任宗主','清谈厅'),('普通旅者','清谈厅'),('晨雾书院宗主',None)]:
            w,_,_=self.setup(founder,place)
            self.assertFalse(inspect_sources(w.kernel,'a')['organizations'][0]['available'])
            with self.assertRaises(MigrationError):self.candidate(w)
        w,_,_=self.setup();rev=w.kernel.revision();s=w.kernel.verify()
        with self.assertRaises(MigrationError):preview(w.kernel,'a',self.group,['a','fabricated'],rev)
        c=self.candidate(w)
        with self.assertRaises(MigrationError):execute(w.kernel,'a','unconfirmed',rev,self.group,['a',self.target],c['candidate_sha256'],c['source_digest'])
        with self.assertRaises(MigrationError):execute(w.kernel,'a','badsrc',rev,self.group,['a',self.target],c['candidate_sha256'],'0'*64,confirmed=True)
        self.assertEqual(w.kernel.verify(),s);w.kernel.schedule(0,'a','新的合法事件')
        with self.assertRaises(MigrationError):execute(w.kernel,'a','stale',rev,self.group,['a',self.target],c['candidate_sha256'],c['source_digest'],confirmed=True)
    def test_v5_author_enable_and_real_autonomous_departure(self):
        w,root,f=self.setup();self.migrate(w)
        rev=w.kernel.revision();draft={'kind':'discipleship_policy','operation':'enable_discipleship','author_note':'合成作者确认现有组织的收徒许可','fields':{'group':self.group,'max_pending':3,'max_disciples':4,'qualification':{'kind':'domain_attribute','key':'level_count','minimum':5},'gift_policy':{'max_pending':4,'max_quantity':10}}}
        p=preview_rule(w.kernel,'a',rev,draft);self.assertTrue(p['can_commit'],p);commit_rule(w.kernel,'a','enable',rev,draft,p['candidate'],confirmed=True)
        self.assertEqual(w.kernel.verify()['domain']['disciple_bindings'],{})
        # Source role alone is not an actual V5 binding. Actual invitation,
        # private model response and acceptance are a separate future action.
        r=invite(w.kernel,'a','real-invite',w.kernel.revision(),'invite',target=self.target)
        for _ in range(5):
            w.step('a',{'kind':'wait'})
            if self.target in w.kernel.verify()['domain']['disciple_bindings']:break
        d=w.kernel.verify()['domain'];self.assertEqual(d['disciple_bindings'][self.target]['status'],'active')
        f.leave=True;w.kernel.schedule(w.view('a')['time'],self.target,'你仍然有权自行离开。')
        w.step('a',{'kind':'wait'});s=w.kernel.verify()
        self.assertNotIn(self.target,s['civilization']['groups'][self.group]['members']);self.assertEqual(s['domain']['disciple_bindings'][self.target]['status'],'ended')
        self.assertFalse(inspect_sources(w.kernel,'a')['organizations'][0]['available'])
        self.assertTrue(any(x.get('disciple_inbox') for x in f.packets));self.assertTrue(civilization.conservation(s['civilization'])['ok'])
        ex=export_portable(w);q=portable_preview(root,ex['content'],kind='external_json')
        n=portable_confirm(root,q['token'],confirmed=True,mode='multi',source_digest=q['source_digest'])
        k=FastKernel(root/(n['id']+'.sqlite'));self.addCleanup(k.db.close);self.assertEqual(k.verify(),s)
    def test_forged_resealed_snapshot_and_actual_mobile_confirm(self):
        w,root,_=self.setup();rev=w.kernel.revision();base={'root':str(root),'id':ID,'revision':rev,'online':True,'key':'not-a-real-key'}
        before_view=handle({**base,'op':'read'});pending=before_view['portable_continuation']['pending_choices'];threads=before_view['portable_continuation']['pending_threads'];self.assertTrue(pending);self.assertTrue(threads)
        info=handle({**base,'op':'organization_import_inspect'})
        self.assertTrue(info['organizations'][0]['available'])
        p=handle({**base,'op':'organization_import_preview','org_id':self.group,'members':['a',self.target]})
        c=p['candidate'];args={**base,'op':'organization_import_confirm','token':p['token'],'request':'mobile','candidate_sha256':c['candidate_sha256'],'source_digest':c['source_digest']}
        with self.assertRaises(ValueError):handle(args)
        with self.assertRaises(ValueError):handle({**args,'confirmed':True,'candidate_sha256':'0'*64})
        result=handle({**args,'confirmed':True});self.assertTrue(result['organization_migration_committed']);self.assertEqual(w.kernel.revision(),rev+1)
        notices=[n for n in result['settlement_notices'] if n['kind']=='organization_migration'];self.assertEqual(len(notices),1)
        n=notices[0];self.assertEqual((n['status'],n['revision'],n['name'],n['operational_member_count'],n['declared_member_count'],n['reward']),('registered',rev+1,'晨雾书院',2,500,False))
        self.assertEqual(n['treasury_status'],'unknown_archive_no_native_assets_transferred')
        self.assertNotIn(self.other,str(n));self.assertNotIn('顾例',str(n))
        card=next(x for x in result['display_cards']['cards'] if x.get('kind')=='organization' and x.get('title')=='晨雾书院')
        vals={r['key']:r.get('value') for r in card['rows']}
        self.assertEqual(vals['role'],'已确认现任管理者')
        self.assertTrue(any('未知' in str(v) for v in vals.values()))
        self.assertEqual(result['usage']['calls'],0)
        self.assertTrue(result['portable_continuation']['can_continue_import'])
        self.assertEqual(result['portable_continuation']['pending_choices'],pending)
        self.assertEqual(result['portable_continuation']['pending_threads'],threads)
        self.assertEqual(result['chapter_source'],before_view['chapter_source'])
        # Independently import both formats; neither rereads as completed play
        # nor duplicates an administrative event. The original private choice
        # remains a source proposal and is not executed.
        for kind,content in [('native_backup',export_world(root,ID)['content']),('external_json',export_portable(w)['content'])]:
            plan=portable_preview(root,content,kind=kind);restored=portable_confirm(root,plan['token'],confirmed=True,mode='multi',source_digest=plan['source_digest'])
            v=handle({'root':str(root),'id':restored['id'],'op':'read'})
            self.assertTrue(v['portable_continuation']['can_continue_import']);self.assertEqual(v['portable_continuation']['pending_choices'],pending);self.assertEqual(v['portable_continuation']['pending_threads'],threads)
            self.assertEqual(v['revision'],rev+1);self.assertEqual(v['chapter_source'],before_view['chapter_source'])


        retry=handle({**args,'confirmed':True});self.assertFalse(retry['organization_migration_committed']);self.assertEqual(w.kernel.revision(),rev+1)
        rows=copy.deepcopy(w.kernel.records());rows[-1]['civilization']['groups'][self.group]['members'][self.other]='member'
        forged=_seal(rows,w.mode);_verify_envelope(forged)
        with self.assertRaises(BackupError):_replay(root/'forged.sqlite',forged)
if __name__=='__main__':unittest.main()
