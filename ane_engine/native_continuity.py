"""Local scenes inside existing M9 places, projected from accepted chapters.

A named witness is not a summoned economic actor. A landmark is not a new
world edge. Only the host binds the player's intent to local actions. The
writer may introduce visible details, testimony and the progress of an
incident. The identical verifier runs on settlement and backup import.
"""
import re
from copy import deepcopy

_LEGACY = 'tw.local-scene/1'
_SCHEMA = 'tw.local-scene/2'
_FIELDS = ('people','places','open','advance','close')
_NAME = re.compile(r'[\u3400-\u9fffA-Za-z0-9][\u3400-\u9fffA-Za-z0-9· ]{1,31}\Z')
_QUOTE = re.compile(r'「([^」]*)」|“([^”]*)”|『([^』]*)』')
_SPLIT = re.compile(r'(?:[，,；;。]\s*(?:然后|再|接着|顺便)?|然后|接着|再(?=去|到|问|看|查|对|回))')
_COMMANDS = {
    'visit': ('走到','前往','回到','过去看看','去','到','回'),
    'inspect': ('看看','查看','检查','调查','跟进','看','查'),
    'ask': ('问问','询问','问','对','向','跟'),
}


def _require(value):
    if not value:
        raise ValueError('invalid_continuity')


def _place(world, player):
    if player not in world.get('busy', {}):
        return world.get('positions', {}).get(player)


def _excerpt(prose, name):
    # A mention *only in dialogue* is testimony, never a discovered place,
    # new identity or objective progress. No freeform summary field exists.
    for clause in re.split('[。！？；\n]', _QUOTE.sub('\n', prose)):
        pos = clause.find(name)
        if pos >= 0:
            return clause[max(0,pos-44):pos+len(name)+68].strip()
    raise ValueError('invalid_continuity')


def _visible(entry, stage):
    return entry['at'] == stage['at'] and entry['site'] == stage['site']


def _destination(stage, name):
    if name == stage['root'] and name:
        return ''
    _require(isinstance(name,str) and name in stage['places'] and stage['places'][name]['at']==stage['at'])
    return name


def _advance(stage, now, revision):
    """Advance only on M9 simulation time. No read clock, background write
    or speculative dialogue. Replaying a verified prefix yields the same
    positions and observations even on a machine with a different clock.
    """
    _require(type(now) is int and now >= stage['now'])
    stage['now'] = now
    for name, task in list(stage['pending'].items()):
        if task['until'] > now:
            continue
        del stage['pending'][name]
        person = stage['people'][name]
        # An interruption or changed incident supersedes the old task.
        if (person['at'], person['site']) != (task['at'], task['site']):
            continue
        target = task['target']
        if task['kind']=='visit':
            person['site'] = task['origin']
        else:
            event = stage['events'][target]
            if event['closed'] or event['revision'] != task['version']:
                continue
            # The resident inspected the scene. No solution, economic
            # receipt, truth of a rumour or player's knowledge is implied.
            event['last_check'] = (name, task['until'])
        person.update(activity=(task['kind'],target), revision=revision)


def _follow(stage, name, plan, prose, revision):
    """A visible person chose one bounded errand. Never an arbitrary future
    action, future prose, or an order from the player's own action list.
    """
    person = stage['people'].get(name)
    _require(person and _visible(person,stage) and name not in stage['pending'])
    _require(isinstance(plan,list) and len(plan)==2)
    target, minutes = plan
    _require(isinstance(target,str) and type(minutes) is int and 1<=minutes<=1440)
    evidence = _excerpt(prose,name)
    _excerpt(prose,target)
    origin = stage['site']
    event = stage['events'].get(target)
    if event:
        _require(_visible(event,stage) and not event['closed'])
        _require(event.get('last_check',(None,))[0] != name)
        kind = 'inspect'
    else:
        dest = _destination(stage,target)
        _require(dest != origin)
        person['site'] = dest
        kind = 'visit'
    person.pop('activity', None)
    person.pop('activity_seen', None)
    person.update(latest=evidence,revision=revision)
    stage['pending'][name] = dict(at=stage['at'], site=person['site'], origin=origin,
                                 kind=kind, target=target, until=stage['now']+minutes,
                                 version=event['revision'] if event else None)


# An explicit player cue cannot introduce a reply assigned to somebody
# else. Anchor at a clause boundary so “她对你说” remains NPC speech.
_PLAYER_CUE = re.compile(r'(?:^|[，。！？；\n])\s*[你我](?:又|接着|继续)?(?:说|问|回?答)道?\s*[:：]\s*$')


