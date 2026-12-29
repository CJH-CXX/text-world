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

    def test_explicit_split_reply_preserves_actual_diagnostic_prose_and_one_action(self):
        before=self.rows()
        payload={**RAW_INVALID,'voices':{'许宁':[2,3]}}
        out=self.act(payload,intent='问许宁，'+QUESTION)
        self.assertEqual(out['revision'],len(before)+1,out.get('native_intent'))
        self.assertEqual(out['text'],RAW_INVALID['prose'])
        event=self.rows()[-1]
        player,=[r['action'] for r in event['results'] if r['actor']=='a']
        reply,=[r['action'] for r in event['results'] if r['actor']=='b']
        self.assertEqual(player,{'kind':'say','text':QUESTION,'targets':['b']})
        self.assertEqual(reply,{'kind':'say','text':'今晚的活儿是扫小区东边那片落叶，两个小时，现结。\n现在去，四点前就能完。你干不干？','targets':['a']})
        self.assertEqual(event['native_scene']['voice_parts'],{'b':[2,3]})
        self.assertEqual(event['civilization']['cash']['a'],before[-1]['civilization']['cash']['a'])
        self.assertEqual(len(self.messages),1)
        self.assertFalse(out['suggested_count'])
        self.assertEqual(self.q('history',id=self.wid,end=len(before)+1)['lines'][-1],RAW_INVALID['prose'])
        content=self.q('backup_export',id=self.wid)['content']
        restored=self.q('backup_import',content=content)['id']
        self.assertEqual(self.q('backup_export',id=restored)['content'],content)

    def test_split_reply_does_not_own_player_line_or_guess_a_quote(self):
        before=self.rows()
        for value in ([2],[3,2],[2,2],[1,3],[2,4],[2,True],['2',3],[2,3,4],[],[2,[3]]):
            with self.subTest(value=value):
                out=self.act({**RAW_INVALID,'voices':{'许宁':value}},intent='问许宁，'+QUESTION)
                self.assertEqual(out['native_intent']['status'],'clarify')
                self.assertEqual(self.rows(),before)
        invalid={**RAW_INVALID,'voice_parts':{'b':[2,3]}}
        out=self.act(invalid,intent='问许宁，'+QUESTION)
        self.assertIn('native_intent',out)
        self.assertEqual(self.rows(),before)

    def test_split_reply_in_fixed_action_and_resealed_archive(self):
        import world_backup
        out=self.act({'prose':RAW_INVALID['prose'],'voices':{'b':[2,3]}},say=QUESTION,target='b')
        self.assertEqual(out['text'],RAW_INVALID['prose'])
        stable=self.rows()
        previous=set(self.root.glob('*.sqlite'))
        for forged in ({'b':[3,2]},{'b':[1,2,3]},{'b':[2,2]},{'a':[2,3]},{'c':[2,3]}, {},None,'remove'):
            with self.subTest(forged=forged):
                rows=self.rows()
                meta=rows[-1]['native_scene']
                if forged=='remove':
                    del meta['voice_parts']
                else:
                    meta['voice_parts']=forged
                backup=world_backup._seal(rows,'ultra')
                result=json.loads(mobile.dispatch(json.dumps(dict(root=str(self.root),op='backup_import',
                    content=json.dumps(backup,ensure_ascii=False)),ensure_ascii=False)))
                self.assertFalse(result['ok'])
                self.assertEqual(set(self.root.glob('*.sqlite')),previous)
                self.assertEqual(self.rows(),stable)

    def test_rewritten_player_line_still_requires_one_time_review(self):
        before=self.rows()
        changed={**RAW_INVALID,'prose':RAW_INVALID['prose'].replace(QUESTION,'我愿意接这份工。'),
                 'voices':{'许宁':[2,3]}}
        result=self.act(changed,intent='继续问许宁，'+QUESTION)
        review=result['native_intent']
        self.assertEqual(review['status'],'confirmation_required')
        self.assertEqual(before,self.rows())
        self.assertEqual(len(self.messages),1)
        done=self.q('act',id=self.wid,revision=review['revision'],native_intent_token=review['token'],confirmed=True)
        self.assertEqual(done['text'],changed['prose'])
        self.assertEqual(done['revision'],len(before)+1)
        stable=self.rows()
        self.assertEqual(stable[-1]['civilization']['cash'],before[-1]['civilization']['cash'])
        again=json.loads(mobile.dispatch(json.dumps(dict(root=str(self.root),op='act',id=self.wid,
            revision=done['revision'],native_intent_token=review['token'],confirmed=True))))
        self.assertFalse(again['ok'])
        self.assertEqual(len(self.messages),1)
        self.assertEqual(stable,self.rows())

    def test_unpunctuated_followup_may_only_gain_a_final_question_mark(self):
        self.act(RAW_VALID,intent='问许宁，'+QUESTION)
        story='「明天几点？」许宁瞄了眼手机。「早上八点。」她又补了一句。「在东门等。」'
        reply={**RAW_VALID,'prose':story,'voices':{'许宁':[2,3]}}
        result=self.act(reply,intent='继续问许宁，明天几点')
        self.assertEqual(result['text'],story,result.get('native_intent'))
        self.assertIn(ANSWER,str(self.messages[-1][1]))
        next_story='「在哪碰头？」许宁指了指远处。「门卫室旁边。」她又抬了抬手。「挨着车棚那头。」'
        self.assertEqual(self.act({**reply,'prose':next_story},intent='向许宁问，在哪碰头')['text'],next_story)
        before=self.rows()
        for words,altered in [('继续问许宁，明天几点','那我答应了，明天几点？'),
                              ('继续问许宁，明天几点','明天几点！'),
                              ('继续问许宁，「明天几点」','明天几点？'),
                              ('对许宁说，明天几点','明天几点？')]:
            with self.subTest(words=words,altered=altered):
                result=self.act({**reply,'prose':story.replace('明天几点？',altered)},intent=words)
                self.assertEqual(result['native_intent']['status'],'confirmation_required')
                self.assertEqual(self.rows(),before)

    def test_local_voice_segments_are_private_to_the_actual_listener(self):
        def local(words,story,add=None):
            def response(data):
                result={'prose':story,'voices':{actor:'wait' for actor in data['应行动']},
                        'selection':self.choose(data,'停留或在此地行动')}
                result['voices']['柯宁']=[2,3]
                if add:result['patch']=add
                return result
            data=self.act(response,intent=words)
            self.assertEqual(data['text'],story,data.get('native_intent'))
        local('问柯宁，扳手在哪？','柯宁拉开抽屉。「扳手在哪？」「分两层。」她敲了敲下面那格。「红柄的在底下。」',
              {'people':['柯宁']})
        mobile.WORLD_POOL.close()
        local('继续问柯宁，借用多久？','「借用多久？」柯宁合上抽屉。「天黑前还我。」她想了想。「给我留个条就行。」')
        self.assertIn('红柄的在底下',str(self.messages[-1][1]))
        self.assertEqual(self.rows()[-1]['native_scene']['continuity']['patch']['lines'],{'柯宁':[2,3]})
        self.act(RAW_VALID,intent='问许宁，'+QUESTION)
        self.assertNotIn('红柄的在底下',str(self.messages[-1][1]))
        self.assertNotIn('给我留个条',str(self.messages[-1][1]))
        backup=self.q('backup_export',id=self.wid)['content']
        restored=self.q('backup_import',content=backup)['id']
        self.assertEqual(backup,self.q('backup_export',id=restored)['content'])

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
