"""Small verified narrative scene frame; never plans or advances the world.

Only bound player's real start-of-span time/location/known role and trusted
observed location setting are exposed. No other profile, hidden archive,
balance, queued event, NPC plan, or intermediate world snapshot is sent.
The indices below are literary grouping advice, not new event evidence.
"""
from collections import Counter

_STAGE_RESULT=frozenset({'domain_receipt','practice_result','innovation_result','organization','civ_join','civ_leave','actor_spawn','domain_gift_response','civ_member_change','domain_disciple_response','domain_training','goal','progression'})
_STAGE_ROUTINE=frozenset({'wait','move','arrival','rest','wake','eat','civ_harvest','civ_consume','civ_work','routine_summary'})
_CONTEXT_KINDS=frozenset({'time','location','place','scene','identity','own_identity','known_context','known_history','visible_people','nearby'})

def _clock(t):
    d,n=divmod(t,1440);h,m=divmod(n,60)
    return f'第{d+1}日 {h:02d}:{m:02d}'

def _label(places,p):
    value=(places.get(p) or {}).get('label')
    return value[:120] if isinstance(value,str) and value.strip() else None

def _settled_place(state,viewer):
    w=state.get('world') or {}
    if viewer in (w.get('busy') or {}):return None
    p=(w.get('positions') or {}).get(viewer)
    return p if isinstance(p,str) else None

def _kind(f):
    if f.get('quote') is not None:return '信息/对白'
    k=f.get('kind')
    if k in _STAGE_RESULT:return '实际结果'
    if k in _STAGE_ROUTINE:return '日常过渡'
    return '实际行为/限制'

def _stages(current):
    groups=[]
    for f in current:
        if f.get('kind')=='opening':continue
        role=_kind(f);rid=f['id']
        if groups and groups[-1]['role']==role and len(groups[-1]['refs'])<8:
            groups[-1]['refs'].append(rid)
        else:groups.append({'role':role,'refs':[rid]})
    return groups

