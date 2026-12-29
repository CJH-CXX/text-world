"""Offline replay of a real DeepSeek format mismatch and its safe normalization.
The observed model response is an isolated synthetic world, not player data.
Every actual network connection is blocked; the production JSON dispatcher runs.
"""
import json
import sys
import unittest
from pathlib import Path

import test_native_longplay as play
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
        self.assertEqual(self.q('usage')['calls'],1)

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
        self.assertEqual(str(self.messages[-1][1]).count('红柄的在底下'),1)
        self.assertEqual(self.rows()[-1]['native_scene']['continuity']['patch']['lines'],{'柯宁':[2,3]})
        self.act(RAW_VALID,intent='问许宁，'+QUESTION)
        self.assertNotIn('红柄的在底下',str(self.messages[-1][1]))
        self.assertNotIn('给我留个条',str(self.messages[-1][1]))
        backup=self.q('backup_export',id=self.wid)['content']
        restored=self.q('backup_import',content=backup)['id']
        self.assertEqual(backup,self.q('backup_export',id=restored)['content'])

    def test_mixed_speakers_cannot_share_an_index_even_when_words_match(self):
        import world_backup
        prose='许宁看向门房。「已经开门了。」她喊了一声：「早啊！」柯宁也朝她挥了挥手。「早啊！」'
        def fixture(data):
            return {'prose':prose,'voices':{'b':[1,2],'柯宁':3},'patch':{'people':['柯宁']},
                    'selection':self.choose(data,'停留或在此地行动')}
        self.assertEqual(self.act(fixture,intent='在这里听一听')['text'],prose)
        archive=self.q('backup_export',id=self.wid)['content']
        restored=self.q('backup_import',content=archive)['id']
        self.assertEqual(self.q('backup_export',id=restored)['content'],archive)
        previous=set(self.root.glob('*.sqlite'))
        rows=self.rows()
        rows[-1]['native_scene']['continuity']['patch']['lines']['柯宁']=2
        forged=world_backup._seal(rows,'ultra')
        self.assertFalse(play.call(self.root,'backup_import',content=json.dumps(forged,ensure_ascii=False))['ok'])
        self.assertEqual(set(self.root.glob('*.sqlite')),previous)
        self.assertEqual(self.q('backup_export',id=self.wid)['content'],archive)

    def test_split_dialogue_cannot_imply_a_player_choice_or_receipt(self):
        previous=self.q('backup_export',id=self.wid)['content']
        rows=self.rows()
        for claim in ('你当即决定留下来。','你获得一万元。'):
            with self.subTest(claim=claim):
                self.replies.append({**RAW_INVALID,'voices':{'许宁':[2,3]},'prose':RAW_INVALID['prose']+claim})
                result=play.call(self.root,'act',id=self.wid,revision=len(rows),online=True,
                                 key='OFFLINE_FIXTURE',intent='问许宁，'+QUESTION)
                self.assertFalse(result['ok'])
                self.assertEqual(self.rows(),rows)
                self.assertEqual(self.q('backup_export',id=self.wid)['content'],previous)
        self.assertEqual(len(self.messages),2)
        self.assertEqual(self.q('usage')['calls'],2)

    def test_meet_and_local_followup_can_only_add_question_punctuation(self):
        def reply(prose,meet=False):
            def fixture(data):
                response={'prose':prose,'voices':{'白玲':[2,3]},
                          'selection':self.choose(data,'停留或在此地行动')}
                if meet:response['patch']={'people':['白玲']}
                return response
            return fixture

        first='「今晚谁值班？」白玲合上本子。「我值班。」她抬手指了指窗边。「就坐在那儿。」'
        out=self.act(reply(first,True),intent='问白玲，今晚谁值班')
        self.assertEqual(out['text'],first,out.get('native_intent',{}).get('diagnostic'))
        self.assertEqual(self.rows()[-1]['native_scene']['continuity']['actions'],[['meet','白玲','今晚谁值班？']])
        mobile.WORLD_POOL.close()
        story='「明天几点？」白玲翻过一页。「八点见。」她把笔帽扣上。「在东门。」'
        out=self.act(reply(story),intent='继续问白玲，明天几点')
        self.assertEqual(out['text'],story,out.get('native_intent',{}).get('diagnostic'))
        self.assertEqual(self.rows()[-1]['native_scene']['continuity']['actions'],[['ask','白玲','明天几点？']])
        self.assertEqual(str(self.messages[-1][1]).count('我值班。'),1)
        stable=self.rows()
        for words,prose in [('继续问白玲，「明天几点」',story),('对白玲说，明天几点',story),
                            ('继续问白玲，明天几点',story.replace('明天几点？','好，我会到。')),
                            ('继续问白玲，明天几点',story.replace('明天几点？','明天几点！'))]:
            with self.subTest(words=words,prose=prose):
                result=self.act(reply(prose),intent=words)
                self.assertEqual(result['native_intent']['status'],'clarify')
                self.assertEqual(self.rows(),stable)
        archive=self.q('backup_export',id=self.wid)['content']
        imported=self.q('backup_import',content=archive)['id']
        self.assertEqual(self.q('backup_export',id=imported)['content'],archive)

    def test_multi_quote_binding_cannot_speak_for_the_player_or_hide_truncation(self):
        import world_backup
        prefix='「'+QUESTION+'」许宁收好手机。「八点在东门集合。」'
        def reply(tail):
            return {**RAW_VALID,'prose':prefix+tail,'voices':{'许宁':[2,3]}}
        before=self.rows()
        for tail in ('你接着说：「我会留下。」','我说：「算我一个。」',
                     '许宁提醒道：「带上手套。」她又说：「还有一件事',
                     '她又说：「早点来。」"好，我答应。"'):
            with self.subTest(tail=tail):
                out=self.act(reply(tail),intent='问许宁，'+QUESTION)
                self.assertEqual(self.rows(),before)
                self.assertEqual(out['native_intent']['status'],'clarify')
        for tail in ('她转过来对你说：「别着急。」','你听她说：「先到门边等我。」',
                     '她又说：「牌子上写着“入口”。」'):
            story=reply(tail)
            self.assertEqual(self.act(story,intent='问许宁，'+QUESTION)['text'],story['prose'])
        rows=self.rows()
        meta=rows[-1]['native_scene']
        meta['prose']=meta['prose'].replace('她又说：','我说：')
        previous=set(self.root.glob('*.sqlite'))
        forged=json.dumps(world_backup._seal(rows,'ultra'),ensure_ascii=False)
        self.assertFalse(play.call(self.root,'backup_import',content=forged)['ok'])
        self.assertEqual(set(self.root.glob('*.sqlite')),previous)

    def test_quoted_followups_without_commas_still_require_an_exact_listener_and_line(self):
        self.act(RAW_VALID,intent='问许宁，'+QUESTION)
        for words in ('接着问许宁「明天几点？」','我追问许宁“明天几点？”','再问许宁『明天几点？』'):
            with self.subTest(words=words):
                previous=len(self.rows())
                reply={**RAW_VALID,'prose':'「明天几点？」许宁看了看表。「早上八点。」她指了指门口。「东门见。」',
                       'voices':{'许宁':[2,3]}}
                out=self.act(reply,intent=words)
                self.assertEqual([x[1] for x in self.messages[-1][1]['玩家动作']],['说话'])
                self.assertEqual(out['text'],reply['prose'])
                rows=self.rows()
                self.assertEqual(len(rows),previous+1)
                calls=len(self.messages)
                retry=play.call(self.root,'act',id=self.wid,revision=previous,online=True,
                                key='OFFLINE_FIXTURE',intent=words)
                self.assertFalse(retry['ok'])
                self.assertEqual(len(self.messages),calls)
                self.assertEqual(self.q('usage')['calls'],calls)
                self.assertEqual(self.rows(),rows)
        before=self.rows()
        missing=self.q('act',id=self.wid,revision=len(before),intent='再问白玲“明天几点？”',
                       online=True,key='OFFLINE_FIXTURE')
        self.assertEqual(missing['native_intent']['provider_calls'],0)
        self.assertEqual(before,self.rows())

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


