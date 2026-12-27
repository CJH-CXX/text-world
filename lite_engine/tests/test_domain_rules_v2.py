"""Synthetic V2 commerce and independent actor-bound actual domain training.
No user data, real money, external model, or generated fake NPC.
"""
import copy,unittest
from engine.acwk import Kernel
from engine.genesis import build
from performance import FastKernel
from domain_ledger import attach_root,validate_seed,view,apply,apply_actor_training,replay,DomainError

def attr(label,t,value):return {'label':label,'type':t,'value':value,'scope':'private'}
def amt(label,n):return {'label':label,'amount':n}
def fx(scope,k,n):return {'target':scope,'key':k,'amount':n,'cap':None}
def cost(n):return [fx('balances','credit',-n),fx('reserves','balances:credit',n)]
def prize(k,n=1):return [fx('inventory',k,n),fx('reserves','inventory:'+k,-n)]
def rule(id,t,effects):
    return {'id':id,'title':id,'source':'synthetic confirmed ruleset','once':False,'trigger':t,'conditions':[],'effects':effects}
def seed():
    return {'schema':'TW-domain-2','owner':'a',
            'attributes':{'power':attr('领域修习值','integer',100),'unit':attr('单位','text','训练刻')},
            'balances':{'credit':amt('虚拟点数',50)},'inventory':{'guide':amt('手册',0),'gem':amt('晶石',0),'rare':amt('矿石',0)},
            'reserves':{'balances:credit':amt('虚拟点数回收库',0),'inventory:guide':amt('手册库存',2),'inventory:gem':amt('晶石奖池',2),'inventory:rare':amt('矿石奖池',1)},
            'entities':{'b':{'kind':'character','label':'合成居民','attributes':{'power':attr('居民修习值','integer',10),'unit':attr('单位','text','训练刻'),'master':attr('已确认亲传关系','text','a')}}},
            'rules':[
                rule('shop',{'kind':'exchange'},cost(7)+prize('guide')),
                rule('draw',{'kind':'draw','prizes':[{'id':'gem','title':'晶石','weight':4,'effects':prize('gem')},{'id':'rare','title':'矿石','weight':1,'effects':prize('rare')}]},cost(5)),
                rule('practice',{'kind':'training','actor':'b','attribute':'power','unit_attribute':'unit','unit':'训练刻','minutes':60,'gain':7,'cap':100},[]),
                rule('feedback',{'kind':'cultivation_feedback','actor':'b','training_rule':'practice','owner_attribute':'power','owner_unit_attribute':'unit','unit':'训练刻','direct_attribute':'master','group':'club','multiplier':10,'cap':150},[])
            ]}
def make(sd=None,world_only=False):
    sd=seed() if sd is None else sd
    sc=build('合成独立世界',genre='urban')['scenario'];ws=sc['world_state'];c=sc['civilization']
    ws['positions']['b']=ws['positions']['a']
    c['groups']={'club':{'type':'informal','place':ws['positions']['a'],'founder':'a','members':{'a':'founder','b':'member'},'vault':{}}}
    if world_only:
        ws['items']['realgift']={'owner':'a','holder':'a'}
        sc.pop('civilization')
    k=FastKernel(':memory:')
    class Port:
        db=k.db;records=staticmethod(k.records)
        def append(self,root):attach_root(root,sd);k.append(root)
    Kernel.init(Port(),**sc);return k
def rev(k):return k.revision()
def batch(k,actor,action):
    return k.step(None,autonomous=True,force_actor=actor,
        batch_decide=lambda packets:[{'action':action if p['actor']==actor else {'kind':'wait'},'beliefs':[]} for p in packets])
def asset_total(s,scope,id):
    return s[scope][id]['amount']+s['reserves'][scope+':'+id]['amount']
