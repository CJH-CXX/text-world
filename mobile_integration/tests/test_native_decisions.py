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


    def test_busy_scene_does_not_lose_a_known_departure_to_three_new_incidents(self):
        self.start()
        t=self.game.turn
        t('认认楼梯的位置','沿楼梯一直走就是天台。',{'places':['天台']})
        self.assertEqual(self.shown(),[])
        t('看看怎么回事','灯丝断裂，插座冒烟，帘子起火。岑舟推门跑向天台。',{
            'open':['灯丝断裂','插座冒烟','帘子起火'],'leave':{'岑舟':'天台'}})
        menu=self.shown()
        self.assertIn(['visit','天台'],menu)
        self.assertEqual(len(menu),3)
        self.assertEqual(len({tuple(step) for step in menu}),3)
        all_steps=[x.get('local_step') for x in self.game.read['actions']]
        self.assertTrue(all(['inspect',name] in all_steps for name in ('灯丝断裂','插座冒烟','帘子起火')))
        t('','到了天台，岑舟扶着栏杆大口喘气。',option=['visit','天台'])
        self.assertEqual(self.game.local_stage()['site'],'天台')
        self.assertEqual(self.shown(),[])
        self.assertFalse(any(x.get('local_step',[None])[0]=='inspect' for x in self.game.read['actions']))

    def test_only_witnessed_routes_not_quoted_hearsay_or_an_abandoned_scene(self):
        self.start()
        self.game.turn('问岑舟，胶片从哪里来？','「胶片从哪里来？」岑舟摇摇头。「听说是北巷的密室，我没去过。」',speaker='岑舟')
        self.assertNotIn('密室',str(self.game.read['actions']))
        self.game.turn('看清出口','玻璃开裂，烟雾弥漫。出口有两扇门，一扇通往天台，另一扇通往楼道。',{
            'open':['玻璃开裂','烟雾弥漫'],'places':['天台','楼道']})
        self.assertEqual(len(self.shown()),3)
        self.assertIn('visit',{step[0] for step in self.shown()})
        self.assertIn('inspect',{step[0] for step in self.shown()})
        self.assertIn(['visit','楼道'],[x.get('local_step') for x in self.game.read['actions']])
        self.game.turn('','楼道里听不见屋里的声音。',option=['visit','楼道'])
        self.assertNotIn('玻璃开裂',str(self.game.read['actions']))
        self.assertNotIn('烟雾弥漫',str(self.game.read['actions']))


if __name__=='__main__':
    unittest.main(verbosity=2)
