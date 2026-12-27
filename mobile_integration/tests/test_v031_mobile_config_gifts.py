"""Real mobile V4 auth/token, gift escrow and private independent NPC response.
Synthetic local decision replacement is explicitly a test double; no paid calls."""
import copy,hashlib,json,os,sys,tempfile,unittest,uuid
from pathlib import Path
from contextlib import closing
from unittest.mock import patch
BASE=Path(__file__).resolve().parents[1]
sys.path[:0]=[os.environ['TW_TEST_PACKAGE_ROOT']] if 'TW_TEST_PACKAGE_ROOT' in os.environ else [str(BASE/'assets'),str(BASE.parent),str(BASE.parent/'lite_engine')]
import mobile
import lite
from performance import FastWorld
from engine.runtime import RuleAgent

def ident():return uuid.uuid4().hex
def source():
 r=json.loads((BASE.parent/'portable_engine/examples/synthetic_domain_config_world.json').read_text())
 r.pop('domain_config');r['characters'][0]['master']='a';r['inventory']['items'][0]['quantity']=8;r['inventory']['items'][1]['quantity']=4;r['inventory']['items'][2]['quantity']=1
 return r
def policy():
 return {'kind':'gift_policy','operation':'enable_gifts','author_note':'合成作者明确赠礼邀请范围','fields':{'max_pending':4,'max_quantity':10}}

