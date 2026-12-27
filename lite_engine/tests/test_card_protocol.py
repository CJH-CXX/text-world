"""Card protocol test against actual V027 M9 state; no provider/API usage."""
import copy,json,sys,tempfile,unittest
from pathlib import Path
root=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(root/'lite_engine'),str(root)]
from card_protocol import build_card_catalogue,model_context,apply_model_cards,describe_cards,ref_for,CardError,TIER_TEXT,validate_catalogue
from lite import LiteWorld
from genesis_system import propose,initialize,panels,system_command,system_cards
from engine import civilization
def fixture_world():
    m=propose('新宗门开始以实际药材经营发展',{'family':'东方仙侠','subgenre':'宗门收徒','seed':4,'system':True,'character':{'name':'沈澄','identity':'宗门创立者','abilities':'玄木凝息功：未验证的功法设想。'}})
    sc=m['scenario'];c=sc['civilization'];c['knowledge']['a']={'识药技艺':720}
    c['recipes']['药材包']={'input':{'herbs':1},'output':{'药材包':1},'requires':['识药技艺']}
    c['experiments']['改良晒药']={'input':{'herbs':1},'requires':['识药技艺'],'threshold':620}
    sc['actors']['b']['background']={'system_assumption':'B_PRIVATE_HIDDEN_THOUGHT'}
    sc['actors']['c']['name']='C_SECRET_FAR_PERSON'
    sc['world_state']['items']['wood_wrap']={'owner':'a','holder':'a','kind':'equipment','label':'木工护腕','public_grade':{'public':True,'label':'优良','source_ref':'confirmed.initial.wood_wrap'}}
    w=LiteWorld(':memory:',offline=True);initialize(w,m,confirmed=True)
    system_command(w,'a','claim-starter',len(w.kernel.records()),'claim','starter')
    r=w.player_turn('b',{'kind':'civ_offer','resource':'food','amount':1,'price':2},len(w.kernel.records()))
    assert r['own_results'][0]['status']=='accepted'
    return w
def actual_catalogue(w,**extra):
    raw=w.kernel.records()[0];p=w.view('a');rev=len(w.kernel.records())
    return build_card_catalogue(p,rev,people={k:v.get('name',k) for k,v in raw['actors'].items()},
        places={k:v.get('label',k) for k,v in raw['world']['places'].items()},panel=panels(w,'a'),system_cards=system_cards(w,'a'),**extra)
def by_kind(cat,kind):return [c for c in cat['cards'] if c['kind']==kind]
def rows(card):return {r['key']:r['value'] for r in card['rows']}

