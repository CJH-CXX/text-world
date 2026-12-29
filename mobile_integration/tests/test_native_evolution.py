"""Offline through mobile.handle and the real HTTP serializer, never the network."""
from copy import deepcopy
import json
import unittest

from test_native_writer import WorldCase, mobile
from ane_engine.native_continuity import project, visible
import world_backup


class EvolutionTests(WorldCase):
    def local(self, intent, prose, patch=None, voices=None, *, rejected=False):
        def answer(data):
            result = {'prose':prose, 'voices':{a:'wait' for a in data['应行动']},
                      'selection':self.choose(data,'停留或在此地行动')}
            if patch is not None:
                result['patch'] = patch
            result['voices'].update(voices or {})
            return result
        before = self.rows()
        reply = self.act(answer,intent=intent)
        if rejected:
            self.assertEqual(reply['native_intent']['status'],'clarify',reply.get('text'))
            self.assertEqual(before,self.rows())
        else:
            self.assertEqual(reply.get('text'),prose,reply.get('native_intent'))
            self.assertEqual(reply['revision'],len(before)+1)
        return self.messages[-1][1]

    def scene(self, now=None):
        rows = self.rows()
        return project(rows,'a',rows[-1]['world']['positions']['a'],now)

    def begin(self, minutes=180):
        self.local('打量院子','纪禾提着笼子往东渠走。商乔在石缝边蹲下来。',
                   {'people':['纪禾','商乔'],'places':['东渠'],'open':['石缝'],
                    'follow':{'纪禾':['东渠',minutes],'商乔':['石缝',minutes]}})

    def restore(self):
        original = self.rows()
        archive = self.q('backup_export',id=self.wid)['content']
        mobile.WORLD_POOL.close()
        restored = self.q('backup_import',content=archive)
        self.assertNotEqual(self.wid,restored['id'])
        self.wid = restored['id']
        self.assertEqual(self.rows(),original)
        self.assertEqual(self.q('read',id=self.wid)['narrative_mode'],'legacy')
        self.native()

    def test_independent_errands_are_not_visible_elsewhere(self):
        self.begin()
        first = self.scene()
        self.assertEqual(first['people']['纪禾']['site'],'东渠')
        self.assertEqual(visible(first)['正在查看'],{'商乔':'石缝'})
        for _ in range(3):
            self.q('read',id=self.wid)
            self.q('history',id=self.wid)
        self.assertEqual(first,self.scene())
        self.assertEqual(len(self.messages),1)
        self.restore()
        self.assertEqual(first,self.scene())
        onsite = self.local('去东渠','到了东渠，纪禾还在等笼子沉底。')
        self.assertEqual(set(onsite['此处见闻']['相识']),{'纪禾'})
        self.assertNotIn('商乔',str(onsite['此处见闻']))
        away = self.local('在水边等一会儿','水面飘过一根芦苇。')
        self.assertNotIn('相识',away['此处见闻'])
        self.assertNotIn('此前查过',away['此处见闻'])
        self.assertNotIn('去过已回',away['此处见闻'])
        self.assertNotIn('pending',str(away))
        end = self.scene()
        self.assertFalse(end['pending'])
        self.assertEqual(end['events']['石缝']['last_check'],('商乔',first['now']+180))
        self.assertFalse(end['events']['石缝']['closed'])
        self.restore()
        self.assertEqual(end,self.scene())
        returned = self.local('回到外门院落，再问商乔，你查到什么了？',
                              '外门院落的石板还是湿的。商乔擦了擦手。「你查到什么了？」「底下有个空洞。」',
                              voices={'商乔':2})
        self.assertEqual(returned['此处见闻']['去过已回'],{'纪禾':'东渠'})
        self.assertEqual(returned['此处见闻']['此前查过'],{'商乔':'石缝'})
        self.assertEqual(self.scene()['people']['商乔']['said'],'底下有个空洞。')
        self.assertEqual(len(self.messages),4)

    def test_fixed_and_named_m9_speech_keep_only_public_landmarks(self):
        self.local('看看四周','钟楼下，我暗自记下旧邮编。童薇走远前悄悄塞给我欠条。',
                   {'places':['钟楼'],'people':['童薇']})
        for mode in ('say','intent'):
            q='钟楼的门开着吗？'
            def reply(data):
                value={'prose':'「'+q+'」许清望了一眼。「开着。」','voices':{'b':2}}
                if mode=='intent':
                    value['selection']=self.choose(data,'说话',targets=['b'],line=1)
                return value
            args={'say':q,'target':'b'} if mode=='say' else {'intent':'问许清，'+q}
            before=len(self.rows())
            result=self.act(reply,**args)
            self.assertEqual(result['revision'],before+1)
            packet=self.messages[-1][1]
            self.assertEqual(set(packet['在场']),{'b'})
            self.assertIn('钟楼',packet['此处见闻']['本地去处'])
            self.assertNotIn('旧邮编',str(packet))
            self.assertNotIn('欠条',str(packet))

    def test_first_mentions_do_not_carry_private_clauses_into_another_exchange(self):
        self.local('去附近的放映室，问岑舟，这里能借卡吗？',
                   '走到放映室，我悄悄收起抵押单。趁岑舟背过身，我把遗嘱塞进内袋。「这里能借卡吗？」「要到门房去。」',
                   {'places':['放映室'],'people':['岑舟']},{'岑舟':2})
        reply=self.local('问岑舟，哪儿办手续？','「哪儿办手续？」岑舟摆手。「去门房问一声。」',voices={'岑舟':2})
        self.assertNotIn('抵押单',str(reply))
        self.assertNotIn('遗嘱',str(reply))
        self.assertIn('要到门房去。',reply['此处见闻']['相识']['岑舟'])
        self.local('看看楼梯在哪里','楼梯直通天台，我把未寄出的分手信压在袖子里。门铃失灵，我暗自想起旧约。',
                   {'places':['天台'],'open':['门铃失灵']})
        local=self.local('问岑舟，你听见了吗？','「你听见了吗？」岑舟摇头。「没有。」',voices={'岑舟':2})
        self.assertIn('门铃失灵',local['此处见闻']['未完'])
        self.assertNotIn('旧约',str(local))
        self.restore()
        new=self.local('走到天台，再问童薇，门还开着吗？','天台上，童薇踮起脚打开了小窗。「门还开着吗？」「快关了。」',
                       {'people':['童薇']},{'童薇':2})
        self.assertIn('放映室',new['此处见闻']['本地去处'])
        self.assertNotIn('分手信',str(new))
        self.assertNotIn('抵押单',str(new))
        self.assertIn('分手信',str(self.q('history',id=self.wid)['lines']))

    def test_contact_acknowledges_an_errand_only_after_a_real_exchange(self):
        self.begin(1)
        self.local('等在院里','云缝里透出一点光。')
        self.restore()
        # A rejected reply, a read, or an unrelated bystander does not consume
        # an encounter. A later explicit question may recall it after closure.
        failed=self.local('问商乔，有什么发现？','商乔看了我一眼。「换个问题。」',rejected=True)
        self.assertEqual(failed['此处见闻']['此前查过'],{'商乔':'石缝'})
        self.q('read',id=self.wid)
        first=self.local('问商乔，有什么发现？','「有什么发现？」商乔掸掸灰。「里面是空的。」',voices={'商乔':2})
        self.assertEqual(first['此处见闻']['此前查过'],{'商乔':'石缝'})
        next_one=self.local('问商乔，天快黑了吗？','「天快黑了吗？」商乔抬头。「早呢。」',voices={'商乔':2})
        self.assertNotIn('此前查过',next_one['此处见闻'])
        self.assertEqual(next_one['此处见闻']['去过已回'],{'纪禾':'东渠'})
        first=self.local('问纪禾，你回来了？','「你回来了？」纪禾点头。「刚到。」',voices={'纪禾':2})
        self.assertEqual(first['此处见闻']['去过已回'],{'纪禾':'东渠'})
        self.local('探身去看','石缝已经被泥沙堵严了。',{'close':['石缝']})
        self.assertIn('已结束',visible(self.scene()))
        self.local('等风停','树梢不再摇动。')
        self.restore()
        unrelated=self.local('问纪禾，刚刚谁来过？','「刚刚谁来过？」纪禾侧耳听着。「没听见有人。」',voices={'纪禾':2})
        view=unrelated['此处见闻']
        for key in ('此前查过','去过已回','已结束'):
            self.assertNotIn(key,view)
        again=self.local('问纪禾，东渠那边怎么样？','「东渠那边怎么样？」纪禾摇头。「没见动静。」',voices={'纪禾':2})
        self.assertEqual(again['此处见闻']['去过已回'],{'纪禾':'东渠'})
        past=self.local('问商乔，石缝是什么时候堵上的？','「石缝是什么时候堵上的？」商乔摆手。「我没瞧见。」',voices={'商乔':2})
        self.assertIn('石缝',past['此处见闻']['已结束'])
        self.assertEqual(past['此处见闻']['此前查过'],{'商乔':'石缝'})
        self.assertTrue(self.scene()['events']['石缝']['closed'])

    def test_stale_goal_cannot_complete_after_a_change_or_departure(self):
        self.begin(420)
        self.local('查看石缝','商乔起身去了东渠，石缝里已经不再渗水。',
                   {'close':['石缝'],'leave':{'商乔':'东渠'}})
        state = self.scene()
        self.assertNotIn('商乔',state['pending'])
        after = self.scene(state['now']+500)
        self.assertNotIn('last_check',after['events']['石缝'])
        self.assertNotIn('activity',after['people']['商乔'])
        self.assertEqual(after['people']['商乔']['site'],'东渠')
        self.assertNotEqual(state,after)
        self.assertEqual(state,self.scene())

    def test_time_boundary_no_wallclock_leak_and_no_repeat(self):
        self.begin(300)
        start = self.scene()['now']
        early = self.scene(start+299)
        self.assertEqual(len(early['pending']),2)
        arrived = self.scene(start+300)
        self.assertEqual(arrived['people']['纪禾']['site'],'')
        self.assertEqual(arrived['events']['石缝']['last_check'],('商乔',start+300))
        later = self.scene(start+9000)
        self.assertEqual(later['events'],arrived['events'])
        self.assertEqual(later['people'],arrived['people'])
        self.assertEqual(self.scene()['now'],start)

    def test_absent_person_cannot_act_again_but_can_be_mentioned(self):
        self.begin(1000)
        self.local('看看院子','纪禾拍了拍门。', rejected=True)
        self.local('听动静','商乔说：「纪禾说过，一会儿回来。」', voices={'商乔':1})
        self.local('听动静','纪禾开口。「我在这儿。」',voices={'纪禾':1}, rejected=True)
        self.local('等一会儿','商乔在石缝边换了个姿势。',{'follow':{'商乔':['石缝',30]}},rejected=True)

    def test_silence_does_not_become_a_second_answer(self):
        self.local('看看路边','纪禾摇头。「这条路不通。」',{'people':['纪禾']},{'纪禾':1})
        self.local('问纪禾，还有别的路吗？','「还有别的路吗？」纪禾低头系紧鞋带，始终没作声。')
        person = self.scene()['people']['纪禾']
        self.assertEqual(person['heard'],'还有别的路吗？')
        self.assertNotIn('said',person)

    def test_reject_invalid_goals_and_old_schema_smuggling(self):
        for plan in (['东渠',False],['东渠',0],['东渠',-1],['东渠',1441],
                     ['东渠',2.5],['东渠',60,{'cash':4}],['外门院落',30],
                     ['库房',60],['',60],{'site':'东渠'},None):
            with self.subTest(plan=plan):
                self.local('探听近况','纪禾朝东渠走。外门院落的库房还开着。',
                           {'people':['纪禾'],'places':['东渠'],'follow':{'纪禾':plan}},rejected=True)
        self.begin()
        stable = self.rows()
        for change in ('oldschema','teleport','future'):
            rows = deepcopy(stable)
            record = rows[-1]['native_scene']['continuity']
            if change=='oldschema':
                record['schema']='tw.local-scene/1'
            elif change=='teleport':
                record['patch']['follow']['纪禾'][0]='海上'
            else:
                record['patch']['follow']['纪禾'][1]={'reward':100}
            files=set(self.root.glob('*.sqlite'))
            with self.assertRaises(world_backup.BackupError):
                self.q('backup_import',content=json.dumps(world_backup._seal(rows,'ultra'),ensure_ascii=False))
            self.assertEqual(set(self.root.glob('*.sqlite')),files)
            self.assertEqual(stable,self.rows())

    def test_walk_to_unmapped_nearby_place_and_ask_at_first_contact(self):
        prose='巷口的修车铺刚拉起卷帘门。修车师傅放下扳手。「今天能补胎吗？」「能，得排到下午。」'
        packet=self.local('我去附近的修车铺，再问修车师傅，今天能补胎吗？',prose,
                          {'places':['修车铺'],'people':['修车师傅']},{'修车师傅':2})
        steps=[['discover','修车铺'],['meet','修车师傅','今天能补胎吗？']]
        self.assertEqual(packet['依次进行'],steps)
        self.assertNotIn('在场',packet)
        self.assertEqual(self.rows()[-1]['native_scene']['continuity']['actions'],steps)
        self.assertEqual(self.scene()['site'],'修车铺')
        self.assertEqual(self.scene()['people']['修车师傅']['heard'],'今天能补胎吗？')
        self.restore()
        next_packet=self.local('向修车师傅问：能先看看吗？',
                               '「能先看看吗？」修车师傅摇头。「手上这辆还没完呢。」',voices={'修车师傅':2})
        self.assertIn('能，得排到下午。',next_packet['此处见闻']['相识']['修车师傅'])
        self.assertEqual(len(self.messages),2)

    def test_discovery_cannot_be_assumed_from_request(self):
        for patch in ({},{'places':['门房']},{'places':['门房'],'people':['保安']},
                      {'places':['别处'],'people':['值班员']}):
            self.local('去附近的门房，再问值班员，几点关门？',
                       '门房的值班员抬起头。保安指指别处。「几点关门？」',patch,rejected=True)
        self.local('问值班员，几点关门？','「几点关门？」「十点。」',{'people':['值班员']},{'值班员':2},rejected=True)
        self.local('问值班员，几点关门？','值班员挥了挥手。「我保证买下这里。」',
                   {'people':['值班员']},rejected=True)
        before=self.rows()
        count=len(self.messages)
        r=self.q('act',id=self.wid,revision=len(before),intent='去附近的门房，再支付一百元',
                 online=True,key='OFFLINE_FIXTURE')
        self.assertEqual(r['native_intent']['provider_calls'],0)
        self.assertEqual(before,self.rows())
        self.assertEqual(len(self.messages),count)

    def test_unseen_registered_person_is_not_cloned_by_name(self):
        before=self.rows()
        r=self.q('act',id=self.wid,revision=len(before),intent='问周掌柜，开门吗？',
                 online=True,key='OFFLINE_FIXTURE')
        self.assertEqual(r['native_intent']['provider_calls'],0)
        self.assertEqual(before,self.rows())
        self.assertEqual(len(self.messages),0)

    def test_scoped_writer_cannot_supply_legacy_private_action_map(self):
        before=self.rows()
        def hostile(data):
            return {'prose':'门口有人路过。','status':'proposal',
                    'selection':self.choose(data,'停留或在此地行动'),
                    'actors':{who:{'action':{'kind':'wait'}} for who in ('b','c')}}
        out=self.act(hostile,intent='往外看')
        self.assertEqual(out['native_intent']['diagnostic']['codes'],['invalid_actor_map'])
        self.assertEqual(before,self.rows())

    def test_addressed_question_excludes_unrelated_private_dialogue(self):
        self.local('问纪禾，天黑前能回来吗？','纪禾点头。「天黑前能回来吗？」「来得及。」',
                   {'people':['纪禾']},{'纪禾':2})
        self.local('问商乔，这是给谁的？','商乔把手缩了回去。「这是给谁的？」「留给我妹妹的。」',
                   {'people':['商乔']},{'商乔':2})
        p=self.local('问纪禾，你拿什么去？','「你拿什么去？」纪禾给我看手里的篮子。「就这个。」',
                     voices={'纪禾':2})
        local=p['此处见闻']['相识']
        self.assertIn('来得及。',local['纪禾'])
        self.assertNotIn('留给我妹妹的。',str(p))
        self.assertNotIn('这是给谁的？',str(p))
        self.assertNotIn('在场',p)

    def test_preexisting_local_v1_is_read_without_history_rewrites(self):
        self.local('看看路边','纪禾朝东渠走。',{'people':['纪禾'],'places':['东渠'],'leave':{'纪禾':'东渠'}})
        old=self.rows()
        old[-1]['native_scene']['continuity']['schema']='tw.local-scene/1'
        backup=world_backup._seal(old,'ultra')
        self.wid=self.q('backup_import',content=json.dumps(backup,ensure_ascii=False))['id']
        self.assertEqual(self.rows(),old)
        self.native()
        self.local('去东渠，再问纪禾，水还深吗？','东渠边，纪禾蹲了下来。「水还深吗？」「没过了脚背。」',
                   voices={'纪禾':2})
        self.assertEqual(self.rows()[:-1],old)


if __name__ == '__main__':
    unittest.main(verbosity=2)
