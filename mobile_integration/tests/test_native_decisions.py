"""Decision visibility at the mobile JSON boundary. All providers are offline."""
from pathlib import Path
import json
import sys
import unittest
import test_native_longplay as play


class Decisions(unittest.TestCase):
    asset_dir=None

    def setUp(self):
        legacy=self._testMethodName=='test_v024_same_save'
        self.game=play.Longplay('test_legacy' if legacy else 'test_campus')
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


    def test_native_reader_same_save(self):
        self.run_reader('放映室','银幕闪烁','放映台','天台')

    def test_v024_same_save(self):
        self.run_reader('戏楼','台板松动','戏台','后院')

    def run_reader(self,hall,event,near,far):
        g=self.game
        shown=[]
        def turn(*args,expected=(),**kwargs):
            data=g.turn(*args,**kwargs)
            menu=self.shown()
            self.assertEqual(menu,list(expected),len(g.documents))
            self.assertTrue(g.read['scene_focus'])
            choices=g.read['actions']
            self.assertEqual(len(choices),len({x['id'] for x in choices}))
            self.assertTrue(all(x['guard'] for x in choices if x.get('local_step')))
            self.assertNotIn('北巷暗门',str(choices))
            shown.append(len(menu))
            return data

        def ask(person,question,response):
            return turn(f'问{person}，{question}',f'「{question}」{person}想了想。「{response}」',speaker=person)

        turn(f'去附近的{hall}，再问岑舟，什么时候开门？',
             f'{hall}门口，岑舟放下手里的书。「什么时候开门？」「再过一刻钟。」',
             {'places':[hall],'people':['岑舟']},'岑舟')
        ask('岑舟','后排空着吗？','靠窗还有两个座。')
        ask('岑舟','能留个座吗？','不行，谁先到就归谁。')
        turn('坐在窗边读完一页书','我在窗边坐下，读到页末，雨点开始敲打窗台。')
        turn('听听门外的动静','门廊积水漫过门槛。左边是侧门，右边有道楼梯。',
             {'open':['门廊积水'],'places':['侧门','楼梯']},
             expected=[['inspect','门廊积水'],['visit','侧门'],['visit','楼梯']])
        stale=g.read['actions'][1]['id']
        turn('','门廊积水还在涨，排水口上压着一块破布。',{'advance':['门廊积水']},
             option=['inspect','门廊积水'])
        bad=play.call(g.root,'act',id=g.wid,revision=g.read['revision'],scene_choice_id=stale,
                      online=True,key='OFFLINE_FIXTURE')
        self.assertFalse(bad['ok'])
        self.assertEqual(g.rows(),g.prefix)
        self.assertEqual(len(g.tallies),6)
        turn('给门口让条路','岑舟提起衣摆，快步往侧门跑去。',{'leave':{'岑舟':'侧门'}},
             expected=[['visit','侧门']])
        absent=g.q('act',id=g.wid,revision=g.read['revision'],intent='问岑舟，找到人了吗？',
                   online=True,key='OFFLINE_FIXTURE')
        self.assertEqual(absent['native_intent']['provider_calls'],0)
        self.assertEqual(g.rows(),g.prefix)
        turn('','到侧门时，程安正蹲着卷袖子。岑舟在一边给她撑伞。',
             {'people':['程安']},option=['visit','侧门'])
        self.assertNotIn('门廊积水',str(g.read['actions']))
        ask('程安','要搭把手吗？','我能行，别站在风口。')
        ask('岑舟','还有别的出口吗？','听人说过北巷暗门，我也没见过。')
        turn('往旁边让开','我侧身退开，程安蹚过水，拎起那块湿透的布。')
        turn('',f'回到{hall}，门槛上的水正在往下退。',option=['visit',hall])
        turn('等一等，看水流往哪儿去','水顺着沟流进了院子。门廊积水退尽，只剩几片湿叶。',{'close':['门廊积水']})
        self.assertFalse(any(x.get('local_step')==['inspect','门廊积水'] for x in g.read['actions']))
        turn('把鞋底的泥蹭掉','我在门边蹭了蹭鞋，地上留下两道浅浅的印子。')
        turn('','我折回侧门，岑舟在抖伞上的雨水。',option=['visit','侧门'])
        ask('岑舟','还来得及吗？','来得及，人刚进去。')
        turn('替他撑住门',f'岑舟收了伞，从我身边挤过，往{hall}走去。',{'leave':{'岑舟':hall}},
             expected=[['visit',hall]])
        turn('',f'我走进{hall}，岑舟把书挪到腿上，空出了旁边的位置。',option=['visit',hall])
        ask('岑舟','坐这儿行吗？','坐吧，别挡着后面。')
        turn('坐下把书合上','书页夹住了一点雨水。我拿袖口蘸了蘸，把书合上。')
        ask('岑舟','先前那场雨有多久？','我来的时候就下着了。')
        turn('听一听外面的动静','外面安静了，只有檐下滴着水。')
        turn('抬头看前面','前排的人忽然都往左边扭过头去。')
        turn('顺着他们的视线看去',f'{event}，前排有人站了起来。左边的小门通往{near}，另一侧的楼梯通向{far}。',
             {'open':[event],'places':[near,far]},expected=[['inspect',event],['visit',near],['visit',far]])
        self.assertEqual(len(g.documents),24)
        self.assertEqual(len(g.prefix),len(g.before)+24)
        self.assertEqual(len(g.tallies),24)
        self.assertEqual(g.cold_starts,2)
        self.assertEqual(shown.count(0),20)
        self.assertEqual(g.local_stage()['site'],hall)
        g.history(g.wid)
        archive=g.checkpoint()
        if self.asset_dir and g.key=='campus':
            (self.asset_dir/'qa-v2-decisions.json').write_text(archive,encoding='utf-8')
        sizes=[s[0] for s in g.tallies]
        print('NATIVE DECISIONS '+json.dumps(dict(
            entry='mobile.dispatch',world=g.key,same_save_turns=len(g.documents),answers=g.questions,
            visible_choices=shown,fixture_calls=len(g.tallies),paid_requests=0,stale_and_absent_calls=0,
            input_chars=sizes,input_utf8_bytes=sum(t[1] for t in g.tallies),player_input_chars=g.inputs,
            mean_chars=round(sum(sizes)/len(sizes),1),max_chars=max(sizes),cold_reopens=g.cold_starts,
            backup_roundtrips=2,initial_revision=len(g.before),final_revision=g.read['revision']),sort_keys=True),flush=True)


    def test_impossible_reward_cannot_seed_a_choice_or_debit_resources(self):
        self.start()
        g=self.game
        state=g.q('backup_export',id=g.wid)['content']
        def forged(data):
            return {'prose':'纪禾跑来，你获得一万灵石。东窗起火。','patch':{'people':['纪禾'],'open':['东窗起火']},
                    'voices':{k:'wait' for k in data['应行动']},'selection':g.choose(data,'停留或在此地行动')}
        g.replies.append(forged)
        result=play.call(g.root,'act',id=g.wid,revision=g.read['revision'],intent='听听窗外的动静',
                         online=True,key='OFFLINE_FIXTURE')
        self.assertFalse(result['ok'])
        self.assertEqual(len(g.tallies),2)
        self.assertEqual(g.rows(),g.prefix)
        self.assertEqual(state,g.q('backup_export',id=g.wid)['content'])
        self.assertEqual(g.read['actions'],g.q('read',id=g.wid)['actions'])


