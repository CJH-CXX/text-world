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



class LocalContinuityTests(WorldCase):
    """Existing M9 chronology, synthetic prose, no new assets or player choices."""
    def local(self, words, story, patch_data=None, voices=None, check=None):
        def reply(data):
            if check:
                check(data)
            output = {'prose':story,'voices':{a:'wait' for a in data['应行动']},
                      'selection':self.choose(data,'停留或在此地行动')}
            output['voices'].update(voices or {})
            if patch_data is not None:
                output['patch'] = patch_data
            return output
        return self.act(reply, intent=words)

    def discover(self):
        story = '雨沿着蓑衣滴了一路。纪禾踩过水洼，转身往东渠跑。「你听，水声不对。」'
        result = self.local('听听外面的动静',story,{'people':['纪禾'],'places':['东渠'],
                            'leave':{'纪禾':'东渠'}},{'纪禾':1})
        self.assertEqual(result['text'],story,result.get('native_intent'))
        return story

    def visit(self):
        story = '绕到东渠时，纪禾正趴在石板上。\n\n「水从哪儿来的？」\n\n「这儿。你弯下腰就看见了。」\n\n石缝里有水在冒。'
        result = self.local('去东渠，再问纪禾，水从哪儿来的？',story,{'open':['石缝']},{'纪禾':2})
        self.assertEqual(result['text'],story,result.get('native_intent'))
        self.assertEqual(self.rows()[-1]['native_scene']['continuity']['actions'],
                         [['visit','东渠'],['ask','纪禾','水从哪儿来的？']])
        return story

    def test_same_save_named_person_place_incident_reopen_import_followup(self):
        initial = self.rows()
        stories = [self.discover()]
        # No offsite speech, even if a known name was mentioned.
        old = self.rows()
        response = self.q('act',id=self.wid,revision=len(old),intent='问纪禾，怎么了？',
                          online=True,key='OFFLINE_FIXTURE')
        self.assertEqual(response['native_intent']['provider_calls'],0)
        self.assertEqual(self.rows(),old)
        mobile.WORLD_POOL.close()
        stories.append(self.visit())
        def known(data):
            scene = data['此处见闻']
            self.assertEqual(scene['脚下'], '东渠')
            self.assertIn('石缝',scene['未完'])
            self.assertIn('水从哪儿来的？',scene['相识']['纪禾'])
            self.assertIn('这儿。你弯下腰就看见了。',scene['相识']['纪禾'])
        story = '石缝那头冒出几个泡。纪禾把耳朵贴到石板上。\n\n「听得见吗？」\n\n「嗯，底下是空的。」'
        result = self.local('检查石缝，再问纪禾，听得见吗？',story,{'advance':['石缝']},{'纪禾':2},known)
        self.assertEqual(result['text'],story,result.get('native_intent'))
        stories.append(story)
        before = self.rows()
        self.assertEqual(before[:len(initial)], initial)
        self.assertNotIn('纪禾', before[-1]['world']['positions'])
        self.assertNotIn('东渠', before[-1]['world']['places'])
        self.assertNotIn('纪禾', before[-1]['civilization']['cash'])
        self.assertEqual([x for x in self.q('history',id=self.wid)['lines'] if x in stories],stories)
        exported = self.q('backup_export',id=self.wid)['content']
        original = self.wid
        self.wid = self.q('backup_import',content=exported)['id']
        self.assertNotEqual(self.wid,original)
        self.assertEqual(before,self.rows())
        self.assertEqual(self.q('read',id=self.wid)['text'], story)
        self.native()
        story = '纪禾拧紧最后一道木楔。石缝里的水慢慢停了。'
        result = self.local('再等等，看那边的水势',story,{'close':['石缝']})
        self.assertEqual(result['text'],story,result.get('native_intent'))
        self.assertIn('那头冒出几个泡',self.messages[-1][1]['此处见闻']['未完']['石缝'])
        immutable = self.rows()
        bad = self.local('看看周围','石缝再度裂开。',{'open':['石缝']})
        self.assertEqual(bad['native_intent']['status'],'clarify')
        self.assertEqual(immutable,self.rows())
        self.assertIn('石缝',self.messages[-1][1]['此处见闻']['已结束'])
        self.wid = original
        self.assertEqual(self.rows(),before)
        self.assertEqual(len(self.messages),5)

    def test_reader_choice_uses_real_id_and_rechecks_site(self):
        self.discover()
        read = self.q('read',id=self.wid)
        visit = next(x for x in read['actions'] if x.get('local_step')==['visit','东渠'])
        self.assertEqual(visit['label'],'去东渠')
        self.assertIn(visit, read['actions'][:read['suggested_count']])
        def arrive(data):
            self.assertEqual(data['依次进行'],[['visit','东渠']])
            self.assertIn('纪禾',data['此处见闻']['相识'])
            self.assertNotIn('玩家动作',data)
            return {'prose':'东渠的水浸过鞋面，一道石缝往外冒水。','voices':{k:'wait' for k in data['应行动']},
                    'patch':{'open':['石缝']}}
        result = self.act(arrive,scene_choice_id=visit['id'])
        self.assertEqual(result['revision'],read['revision']+1)
        old = self.rows()
        with self.assertRaises(ValueError):
            self.q('act',id=self.wid,revision=len(old),scene_choice_id=visit['id'],online=True,key='OFFLINE_FIXTURE')
        self.assertEqual(old,self.rows())
        self.assertEqual(len(self.messages),2)
        follow = next(x for x in result['actions'] if x.get('local_step')==['inspect','石缝'])
        result = self.act(lambda d:{'prose':'石缝里露出一角湿布。','voices':{k:'wait' for k in d['应行动']},
                                    'patch':{'advance':['石缝']}},scene_choice_id=follow['id'])
        self.assertEqual(self.rows()[-1]['native_scene']['continuity']['actions'],[['inspect','石缝']])
        self.q('narrative_mode',id=self.wid,revision=result['revision'],mode='legacy')
        self.assertFalse(any(x.get('local_step') for x in self.q('read',id=self.wid)['actions']))
        self.native()
        self.assertTrue(any(x.get('local_step') for x in self.q('read',id=self.wid)['actions']))

    def test_unseen_names_rumors_closure_and_rights_cannot_be_written(self):
        before = self.rows()
        for patch_data in ({'people':['许清']},{'places':['药田']},{'open':['从没提过']},
                           {'people':['石桥'],'places':['石桥']},{'people':['甲乙','甲乙']},
                           {'people':['甲乙'],'cash':10000},{'close':['石桥']},{'leave':{'甲乙':'石桥'}},
                           {'people':['甲乙'],'lines':{'甲乙':1}},{'places':['石桥'],'actions':[['visit','石桥']]},
                           {'people':['术士'],'inventory':{'灵石':1}}, {'people':{'坏':'结构'}},
                           {'people':['术士'],'leave':{'术士':'山下坊市'}}):
            out = self.local('看看旁边', '许清说起药田和石桥。甲乙和术士都在旁边。',patch_data)
            self.assertEqual(out['native_intent']['status'],'clarify',patch_data)
            self.assertEqual(self.rows(),before)
        out = self.local('仔细听','甲乙摇头。「听说东边有座石桥。」',{'people':['甲乙'],'places':['石桥']},{'甲乙':1})
        self.assertEqual(out['native_intent']['status'],'clarify')
        self.assertEqual(self.rows(),before)

    def test_late_resource_failure_and_corrupt_archive_leave_no_partial_change(self):
        import world_backup
        before = self.rows()
        with self.assertRaises(NativeValidationError):
            self.local('看看四周','纪禾跑来，你获得一万灵石。',{'people':['纪禾']})
        self.assertEqual(before,self.rows())
        self.discover()
        stable = self.rows()
        original = set(self.root.glob('*.sqlite'))
        for forged in ({'at':'market'},{'actions':[['visit','东渠']]},
                       {'patch':{'people':['纪禾'],'lines':{'纪禾':2}}},
                       {'patch':{'open':['东渠'],'close':['东渠']}}):
            rows = self.rows()
            rows[-1]['native_scene']['continuity'].update(forged)
            envelope = world_backup._seal(rows,'ultra')
            with self.assertRaises(world_backup.BackupError):
                self.q('backup_import',content=json.dumps(envelope,ensure_ascii=False))
            self.assertEqual(set(self.root.glob('*.sqlite')),original)
            self.assertEqual(self.rows(),stable)

    def test_invalid_second_action_or_nonliteral_question_is_atomic(self):
        self.discover()
        stable = self.rows()
        out = self.q('act',id=self.wid,revision=len(stable),intent='去东渠，再支付一百灵石',
                     online=True,key='OFFLINE_FIXTURE')
        self.assertEqual(out['native_intent']['status'],'clarify')
        self.assertEqual(out['native_intent']['provider_calls'],0)
        self.assertEqual(self.rows(),stable)
        out = self.local('去东渠，再问纪禾，你看见了什么？','东渠就在前面，纪禾转过身。「这笔钱给你。」')
        self.assertEqual(out['native_intent']['status'],'clarify')
        self.assertEqual(self.rows(),stable)