def _quotations(prose, *, split=False, player_speaks=False):
    if split and re.search(r'[「」“”『』]|"[^"\n]*"',_QUOTE.sub('',prose)):
        raise ValueError('unverified_dialogue')
    lines=[]
    end=0
    for m in _QUOTE.finditer(prose):
        if split and (lines or not player_speaks) and _PLAYER_CUE.search(prose[end:m.start()]):
            raise ValueError('unverified_dialogue')
        lines.append(next(v for v in m.groups() if v is not None))
        end=m.end()
    return lines


def _voice_lines(quotes, value, used, limit=2000):
    """Resolve only ordered, explicitly listed quotations. No inferred gaps."""
    ids = value if isinstance(value, list) else [value]
    if not ids or len(ids)>len(quotes):
        raise ValueError('unverified_dialogue')
    lines=[]
    previous=0
    for n in ids:
        if type(n) is not int or not previous<n<=len(quotes) or n in used or not quotes[n-1].strip():
            raise ValueError('unverified_dialogue')
        used.add(n)
        previous=n
        lines.append(quotes[n-1])
    if len('\n'.join(lines))>limit:
        raise ValueError('unverified_dialogue')
    return lines


def verify_voice_parts(prose, player, actions, parts, extra, patch):
    """Rebind a split reply to its one settled speech, on preview and replay."""
    if not isinstance(prose,str) or not isinstance(parts,dict) or not parts:
        raise ValueError('unverified_dialogue')
    used=set()
    own=actions[player]
    quotes=_quotations(prose,split=True,player_speaks=own.get('kind')=='say')
    if own.get('kind')=='say':
        if not quotes or quotes[0]!=own.get('text'):
            raise ValueError('unverified_dialogue')
        used.add(1)
    audible={a:act for a,act in actions.items() if a!=player and act.get('kind')=='say'
             and player in act.get('targets',[])}
    for aid,ids in parts.items():
        act=audible.pop(aid,None)
        if (not act or act['targets']!=[player] or not isinstance(ids,list) or len(ids)<2
                or own.get('kind')=='say' and aid not in own.get('targets',[])):
            raise ValueError('unverified_dialogue')
        if '\n'.join(_voice_lines(quotes,ids,used))!=act.get('text'):
            raise ValueError('unverified_dialogue')
    # Two people can say the same words. Reserve actual local indices
    # before matching the remaining single-quote receipts by text.
    if not isinstance(patch,dict) or not isinstance(patch.get('lines',{}),dict):
        raise ValueError('unverified_dialogue')
    local=[]
    for ids in patch.get('lines',{}).values():
        local.extend(_voice_lines(quotes,ids,used))
    if local!=extra:
        raise ValueError('unverified_dialogue')
    remaining=[line for i,line in enumerate(quotes,1) if i not in used]
    if sorted(remaining)!=sorted(act['text'] for act in audible.values()):
        raise ValueError('unverified_dialogue')


def check_presence(stage, prose):
    """Only guard explicit direct scene attribution. An absent name may
    occur in testimony, as the object of a search or in a recollection.
    Do not promote a past name to a physically present speaker.
    """
    if not stage or not stage.get('people') or not isinstance(prose,str):
        return
    bare = _QUOTE.sub('\n',prose)
    for name, person in stage['people'].items():
        if _visible(person,stage) or name not in bare:
            continue
        # Subject at a clause boundary. Leave indirect references such
        # as "地上有纪禾的脚印" alone; never synthesize alternative prose.
        if re.search(r'(?:^|[，。！？；：\n])\s*'+re.escape(name)+r'(?!的|不在)', bare):
            raise ValueError('invalid_continuity')


