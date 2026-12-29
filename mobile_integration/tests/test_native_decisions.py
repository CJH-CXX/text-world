"""Decision visibility at the mobile JSON boundary. All providers are offline."""
import unittest
import test_native_longplay as play


class Decisions(unittest.TestCase):
    def setUp(self):
        self.game=play.Longplay('test_campus')
        self.addCleanup(self.game.doCleanups)
        self.game.setUp()

    def shown(self):
        r=self.game.read
        return [x.get('local_step',x['label']) for x in r['actions'][:r['suggested_count']]]

    def start(self):
        self.game.turn('去附近的放映室，再问岑舟，几点开门？',
                       '到放映室门前，岑舟合上书。「几点开门？」「六点半，还有一刻钟。」',
                       {'places':['放映室'],'people':['岑舟']},'岑舟')

    def test_quiet_answer_does_not_recommend_unrelated_work(self):
        self.start()
        self.assertEqual(self.shown(),[])
        self.assertTrue(any(x['action']['kind']=='civ_work' for x in self.game.read['actions']))
        self.assertTrue(self.game.read['scene_focus'])
        self.game.turn('问岑舟，后排能坐吗？','「后排能坐吗？」岑舟点头。「后排空着，随你坐。」',speaker='岑舟')
        self.assertEqual(self.shown(),[])
        self.game.turn('在窗边把书读完','我读完最后一页，合上书。')
        self.assertEqual(self.shown(),[])
        self.assertEqual(len(self.game.messages),3)

    def test_visible_fork_keeps_its_ids_without_repeating_inspection(self):
        self.start()
        self.game.turn('循声望去','银幕闪烁两下，通往放映台的门开了，楼梯那头是天台。',
                       {'open':['银幕闪烁'],'places':['放映台','天台']})
        self.assertEqual(self.shown(),[['inspect','银幕闪烁'],['visit','放映台'],['visit','天台']])
        before=self.game.read
        again=self.game.q('read',id=self.game.wid)
        self.assertEqual(again['actions'],before['actions'])
        self.game.turn('','银幕闪烁得更厉害了。',{'advance':['银幕闪烁']},option=['inspect','银幕闪烁'])
        self.assertEqual(self.shown(),[])
        self.assertTrue(any(x.get('local_step')==['inspect','银幕闪烁'] for x in self.game.read['actions']))
        self.game.turn('等灯光稳定','岑舟插紧接头，银幕闪烁终于停了。',{'close':['银幕闪烁']})
        self.assertEqual(self.shown(),[])
        self.assertFalse(any(x.get('local_step')==['inspect','银幕闪烁'] for x in self.game.read['actions']))


if __name__=='__main__':
    unittest.main(verbosity=2)
