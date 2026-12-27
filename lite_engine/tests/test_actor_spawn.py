"""V030 synthesized author-confirmed summon, actual native export/reimport.
No actual user world, private name, API, or model charge in the fixture.
"""
import copy,json,tempfile,unittest,sys
from pathlib import Path
base=Path(__file__).resolve().parents[2];sys.path.insert(0,str(base/'mobile_integration/assets'))
from portable_engine import portable
from performance import FastWorld,FastKernel
from engine.acwk import Kernel
from engine import civilization
from engine.runtime import RuleAgent
from domain_ledger import apply,view,DomainError
from world_backup import export_world,import_world,_seal,_verify_envelope,_replay,BackupError

WORLD_ID='8'*32
def fixture(stock=3):
    raw=json.loads((base/'portable_engine/examples/synthetic_domain_config_world.json').read_text())
    initial=portable.normalize(portable.parse(json.dumps(raw,ensure_ascii=False)));place=initial['player']['location_id']
    profile={'name':'合成来客','occupation':'独立旅者','aspirations':['寻找长期生计'],'personality':{'trust':.4,'cooperation':.6},'values':['自行决定'],'fears':[],'curiosity':.7,'prudence':.6,'preferences':{'purpose':.7,'security':.6}}
    raw['domain_config']={'schema':'TW-domain-3','reserves':{'balances:contribution':{'label':'虚拟积分回收库','amount':0}},'m9_reserves':{place:{'food':stock,'water':stock}},
         'rules':[{'id':'summon1','title':'邀来独立旅者','source':'合成确认召唤条款','once':True,'trigger':{'kind':'summon','profile':profile,'place':place,'initial_inventory':{'food':1,'water':1}},'conditions':[],
         'effects':[{'target':'balances','key':'contribution','amount':-3,'cap':None},{'target':'reserves','key':'balances:contribution','amount':3,'cap':None}]}]}
    return portable.compile(portable.normalize(portable.parse(json.dumps(raw,ensure_ascii=False))))