def _apply(stage, envelope, prose, revision):
    """Validate and fold a small, ordered change set. Stage is throwaway."""
    _require(isinstance(envelope,dict) and set(envelope)=={'schema','at','actions','patch'}
             and envelope['schema'] in (_LEGACY,_SCHEMA) and stage['at'] and envelope['at']==stage['at'])
    actions, patch = envelope['actions'], envelope['patch']
    _require(isinstance(actions,list) and len(actions)<=4 and isinstance(patch,dict)
             and not set(patch)-set(_FIELDS)-{'lines','leave','follow'} and (actions or patch))
    _require(envelope['schema']==_SCHEMA or 'follow' not in patch)
    people, places, events = stage['people'],stage['places'],stage['events']
    player_line = None
    listener = None
    used = set()
    # Operations can target only things discovered in earlier turns.
    for i, step in enumerate(actions):
        _require(isinstance(step,list) and len(step) in (2,3) and all(isinstance(x,str) for x in step))
        kind, name = step[:2]
        _require((kind,name) not in used and len(step)==(3 if kind in ('ask','meet') else 2))
        used.add((kind,name))
        _excerpt(prose, name)
        if kind=='visit':
            dest = _destination(stage,name)
            _require(dest != stage['site'])
            stage['site'] = dest
        elif kind=='discover':
            _require(envelope['schema']==_SCHEMA and i==0 and _fresh(stage,name)
                     and isinstance(patch.get('places'),list) and name in patch['places'])
            stage['site'] = name
        elif kind=='inspect':
            _require(name in events and not events[name]['closed'] and _visible(events[name], stage))
        elif kind in ('ask','meet'):
            _require(i==len(actions)-1)
            if kind=='meet':
                _require(envelope['schema']==_SCHEMA and _fresh(stage,name)
                         and isinstance(patch.get('people'),list) and name in patch['people'])
            else:
                _require(name in people and _visible(people[name],stage))
            player_line = step[2]
            _require(0<len(player_line.strip())<=500 and all(ord(c)>=32 or c in '\n\t\r' for c in player_line))
            listener = name
        else:
            raise ValueError('invalid_continuity')

    if envelope['schema']==_SCHEMA:
        check_presence(stage,prose)
    seen = set()
    for field in _FIELDS:
        values = patch.get(field, [])
        _require(isinstance(values,list) and len(values)<=4)
        for name in values:
            _require(isinstance(name,str) and _NAME.fullmatch(name) and name==name.strip()
                     and name not in seen and len(seen)<10)
            seen.add(name)
            evidence = _excerpt(prose, name)
            if field in ('advance','close'):
                _require(name in events and not events[name]['closed'] and _visible(events[name],stage))
                events[name].update(latest=evidence, revision=revision, closed=field=='close')
                events[name].pop('last_check',None)
                for who,task in list(stage['pending'].items()):
                    if task['kind']=='inspect' and task['target']==name:
                        del stage['pending'][who]
                continue
            _require(name not in stage['reserved'] and name not in people and name not in places and name not in events)
            row = dict(at=stage['at'], site=stage['site'], first=evidence, revision=revision)
            if field=='people':
                people[name] = row
            elif field=='places':
                places[name] = row
            else:
                events[name] = dict(row, closed=False, latest=evidence)

    lines, leave = patch.get('lines',{}), patch.get('leave',{})
    _require(isinstance(lines,dict) and len(lines)<=4 and isinstance(leave,dict) and len(leave)<=4)
    quotes=_quotations(prose,split=any(isinstance(x,list) for x in lines.values()),player_speaks=player_line is not None)
    spoken, indices = [], set()
    if player_line is not None:
        # A first acquaintance exists only if both the story and the
        # validated patch actually introduced the addressed person.
        _require(listener in people and _visible(people[listener],stage))
        people[listener].update(heard=player_line,revision=revision)
        people[listener].pop('said',None)
        _require(quotes and quotes[0]==player_line)
        indices.add(1)
        spoken.append(player_line)
    for name, n in lines.items():
        _require(name in people and _visible(people[name],stage) and not (listener and listener!=name))
        _require(type(n) is int or envelope['schema']==_SCHEMA and isinstance(n,list) and len(n)>=2)
        parts=_voice_lines(quotes,n,indices)
        reply='\n'.join(parts)
        _require(len(reply.strip())<=1000)
        spoken.extend(parts)
        if listener != name:
            people[name].pop('heard',None)
        people[name].update(said=parts if len(parts)>1 else parts[0],latest=_excerpt(prose,name),revision=revision)
        # A committed response, never a read or failed draft, ends the
        # reunion cue. This flag exists only in the replayed projection.
        if 'activity' in people[name]:
            people[name]['activity_seen']=True
    for name, to in leave.items():
        _require(name in people and _visible(people[name],stage))
        dest = _destination(stage,to)
        _require(dest!=stage['site'])
        _excerpt(prose,to)
        stage['pending'].pop(name,None)
        people[name].pop('activity',None)
        people[name].pop('activity_seen',None)
        people[name].update(site=dest, latest=_excerpt(prose,name), revision=revision)
    follow = patch.get('follow',{})
    _require(isinstance(follow,dict) and len(follow)<=4 and not set(follow).intersection(leave))
    for name, plan in follow.items():
        _follow(stage,name,plan,prose,revision)
    _require(actions or seen or spoken or leave or follow)
    return spoken


