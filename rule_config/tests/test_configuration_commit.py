"""Real V031 configuration transactions on synthetic M9 worlds/SQLite files."""
import copy,json,sys,tempfile,unittest,uuid
from pathlib import Path
from contextlib import closing
R=Path(__file__).resolve().parents[2];sys.path[:0]=[str(R),str(R/'lite_engine'),str(R/'mobile_integration/assets')]
from portable_engine import parse_portable,initialize_portable
from lite import LiteWorld
from performance import FastWorld
from rule_config import preview_rule,commit_rule,inspect_sources
from rule_config.tests.test_rule_config import author_v1,exchange,draw
from engine.acwk import dump
from engine import civilization
import domain_ledger as ledger
import world_backup as backup

class CommitTests(unittest.TestCase):
 def world(self,raw=None,fast=False):
    w=(FastWorld if fast else LiteWorld)(':memory:',offline=True);self.addCleanup(w.close);initialize_portable(w,parse_portable(author_v1() if raw is None else raw),confirmed=True);return w
 def pre(self,k,d):
    rev=len(k.records());r=preview_rule(k,'a',rev,d);self.assertTrue(r['ready_for_confirmation'],r);self.assertTrue(r['can_commit']);self.assertFalse(r['committed']);return rev,r['candidate']
 def configure(self,k,d,rid):
    rev,c=self.pre(k,d);r=commit_rule(k,'a',rid,rev,d,c,confirmed=True);self.assertEqual(r['revision'],rev+1);return r,c
 def settle(self,k,c,rid):return ledger.apply(k,'a',rid,len(k.records()),c['rule']['id'])
 def summon(self,k):
    p=k.verify()['world']['positions']['a'];return {'kind':'summon','title':'合成旅人一次到达','author_note':'作者明确独立人物资料','fields':{'place':p,'profile':{'name':'独立来者','occupation':'旅人','aspirations':['独立寻找住所'],'personality':{},'values':['自主生活'],'fears':[],'curiosity':.4,'prudence':.7,'preferences':{}},'initial_inventory':{},'costs':[{'asset':'balances:contribution','quantity':2}]}}
 def assert_no_write(self,k,func):
    before=k.records();state=k.verify();tip=k.db.execute('SELECT hash FROM log ORDER BY seq DESC LIMIT 1').fetchone()
    with self.assertRaises(ValueError):func()
    self.assertEqual(k.records(),before);self.assertEqual(k.verify(),state);self.assertEqual(tip,k.db.execute('SELECT hash FROM log ORDER BY seq DESC LIMIT 1').fetchone())
 def test_v1_historical_claim_receipt_and_hash_preserved(self):
    raw=author_v1();raw['domain_config']={'schema':'TW-domain-1','rules':[{'id':'prior_claim','title':'合成旧一次确认','source':'合成V1历史作者配置','once':True,'trigger':{'kind':'claim'},'conditions':[],'effects':[{'target':'balances','key':'contribution','amount':1,'cap':None}]}],'reserves':{}}
    w=self.world(raw);k=w.kernel;prior=ledger.apply(k,'a','prior-event',len(k.records()),'prior_claim');prefix=k.db.execute('SELECT seq,body,hash FROM log ORDER BY seq').fetchall();before=k.verify()['domain'];d=exchange();r,c=self.configure(k,d,'upgrade1');s=k.verify()['domain']
    self.assertEqual(s['schema'],'TW-domain-2');self.assertEqual(s['claims'],before['claims']);self.assertEqual(s['receipts'],before['receipts']);self.assertEqual(s['evidence_used'],before['evidence_used']);self.assertEqual(s['rules'][0],before['rules'][0]);self.assertEqual(s['balances']['contribution']['amount'],11)
    self.assertEqual(k.db.execute('SELECT seq,body,hash FROM log WHERE seq<=? ORDER BY seq',(len(prefix),)).fetchall(),prefix)
    self.assertEqual(s['inventory']['guide']['amount'],1);self.assertEqual(s['reserves']['inventory:guide']['amount'],2)
    self.settle(k,c,'new-shop');after=k.verify()['domain'];self.assertEqual(after['balances']['contribution']['amount'],9);self.assertEqual(after['receipts'][0],prior)
    self.assert_no_write(k,lambda:ledger.apply(k,'a','prior-again',len(k.records()),'prior_claim'))
 def test_explicit_confirmation_idempotency_and_collision(self):
    w=self.world();k=w.kernel;d=exchange();rev,c=self.pre(k,d)
    self.assert_no_write(k,lambda:commit_rule(k,'a','req1',rev,d,c))
    self.assert_no_write(k,lambda:commit_rule(k,'b','req1',rev,d,c,confirmed=True))
    fake=copy.deepcopy(c);fake['funding_transfers'][0]['reserve_after']=99;fake['candidate_sha256']=ledger.digest({k:v for k,v in fake.items() if k!='candidate_sha256'})
    self.assert_no_write(k,lambda:commit_rule(k,'a','req1',rev,d,fake,confirmed=True))
    committed=commit_rule(k,'a','req1',rev,d,c,confirmed=True);n=len(k.records());self.assertEqual(committed,commit_rule(k,'a','req1',rev,d,c,confirmed=True));self.assertEqual(n,len(k.records()))
    self.assert_no_write(k,lambda:commit_rule(k,'a','req1',rev,{**d,'title':'变更'},c,confirmed=True))
    self.assert_no_write(k,lambda:self.settle(k,c,'req1'))
    self.settle(k,c,'purchase1');d2=draw();r2,c2=self.pre(k,d2)
    self.assert_no_write(k,lambda:commit_rule(k,'a','purchase1',r2,d2,c2,confirmed=True))
    w.player_turn('a',{'kind':'wait'},r2);self.assert_no_write(k,lambda:commit_rule(k,'a','stale',r2,d2,c2,confirmed=True))
 def test_v1_v2_v3_combined_real_execution_and_independence(self):
    w=self.world(fast=True);k=w.kernel;prefix=k.db.execute('SELECT seq,body,hash FROM log ORDER BY seq').fetchall();d=exchange();r,c=self.configure(k,d,'config-shop');self.settle(k,c,'shop1');self.settle(k,c,'shop2')
    self.assert_no_write(k,lambda:self.settle(k,c,'overshop'))
    d2=draw();r2,c2=self.configure(k,d2,'config-draw');self.settle(k,c2,'draw1');self.settle(k,c2,'draw2');self.settle(k,c2,'draw3')
    self.assert_no_write(k,lambda:self.settle(k,c2,'overdraw'))
    before=k.verify();ds=before['domain'];self.assertEqual(ds['draw_counts'][c2['rule']['id']],3);self.assertEqual(ds['balances']['contribution']['amount'],3)
    r3,c3=self.configure(k,self.summon(k),'config-summon');s=k.verify()['domain'];self.assertEqual(s['schema'],'TW-domain-3');self.assertEqual(s['draw_counts'],ds['draw_counts']);self.assertEqual(s['receipts'],ds['receipts']);self.assertEqual(s['claims'],ds['claims']);self.assertEqual(len(k.verify()['actors']),len(before['actors']))
    rr=self.settle(k,c3,'actual-arrival');new=rr['spawned']['actor_id'];state=k.verify();self.assertIn(new,state['actors']);self.assertEqual(len(state['actors']),len(before['actors'])+1);self.assertNotIn(new,{m for g in state['civilization']['groups'].values() for m in g['members']});self.assertEqual(state['domain']['balances']['contribution']['amount'],1)
    self.assert_no_write(k,lambda:self.settle(k,c3,'second-arrival'))
    self.assertEqual(k.db.execute('SELECT seq,body,hash FROM log WHERE seq<=? ORDER BY seq',(len(prefix),)).fetchall(),prefix)
    for _ in range(3):w.player_turn('a',{'kind':'wait'},len(k.records()))
    self.assertTrue(civilization.conservation(k.verify()['civilization'])['ok']);self.assertEqual(len(k.verify()['domain']['config_receipts']),3);self.assertIn(new,k.verify()['actors'])
 def test_native_sqlite_backup_full_config_replay_and_reseal_rejects(self):
    with tempfile.TemporaryDirectory(prefix='config-native-') as tmp:
        path=Path(tmp);ident=uuid.uuid4().hex
        with closing(FastWorld(path/(ident+'.sqlite'),offline=True,mode='multi')) as w:
            initialize_portable(w,parse_portable(author_v1()),confirmed=True);k=w.kernel
            _,a=self.configure(k,exchange(),'cfg-shop');self.settle(k,a,'purchase');_,b=self.configure(k,draw(),'cfg-draw');self.settle(k,b,'draw1');_,c=self.configure(k,self.summon(k),'cfg-summon');self.settle(k,c,'arrive')
            for _ in range(2):w.player_turn('a',{'kind':'wait'},len(k.records()))
            events=k.records();state=k.verify();tip=k.db.execute('SELECT hash FROM log ORDER BY seq DESC LIMIT 1').fetchone()
        with closing(LiteWorld(path/(ident+'.sqlite'),offline=True)) as w:
            self.assertEqual(w.kernel.records(),events);self.assertEqual(w.kernel.verify(),state)
        out=backup.export_world(path,ident);new=backup.import_world(path,out['content']);self.assertNotEqual(ident,new['id'])
        with closing(FastWorld(path/(new['id']+'.sqlite'),offline=True)) as w:
            self.assertEqual(w.kernel.records(),events);self.assertEqual(w.kernel.verify(),state);self.assertEqual(w.kernel.db.execute('SELECT hash FROM log ORDER BY seq DESC LIMIT 1').fetchone(),tip)
        self.assertEqual(backup.export_world(path,new['id'])['content'],out['content'])
        for mutate in [lambda e:e['command']['candidate']['funding_transfers'][0].__setitem__('reserve_after',888),lambda e:e['command'].__setitem__('confirmed',False),lambda e:e['receipt'].__setitem__('to_schema','TW-domain-3'),lambda e:e.__setitem__('next','a'*64),lambda e:e['command']['candidate'].__setitem__('source_digest','b'*64)]:
            bad=copy.deepcopy(events);event=next(e for e in bad if e['kind']=='domain_rule_config');mutate(event);before=set(path.glob('*.sqlite'))
            with self.assertRaises(backup.BackupError):backup.import_world(path,dump(backup._seal(bad,'multi')))
            self.assertEqual(set(path.glob('*.sqlite')),before)
 def test_replace_only_unused_preserves_audit(self):
    w=self.world();k=w.kernel;_,c=self.configure(k,exchange(),'new');d=exchange(id=c['rule']['id'],operation='replace_unexecuted',funding=[]);d['fields']['costs'][0]['quantity']=1
    r,c2=self.configure(k,d,'replace');self.assertEqual(r['previous_rule_sha256'],ledger.digest(c['rule']));self.assertEqual(len(k.verify()['domain']['rules']),1);self.settle(k,c2,'buy')
    before=k.records();view=preview_rule(k,'a',len(before),d);self.assertFalse(view['can_commit']);self.assertEqual(view['errors'][0]['code'],'historic_rule');self.assertEqual(k.records(),before)
 def test_configuration_fact_owner_only_and_audit(self):
    from engine import narrative
    w=self.world(fast=True);k=w.kernel;before=len(k.records());info=inspect_sources(k,'a',before)
    self.assertTrue(info['current_place_label']);self.assertEqual(info['arrival_supply_options'],[]);self.assertEqual(info['configuration_history'],[])
    r,c=self.configure(k,exchange(),'configuration')
    bundle=k.collect('actor','a',before,len(k.records()));facts=bundle['facts'];self.assertEqual(len(facts),1);self.assertEqual(facts[0]['kind'],'domain_rule_configured');self.assertEqual(facts[0]['config_operation'],'add');self.assertNotIn('合成作者',facts[0]['sentence'])
    self.assertNotIn('draft',json.dumps(facts));self.assertNotIn('candidate',json.dumps(facts));self.assertIn('尚未触发',facts[0]['sentence'])
    npc=next(x for x in k.verify()['actors'] if x!='a');self.assertEqual(k.collect('actor',npc,before,len(k.records()))['facts'],[]);self.assertEqual(k.collect('god',None,before,len(k.records()))['facts'],[])
    history=inspect_sources(k,'a',len(k.records()))['configuration_history'];self.assertEqual(history[0]['rule_id'],c['rule']['id']);self.assertNotIn('command',history[0]);self.assertEqual(history[0]['revision'],r['revision'])
 def test_abort_preserves_fastkernel_cache_and_gift_reservation(self):
    raw=author_v1();raw['inventory']['items'][0]['reserved_for_gift']=2;w=self.world(raw,fast=True);k=w.kernel
    d=exchange(funding=[{'asset':'inventory:guide','quantity':1,'source':'owner'}]);rev,c=self.pre(k,d);bad=copy.deepcopy(d);bad['funding'][0]['quantity']=3
    self.assert_no_write(k,lambda:commit_rule(k,'a','try',rev,bad,c,confirmed=True));commit_rule(k,'a','try',rev,d,c,confirmed=True)
    self.assertEqual(k.verify()['domain']['inventory']['guide']['amount'],2);self.assertEqual(k.verify()['domain']['reserves']['inventory:guide']['amount'],1)

if __name__=='__main__':unittest.main()
