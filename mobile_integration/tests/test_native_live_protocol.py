"""Offline replay of a real DeepSeek format mismatch and its safe normalization.
The observed model response is an isolated synthetic world, not player data.
Every actual network connection is blocked; the production JSON dispatcher runs.
"""
import json
import unittest
from unittest.mock import patch

from test_native_writer import WorldCase, mobile
from ane_engine.native_writer import _current_actor_id

QUESTION = '社区临时帮工是怎么安排的？'
ANSWER = '就贴在上头，两人一组，今晚这点儿。干满两钟头，社区那边给两块。'
# Actual two-request diagnosis 2026-12-29 on 2e612bb:
# First: visible name and a singleton voice list, plus an unbound third quote.
# Second: exact valid structure after a compact schema example.
RAW_INVALID = {'prose':'「社区临时帮工是怎么安排的？」\n\n许宁把手机按灭，屏幕的光从她脸上退下去。「今晚的活儿是扫小区东边那片落叶，两个小时，现结。」她朝东边抬了抬下巴，「现在去，四点前就能完。你干不干？」\n\n夜风穿过楼缝，吹动她脚边的塑料袋，发出细碎的响声。路灯只亮了半排，东边那片黑得更沉。',
               'voices':{'许宁':[2]},'selection':{'id':1,'args':{'targets':['许宁'],'line':1}}}
RAW_VALID = {'prose':'「'+QUESTION+'」\n\n许宁往楼道里的公告板努了努嘴：「'+ANSWER+'」',
             'voices':{'b':2},'selection':{'id':1,'args':{'targets':['b'],'line':1}}}


class LiveProtocol(WorldCase):
    def setUp(self):
        blocker=patch('socket.socket.connect',side_effect=AssertionError('network disabled'))
        blocker.start()
        self.addCleanup(blocker.stop)
        super().setUp()

    def create(self):
        p=self.q('preview',source='合成测试：人与人相遇，普通日常与后续真实互动。',config={
            'family':'都市日常','subgenre':'校园恋爱','seed':23,'character':{'name':'陆原'}})
        self.wid=self.q('create',token=p['token'],mode='ultra')['id']
        self.native()

    def q(self,op,**kwargs):
        value=json.loads(mobile.dispatch(json.dumps(dict(root=str(self.root),op=op,**kwargs),ensure_ascii=False)))
        self.assertTrue(value['ok'],value.get('message'))
        return value['data']

    def test_observed_actual_response_and_non_guessing(self):
        before=self.rows()
        result=self.act(RAW_INVALID,intent='问许宁，'+QUESTION)
        self.assertEqual(self.rows(),before)
        # Target aliases no longer fail; the genuinely unbound quote still must.
        self.assertEqual(result['native_intent']['diagnostic']['stage'],'actor_coverage')
        result=self.act(RAW_VALID,intent='问许宁，'+QUESTION)
        self.assertEqual(result['text'],RAW_VALID['prose'])
        self.assertEqual(result['revision'],len(before)+1)
        self.assertIn('"voices":{"b":2}',self.messages[-1][0])

    def test_alias_exactness_duplicates_remote_and_unbound(self):
        before=self.rows()
        for voices, targets in [({'许宁':[2],'b':2},['许宁']),
                                 ({'陌生人':[2]},['许宁']),
                                 ({'许宁':[2]},['陌生人']),
                                 ({'许宁':[2,3]},['许宁']),
                                 ({'许宁':[True]},['许宁']),
                                 ({'许宁':[2]},['b','许宁'])]:
            with self.subTest(voices=voices,targets=targets):
                payload={**RAW_VALID,'voices':voices,'selection':{'id':1,'args':{'targets':targets,'line':1}}}
                r=self.act(payload,intent='问许宁，'+QUESTION)
                self.assertEqual(self.rows(),before)
                self.assertIn('native_intent',r)
        with self.assertRaises(ValueError):
            _current_actor_id('同名人', {'b'}, {'b':'同名人','c':'同名人'})
        with self.assertRaises(ValueError):
            _current_actor_id('离场人', {'b'}, {'b':'在场人','c':'离场人'})

    def test_visible_followup_only_addresses_named_person(self):
        self.act(RAW_VALID,intent='问许宁，'+QUESTION)
        for prefix in ('继续问','我接着问','再问','追问'):
            with self.subTest(prefix=prefix):
                ask='明天几点'
                story=f'「{ask}」许宁看了看表。「早上八点。」'
                def reply(data):
                    return {'prose':story,'voices':{'许宁':2},
                            'selection':self.choose(data,'说话',targets=['许宁'],line=1)}
                out=self.act(reply,intent=prefix+'许宁，'+ask)
                packet=self.messages[-1][1]
                self.assertEqual([row[1] for row in packet['玩家动作']],['说话'])
                self.assertEqual(set(packet['在场']),{'b'})
                self.assertEqual(out['text'],story)
                event=self.rows()[-1]
                self.assertEqual(next(r['action'] for r in event['results'] if r['actor']=='a'),
                                 {'kind':'say','targets':['b'],'text':ask})
        before=self.rows()
        n=len(self.messages)
        unknown=self.q('act',id=self.wid,revision=len(before),intent='继续问陌生人，明天几点',
                       online=True,key='OFFLINE_FIXTURE')
        self.assertEqual(unknown['native_intent']['provider_calls'],0)
        self.assertEqual(len(self.messages),n)
        self.assertEqual(self.rows(),before)

    def test_twenty_turns_alias_replay_archive_and_reopen(self):
        start=self.rows()
        for i in range(20):
            question=f'今天帮工第{i+1}件事是什么？'
            answer=f'第{i+1}件事先去登记，等通知。'
            story=f'「{question}」\n\n许宁指了指公告板。「{answer}」'
            def fixture(data):
                self.assertEqual(set(data['在场']),{'b'})
                return {'prose':story,'voices':{'许宁':[2]},
                        'selection':self.choose(data,'说话',targets=['许宁'],line=1)}
            result=self.act(fixture,intent='问许宁，'+question)
            self.assertEqual(result['text'],story,result.get('native_intent'))
            self.assertEqual(result['revision'],len(start)+i+1)
            self.assertEqual(self.rows()[-1]['native_scene']['prose'],story)
            if i in (7,15):
                mobile.WORLD_POOL.close()
                self.assertEqual(self.q('read',id=self.wid)['text'],story)
                backup=self.q('backup_export',id=self.wid)['content']
                previous=self.wid
                self.wid=self.q('backup_import',content=backup)['id']
                self.assertNotEqual(self.wid,previous)
                self.assertEqual(self.q('backup_export',id=self.wid)['content'],backup)
                self.native()
        self.assertEqual(len(self.messages),20)
        self.assertEqual(len(self.rows()),len(start)+20)
        print('LIVE PROTOCOL: 20 alias-bound production mobile.dispatch fixture turns, 2 cold reopens and 2 exact native backup roundtrips, zero API calls')

if __name__ == "__main__":
    unittest.main(verbosity=2)
