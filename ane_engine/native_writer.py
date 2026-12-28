"""A narrow writing view and a lossless decoder for native scenes.

Keep the version-one provider/validation packet local. The commercial model
sees a reading excerpt and short bindings, never the ledger or full actor
records. A number points at a literal quotation in the completed story.
Nothing here executes actions, invents a reply or extracts claims by guesswork.
"""
import re
from copy import deepcopy

from .native_memory import RECENT_SCENES, recall_topic, terms

CORE_PROMPT = """照上文和指定文风续写小说，默认自然白话。把动作写到有结果，在需要玩家取舍时停下。对话简短，当事人按所知和意愿直接回应，也可以回绝或离开。只写眼前能感知的事，不代玩家做决定，不凭空发放财物。
返回 JSON。先写完整 prose，原话用「」逐句写一次，玩家发言排第一。再给 voices 对象，给每个应行动的人填动作代号或对玩家说的引语序号（从1起，含玩家的话），现场相识的人说话用姓名标序号，无人就填空对象。
有变化才给 patch，名称须在引语外原样出现。people、places、open 是新遇见的人、附近地点、事件名数组，advance、close 为推进、结束的事件名数组。leave 按人名记本地去处。自行往返或留下查事用 follow 按人名记 [地点或事件名,所需分钟]，不预写结果。"""
FREE_PROMPT = CORE_PROMPT + """
最后给 selection，id 为动作序号，args 只填列明的参数。说话用 targets 数组和玩家引语序号 line，受话人中能应答者也要列入 voices。探访、观察和本地交谈选停留。依次进行中的 discover 和 meet 需在 places 和 people 分别核实，见不到就停。意图不明只回 {"status":"clarify"}，做不到只回 {"status":"unsupported"}。"""

_QUOTES = re.compile(r'「([^」]*)」|“([^”]*)”|『([^』]*)』')
_RESOURCES = {'food':'食物','water':'水','herbs':'药草','wood':'木材','materials':'材料',
              'parts':'零件','herbal_bundle':'药草包','herbal_knowledge':'药草辨识','tw_merit':'贡献点'}
_VERBS = {'wait':'等一会儿','rest':'休息','wake':'起身','say':'说话','move':'前往',
          'civ_work':'帮工','civ_harvest':'采集','civ_consume':'使用','civ_socialize':'打招呼',
          'civ_produce':'制作','civ_practice':'修习','civ_practice_cancel':'停止修习',
          'civ_teach':'传授','civ_experiment':'尝试','civ_loan_offer':'提出借出钱款',
          'civ_offer':'提出出售','civ_buy':'买入','civ_borrow':'借入','civ_repay':'还钱'}


class WritingReply(dict):
    """Local marker for the reduced HTTP view. Never supplied by JSON."""


def _label(a, public, fallback):
    """Display names only. Each binding still resolves to the original action."""
    kind = a.get('kind')
    if kind not in _VERBS:
        return fallback
    people = public.get('visible_people', {})
    routes = public.get('visible_routes', {})
    labels = public.get('action_labels', {})
    pieces = [_VERBS[kind]]
    for key in ('destination','target','lender','seller','job','resource','topic','recipe'):
        if key in a:
            ref = a[key]
            name = routes.get(ref) or people.get(ref) or labels.get(ref) or _RESOURCES.get(ref)
            if not name:
                return fallback
            pieces.append(name)
    if 'amount' in a:
        pieces.append('×' + str(a['amount']))
    return ''.join(pieces)


def _slot(slot):
    if slot['type'] == 'integer':
        return '正整数' if slot['max'] >= 10**9 else [slot['min'], slot['max']]
    return slot.get('values', slot['type'])


def _bindings(candidates, public):
    rows = []
    for n, c in enumerate(candidates, 1):
        label = _label(c['action'], public, c['label'])
        if c['action']['kind']=='wait' and public.get('can_visit'):
            label = '停留或在此地行动'
        args = {k: _slot(v) for k, v in c['slots'].items()}
        if c['action']['kind'] == 'say':
            args = {'targets': public.get('focus_targets') or args['targets'], 'line': '引语序号'}
        rows.append([n, label, args] if args else [n, label])
    return rows


