"""Actual multi-turn M9 + JNI bridge regressions using synthetic worlds only."""
import json,tempfile,unittest,sys,os
from pathlib import Path
BASE=Path(__file__).resolve().parents[2];sys.path.insert(0,os.environ.get('TW_TEST_PACKAGE_ROOT',str(BASE/'mobile_integration/assets')))
from genesis_system import propose,initialize
from auto_advance import advance,practice_preview
from performance import FastWorld,FastKernel
from engine import civilization
from mobile import handle
from world_backup import export_world,import_world
WORLD='f'*32
class GoalAdvance(unittest.TestCase):
    def build(self,family='东方仙侠',subgenre='凡人修仙',materials=4):
        td=tempfile.TemporaryDirectory();self.addCleanup(td.cleanup);root=Path(td.name);path=root/(WORLD+'.sqlite')
        m=propose(subgenre,{'family':family,'subgenre':subgenre,'seed':4,'system':False})
        sc=m['scenario'];c=sc['civilization'];place=sc['world_state']['positions']['a']
        other=next(k for k in sc['world_state']['places'] if k!=place)
        for a in sc['actors']:
            if a!='a':sc['world_state']['positions'][a]=other
        courses=c.get('progression',{}).get('courses',{});topic=next(iter(courses),None)
        if topic:
            course=courses[topic];self.resource=next(iter(course['input']))
            c['knowledge'].setdefault('a',{})[topic]=180
            c['inventories']['a'][self.resource]=materials
        else:
            self.resource=None
            c['jobs']['shop_help']['capacity']=4;c['cash']['b']=100
        w=FastWorld(path,mode='multi',offline=True);self.addCleanup(w.close);initialize(w,m,confirmed=True)
        return root,w,topic
    def test_restart_and_real_mobile_stage_confirmation_two_genres(self):
        for family,sub in [('东方仙侠','凡人修仙'),('科幻','科技发展')]:
            with self.subTest(family=family):
                root,w,topic=self.build(family,sub);before=w.kernel.revision()
                w.step('a',{'kind':'civ_practice','topic':topic},expected_revision=before)
                paid=w.view('a')['civilization'];self.assertEqual(paid['inventory'][self.resource],3)
                rev=w.kernel.revision();w.close()
                common={'root':str(root),'id':WORLD,'revision':rev}
                # Deliberately set online flag plus invalid dummy key. Preview
                # forces offline and cannot make a provider call.
                preview=handle({**common,'op':'practice_goal_preview','topic':topic,'online':True,'key':'not-a-real-key'})
                goal=preview['goal'];self.assertEqual(goal['action'],{'kind':'wait'});self.assertTrue(goal['already_paid_session'])
                self.assertEqual(goal['max_new_sessions'],1);self.assertEqual(goal['max_materials'],{self.resource:1})
                with self.assertRaises(ValueError):handle({**common,'op':'act','practice_goal_token':preview['token']})
                with self.assertRaises(ValueError):handle({**common,'op':'act','practice_goal_token':preview['token'],'confirmed':True,'say':'other'})
                result=handle({**common,'op':'act','practice_goal_token':preview['token'],'confirmed':True})
                self.assertEqual(result['advance']['stop_reason'],'target_reached')
                gp=result['advance']['practice_goal'];self.assertEqual(gp['new_sessions'],1);self.assertEqual(gp['current'],400);self.assertFalse(gp['active'])
                self.assertEqual(result['advance']['practice_completed'],2)
                with self.assertRaises(ValueError):handle({**common,'op':'act','practice_goal_token':preview['token'],'confirmed':True})
                k=FastKernel(root/(WORLD+'.sqlite'));self.addCleanup(k.db.close);s=k.verify();self.assertEqual(s['civilization']['inventories']['a'][self.resource],2)
                self.assertTrue(civilization.conservation(s['civilization'])['ok'])
                self.assertTrue(any(len(s['history'][npc])>=2 for npc in s['actors'] if npc!='a'))
                raw=export_world(root,WORLD)['content'];other=import_world(root,raw)
                kk=FastKernel(root/(other['id']+'.sqlite'));self.addCleanup(kk.db.close)
                self.assertEqual(kk.records(),k.records());self.assertEqual(kk.verify(),s)
    def test_imminent_event_before_first_new_paid_session(self):
        _,w,topic=self.build();w.kernel.schedule(0,'a','来客提出需要我决定的事情。')
        rev=w.kernel.revision();r=advance(w,'a',{'kind':'civ_practice','topic':topic},rev,until_stage=True)
        self.assertEqual(r['stop_reason'],'new_event');self.assertEqual(r['practice_goal']['new_sessions'],0)
        self.assertEqual(w.view('a')['civilization']['inventory'][self.resource],4);self.assertFalse(w.view('a')['civilization']['practice_session'])
        self.assertIn('需要我决定',str(w.view('a')['observations']))
    def test_already_paid_can_finish_without_more_resources(self):
        _,w,topic=self.build(materials=1);w.step('a',{'kind':'civ_practice','topic':topic})
        p=practice_preview(w.view('a'),topic);self.assertEqual(p['max_new_sessions'],0);self.assertFalse(p['can_reach_with_initial_budget'])
        r=advance(w,'a',p['action'],w.kernel.revision(),until_stage=True)
        self.assertEqual(r['practice_goal']['new_sessions'],0);self.assertEqual(r['practice_completed'],1);self.assertEqual(r['stop_reason'],'resource_limit')
        self.assertEqual(w.view('a')['civilization']['knowledge'][topic]['understanding'],290)
        self.assertEqual(w.view('a')['civilization']['inventory'][self.resource],0)
    def test_urban_existing_work_and_no_fictional_stage(self):
        root,w,topic=self.build('都市日常','职场人生');self.assertIsNone(topic)
        rev=w.kernel.revision()
        with self.assertRaises(ValueError):handle({'root':str(root),'id':WORLD,'revision':rev,'op':'practice_goal_preview','topic':'imagined_rank'})
        with self.assertRaises(ValueError):advance(w,'a',{'kind':'wait'},rev,until_stage=True)
        start=w.view('a')['civilization']['cash'];r=advance(w,'a',{'kind':'civ_work','job':'shop_help'},rev,repeat=3)
        self.assertEqual(r['stop_reason'],'target_reached');self.assertEqual(r['completed_actions'],3)
        self.assertEqual(w.view('a')['civilization']['cash'],start+6)
        s=w.kernel.verify();self.assertTrue(civilization.conservation(s['civilization'])['ok']);self.assertNotIn('progression',s['civilization'])
        self.assertTrue(any(len(s['history'][npc])>=2 for npc in s['actors'] if npc!='a'))
if __name__=='__main__':unittest.main()
