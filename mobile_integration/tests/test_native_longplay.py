"""Network-free multi-genre smoke at the same JSON entry used by Android JNI.

Only the completion at lite.open_model is a fixture. The request, simulation,
timers, receipts, mobile history, import and SQLite files use production code.
Synthetic prose tests bindings and continuity, not a model's literary quality.
"""
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from test_native_writer import WorldCase, mobile
from ane_engine.native_continuity import project


WORLDS = {
    'cultivation':('东方仙侠','凡人修仙','旧磨房','北堤','纪禾','商乔','木轴异响','木轮','水声'),
    'campus':('都市日常','校园恋爱','放映室','天台','小陶','叶桥','放映机异响','片轮','风声'),
    'orbital':('科幻','科技发展','检修间','气闸廊','陆青','简仪','轴承异响','转轮','风机声'),
}


def call(directory, op, **kw):
    raw=json.dumps(dict(root=str(directory),op=op,**kw),ensure_ascii=False)
    return json.loads(mobile.dispatch(raw))


def snapshot(directory, wid):
    response=call(directory,'read',id=wid)
    if not response['ok']:
        raise RuntimeError(response['message'])
    data=response['data']
    view={k:data[k] for k in ('revision','text','narrative_mode')}
    view['choices']=[x['local_step'] for x in data['actions'] if x.get('local_step')]
    return hashlib.sha256(json.dumps(view,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


class Longplay(WorldCase):
    asset_dir=None

    def setUp(self):
        self.tallies=[]
        self.questions=0
        self.documents=[]
        self.inputs=[]
        self.cold_starts=0
        self.action_kinds=set()
        # A changed adapter cannot silently turn this test into a live request.
        block=patch('socket.socket.connect',side_effect=AssertionError('network disabled'))
        block.start()
        self.addCleanup(block.stop)
        super().setUp()

    def create(self):
        key=self._testMethodName.removeprefix('test_')
        self.key=key
        if key=='legacy':
            archive=gzip.decompress(Path(__file__).with_name('backup_v024_fixture.json.gz').read_bytes())
            parsed=json.loads(archive)
            self.assertEqual(parsed['sha256'],'d2e696192392f06fe9e2ecd955993af061d001453039bed1a8651d829024097f')
            self.wid=self.q('backup_import',content=archive.decode())['id']
            self.assertEqual(self.rows(),[x['event'] for x in parsed['events']])
            self.assertEqual(self.q('backup_export',id=self.wid)['content'].encode(),archive)
        else:
            family,subgenre=WORLDS[key][:2]
            p=self.q('preview',source='在陌生的街角停下来，附近传来一声轻响。',config={
                'family':family,'subgenre':subgenre,'seed':11,'system':key=='cultivation',
                'character':{'name':'陆原'}})
            self.wid=self.q('create',token=p['token'],mode='ultra')['id']
        self.native()
        self.read=self.q('read',id=self.wid)
        self.before=self.rows()
        self.prefix=self.before
        self.origin=self.wid

    def q(self, op, **kw):
        result=call(self.root,op,**kw)
        self.assertTrue(result['ok'],(self.key,len(self.documents)+1,op,result.get('message')))
        return result['data']

    def _wire(self, req, timeout):
        system,user=(entry['content'] for entry in json.loads(req.data)['messages'])
        text=system+user
        self.assertFalse(any(k in text for k in ('OFFLINE_FIXTURE','current_player_state','established_index',
                                                   'native_subjective_memory','evidence_aliases','memory_delta')))
        self.tallies.append((len(text),len(text.encode()),len(system),len(user)))
        return super()._wire(req,timeout)

    def restart(self):
        before=snapshot(self.root,self.wid)
        mobile.WORLD_POOL.close()
        # Another Python process, no in-memory kernel, globals, reader or menu cache.
        result=subprocess.check_output([sys.executable,'-B',__file__,'--reopen',str(self.root),self.wid],
                                       text=True,timeout=90)
        self.assertEqual(result.strip(),before)
        self.cold_starts+=1
        self.read=self.q('read',id=self.wid)
        self.assertEqual(self.read['text'],self.documents[-1])
        self.assertEqual(self.rows(),self.prefix)

    def history(self, wid):
        end=len(self.prefix)
        out=[]
        while end>len(self.before):
            page=self.q('history',id=wid,end=end)
            self.assertLess(page['before'],end)
            out=page['lines']+out
            end=page['before']
        self.assertEqual(out[-len(self.documents):],self.documents)

    def checkpoint(self):
        original=self.wid
        content=self.q('backup_export',id=original)['content']
        self.wid=self.q('backup_import',content=content)['id']
        self.assertNotEqual(self.wid,original)
        self.assertEqual(self.rows(),self.prefix)
        self.assertEqual(self.q('read',id=self.wid)['narrative_mode'],'legacy')
        self.assertEqual(self.q('backup_export',id=self.wid)['content'],content)
        self.history(self.wid)
        self.native()
        again=self.q('read',id=self.wid)
        self.assertEqual(again['text'],self.documents[-1])
        self.assertEqual(again['actions'],self.read['actions'])
        self.wid=original
        self.assertEqual(self.rows(),self.prefix)
        return content

    def turn(self, words, prose, patch_data=None, speaker=None, option=None, target=None):
        n=len(self.documents)+1
        args={'intent':words}
        if option:
            matching=[x for x in self.read['actions'] if x.get('local_step')==option]
            self.assertEqual(len(matching),1,(n,option))
            args={'scene_choice_id':matching[0]['id']}
            words=matching[0]['label']
        if target:
            args={'say':words,'target':target}
        def answer(data):
            result={'prose':prose,'voices':{k:'wait' for k in data['应行动']}}
            if speaker:result['voices'][speaker]=2
            if patch_data:result['patch']=patch_data
            if 'intent' in args:
                result['selection']=self.choose(data,'停留或在此地行动')
            else:
                self.assertNotIn('玩家动作',data)
            return result
        previous=self.read['revision']
        self.read=self.act(answer,display_words=words,**args)
        self.assertEqual(self.read['revision'],previous+1,(n,self.read.get('native_intent')))
        self.assertEqual(self.read['text'],prose,n)
        self.assertEqual(len(self.messages),n)
        self.assertEqual(self.wid,self.origin)
        rows=self.rows()
        self.assertEqual(rows[:-1],self.prefix)
        self.prefix=rows
        event=rows[-1]
        self.assertEqual(event['kind'],'batch')
        self.assertEqual(event['native_scene']['prose'],prose)
        self.assertTrue(all(r['status']=='accepted' for r in event['results']))
        self.action_kinds.update(r['action']['kind'] for r in event['results'] if r['actor']!='a')
        self.assertEqual(next(r['action']['kind'] for r in event['results'] if r['actor']=='a'),
                         'say' if target else 'wait')
        if speaker:
            self.questions+=1
            question,response=prose.split('「')[1:]
            question=question.split('」')[0]
            response=response.split('」')[0]
            self.assertIn(question,words)
            self.assertTrue(response and response!=question)
            if target:
                k={r['actor']:r['action'] for r in event['results']}
                self.assertEqual(k['a']['text'],question)
                self.assertEqual(k[speaker],{'kind':'say','targets':['a'],'text':response})
            else:
                rec=event['native_scene']['continuity']
                self.assertEqual(rec['actions'][-1][1:],[speaker,question])
                self.assertEqual(rec['patch']['lines'][speaker],2)
        if len(rows)>2:
            self.assertGreaterEqual(event['time'],rows[-2].get('time',0))
        self.documents.append(prose)
        self.inputs.append(len(words))
        if n in (7,18):
            self.restart()
        if n==12:
            self.checkpoint()
        return self.messages[-1][1]

    def run_story(self):
        family,_,shop,lookout,a,b,event,wheel,noise=WORLDS.get(self.key,WORLDS['cultivation'])
        t=self.turn
        if self.read['people']:
            neighbor=self.read['people'][0]
            t('刚才那声响，你也听到了吗？',f'「刚才那声响，你也听到了吗？」{neighbor["name"]}偏了偏头。「听见了，好像从拐角那边传来的。」',
              speaker=neighbor['id'],target=neighbor['id'])
        else:
            t('听听四周','杂音落下去，又响了一回。')
        t(f'去附近的{shop}，再问{a}，刚才什么响？',
          f'{shop}门刚打开，{a}就探出头来。「刚才什么响？」「你听，又来了。」{event}一阵紧似一阵。',
          {'places':[shop],'people':[a],'open':[event]},a)
        t('',f'{a}蹲下来查看{event}，让我先别靠近。墙上有一幅通往{lookout}的图。',
          {'advance':[event],'places':[lookout],'follow':{a:[event,150]}},option=['inspect',event])
        packet=t('',f'走到{lookout}，{noise}顿时大了起来。{b}按住一扇小窗，窗框晃动得厉害。',
                 {'people':[b],'open':['窗框晃动']},option=['visit',lookout])
        self.assertNotIn(a,packet.get('此处见闻',{}).get('相识',{}))
        t(f'问{b}，窗户一直这样吗？',
          f'「窗户一直这样吗？」{b}扶着窗框。「昨晚才开始的。我去{shop}看一眼就回来。」{b}往{shop}去了。',
          {'follow':{b:[shop,1]}},b)
        t('',f'窗框晃动时，下面垫着的纸片也在抖。{noise}盖住了脚步声。',
          {'advance':['窗框晃动']},option=['inspect','窗框晃动'])
        packet=t(f'问{b}，你看到了什么？',
                 f'{b}在门边喘了口气。「你看到了什么？」「{wheel}上有道印子，刚磨出来的。」',speaker=b)
        self.assertEqual(packet['此处见闻']['去过已回'][b],shop)
        self.assertNotIn('此前查过',packet['此处见闻'])
        packet=t('',f'推开{shop}的门，{a}摊开掌心，指腹沾了一层灰。',option=['visit',shop])
        self.assertEqual(packet['此处见闻']['此前查过'][a],event)
        packet=t(f'查看{event}，再问{a}，哪儿在磨？',
                 f'{event}隔一会儿才响一次。「哪儿在磨？」{a}比了个手势。「最里面那一圈。」',
                 {'advance':[event]},a)
        self.assertNotIn('窗户一直这样吗？',str(packet))
        t(f'问{a}，要不要我扶着？',f'「要不要我扶着？」{a}摇头。「别碰，等它停稳了再说。」',speaker=a)
        t('隔着门槛观察',f'{wheel}慢慢停稳，{event}也停了。{a}拿手背蹭了蹭额头。',{'close':[event]})
        t(f'问{a}，上回是谁修的？',f'{a}垂眼看了看手上的灰。「上回是谁修的？」「听说是南桥那边来的人，我不认识。」',speaker=a)
        self.assertNotIn('南桥',self.local_stage()['places'])
        self.assertTrue(self.local_stage()['events'][event]['closed'])
        t('',f'从{shop}折回{lookout}，窗边的纸片已落到地上。',option=['visit',lookout])
        t(f'问{b}，现在还响吗？',f'「现在还响吗？」{b}松开手。「这儿还响。你过来听。」',speaker=b)
        t('',f'窗框晃动传来一声轻响，{b}用手指点了点松开的插销。',
          {'advance':['窗框晃动']},option=['inspect','窗框晃动'])
        t('侧身让开',f'{b}把插销按到底。窗框晃动终于停了。',{'close':['窗框晃动']})
        t('看看他打算往哪儿去',f'{b}招了招手，独自往{shop}走去。',{'leave':{b:shop}})
        bad=call(self.root,'act',id=self.wid,revision=self.read['revision'],intent=f'问{b}，还有事吗？',
                 online=True,key='OFFLINE_FIXTURE')
        self.assertTrue(bad['ok'])
        self.assertEqual(bad['data']['native_intent']['provider_calls'],0)
        self.assertEqual(self.rows(),self.prefix)
        t('顺着原路走一小段',f'{noise}从身后传来。拐角处多了一盏没点亮的灯。')
        t('',f'回到{shop}，{a}和{b}站在两边，脚下各有一道细痕。地面划痕一直拖到门口。',
          {'open':['地面划痕']},option=['visit',shop])
        t(f'问{a}，你一开始听见了几声？',
          f'「你一开始听见了几声？」{a}伸出两根手指。「两声，后面那声要轻得多。」',speaker=a)
        t(f'问{b}，你上次说的印子在哪？',
          f'「你上次说的印子在哪？」{b}把手移到{wheel}外沿。「这里，跟地上那道痕一样宽。」',speaker=b)
        t('',f'地面划痕沿着一道弧线弯过去。{a}把灯往低处移了移。',
          {'advance':['地面划痕']},option=['inspect','地面划痕'])
        t('听听另一头的动静',f'{b}先往{lookout}去了。{a}留在灯下，仔细查看地面划痕。',
          {'leave':{b:lookout},'follow':{a:['地面划痕',1440]}})
        t(f'问{a}，先看哪一头？',f'「先看哪一头？」{a}指了指门槛。「从这头看，痕迹到门口就断了。」',speaker=a)
        final=self.local_stage()
        self.assertEqual(len(self.documents),24)
        self.assertEqual(final['people'][a]['site'],shop)
        self.assertEqual(final['people'][b]['site'],lookout)
        self.assertIn(a,final['pending'])
        self.assertTrue(final['events']['窗框晃动']['closed'])
        self.assertNotIn(a,self.prefix[-1]['world']['positions'])
        self.assertNotIn(shop,self.prefix[-1]['world']['places'])
        self.assertNotIn(b,self.prefix[-1]['civilization']['cash'])
        self.assertEqual(len(self.prefix),len(self.before)+24)
        self.history(self.wid)
        archive=self.checkpoint()
        self.assertEqual(self.wid,self.origin)
        self.assertEqual(len(self.tallies),24)
        self.assertEqual(len(self.messages),24)
        self.assertEqual(self.q('usage')['calls'],24)
        self.assertGreaterEqual(self.questions,9)
        self.assertTrue(self.action_kinds-{'say','wait'})
        self.assertEqual(self.cold_starts,2)
        if self.key=='legacy':
            self.assertEqual(self.prefix[-1]['civilization']['inventories']['a']['tw_merit'],2)
        if self.asset_dir and self.key in ('cultivation','campus'):
            self.assertEqual(self.read['panel']['system_enabled'],self.key=='cultivation')
            (self.asset_dir/('qa-v2-'+self.key+'.json')).write_text(archive,encoding='utf-8')
        sizes=[n for n,_,_,_ in self.tallies]
        print('NATIVE LONGPLAY '+json.dumps(dict(world=self.key,entry='mobile.dispatch',
            same_save_turns=24,valid_results=len(self.documents),fixture_calls=len(self.messages),
            paid_requests=0,exact_answers=self.questions,revision=[len(self.before),len(self.prefix)],
            input_chars=sizes,player_and_option_chars=self.inputs,mean_chars=round(sum(sizes)/len(sizes),1),max_chars=max(sizes),
            input_utf8_bytes=sum(t[1] for t in self.tallies),m9_npc_actions=sorted(self.action_kinds),
            cold_reopens=self.cold_starts,backup_roundtrips=2,absent_question_calls=0),
            ensure_ascii=False,sort_keys=True),flush=True)

    def local_stage(self):
        return project(self.prefix,'a',self.prefix[-1]['world']['positions']['a'])

    def test_cultivation(self):
        self.run_story()

    def test_campus(self):
        self.run_story()

    def test_orbital(self):
        self.run_story()

    def test_legacy(self):
        self.run_story()



class Initiative(unittest.TestCase):
    """Production JSON dispatcher with an offline transport and no forced NPC schedule."""
    def game(self,key='campus'):
        g=Longplay('test_'+key)
        self.addCleanup(g.doCleanups)
        g.setUp()
        return g

    def observe(self,g,words,prose,voices=None,patch=None):
        def answer(data):
            actors={a:'wait' for a in data['应行动']}
            actors.update(voices or {})
            result={'prose':prose,'voices':actors,'selection':g.choose(data,'停留或在此地行动')}
            if patch:result['patch']=patch
            return result
        g.read=g.act(answer,intent=words,display_words=words)
        self.assertEqual(g.read['revision'],len(g.prefix)+1,g.read.get('native_intent',{}).get('diagnostic'))
        self.assertEqual(g.read['text'],prose)
        self.assertEqual(g.wid,g.origin)
        rows=g.rows()
        self.assertEqual(rows[:-1],g.prefix)
        event=rows[-1]
        self.assertEqual(event['native_scene']['prose'],prose)
        self.assertTrue(all(r['status']=='accepted' for r in event['results']))
        actions={r['actor']:r['action'] for r in event['results']}
        self.assertEqual(actions['a'],{'kind':'wait'})
        for field in ('cash','inventories'):
            self.assertEqual(event['civilization'][field]['a'],rows[-2]['civilization'][field]['a'])
        g.documents.append(prose)
        g.prefix=rows
        self.assertEqual(len(g.messages),len(g.documents))
        return actions

    def test_resident_can_choose_sleep_and_wake_while_player_reads(self):
        g=self.game()
        actions=self.observe(g,'在窗边继续读书','我翻过一页。许宁把外套卷成枕头，靠着长椅睡着了。',{'b':'rest'})
        self.assertEqual(actions['b'],{'kind':'rest'})
        self.assertIn('rest',g.messages[-1][1]['在场']['b']['可选'])
        self.assertTrue(g.prefix[-1]['cognition']['b']['sleeping'])
        g.restart()
        g.checkpoint()
        actions=self.observe(g,'把书合上','书页轻轻一响。许宁醒了，揉着眼睛坐了起来。',{'b':'wake'})
        self.assertEqual(actions['b'],{'kind':'wake'})
        self.assertNotIn('rest',g.messages[-1][1]['在场']['b']['可选'])
        self.assertFalse(g.prefix[-1]['cognition']['b']['sleeping'])
        g.checkpoint()
        self.assertEqual(g.q('usage')['calls'],2)

if __name__=='__main__':
    if sys.argv[1:2]==['--reopen']:
        with patch('socket.socket.connect',side_effect=AssertionError('network disabled')):
            print(snapshot(sys.argv[2],sys.argv[3]))
            mobile.WORLD_POOL.close()
    else:
        if sys.argv[1:2]==['--assets']:
            # CI only. Generate genuine archives in a disposable instrumentation
            # directory outside the production source tree and application APK.
            Longplay.asset_dir=Path(sys.argv[2])
            if not Longplay.asset_dir.is_dir():
                raise ValueError('missing QA directory')
            del sys.argv[1:3]
        unittest.main(verbosity=2)
