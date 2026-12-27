"""Task routing for the TextWorld original interactive-fiction style release.

Routing consumes only already-permitted fact kinds, scene metadata, settings
and feedback signals. It does not inspect an NPC's hidden thoughts to decide
the player's prose, and it does not alter state or actual dialogue.
"""
from collections.abc import Mapping

BASE=('perspective_control','world_causality','narrative_style')
TEMPLATES={'东方仙侠','传统玄幻','玄幻脑洞','都市日常','都市脑洞','都市高武','现代言情','古代言情','历史古代','历史脑洞','悬疑灵异','西方奇幻','末世','游戏竞技','无限流','自定义','科幻'}
URBAN={'都市日常','都市脑洞','都市高武','现代言情'}
DIALOGUE={'say','known_history_quote'}
ACTION={'goal','move','arrival','civ_work','civ_experiment','innovation_result','resource_shock','civ_buy','civ_sell','give','civ_trade','civ_borrow','civ_produce','civ_join','civ_leave','civ_form','civ_vote','civ_rule_vote','civ_rule_propose','organization','system','relationship_change','progression','domain_receipt','practice_result','actor_spawn','domain_gift','domain_gift_response','civ_member_change','domain_disciple','domain_disciple_response','domain_training'}
RELATION={'say','civ_socialize','civ_join','civ_leave','relationship_change','organization','known_history_quote'}
REL_SCENES=('初见','初次交谈','收徒','邀请','拒绝','道歉','误会','争执','冲突','合作','拜师','重逢','分别','见面','约定','亲密','关系','告白','议事')
RESEARCH=('研究','试验','探索','闭关','修炼','瓶颈')
FOCUS={
 'sect':'宗门经营要体现实际成员、职责、资源与组织压力；招募、协作和感情均由各人自主选择，奖励、权限和物资另由结算展示。',
 'cultivation':'让修炼、探索与日常职责共同存在；重要的瓶颈、消耗、尝试和外界打断写清过程，未结算的突破不提前宣布，玩家藏匿的信息不可泄露。',
 'urban':'关系惯性和日常自尊要落在当下具体行为；感激或合作不等于亲近。压缩重复琐事，保留实际改变关系、知识或风险的场景，不强行揭密。',
 'general':'尊重人物的独立处境和当下选择；以可观察的行动、具体事实和真实后果推进。'
}
def theme(root,scene=None):
    conf=(root.get('textworld_genesis') or {}).get('textworld',{}) if isinstance(root,Mapping) else {}
    if not isinstance(conf,Mapping):conf={}
    family=conf.get('family')
    genre=(scene or {}).get('genre','自定义')
    if genre=='自定义' and family in TEMPLATES:genre=family
    if genre not in TEMPLATES:genre='自定义'
    if genre=='东方仙侠' and conf.get('subgenre')=='宗门收徒':mode='sect'
    elif genre in ('东方仙侠','传统玄幻','玄幻脑洞'):mode='cultivation'
    elif genre in URBAN:mode='urban'
    else:mode='general'
    return {'genre':genre,'mode':mode,'focus':FOCUS[mode]}

def select_skills(facts,scene,settings,signals=None,*,opening=False,task='episode',theme_mode='general'):
    """Select independently; not a full global skill concatenation.
    Essential visibility/causality precede optional stylistic hints in budget cuts.
    """
    facts=list(facts);kinds={f.get('kind') for f in facts};signals=signals or {}
    tag=str(scene.get('scene',''));relation=str(scene.get('relation',''))
    speech=bool(kinds&DIALOGUE) or any(isinstance(f.get('quote'),str) and f.get('quote') for f in facts)
    relational=any(x in tag for x in REL_SCENES) or 'relationship_change' in kinds or bool(kinds&RELATION) and theme_mode in ('sect','urban')
    work=bool(kinds&ACTION) or any(x in tag for x in RESEARCH)
    names=list(BASE)
    if speech:names.append('natural_dialogue')
    if opening or speech or work or relational or signals.get('unmotivated',0)>0:names.append('character_behavior')
    if relational or (speech and relation not in ('','陌生','相识')):names.append('emotion_evolution')
    substantive=sum(f.get('phase') in ('current','past',None) and f.get('kind') not in ('wait','rest','wake','opening') for f in facts)
    if signals.get('mechanical',0)>0 or task=='episode' and (opening or substantive>=3 or getattr(settings,'detail','')=='丰富'):
        names.append('anti_mechanical')
    return tuple(dict.fromkeys(names))

def actor_guidance(packet):
    """Optional compact input to actual NPC decision provider (not applied by
    ANE to already-settled speech). A resident without a nearby recipient
    gets no extra dialogue hint. Never includes any private record text.
    """
    if not isinstance(packet,Mapping):return ''
    world=packet.get('world') or {}
    if not isinstance(world,Mapping):return ''
    nearby=world.get('nearby') or []
    if not any(i!=packet.get('actor') for i in nearby):return ''
    return ('只有你真正想开口、且该行为在本轮允许时才使用say。按自己的目的、阅历、称呼习惯和实际掌握的信息说话；'
            '默认自然白话；保留符合自身身份的称谓，不因修仙强行文言。别代作者总结、解释所有情绪或安慰玩家。可拒绝、问具体事、话说一半、误解、改口，正式场合仍可完整严谨。'
            '过去的伤害不会因一次帮助消失，合作不是爱慕，保留自己的任务和利益。'
            '不要替另一人做决定，不猜隐藏信息，不说未发生的结果；严格遵守合法动作JSON和证据权限。')

