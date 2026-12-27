"""Original synthetic decisions. NPC decisions are owned by their own actor.

These are test scripts, not purported actual DeepSeek replies. Author fixture
content in the separate test JSON was written against the captured valid
reader packet, not against an unrestricted global state.
"""
from genesis_system import propose,initialize
from performance import FastWorld
from engine import civilization

def q(a,text):return (a,{'kind':'say','targets':['b' if a=='a' else 'a'],'text':text})
def act(a,k,**kw):return (a,{'kind':k,**kw})
CASES={
 'urban':{
  'family':'都市日常','subgenre':'校园恋爱','identity':'学生','player':'周远','npc':'方宁','scene':'校园日常',
  'description':'教学楼一层的公共走廊，告示栏在一侧，另一侧是教室门，走廊连着去校内其他地方的通路',
  'chapters':[
   [q('a','上次你说那份资料还缺一页。我可以再帮你找找。'),
    q('b','不用了，室友借给我一份。下午有兼职，我没时间等。'),
    q('a','行。'),
    q('b','还有，之前那件事我不想接着聊。上课见面照常打招呼就好。'),
    q('a','行。'),
    q('a','我今天先找点能做的活。听说这里有临时帮工，知道去哪儿报名吗？'),
    q('b','找负责登记的人，按他们的安排走。别说是我让你来的，我也只是知道有这个活。'),
    act('a','civ_work',job='shop_help'),
    q('a','帮工已经做完了。今天的报酬我自己拿到了，多谢你指了个路。'),
    q('b','那就好。我下午还得忙，你以后有事先问时间。别为了证明什么天天来等。'),
    q('a','好，祝你工作顺利。')],
   [q('b','刚才说的兼职是下午。我现在还有课。'),q('a','知道了，不耽误你上课。')]
  ]},
 'cultivation':{
  'family':'东方仙侠','subgenre':'凡人修仙','identity':'宗门杂役','player':'宁川','npc':'贺青','scene':'药草试验',
  'description':'外门的日常作业场地，通往药田的路就在一侧，入口用于出入，附近另有通往宗门其他可达场所的道路',
  'chapters':[
   [q('a','贺师兄，我想拿手上的药草做一回干燥试验，先弄清材料能不能用，再说往下学的事。'),
    q('b','你拿自己的药草试可以，不过药田今天还有活。我不能替你担保试出来的结果，也不能一直在这里等。'),
    q('a','这个我明白。只试这一次，没达到验证的程度也会记清楚，不把猜的当成会的。'),
    act('a','civ_experiment',topic='干草辨性'),
    q('b','刚才那次试验，能确定什么？别漏了材料用掉这回事。'),
    q('a','材料确实用了，结果没到验证门槛。眼下再做一次，大概还是会用掉材料。我想先停。'),
    q('b','既然没证实，就别在外面说你已经掌握了什么新方法。药田的协作还照常要做。我先教你辨识药草的基础知识，之后你愿意做就按规矩接活。'),
    act('b','civ_teach',target='a',topic='herbal_knowledge'),
    act('a','civ_work',job='herb_care'),
    q('a','药田这份帮工做完了，也收到了应得的报酬。今天我不再消耗手头剩下的东西。'),
    q('b','可以。你自己考虑什么时候再试。要是有能拿出来核对的结果再来找我。只凭想法，我也给不了准话。'),
    q('a','好。我先把失败的结果和材料消耗分开，等有条件再继续。不急着让它变成一个好听的结论。')],
   [q('b','明天的药田活不必现在替自己全答应，先看实际安排。'),q('a','知道了，下一回看手上的材料。')]
  ]},
 'sect':{
  'family':'东方仙侠','subgenre':'宗门收徒','identity':'宗门创立者','player':'谢衡','npc':'温荷','scene':'收徒议事',
  'description':'宗门议事厅是出入的公共场所，山门与库房的方向各有通路，厅里可以讨论宗门日常事务',
  'chapters':[
   [q('a','温荷，我想先把山门的日子维持下去，再考虑收徒。你熟悉这里的药田，愿意讲讲你自己的打算吗？'),
    q('b','我现在还有药田的事。你若是想让我一进宗门就把所有事放下，那我不会答应。等有真正能做的安排再谈。'),
    q('a','不需要你现在答应。我先把这一份药草存入库房。它本来就在我手里，不是我嘴上许给谁的东西。'),
    act('a','civ_deposit',group='opening_sect',resource='herbs',amount=1),
    q('b','那库房归谁取用？我们以后做了什么活，怎么知道得到的是原先说好的那一份？'),
    q('a','现有规则下由宗门创立者取用。这个规则不合适可以另行讨论，不会因为刚才说了几句就算已经改了。'),
    q('b','我希望能照料自己的药田。还有，参加宗门事务和拜师不是同一件事。你不能随口就把愿意帮忙的人都叫弟子。'),
    q('a','说得对。水也先入库；你若不愿参加，东西仍在库里，不会专门拿这件事来说你欠我什么。'),
    act('a','civ_deposit',group='opening_sect',resource='water',amount=1),
    q('b','好。若按刚才说的，我愿意参加宗门组织，暂时先做熟悉的事情。至于拜师，我还没有决定。'),
    act('b','civ_join',group='opening_sect'),
    q('a','欢迎。现在只是多了一个愿意参加事务的人，别把以后还没来的人先算进去。分工等有具体事情时再说。'),
    q('b','那我就按自己的安排来。以后遇到要共同做的事，我们再说清楚，别默认我只剩宗门这一件事。'),
    q('a','可以。今天先到这儿。')],
   [q('b','库房这件事，若以后有变动再另行商量。'),q('a','好，先不改现有规则。')]
  ]}
}

