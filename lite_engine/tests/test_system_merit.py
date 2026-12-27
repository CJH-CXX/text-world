"""Regression: protected system merit stays distinct from ordinary tradable resources."""
import copy
import sys
import unittest
from pathlib import Path
from engine import civilization as c, genesis
from engine.acwk import Kernel
from lite import LiteWorld
from intent import action_catalogue

sys.path.append(str(Path(__file__).resolve().parents[2]))
try:
    from genesis_system import propose, initialize, system_command
except ImportError:
    propose=None

class MeritTests(unittest.TestCase):
    def test_init_reserve_only_and_no_laundering(self):
        base=genesis.build('修仙',genre='cultivation')['scenario']
        base['civilization']['reserves']['outer_court'][c.SYSTEM_MERIT]=12
        # Correct genesis reserve is available to trusted system operations.
        k=Kernel(':memory:')
        try:k.init(**base); self.assertTrue(c.conservation(k.verify()['civilization'])['ok'])
        finally:k.db.close()
        cases=[
            lambda s:s['stocks']['outer_court'].update(tw_merit=1),
            lambda s:s['inventories']['a'].update(tw_merit=1),
            lambda s:s['regeneration']['outer_court'].update(tw_merit={'period':1,'amount':5}),
            lambda s:s['recipes'].update(bad={'input':{'herbs':1},'output':{'tw_merit':1}}),
            lambda s:s['recipes'].update(bad={'input':{'tw_merit':1},'output':{'herbs':1}}),
            lambda s:s['experiments'].update(bad={'input':{'tw_merit':1},'threshold':0}),
            lambda s:s.update(groups={'bad':{'type':'friend','place':'outer_court','founder':'a','members':{'a':'founder'},'vault':{'tw_merit':1}}}),
        ]
        for mutate in cases:
            s=copy.deepcopy(base);mutate(s['civilization']); k=Kernel(':memory:')
            try:
                with self.assertRaises(ValueError):k.init(**s)
                self.assertEqual(k.records(),[])
            finally:k.db.close()
    @unittest.skipIf(propose is None,'optional Genesis system adapter unavailable')
    def test_real_reward_player_npc_conflicts_and_shop(self):
        w=LiteWorld(':memory:',offline=True)
        try:
            manifest=propose('宗门世界',{'family':'东方仙侠','system':True,'seed':7})
            initialize(w,manifest,confirmed=True)
            def turn(actor,kind,**args):
                return w.player_turn(actor,{'kind':kind,**args},len(w.kernel.records()))
            turn('a','civ_harvest',resource='water',amount=1)
            system_command(w,'a','claim',len(w.kernel.records()),'claim','first_water')
            balance=lambda actor:w.kernel.state()['civilization']['inventories'][actor].get('tw_merit',0)
            self.assertEqual(balance('a'),4)
            # Normal player action endpoint cannot bypass the protected system.
            for action in (
                {'kind':'civ_offer','resource':'tw_merit','amount':1,'price':1},
                {'kind':'civ_deposit','resource':'tw_merit','amount':1,'group':'opening_sect'},
                {'kind':'civ_consume','resource':'tw_merit','amount':1},
                {'kind':'civ_harvest','resource':'tw_merit','amount':1},
            ):
                result=turn('a',**action)['own_results'][0]
                self.assertEqual(result['status'],'conflict')
                self.assertIn('system merit',result['reason'])
                self.assertEqual(balance('a'),4)
            # NPC with same API/central model receives ordinary action; authority
            # rejects purchase, even if the model asks to invent the offer.
            def fake(system,data,limit):
                out={a:{'action':{'kind':'wait'},'beliefs':[]} for a in data}
                if 'b' in out:out['b']['action']={'kind':'civ_buy','seller':'a','resource':'tw_merit','amount':1}
                return {'actors':out},{}
            w.offline=False;w.client=fake;w.set_mode('ultra')
            w.kernel.schedule(w.kernel.state()["time"],"b","测试回合：出现普通交易机会。")
            result=w.step()
            npc=next(r for r in result['results'] if r['actor']=='b')
            self.assertEqual(npc['status'],'conflict');self.assertEqual(balance('b'),0)
            self.assertEqual(balance('a'),4)
            w.offline=True
            # Proposal and actual autonomous rule candidates never offer merit.
            catalogue=action_catalogue(w.view('a'))
            self.assertFalse(any(x['action'].get('resource')=='tw_merit' for x in catalogue))
            trace={};c.decide(w.view('a'),trace)
            self.assertFalse(any(r['action'].get('resource')=='tw_merit' for r in trace['candidates']))
            # Normal item/currency trading still works: seller offers water,
            # same-place buyer pays ordinary cash into seller's balance.
            result=turn('a','civ_offer',resource='water',amount=1,price=1)['own_results'][0]
            self.assertEqual(result['status'],'accepted')
            result=turn('b','civ_buy',seller='a',resource='water',amount=1)['own_results'][0]
            self.assertEqual(result['status'],'accepted')
            receipt=system_command(w,'a','shop',len(w.kernel.records()),'buy','ration',1)
            self.assertEqual(receipt['player_delta'],{'tw_merit':-2,'food':1})
            self.assertEqual(balance('a'),2)
            self.assertTrue(c.conservation(w.kernel.verify()['civilization'])['ok'])
        finally:w.close()
    def test_runtime_guards_on_legacy_malformed_recipe(self):
        # Existing imported state cannot be used to execute old unsafe recipe even
        # if an older release allowed it. Test on isolated copy, not original log.
        base=genesis.build('修仙',genre='cultivation')['scenario']
        k=Kernel(':memory:')
        try:
            k.init(**base);st=k.state();s=st['civilization'];w=st['world']
            s['recipes']['bad']={'input':{'herbs':1},'output':{'tw_merit':1},'requires':[]}
            s['experiments']['bad']={'input':{'tw_merit':1},'requires':[],'threshold':0}
            old=copy.deepcopy(s)
            for a in ({'kind':'civ_produce','recipe':'bad'},{'kind':'civ_experiment','topic':'bad'},{'kind':'civ_withdraw','group':'anything','resource':'tw_merit','amount':1}):
                with self.assertRaises(ValueError):c.apply(s,'a',a,0,w)
                self.assertEqual(s,old)
            with self.assertRaises(ValueError):c.shock(s,'outer_court','tw_merit',1,0)
        finally:k.db.close()
if __name__=='__main__':unittest.main()
