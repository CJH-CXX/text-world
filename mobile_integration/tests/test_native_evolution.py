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
