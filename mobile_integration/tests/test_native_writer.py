"""Transport-level native reading tests. All worlds, replies and usage are local.

Use the real mobile dispatcher, billing wrapper and DeepSeek serializer.
Intercept the HTTP call at lite.open_model. No provider or user save is read.
"""
from contextlib import closing
from io import BytesIO
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [os.environ['TW_TEST_PACKAGE_ROOT']] if 'TW_TEST_PACKAGE_ROOT' in os.environ else [
    str(ROOT/'mobile_integration/assets'), str(ROOT/'lite_engine'), str(ROOT)]
import mobile
from lite import LiteWorld
from engine.civilization import conservation
from ane_engine.native_scene import NativeValidationError
from ane_engine.native_writer import writing_view


class WorldCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.addCleanup(mobile.WORLD_POOL.close)
        self.messages = []
        self.replies = []
        self.hook = patch('lite.open_model', side_effect=self._wire)
        self.hook.start()
        self.addCleanup(self.hook.stop)
        self.create()

    def create(self, family='东方仙侠', subgenre='凡人修仙'):
        preview = self.q('preview', source='药田看守，雨后问路', config={
            'family':family, 'subgenre':subgenre, 'seed':11, 'character':{'name':'陆原'}})
        self.wid = self.q('create', token=preview['token'], mode='ultra')['id']
        self.native()

    def native(self):
        read = self.q('read', id=self.wid)
        self.q('narrative_mode', id=self.wid, revision=read['revision'], mode='native')

    def q(self, op, **kw):
        return mobile.handle({'op':op,'root':str(self.root), **kw})

    def _wire(self, req, timeout):
        request = json.loads(req.data)
        system, user = request['messages']
        self.assertEqual(request.get('response_format'), {'type':'json_object'})
        data = json.loads(user['content'])
        self.messages.append((system['content'], data))
        self.assertTrue(self.replies, 'unexpected extra inference')
        value = self.replies.pop(0)
        if callable(value):
            value = value(data)
        body = {'choices':[{'finish_reason':'stop','message':{'content':json.dumps(value, ensure_ascii=False)}}],
                'usage':{}}
        return BytesIO(json.dumps(body).encode())

    def rows(self):
        with closing(LiteWorld(self.root / (self.wid + '.sqlite'), offline=True)) as world:
            self.assertTrue(conservation(world.kernel.verify()['civilization'])['ok'])
            return world.kernel.records()

    def act(self, reply, **kw):
        revision = self.q('read', id=self.wid)['revision']
        self.replies.append(reply)
        before = len(self.messages)
        try:
            return self.q('act', id=self.wid, revision=revision, online=True, model='deepseek-flash',
                          key='OFFLINE_FIXTURE', **kw)
        finally:
            self.assertEqual(len(self.messages), before + 1)
            self.assertFalse(self.replies)

    @staticmethod
    def choose(data, label, **args):
        n, = [row[0] for row in data['玩家动作'] if row[1] == label]
        return {'id':n, 'args':args}


QUESTION = '雨停了，药田今天还缺帮手吗？'
ANSWER = '缺。你看，东边那垄还泡着呢。'
SCENE = '「'+QUESTION+'」\n\n许清把斗笠往后一推，指了指田埂。「'+ANSWER+'」'


