"""No network, mock model only for the constrained transport contract; kernel is real M9."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/'lite_engine'))
from engine.acwk import Kernel
from engine.narrative import collect
from ane_engine import Studio,Settings,Quality,ProviderError

class ANETest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)
        self.k=Kernel(self.path/'world.db');self.addCleanup(self.k.db.close)
        self.k.init({'a':{'name':'小林'},'b':{'name':'明雨'},'c':{'name':'方宁'}},{'food:a':3,'food:b':3,'food:c':3},secret={'hidden':'WORLD-HIDDEN'})
        self.st=Studio(self.path/'ane.db');self.addCleanup(self.st.close)
    def step(self,a,t,msg,action):
        self.k.schedule(t,a,msg)
        return self.k.step(lambda p:{'action':action,'beliefs':[]})
    def city(self):
        self.step('a',1,'A-SECRET',{'kind':'say','targets':['b'],'text':'我吃过了，不用给我留。'})
        self.step('c',2,'C-SECRET',{'kind':'wait'})
    def render(self,**kwargs):
        return self.st.render(self.k,'w','player','b',scene={'genre':'都市日常','scene':'初次交谈','relation':'同学'},**kwargs)
    def test_real_kernel_perspective_logging(self):
        self.city();before=self.k.records();r=self.render();self.assertEqual(r['status'],'ok')
        self.assertEqual(r['renderer'],'offline_factual'); self.assertEqual(r['provider_calls'],0)
        self.assertIn('我吃过了，不用给我留。',r['text']);self.assertEqual(self.k.records(),before)
        allowed={f['id'] for f in collect(self.k,'actor','b')['facts']}
        self.assertTrue(all(set(p['refs'])<=allowed for s in r['sections'] for p in s['paragraphs']))
        for secret in ('A-SECRET','C-SECRET','WORLD-HIDDEN'):self.assertNotIn(secret,json.dumps(r,ensure_ascii=False))
        self.assertEqual(self.render(after=r['through'])['status'],'insufficient')
    def test_observer_only_and_lens_isolation(self):
        self.city()
        for p in ('上帝视角','多人物视角'):
            with self.assertRaises(PermissionError):self.render(settings=Settings(perspective=p))
        seen=[]
        def planner(payload):
            seen.append(json.dumps(payload,ensure_ascii=False))
            return {'paragraphs':[[{'ref':r,'variant':0}] for r in payload['options']]}
        out=self.render(observer=True,settings=Settings(perspective='多人物视角'),lenses=['a','c'],provider=planner)
        self.assertEqual(out['provider_calls'],2);self.assertIn('A-SECRET',seen[0]);self.assertIn('C-SECRET',seen[1])
        self.assertNotIn('C-SECRET',seen[0]);self.assertNotIn('A-SECRET',seen[1])
    def test_provider_failure_or_fabrication_never_published(self):
        self.city()
        for fn in (lambda p:{'paragraphs':[{'text':'她突然同意了','refs':list(p['options'])}]}, lambda p:1/0, lambda p:{'paragraphs':[[{'ref':'E999.1','variant':0}]]}):
            with self.assertRaises(ProviderError):self.render(provider=fn)
        self.assertEqual(self.st.db.execute('SELECT count(*) FROM ane_passage').fetchone()[0],0)
    def test_personal_feedback_style_not_private_text(self):
        self.city();r=self.render();key=r['passage_id'];count=lambda:self.st.db.execute("SELECT count(*) FROM ane_example WHERE owner='player'").fetchone()[0]
        self.st.feedback('player',key,'喜欢这段文风');self.assertEqual(count(),0)
        self.st.feedback('player',key,'人机感严重',note='重复');self.assertEqual(count(),0)
        with self.assertRaises(ValueError):self.st.feedback('player',key,'人机感严重',approve_example=True)
        with self.assertRaises(KeyError):self.st.feedback('other',key,'喜欢这段文风')
        self.st.feedback('player',key,'手动改写',revision='个人秘密文本',approve_example=True);self.assertEqual(count(),1)
        row=self.st.db.execute("SELECT scope FROM ane_example WHERE owner='player'").fetchone()
        self.assertNotIn('个人秘密文本',str(self.st.examples('player',{},'different-world')))
        self.assertNotIn('个人秘密文本',str(self.st.examples('other',{},row[0])))
        self.assertTrue(self.st.db.execute("SELECT revised FROM ane_feedback WHERE label='手动改写'").fetchone()[0])
        self.assertIn('anti_mechanical',[n for n,v in self.render()['skills']])
    def test_preferences_survive_reopen(self):
        self.st.set_settings('p',perspective='第二人称',psychology='关闭',pace='快节奏');s2=Studio(self.path/'ane.db')
        try:self.assertEqual(s2.settings('p').pace,'快节奏');self.assertEqual(s2.settings('another').pace,'均衡')
        finally:s2.close()
        with self.assertRaises(ValueError):self.st.set_settings('p',pace='压制NPC自主性')
    def test_retrieval_limited_and_seed_provenance(self):
        rows=self.st.examples('p',{'genre':'都市日常','scene':'初次交谈','relation':'同学','category':'自然人物对话'})
        self.assertTrue(3<=len(rows)<=5); self.assertIn('我吃过了',rows[0]['body'])
        self.assertEqual(self.st.examples('p',{},budget=0),[])
        schema=['genre','scene','relation','emotion','perspective','style','category','body','strengths','weaknesses','source','rights']
        example={x:'测试' for x in schema}|{'quality':5,'source':'我写的','rights':'用户原创'}
        ident=self.st.import_example(example);self.assertNotIn(ident,[r['id'] for r in self.st.examples('x',{'genre':'测试'})])
        self.st.review(ident,True,reviewer='editor');self.assertIn(ident,[r['id'] for r in self.st.examples('x',{'genre':'测试'})])
        with self.assertRaises(ValueError):self.st.import_example(example|{'rights':'来源不明'})
    def test_skill_approval_and_rollback(self):
        name='natural_dialogue';initial_version=self.st.active_skills([name])[0]['version'];initial_logs=self.st.db.execute("SELECT count(*) FROM ane_skill_log WHERE name=?",(name,)).fetchone()[0];v=self.st.propose_skill(name,'先保留登记的原话。',author='编辑',reason='避免改写原话')
        self.assertEqual(self.st.active_skills([name])[0]['version'],initial_version)
        bench={'都市对话':True,'修行中断':False,'收徒拒绝':True}
        self.assertFalse(self.st.activate_skill(name,v,reviewer='校对',verify=lambda x:bench))
        self.assertEqual(self.st.active_skills([name])[0]['version'],initial_version)
        with self.assertRaises(ValueError):self.st.rollback_skill(name,v,reviewer='校对',reason='尚未过测试')
        self.assertTrue(self.st.activate_skill(name,v,reviewer='校对',verify=lambda x:{k:True for k in bench}))
        self.st.rollback_skill(name,1,reviewer='校对',reason='恢复初稿');self.assertEqual(self.st.active_skills([name])[0]['version'],1)
        self.assertEqual(self.st.db.execute("SELECT count(*) FROM ane_skill_log WHERE name=?",(name,)).fetchone()[0],initial_logs+4)
    def test_quality_context_not_banned_words(self):
        paragraphs=[{'text':'综上所述，这充分体现了规律。'}]
        self.assertTrue(Quality.check(paragraphs,scene='初次交谈'));self.assertFalse(Quality.check(paragraphs,scene='学术讨论'))
        self.assertFalse(Quality.check([{'text':'她说：「综上所述，这充分体现了规律。」'}],scene='交谈'))
        self.assertTrue(Quality.check([{'text':'她眼神中闪过复杂的情绪。'}],scene='初次交谈'))
        self.assertTrue(Quality.check([{'text':'从此他将无条件服从。'}],scene='收徒'))
    def test_sect_refusal_not_overridden(self):
        self.step('a',1,'考虑收徒',{'kind':'say','targets':['b'],'text':'我想先回家，不想留下。'})
        out=self.st.render(self.k,'w','p','b',scene={'genre':'东方仙侠','scene':'收徒'})
        self.assertIn('我想先回家，不想留下。',out['text'])
        self.assertNotIn('收徒成功',out['text'])
    def test_research_interruption_not_breakthrough(self):
        self.step('a',1,'研究尚未完成，物资不足',{'kind':'wait'})
        self.step('b',2,'紧急来信',{'kind':'say','targets':['a'],'text':'试验先停，库房没有材料。'})
        out=self.st.render(self.k,'ancient','p','a',scene={'genre':'东方仙侠','scene':'研究中断'})
        self.assertIn('试验先停，库房没有材料。',out['text'])
        self.assertNotIn('突破成功',out['text'])

    def test_default_gate_and_feedback_signals(self):
        n='natural_dialogue';v=self.st.propose_skill(n,'保留已结算对话原文，段落按事件排序。',author='编辑',reason='增强原话证据')
        self.assertTrue(self.st.activate_skill(n,v,reviewer='校对'))
        self.city();result=self.render()
        self.st.feedback('player',result['passage_id'],'剧情推进过慢')
        self.assertEqual(self.render()['settings']['pace'],'快节奏')
        self.assertEqual(self.render(settings=Settings(pace='慢节奏'))['settings']['pace'],'慢节奏')
        self.st.set_settings('player',pace='均衡');self.assertEqual(self.render()['settings']['pace'],'均衡')
        self.st.feedback('player',result['passage_id'],'人物表现不合理',note='不应该读出他的心思')
        self.assertTrue(self.st.preferences('player')['skill_suggestions'])
        self.assertEqual(self.st.feedback_history('other',result['passage_id']),[])
        self.assertEqual(self.st.feedback_history('player',result['passage_id'])[0]['issues'],'["人物表现不合理"]')

    def test_only_own_committed_belief_and_psychology_off(self):
        self.k.schedule(1,'a','校门口有纸条')
        self.k.step(lambda packet:{'action':{'kind':'wait'},'beliefs':[{'claim':'纸条可能来自图书馆','confidence':0.4,'evidence':[packet['observations'][0]['id']]}]})
        read=lambda actor,psych: self.st.render(self.k,'w','p',actor,settings=Settings(psychology=psych))
        self.assertNotIn('来自图书馆',read('b','丰富')['text'])
        self.assertNotIn('来自图书馆',read('a','关闭')['text'])
        r=read('a','丰富');self.assertIn('眼下的判断',r['text'])
        source=r['sections'][0]['source_index'];self.assertTrue(any(x['source']=='result.beliefs' for x in source.values() if 'source' in x))
    def test_private_favorites_not_sent_to_provider(self):
        self.city();r=self.render();self.st.feedback('player',r['passage_id'],'手动改写',revision='MY_UNPUBLISHED_REWRITE',note='MY_UNPUBLISHED_NOTE',approve_example=True)
        def planner(payload):
            self.assertNotIn('MY_UNPUBLISHED',json.dumps(payload));return {'paragraphs':[[{'ref':r,'variant':0}] for r in payload['options']]}
        self.render(provider=planner)