class SequenceTests(WorldCase):
    """Test the same confirmed requests sent by Android, including concurrency."""
    def travel(self):
        opts = self.q('read',id=self.wid)['actions']
        return {'scene_choice_id':next(x['id'] for x in opts if x['action']=={'kind':'move','destination':'herb_field'}),
                'native_follow':True}

    def plan(self):
        read = self.q('read',id=self.wid)
        ids = [x['id'] for x in read['actions'] if x['action']['kind']=='civ_harvest'][:2]
        self.assertEqual(len(ids),2)
        plan = self.q('scene_plan_preview',id=self.wid,revision=read['revision'],choice_ids=ids)
        self.assertTrue(plan['ok'])
        return dict(plan_token=plan['plan_token'],plan_index=0,scene_choice_id=ids[0],confirmed=True)

    def test_arrival_in_one_chapter_preserves_span_after_import(self):
        before = self.rows()
        story = '转过山腰，药田就在眼前。田边的竹棚塌了半扇。'
        def reply(data):
            self.assertEqual(before,self.rows())  # nothing committed during inference
            self.assertEqual(data['眼前'],'药田')
            self.assertIn('到达药田',data['本段经过'])
            self.assertNotIn('玩家动作',data)
            return {'prose':story,'voices':{},'patch':{'places':['竹棚']}}
        result = self.act(reply,**self.travel())
        self.assertEqual(result['text'],story)
        self.assertEqual(result['advance']['stop_reason'],'arrived')
        self.assertEqual(result['advance']['model_batches'],1)
        rows = self.rows()
        self.assertEqual(rows[:len(before)],before)
        self.assertGreater(result['advance']['batches'],1)
        self.assertEqual(rows[-1]['world']['positions']['a'],'herb_field')
        self.assertNotIn('a',rows[-1]['world']['busy'])
        self.assertEqual(rows[-1]['native_scene']['span']['after'],len(before))
        self.assertEqual(result['chapter_after'],len(before))
        self.assertTrue(any(x.get('local_step')==['visit','竹棚'] for x in result['actions']))
        mobile.WORLD_POOL.close()
        self.assertEqual(self.q('history',id=self.wid)['lines'],[story])
        backup = self.q('backup_export',id=self.wid)['content']
        self.wid = self.q('backup_import',content=backup)['id']
        self.assertEqual(self.rows(),rows)
        self.assertEqual(self.q('read',id=self.wid)['chapter_after'],len(before))
        self.assertEqual(self.q('history',id=self.wid)['lines'],[story])
        self.assertEqual(len(self.messages),1)

    def test_approved_plan_settles_both_steps_without_extra_call(self):
        before = self.rows()
        args = self.plan()
        self.assertEqual(self.rows(),before)
        result = self.act({'prose':'药草还挂着水珠。你把水壶浸进泉眼，听它咕嘟咕嘟灌满。','voices':{}},**args)
        self.assertEqual(result['plan_done'],2)
        self.assertFalse(result['plan_continue'])
        rows = self.rows()[len(before):]
        self.assertEqual(len(rows),2)
        self.assertEqual([next(x['action']['resource'] for x in row['results'] if x['actor']=='a')
                          for row in rows],['herbs','water'])
        self.assertEqual(result['advance']['completed_actions'],2)
        self.assertEqual(self.messages[0][1]['应行动'],[])
        self.assertEqual(len(self.q('history',id=self.wid)['lines']),1)
        with self.assertRaises(ValueError):
            self.q('act',id=self.wid,revision=result['revision'],**args)
        self.assertEqual(len(self.messages),1)

    def test_practice_goal_sees_actual_teaching_limits_and_completion(self):
        read = self.q('read',id=self.wid)
        before = self.rows()
        topic = read['practice_goals'][0]['topic']
        preview = self.q('practice_goal_preview',id=self.wid,revision=len(before),topic=topic)
        args = dict(practice_goal_token=preview['token'],confirmed=True)
        result = self.act({'prose':'许清翻过叶片，露出背面一道浅白的纹路。你又挑了几片，果然认出了差别。','voices':{}},**args)
        progress = result['advance']
        goal = progress['practice_goal']
        self.assertEqual(progress['stop_reason'],'target_reached')
        self.assertGreaterEqual(goal['current'],goal['target'])
        self.assertFalse(goal['active'])
        self.assertEqual(progress['practice_completed'],1)
        self.assertEqual(goal['new_sessions'],1)
        self.assertLessEqual(goal['new_sessions'],preview['goal']['max_new_sessions'])
        self.assertGreater(progress['batches'],1)
        self.assertEqual(progress['model_batches'],1)
        rows = self.rows()
        self.assertTrue(any(r['actor']=='b' and r['action']['kind']=='civ_teach' and r['status']=='accepted'
                            for row in rows[len(before):] for r in row['results']))
        self.assertIn('许清',str(self.messages[0][1]['本段经过']))
        self.assertEqual(before[-1]['civilization']['inventories']['a']['herbs']-
                         rows[-1]['civilization']['inventories']['a']['herbs'],1)
        self.assertEqual(len(self.messages),1)

    def test_rejected_prose_and_late_write_error_roll_back_every_batch(self):
        from performance import FastKernel
        old = self.rows()
        args = self.travel()
        for reply in ({'prose':'你收到一千灵石。','voices':{}},
                      {'prose':'你发誓从此听命于他。','voices':{}},
                      {'prose':'药田就在前方。','voices':{},'assertions':[{'key':'cash','value':777}]}):
            with self.subTest(reply=reply), self.assertRaises(NativeValidationError):
                self.act(reply,**args)
            self.assertEqual(self.rows(),old)
        original_append = FastKernel.append
        appends = []
        def broken_append(kernel,event):
            path = kernel.db.execute('PRAGMA database_list').fetchone()[2]
            original_append(kernel,event)
            if path and Path(path).parent==self.root:
                appends.append(event['kind'])
                if len(appends)==2:
                    raise RuntimeError('synthetic late write fault')
        with patch.object(FastKernel,'append',broken_append), self.assertRaisesRegex(RuntimeError,'late write'):
            self.act({'prose':'你到了药田。','voices':{}},**args)
        self.assertEqual(appends,['batch','batch'])
        mobile.WORLD_POOL.close()
        self.assertEqual(self.rows(),old)
        self.assertEqual(self.q('read',id=self.wid)['revision'],len(old))

    def test_ledger_changed_while_waiting_for_model_never_appends_candidate(self):
        before = self.rows()
        def raced(data):
            with closing(LiteWorld(self.root/(self.wid+'.sqlite'),offline=True)) as other:
                other.kernel.schedule(1,'a','只用于本地并发测试的通知')
            return {'prose':'你到了药田。','voices':{}}
        with self.assertRaises(NativeValidationError) as err:
            self.act(raced,**self.travel())
        self.assertIn('stale_revision',err.exception.diagnostic['codes'])
        self.assertEqual(self.rows()[:-1],before)
        self.assertEqual(self.rows()[-1]['kind'],'schedule')

    def test_cancel_after_inference_no_intermediate_events(self):
        stop = []
        before = self.rows()
        def cancel(data):
            stop.append(True)
            return {'prose':'你到了药田。','voices':{}}
        with patch.object(mobile.RequestEvents,'cancelled',lambda _:bool(stop)):
            with self.assertRaises(NativeValidationError):
                self.act(cancel,**self.travel())
        self.assertEqual(self.rows(),before)

    def test_backup_rejects_chapter_spliced_across_old_scene(self):
        import world_backup
        self.act({'prose':SCENE,'voices':{'b':2}},say=QUESTION,target='b')
        previous = self.rows()
        self.act({'prose':'你到了药田。','voices':{}},**self.travel())
        stable = self.rows()
        for base in (0,True,len(previous)-1,len(stable)):
            rows = self.rows()
            rows[-1]['native_scene']['span']['after'] = base
            with self.assertRaises(world_backup.BackupError):
                self.q('backup_import',content=json.dumps(world_backup._seal(rows,'ultra'),ensure_ascii=False))
        self.assertEqual(self.rows(),stable)


if __name__ == '__main__':
    unittest.main(verbosity=2)
