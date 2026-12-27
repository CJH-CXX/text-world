"""System-generation compatibility through the real M9 replay.

backup_v024_fixture.json.gz was produced by the actual pre-generation-2
TextWorld Genesis + M9 kernel + world_backup.export_world, not by editing a
new world to imitate an old schema. It is a deterministic synthetic world
with a settled water harvest, old reward claim, and old ration exchange.
No real model, external service or paid API is used.
"""
import copy
import gzip
import json
import os
import sys
import tempfile
import unittest
import uuid
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path[:0] = [os.environ['TW_TEST_PACKAGE_ROOT']] if 'TW_TEST_PACKAGE_ROOT' in os.environ else [
    str(BASE/'assets'), str(BASE.parent), str(BASE.parent/'lite_engine')]
from engine.acwk import dump
from engine.civilization import conservation
from genesis_system import initialize, propose, system_command
from lite import LiteWorld
import world_backup as backup


class Compatibility(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)

    def world(self, world_id):
        w=LiteWorld(self.root/(world_id+'.sqlite'),offline=True)
        self.addCleanup(w.close)
        return w

    def frozen(self):
        raw=gzip.decompress((BASE/'tests'/'backup_v024_fixture.json.gz').read_bytes())
        obj=json.loads(raw)
        self.assertEqual(obj['sha256'],'d2e696192392f06fe9e2ecd955993af061d001453039bed1a8651d829024097f')
        return raw,obj

    def reject(self,events,mode='multi'):
        before=set(self.root.glob('*.sqlite'))
        with self.assertRaises(backup.BackupError):
            backup.import_world(self.root,dump(backup._seal(events,mode)))
        self.assertEqual(set(self.root.glob('*.sqlite')),before)
        self.assertFalse(list(self.root.glob('.twbackup-*')))

    def test_actual_legacy_schema_system_receipts_and_continued_play(self):
        raw,obj=self.frozen()
        expected=[x['event'] for x in obj['events']]
        cfg=expected[0]['textworld_genesis']['textworld']['system']
        self.assertEqual(set(cfg),{'enabled','owner','station'})
        self.assertEqual(expected[0]['civilization']['reserves'][cfg['station']]['tw_merit'],12)
        a=backup.import_world(self.root,raw)
        b=backup.import_world(self.root,raw)
        self.assertNotEqual(a['id'],b['id'])
        w=self.world(a['id'])
        self.assertEqual(w.kernel.records(),expected)
        self.assertEqual(backup.export_world(self.root,a['id'])['content'].encode(),raw)
        original=w.kernel.state()['civilization']
        self.assertTrue(conservation(original)['ok'])
        self.assertEqual(original['inventories']['a']['tw_merit'],2)
        rev=len(expected)
        # Retry same already-committed request is idempotent, not another event.
        self.assertEqual(system_command(w,'a','legacy_water',rev,'claim','first_water'),
                         expected[2]['textworld_receipt'])
        self.assertEqual(len(w.kernel.records()),rev)
        with self.assertRaises(ValueError):
            system_command(w,'a','duplicateclaim',rev,'claim','first_water')
        with self.assertRaises(ValueError):
            system_command(w,'a','newbundle',rev,'claim','starter')
        self.assertEqual(len(w.kernel.records()),rev)
        system_command(w,'a','additionalwater',rev,'buy','water')
        self.assertEqual(len(w.kernel.records()),rev+1)
        self.assertTrue(conservation(w.kernel.verify()['civilization'])['ok'])
        self.assertEqual(self.world(b['id']).kernel.records(),expected)
        exported=backup.export_world(self.root,a['id'])
        self.assertEqual(self.world(backup.import_world(self.root,exported['content'])['id']).kernel.records(),
                         w.kernel.records())

    def test_legacy_forgery_even_with_resealed_hashes_rejected(self):
        _,obj=self.frozen()
        real=[x['event'] for x in obj['events']]
        for mutate in (
            lambda e:e[0]['textworld_genesis']['textworld']['system'].update(unrecognized=True),
            lambda e:e[0]['textworld_genesis']['textworld']['system'].update(owner='b'),
            lambda e:e[0]['textworld_genesis']['textworld']['system'].update(station='herb_field'),
            lambda e:e[2]['textworld_receipt']['command'].update(item='starter'),
            lambda e:e[2]['textworld_receipt']['player_delta'].update(tw_merit=400),
            lambda e:e.append(copy.deepcopy(e[2])),
        ):
            with self.subTest(mutate=mutate):
                altered=copy.deepcopy(real)
                mutate(altered)
                self.reject(altered)


    def new_world(self, sect=False):
        wid=uuid.uuid4().hex
        w=self.world(wid)
        select={'system':True,'seed':20261227}
        if sect: select.update(family='东方仙侠',subgenre='宗门收徒')
        else: select.update(family='都市日常')
        initialize(w,propose('新系统真实创世测试',select),confirmed=True)
        return wid,w

    def turn(self,w,action,npcs=None):
        # Inject deterministic synthetic actor intents for testing the true
        # settlement/replay, not a model call or player control of an NPC.
        actions={'a':action,**(npcs or {})}
        def decide(packets):
            return [{'action':copy.deepcopy(actions.get(p['actor'],{'kind':'wait'})),
                     'beliefs':[]} for p in packets]
        rows=w.kernel.step(None,autonomous=True,force_actor='a',batch_decide=decide)
        self.assertEqual(next(r['status'] for r in rows if r['actor']=='a'),'accepted')
        return rows

    def claim(self,w,item,request=None,actor='a'):
        return system_command(w,actor,request or 'req_'+item,len(w.kernel.records()),'claim',item)

    def assert_no_claim(self,w,item,actor='a'):
        before=w.kernel.records()
        with self.assertRaises(ValueError):
            self.claim(w,item,'invalid_'+item,actor=actor)
        self.assertEqual(w.kernel.records(),before)

    def assert_roundtrip(self,wid,w):
        orig=w.kernel.records()
        result=backup.export_world(self.root,wid)
        copied=backup.import_world(self.root,result['content'])
        self.assertNotEqual(copied['id'],wid)
        other=self.world(copied['id'])
        self.assertEqual(other.kernel.records(),orig)
        self.assertEqual(other.kernel.verify(),w.kernel.verify())
        self.assertEqual(backup.export_world(self.root,copied['id'])['content'],result['content'])
        self.assertTrue(conservation(other.kernel.verify()['civilization'])['ok'])
        return other

    def test_new_common_starter_full_mainline_finite_transfer_replay(self):
        wid,w=self.new_world()
        root=w.kernel.records()[0]
        sy=root['textworld_genesis']['textworld']['system']
        self.assertEqual(sy,{'enabled':True,'owner':'a','station':sy['station'],
                             'generation':2,'quest_profile':'common','quest_group':None})
        self.assertEqual(root['civilization']['reserves'][sy['station']]['tw_merit'],12)
        self.assert_no_claim(w,'starter',actor='b')
        self.assert_no_claim(w,'common_work')
        self.assert_no_claim(w,'common_contact')
        before=w.kernel.state()['civilization']
        pack=self.claim(w,'starter')
        self.assertEqual(pack['player_delta'],{'tw_merit':2,'food':1,'water':1})
        self.assertEqual(pack['reserve_delta'],{'tw_merit':-2,'food':-1,'water':-1})
        self.assertEqual(w.kernel.state()['civilization']['initial_total'],before['initial_total'])
        self.assert_no_claim(w,'starter')
        self.turn(w,{'kind':'civ_harvest','resource':'water','amount':1})
        self.assertEqual(self.claim(w,'first_water')['player_delta'],{'tw_merit':4})
        # Contact by itself doesn't unlock the second stage until first stage.
        target=next(x for x in w.view('a')['world']['nearby'] if x!='a')
        self.turn(w,{'kind':'civ_socialize','target':target})
        self.assert_no_claim(w,'common_contact')
        job=next(j for j,x in w.view('a')['civilization']['jobs'].items() if x['remaining']>0)
        self.turn(w,{'kind':'civ_work','job':job})
        self.assertEqual(self.claim(w,'common_work')['player_delta'],{'tw_merit':3})
        self.assertEqual(self.claim(w,'common_contact')['player_delta'],{'tw_merit':3})
        c=w.kernel.verify()['civilization']
        self.assertEqual(c['inventories']['a']['tw_merit'],12)
        self.assertEqual(c['reserves'][sy['station']]['tw_merit'],0)
        self.assertTrue(conservation(c)['ok'])
        self.assertEqual(c['initial_total'],before['initial_total'])
        other=self.assert_roundtrip(wid,w)
        for item in ('starter','first_water','common_work','common_contact','sect_supply'):
            self.assert_no_claim(other,item)

    def test_new_sect_all_settled_rewards_and_forged_cases(self):
        wid,w=self.new_world(sect=True)
        root=w.kernel.records()[0]
        sy=root['textworld_genesis']['textworld']['system']
        self.assertEqual(sy['generation'],2)
        self.assertEqual(sy['quest_profile'],'sect_founder')
        gid=sy['quest_group']
        self.assertEqual(root['civilization']['groups'][gid]['founder'],'a')
        self.assert_no_claim(w,'sect_supply')
        self.assert_no_claim(w,'sect_recruit')
        pack=self.claim(w,'starter')
        initial=root['civilization']['reserves'][sy['station']]
        expected={'tw_merit':2,**{r:min(2,initial[r]) for r in ('food','water','herbs') if initial.get(r,0)>0}}
        self.assertEqual(pack['player_delta'],expected)
        self.turn(w,{'kind':'civ_deposit','group':gid,'resource':'water','amount':1})
        self.assertEqual(self.claim(w,'sect_supply')['player_delta'],{'tw_merit':2})
        self.assert_no_claim(w,'sect_recruit')
        # An actual resident intent, accepted through the real kernel. No
        # narrative or system command can declare the other person a member.
        candidate=next(x for x in w.view('a')['world']['nearby'] if x!='a')
        for _ in range(12):
            results=self.turn(w,{'kind':'wait'},{candidate:{'kind':'civ_join','group':gid}})
            if any(r['actor']==candidate and r['status']=='accepted' and r['action']['kind']=='civ_join'
                   for r in results):
                break
        else:self.fail('test resident did not reach its natural decision point')
        self.assertEqual(self.claim(w,'sect_recruit')['player_delta'],{'tw_merit':2})
        self.assert_no_claim(w,'sect_reserve')
        self.turn(w,{'kind':'civ_deposit','group':gid,'resource':'food','amount':2})
        self.assertEqual(self.claim(w,'sect_reserve')['player_delta'],{'tw_merit':2})
        self.turn(w,{'kind':'civ_harvest','resource':'water','amount':1})
        self.assertEqual(self.claim(w,'first_water')['player_delta'],{'tw_merit':4})
        c=w.kernel.verify()['civilization']
        self.assertEqual(c['inventories']['a']['tw_merit'],12)
        self.assertEqual(c['reserves'][sy['station']]['tw_merit'],0)
        self.assertEqual(c['groups'][gid]['vault']['food'],2)
        self.assertEqual(c['groups'][gid]['vault']['water'],1)
        self.assertTrue(conservation(c)['ok'])
        other=self.assert_roundtrip(wid,w)
        for item in ('starter','sect_supply','sect_recruit','sect_reserve','first_water','common_work'):
            self.assert_no_claim(other,item)
        events=w.kernel.records()
        claim_idx=next(i for i,e in enumerate(events)
                       if e.get('textworld_receipt',{}).get('command',{}).get('item')=='starter')
        recruit_idx=next(i for i,e in enumerate(events)
                         if e.get('textworld_receipt',{}).get('command',{}).get('item')=='sect_recruit')
        def system(e):return e[0]['textworld_genesis']['textworld']['system']
        for mutator in (
            lambda e:system(e).update(generation=3),
            lambda e:system(e).update(generation=2.0),
            lambda e:system(e).update(generation=True),
            lambda e:system(e).update(enabled=False),
            lambda e:system(e).update(owner=candidate),
            lambda e:system(e).update(quest_profile='common',quest_group=None),
            lambda e:system(e).update(quest_group='invented'),
            lambda e:system(e).update(secret_reward=20),
            lambda e:e[0]['civilization']['reserves'][sy['station']].update(tw_merit=13),
            lambda e:e[claim_idx]['textworld_receipt']['player_delta'].update(tw_merit=9),
            lambda e:e[claim_idx]['textworld_receipt']['reserve_delta'].update(food=0),
            lambda e:e[claim_idx]['textworld_receipt']['command'].update(quantity=2),
            lambda e:e[claim_idx]['textworld_receipt'].update(actor=candidate),
            lambda e:e[recruit_idx]['textworld_receipt'].update(evidence='b999:invented'),
            lambda e:e.append(copy.deepcopy(e[claim_idx])),
        ):
            altered=copy.deepcopy(events)
            mutator(altered)
            self.reject(altered,mode=w.mode)


if __name__=='__main__':
    unittest.main(verbosity=2)
