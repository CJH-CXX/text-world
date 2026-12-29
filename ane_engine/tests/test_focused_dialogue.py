"""Focused dialogue through real kernel + ANE settlement, synthetic providers only."""
import copy, json, tempfile, unittest, sys, os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[os.environ['TW_TEST_PACKAGE_ROOT']] if 'TW_TEST_PACKAGE_ROOT' in os.environ else [str(ROOT/'lite_engine'),str(ROOT)]
from performance import FastWorld
from genesis_system import propose,initialize
from ane_engine import Studio,Settings
from ane_engine.longform import render_episode
from engine.civilization import conservation

class FocusedDialogueTests(unittest.TestCase):
    def make(self,d,**kwargs):
        w=FastWorld(Path(d)/'world.sqlite',**kwargs);self.addCleanup(w.close)
        m=propose('隔离对白测试',{'family':'都市日常','subgenre':'校园恋爱','seed':15,'character':{'name':'陆原','identity':'青年'}})
        m['scenario']['actors']['c']['background']={'system_assumption':'BACKGROUND_PRIVATE_CANARY'}
        initialize(w,m,confirmed=True)
        return w
    @staticmethod
    def say(w,text):
        return w.step('a',{'kind':'say','targets':['b'],'text':text},expected_revision=len(w.kernel.records()))
    def test_isolated_ultra_recipient_and_independent_background(self):
        with tempfile.TemporaryDirectory() as d:
            calls=[]
            def provider(inst,p,limit):
                calls.append(copy.deepcopy(p))
                if 'b' in p:
                    self.assertEqual(set(p),{'b'})
                    self.assertNotIn('BACKGROUND_PRIVATE_CANARY',json.dumps(p,ensure_ascii=False))
                    self.assertEqual(p['b']['private_view']['pending_speech']['text'],'你这儿缺帮手吗？')
                    return {'actors':{'b':{'action':{'kind':'say','targets':['a'],'text':'缺人，但我得先看看排班。'},'beliefs':[]}}},{}
                self.assertEqual(set(p),{'c'})
                self.assertNotIn('你这儿缺帮手吗？',str(p))
                return {'actors':{'c':{'action':{'kind':'wait'},'beliefs':[]}}},{}
            w=self.make(d,offline=False,model_client=provider,mode='ultra')
            w.kernel.schedule(120,'c','BACKGROUND_PRIVATE_CANARY')
            r=self.say(w,'你这儿缺帮手吗？')
            self.assertEqual(len(calls),2)
            self.assertEqual({x['actor'] for x in r['results']},{'a','b','c'})
            self.assertEqual([x['action']['text'] for x in r['results'] if x['actor']=='b'],['缺人，但我得先看看排班。'])
            self.assertTrue(all(x['status']=='accepted' for x in r['results']))
            self.assertTrue(conservation(w.kernel.verify()['civilization'])['ok'])
            self.assertEqual(w.kernel.revision(),r['through'])
    def test_quiet_background_still_acts_without_extra_paid_request(self):
        with tempfile.TemporaryDirectory() as d:
            calls=[]
            def provider(inst,p,limit):
                calls.append(p);self.assertEqual(set(p),{'b'})
                return {'actors':{'b':{'action':{'kind':'say','targets':['a'],'text':'有活儿。'},'beliefs':[]}}},{}
            w=self.make(d,offline=False,model_client=provider,mode='ultra')
            r=self.say(w,'你这儿缺帮手吗？')
            self.assertEqual(len(calls),1)
            self.assertEqual(r['routes']['c'],'background-rule')
            self.assertEqual({x['actor'] for x in r['results']},{'a','b','c'})
            self.assertTrue(conservation(w.kernel.verify()['civilization'])['ok'])
    def test_failed_background_reply_aborts_complete_turn(self):
        with tempfile.TemporaryDirectory() as d:
            def provider(inst,p,limit):
                if 'b' in p:return {'actors':{'b':{'action':{'kind':'say','targets':['a'],'text':'我还需要一个帮手。'},'beliefs':[]}}},{}
                return {'actors':{}},{}
            w=self.make(d,offline=False,model_client=provider,mode='ultra');w.kernel.schedule(120,'c','BACKGROUND_PRIVATE_CANARY');old=w.kernel.records()
            with self.assertRaises(ValueError):self.say(w,'你这里缺帮手吗？')
            self.assertEqual(w.kernel.records(),old)
    def test_job_answer_counts_and_wages_actual_ledger(self):
        with tempfile.TemporaryDirectory() as d:
            w=self.make(d,offline=True);before=w.kernel.state()['civilization']['cash']
            for remaining in (2,1):
                r=self.say(w,'你这里缺帮手吗？工钱怎么算？')
                answer=next(x['action']['text'] for x in r['results'] if x['actor']=='b' and x['action']['kind']=='say')
                self.assertIn('社区临时帮工',answer);self.assertIn('一次2元',answer)
                self.assertIn('还有'+str(remaining)+'个名额',answer)
                self.assertEqual(w.kernel.state()['civilization']['cash']['a'],before['a']+(2-remaining)*2)
                paid=w.step('a',{'kind':'civ_work','job':'shop_help'},expected_revision=w.kernel.revision())
                self.assertEqual(next(x['status'] for x in paid['results'] if x['actor']=='a'),'accepted')
            self.assertEqual(w.kernel.state()['civilization']['cash']['a'],before['a']+4)
            self.assertTrue(conservation(w.kernel.verify()['civilization'])['ok'])
    def test_reader_focus_retains_original_reply_and_blocks_fabricated_assets(self):
        with tempfile.TemporaryDirectory() as d:
            w=self.make(d,offline=True);studio=Studio(Path(d)/'reader.sqlite');self.addCleanup(studio.close)
            for words in ('你这里缺帮手吗？工钱怎么算？','你叫什么名字？','多谢。'):
                report=self.say(w,words);old=w.kernel.records();seen=[]
                def writer(i,p,l):
                    seen.append(p)
                    self.assertFalse(any(f['kind'] in ('owned_cash','owned_inventory','scene_role','visible_people') for f in p['facts']))
                    self.assertEqual(set(p['name_map']),{'a','b'})
                    self.assertEqual(p['skills'],[]);self.assertEqual(p['examples'],[])
                    self.assertNotIn('editorial_brief',p)
                    fs=[f for f in p['facts'] if f['phase']=='current' and f['kind']=='say']
                    self.assertEqual(len(fs),2)
                    return {'paragraphs':[{'refs':[f['id']],'text':('你问：' if j==0 else '许宁回答：')+'{{Q:'+f['id']+'}}'} for j,f in enumerate(fs)]
                        +[{'refs':[fs[-1]['id']],'text':'许宁账户余额七十七万元。'}]},{}
                rr=render_episode(studio,w.kernel,'world','reader','a',after=report['before'],through=report['through'],provider=writer,settings=Settings(perspective='第二人称',psychology='关闭'))
                self.assertEqual(len(seen),1);self.assertEqual(rr['editorial_scope'],'focused_dialogue')
                self.assertIn('「'+words+'」',rr['text'])
                answer=next(x['action']['text'] for x in report['results'] if x['actor']=='b' and x['action']['kind']=='say')
                self.assertEqual(rr['text'].count('「'+answer+'」'),1)
                self.assertNotIn('七十七万元',rr['text']);self.assertEqual(rr['factual_patch_count'],0)
                self.assertIn('unverified_npc_assets',[x['reason'] for x in rr['rejected_paragraphs']])
                self.assertEqual(w.kernel.records(),old)
if __name__=='__main__':unittest.main()
