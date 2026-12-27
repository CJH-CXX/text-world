import copy,json,tempfile,unittest,sys
from pathlib import Path
base=Path(__file__).resolve().parents[2];sys.path.insert(0,str(base/'mobile_integration/assets'))
from portable_engine import portable
from performance import FastWorld,FastKernel
from domain_ledger import DomainError,view,apply
from domain_gifts import execute
from engine.runtime import RuleAgent
from world_backup import export_world,import_world
ID='9'*32
class Provider:
    def __init__(self,accept):self.accept=accept;self.seen=[]
    def __call__(self,inst,p,limit):
        self.seen.append(copy.deepcopy(p))
        return ({'action':{'kind':'domain_gift_response','offer':p['gift_inbox'][0]['id'],'accept':self.accept},'beliefs':[]} if p.get('gift_inbox') else RuleAgent()(p)),{}
class Gifts(unittest.TestCase):
    def build(self,accept=True,returns=False,direct=True):
        td=tempfile.TemporaryDirectory();self.addCleanup(td.cleanup);path=Path(td.name)/(ID+'.sqlite')
        raw=json.loads((base/'portable_engine/examples/synthetic_domain_config_world.json').read_text())
        raw['domain_config']={'schema':'TW-domain-4','rules':[],'reserves':{},'m9_reserves':{},'gift_policy':{'max_pending':4,'max_quantity':10}}
        raw['inventory']['items'][0]['quantity']=5
        p=portable.normalize(portable.parse(json.dumps(raw)));self.target=next(i['id'] for i in p['characters'] if i['location_id']==p['player']['location_id']);self.other=next(i['id'] for i in p['characters'] if i['id']!=self.target)
        if returns:
            raw['characters'][0]['master']='a' if direct else 'another'
            raw['domain_config']['reserves']={'inventory:gem':{'label':'晶石奖励储备','amount':3}}
            raw['domain_config']['rules']=[{'id':'returngift','title':'真实亲传赠礼返还','source':'合成规则','once':False,'trigger':{'kind':'direct_gift','item':'guide','target':self.target,'direct_attribute':'master'},'conditions':[],'effects':[{'target':'inventory','key':'gem','amount':1,'cap':None},{'target':'reserves','key':'inventory:gem','amount':-1,'cap':None}]}]
            p=portable.normalize(portable.parse(json.dumps(raw)))
        provider=Provider(accept);w=FastWorld(path,mode='multi',model_client=provider,offline=False);self.addCleanup(w.close);portable.initialize(w,portable.compile(p),confirmed=True)
        return w,path,provider
    def offer(self,w,n=2):
        return execute(w.kernel,'a','offer1',w.kernel.revision(),'invite',target=self.target,item='guide',quantity=n)
    def test_accept_private_roundtrip(self):
        w,path,f=self.build();r=self.offer(w);self.assertEqual(view(w.kernel,'a')['inventory']['guide']['amount'],3)
        self.assertEqual(w.view(self.target)['gift_inbox'][0]['id'],r['offer']);self.assertFalse(w.view(self.other)['gift_inbox']);self.assertFalse(w.view('a')['gift_inbox']);
        rev=w.kernel.revision()
        with self.assertRaises(ValueError):w.step('a',{'kind':'domain_gift_response','offer':r['offer'],'accept':True})
        self.assertEqual(w.kernel.revision(),rev)
        for _ in range(4):
            w.step('a',{'kind':'wait'})
            if w.kernel.state()['domain']['gifts'][r['offer']]['status']=='accepted':break
        s=w.kernel.verify();self.assertEqual(s['domain']['gifts'][r['offer']]['status'],'accepted');self.assertEqual(w.view(self.target)['domain_received_assets']['guide']['amount'],2)
        self.assertEqual(w.view(self.other)['domain_received_assets'],{});self.assertTrue(any(p.get('gift_inbox') for p in f.seen))
        for a in ('a',self.target):
            facts=w.kernel.collect('actor',a,after=1)['facts']
            self.assertTrue(any(f['kind']=='domain_gift' for f in facts));self.assertTrue(any(f['kind']=='domain_gift_response' for f in facts))
            self.assertTrue(any(x['id']=='gift-response:'+r['offer'] for x in w.kernel.state()['inbox'][a]))
        self.assertFalse(any(f['kind'] in ('domain_gift','domain_gift_response') for f in w.kernel.collect('actor',self.other,after=1)['facts']))
        self.assertEqual(execute(w.kernel,'a','offer1',1,'invite',target=self.target,item='guide',quantity=2),r)
        c=export_world(path.parent,ID)['content'];result=import_world(path.parent,c);k=FastKernel(path.parent/(result['id']+'.sqlite'));self.addCleanup(k.db.close);self.assertEqual(k.verify(),s)
    def test_cancel_restore_and_locality(self):
        w,_,_=self.build();rev=w.kernel.revision()
        with self.assertRaises(DomainError):execute(w.kernel,'a','wrong',rev,'invite',target=self.other,item='guide',quantity=1)
        with self.assertRaises(DomainError):self.offer(w,6)
        self.assertEqual(w.kernel.revision(),rev);r=self.offer(w)
        execute(w.kernel,'a','cancel1',w.kernel.revision(),'cancel',offer=r['offer']);self.assertEqual(view(w.kernel,'a')['inventory']['guide']['amount'],5);self.assertFalse(w.view(self.target)['gift_inbox'])
        with self.assertRaises(DomainError):execute(w.kernel,'a','cancel2',w.kernel.revision(),'cancel',offer=r['offer'])
    def test_reject_restore(self):
        w,_,_=self.build(False);r=self.offer(w)
        for _ in range(4):
            w.step('a',{'kind':'wait'})
            if w.kernel.state()['domain']['gifts'][r['offer']]['status']=='rejected':break
        self.assertEqual(view(w.kernel,'a')['inventory']['guide']['amount'],5);self.assertEqual(w.view(self.target)['domain_received_assets'],{})
        self.assertEqual(w.kernel.verify()['domain']['gifts'][r['offer']]['status'],'rejected')
    def test_gift_reward_only_accepted_and_no_split_repeat(self):
        w,_,_=self.build(returns=True);r=self.offer(w)
        with self.assertRaises(DomainError):apply(w.kernel,'a','reward1',w.kernel.revision(),'returngift',{'seq':r['revision'],'id':r['offer']})
        for _ in range(4):
            w.step('a',{'kind':'wait'})
            if w.kernel.state()['domain']['gifts'][r['offer']]['status']=='accepted':break
        ev={'seq':w.kernel.revision(),'id':r['offer']}
        apply(w.kernel,'a','reward1',w.kernel.revision(),'returngift',ev)
        self.assertEqual(view(w.kernel,'a')['inventory']['gem']['amount'],1)
        with self.assertRaises(DomainError):apply(w.kernel,'a','reward2',w.kernel.revision(),'returngift',ev)
        with self.assertRaises(ValueError):self.build(returns=True,direct=False)
if __name__=='__main__':unittest.main()