def project(rows, player, at, now=None, *, query=''):
    """Only this viewer's accepted scenes. Leaving the parent place ends a visit."""
    root = rows[0]
    locations = (root.get('world') or {}).get('places', {})
    reserved = {obj.get('label') for obj in locations.values()}
    reserved.update(a.get('name') for a in root.get('actors',{}).values())
    reserved.update(root.get('actors',{}))
    reserved.update(locations)
    stage = {'at':None,'root':None,'site':'','people':{},'events':{},'places':{},
             'reserved':reserved, 'revision':len(rows), 'pending':{}, 'now':0}
    def arrive(place):
        if stage['at']!=place:
            stage.update(at=place,site='',root=locations.get(place,{}).get('label'))
    for seq, row in enumerate(rows,1):
        if row.get('kind')=='actor_spawn':
            person = row['spawn']
            reserved.update((person['id'],person['profile']['name']))
        if row.get('kind')!='batch':
            continue
        _advance(stage,row['time'],seq)
        arrive(_place(row.get('world') or {},player))
        scene = row.get('native_scene') or {}
        if scene.get('player')==player and 'continuity' in scene:
            _apply(stage,scene['continuity'],scene['prose'],seq)
            # The final site is the site of the verified exchange, including
            # a visit followed by a question. Never infer it from the prose
            # or from the resident's current address after a move.
            site=stage['site'] or stage['root']
            if query and site and site in query:
                stage.setdefault('mentioned_sites',{})[seq]=site
    if now is not None:
        _advance(stage,now,len(rows)+1)
    arrive(at)
    return stage


def stationary_inspection(steps, site):
    # A single observation changes neither location nor addressee. The full
    # event identity, visibility and open state are checked by _apply.
    return (not site and isinstance(steps,list) and len(steps)==1
            and isinstance(steps[0],list) and len(steps[0])==2 and steps[0][0]=='inspect')


def visible(stage, query='', actions=(), *, directed=False):
    """Bound the writing view independently from the complete local index."""
    if not stage or not stage['at']:
        return {}
    # Include the actual listener at the final destination, even if the
    # player last visited many chapters ago.
    for step in actions:
        if step[0] in ('visit','discover'):
            stage={**stage,'site':'' if step[1]==stage['root'] else step[1]}
    def pick(rows, pred):
        candidates = [(n,r) for n,r in rows.items() if pred(r)]
        return sorted(candidates,key=lambda x:(x[0] in query,x[1]['revision']),reverse=True)[:8]
    here = lambda r:_visible(r,stage)
    sites = pick(stage['places'],lambda r:r['at']==stage['at'])
    residents = pick(stage['people'],here)
    # A closure matters immediately and when revisited by name. Old
    # closures must not crowd still-open incidents out of the limited view.
    incidents = pick({n:r for n,r in stage['events'].items()
                      if not r['closed'] or r['revision']==stage['revision'] or n in query},here)
    # Only someone the reader can encounter now may reveal an earlier
    # errand. There is no map of absentees, timers or remote inspections.
    def cue(row,kind):
        activity=row.get('activity')
        if not activity or activity[0]!=kind:return False
        if activity[1] in query:return True
        if row.get('activity_seen'):return False
        return kind=='visit' or 'last_check' in stage['events'][activity[1]]
    returns = {n:r['activity'][1] for n,r in residents if cue(r,'visit')}
    checked = {n:r['activity'][1] for n,r in residents if cue(r,'inspect')}
    working = {n:stage['pending'][n]['target'] for n,r in residents
               if n in stage['pending'] and stage['pending'][n]['kind']=='inspect'}
    absent = [n for n,r in stage['people'].items() if n in query and not here(r)][:4]
    target = actions[-1][1] if actions and actions[-1][0] in ('ask','meet') else None
    # A name is visible, but its discovery clause can contain a thought or
    # a private action. Keep prose excerpts in the reader's narrative only.
    directed = directed or target is not None
    def shared(n,r):
        lines=[r['heard']] if 'heard' in r else []
        if 'said' in r:
            lines.extend(r['said'] if isinstance(r['said'],list) else [r['said']])
        if directed:
            return lines if n==target else []
        return [r['first']]+(lines if n in query else [])
    def describe(rows,field):
        if directed:return [n for n,r in rows]
        return {n:r[field] for n,r in rows}
    view = {'脚下':stage['site'], '眼前未见':absent, '本地去处':describe(sites,'first'),
            '相识':{n:shared(n,r) for n,r in residents},
            '去过已回':returns, '正在查看':working, '此前查过':checked,
            '未完':describe(((n,r) for n,r in incidents if not r['closed']),'latest'),
            '已结束':describe(((n,r) for n,r in incidents if r['closed']),'latest')}
    return {k:v for k,v in view.items() if v}