class Bridge(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name);self.addCleanup(mobile.WORLD_POOL.close)
 def q(self,op,**kw):return mobile.handle({'op':op,'root':str(self.root),**kw})
 def import_data(self,raw,kind='external_json',mode='multi'):
  raw=raw if isinstance(raw,str) else json.dumps(raw,ensure_ascii=False);p=self.q('portable_preview',kind=kind,content=raw,source_digest=hashlib.sha256(raw.encode()).hexdigest())
  self.assertTrue(p['can_confirm'],p)
  return self.q('portable_confirm',token=p['token'],source_digest=p['source_digest'],mode=mode,confirmed=True)['id']
 def records(self,i):
  with closing(FastWorld(self.root/(i+'.sqlite'),offline=True)) as w:return w.kernel.records()
 def state(self,i):
  with closing(FastWorld(self.root/(i+'.sqlite'),offline=True)) as w:return w.kernel.verify()
 def config_preview(self,i,draft):
  r=self.q('read',id=i);p=self.q('rule_config_preview',id=i,revision=r['revision'],draft=draft,online=True,key='SYNTHETIC-DO-NOT-CALL')
  self.assertTrue(p['ready_for_confirmation'] and p['can_commit'],p);self.assertRegex(p['token'],r'^[0-9a-f]{32}$');return p
 def conf_args(self,i,p,req=None):
  return dict(id=i,revision=p['revision'],token=p['token'],candidate_sha256=p['candidate']['candidate_sha256'],request=req or ident(),confirmed=True)
 def config(self,i,draft):
  p=self.config_preview(i,draft);return self.q('rule_config_confirm',**self.conf_args(i,p)),p
 def test_token_binding_author_confirm_and_actual_config_notice(self):
  i=self.import_data(source());other=self.import_data(source());before=self.records(i);other_before=self.records(other)
  with patch.object(lite.DeepSeek,'__call__',side_effect=AssertionError('unapproved external call')):
   p=self.config_preview(i,policy());req=ident();args=self.conf_args(i,p,req)
   for wrong in ({**args,'id':other},{**args,'confirmed':False},{**args,'candidate_sha256':'0'*64},{**args,'revision':p['revision']+1},{**args,'token':'bad-token'}):
    with self.assertRaises(ValueError):self.q('rule_config_confirm',**wrong)
    self.assertEqual(self.records(i),before);self.assertEqual(self.records(other),other_before)
   # The client cannot replace author-form or candidate bytes when submitting
   # a trusted server token. Extra fields are ignored, actual stored draft used.
   confirmed=self.q('rule_config_confirm',**args,draft={'kind':'summon'},candidate={'tampered':True},online=True,key='SYNTHETIC-DO-NOT-CALL')
   self.assertTrue(confirmed['rule_config_committed']);self.assertEqual(confirmed['domain']['schema'],'TW-domain-4')
   self.assertEqual(confirmed['domain']['gift_policy'],{'max_pending':4,'max_quantity':10})
   self.assertEqual(self.state(i)['domain']['gifts'],{});self.assertEqual(self.records(i)[:-1],before)
   notice=next(n for n in confirmed['settlement_notices'] if n['status']=='configured');self.assertFalse(notice['reward']);self.assertEqual(notice['kind'],'configuration')
   settled=self.records(i);again=self.q('rule_config_confirm',**args)
   self.assertFalse(again['rule_config_committed']);self.assertEqual(again['rule_config_receipt'],confirmed['rule_config_receipt']);self.assertEqual(self.records(i),settled)
   with self.assertRaises(ValueError):self.q('rule_config_confirm',**{**args,'request':ident()})
   self.assertEqual(self.q('usage')['calls'],0)
 def test_gift_escrow_cancel_and_true_independent_response(self):
  i=self.import_data(source());enabled,_=self.config(i,policy())
  st=self.state(i);target=next(x for x in enabled['people'] if st['world']['positions'].get(x['id'])==st['world']['positions']['a'])['id']
  # A valid reward rule needs an actual relationship and finite owner funds.
  rule={'author_note':'合成作者确认有限赠礼返还','title':'真实已接受赠礼返还','kind':'direct_gift','fields':{'item':'guide','target':target,'direct_attribute':'master','rewards':[{'asset':'inventory:gem','quantity':1}]},'funding':[{'asset':'inventory:gem','quantity':2,'source':'owner'}]}
  configured,rp=self.config(i,rule);rid=rp['candidate']['rule']['id'];rev=configured['revision'];old=self.records(i)
  args=dict(id=i,revision=rev,request=ident(),operation='invite',target=target,item='guide',quantity=2,confirmed=True)
  for wrong in ({**args,'confirmed':False},{**args,'operation':'accept'},{**args,'target':'nonexistent'},{**args,'quantity':99}):
   with self.assertRaises(ValueError):self.q('domain_gift',**wrong)
   self.assertEqual(self.records(i),old)
  invited=self.q('domain_gift',**args);gift=invited['gift_receipt'];self.assertTrue(invited['gift_committed'])
  self.assertEqual(gift['status'],'pending');self.assertEqual(invited['domain']['inventory']['guide']['amount'],6);self.assertNotIn('gift_accounts',invited['domain'])
  pending=next(n for n in invited['settlement_notices'] if n['status']=='pending');self.assertFalse(pending['reward'])
  settled=self.records(i);again=self.q('domain_gift',**args)
  self.assertFalse(again['gift_committed']);self.assertEqual(self.records(i),settled)
  cancelled=self.q('domain_gift',id=i,revision=invited['revision'],request=ident(),operation='cancel',offer=gift['offer'],confirmed=True)
  self.assertEqual(cancelled['gift_receipt']['status'],'cancelled');self.assertEqual(cancelled['domain']['inventory']['guide']['amount'],8)
  self.assertTrue(any(x['status']=='cancelled' and not x['reward'] for x in cancelled['settlement_notices']))
  pending2=self.q('domain_gift',id=i,revision=cancelled['revision'],request=ident(),operation='invite',target=target,item='guide',quantity=2,confirmed=True)
  offer=pending2['gift_receipt']['offer'];self.assertEqual(self.state(i)['domain']['gifts'][offer]['status'],'pending')
  calls=[]
  def decisions(provider,ins,packet,limit):
   calls.append(copy.deepcopy(packet))
   p=packet.get('gift_inbox')
   if p:return {'action':{'kind':'domain_gift_response','offer':p[0]['id'],'accept':True},'beliefs':[]},{'prompt_tokens':12,'completion_tokens':7,'total_tokens':19}
   return RuleAgent()(packet),{'prompt_tokens':12,'completion_tokens':7,'total_tokens':19}
  def presentation(*args,**kwargs):raise lite.ResponseUsageError({},'provider_format')
  with patch.object(lite.DeepSeek,'__call__',decisions),patch.object(lite.DeepSeek,'presentation',presentation),patch.object(lite.DeepSeek,'presentation_stream',presentation):
   for _ in range(5):
    current=self.q('read',id=i)
    after=self.q('act',id=i,revision=current['revision'],intent='等待',online=True,key='TEST-LOCAL-ONLY',model='deepseek-flash')
    if self.state(i)['domain']['gifts'][offer]['status']!='pending':break
  self.assertTrue(calls,'Expected actual multi-agent private callback')
  self.assertTrue(any(p.get('actor')==target and p.get('gift_inbox') for p in calls))
  self.assertFalse(any(p.get('gift_inbox') for p in calls if p.get('actor')!=target))
  state=self.state(i);self.assertEqual(state['domain']['gifts'][offer]['status'],'accepted')
  self.assertEqual(state['domain']['gift_accounts'][target]['guide']['amount'],2)
  seq=next(n+1 for n,e in enumerate(self.records(i)) if any(x['offer']==offer and x['status']=='accepted' for x in e.get('domain_gift_receipts',[])))
  self.assertTrue(any(n['status']=='accepted' and not n['reward'] for n in after['settlement_notices']),after['settlement_notices'])
  reward=self.q('domain_apply',id=i,revision=after['revision'],request=ident(),rule=rid,evidence={'seq':seq,'id':offer},confirmed=True)
  self.assertIn('gift_return',reward['domain_receipt']);self.assertTrue(any(n['status']=='returned' and n['reward'] for n in reward['settlement_notices']))
  # A completed transfer and rule change are restored by checked capsule as
  # actual event state, never rerunning the gift or rewarding it again.
  port=self.q('portable_export',id=i);self.assertTrue(port['portable_replay'])
  j=self.import_data(port['content']);self.assertEqual(self.records(i),self.records(j));self.assertEqual(self.state(i),self.state(j))
  with self.assertRaises(ValueError):self.q('domain_apply',id=j,revision=self.q('read',id=j)['revision'],request=ident(),rule=rid,evidence={'seq':seq,'id':offer},confirmed=True)
if __name__=='__main__':unittest.main(verbosity=2)