class StageDispatch(unittest.TestCase):
    def test_explicit_paid_stage_covers_multiple_batches_without_double_spend(self):
        # The existing synthetic course already has an active, paid session.
        # Start from that fixture and drive preview, consent, settlement,
        # replay and a rejected duplicate through the JNI JSON boundary.
        import test_native_stage_flow as stage
        case=stage.NativeStageFlow('test_science_paid_session')
        self.addCleanup(case.doCleanups)
        case.setUp()
        def request(op,**kw):
            result=play.call(case.root,op,**kw)
            self.assertTrue(result['ok'],(op,result.get('message')))
            return result['data']
        case.q=request
        wid,topic,case.resource,view=case.setup_world('科幻','科技发展',paid=True)
        before,initial=case.snapshot(wid,case.resource)
        token=case.preview(wid,view,topic)
        args=dict(id=wid,practice_goal_token=token,**case.live())
        with stage.patch.object(stage.mobile,'Meter',return_value=case.provider):
            no=play.call(case.root,'act',revision=view['revision'],**args)
            self.assertFalse(no['ok'])
            self.assertFalse(case.calls)
            self.assertEqual(case.snapshot(wid,case.resource),(before,initial))
            done=request('act',revision=view['revision'],confirmed=True,**args)
            calls=len(case.calls)
            self.assertGreater(calls,1)
            self.assertEqual(done['advance']['model_batches'],calls)
            self.assertEqual(done['advance']['calls'],calls)
            case.assert_span(wid,done,before)
            after=case.snapshot(wid,case.resource)
            paid=done['advance']['practice_goal']['new_sessions']
            self.assertEqual(initial-after[1],paid)
            duplicate=play.call(case.root,'act',revision=done['revision'],confirmed=True,**args)
            self.assertFalse(duplicate['ok'])
            self.assertEqual(len(case.calls),calls)
            self.assertEqual(case.snapshot(wid,case.resource),after)
        print('NATIVE DECISION STAGE '+json.dumps(dict(entry='mobile.dispatch',fixture_batches=calls,
              new_material_charges=paid,inventory_before=initial,inventory_after=after[1],stop=done['advance']['stop_reason'],
              duplicate_batches=0,paid_requests=0),sort_keys=True),flush=True)


if __name__=='__main__':
    if sys.argv[1:2]==['--assets']:
        Decisions.asset_dir=Path(sys.argv[2])
        if not Decisions.asset_dir.is_dir():
            raise ValueError('missing QA directory')
        del sys.argv[1:3]
    unittest.main(verbosity=2)