_FOLLOWUP = r'(?:继续问|接着问|再问|追问)'
_TURN_TO = re.compile(r'^(?:我)?(?:(?:'+_FOLLOWUP+r'|请问|询问|问问|问)([^，,：:「“『\n]{2,32})|(?:对|跟|向)([^，,：:「“『\n]{2,32})(?P<verb>说|问))(?:[，,：:]|(?=[「“『]))\s*(?P<line>.+)$',re.S)
_NEAR = re.compile(r'^(?:我)?(?:去|到|走到|前往)附近的?([^，,；;。！？\n]{2,32})(?=[，,；;。！]|$)')


def addressed(words):
    """Explicitly addressed words, without inventing a recipient or a reply."""
    match = _TURN_TO.fullmatch(words.strip())
    if not match:
        return None
    name = (match[1] or match[2]).strip()
    words = match['line'].strip()
    if _QUOTE.fullmatch(words):
        words = words[1:-1]
    if not _NAME.fullmatch(name) or not words or name in ('各位','大家','所有人','两位','三位'):
        return None
    return name,words


def question_text(words):
    match=_TURN_TO.fullmatch(words.strip())
    return match['line'].strip() if match and match['verb']!='说' else None


def punctuated_question(words, said):
    # Only an unquoted, explicitly named question may acquire a final
    # question mark. Fixed speech and quoted instructions stay literal.
    original=question_text(words)
    return bool(original and original[-1].isalnum() and said in (original+'？',original+'?'))


def _fresh(stage, name):
    protected = set(stage['reserved']) | set(stage['events']) | set(stage['places']) | set(stage['people'])
    return not any(label and (label==name or len(label)>1 and label in name) for label in protected)


def player_steps(stage, words, *, prose=None):
    """Resolve only named, explicit, local moves. Never infer a route from a
    passing mention or let the writer select a second player action.
    """
    if not stage or not stage['at']:
        return []
    remaining, actions, site = words.strip(), [], stage['site']
    targets = {'visit':set(stage['places'])|{stage['root']},'inspect':stage['events'],'ask':stage['people']}
    while remaining:
        if remaining.startswith('我'):
            remaining=remaining[1:].lstrip()
        speech=addressed(remaining)
        if speech:
            name,text=speech
            # A local question is represented by a host step, not a M9
            # say action. Bind the same narrow punctuation allowance to
            # quote one, without letting prose pick a person or a route.
            first=_QUOTE.search(prose) if isinstance(prose,str) else None
            if first:
                said=next(x for x in first.groups() if x is not None)
                if punctuated_question(remaining,said):
                    text=said
            _require(len(actions)<4)
            if name in stage['people']:
                person=stage['people'][name]
                _require(person['at']==stage['at'] and person['site']==site)
                return actions+[['ask',name,text]]
            # A follow-up cannot introduce an imaginary new acquaintance.
            if not re.match(_FOLLOWUP,remaining) and _fresh(stage,name):
                return actions+[['meet',name,text]]
            _require(not actions)
            return []
        nearby = _NEAR.match(remaining)
        if not actions and nearby:
            name=nearby[1].strip()
            if name in stage['places']:
                remaining='去'+name+remaining[nearby.end():]
            elif _NAME.fullmatch(name) and _fresh(stage,name):
                actions.append(['discover',name])
                site=name
                remaining=remaining[nearby.end():]
                sep=_SPLIT.match(remaining)
                remaining=remaining[sep.end():].strip() if sep else remaining.rstrip('！').strip()
                continue
        match = next(((kind,prefix,name) for kind,verbs in _COMMANDS.items()
                      for prefix in verbs for name in sorted(filter(None,targets[kind]),key=len,reverse=True)
                      if remaining.startswith(prefix+name)), None)
        if not match:
            if actions:
                raise ValueError('invalid_continuity')
            return []
        kind,prefix,name = match
        _require(len(actions)<4 and not any(a[:2]==[kind,name] for a in actions))
        remaining = remaining[len(prefix+name):].strip()
        if kind=='visit':
            _require(name==stage['root'] or stage['places'][name]['at']==stage['at'])
            dest = '' if name==stage['root'] else name
            _require(dest!=site)
            site = dest
        else:
            entry = targets[kind][name]
            _require(entry['at']==stage['at'] and entry['site']==site and not entry.get('closed'))
        if kind=='ask':
            if prefix in ('对','向','跟'):
                if not remaining.startswith(('说','问')):
                    _require(not actions)
                    return []
                remaining = remaining[1:]
            text = remaining.lstrip(' ，,：:').strip()
            if _QUOTE.fullmatch(text):
                text = text[1:-1]
            _require(0<len(text.strip())<=500)
            return actions+[[kind,name,text]]
        if remaining and remaining not in ('。','！','!'):
            separator = _SPLIT.match(remaining)
            if not separator:
                if not actions:
                    return []
                raise ValueError('invalid_continuity')
            remaining = remaining[separator.end():].strip()
        else:
            remaining = ''
        actions.append([kind,name])
    return actions


