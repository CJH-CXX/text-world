"""Bounded, read-only native narrative memory selection.

Only committed actor-visible material enters narrator history. Actor memory
remains owner-scoped; lexical relevance is not semantic truth or a privacy
proof against paraphrases. The kernel's complete immutable fact index still
validates proposed additions, including facts not selected for the prompt.
"""
import json,re
from copy import deepcopy
from .native_continuity import _QUOTE, addressed

RECENT_SCENES=2

_HAN=re.compile(r'[\u3400-\u9fff]+')
_WORD=re.compile(r'[A-Za-z0-9_]+')
_MARKER=re.compile(r'[A-Z][A-Z0-9_]{10,}')
_IGNORED={'你说','他说','她说','觉得','这个','那个','什么','现在','今天','之前','这里','已经','继续','我们','没有','可以','不是','一句','一会','什么事'}
_HISTORY_SKIP={'opening','wait','observation','private_belief','private_thought','thought','inner_state','known_history','known_context','known_observation'}

def _json(v):
    return json.dumps(v,ensure_ascii=False,separators=(',',':'),sort_keys=True,default=str)

def terms(query):
    text=str(query or '')[:1800].lower()
    out={x for x in _WORD.findall(text) if len(x)>=2}
    for run in _HAN.findall(text):
        for n in (2,3):
            out.update(run[i:i+n] for i in range(len(run)-n+1))
    return out-_IGNORED

def _score(text,tokens):
    s=str(text).lower()
    return sum((3 if len(x)>2 else 1) for x in tokens if x in s)

