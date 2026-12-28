"""Run the real mobile dispatcher and inspect the serialized writing request.

Only the provider is a fixture. Longplay checks the historical prefix, M9
receipts, conservation and generation count on every committed turn. Its
subprocess restarts share no Python cache with the writer.
"""
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import test_native_longplay as play
from performance import FastKernel


class Reunion(unittest.TestCase):
    asset_dir=None

    def test_shared_place_and_repeated_words_survive_a_move(self):
        game=play.Longplay('test_campus')
        self.addCleanup(game.doCleanups)
        game.setUp()
        turn=game.turn

        def ask(q,a):
            return turn('问岑舟，'+q,'「'+q+'」岑舟说：「'+a+'」',speaker='岑舟')

        turn('去附近的放映室，再问岑舟，今天放什么？',
             '进放映室时，我悄悄收起私人收据。岑舟抬头。「今天放什么？」「旧片，叫《西窗》。」',
             {'places':['放映室'],'people':['岑舟']},'岑舟')
        ask('散场以后去哪儿？','我得去接妹妹。')
        turn('往楼道里看','楼梯通往天台，岑舟已经沿着楼梯去了天台。',
             {'places':['天台'],'leave':{'岑舟':'天台'}})
        turn('问童薇，还记得在放映室的谈话吗？',
             '「还记得在放映室的谈话吗？」童薇摇头。「我只看过《远山》。」',{'people':['童薇']},'童薇')
        self.assertNotIn('西窗',str(game.messages[-1][1]))
        turn('','我登上天台。岑舟倚在栏杆上。',option=['visit','天台'])
        ask('雨停了吗？','快了。')
        ask('晚点冷吗？','风大。')
        here=ask('还记得在放映室的谈话吗？','记得。')
        self.assertIn('西窗',str(here))
        self.assertIn('接妹妹',str(here))
        for other in ('私人收据','远山','楼梯通往','快了。'):
            self.assertNotIn(other,str(here.get('读者见过')))
        self.assertNotIn('私人收据',str(here))
        # The host verifies each actual exchange, even if a provider repeats
        # itself. They should not take every slot in a finite recall window.
        q='蓝绳的暗号是什么？'
        ask(q,'两短一长，打在铃上。')
        for _ in range(10):
            ask(q,'等我忙完再说。')
        after=ask(q,'我这就来。')
        self.assertIn('两短一长',str(after))
        self.assertEqual(str(after).count('等我忙完再说。'),1)
        self.assertNotIn('西窗',str(after))
        self.assertEqual(len(game.documents),20)
        self.assertEqual(game.documents.count('「'+q+'」岑舟说：「等我忙完再说。」'),10)
        game.history(game.wid)
        game.checkpoint()
        self.assertEqual(game.q('usage')['calls'],20)
        print('NATIVE SHARED PLACE '+json.dumps(dict(entry='mobile.dispatch',same_save_turns=len(game.documents),
            fixture_calls=len(game.messages),paid_requests=0,answers=game.questions,cold_reopens=game.cold_starts,
            backup_roundtrips=2,input_chars=[t[0] for t in game.tallies],
            input_utf8_bytes=sum(t[1] for t in game.tallies),repeated_lines_in_request=str(after).count('等我忙完再说。')),
            sort_keys=True),flush=True)

    def test_return_after_twenty_chapters(self):
        game=play.Longplay('test_campus')
        self.addCleanup(game.doCleanups)
        game.setUp()
        turn=game.turn

        def ask(name,q,answer):
            return turn('问'+name+'，'+q,'「'+q+'」'+name+'说：「'+answer+'」',speaker=name)

        turn('去附近的放映室，再问岑舟，今晚放什么？',
             '放映室门口，岑舟正在贴海报。「今晚放什么？」「老片子，拷贝刚到。」',
             {'places':['放映室'],'people':['岑舟']},'岑舟')
        ask('岑舟','蓝绳的暗号是什么？','两短一长，打在铃上。')
        ask('岑舟','门口几点亮灯？','天黑以后。')
        ask('岑舟','椅子能坐吗？','避开最后一排。')
        early=ask('岑舟','蓝绳的暗号还记得吗？','记着呢。')
        self.assertIn('两短一长',str(early))
        turn('听听附近的声音','漏水声一阵接着一阵。岑舟拿起扳手，循着漏水声去找水管。门外的楼梯通向天台。',
             {'places':['天台'],'open':['漏水声'],'follow':{'岑舟':['漏水声',60]}})
        turn('','走上天台，童薇正在角落里收衣服。',{'people':['童薇']},option=['visit','天台'])
        turn('独自翻看随身笔记','趁四下无人，我从夹页里抽出一个琥珀色的信封。')
        other=ask('童薇','蓝绳的暗号是什么？','我们用紫铜哨子，没见过绳子。')
        self.assertNotIn('两短一长',str(other))
        self.assertNotIn('琥珀色',str(other))
        for q,a in (
            ('衣服都干了吗？','领口还潮着。'),('能借个夹子吗？','我得留给下一床被子。'),
            ('晾衣架怎么歪了？','风吹的。'),('你常来这里吗？','我在这儿等我弟弟。'),
            ('他多大了？','刚上初中。'),('你们今晚去看电影吗？','他想去，我可没空。'),
            ('你要去哪儿？','得上夜班了。'),('是楼下那家书店？','书店旁边的便利店。'),
            ('几点交班？','八点。'),('从哪儿下去近？','东边那道楼梯。'),
            ('路灯修好了吗？','昨天换了灯泡。'),('那边的伞是你的吗？','这把是借的。'),
            ('快下雨了吧？','你看西边的云。'),('衣服要拿进去吗？','等会儿我自己收。'),
            ('你听见脚步声了吗？','是我弟弟。'),('要我把门留着吗？','不用，门会自己关。')):
            packet=ask('童薇',q,a)
            self.assertNotIn('此前查过',str(packet))
            self.assertNotIn('两短一长',str(packet))
        self.assertEqual(len(game.documents),25)
        self.assertIn('last_check',game.local_stage()['events']['漏水声'])
        # Check what actually left the app before the fixture replied.
        full_reads=[]
        records=FastKernel.records
        def count_read(kernel):
            rows=records(kernel)
            full_reads.append(len(rows))
            return rows
        with patch.object(FastKernel,'records',count_read):
            back=turn('回到放映室，再问岑舟，蓝绳的暗号呢？',
                      '放映室里，岑舟已经洗净了手。「蓝绳的暗号呢？」「两短一长。你来敲吧。」',
                      speaker='岑舟')
        # Count actual log materializations, not device-dependent wall time.
        self.assertTrue(full_reads)
        self.assertLessEqual(len(full_reads),7,full_reads)
        self.assertIn('两短一长',str(back.get('读者见过')))
        self.assertNotIn('上文',back)
        self.assertEqual(back['此处见闻']['此前查过'],{'岑舟':'漏水声'})
        for word in ('琥珀色','紫铜哨子','上夜班','我弟弟','最后一排'):
            self.assertNotIn(word,str(back))
        follow=ask('岑舟','还有多久开场？','再等五分钟。')
        self.assertNotIn('此前查过',str(follow))
        turn('看看水管','漏水声停了。管子上多了一小截新接头。',{'close':['漏水声']})
        turn('在门口停一停','门外亮起一盏黄灯。')
        game.restart()
        other=ask('岑舟','能从侧门进吗？','那边锁了。')
        self.assertNotIn('已结束',str(other))
        self.assertNotIn('两短一长',str(other))
        late=ask('岑舟','上回的漏水声呢？','换过接头，没再漏了。')
        self.assertEqual(late['此处见闻']['此前查过'],{'岑舟':'漏水声'})
        self.assertIn('漏水声',late['此处见闻']['已结束'])
        self.assertTrue(game.local_stage()['events']['漏水声']['closed'])
        self.assertNotIn('岑舟',game.prefix[-1]['civilization']['cash'])
        self.assertNotIn('放映室',game.prefix[-1]['world']['places'])
        self.assertEqual(len(game.prefix),len(game.before)+31)
        self.assertEqual(game.cold_starts,3)
        self.assertEqual(game.q('usage')['calls'],31)
        game.history(game.wid)
        archive=game.checkpoint()
        self.assertIn(['visit','天台'],[x.get('local_step') for x in game.read['actions']])
        self.assertNotIn(['inspect','漏水声'],[x.get('local_step') for x in game.read['actions']])
        if self.asset_dir:
            (self.asset_dir/'qa-v2-reunion.json').write_text(archive,encoding='utf-8')
        sizes=[s[0] for s in game.tallies]
        print('NATIVE REUNION '+json.dumps(dict(
            entry='mobile.dispatch',full_reads_at_return=full_reads,same_save_turns=len(game.documents),fixture_calls=len(sizes),
            paid_requests=0,answers=game.questions,cold_reopens=game.cold_starts,
            backup_roundtrips=2,shared_answer=[2,5,26],away_turns=19,closed_recall=31,
            input_chars=sizes,total_chars=sum(sizes),input_utf8_bytes=sum(t[1] for t in game.tallies),
            mean_chars=round(sum(sizes)/len(sizes),1),max_chars=max(sizes)),sort_keys=True),flush=True)


if __name__=='__main__':
    if sys.argv[1:2]==['--assets']:
        Reunion.asset_dir=Path(sys.argv[2])
        if not Reunion.asset_dir.is_dir():
            raise ValueError('missing QA directory')
        del sys.argv[1:3]
    unittest.main(verbosity=2)