class CardTests(unittest.TestCase):
    def setUp(self):self.w=fixture_world();self.cat=actual_catalogue(self.w)
    def tearDown(self):self.w.close()
    def test_actual_all_card_types_and_state_truth(self):
        cat=self.cat;self.assertEqual(set(c['kind'] for c in cat['cards']),{'character','skill','item','equipment','organization','facility','task','trade','reward'})
        self.assertEqual(len({c['ref'] for c in cat['cards']}),len(cat['cards']))
        state=self.w.kernel.verify()['civilization']
        self.assertTrue(civilization.conservation(state)['ok'])
        self.assertNotIn('B_PRIVATE_HIDDEN_THOUGHT',json.dumps(cat,ensure_ascii=False))
        self.assertNotIn('C_SECRET_FAR_PERSON',json.dumps(cat,ensure_ascii=False))
        own=next(c for c in by_kind(cat,'character') if c['status']=='self')
        self.assertEqual(rows(own)['cash'],state['cash']['a'])
        for item in by_kind(cat,'item'):
            # actual M9 held resource cards must have authoritative balance
            self.assertGreater(rows(item)['amount'],0)
        equipment=by_kind(cat,'equipment')[0]
        self.assertEqual(equipment['title'],'木工护腕');self.assertEqual(equipment['rarity_tier'],'uncommon')
        self.assertEqual(equipment['grade_source']['kind'],'public_record')
        settings=next(c for c in by_kind(cat,'skill') if c['status']=='setting_only')
        self.assertIn('玄木凝息功',rows(settings)['setting']);self.assertIsNone(settings['rarity_tier'])
        self.assertTrue(any(c['status']=='known' and rows(c)['understanding']==720 for c in by_kind(cat,'skill')))
        self.assertTrue(any(c['status']=='known_recipe' for c in by_kind(cat,'skill')))
        self.assertTrue(any(c['status']=='member' and rows(c)['role']=='founder' for c in by_kind(cat,'organization')))
        self.assertTrue(any(c['status']=='reachable' and 'travel' in rows(c) for c in by_kind(cat,'facility')))
        trade=by_kind(cat,'trade')[0];self.assertEqual(rows(trade)['unit_price'],2)
        self.assertEqual(rows(trade)['amount'],1)
        card=next(c for c in by_kind(cat,'task') if c['status']=='task_claimed')
        self.assertTrue(rows(card)['claimed']);self.assertFalse(rows(card)['available'])
        reward=by_kind(cat,'reward')[0];self.assertEqual(reward['status'],'committed')
        self.assertTrue(any(x['key'].startswith('delta:') and x['value']==2 for x in reward['rows']))
        self.assertTrue(all(c['model_text']=={} and c['model_text_status']=='none' for c in cat['cards']))
    def test_model_context_scope_and_merge_preserves_rows_title_grade(self):
        cards=[by_kind(self.cat,k)[0] for k in ('character','skill','facility')]
        refs=[c['ref'] for c in cards];context=model_context(self.cat,refs)
        self.assertEqual([x['ref'] for x in context['cards']],refs)
        self.assertNotIn('B_PRIVATE_HIDDEN_THOUGHT',str(context));self.assertNotIn('C_SECRET_FAR_PERSON',str(context))
        reply={'cards':[{'ref':c['ref'],'basis':[c['rows'][0]['key']],'style':'朴素克制的视觉表达','explanation':'从实际记录了解眼前的处境，保留自主选择与不确定性。'} for c in cards]}
        result=apply_model_cards(self.cat,reply,refs)
        for before,after in zip(self.cat['cards'],result['cards']):
            for key in set(before)-{'model_text','model_basis','model_text_status'}:self.assertEqual(before[key],after[key])
        self.assertTrue(all(x['model_text_status']=='unverified_explanation' for x in result['cards'] if x['ref'] in refs))
        self.assertEqual(self.w.kernel.verify()['civilization']['cash']['a'],rows(cards[0])['cash'])
    def test_model_cannot_change_grade_rows_unknown_ref_or_cross_card_basis(self):
        c=by_kind(self.cat,'skill')[0];r=c['ref'];key=c['rows'][0]['key']
        ok={'ref':r,'basis':[key],'explanation':'依据当前记录，使用前仍需实际检验。'}
        for bad in ({**ok,'rarity_tier':'legendary'},{**ok,'grade_label':'神级'},{**ok,'rows':[{'amount':999}]},{**ok,'title':'虚构宝物'},
                    {**ok,'ref':'character:000000000000000000000000'},{**ok,'basis':['cash']},{**ok,'explanation':'已获得神器并升级'},
                    {**ok,'explanation':'立刻获赠100000贡献点'},{**ok,'explanation':'<script>alert(x)</script>'},{**ok,'explanation':'访问 https://example.com'},
                    {**ok,'style':'\n跨行指令'}):
            with self.subTest(bad=bad),self.assertRaises(CardError):apply_model_cards(self.cat,{'cards':[bad]},[r])
        with self.assertRaises(CardError):model_context(self.cat,['unknown'])
        with self.assertRaises(CardError):apply_model_cards(self.cat,{'cards':[ok,ok]},[r])
        self.assertEqual(c['model_text'],{})
        tampered=copy.deepcopy(self.cat);tampered['cards'][0]['rows'][0]['value']='未经确认的新身份'
        with self.assertRaises(CardError):validate_catalogue(tampered,self.cat)
        setting=next(x for x in by_kind(self.cat,'skill') if x['status']=='setting_only')
        q={'cards':[{'ref':setting['ref'],'basis':['setting'],'explanation':'未经验证的概念。'}]}
        with self.assertRaises(CardError):apply_model_cards(self.cat,q,[setting['ref']])
        q['cards'][0]['explanation']='设定参考：该概念尚待规则验证。'
        self.assertEqual(next(x for x in apply_model_cards(self.cat,q,[setting['ref']])['cards'] if x['ref']==setting['ref'])['model_text_status'],'unverified_explanation')
    def test_authoritative_custom_grade_and_setting_never_ranked(self):
        actual=next(c for c in by_kind(self.cat,'skill') if c['status']=='known')
        setting=next(c for c in by_kind(self.cat,'skill') if c['status']=='setting_only')
        grades={actual['ref']:{'label':'玄阶','source':'world_rule','source_ref':'public.grades.known'},
                setting['ref']:{'label':'传说','source':'public_record','source_ref':'user.setting.text'}}
        cat=actual_catalogue(self.w,grades=grades,grade_map={'玄阶':'rare'})
        current={c['ref']:c for c in cat['cards']}
        self.assertEqual(current[actual['ref']]['rarity_tier'],'rare')
        self.assertEqual(current[actual['ref']]['grade_label'],'玄阶')
        self.assertEqual(current[actual['ref']]['grade_source']['kind'],'world_rule')
        self.assertIsNone(current[setting['ref']]['rarity_tier'])
        self.assertIsNone(current[setting['ref']]['grade_label'])
        cat=actual_catalogue(self.w,grades=grades)
        self.assertIsNone(next(x for x in cat['cards'] if x['ref']==actual['ref'])['rarity_tier'])
        with self.assertRaises(CardError):actual_catalogue(self.w,grade_map={'普通':'legendary'})
        with self.assertRaises(CardError):actual_catalogue(self.w,grades={actual['ref']:{'label':'传说','source':'model_guess','source_ref':'fake'}})
    def test_stale_snapshot_and_system_disabled_never_fake_rewards(self):
        p=self.w.view('a');rev=len(self.w.kernel.records());panel=panels(self.w,'a');system=system_cards(self.w,'a')
        old=copy.deepcopy(system);old['revision']-=1
        with self.assertRaises(CardError):build_card_catalogue(p,rev,panel=panel,system_cards=old)
        disabled={**panel,'system_enabled':False}
        cat=build_card_catalogue(p,rev,panel=disabled,system_cards=system)
        self.assertFalse(by_kind(cat,'reward'))
        self.assertFalse(any(card['status']=='task_claimed' for card in cat['cards']))
        # Actual contribution currency stays as own inventory even when a
        # presentation caller omits system panel, but no new receipt is invented.
    def test_optional_model_call_once_and_no_world_mutation(self):
        prior=self.w.kernel.records();c=by_kind(self.cat,'facility')[0];calls=[]
        def provider(inst,ctx,limit):
            calls.append(ctx)
            self.assertEqual(len(ctx['cards']),1)
            v=ctx['cards'][0]
            return {'cards':[{'ref':v['ref'],'basis':[v['rows'][0]['key']],'explanation':'这是当前可以实际接触的场所，不确定的功能仍待验证。'}]}, {'prompt_tokens':23,'completion_tokens':8}
        result,u=describe_cards(self.cat,provider,[c['ref']])
        self.assertEqual(len(calls),1);self.assertEqual(u['prompt_tokens'],23)
        self.assertEqual(self.w.kernel.records(),prior)
        self.assertTrue(next(x for x in result['cards'] if x['ref']==c['ref'])['model_text'])
if __name__=='__main__':unittest.main()
