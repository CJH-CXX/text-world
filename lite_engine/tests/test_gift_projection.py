"""Synthetic >50 real gift transactions; no private save or service request."""
import tempfile,unittest,json,sys
from pathlib import Path
base=Path(__file__).resolve().parents[2];sys.path.insert(0,str(base/'mobile_integration/assets'))
from portable_engine import portable
from performance import FastWorld,FastKernel
from domain_ledger import DomainError,view
from domain_gifts import execute
from world_backup import export_world,import_world
ID='e'*32
class GiftProjection(unittest.TestCase):
    def build(self,version='TW-domain-4'):
        td=tempfile.TemporaryDirectory();self.addCleanup(td.cleanup);path=Path(td.name)/(ID+'.sqlite')
        raw=json.loads((base/'portable_engine/examples/synthetic_domain_config_world.json').read_text())
        raw['domain_config']={'schema':version,'rules':[],'reserves':{}}
        if version=='TW-domain-4':raw['domain_config'].update(m9_reserves={},gift_policy={'max_pending':4,'max_quantity':10})
        raw['inventory']['items'][0]['quantity']=5
        p=portable.normalize(portable.parse(json.dumps(raw)));self.target=next(i['id'] for i in p['characters'] if i['location_id']==p['player']['location_id'])
        w=FastWorld(path,mode='multi',offline=True);self.addCleanup(w.close);portable.initialize(w,portable.compile(p),confirmed=True)
        return w,path
    def offer(self,w,rid,n=1):
        return execute(w.kernel,'a',rid,w.kernel.revision(),'invite',target=self.target,item='guide',quantity=n)
    def cancel(self,w,rid,offer):
        return execute(w.kernel,'a',rid,w.kernel.revision(),'cancel',offer=offer)
    def test_early_pending_survives_52_terminal_history_and_roundtrip(self):
        w,path=self.build()
        early=self.offer(w,'early',2)['offer'];late=self.offer(w,'late')['offer']
        terminal=[]
        for i in range(52):
            o=self.offer(w,'offer'+str(i))['offer']
            self.cancel(w,'cancel'+str(i),o);terminal.append(o)
        v=view(w.kernel,'a')
        self.assertEqual(v['pending_gift_count'],2)
        self.assertEqual(v['gift_locked_inventory'],{'guide':3})
        self.assertEqual(v['inventory']['guide']['amount'],2)
        self.assertEqual([g['id'] for g in v['outgoing_gifts']],[early,late]+terminal[-50:])
        self.assertNotIn('gift_accounts',v)
        with self.assertRaises(DomainError):view(w.kernel,self.target)
        # Native strict replay includes original portable root and all 106 gift events.
        content=export_world(path.parent,ID)['content'];new=import_world(path.parent,content)
        k=FastKernel(path.parent/(new['id']+'.sqlite'));self.addCleanup(k.db.close)
        self.assertEqual(view(k,'a'),v);self.assertEqual(k.verify(),w.kernel.verify())
        execute(k,'a','cancel-old',k.revision(),'cancel',offer=early)
        nv=view(k,'a');self.assertEqual(nv['gift_locked_inventory'],{'guide':1});self.assertEqual(nv['pending_gift_count'],1)
        self.assertEqual(nv['inventory']['guide']['amount'],4)
        execute(k,'a','cancel-late',k.revision(),'cancel',offer=late)
        nv=view(k,'a');self.assertEqual(nv['inventory']['guide']['amount'],5);self.assertEqual(nv['gift_locked_inventory'],{});self.assertEqual(nv['pending_gift_count'],0)
    def test_legacy_projection_unchanged(self):
        for version in ('TW-domain-1','TW-domain-2'):
            w,_=self.build(version);v=view(w.kernel,'a')
            self.assertEqual(v['schema'],version)
            self.assertFalse({'gift_locked_inventory','pending_gift_count','outgoing_gifts'}&set(v))
if __name__=='__main__':unittest.main()