def _excerpt(text,tokens,limit):
    if len(text)<=limit:return text
    # Preserve earlier topic-bearing passage, rather than always using tail.
    hits=[(text.lower().find(x),len(x)) for x in tokens if text.lower().find(x)>=0]
    at=max(hits,key=lambda p:(p[1],-p[0]))[0] if hits else max(0,len(text)-limit)
    lo=max(0,min(len(text)-limit,at-limit//4))
    return ('…' if lo else '')+text[lo:lo+limit]+('…' if lo+limit<len(text) else '')

def select_established(established,query,*,max_chars=10000,max_values=48):
    """Prioritize all old AND new facts by topic, then recency. Full mapping
    remains separate for immutable conflict checks; omission != undefined."""
    tokens=terms(query)
    items=list(established.items())
    order=sorted(range(len(items)),key=lambda i:(_score(items[i][0]+' '+_json(items[i][1]),tokens),items[i][0].startswith('world.'),i),reverse=True)
    picked={};used=2
    for i in order:
        key,value=items[i];cost=len(_json({key:value}))+1
        if len(picked)>=max_values:break
        if used+cost>max_chars:continue
        picked[key]=deepcopy(value);used+=cost
    return picked,{'known_count':len(items),'included_count':len(picked),'omitted_count':len(items)-len(picked),
                   'omitted_are_not_undefined':True}

def typed_memory(rows,player):
    """Only previously committed native fields, separated by scope and class."""
    status={};subjective={};established={}
    for seq,row in enumerate(rows,1):
        meta=row.get('native_scene')
        if not isinstance(meta,dict) or meta.get('schema')!='tw.native-scene/1' or meta.get('player')!=player:continue
        for f in meta.get('new_facts',[]):
            if not isinstance(f,dict):continue
            key=f.get('key');category=f.get('category')
            if not isinstance(key,str):continue
            item={'key':key,'category':category,'value':deepcopy(f.get('value')),'revision':seq}
            if category=='established':
                established[key]=item['value'];status.pop(key,None)
            elif category in ('unknown','undefined') and key not in established:
                status[key]=item
            elif category=='subjective' and isinstance(f.get('actor'),str) and f['actor']!=player:
                item['actor']=f['actor'];subjective.setdefault(f['actor'],{})[key]=item
    return {'established':established,'status':list(status.values()),
            'subjective':{actor:list(values.values()) for actor,values in subjective.items()}}

def select_status(status,query,limit=16):
    tokens=terms(query)
    return sorted((deepcopy(x) for x in status),key=lambda x:(_score(x['key'],tokens),x['revision']),reverse=True)[:limit]

def _shared_lines(meta,player,audience):
    """Only replay words every current listener said or heard. A chapter can
    also contain another conversation, the reader's thoughts or a scene away.
    Use the same quotation numbering as the verified local scene.
    """
    local=meta.get('continuity') or {}
    lines=[]
    for step in local.get('actions',[]):
        if step[0] in ('ask','meet') and audience=={step[1]}:
            lines.append(step[2])
    indices=set()
    for name,value in (local.get('patch') or {}).get('lines',{}).items():
        if audience=={name}:
            indices.update(value if isinstance(value,list) else [value])
    if indices:
        for i,match in enumerate(_QUOTE.finditer(meta['prose']),1):
            if i in indices:
                lines.append(next(x for x in match.groups() if x is not None))
    for receipt in meta.get('claims',[]):
        act=receipt.get('action',{})
        if act.get('kind')!='say' or receipt.get('status')!='accepted':continue
        parties=set(act['targets'])|{receipt['actor']}
        if player in parties and audience<=parties:
            parts=(meta.get('voice_parts') or {}).get(receipt['actor'])
            if not parts:
                lines.append(act['text'])
            else:
                ids=set(parts)
                lines.extend(next(x for x in match.groups() if x is not None)
                             for i,match in enumerate(_QUOTE.finditer(meta['prose']),1) if i in ids)
    return ''.join('「'+line+'」' for line in lines)


def recall_topic(public,query):
    """The addressee and route select a scope, not a topic."""
    steps=public.get('local_steps') or []
    if steps and steps[-1][0] in ('ask','meet'):
        return steps[-1][2]
    if public.get('focus_targets'):
        speech=addressed(query)
        if speech:return speech[1]
    return query


def focus_history(public,rows,player,stage=None):
    """Rerank from the whole log. Dropping a recent private exchange must not
    crowd out an older, relevant exchange with the current addressee."""
    steps=public.get('local_steps') or []
    audience=set(public.get('focus_targets') or [])
    sites={}
    if steps and steps[-1][0] in ('ask','meet'):
        audience={steps[-1][1]}
        sites=(stage or {}).get('mentioned_sites',{})
    if not audience:return
    query=recall_topic(public,public.get('player_input',''))
    selected=scene_memory(rows,player,query,audience=audience,sites=sites)
    for k in ('recent_scenes','relevant_scenes'):
        public[k]=selected[k]


def scene_memory(rows,player,query,visible_facts=(),*,audience=None,sites=None):
    """Select narrator-only scene excerpts and actual legacy actor facts across
    the full verified chronicle. No event bodies, hidden queues or profiles."""
    tokens=terms(query);scenes={};native_seqs=set()
    for seq,row in enumerate(rows,1):
        meta=row.get('native_scene')
        if not isinstance(meta,dict) or meta.get('schema')!='tw.native-scene/1' or meta.get('player')!=player:continue
        prose=meta.get('prose')
        if isinstance(prose,str) and prose.strip():
            native_seqs.add(seq)
            if audience:
                prose=_shared_lines(meta,player,audience)
                if not prose:continue
                if sites and seq in sites and sites[seq] in query:
                    prose=sites[seq]+' '+prose
            # Deduplicate before taking the top six, not after a repeated
            # answer has already displaced every distinct conversation.
            scenes[prose]=seq
    # Use the same window as the writer. Filtering by listener must not turn
    # a months-old conversation into the preceding paragraph.
    cutoff=len(rows)-RECENT_SCENES
    recent=sorted((seq,text) for text,seq in scenes.items() if seq>cutoff)
    ranked=sorted(((_score(text,tokens),seq,text) for text,seq in scenes.items() if seq<=cutoff),reverse=True)
    earlier=[(seq,text) for score,seq,text in ranked[:6] if score]
    # Legacy material comes exclusively from trusted actor-visible collector.
    past=[]
    for f in visible_facts:
        if not isinstance(f,dict) or f.get('seq') in native_seqs or f.get('kind') in _HISTORY_SKIP:continue
        text=f.get('sentence')
        if not isinstance(text,str) or not text.strip():continue
        if isinstance(f.get('quote'),str):text+='「'+f['quote']+'」'
        if type(f.get('seq')) is int and isinstance(f.get('id'),str):
            past.append((f['seq'],f['id'],text))
    relevant=[x for x in past if _score(x[2],tokens)>0]
    relevant=sorted(relevant,key=lambda x:(_score(x[2],tokens),x[0]),reverse=True)[:8]
    # Keep a tiny recent legacy bridge even when entering native mode for the
    # first time. Older relevant material is not cut off by an arbitrary window.
    last=past[-3:]
    picked={x[1]:x for x in relevant+last}
    return {'recent_scenes':[_excerpt(text,tokens,800) for _,text in recent],
            'relevant_scenes':[{'revision':seq,'excerpt':_excerpt(text,tokens,850)} for seq,text in sorted(earlier)],
            'past_visible_events':[{'revision':seq,'ref':rid,'text':_excerpt(text,tokens,450)} for seq,rid,text in sorted(picked.values())],
            'scene_history_scope':'仅供叙述者衔接玩家已见过的过去，不是本轮新事件，也不是所有NPC已经知道的内容。各NPC只用自己的actor记忆和实际可知信息。'}

def actor_recall(packet,owned_memory,subjective=()):
    """Rank only this actor's own committed episodes. Current directed
    question may pick older owned evidence; never use another actor's query."""
    pending=packet.get('pending_speech') or {}
    civ=packet.get('civilization') or {}
    directed=pending.get('text')
    # A direct present question outranks generic daily goals and the last
    # repeated observation; otherwise recent routine speech swamps recall.
    own_query=directed if isinstance(directed,str) and directed.strip() else ' '.join([
            str(civ.get('goals',[]))[:600],str((packet.get('observations') or [])[-1:])[:350]])
    tokens=terms(own_query);by={}
    old=owned_memory.get('episodes',{}) if isinstance(owned_memory,dict) else {}
    for f in list(old.values())+list(packet.get('recall') or [])+list((packet.get('memory_delta') or {}).get('episodes',[])):
        if isinstance(f,dict) and isinstance(f.get('id'),str) and isinstance(f.get('text'),str):
            # Prior full memory has typed revision metadata; do not replace it
            # with an observation lacking metadata. Current packet wins ties.
            prior=by.get(f['id'])
            if prior is None or f.get('revision',0)>=prior.get('revision',0):by[f['id']]=deepcopy(f)
    ordered=sorted(by.values(),key=lambda x:(x.get('revision',0),x.get('time',0),x['id']))
    recent=ordered[-4:];recent_ids={x['id'] for x in recent}
    scored=sorted((x for x in ordered if x['id'] not in recent_ids),key=lambda x:(_score(x['text'],tokens),x.get('revision',0),x['id']),reverse=True)[:8]
    recall=sorted(scored+recent,key=lambda x:(x.get('revision',0),x.get('time',0),x['id']))
    owned=[f for f in subjective if f.get('actor')==packet.get('actor')]
    owned=sorted(owned,key=lambda x:(_score(x['key']+' '+str(x['value']),tokens),x['revision']),reverse=True)[:8]
    return recall,deepcopy(owned)

def _private_strings(packet):
    """Exact local evidence/claims only. Detect long phrases and synthetic/
    opaque markers; cannot prove absence of semantic paraphrase."""
    found=set()
    def add(v):
        if not isinstance(v,str):return
        if len(v)>=8:
            found.add(v);found.update(x.strip() for x in re.split(r'[。！？\n]',v) if len(x.strip())>=8)
            found.update(_MARKER.findall(v))
    def scan(v):
        if isinstance(v,str):add(v)
        elif isinstance(v,dict):
            for x in v.values():scan(x)
        elif isinstance(v,list):
            for x in v:scan(x)
    for f in (packet.get('observations') or [])+(packet.get('recall') or [])+((packet.get('memory_delta') or {}).get('episodes') or []):
        if isinstance(f,dict):add(f.get('text'))
    for belief in (packet.get('memory_delta') or {}).get('beliefs',[]):
        if isinstance(belief,dict):add(belief.get('claim'))
    for belief in (packet.get('beliefs') or {}).values() if isinstance(packet.get('beliefs'),dict) else []:
        if isinstance(belief,dict):add(belief.get('claim'))
    for fact in packet.get('native_subjective_memory',[]):
        if isinstance(fact,dict):add(fact.get('value'))
    private_fields={'private','private_memory','private_notes','hidden','secret','private_beliefs'}
    def inspect(v):
        if isinstance(v,dict):
            for key,x in v.items():
                if key in private_fields:scan(x)
                else:inspect(x)
        elif isinstance(v,list):
            for item in v:inspect(item)
    inspect(packet)
    # Private biography/aspiration may inform that resident's decision but
    # not be narrated as reader knowledge until an actual disclosure.
    profile=packet.get('profile') or {}
    if isinstance(profile,dict):
        for key in ('background','aspirations','creation_details'):
            if key in profile:scan(profile[key])
    return found

def privacy_terms(actors,public,action,protected=()):
    by={actor:_private_strings(packet) for actor,packet in actors.items()}
    own={actor:_json(packet) for actor,packet in actors.items()}
    absolute={x for x in protected if isinstance(x,str) and len(x)>=4}
    reader_known=_json({'public':public,'action':action})
    reader_hidden={x for ts in by.values() for x in ts if x not in reader_known}|absolute
    # Other actor cannot consume a fact just because narrator can read it.
    foreign={a:({x for actor,ts in by.items() if actor!=a for x in ts}|absolute)-{x for x in ({x for ts in by.values() for x in ts}|absolute) if x in own[a]}
             for a in actors}
    return {'reader_hidden':reader_hidden,'foreign':foreign,'by_actor':by,'absolute':absolute}