class DialogueReplay(unittest.TestCase):
    """Use the same restart, backup and receipt checks as the longplay suite."""
    asset_dir=None

    def test_followup_cannot_make_an_unavailable_resident_reply_or_spend_a_call(self):
        g=play.Longplay('test_campus')
        self.addCleanup(g.doCleanups)
        g.setUp()
        # With this seed the resident chooses to rest during the third
        # conversation with a local witness. No sleep state is injected.
        for n,q in enumerate(('信物长什么样？','收在哪儿？','是谁做的？')):
            g.turn(q,'「'+q+'」许宁答道：「'+('一枚袖扣。','箱子里。','是我姐。')[n]+'」',
                   speaker='b',target='b')
            g.turn('问白玲，'+q,'「'+q+'」白玲说：「'+('一把折扇。','窗边。','一位老友。')[n]+'」',
                   {'people':['白玲']} if n==0 else None,speaker='白玲')
        resident=next(r for r in g.prefix[-1]['results'] if r['actor']=='b')
        self.assertEqual((resident['status'],resident['action']['kind']),('accepted','rest'))
        before=g.q('backup_export',id=g.wid)['content']
        self.assertEqual(g.read['people'][0]['name'],'许宁')
        out=g.q('act',id=g.wid,revision=len(g.prefix),intent='继续问许宁，明天几点',
                online=True,key='OFFLINE_FIXTURE')
        self.assertEqual(out['native_intent']['status'],'clarify')
        self.assertEqual(out['native_intent']['provider_calls'],0)
        self.assertEqual(g.q('usage')['calls'],6)
        self.assertEqual(len(g.messages),6)
        self.assertEqual(g.q('backup_export',id=g.wid)['content'],before)
        self.assertEqual(g.rows(),g.prefix)

    def test_campus_followups(self):
        script=[
            ('第一次来怎么认领队','看那只折角的纸鹤。','有人把它别在左边袖口。'),
            ('明天几点','早上八点。','先在东门碰头。'),
            ('是靠车棚那扇门吗','对。','那边早上有豆浆摊。'),
            ('帮工要做些什么','先把旧书搬到走廊里。','分类留给馆里的人。'),
            ('有推车吗','有一辆。','左边轮子不太灵，拐弯慢些。'),
            ('书从哪儿搬','旧阅览室。','门槛高，别硬推。'),
            ('谁能开门','门房的周叔。','我去跟他说。'),
            ('下雨也搬吗','不搬。','纸一潮就粘住了。'),
            ('你怎么知道','我上回就吃过亏。','两页书撕成了一张。'),
            ('后来补好了吗','补好了。','可惜那行铅笔字没保住。'),
            ('那行字写的什么','借给春天。','就这四个字。'),
            ('是本什么书','一本旧诗集。','封皮都晒白了。'),
            ('你还记得书名吗','记不全。','只记得有个海字。'),
            ('你还想找它吗','想啊。','我已经找了一整个冬天。'),
            ('没问过馆里的人吗','问过。','他们让我先翻借书卡。'),
            ('卡还在吗','有一盒。','边角都卷起来了。'),
            ('现在能看吗','今天不行。','柜子上着锁。'),
            ('明天能借出来吗','得问管理员。','我可不敢替她点头。'),
            ('你明天也来吗','来。','不过我九点就要去排练。'),
            ('排什么戏','一出短剧。','我只管拉幕。'),
            ('来得及吗','来得及。','从东门抄近道就行。'),
            ('有什么要带的','手套。','上回有人被纸边划了手。'),
            ('还有什么得留心','看脚下。','走廊灯这几天总是坏。'),
            ('折角的纸鹤别在哪边','左边袖口。','要是没看见，就在门边等我。'),
        ]
        self.run_dialogue('campus','许宁',script)

    def test_v024_followups(self):
        self.run_dialogue('legacy','许清',[
            ('药草在哪儿晾','屋檐下。','记得把竹匾垫高。'),
            ('能晒太阳吗','先别晒。','叶尖还沾着露水。'),
            ('垫竹匾用什么','那边有块青砖。','拣干的就好。'),
        ])

    def run_dialogue(self,key,name,script):
        game=play.Longplay('test_'+key)
        self.addCleanup(game.doCleanups)
        game.setUp()
        self.assertEqual(game.read['people'],[{'id':'b','name':name}])
        checkpoints={8,18,len(script)} if key=='campus' else {len(script)}
        for n,(question,first,last) in enumerate(script,1):
            words=('问' if n==1 else ('继续问','追问','我接着问','再问')[(n-2)%4])+name+'，'+question
            if n%2:words+='？'
            question+='？'
            pause='她把半截铅笔夹进本子里。' if n==24 else '她补了一句。'
            prose=f'「{question}」\n\n{name}说：「{first}」{pause}「{last}」'
            def fixture(data):
                self.assertEqual([x[1] for x in data['玩家动作']],['说话'])
                self.assertEqual(set(data['在场']),{'b'})
                self.assertEqual(data['能应答'],['b'])
                return {'prose':prose,'voices':{name if n%3 else 'b':[2,3]},
                        'selection':game.choose(data,'说话',targets=[name],line=[1] if n%5==0 else 1)}
            previous=game.read['revision']
            game.read=game.act(fixture,intent=words,display_words=words)
            self.assertEqual(game.read['revision'],previous+1,(n,game.read.get('native_intent')))
            self.assertEqual(game.read['text'],prose)
            self.assertTrue(game.read['scene_focus'])
            self.assertEqual(game.read['suggested_count'],0)
            self.assertTrue(game.read['actions'])
            self.assertEqual(game.wid,game.origin)
            rows=game.rows()
            self.assertEqual(rows[:-1],game.prefix)
            event=rows[-1]
            self.assertEqual(event['native_scene']['voice_parts'],{'b':[2,3]})
            self.assertTrue(all(x['status']=='accepted' for x in event['results']))
            actions={r['actor']:r['action'] for r in event['results']}
            self.assertEqual(actions['a'],dict(kind='say',targets=['b'],text=question))
            self.assertEqual(actions['b'],dict(kind='say',targets=['a'],text=first+'\n'+last))
            for field in ('cash','inventories'):
                self.assertEqual(event['civilization'][field]['a'],rows[-2]['civilization'][field]['a'])
            if n==2 or n==24:
                shared='「'+script[0][1]+'」「'+script[0][2]+'」'
                self.assertIn(shared,str(game.messages[-1][1]))
            game.prefix=rows
            game.documents.append(prose)
            game.inputs.append(len(words))
            if n in checkpoints:
                game.restart()
                archive=game.checkpoint()
        game.history(game.wid)
        self.assertEqual(len(game.messages),len(script))
        self.assertEqual(game.q('usage')['calls'],len(script))
        self.assertEqual(len(game.prefix),len(game.before)+len(script))
        if self.asset_dir and key=='campus':
            (self.asset_dir/'qa-v2-dialogue.json').write_text(archive,encoding='utf-8')
        sizes=[t[0] for t in game.tallies]
        print('NATIVE MULTILINE '+json.dumps(dict(world=key,entry='mobile.dispatch',
              same_save_turns=len(script),npc_quotes=2*len(script),fixture_calls=len(game.messages),
              paid_requests=0,usage_calls=game.q('usage')['calls'],cold_reopens=game.cold_starts,
              backup_roundtrips=len(checkpoints),initial_revision=len(game.before),revision=len(game.prefix),
              player_input_chars=game.inputs,input_chars=sizes,max_chars=max(sizes),
              mean_chars=round(sum(sizes)/len(sizes),1),input_utf8_bytes=sum(t[1] for t in game.tallies))))


if __name__ == "__main__":
    if sys.argv[1:2]==['--assets']:
        DialogueReplay.asset_dir=Path(sys.argv[2])
        if not DialogueReplay.asset_dir.is_dir():
            raise ValueError('missing QA directory')
        del sys.argv[1:3]
    unittest.main(verbosity=2)