class DomainV2Tests(unittest.TestCase):
    def world(self,s=None):
        k=make(s);self.addCleanup(k.db.close);return k
    def test_repeated_shop_finite_and_idempotent(self):
        k=self.world();s=k.verify()['domain'];totals={key:asset_total(s,*key) for key in [('balances','credit'),('inventory','guide')]}
        menu=next(x for x in view(k,'a')['rules'] if x['id']=='shop')
        self.assertTrue(menu['available']);self.assertEqual(menu['stock'],2);self.assertEqual(menu['costs'][0]['amount'],7);self.assertEqual(menu['costs'][0]['owned'],50)
        first=apply(k,'a','shop1',rev(k),'shop')
        self.assertEqual(apply(k,'a','shop1',1,'shop'),first)
        apply(k,'a','shop2',rev(k),'shop')
        p=view(k,'a');self.assertEqual(p['balances']['credit']['amount'],36);self.assertEqual(p['inventory']['guide']['amount'],2)
        self.assertFalse(next(x for x in p['rules'] if x['id']=='shop')['available'])
        before=rev(k)
        with self.assertRaises(DomainError):apply(k,'a','shop3',before,'shop')
        self.assertEqual(rev(k),before)
        state=k.verify()['domain'];self.assertEqual({key:asset_total(state,*key) for key in totals},totals)
    def test_draw_request_id_cannot_select_outcome_or_skip_cost(self):
        a=self.world();b=self.world();proof=[]
        for i in range(3):
            x=apply(a,'a','alpha'+str(i),rev(a),'draw');y=apply(b,'a','any-other-id'+str(i),rev(b),'draw')
            self.assertEqual(x['draw'],y['draw']);self.assertEqual(x['draw']['index'],i);proof.append(x['draw']['prize'])
            self.assertEqual(apply(a,'a','alpha'+str(i),1,'draw'),x)
        self.assertCountEqual(proof,['gem','gem','rare'])
        state=a.verify()['domain'];self.assertEqual(state['draw_counts']['draw'],3)
        self.assertEqual(state['balances']['credit']['amount'],35)
        self.assertEqual(asset_total(state,'balances','credit'),50)
        self.assertEqual(asset_total(state,'inventory','gem'),2)
        self.assertEqual(asset_total(state,'inventory','rare'),1)
        before=rev(a)
        with self.assertRaises(DomainError):apply(a,'a','try-empty',before,'draw')
        self.assertEqual(rev(a),before);self.assertEqual(a.verify()['domain']['draw_counts']['draw'],3);self.assertEqual(view(a,'a')['balances']['credit']['amount'],35)
    def test_draw_inadequate_virtual_cost_no_charge(self):
        s=seed();s['balances']['credit']['amount']=4;k=self.world(s);before=rev(k)
        with self.assertRaises(DomainError):apply(k,'a','too-poor',before,'draw')
        self.assertEqual(rev(k),before);self.assertEqual(view(k,'a')['balances']['credit']['amount'],4)
        self.assertEqual(k.verify()['domain']['draw_counts'],{})
    def test_actor_training_real_time_feedback_cap_and_privacy(self):
        k=self.world()
        with self.assertRaises(DomainError):apply(k,'b','impersonation',rev(k),'practice')
        with self.assertRaises(DomainError):apply(k,'a','force-other',rev(k),'practice')
        st=apply_actor_training(k,'b','actual-start',rev(k),'practice')
        self.assertEqual(st['training']['phase'],'started')
        reference={'seq':st['revision'],'id':'actual-start'}
        with self.assertRaises(DomainError):apply_actor_training(k,'b','instant',rev(k),'practice',reference)
        self.assertEqual(view(k,'a')['receipts'],[])
        self.assertEqual(view(k,'a')['attributes']['power']['value'],100)
        batch(k,'b',{'kind':'wait'})
        end=apply_actor_training(k,'b','actual-end',rev(k),'practice',reference)
        self.assertEqual(end['training']['phase'],'completed');self.assertEqual(end['training']['growth'],7)
        before=rev(k)
        offer=next(x for x in view(k,'a')['rules'] if x['id']=='feedback');self.assertTrue(offer['available']);self.assertEqual(offer['eligible_evidence'][0]['evidence'],{'seq':end['revision'],'id':'actual-end'});self.assertEqual(view(k,'a')['attributes']['power']['value'],100)
        with self.assertRaises(DomainError):apply(k,'a','fake-herb-feedback',before,'feedback',{'seq':before-1,'id':'not-domain'})
        rec=apply(k,'a','limited-feedback',before,'feedback',{'seq':end['revision'],'id':'actual-end'})
        self.assertEqual(rec['feedback'],{'unit':'训练刻','multiplier':10,'training_gain':7,'gross':70,'credited':50,'capped':20})
        self.assertEqual(view(k,'a')['attributes']['power']['value'],150)
        self.assertEqual(len(view(k,'a')['receipts']),1)
        with self.assertRaises(DomainError):apply(k,'a','repeat-feedback',rev(k),'feedback',{'seq':end['revision'],'id':'actual-end'})
        self.assertEqual(replay(k.records()),k.verify()['domain'])
    def test_other_action_interrupts_and_non_direct_refused(self):
        k=self.world();st=apply_actor_training(k,'b','start',rev(k),'practice')
        r=batch(k,'b',{'kind':'civ_harvest','resource':'water','amount':1})
        self.assertEqual(next(x for x in r if x['actor']=='b')['status'],'accepted')
        e=apply_actor_training(k,'b','end',rev(k),'practice',{'seq':st['revision'],'id':'start'})
        self.assertEqual(e['training']['phase'],'interrupted');self.assertEqual(e['training']['growth'],0)
        with self.assertRaises(DomainError):apply(k,'a','bad-feedback',rev(k),'feedback',{'seq':e['revision'],'id':'end'})
        s=seed();s['entities']['b']['attributes']['master']['value']='another'
        with self.assertRaises(DomainError):validate_seed(s)
        s=seed();s['rules'][3]['trigger']['unit']='unverified'
        with self.assertRaises(DomainError):validate_seed(s)
    def test_direct_gift_actual_transfer_no_repeat(self):
        s=seed();s['rules'].append(rule('return',{'kind':'direct_gift','item':'realgift','target':'b','direct_attribute':'master'},prize('guide')))
        k=make(s,world_only=True);self.addCleanup(k.db.close)
        r=batch(k,'a',{'kind':'give','item':'realgift','target':'b'});own=next(x for x in r if x['actor']=='a')
        self.assertEqual(own['status'],'accepted')
        ev={'seq':rev(k),'id':own['id']};apply(k,'a','return1',rev(k),'return',ev)
        self.assertEqual(view(k,'a')['inventory']['guide']['amount'],1)
        with self.assertRaises(DomainError):apply(k,'a','return2',rev(k),'return',ev)
        s['entities']['b']['attributes']['master']['value']='another'
        with self.assertRaises(DomainError):validate_seed(s)
    def test_unfunded_or_executable_prose_rejected(self):
        s=seed();s['rules'][0]['effects'].pop()
        with self.assertRaises(DomainError):validate_seed(s)
        s=seed();s['reserves']['inventory:gem']['amount']=None
        with self.assertRaises(DomainError):validate_seed(s)
        s=seed();s['rules'][1]['trigger']['prizes'][0]['weight']='choose rare'
        with self.assertRaises(DomainError):validate_seed(s)
if __name__=='__main__':unittest.main()