def _stories(public, known, query):
    words = terms(recall_topic(public, query))
    seen = set()

    def relevant(items, limit):
        # A single reference can be recalled by more than one selector.
        output = []
        for text in sorted((t for t in items if isinstance(t, str) and t.strip()),
                           key=lambda t: sum(len(x) for x in words if x in t.lower()), reverse=True):
            if text in seen:
                continue
            seen.add(text)
            output.append(text[:850])
            if len(output) == limit:
                break
        return output

    steps = public.get('local_steps') or []
    talking = steps and steps[-1][0] in ('ask','meet')
    if talking:
        # The listener already carries the last actual question and reply.
        people = (public.get('local_scene') or {}).get('相识', {})
        lines = people.get(steps[-1][1], [])
        if lines:
            seen.add(''.join('「'+line+'」' for line in lines))
    recent = [t for t in public.get('recent_scenes', [])[-RECENT_SCENES:] if t not in seen]
    seen.update(recent)
    prior = [x.get('excerpt') for x in public.get('relevant_scenes', [])]
    # Legacy narrator entries lack audience tags, even without quotes.
    # A resident's own verified speech recall still travels via _resident.
    if not public.get('focus_targets') and not talking:
        prior.extend(x.get('text') for x in public.get('past_visible_events', [])
                     if not steps or not _QUOTES.search(str(x.get('text',''))))
    notes = public.get('confirmed_author_notes') or {}
    return {'上文': recent, '读者见过': relevant(prior, 3),
            '已知': relevant(known.values(), 8),
            '已确认设定': notes.get('setting', []), '叙事约定': notes.get('direction', [])}


def _onsite(packet, player, public):
    if public.get('local_steps'):
        return False
    if public.get('focus_targets') and packet.get('actor') not in public['focus_targets']:
        return False
    return player in (packet.get('world') or {}).get('nearby', []) or bool(packet.get('pending_speech'))


def _options(packet, public):
    """Action bindings are selected from this resident's own reachable exits."""
    opts = {'wait': ('留下', {'kind':'wait'})}
    if (packet.get('cognition') or {}).get('sleeping'):
        opts['wake'] = ('醒来', {'kind':'wake'})
    elif not (packet.get('civilization') or {}).get('practice_session'):
        for route in (packet.get('world') or {}).get('routes', []):
            to = route['to']
            label = public.get('visible_routes', {}).get(to)
            if label:
                opts['go' + str(len(opts))] = ('前往' + label, {'kind':'move', 'destination':to})
    return opts


def _resident(packet, public, player):
    aid = packet['actor']
    role = {'称呼': public.get('visible_people', {}).get(aid, '在场的人')}
    own = packet.get('pending_speech') or packet.get('if_selected_recipient') or {}
    # Only publicly posted work and the parties' shared conversation. No
    # private observations, remote residents, trait scales, assets or motives.
    jobs = [j for j in own.get('own_jobs', []) if j.get('open') and j.get('funded',True)]
    role['招工'] = [j['label'] for j in jobs]
    if packet.get('pending_speech') or public.get('focus_targets'):
        role['公开报酬'] = {j['label']:str(j['wage'])+own['currency_name'] for j in jobs
                        if type(j.get('wage')) is int and isinstance(own.get('currency_name'),str)}
    role['听你说过'] = [x['text'][:300] for x in packet.get('recall', [])
                       if x.get('speaker') == player and isinstance(x.get('text'), str)][-3:]
    role['可选'] = {k: v[0] for k,v in _options(packet, public).items()}
    return {k:v for k,v in role.items() if v}


def writing_view(packet):
    """Project just before serialization. Keep canonical IDs and fact indices local."""
    public, player = packet['public'], packet['player']
    action, request = packet.get('action', {}), packet.get('request', '')
    world = public.get('world') or {}
    story = {'书名': world.get('title'), '题材': world.get('genre'), '眼前': public.get('location'), '时间': public.get('clock'),
             '去处': list(public.get('visible_routes', {}).values())}
    prefs = public.get('narrative_preferences') or {}
    story['写法'] = [prefs[k] for k in ('style','perspective','custom_style','pace','dialogue','detail','psychology')
                     if prefs.get(k) and prefs[k] not in ('均衡', '适中')]
    story.update(_stories(public, packet.get('established_facts', {}), request or action.get('text', '')))
    story['此处见闻'] = public.get('local_scene')
    story['依次进行'] = public.get('local_steps')
    actors = {a: p for a,p in packet['actors'].items() if _onsite(p, player, public)}
    story['在场'] = {a: _resident(p, public, player) for a,p in actors.items()}
    if 'candidates' in packet:
        story['玩家原意'] = request
        story['应行动'] = [a for a in packet['base_due_npcs'] if a in actors]
        story['能应答'] = [a for a in packet['eligible_speech_recipients'] if a in actors]
        story['玩家动作'] = _bindings(packet['candidates'], public)
    else:
        if not public.get('local_steps'):
            story['玩家行动'] = _label(action, public, public.get('player_input') or action['kind'])
        if action.get('kind') == 'say':
            story['受话人'] = action['targets']
            story['玩家原话'] = action['text']
        story['应行动'] = list(actors)
    return {k:v for k,v in story.items() if v or k == '应行动'}


