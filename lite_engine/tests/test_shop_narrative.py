"""Actual root-funded commerce+item use produces only owner-scoped facts."""
import unittest
from performance import FastWorld
from genesis_system import propose,initialize,system_command
from genesis_system.shop_catalog import RESOURCE_LABELS as SHOP
from engine.narrative import RESOURCE_LABELS,collect
from engine.civilization import conservation
class ShopNarrative(unittest.TestCase):
    def test_static_labels_preserve_existing(self):
        self.assertEqual(RESOURCE_LABELS['food'],'食物')
        self.assertEqual(RESOURCE_LABELS['water'],'水')
        self.assertEqual(RESOURCE_LABELS['tw_merit'],'贡献点')
        self.assertEqual({k:RESOURCE_LABELS[k] for k in SHOP if k.startswith('tw1_')},{k:v for k,v in SHOP.items() if k.startswith('tw1_')})
    def test_real_manual_and_pill_use_fact_scope(self):
        w=FastWorld(':memory:',offline=True);self.addCleanup(w.close)
        m=propose('凡人修仙',{'family':'东方仙侠','subgenre':'宗门收徒','seed':1,'system':True})
        initialize(w,m,confirmed=True)
        def action(op,item,request):return system_command(w,'a',request,w.kernel.revision(),op,item)
        action('claim','starter','starter')
        # Starter may fund exactly enough for the basic handbook and pill.
        action('buy','tw1_baicao','buybook')
        p=w.view('a')['civilization'];old=p['knowledge'].get('herbal_knowledge',{}).get('understanding',0)
        rev=w.kernel.revision()
        r=action('use','tw1_baicao','readbook')
        self.assertGreater(r['effect']['understanding'],old)
        self.assertEqual(r['effect']['kind'],'knowledge')
        facts=w.kernel.collect('actor','a',after=rev)['facts']
        self.assertEqual(len(facts),1);self.assertEqual(facts[0]['id'],f'E{r["revision"]}.1')
        self.assertEqual(facts[0]['kind'],'system_use')
        self.assertIn('《百草识灵篇》',facts[0]['sentence']);self.assertNotIn('tw1_',facts[0]['sentence'])
        self.assertIn(str(r['effect']['understanding']),facts[0]['sentence'])
        self.assertEqual(w.kernel.collect('actor','b',after=rev)['facts'],[])
        self.assertTrue(conservation(w.kernel.verify()['civilization'])['ok'])
        # Starter budget was actually spent on handbook: separate world tests
        # the pill without fabricating extra contribution points.
        w=FastWorld(':memory:',offline=True);self.addCleanup(w.close)
        initialize(w,m,confirmed=True)
        action('claim','starter','starter-pill')
        action('buy','tw1_qinglu','buypill')
        rev=w.kernel.revision();r=action('use','tw1_qinglu','usepill')
        fact=w.kernel.collect('actor','a',after=rev)['facts'][0]
        self.assertIn('清露丹',fact['sentence']);self.assertIn('口渴需求',fact['sentence']);self.assertNotIn('tw1_',fact['sentence'])
        self.assertIn(str(round(r['effect']['after']*100))+'%',fact['sentence'])
        for other in ('b','c'):self.assertNotIn('清露丹',w.story(other,after=1).get('text',''))
        self.assertTrue(conservation(w.kernel.verify()['civilization'])['ok'])
        self.assertEqual(collect(w.kernel,'actor','a',after=rev)['facts'],w.kernel.collect('actor','a',after=rev)['facts'])
if __name__=='__main__':unittest.main()