def envelope(stage, actions, patch):
    if not (stage and stage.get('at')):
        raise ValueError('invalid_continuity')
    return {'schema':_SCHEMA, 'at':stage['at'], 'actions':actions, 'patch':patch}


def verify(stage, record, prose, action):
    """Bind local actions to the real M9 time event, without economic rights."""
    _require(isinstance(record,dict) and isinstance(prose,str) and isinstance(action,dict))
    _require(action.get('kind')!='move' and (not record.get('actions') or action=={'kind':'wait'}))
    lines = _apply(deepcopy(stage),record,prose,stage['revision']+1)
    if action.get('kind')=='say':
        _require(not lines)
    return lines


def settled_lines(meta, prior, event, player):
    record = meta['continuity']
    action = next(r['action'] for r in event['results'] if r['actor']==player)
    at = _place(event.get('world') or {},player)
    _require(at is not None)
    stage = project(prior,player,at,event['time'])
    return verify(stage,record,meta['prose'],action)

def decision_steps(chapter, player):
    """Only witnessed leads in this player's last accepted scene.

    None means no native chapter. An empty list means a quiet ending.
    A route someone just took outranks an incidental landmark, even if the
    route was discovered long ago. Do not turn quoted rumours into actions.
    """
    if not chapter or chapter.get('player')!=player or chapter.get('schema')!='tw.native-scene/1':
        return None
    local=chapter.get('continuity') or {}
    patch=local.get('patch') or {}
    done={tuple(step[:2]) for step in local.get('actions',[])}
    incidents=patch.get('open',[])+patch.get('advance',[])
    sites=patch.get('places',[])
    targets=[target for target,_ in patch.get('follow',{}).values()]
    routes=list(patch.get('leave',{}).values())+targets
    # One background landmark alone is not a fork.
    if incidents or len(sites)>1:
        routes.extend(sites)
    steps=[('inspect',name) for name in incidents+targets]+[('visit',name) for name in routes]
    return [step for step in dict.fromkeys(steps) if step not in done]


def options(stage, leads=None):
    """Reader choices are re-derived at the current revision. No extra cards."""
    if not stage['at']:
        return []
    rows = [(r['revision'],'inspect',n,'查看'+n) for n,r in stage['events'].items()
            if not r['closed'] and _visible(r,stage)]
    rows.extend((r['revision'],'visit',n,'去'+n) for n,r in stage['places'].items()
                if r['at']==stage['at'] and n!=stage['site'])
    if stage['site'] and stage['root']:
        rows.append((-1,'visit',stage['root'],'回到'+stage['root']))
    rows.sort(key=lambda r:(r[0],r[1]=='inspect'),reverse=True)
    # Never lose the witnessed exit to an arbitrary pre-ranking cutoff.
    # Retain the previous shortlist, the way back, and the few current leads.
    fresh=set(leads or ())
    return [(kind,name,label) for i,(rev,kind,name,label) in enumerate(rows)
            if i<3 or rev==-1 or (kind,name) in fresh]


def reader_stage(kernel, player, at):
    """The verified log tip invalidates this read-only menu cache on any write."""
    tip = tuple(kernel.db.execute('SELECT seq,hash FROM log ORDER BY seq DESC LIMIT 1').fetchone())
    key = player,at,tip
    old = getattr(kernel,'_reader_stage',None)
    if old and old[0]==key:
        return old[1]
    stage = project(kernel.records(),player,at)
    kernel._reader_stage = key,stage
    return stage