def _quote(prose, number):
    if not isinstance(prose, str) or type(number) is not int or number < 1:
        raise ValueError('unverified_dialogue')
    for i, match in enumerate(_QUOTES.finditer(prose), 1):
        if i == number:
            text = next(v for v in match.groups() if v is not None)
            if not text.strip() or len(text) > 2000:
                break
            return text
    raise ValueError('unverified_dialogue')


def bind_selection(raw, candidates):
    """Resolve only explicit 1-based numbers. Never repair a wrong ID by guessing."""
    selected = raw.get('selection')
    if not isinstance(selected, dict) or type(selected.get('id')) is not int:
        return raw
    n = selected['id']
    if 'voices' not in raw or not 1 <= n <= len(candidates) or set(selected) - {'id','args'}:
        raise ValueError('invalid_selection')
    row = candidates[n-1]
    args = deepcopy(selected.get('args', {}))
    if row['action']['kind'] == 'say':
        if not isinstance(args,dict) or set(args) != {'targets','line'}:
            raise ValueError('invalid_selection')
        args['text'] = _quote(raw.get('prose'), args.pop('line'))
        if len(args['text']) > 500:
            raise ValueError('invalid_selection')
    return {'status':'proposal', **raw, 'selection': {'id':row['id'], 'args':args}}


def bind_voices(raw, scope, action):
    """Only the compact writer protocol delegates offstage residents to M9.

    Legacy full packets still require exact actor coverage. Neither protocol
    permits the writer to speak for a hidden resident in the compact view.
    """
    if 'voices' not in raw:
        return raw
    voices = raw['voices']
    if not isinstance(voices, dict) or 'actors' in raw or 'npc_actions' in raw:
        raise ValueError('invalid_actor_map')
    player, packets = scope['player'], scope['actors']
    local = {k for k,p in packets.items() if _onsite(p, player, scope.get('public',{}))}
    patch = deepcopy(raw.get('patch', {}))
    if not isinstance(patch,dict) or 'lines' in patch:
        raise ValueError('invalid_continuity')
    named = set(voices) - local
    known = (scope.get('stage') or {}).get('people', {})
    added = patch.get('people', [])
    if not isinstance(added,list) or any(name not in known and name not in added for name in named):
        raise ValueError('unknown_actor')
    steps = scope.get('local_steps') or []
    line = steps[-1][2] if steps and steps[-1][0] in ('ask','meet') else None
    if action.get('kind') == 'say':
        line = action['text']
    if local - set(voices):
        raise ValueError('missing_actual_npc')
    actors, used = {}, set()
    if line is not None:
        if _quote(raw.get('prose'), 1) != line:
            raise ValueError('unverified_dialogue')
        used.add(1)
    for name in sorted(named):
        n = voices[name]
        _quote(raw.get('prose'), n)
        if n in used:
            raise ValueError('unverified_dialogue')
        used.add(n)
        patch.setdefault('lines', {})[name] = n
    for aid, p in packets.items():
        if aid not in local:
            # The host computes these actions from the private packet alone.
            actors[aid] = scope['offstage'](aid)
            continue
        value = voices[aid]
        if type(value) is int:
            if action.get('kind') == 'say' and aid not in action.get('targets', []):
                raise ValueError('unverified_dialogue')
            text = _quote(raw.get('prose'), value)
            if value in used or steps and steps[-1][0] in ('ask','meet'):
                raise ValueError('unverified_dialogue')
            used.add(value)
            if (p.get('cognition') or {}).get('sleeping') or (p.get('civilization') or {}).get('practice_session'):
                raise ValueError('invalid_actor_decision')
            chosen = {'kind':'say','text':text,'targets':[player]}
        else:
            choices = _options(p, scope.get('public', {}))
            if not isinstance(value, str) or value not in choices:
                raise ValueError('invalid_actor_decision')
            chosen = choices[value][1]
        actors[aid] = {'action':chosen, 'beliefs':[]}
    if not isinstance(raw.get('prose'), str) or len(used) != len(_QUOTES.findall(raw['prose'])):
        raise ValueError('unverified_dialogue')
    result = {**{k:v for k,v in raw.items() if k != 'voices'}, 'actors':actors}
    if patch:
        result['patch'] = patch
    return result
