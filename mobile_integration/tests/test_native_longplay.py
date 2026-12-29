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


    def test_campus_ordinary_initiative(self):
        self.ordinary('campus','许宁')

    def test_v024_ordinary_initiative(self):
        self.ordinary('legacy','许清')

    def ordinary(self,key,name):
        g=self.game(key)
        # The player never asks for a response, selects a recipient or
        # requests a time jump. The model fixture only writes what it sees.
        moments=[
          ('翻开手里的书','书翻到折角那页。门外响起两声轻叩。'),
          ('把书页展平','%抬起头。「听见了吗？」门又响了一声。'),
          ('循声望去','门虚掩着。风从缝里钻进来，吹起了桌上的纸。'),
          ('用手压住纸','%已经走近了，伸手按住门边。「这扇门总是关不严。」'),
          ('抬眼看看门框','日光落在门框上。门闩松动，底下露出一小截白木。',{'open':['门闩松动']}),
          ('起身让开一点','%蹲了下来。门闩松动的地方露出一道裂口。',{'advance':['门闩松动']}),
          ('弯腰看那条缝','「别用手摸。」%指了指木刺。「这儿扎人。」'),
          ('往旁边退了一步','%拿鞋尖挡住了门。屋里一下安静了。'),
          ('回到桌旁','桌上一张纸翻了过去。%望着门外，像在听什么。'),
          ('把纸翻回来','%先开了口。「外头好像有人过来。」'),
          ('抬头望向门外','一位老人走到门边，挽起袖口，接过了扶门的活。'),
          ('收好桌上的散页','老人推了推门，门闩松动的缘由终于看清了。木销快掉了。',{'advance':['门闩松动']}),
          ('在桌旁坐下','木销被老人敲回槽里。门闩松动的问题解决了。',{'close':['门闩松动']}),
          ('低头接着读书','%走过来，屈指轻敲桌面。「你刚才读到哪儿了？」'),
          ('指了指折起的页角','%俯身看了眼。「原来是这段。」'),
          ('把书转过去一点','%看了几行，把手往后一背。「这句我记得。」'),
          ('在旁边等了一会儿','%没有接着念。树影从书页上晃了过去。'),
          ('抚平折起的页角','「慢点儿。」%抬起手。「边上还有字。」'),
          ('凑近看页边','纸边有一行很淡的墨迹，只剩下一个春字。'),
          ('将书朝亮处移了移','%用掌心挡住反光。「这里还写着一个归字。」'),
          ('把两页纸对齐','页边的墨迹错开了半寸。窗外传来叫卖声。'),
          ('抬头听了一阵','%走到窗前。「卖花的来了。」'),
          ('望向窗外的街道','树下有人推车经过。几枝白花从车沿上探了出来。'),
          ('把书合在桌上','%回身看了眼门闩，忽然笑了。「这回可算安静了。」'),
        ]
        spontaneous=[];spoken=[];times=[];roundtrips=0
        for n,(words,body,*change) in enumerate(moments,1):
            prose=body.replace('%',name)
            count=prose.count('「')
            voices={'b':1 if count==1 else [1,2]} if count else {}
            actions=self.observe(g,words,prose,voices,change[0] if change else None)
            packet=g.messages[-1][1]
            event=g.prefix[-1]
            self.assertNotIn('interactive_speech',event)
            self.assertGreater(event['time'],g.prefix[-2].get('time',0))
            self.assertLessEqual(event['time']-g.prefix[-2].get('time',0),120)
            times.append(event['time'])
            if count:
                spoken.append(n)
                self.assertEqual(actions['b']['kind'],'say')
                self.assertEqual(actions['b']['targets'],['a'])
                self.assertEqual(actions['b']['text'],'\n'.join(x.split('」')[0] for x in prose.split('「')[1:]))
                if 'b' not in packet['应行动']:
                    spontaneous.append(n)
                    self.assertIn('b',packet['停留时可主动开口或休息'])
                    self.assertEqual(event['native_initiative'],'b')
            if n not in spontaneous:
                self.assertNotIn('native_initiative',event)
            if n in (7,14,24):
                g.restart()
                archive=g.checkpoint()
                roundtrips+=1
        self.assertTrue(spontaneous)
        self.assertEqual(g.q('usage')['calls'],len(moments))
        stage=project(g.prefix,'a',g.prefix[-1]['world']['positions']['a'])
        self.assertTrue(stage['events']['门闩松动']['closed'])
        g.history(g.wid)
        sizes=[t[0] for t in g.tallies]
        if g.asset_dir and key=='campus':
            (g.asset_dir/'qa-v2-initiative.json').write_text(archive,encoding='utf-8')
        print('NATIVE INITIATIVE '+json.dumps(dict(entry='mobile.dispatch',world=key,
              same_save_turns=len(moments),spoken=spoken,optional_actor_turns=spontaneous,
              times=times,fixture_calls=len(g.messages),paid_requests=0,initial_revision=len(g.before),
              revision=len(g.prefix),cold_reopens=g.cold_starts,backup_roundtrips=roundtrips,
              input_chars=sizes,mean_chars=round(sum(sizes)/len(sizes),1),max_chars=max(sizes),
              input_utf8_bytes=sum(t[1] for t in g.tallies))),flush=True)


    def test_short_wait_can_include_a_resident_without_skipping_the_next_world_event(self):
        g=self.game()
        one=self.observe(g,'等五分钟','五分钟过去，许宁拿起手边的纸。「这张是你掉的吗？」',{'b':1})
        first=g.prefix[-1]
        self.assertEqual(first['time'],5)
        self.assertEqual(first['native_pause'],5)
        self.assertEqual(first['native_initiative'],'b')
        self.assertEqual(one['b'],{'kind':'say','targets':['a'],'text':'这张是你掉的吗？'})
        self.assertEqual(g.messages[-1][1]['经过分钟'],5)
        self.assertEqual(len(g.messages[-1][1]['玩家动作']),1)
        two=self.observe(g,'再等10分钟','又过了十分钟，桌角的纸被风吹得沙沙响。')
        self.assertEqual(g.prefix[-1]['time'],15)
        self.assertEqual(set(two),{'a'})
        self.assertNotIn('native_initiative',g.prefix[-1])
        g.restart()
        g.checkpoint()
        self.observe(g,'等90分钟','日头挪到了墙的另一边。')
        self.assertEqual(g.prefix[-1]['time'],105)
        self.observe(g,'原地等三十分钟','我还没等满半小时，街角就传来了脚步声。')
        # The untouched offstage resident was due at minute 120.
        self.assertEqual(g.prefix[-1]['time'],120)
        self.assertEqual(g.messages[-1][1]['经过分钟'],15)
        self.assertIn('c',[x['actor'] for x in g.prefix[-1]['results']])
        self.assertNotIn('native_pause',g.prefix[-1])
        archive=g.checkpoint()
        if g.asset_dir:
            (g.asset_dir/'qa-v2-pause.json').write_text(archive,encoding='utf-8')


    def test_short_wait_is_not_a_clock_or_actor_override(self):
        from intent import native_pause_minutes
        for request in ('等他五分钟后再出发','告诉许宁等五分钟','等五分钟，转身离开','等一天','修习十分钟','等121分钟'):
            self.assertIsNone(native_pause_minutes(request))
        g=self.game()
        original=g.q('backup_export',id=g.wid)['content']
        cases=[
            {'voices':{'b':'go1'}},
            {'voices':{'b':1,'许宁':1}},
            {'voices':{'c':1}},
            {'voices':{'a':1}},
            {'prose':'我当即决定留下。许宁问：「困不困？」'},
            {'prose':'你获得了100元。许宁问：「困不困？」'},
            {'assertions':[{'key':'time','value':120}]},
            {'native_pause':99},
            {'native_initiative':'c'},
        ]
        for bad in cases:
            with self.subTest(bad=bad):
                def answer(data):
                    self.assertEqual(data['停留时可主动开口或休息'],['b'])
                    self.assertNotIn('c',data['在场'])
                    return dict({'selection':g.choose(data,'停留或在此地行动'),
                                 'prose':'许宁轻声问：「困不困？」','voices':{'b':1}},**bad)
                g.replies.append(answer)
                response=call(g.root,'act',id=g.wid,revision=len(g.prefix),online=True,
                              model='deepseek-flash',key='OFFLINE_FIXTURE',intent='等五分钟')
                self.assertFalse(g.replies)
                if response['ok']:
                    self.assertEqual(response['data']['native_intent']['status'],'clarify')
                self.assertEqual(g.rows(),g.prefix)
                self.assertEqual(g.q('backup_export',id=g.wid)['content'],original)
        self.assertEqual(len(g.messages),len(cases))
        self.assertEqual(g.q('usage')['calls'],len(cases))

    def test_optional_sleep_silence_and_archive_replay_guard(self):
        from copy import deepcopy
        from world_backup import _seal
        g=self.game()
        a=self.observe(g,'等五分钟','风吹动了窗帘。',{'许宁':'wait'})
        self.assertEqual(set(a),{'a'})
        self.assertNotIn('native_initiative',g.prefix[-1])
        b=self.observe(g,'等三分钟','许宁倚着墙，闭上眼睡着了。',{'许宁':'rest'})
        self.assertEqual(b['b'],{'kind':'rest'})
        self.assertEqual(g.prefix[-1]['native_initiative'],'b')
        self.assertTrue(g.prefix[-1]['cognition']['b']['sleeping'])
        content=g.checkpoint()
        for field,value in [('native_pause',None),('native_pause',True),('native_pause',-1),
                            ('native_pause',4),('native_pause',121),('native_initiative',None),
                            ('native_initiative','c'),('native_initiative','a'),('native_scene',None)]:
            with self.subTest(field=field,value=value):
                rows=deepcopy(g.prefix)
                if value is None:
                    del rows[-1][field]
                else:
                    rows[-1][field]=value
                forged=json.dumps(_seal(rows,'ultra'),ensure_ascii=False)
                self.assertFalse(call(g.root,'backup_import',content=forged)['ok'])
        self.assertEqual(g.q('backup_export',id=g.wid)['content'],content)
        self.observe(g,'再等五分钟','窗帘落了下来。')
        self.assertNotIn('停留时可主动开口或休息',g.messages[-1][1])
        self.assertTrue(g.prefix[-1]['cognition']['b']['sleeping'])


    def test_inspecting_an_open_event_allows_a_resident_to_decline(self):
        # Both Android paths inspect the same event without registering
        # either party in a competition or deciding an outcome.
        for typed in (False,True):
            with self.subTest(typed=typed):
                g=self.game()
                self.observe(g,'走到公告栏旁','纸角翘了起来，露出一行字。友谊赛招募，缺一名记分员。',patch={'open':['友谊赛招募']})
                label='友谊赛招募'
                quote='我不参赛，倒是能帮忙记分。'
                prose='许宁扫了一眼友谊赛招募，摇了摇头。「'+quote+'」'
                def answer(data):
                    self.assertEqual(data['依次进行'],[['inspect',label]])
                    self.assertEqual(data['在场'],{'b':{'称呼':'许宁','可选':{'wait':'不插话'}}})
                    reply={'voices':{'许宁':1},'prose':prose,'patch':{'advance':[label]}}
                    if typed:reply['selection']=g.choose(data,'停留或在此地行动')
                    return reply
                row,=[x for x in g.read['actions'] if x.get('local_step')==['inspect',label]]
                args={'intent':'查看'+label} if typed else {'scene_choice_id':row['id']}
                g.read=g.act(answer,**args)
                self.assertEqual(g.read['text'],prose)
                rows=g.rows()
                self.assertEqual(rows[:-1],g.prefix)
                ev=rows[-1]
                self.assertEqual(ev['native_scene']['continuity']['actions'],[['inspect',label]])
                self.assertNotIn('interactive_speech',ev)
                actions={r['actor']:r['action'] for r in ev['results']}
                self.assertEqual(actions['a'],{'kind':'wait'})
                self.assertEqual(actions['b'],{'kind':'say','targets':['a'],'text':quote})
                for key in ('cash','inventories'):
                    self.assertEqual(ev['civilization'][key]['a'],rows[-2]['civilization'][key]['a'])
                g.prefix=rows
                g.documents.append(prose)
                g.checkpoint()
                self.assertEqual(g.q('usage')['calls'],2)


    def test_twenty_turn_open_challenge_and_a_witness(self):
        g=self.game()
        label='友谊赛招募'
        moments=[
            ('看一眼公告栏','一张纸贴在公告栏上。友谊赛招募，还缺一名记分员。'),
            ('查看','许宁看了眼友谊赛招募。「我不参赛，倒是能帮忙记分。」'),
            ('让开半步','旁边有人凑上来读小字。'),
            ('抚平纸角','纸角下面还压着一张场地说明。'),
            ('查看','友谊赛招募的日期改过。许宁指了指那道划痕。「原来写的是上周。」'),
            ('细看日期','新写的日期正好落在周末。'),
            ('低头看表格','表格的最后一栏还是空的。'),
            ('查看','许宁读完友谊赛招募下面的小字。「得先有人来开门。」'),
            ('抬头望向门口','门上的锁还挂着。'),
            ('在旁边等一会儿','一个戴眼镜的人夹着本子跑过来。'),
            ('看看来人手里的本子','封面写着值班登记。'),
            ('查看','友谊赛招募旁边添了值班安排。许宁说：「这下知道找谁了。」'),
            ('把目光移回纸上','有个名字被圈了起来。'),
            ('查看','许宁在友谊赛招募前停住。「等等。」她又看了一遍。「记分要两个人。」'),
            ('往旁边挪了挪','后面的人也看清了那行字。'),
            ('查看','友谊赛招募的空格旁多了一行小字。许宁笑了。「有人愿意搭班了。」'),
            ('望向门边','门开了一条缝，有人从里头探出头。'),
            ('看看墙上的通知','通知上写着队员名单另行公布。'),
            ('查看','许宁把友谊赛招募下方的纸按住。「风又起来了。」'),
            ('查看','值班的人收起了友谊赛招募的单子。许宁回头说：「报名结束了，明天再来看名单吧。」'),
        ]
        remarks=[];early=[]
        for n,(words,prose) in enumerate(moments,1):
            rev=len(g.prefix)
            inspect=words=='查看'
            if inspect:words+=label
            quotes=[q.split('」')[0] for q in prose.split('「')[1:]]
            voices={'b':list(range(1,len(quotes)+1))} if quotes else {}
            change={'open':[label]} if n==1 else {'close' if n==20 else 'advance':[label]} if inspect else None
            actions=self.observe(g,words,prose,voices,change)
            ev=g.prefix[-1]
            self.assertNotIn('interactive_speech',ev)
            if inspect:
                self.assertEqual(ev['native_scene']['continuity']['actions'],[['inspect',label]])
                self.assertEqual(actions['b'],{'kind':'say','targets':['a'],'text':'\n'.join(quotes)})
                self.assertNotIn('c',g.messages[-1][1]['在场'])
                remarks.append(n)
                if ev.get('native_initiative'):
                    self.assertEqual(g.messages[-1][1]['可主动开口'],['b'])
                    self.assertEqual(ev['native_initiative'],'b')
                    early.append(n)
            stale=call(g.root,'act',id=g.wid,revision=rev,intent=words,online=True,key='OFFLINE_FIXTURE')
            self.assertFalse(stale['ok'])
            self.assertIn('世界已变化',stale['message'])
            self.assertEqual(len(g.messages),n)
            if n in (14,20):
                g.restart()
                archive=g.checkpoint()
        self.assertIn(14,early)
        self.assertEqual(g.q('usage')['calls'],20)
        stage=project(g.prefix,'a',ev['world']['positions']['a'])
        self.assertTrue(stage['events'][label]['closed'])
        self.assertFalse(any(x.get('local_step')==['inspect',label] for x in g.read['actions']))
        if g.asset_dir:
            (g.asset_dir/'qa-v2-encounter.json').write_text(archive,encoding='utf-8')
        print('NATIVE ENCOUNTER '+json.dumps(dict(entry='mobile.dispatch',same_save_turns=len(moments),
              remarks=remarks,early=early,fixture_calls=len(g.messages),paid_requests=0,revision=len(g.prefix),
              stale_rejections=len(moments),cold_reopens=g.cold_starts,backup_roundtrips=2,battle_supported=False,
              input_chars=[x[0] for x in g.tallies],input_utf8_bytes=sum(x[1] for x in g.tallies))),flush=True)

    def test_inspection_does_not_enable_hidden_voice_or_arbitrary_actor_actions(self):
        for elsewhere in (False,True):
            g=self.game()
            self.observe(g,'看看周围','门口贴着友谊赛招募，旁边是值班室。',patch={'open':['友谊赛招募'],'places':['值班室']})
            if elsewhere:
                self.observe(g,'去值班室','值班室里面挂着一张补报名单。',patch={'open':['补报名单']})
            label='补报名单' if elsewhere else '友谊赛招募'
            original=g.q('backup_export',id=g.wid)['content']
            for speaker,value in ([('b',1)] if elsewhere else [('c',1),('b','attack'),('b','go1'),('a',1)]):
                def answer(data):
                    if elsewhere:self.assertNotIn('在场',data)
                    return {'selection':g.choose(data,'停留或在此地行动'),'voices':{speaker:value},
                            'prose':label+'还贴在墙上。「别急。」' if value==1 else label+'还贴在墙上。'}
                result=g.act(answer,intent='查看'+label)
                self.assertEqual(result['native_intent']['status'],'clarify')
                self.assertEqual(g.rows(),g.prefix)
                self.assertEqual(g.q('backup_export',id=g.wid)['content'],original)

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
