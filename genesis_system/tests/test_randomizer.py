import unittest,copy,json,sys
from pathlib import Path
HERE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(HERE/'lite_engine'),str(HERE)]
from lite import LiteWorld
from genesis_system import *
from genesis_system.randomizer import CHARACTER_FIELDS,CONFIG_FIELDS
from genesis_system.adapter import PROFILE

class RandomizeTests(unittest.TestCase):
    def test_all_catalogue_subgenres_editable_and_validated(self):
        count=0
        for family,desc in catalogue()['families'].items():
            for sub in desc['subgenres']:
                given={'family':family,'subgenre':sub}
                r=randomize(given,seed=count,overwrite=False)
                self.assertEqual(given,{'family':family,'subgenre':sub})
                self.assertEqual(r['config']['family'],family)
                self.assertEqual(r['config']['subgenre'],sub)
                self.assertTrue(set(CHARACTER_FIELDS)<=set(r['config']['character']))
                self.assertGreaterEqual(len(r['config']['tags']),2)
                self.assertGreaterEqual(len(r['source']),80)
                m=propose(r['source'],r['config']);report=validate(m)
                self.assertTrue(report['ok'],(family,sub,report['errors']))
                self.assertEqual(m['textworld']['tags'],r['config']['tags'])
                self.assertEqual(m['textworld']['character_fields']['name']['origin'],'system_assumption')
                self.assertEqual(m['textworld']['character_fields']['abilities']['origin'],'system_assumption')
                count+=1
        from genesis_system.genre_templates import VARIANTS
        self.assertEqual(count,53+len(VARIANTS))
    def test_only_clicked_field_and_retains_manual(self):
        x={'family':'东方仙侠','subgenre':'凡人修仙','system':False,
           'tags':['成长','慢热','无感情线'],'character':{'name':'林岫','age':16,'gender':'男','identity':'宗门杂役','appearance':'清秀'}}
        y=copy.deepcopy(x)
        r=randomize(x,['name'],source='我写的原文',seed=19,overwrite=True)
        self.assertEqual(x,y);self.assertEqual(r['changed'],['name'])
        cfg=r['config'];self.assertNotEqual(cfg['character']['name'],'林岫')
        del cfg['character']['name'];cfg.pop('randomized_values')
        expected=copy.deepcopy(x);del expected['character']['name']
        self.assertEqual(cfg,expected);self.assertEqual(r['source'],'我写的原文')
        full=randomize(x,seed=2,overwrite=False,source='原文')
        self.assertEqual(full['config']['character']['name'],'林岫')
        self.assertEqual(full['config']['character']['age'],16)
        self.assertEqual(full['config']['system'],False)
        self.assertEqual(full['config']['tags'],x['tags'])
        self.assertEqual(full['source'],'原文')
    def test_edit_random_provenance_and_multiple_tags_saved(self):
        q=randomize({'family':'科幻','subgenre':'科技发展','system':False},seed=82)
        cfg=q['config'];old=list(cfg['tags']);self.assertGreaterEqual(len(old),2)
        cfg['character']['name']='叶舟';cfg['tags']=['冒险','成长','经营','慢热']
        m=propose(q['source'],cfg);w=LiteWorld(':memory:',offline=True)
        try:
            self.assertEqual(m['textworld']['character_fields']['name']['origin'],'user')
            self.assertEqual(m['textworld']['character_fields']['abilities']['origin'],'system_assumption')
            self.assertEqual([i['text'] for i in m['constraints']['creative_tendencies']],cfg['tags'])
            self.assertTrue(all(i['status']=='preference' for i in m['constraints']['creative_tendencies']))
            self.assertEqual(m['textworld']['provenance']['tags'],'user')
            initialize(w,m,confirmed=True)
            self.assertEqual(metadata(w)['textworld']['tags'],cfg['tags'])
            self.assertNotIn('冒险',json.dumps(w.view('b')['profile'],ensure_ascii=False))
            w.step();w.kernel.verify()
        finally:w.close()
    def test_role_and_age_constraints(self):
        for family,sub in [('都市日常','校园恋爱'),('东方仙侠','宗门收徒'),('科幻','人工智能')]:
            q={'family':family,'subgenre':sub,'character':{'age':10,'gender':'女','name':'若溪'}}
            r=randomize(q,['identity','abilities','background'],seed=8,overwrite=True)
            self.assertEqual(r['config']['character']['age'],10)
            self.assertEqual(r['config']['character']['identity'],'当地孩童')
            self.assertEqual(r['config']['character']['name'],'若溪')
            self.assertIn('学习',r['config']['character']['background'])
        q={'family':'现代言情','subgenre':'青春校园','character':{'identity':'高中生','gender':'男'}}
        for seed in range(20):
            r=randomize(q,['age'],seed=seed,overwrite=True)
            self.assertTrue(15<=r['config']['character']['age']<=18)
    def test_entry_dependencies_and_deterministic_seed(self):
        cfg={'family':'科幻','subgenre':'科技发展'}
        seen=set()
        for seed in range(40):
            a=randomize(cfg,['entry'],source='2049年初冬，雨港水泵需要停机检查。',seed=seed,overwrite=True)
            self.assertEqual(a,randomize(cfg,['entry'],source='2049年初冬，雨港水泵需要停机检查。',seed=seed,overwrite=True))
            selection=a['config'];entry=selection['entry'];seen.add(entry)
            if entry=='穿书':self.assertIn('book_memory',a['changed']);self.assertTrue(selection['book_memory'])
            if entry=='重生':self.assertIn('rebirth_at',a['changed']);self.assertIn('2049年',selection['rebirth_at'])
            m=propose(a['source'],selection);self.assertTrue(validate(m)['ok'])
        self.assertEqual(seen,set(catalogue()['entry']))
        q=copy.deepcopy(cfg);q['entry']='穿书'
        r=randomize(q,seed=3);self.assertIn('book_memory',r['config'])
        q['book_memory']='已经手写的原著记忆'
        r=randomize(q,seed=3,overwrite=False);self.assertEqual(r['config']['book_memory'],'已经手写的原著记忆')
    def test_reroll_family_compatible_subgenre_and_ability_nonexecuting(self):
        cfg={'family':'科幻','subgenre':'赛博朋克','character':{'name':'阿青','abilities':'瞬移天下'}}
        r=randomize(cfg,['family'],seed=23,overwrite=True)
        self.assertIn(r['config']['subgenre'],catalogue()['families'][r['config']['family']]['subgenres'])
        m=propose('世界',cfg);self.assertEqual(m['scenario']['actors']['a']['creation_details']['abilities']['value'],'瞬移天下')
        w=LiteWorld(':memory:',offline=True)
        try:
            initialize(w,m,confirmed=True)
            with self.assertRaises(ValueError):w.player_turn('a',{'kind':'teleport'},1)
        finally:w.close()
    def test_opening_facts_scope_runtime(self):
        m=propose('世界',{'family':'都市日常','entry':'穿书','book_memory':'仅自己记得旧书中的钟声'})
        m['historical_archive']=[{'id':'h1','time':-50,'text':'其他人的密码与隐藏目标','known_to':['b'],'origin':'user','status':'confirmed'},
              {'id':'h2','time':-30,'text':'我听说附近要修路','known_to':['a'],'origin':'user','status':'confirmed'}]
        w=LiteWorld(':memory:',offline=True)
        try:
            initialize(w,m,confirmed=True)
            root=w.kernel.records()[0]
            view=initial_facts_from_runtime(root,'a',[
                 {'kind':'schedule','actor':'b','time':0,'text':'其他人独享消息'},
                 {'kind':'schedule','actor':'a','time':1,'text':'不应预告的未来'},
                 {'kind':'schedule','actor':'a','time':0,'text':'仅自己记得旧书中的钟声'}])
            out=json.dumps(view,ensure_ascii=False)
            self.assertIn('仅自己记得旧书中的钟声',out)
            self.assertIn('附近要修路',out)
            self.assertNotIn('其他人的密码与隐藏目标',out)
            self.assertNotIn('其他人独享消息',out)
            self.assertNotIn('不应预告的未来',out)
            with self.assertRaises(ValueError):initial_facts_from_runtime(root,'b')
            self.assertEqual(len(w.kernel.records()),2)
        finally:w.close()
if __name__=='__main__':unittest.main()