class SpawnTests(unittest.TestCase):
    def build(self,stock=3,client=None,mode='ultra',offline=True):
        td=tempfile.TemporaryDirectory();self.addCleanup(td.cleanup);root=Path(td.name);path=root/(WORLD_ID+'.sqlite')
        w=FastWorld(path,mode=mode,model_client=client,offline=offline);self.addCleanup(w.close);portable.initialize(w,fixture(stock),confirmed=True);return w,path
    def test_actor_real_and_strict_native_roundtrip(self):
        w,path=self.build();initial=w.kernel.verify();before=w.kernel.revision()
        preview=next(x for x in view(w.kernel,'a')['rules'] if x['id']=='summon1');self.assertTrue(preview['available']);self.assertEqual(preview['arrival_preview']['status'],'not_executed');self.assertNotIn('actor_id',preview['arrival_preview']);self.assertEqual(w.kernel.revision(),before)
        r=apply(w.kernel,'a','spawn-first',before,'summon1');a=r['spawned']['actor_id'];s=w.kernel.verify()
        self.assertEqual(len(s['actors']),len(initial['actors'])+1)
        self.assertEqual(w.view(a)['civilization']['inventory'],{'food':1,'water':1});self.assertEqual(w.view(a)['civilization']['cash'],0)
        self.assertIn(a,s['social']);self.assertIn(a,s['memory']);self.assertIn(a,s['cognition']);self.assertEqual(s['beliefs'][a],{})
        self.assertEqual(view(w.kernel,'a')['balances']['contribution']['amount'],7)
        self.assertEqual(s['civilization']['reserves'][r['spawned']['place']]['food'],2)
        self.assertTrue(civilization.conservation(s['civilization'])['ok'])
        self.assertFalse(any(a in g['members'] for g in s['civilization']['groups'].values()))
        self.assertEqual(s['social'][a]['ties'],{})
        self.assertNotIn('inventory',r['spawned']);self.assertNotIn('profile',r['spawned'])
        self.assertEqual(w.kernel.collect('actor','a',after=before)['facts'][0]['kind'],'actor_spawn')
        self.assertIn('合成来客',w.kernel.collect('actor','a',after=before)['facts'][0]['sentence'])
        self.assertIn('实际到达',w.kernel.collect('actor',a,after=before)['facts'][0]['sentence'])
        other=next(i for i in s['actors'] if i not in ('a',a))
        self.assertFalse(any(x['kind']=='actor_spawn' for x in w.kernel.collect('actor',other,after=before)['facts']))
        self.assertFalse(any(x['kind']=='domain_receipt' for x in w.kernel.collect('actor',a,after=before)['facts']))
        own_cost=w.kernel.collect('actor','a',after=before)['facts'][1]
        self.assertEqual(own_cost['kind'],'domain_receipt');self.assertIn('10 → 7',own_cost['sentence'])
        for _ in range(4):w.step('a',{'kind':'wait'})
        self.assertGreater(len(w.kernel.verify()['history'][a]),0)
        later=w.kernel.collect('actor',a,after=r['revision']);self.assertEqual(later['actor'],a)
        self.assertEqual(later['source_hash'],w.kernel.prefix_digest(w.kernel.revision()))
        self.assertEqual(apply(w.kernel,'a','spawn-first',before,'summon1'),r)
        with self.assertRaises(DomainError):apply(w.kernel,'a','new-request',w.kernel.revision(),'summon1')
        tip=w.kernel.prefix_digest(w.kernel.revision());logged=w.kernel.records()
        content=export_world(path.parent,WORLD_ID)['content']
        result=import_world(path.parent,content)
        self.assertNotEqual(result['id'],WORLD_ID)
        imported=FastKernel(path.parent/(result['id']+'.sqlite'));self.addCleanup(imported.db.close)
        self.assertEqual(imported.records(),logged);self.assertEqual(imported.prefix_digest(imported.revision()),tip)
        self.assertEqual(imported.verify(),w.kernel.verify())
    def test_empty_arrival_stock_no_actor_or_cost(self):
        w,_=self.build(stock=0);before=w.kernel.revision();old=w.kernel.verify()
        with self.assertRaises(DomainError):apply(w.kernel,'a','invalid-no-stock',before,'summon1')
        self.assertEqual(w.kernel.revision(),before);self.assertEqual(w.kernel.verify(),old)
        self.assertEqual(view(w.kernel,'a')['balances']['contribution']['amount'],10)
    def test_deterministic_id_and_private_decision_packet(self):
        class Provider:
            def __init__(self):self.requests=[]
            def __call__(self,inst,data,limit):
                self.requests.append(copy.deepcopy(data));return RuleAgent()(data),{}
        f=Provider();a,_=self.build(client=f,mode='multi',offline=False);b,_=self.build()
        ra=apply(a.kernel,'a','one-id',a.kernel.revision(),'summon1');rb=apply(b.kernel,'a','different-id',b.kernel.revision(),'summon1')
        self.assertEqual(ra['spawned']['actor_id'],rb['spawned']['actor_id'])
        new=ra['spawned']['actor_id']
        for _ in range(3):a.step('a',{'kind':'wait'})
        self.assertTrue(any(x.get('actor')==new for x in f.requests))
        self.assertTrue(all('portable_world' not in x and 'domain' not in x for x in f.requests))
    def test_resealed_bad_spawn_is_rejected_by_strict_replay(self):
        w,path=self.build()
        apply(w.kernel,'a','r1',w.kernel.revision(),'summon1')
        forged=copy.deepcopy(w.kernel.records())
        event=next(x for x in forged if x['kind']=='actor_spawn')
        event['spawn']['profile']['name']='伪造来客'
        sealed=_seal(forged,w.mode)
        _verify_envelope(sealed)
        with self.assertRaises(BackupError):_replay(path.parent/'forged.sqlite',sealed)
        self.assertEqual(view(w.kernel,'a')['balances']['contribution']['amount'],7)
if __name__=='__main__':unittest.main()