class WriterTests(WorldCase):
    def test_free_question_single_prose_two_exact_speeches(self):
        def reply(data):
            return {'prose':SCENE, 'voices':{'b':2},
                    'selection':self.choose(data, '说话', targets=['b'], line=1)}
        before = self.rows()
        result = self.act(reply, intent='请问许清，'+QUESTION)
        self.assertEqual(result['text'], SCENE)
        rows = self.rows()
        self.assertEqual(rows[:-1], before)
        actions = {r['actor']:r['action'] for r in rows[-1]['results']}
        self.assertEqual(actions['a'], {'kind':'say','targets':['b'],'text':QUESTION})
        self.assertEqual(actions['b'], {'kind':'say','targets':['a'],'text':ANSWER})
        self.assertEqual(rows[-1]['native_scene']['prose'], SCENE)
        mobile.WORLD_POOL.close()
        self.assertEqual(self.q('read',id=self.wid)['text'], SCENE)
        self.assertEqual(len(self.messages), 1)
        prompt, packet = self.messages[0]
        self.assertEqual(packet['眼前'], '外门院落')
        self.assertEqual(packet['在场']['b']['称呼'], '许清')
        self.assertIn('药田协作', packet['在场']['b']['招工'])
        self.assertEqual(set(packet['在场']), {'b'})
        for field in ('inventory','profile','current_player_state','trust','hunger','OFFLINE_FIXTURE',
                      'practice_courses','cash','system_assumption','established_index','civ_loan_offer'):
            self.assertNotIn(field, str(packet))
        self.assertLess(len(json.dumps(packet, ensure_ascii=False)), 2500)
        self.assertLess(len(prompt), 1100)

    def test_fixed_speech_and_reply_are_never_rewritten(self):
        result = self.act({'prose':SCENE,'voices':{'b':2}}, say=QUESTION, target='b')
        self.assertEqual(result['text'], SCENE)
        self.assertNotIn('exact_dialogue_restored', result['native_validation']['repairs'])
        self.assertNotIn('玩家动作', self.messages[0][1])
        self.assertEqual(self.messages[0][1]['玩家原话'], QUESTION)

    def test_speech_change_duplicate_or_remote_actor_fails_closed(self):
        before = self.rows()
        for bad in [{'prose':SCENE,'voices':{}}, {'prose':SCENE,'voices':{'b':True}},
                    {'prose':SCENE,'voices':{'b':1}}, {'prose':SCENE,'voices':{'b':3}},
                    {'prose':SCENE,'voices':{'b':2,'c':'wait'}},
                    {'prose':SCENE,'voices':{'b':2},'actors':{}},
                    {'prose':SCENE+'「'+ANSWER+'」','voices':{'b':2}},
                    {'prose':SCENE.replace(QUESTION,'我答应借钱。'),'voices':{'b':2}}]:
            with self.subTest(bad=bad), self.assertRaises(NativeValidationError):
                self.act(bad, say=QUESTION, target='b')
            self.assertEqual(self.rows(), before)

    def test_no_offstage_memory_or_actor_profile_on_wire(self):
        packet = {'public':{'visible_people':{'b':'路人'},'current_player_state':{'inventory':'RAW_MARKER'}},
                  'player':'a','action':{'kind':'wait'},'actors':{
                    'c':{'world':{'nearby':['c']},'profile':{'name':'RAW_MARKER'}},
                    'b':{'actor':'b','world':{'nearby':['b','a']},'profile':{'name':'RAW_MARKER'},
                         'recall':[{'text':'RAW_MARKER'}, {'text':'RAW_MARKER','speaker':'c'},
                                   {'text':'雨停了','speaker':'a'}]}}}
        view = writing_view(packet)
        self.assertEqual(view['应行动'], ['b'])
        self.assertEqual(view['在场']['b']['听你说过'], ['雨停了'])
        self.assertNotIn('RAW_MARKER', str(view))

    def test_rewording_requires_review_then_no_second_inference(self):
        before = self.rows()
        def reply(data):
            return {'prose':'「我答应跟你一起走。」\n\n许清把门推开了。', 'voices':{'b':'wait'},
                    'selection':self.choose(data, '说话', targets=['b'], line=1)}
        result = self.act(reply, intent='问许清打算去哪儿')
        self.assertEqual(self.rows(), before)
        preview = result['native_intent']
        self.assertEqual(preview['status'], 'confirmation_required')
        self.assertIn('我答应跟你一起走', preview['display'])
        self.assertNotIn('把门推开', str(result))
        done = self.q('act', id=self.wid, revision=preview['revision'],
                      native_intent_token=preview['token'], confirmed=True)
        self.assertEqual(done['revision'], len(before)+1)
        self.assertEqual(len(self.messages), 1)

    def test_visible_person_can_leave_instead_of_replying(self):
        def reply(data):
            destinations = data['在场']['b']['可选']
            move, = [key for key, label in destinations.items() if label == '前往药田']
            return {'prose':'「'+QUESTION+'」\n\n许清没顾上答话，提着锄头往药田赶。', 'voices':{'b':move}}
        self.act(reply, say=QUESTION, target='b')
        row = self.rows()[-1]
        person = next(r for r in row['results'] if r['actor']=='b')
        self.assertEqual(person['action'], {'kind':'move','destination':'herb_field'})
        self.assertEqual(person['status'], 'accepted')
        self.assertIn('b', row['world']['busy'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
