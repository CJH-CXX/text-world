"""Local, actual M9 scope/price and finite currency presentation regression."""
import unittest,json
from performance import FastWorld
from genesis_system import propose,initialize,panels,system_cards
from genesis_system.adapter import metadata
from engine import civilization
from card_protocol import build_card_catalogue
from presentation_units import currency_label,currency_for_metadata,label_panel
from scene_choices import build_choices
class CurrencyPrivacy(unittest.TestCase):
    def world(self,family,subgenre):
        m=propose('普通生活与真实交易',{'family':family,'subgenre':subgenre,'seed':4,'system':True})
        sc=m['scenario'];c=sc['civilization'];ws=sc['world_state']
        c['cash']['b']=123456789;c['inventories']['b']['secret_private_material']=987654321
        ws['items']['private_bag']={'owner':'b','holder':'b','label':'NPC_SECRET_OBJECT'}
        ws['items']['visible_shop']={'owner':'b','holder':'b','label':'公开展品','public':True,'secret':'NPC_SECRET_TEXT'}
        ws['items']['targeted_offer']={'owner':'b','holder':'b','label':'指定报价物品','offer':{'buyer':'a','price':3},'secret':'NPC_SECRET_OFFER'}
        ws['items']['other_offer']={'owner':'b','holder':'b','label':'OTHER_PRIVATE_OFFER','offer':{'buyer':'c','price':99}}
        w=FastWorld(':memory:',offline=True);self.addCleanup(w.close);initialize(w,m,confirmed=True);return w
    def card(self,w,unit):
        root=w.kernel.records()[0];return build_card_catalogue(w.view('a'),w.kernel.revision(),
            people={i:r.get('name',i) for i,r in root['actors'].items()},places={i:r.get('label',i) for i,r in root['world']['places'].items()},
            panel=panels(w,'a'),system_cards=system_cards(w,'a'),currency_name=unit)
    def test_real_genre_units_and_private_wallets(self):
        for family,sub,unit in [('东方仙侠','凡人修仙','灵石'),('历史古代','朝堂权谋','铜钱'),('都市日常','职场人生','元'),('科幻','星际文明','信用点')]:
            w=self.world(family,sub)
            p=w.view('a');root=w.kernel.records()[0];self.assertEqual(currency_for_metadata(metadata(w)),unit);self.assertEqual(currency_for_metadata(root),unit)
            panel=label_panel(panels(w,'a'),unit);cat=self.card(w,unit)
            self.assertEqual(w.view('b')['civilization']['cash'],123456789)
            self.assertEqual(w.view('b')['civilization']['inventory']['secret_private_material'],987654321)
            self.assertIn('private_bag',w.view('b')['world']['items'])
            self.assertNotIn('private_bag',p['world']['items']);self.assertNotIn('other_offer',p['world']['items'])
            self.assertIn('visible_shop',p['world']['items']);self.assertIn('targeted_offer',p['world']['items'])
            scoped=json.dumps([p,panel,cat],ensure_ascii=False)
            for private in ('123456789','987654321','NPC_SECRET_OBJECT','NPC_SECRET_TEXT','NPC_SECRET_OFFER','OTHER_PRIVATE_OFFER','secret_private_material'):
                self.assertNotIn(private,scoped)
            self.assertIn('本人资产（'+unit+'）',json.dumps(cat,ensure_ascii=False))
            self.assertTrue(any(r['label']=='资产（'+unit+'）' for b in panel['panels'] if b['id']=='status' for r in b['rows']))
            for b in panel['panels']:
                if b['id']=='system.shop':
                    self.assertTrue(all(r['currency']=='贡献点' for r in b['rows']))
            self.assertTrue(civilization.conservation(w.kernel.verify()['civilization'])['ok'])
    def test_posted_offer_and_actual_trade_not_other_wallet(self):
        w=self.world('东方仙侠','凡人修仙')
        start=w.view('a')['civilization']['cash']
        rev=w.kernel.revision();res=w.player_turn('b',{'kind':'civ_offer','resource':'food','amount':1,'price':1},rev)
        self.assertEqual(res['own_results'][0]['status'],'accepted')
        cat=self.card(w,'灵石')
        self.assertTrue(any(r['label']=='已登记单价（灵石）' and r['value']==1 for c in cat['cards'] if c['kind']=='trade' for r in c['rows']))
        buyer=w.player_turn('a',{'kind':'civ_buy','seller':'b','resource':'food','amount':1},w.kernel.revision())
        self.assertEqual(buyer['own_results'][0]['status'],'accepted')
        self.assertTrue(any(x['buyer']=='a' and x['seller']=='b' and x['unit_price']==1 for x in w.view('a')['civilization']['known_trades']))
        self.assertTrue(any(x['buyer']=='a' and x['seller']=='b' for x in w.view('b')['civilization']['known_trades']))
        self.assertEqual(w.view('c')['civilization']['known_trades'],[])
        self.assertEqual(w.view('a')['civilization']['cash'],start-1)
        cat=self.card(w,'灵石')
        self.assertTrue(any(r['label']=='实际成交单价（灵石）' for c in cat['cards'] if c['kind']=='trade' for r in c['rows']))
        self.assertNotIn('123456789',str(cat))
    def test_explicit_unit_fail_safe(self):
        self.assertEqual(currency_label('历史古代','银两'),'银两')
        self.assertEqual(currency_label('科幻','<script>'),'信用点')
        self.assertEqual(currency_for_metadata({'textworld':{'family':'东方仙侠','currency_unit':'仙晶'}}),'仙晶')
        self.assertEqual(currency_for_metadata({'genre':'future'}),'信用点')
        self.assertEqual(currency_for_metadata({'secret':'灵石'}),'通用货币')
if __name__=='__main__':unittest.main()