def prepare_scene_material(kernel,rows,viewer,after,bound,current,snapshot,*,opening=False):
    """Return (extra authorized source facts, bounded reference-only lens).

    Caller must have verified source digest and projected current facts first.
    At most one historical state read, never reconstruct every batch. This is
    read-only. A description is usable only for a trusted generated scenario
    and a location the viewer actually occupied at a checked endpoint.
    """
    root=rows[0];places=(root.get('world') or {}).get('places') or {};timestamp_by_revision={bound:next((f.get('time') for f in snapshot if type(f.get('time'))is int),0)}
    meta=root.get('textworld_genesis') or {};extras=[];visited={}
    def add(kind,text,rev,path,phase='snapshot'):
        rid=f'S{bound}.{900+len(extras)+1}'
        extras.append({'id':rid,'kind':kind,'text':text,'time':timestamp_by_revision.get(rev,0),'phase':phase,
            'locator':{'row':rev,'source':'verified_scene_frame','path':path,'window':[after,bound]}})
        return rid
    start_refs=[]
    if not opening and 1<=after<bound:
        before=kernel.state(through=after)
        if viewer not in before.get('actors',{}):raise PermissionError('scene viewer absent at start')
        t=before.get('time')
        if type(t)is int:timestamp_by_revision[after]=t
        loc=_settled_place(before,viewer);label=_label(places,loc)
        if type(t)is int and label:
            start_refs.append(add('scene_start','这一实际区间开始时，时间为'+_clock(t)+'，玩家身在'+label+'。这是起始位置，不是本回合新到达。',after,'actor-own.time/place'))
            extras[-1]['time']=t
            visited[loc]=after
        elif type(t)is int:
            # A verified in-transit actor must not be described as already at
            # the destination or at the previous stored position.
            busy=((before.get('world') or {}).get('busy') or {}).get(viewer,{})
            target=_label(places,busy.get('destination'))
            if target:
                start_refs.append(add('scene_start','这一实际区间开始时，时间为'+_clock(t)+'，玩家仍在前往'+target+'的途中，尚未抵达。',after,'actor-own.time/busy'))
                extras[-1]['time']=t
        own=before.get('actors',{}).get(viewer,{})
        role=own.get('occupation')
        if isinstance(role,str) and role.strip():
            start_refs.append(add('scene_role','玩家在此区间开始时的已确认自身身份：'+role[:100]+'。不是任命或新能力。',after,'actor-own.occupation'))
            extras[-1]['time']=t
        # End scene label already separately present in verified snapshot.
        loc_end=next((f for f in snapshot if f.get('kind')=='location'),None)
        if loc_end:
            for pid,p in places.items():
                if _label(places,pid) and loc_end.get('text')=='玩家当前所在地点：'+_label(places,pid)+'。':
                    visited[pid]=bound;break
    # Reuse only already-confirmed, presently viewable generated environment
    # descriptors. External author text/import archive is never traversed.
    setting_refs=[]
    if meta.get('scenario_origin')=='system_assumption':
        for loc,rev in list(visited.items())[:2]:
            desc=(places.get(loc) or {}).get('description')
            label=_label(places,loc)
            if not isinstance(desc,str) or not label:continue
            desc=desc.split('；资源和活动由账本记录',1)[0].strip('。；， ')
            if not desc or len(desc)>240 or desc in (label,'开放可到达的场所','开放可达的场所'):continue
            setting_refs.append(add('known_place_detail','已确认且实际所处地点'+label+'的常设环境：'+desc+'。不是新发生的环境变化。',rev,'confirmed-world.place-description'))
            extras[-1]['locator']['setting_row']=1
            extras[-1]['locator']['actual_presence_row']=rev
    groups=_stages(current);selected=groups if len(groups)<=10 else groups[:5]+groups[-5:]
    end_refs=[f['id'] for f in snapshot if f.get('kind') in ('time','location','journey','place')][:3]
    context_refs=[f['id'] for f in snapshot if f.get('kind') in _CONTEXT_KINDS][:8]
    speech=[f for f in current if f.get('quote') is not None]
    result={
        'schema':'tw.ane.scene_material/1',
        'start_refs':start_refs,'setting_refs':setting_refs,'visible_context_refs':context_refs,
        'stages':selected,'omitted_stage_count':len(groups)-len(selected),
        'end_state_refs':end_refs,'last_event_ref':current[-1]['id'] if current else None,
        'dialogue_refs':[f['id'] for f in speech][:24],
        'actual_quote_chars':sum(len(f['quote']) for f in speech if isinstance(f['quote'],str)),
        'instruction':(
            '用本场景既有内容形成连续小说：进入已知处境→关键行为与真实话语→实际反应/后果→停在已结算末端。'
            '有真正来回对白就分段展开，重点呈现每个人已作出的回答，不将问答转述成说明书。位置或身份没有变化就不重复交代；只有与此刻有关的真实景物才进入正文。'
            '普通场景400–800字、重要800–1500，尊重独立长度与心理设置；短过渡压缩。'
            '场景索引只帮助选材，不是额外情节；仅在记录实际充分时展开，不编动作、语气、天气、道具、内心、关系、时间或未来结果。'
            '允许改变句法、句长和叙述距离，用原话确有的短句、语序、标点和已证实的限制形成生活感；不虚构肢体、情绪或停顿，不把账目或任务列表当小说。')
    }
    return extras,result

def readable_text(f,names):
    """Translate only a verified actor-view collector's structural subject.

    Exact speech remains in its independent quote field. Never globally
    substitute IDs in a user's arbitrary note, topic, title or quote.
    """
    text=f.get('sentence','');a=f.get('actor')
    label=names.get(a)
    if not isinstance(a,str) or not isinstance(label,str) or label==a or not label:return text
    if text in (a+'说：',a+'收到一条尚未证实的信息：'):
        return label+text[len(a):]
    # Known actual accepted action sentences begin with one actor ID and
    # a fixed collector verb. Raw source and world records are unchanged.
    verbs=('动身前往','到达了','完成了','向','用去','中止了','用掉','从','提出报价','按','收集了','用掉了','与','加入了','退出了','进食了','开始休息','醒了','尝试了','关于')
    if text.startswith(a) and text[len(a):].startswith(verbs):
        return label+text[len(a):]
    return text

def count_review_failures(failures):
    return dict(sorted(Counter(x.get('reason','unknown') for x in failures).items()))