def build(path,mode):
 c=CASES[mode];m=propose('V032完全虚构的原创场景，非真实玩家世界。',{
   'family':c['family'],'subgenre':c['subgenre'],'seed':2817,'system':mode=='sect',
   'character':{'name':c['player'],'identity':c['identity']}})
 sc=m['scenario'];sc['actors']['b']['name']=c['npc']
 place=sc['world_state']['positions']['a']
 sc['world_state']['places'][place]['description']=c['description']
 if mode=='urban':sc['world_state']['places'][place]['label']='教学楼走廊'
 other=next(k for k in sc['world_state']['places'] if k!=place)
 sc['world_state']['places'][other]['description']='V032_UNVISITED_SETTING_CANARY'
 if mode=='cultivation':
    sc['civilization']['experiments']={'干草辨性':{'input':{'herbs':1},'requires':[],'threshold':1000}}
    sc['civilization']['inventories']['a']['herbs']=3
 # Synthetic private observation is intentionally not in the player packet.
 w=FastWorld(path,offline=True,mode='multi')
 initialize(w,m,confirmed=True)
 w.kernel.schedule(w.view('a')['time'],'b','V032_PRIVATE_OTHER_ACTOR_CANARY')
 w.kernel.step(None,autonomous=True,force_actor='a',batch_decide=lambda ps:[{'action':{'kind':'wait'},'beliefs':[]} for p in ps])
 return w

def settle(w,chapter):
 before=w.kernel.revision()
 for a,x in chapter:
    # Each independent actor's choices are applied through an actual owned
    # actor request and authoritative M9 validation. Player cannot submit b.
    def decide(packets):
        assert a in {p['actor'] for p in packets}
        for p in packets:
            if p['actor']!='b':assert 'V032_PRIVATE_OTHER_ACTOR_CANARY' not in str(p)
        return [{'action':x if p['actor']==a else {'kind':'wait'},'beliefs':[]} for p in packets]
    w.kernel.step(None,autonomous=True,force_actor=a,batch_decide=decide)
    row=w.kernel.records()[-1]
    r=next(v for v in row['results'] if v['actor']==a)
    assert r['status']=='accepted',(a,x,r)
    assert civilization.conservation(w.kernel.verify()['civilization'])['ok']
 return before,w.kernel.revision()
