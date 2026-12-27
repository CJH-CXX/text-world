"""Portable single-world backup tests against real M9 settlement; no network."""
import copy
import json
import os
import sqlite3
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[1]
sys.path[:0] = [os.environ['TW_TEST_PACKAGE_ROOT']] if 'TW_TEST_PACKAGE_ROOT' in os.environ else [
    str(BASE/'assets'), str(BASE.parent), str(BASE.parent/'lite_engine')]

from engine.acwk import dump
from genesis_system import initialize, propose, propose_with_model, system_command
from genesis_system.structured import SCHEMA_HINT
from lite import LiteWorld
import world_backup as backup


def model_fixture():
    def person(actor,name):
        return dict(id=actor,name=name,identity='住民',gender='未指定',age=27,appearance='便服',
                    background='居民区附近谋生。',temperament='独立生活',talents='观察地形',
                    values=['自己的生活'],fears=[],goals=['维持生计'],
                    traits={k:.5 for k in SCHEMA_HINT['people'][0]['traits']},
                    initial_drives={k:.4 for k in SCHEMA_HINT['people'][0]['initial_drives']},
                    preferences={k:.5 for k in SCHEMA_HINT['people'][0]['preferences']},
                    curiosity=.4,prudence=.5,position='home',cash=5,inventory={'food':2,'water':1},
                    knowledge={})
    return dict(title='独立模型创世备份',time_origin='测试开局',opening='居民照看自己的事务。',
                world_context={k:'一项开局背景。' for k in SCHEMA_HINT['world_context']},
                places=[dict(id='home',label='居住区',description='住民往来',stocks={'water':8,'food':8},
                             reserves={'water':30,'food':20},regeneration={'water':{'period':60,'amount':1}})],
                routes=[],people=[person('a','小林'),person('b','顾禾')],organizations=[],history=[],
                relationships=[],jobs=[],recipes=[],experiments=[],rules=[],conflicts=[])


class BackupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def create(self, *, model=False, title='备份测试世界', system=True):
        ident = uuid.uuid4().hex
        w = LiteWorld(self.root/(ident+'.sqlite'),offline=True,mode='multi')
        try:
            selection = {'family':'东方仙侠','subgenre':'宗门收徒','title':title,'system':system}
            if model:
                m = propose_with_model('模型生成的开局背景',selection,
                    lambda *args:(model_fixture(),{'prompt_tokens':704938,'completion_tokens':301739}))
            else:
                m = propose('真实测试开篇',selection)
            initialize(w,m,confirmed=True)
            w.kernel.schedule(0,'b','仅此世界乙角色的观察')
            w.player_turn('a',{'kind':'civ_harvest','resource':'water','amount':1},len(w.kernel.records()))
            if system:
                system_command(w,'a','claimproof',len(w.kernel.records()),'claim','first_water')
                system_command(w,'a','buypiece',len(w.kernel.records()),'buy','ration')
            w.player_turn('a',{'kind':'wait'},len(w.kernel.records()))
            w.kernel.shock(w.view('a')['world']['place'],'water',1)
            return ident,w.kernel.records()
        finally:
            w.close()

    def records(self,ident):
        w = LiteWorld(self.root/(ident+'.sqlite'),offline=True)
        try:
            row = w.kernel.records()
            return row,w.mode,w.kernel.verify()
        finally:
            w.close()

    def export(self, ident):
        out = backup.export_world(self.root,ident)
        return out,json.loads(out['content'])

    def reseal(self,obj):
        obj['sha256'] = backup._digest(dump({k:v for k,v in obj.items() if k!='sha256'}))
        return dump(obj)

    def reject(self,raw):
        before = set(self.root.glob('*.sqlite'))
        with self.assertRaises(backup.BackupError):
            backup.import_world(self.root,raw)
        self.assertEqual(before,set(self.root.glob('*.sqlite')))
        self.assertFalse(list(self.root.glob('.twbackup-*')))

    def test_roundtrip_new_world_and_private_boundary(self):
        ident,original = self.create()
        other,_ = self.create(title='其他世界独有标记')
        for name in ('billing.db','reader.db','advisor.db'):
            with sqlite3.connect(self.root/name) as db:
                db.execute('CREATE TABLE secret(example TEXT)')
                db.execute("INSERT INTO secret VALUES('PRIVATE_EXTERNAL_ONLY')")
        out,obj = self.export(ident)
        self.assertEqual(out['bytes'],len(out['content'].encode('utf-8')))
        self.assertEqual(obj['revision'],len(original))
        self.assertNotIn(other,out['content'])
        self.assertNotIn('其他世界独有标记',out['content'])
        self.assertNotIn('PRIVATE_EXTERNAL_ONLY',out['content'])
        self.assertIn('仅此世界乙角色的观察',out['content'])
        a = backup.import_world(self.root,out['content'])
        b = backup.import_world(self.root,out['content'].encode('utf-8'))
        self.assertEqual(len({ident,a['id'],b['id']}),3)
        self.assertEqual(self.records(a['id']),self.records(ident))
        self.assertEqual(self.records(b['id'])[0],original)
        w = LiteWorld(self.root/(a['id']+'.sqlite'),offline=True)
        try:
            w.player_turn('a',{'kind':'wait'},len(original))
            self.assertEqual(len(w.kernel.records()),len(original)+1)
        finally:
            w.close()
        self.assertEqual(self.records(ident)[0],original)

    def test_model_genesis_has_no_provider_usage_in_backup(self):
        ident,original = self.create(model=True,system=False)
        original_meta = original[0]['textworld_genesis']['model_initialization']
        self.assertIn('usage',original_meta)
        out,obj = self.export(ident)
        meta = obj['events'][0]['event']['textworld_genesis']['model_initialization']
        self.assertNotIn('usage',meta)
        self.assertNotIn('requests',meta)
        self.assertNotIn('704938',out['content'])
        self.assertNotIn('301739',out['content'])
        imported = backup.import_world(self.root,out['content'])
        rows,mode,_ = self.records(imported['id'])
        self.assertEqual(rows,[r['event'] for r in obj['events']])
        self.assertEqual(mode,'multi')
        self.assertIn('usage',self.records(ident)[0][0]['textworld_genesis']['model_initialization'])
        second,_ = self.export(imported['id'])
        self.assertEqual(second['content'],out['content'])

    def test_corruption_bad_versions_and_path(self):
        ident,_ = self.create()
        out,obj = self.export(ident)
        corrupted = copy.deepcopy(obj)
        corrupted['events'][0]['event']['textworld_genesis']['title'] = '篡改'
        self.reject(dump(corrupted))
        corrupted = copy.deepcopy(obj)
        corrupted['events'][0]['hash'] = 'f'*64
        self.reject(self.reseal(corrupted))
        corrupted = copy.deepcopy(obj)
        corrupted['version'] = 999
        self.reject(self.reseal(corrupted))
        corrupted = copy.deepcopy(obj)
        corrupted['other_worlds'] = []
        self.reject(self.reseal(corrupted))
        self.reject(out['content'][:-1])
        self.reject(b'\xff\xfe')
        self.reject('{"format":"test","format":"duplicate"}')
        self.reject('{"value":NaN}')
        self.reject('['*50+'0'+']'*50)
        with patch.object(backup,'MAX_BYTES',100):
            self.reject(out['content'])
        with patch.object(backup,'MAX_EVENTS',2):
            self.reject(out['content'])
            with self.assertRaises(backup.BackupError): backup.export_world(self.root,ident)
        with self.assertRaises(backup.BackupError): backup.export_world(self.root,'../read')
        alias = uuid.uuid4().hex
        (self.root/(alias+'.sqlite')).symlink_to(self.root/(ident+'.sqlite'))
        with self.assertRaises(backup.BackupError): backup.export_world(self.root,alias)

    def test_rehashed_causal_forgery_is_rejected(self):
        ident,original = self.create()
        def attempt(event_mutator):
            events = copy.deepcopy(original)
            event_mutator(events)
            self.reject(dump(backup._seal(events,'multi')))
        first = next(i for i,r in enumerate(original) if r['kind']=='batch')
        upgrade = next(i for i,r in enumerate(original) if r['kind']=='civ_upgrade')
        # Self-consistent hashes do not make a fabricated state legal.
        attempt(lambda ev: ev[first]['civilization']['cash'].__setitem__('a',1234567))
        attempt(lambda ev: ev[first]['civilization']['people']['a']['drives'].__setitem__('purpose',.123))
        attempt(lambda ev: ev[first]['results'][0].__setitem__('status','conflict'))
        attempt(lambda ev: ev[first].__setitem__('time',ev[first]['time']+1))
        attempt(lambda ev: ev[first]['results'][0]['beliefs'].append(
            {'claim':'窃取其他人的观察','confidence':.9,'evidence':['e1']}))
        attempt(lambda ev: ev[upgrade]['textworld_receipt']['command'].__setitem__('quantity',2))
        attempt(lambda ev: ev[0]['civilization']['cash'].__setitem__('a',9999999))
        attempt(lambda ev: ev.insert(2,{'kind':'unknown','time':0}))
        attempt(lambda ev: ev[0]['textworld_genesis']['textworld'].__setitem__('actor','b'))
        self.assertEqual(self.records(ident)[0],original)

    def test_colliding_identifier_never_overwrites_existing_world(self):
        ident,original = self.create()
        out,_ = self.export(ident)
        new = uuid.uuid4()
        with patch.object(backup.uuid,'uuid4',side_effect=[uuid.UUID(hex=ident),new]):
            result = backup.import_world(self.root,out['content'])
        self.assertEqual(result['id'],new.hex)
        self.assertEqual(self.records(ident)[0],original)
        self.assertEqual(self.records(new.hex)[0],original)

    def test_bad_local_db_is_not_exported(self):
        ident,original = self.create()
        # Simulate damaged/corrupted source bytes outside the app's append-only API.
        with sqlite3.connect(self.root/(ident+'.sqlite')) as db:
            db.execute('DROP TRIGGER no_update')
            db.execute("UPDATE log SET hash=? WHERE seq=2",('0'*64,))
        with self.assertRaises(backup.BackupError):backup.export_world(self.root,ident)


if __name__ == '__main__':
    unittest.main(verbosity=2)
