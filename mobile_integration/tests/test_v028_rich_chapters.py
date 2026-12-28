"""Three richer, original, entirely synthetic author/actor chapters.
Actual per-actor settlement, actual ANE SSE and review wire, real SQLite.
No online/provider charge or claims of DeepSeek quality. The scripted NPC
speeches are expressly independent fixture choices, not selected by player.
"""
import json,os,re,tempfile,unittest
from pathlib import Path
from contextlib import closing
from unittest.mock import patch
from test_v028_multiverse import (SCENARIOS,Split,chunk,DONE)
from performance import FastWorld,revision
from genesis_system import propose,initialize,system_command
from engine import narrative,civilization
from lite import DeepSeek
from ane_engine import Studio,Settings
from ane_engine.longform import render_episode
from ane_engine.presentation import normalize_response,screen_paragraphs
def speak(actor,text):
    return actor, {'kind':'say','targets':['b' if actor=='a' else 'a'],'text':text}
def action(actor,kind,**args):return actor,{'kind':kind,**args}
DIALOGUES={
'ordinary':[
 speak('a','许清，我想学药田里的这些活。不是想立刻把自己说成会炼药的人，只是总得有一门能靠自己吃饭的手艺。我现在从什么地方学起比较合适？'),
 speak('b','先学辨认药草吧。不能看到叶子差不多就觉得药性也一样。若你没有把握，宁肯先问一句，也别急着把药田里的东西混在一起。学会这些再来谈帮工。'),
 action('b','civ_teach',target='a',topic='herbal_knowledge'),
 speak('a','明白了。我不会拿刚学会的东西出去冒充本事。要是今天有药田协作的活，请按真正会做的标准来安排我。'),
 speak('b','可以先试一次。药田协作就是协作，不是正式收徒。你按规矩做，我按约定付报酬。今天若还有别的事，也不必强留在这里。'),
 action('a','civ_work',job='herb_care'),
 speak('a','多谢。至少今天不是光问了几句话。我打算先把生活需要的东西备齐，再考虑什么时候继续学，不急着一步登天。'),
 action('a','civ_harvest',resource='water',amount=1),
 speak('b','那就慢慢来。以后若你自己发现药草的用法，记得区分亲自验证过的东西和别人说过的话。我能教你的也是有限的，不要把我当成什么都懂的人。'),
 speak('a','好。若有新的问题，我会带着问题来问。今天的帮工有报酬，我也不用欠下一个没说清楚的人情。'),
 action('a','civ_consume',resource='water',amount=1),
],
'sect':[
 speak('a','我有意把宗门真正经营起来，不过眼下不能光靠一个名字。我要先整理库房，把大家知道的账和愿意参与的事情分清楚，再讨论收徒。许清，如果你愿意听，我想先说说我为什么这样安排。'),
 speak('b','这话我愿意听，但我手上还有药田的事，不能因为你是宗主就把这些责任都丢开。若所谓加入宗门就是凡事听你的，我不会答应。你现在既缺人也缺物资，别把尚未发生的招募当成已有的实力。'),
 action('a','civ_deposit',group='opening_sect',resource='herbs',amount=1),
 speak('a','我赞同。库房先存我确实持有的药草，不会因为有人提出愿望就把它写成已经有了的资源。至于你，我希望你保留决定是否加入的权利。若加入以后你还要照料药田，就得提前把这件事说清楚。'),
 speak('b','我更关心的是以后出了问题谁能提出异议。眼下这里只能谈一些实际做得到的事。你不能让我保证以后所有时间都为宗门所用，我也不能替你承诺别的人会来。我们能否先从现有物资和日常协作开始？'),
 action('a','civ_deposit',group='opening_sect',resource='water',amount=1),
 speak('a','就这样办。水和药草先入库，取用要照已有规则。若规则将来不合适，我们到时候靠实际讨论和已有的决定程序修改，而不是今天说了什么，明天就当已经兑现。'),
 speak('b','我还有一个条件。不要把愿意协作的人说成你的亲传弟子，也不要为了凑人数到处宣布谁已经入门。加入组织是一件具体的事，拜师和把自己的修行托付给别人是另外的事。药田里的人也有这样的选择。'),
 speak('a','这个条件合理。我希望宗门能给人提供协作的地方，而不是什么都要由我来决定。我不会把加入等同于交出选择权，也不会向你许诺库房里没有的东西。'),
 action('b','civ_join',group='opening_sect'),
 speak('b','那么，我愿意参加这个组织，先从自己熟悉的药田事务做起。事情归事情，师徒身份暂且不谈。以后如果我的考虑有变化，也请允许我按真实情况提出，不要因为今天的决定就替我决定余下的日子。'),
 speak('a','欢迎你。我把今天的决定看成一个开始，不看成宗门已经壮大。现在首先要把手头的物资和已有的人员照顾好，再看看下一件值得办的事是什么。'),
 speak('b','我有个实际问题，入库的这些东西需要用在什么地方，若我需要水或者其他东西，是不是应该先来找你？眼下我没有动库房的打算，只是想先问清我们之间已有的规矩。'),
 speak('a','现有规则允许创立者取用组织库房，成员不能自行拿走。你有实际需要可以提出来，这个规则也不是不能修改；不过若要修改，就另行发起提案，不把现在这一番谈话当作已经进行了表决。'),
 action('a','civ_socialize',target='b'),
],
'urban':[
 speak('a','许宁，我想跟你说一声对不起。以前我总是想把事情安排得像我以为的那样，可你不是我故事里的人物。我希望先弄清你实际需要什么，不会因为我想补偿就要求你原谅。你如果不愿意聊，我们就到此为止。'),
 speak('b','你今天来道歉，我可以听。但你别替我总结以前的事情，也别说你已经把什么误会解决了。我有自己的工作，也有自己的安排。我并不想让自己的生活变成你每天需要处理的一件事。'),
 speak('a','你说得对。道歉不能成为我要求你回应的理由。我有些过去的想法现在也不确定对不对，所以不会拿那些事情来质问你。今天我想先把自己的生活过下去，不让别人为我承担责任。'),
 speak('b','如果你确实想做点事情，社区那边的临时帮工可以照正常规定报名。你来做是你自己的事，我不会把你做没做这份工作和我们之间的关系放在一起。报酬也是照说好的标准发，不用额外讲什么人情。'),
 action('a','civ_work',job='shop_help'),
 speak('a','那我就按普通人的身份来。以前总以为想做一件好事就够了，后来我才明白，别人愿不愿意接受才是另外的问题。我今天做的这份工有自己的报酬，不是为了让你记住我帮过什么忙。'),
 speak('b','我能理解你希望改变一些事，可别急着证明给谁看。你说了什么，我就听到什么；你今天做了什么，也只说明今天发生了什么。以后的相处我还没有决定，你也没有必要现在就给我一个答案。'),
 speak('a','好。我不会把你听我说完当成你已经原谅我，也不会把我们现在能正常说话当成什么关系已经改变。今天就先这样。如果下一次有话想说，我会先问你有没有时间。'),
 speak('b','那就这样。还有，你自己也有生活，不要为了证明你变了而把所有心思都放在一件事情上。要是我以后有事需要找你，我会自己说。你不必从每句话里猜我想让你做什么。'),
 action('a','civ_consume',resource='water',amount=1),
 speak('a','我记住了。今天至少知道该怎么做下一步，不必给未来立个保证。我先照顾自己的生活，和你有关的事，等你自己愿意说的时候我再听。'),
 speak('b','临时帮工还有可能有别的人报名。如果下一次没有剩余名额，你就去看看别的工作，不要特意来找我帮你挤出一个位置。你既然愿意走普通报名的路，我也希望以后能够照同样的办法处理不同的人。'),
 speak('a','放心，如果没有名额我就不做。现在这份工作已经完成，收入也是我自己挣的。下一份工作还没有确定，我会到时候看实际情况，而不是提前把别人还没答应的事算成自己的。'),
],
}
class RichChapters(unittest.TestCase):
    def test_actual_chapters_rich_events_screen_and_roundtrip(self):
        reports=[]
        for name,script in DIALOGUES.items():
            with self.subTest(name=name),tempfile.TemporaryDirectory() as tmp:
                path=Path(tmp);wp=path/'world.sqlite'
                with closing(FastWorld(wp,offline=True)) as w:
                    initialize(w,propose('合成作者验收：无用户真实资料',SCENARIOS[name]),confirmed=True)
                    # Resolve existing initial private book info before chapter.
                    w.kernel.schedule(w.view('a')['time'],'b','SYNTHETIC_OTHER_MIND_CANARY')
                    w.kernel.step(None,autonomous=True,force_actor='a',batch_decide=lambda ps:[{'action':{'kind':'wait'},'beliefs':[]} for p in ps])
                    start=revision(w.kernel);old=w.kernel.records()
                    for actor,act in script:
                        def decide(ps):
                            self.assertIn(actor,[p['actor'] for p in ps])
                            for p in ps:
                                if p['actor']!='b':self.assertNotIn('SYNTHETIC_OTHER_MIND_CANARY',json.dumps(p,ensure_ascii=False))
                            return [{'action':act if p['actor']==actor else {'kind':'wait'},'beliefs':[]} for p in ps]
                        w.kernel.step(None,autonomous=True,force_actor=actor,batch_decide=decide)
                        row=w.kernel.records()[-1]
                        selected=next(r for r in row['results'] if r['actor']==actor)
                        self.assertEqual(selected['status'],'accepted',selected)
                        self.assertEqual(selected['action'],act)
                        self.assertTrue(civilization.conservation(w.kernel.verify()['civilization'])['ok'])
                    rows=w.kernel.records();end=len(rows);self.assertEqual(rows[:start],old)
                    self.assertEqual(end-start,len(script))
                    calls=[];events=[]
                    def wire(req,timeout):
                        body=json.loads(req.data);packet=json.loads(body['messages'][1]['content'])
                        calls.append((body['stream'],packet));raw=json.dumps(packet,ensure_ascii=False)
                        self.assertNotIn('SYNTHETIC_OTHER_MIND_CANARY',raw)
                        if not body['stream']:
                            self.assertIn('paragraphs',packet)
                            # This synthetic reviewer only certifies our own
                            # mechanical source-based fixture, not a real LLM.
                            content=json.dumps({'checks':[{'index':i,'refs':p['refs'],'pass':True,'issues':[]} for i,p in enumerate(packet['paragraphs'])]},ensure_ascii=False)
                            return Split(json.dumps({'choices':[{'finish_reason':'stop','message':{'content':content}}],'usage':{}},ensure_ascii=False).encode())
                        facts=[f for f in packet['facts'] if f['id'] in packet['current_ref_ids']]
                        paragraphs=[]
                        for f in facts:
                            fid=f['id'];t=f['text']
                            if f['kind']=='civ_work':
                                # The collector records an authoritative result,
                                # including audit language. A good editorial
                                # fixture must render the actual work and pay,
                                # not copy that ledger label into a novel.
                                # Prove the old mock is still rejected.
                                raw_rows,flags=normalize_response({'paragraphs':[{'refs':[fid],'text':t}]})
                                accepted,rejected,*_=screen_paragraphs(raw_rows,packet['facts'],facts,flags,packet['goal_chars'],
                                    player_name=packet['name_map'].get('a'),psychology='关闭')
                                self.assertEqual(accepted,[])
                                self.assertEqual(rejected,[{'paragraph':0,'reason':'audit_register'}])
                                settled=re.fullmatch(r'(.+?)完成了一次(.+?)的劳动，获得已结算工资。',t)
                                self.assertIsNotNone(settled,t)
                                who,job=settled.groups()
                                # Independent deterministic synthetic author,
                                # no production fallback helper or invented gain.
                                who='你' if who=='我' or who==packet['name_map'].get('a') else who
                                t=who+'做完'+job+'的活，拿到了工钱。'
                            if 'quote' in f:
                                # Explicit actual source attribution, never
                                # invented expressions/psychology/setting.
                                t=t+'{{Q:'+fid+'}}'
                            paragraphs.append({'refs':[fid],'text':t})
                        content=json.dumps({'paragraphs':paragraphs},ensure_ascii=False)
                        return Split(b''.join(chunk(content[i:i+23]) for i in range(0,len(content),23))+chunk(finish='stop')+DONE)
                    with closing(Studio(path/'reader.db')) as st,patch('lite.open_model',side_effect=wire):
                        out=render_episode(st,w.kernel,'synthetic-'+name,'reader','a',after=start,through=end,
                            scene={'scene':'收徒议事' if name=='sect' else '道歉' if name=='urban' else '日常学习'},
                            settings=Settings(style='现代白话',psychology='关闭',dialogue='丰富'),
                            provider=DeepSeek('LOCAL_SYNTHETIC_NOT_REAL',timeout=2),
                            force=True,on_stream=events.append,config={'review_mode':'严格','max_calls':2})
                    self.assertEqual(w.kernel.records(),rows);self.assertEqual(out['source_hash'],narrative.digest(rows))
                    self.assertTrue(any(e.get('type')=='final' for e in events),out)
                    self.assertNotIn('SYNTHETIC_OTHER_MIND_CANARY',out['text'])
                    self.assertIn(out['literary_status'],('editorial','reviewed','verified'),(name,out['literary_status'],out.get('literary_reason'),out.get('quality'),out.get('length_warning')))
                    self.assertEqual(len(calls),2)
                    self.assertEqual(out['factual_patch_count'],0)
                    self.assertEqual(out['rejected_paragraphs'],[])
                    if any(act['kind']=='civ_work' for _,act in script):self.assertIn('拿到了工钱',out['text'])
                    for actor,act in script:
                        if act['kind']=='say':self.assertIn(act['text'],out['text'])
                    with closing(Studio(path/'reader.db')) as again:
                        persisted=again.db.execute('SELECT result FROM ane_passage WHERE id=?',(out['passage_id'],)).fetchone()[0]
                        self.assertEqual(json.loads(persisted)['text'],out['text'])
                    with closing(FastWorld(wp,offline=True)) as reopened:self.assertEqual(reopened.kernel.records(),rows)
                    lo,hi=out['target_chars'];self.assertGreaterEqual(out['length_chars'],lo,(name,out['scene_weight'],out['length_chars'],out['target_chars']))
                    self.assertLessEqual(out['length_chars'],hi)
                    reports.append(dict(scene=name,batches=len(script),weight=out['scene_weight'],length=out['length_chars'],target=out['target_chars'],status=out['literary_status'],text=out['text']))
                    print('Rich chapter',name,'real batches',len(script),'scene_weight',out['scene_weight'],'length',out['length_chars'],'target',out['target_chars'],'status',out['literary_status'])
        if os.environ.get('TW_SYNTHETIC_SAMPLE_REPORT'):
            Path(os.environ['TW_SYNTHETIC_SAMPLE_REPORT']).write_text(json.dumps(reports,ensure_ascii=False,indent=2))
if __name__=='__main__':unittest.main(verbosity=2)
