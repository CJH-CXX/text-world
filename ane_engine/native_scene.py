"""Experimental model-first scene proposals. No world writes, no automatic retries.

Only the caller's actual kernel callback may settle accepted actor actions and
new facts. A candidate's prose is expressly NOT committed or publishable.
"""
from copy import deepcopy
import json,re,math
from .presentation import safe_error
from .native_memory import select_established,privacy_terms

from .native_writer import CORE_PROMPT, WritingReply, bind_voices
_VERSION='tw.ane.native_scene/1'
_KEY=re.compile(r'[\w.-]{1,100}\Z',re.UNICODE)
_CATEGORIES={'established','subjective','unknown','undefined'}
_SENSITIVE={'api_key','apikey','authorization','password','access_token','secret','credentials','key','token'}
_PRIVATE_FIELDS={'private','private_memory','private_notes','hidden','secret','private_beliefs'}
def _js(v):
    return json.dumps(v,ensure_ascii=False,separators=(',',':'),sort_keys=True,allow_nan=False)
def _atom(v,depth=0):
    if depth>7:raise ValueError('depth_limit')
    if type(v) is float and not math.isfinite(v):raise ValueError('nonfinite')
    if v is None or type(v) in (bool,int,float):return v
    if isinstance(v,str):
        if len(v)>12000:raise ValueError('string_limit')
        if any(ord(c)<32 and c not in '\n\r\t' for c in v):raise ValueError('control_character')
        return v
    if isinstance(v,list):
        if len(v)>100:raise ValueError('list_limit')
        return [_atom(x,depth+1) for x in v]
    if isinstance(v,dict):
        if len(v)>100 or any(not isinstance(k,str) or not k or len(k)>100 for k in v):raise ValueError('map_limit')
        return {k:_atom(x,depth+1) for k,x in v.items()}
    raise ValueError('not_json')
def _compact(v,depth=0):
    """Bound model packet, prioritizing recent list entries, never include credentials."""
    if depth>6:return None
    if v is None or type(v) in (bool,int,float):return v
    if isinstance(v,str):return v[:1000]
    if isinstance(v,list):return [_compact(x,depth+1) for x in v[-12:]]
    if isinstance(v,dict):
        return {k:_compact(x,depth+1) for k,x in list(v.items())[:36]
                if isinstance(k,str) and k.lower() not in _SENSITIVE}
    return None

def _prepare(context,action):
    if not isinstance(context,dict) or not isinstance(action,dict):raise ValueError('invalid_context')
    player=context.get('player');actors=context.get('actors',{});public=context.get('public',{});established=context.get('established_facts',{})
    if not isinstance(player,str) or not _KEY.fullmatch(player) or not isinstance(actors,dict) or len(actors)>12 or not isinstance(public,dict) or not isinstance(established,dict):raise ValueError('invalid_context')
    if any(not isinstance(k,str) or not _KEY.fullmatch(k) or not isinstance(v,dict) for k,v in actors.items()):raise ValueError('invalid_actor_packet')
    if any(not isinstance(k,str) or not _KEY.fullmatch(k) for k in established):raise ValueError('invalid_established_key')
    fixed=_atom(action)
    if not isinstance(fixed.get('kind'),str) or not _KEY.fullmatch(fixed['kind']):raise ValueError('invalid_player_action')
    # Full source map remains local for the immutable validator. Prompt
    # selection searches all prior facts, not the first/last N dictionary keys.
    public_raw=public
    public=_compact(public)
    # The validator retains the original packet, including ownership of
    # evidence. Skip unrelated biographies, system instructions, production
    # rules and relationship graphs even in the local provider interchange.
    npc={}
    for k,v in actors.items():
        if k==player:continue
        scoped={name:v[name] for name in ('actor','time','pending_speech','if_selected_recipient','recall','evidence_aliases') if name in v}
        for section,fields in (('profile',('name',)),('cognition',('sleeping',)),
                               ('civilization',('drives','inventory','practice_session')),
                               ('world',('nearby','routes','busy'))):
            part=v.get(section)
            if isinstance(part,dict):scoped[section]={f:part[f] for f in fields if f in part}
        npc[k]=_compact(scoped)
        if isinstance(scoped.get('world',{}).get('nearby'),list) and player in v['world']['nearby']:
            # Do not lose a resident's sight of the player in a crowd.
            npc[k]['world']['nearby']=[player]+[a for a in npc[k]['world']['nearby'] if a!=player][:11]
    for aid,scoped in npc.items():
        # "key" in a verified lore record is an identifier rather than an API
        # credential. Keep these explicitly typed owner-local fields intact.
        owned=actors[aid].get('native_subjective_memory')
        if isinstance(owned,list):
            scoped['native_subjective_memory']=[{k:deepcopy(f[k]) for k in ('key','category','value','actor','revision') if k in f}
                                                for f in owned[:8] if isinstance(f,dict) and f.get('actor')==aid]
    statuses=public_raw.get('objective_uncertainty')
    if isinstance(statuses,list):
        public['objective_uncertainty']=[{k:deepcopy(f[k]) for k in ('key','category','value','revision') if k in f}
                                         for f in statuses[:16] if isinstance(f,dict) and f.get('category') in ('unknown','undefined') and f.get('value') is None]
    query=' '.join((str(public_raw.get('player_input',''))[:800],_js(fixed),str(public_raw.get('current_player_state',{}).get('place',''))))
    selected,index=select_established(established,query)
    payload={'schema':_VERSION,'player':player,'action':fixed,'public':public,'actors':npc,
             'established_facts':selected,'established_index':index}
    # Keep due actor packets whole; trim only optional narrator context and
    # reselect lore by relevance if request budget is tight.
    for name in ('past_visible_events','recent_scenes','relevant_scenes'):
        while len(_js(payload))>48000 and isinstance(public.get(name),list) and len(public[name])>1:public[name].pop(0)
    if len(_js(payload))>48000:
        payload['established_facts'],payload['established_index']=select_established(established,query,max_chars=5000,max_values=32)
    if len(_js(payload))>48000:raise ValueError('context_budget')
    protected=context.get('protected_texts',[])
    if not isinstance(protected,(tuple,list)) or len(protected)>128 or any(not isinstance(x,str) for x in protected):raise ValueError('invalid_protected_texts')
    return payload,privacy_terms(actors,public_raw,fixed,protected)

def _result(status,issues=(),*,prose='',actors=None,new_facts=None,assertions=None):
    return {'schema':_VERSION,'status':status,'draft_prose':prose,'actors':actors or {},
            'new_facts':new_facts or [],'assertions':assertions or [],
            'issues':list(issues),'committed':False,'provider_calls':0,'provider_usage':{}}
def _issue(level,code,path,repaired=False):
    return {'level':level,'code':code,'path':path,'repaired':repaired}

# Public diagnostics are deliberately closed vocabulary, without raw field
# names, actor IDs, content, exception strings, packets or provider headers.
_DIAGNOSTIC_CODES=frozenset((
    'invalid_continuity','invalid_token_budget','invalid_context','invalid_actor_packet','invalid_established_key','invalid_player_action','context_budget','invalid_protected_texts',
    'provider_unavailable','provider_incomplete','invalid_json','duplicate_json_key','output_budget','root_shape','depth_limit','nonfinite','string_limit','control_character','list_limit','map_limit','not_json',
    'invalid_envelope','unknown_top_level_fields','invalid_prose','reasoning_not_prose','invalid_actor_map','invalid_actor_action','invalid_actor_decision','unknown_actor','player_intent_modified','foreign_actor_private_memory','actor_action_validator_rejected','missing_actual_npc','private_text_in_public_prose','unverified_dialogue','dialogue_contradiction',
    'invalid_new_facts','invalid_fact_shape','invalid_fact_category_or_key','unknown_subjective_actor','player_belief_invented','objective_fact_has_owner','invalid_or_private_objective_detail','unknown_fact_cannot_assert_value','established_fact_cannot_be_unknown','established_fact_conflict','duplicate_fact_key','invalid_assertions','invalid_assertion','unsupported_assertion','duplicate_assertion',
    'receipt_mismatch','assertion_mismatch','prose_invented_dialogue','prose_missing_dialogue','prose_player_control','prose_major_change','prose_resource_mismatch','prose_balance_mismatch','prose_unsupported_award','lore_mechanical_effect','settlement_rejected','candidate_changed','invalid_selection','ambiguous_recipient','invalid_evidence','stale_revision','invalid_freeform_envelope','unknown_validation_failure',
    'provider_bad_request','provider_auth','provider_balance','provider_forbidden','provider_model_missing','provider_rate_limit','provider_http','provider_timeout','provider_network','provider_budget','provider_empty','provider_truncated','provider_filtered','provider_format','provider_invalid_finish','provider_cancelled','provider_format_or_empty','provider_failure',
))
_STAGES=frozenset(('context','provider','envelope','proposal','actor_coverage','selection','evidence','settlement'))
class NativeValidationError(ValueError):
    def __init__(self,stage,codes,message='native scene rejected; world unchanged'):
        self.diagnostic=native_diagnostic(stage,codes)
        self.reason_code='native_validation_rejected'
        # `message` only comes from local static call sites. Do not pass raw
        # exception messages or validation paths to this constructor.
        super().__init__(message+' ['+','.join(self.diagnostic['codes'])+']')
def native_diagnostic(stage,codes):
    stage=stage if stage in _STAGES else 'proposal'
    safe=[]
    for code in codes:
        code=code if isinstance(code,str) and code in _DIAGNOSTIC_CODES else 'unknown_validation_failure'
        if code not in safe:safe.append(code)
        if len(safe)>=8:break
    return {'stage':stage,'codes':safe or ['unknown_validation_failure']}
_REPAIR_CODES=frozenset(('alias_normalized','empty_optional_defaulted','actor_list_normalized','actor_action_wrapped','zero_arg_action_wrapped','missing_actor_map_defaulted','redundant_player_ignored','missing_beliefs_defaulted','missing_new_facts_defaulted','exact_dialogue_restored','already_established'))
def native_repairs(issues):
    return sorted({r.get('code') for r in issues if isinstance(r,dict) and r.get('repaired') is True and r.get('code') in _REPAIR_CODES})

def proposal_diagnostic(result):
    issues=[x for x in result.get('issues',[]) if isinstance(x,dict) and (x.get('level')=='P0' or x.get('level')=='P1' and not x.get('repaired'))]
    codes=[x.get('code') for x in issues]
    stage='provider' if any(isinstance(code,str) and code.startswith('provider_') for code in codes) else 'proposal'
    return native_diagnostic(stage,codes)
def settlement_diagnostic(exc):
    if isinstance(exc,NativeValidationError):return exc
    # Exact trusted kernel error categories; never export the suffix (e.g.
    # a model's assertion key) or arbitrary exception text.
    raw=str(exc)
    categories=(
      ('invalid_continuity','invalid_continuity','native scene continuity rejected; world unchanged'),
      ('native state assertion mismatch','assertion_mismatch','native state assertion mismatch; world unchanged'),
      ('native scene receipt mismatch','receipt_mismatch','native scene receipt mismatch; world unchanged'),
      ('native prose invented dialogue','prose_invented_dialogue','native prose rejected; world unchanged'),
      ('native prose omitted actual dialogue','prose_missing_dialogue','native prose rejected; world unchanged'),
      ('native prose invents player decision','prose_player_control','native prose rejected; world unchanged'),
      ('native prose claims unsupported realm','prose_major_change','native prose rejected; world unchanged'),
      ('native prose resource claim differs','prose_resource_mismatch','native prose rejected; world unchanged'),
      ('native prose balance differs','prose_balance_mismatch','native prose rejected; world unchanged'),
      ('native prose claims unsupported inventory','prose_unsupported_award','native prose rejected; world unchanged'),
      ('native lore cannot install mechanical effects','lore_mechanical_effect','native prose rejected; world unchanged'),
      ('native fact cannot overwrite canon','established_fact_conflict','native scene rejected; world unchanged'),
      ('native candidate conditions changed','candidate_changed','native scene rejected; world unchanged'),
    )
    for prefix,code,message in categories:
        if raw.startswith(prefix):return NativeValidationError('settlement',[code],message)
    return NativeValidationError('settlement',['settlement_rejected'])
def safe_native_exception(exc):
    # Public pilot callers may serialize only this closed diagnostic.
    return native_diagnostic(exc.diagnostic['stage'],exc.diagnostic['codes']) if isinstance(exc,NativeValidationError) else None

def _unique_object(pairs):
    d={}
    for k,v in pairs:
        if k in d:raise ValueError('duplicate_json_key')
        d[k]=v
    return d

def _object(raw):
    if isinstance(raw,str):
        raw=raw.strip()
        match=re.fullmatch(r'```(?:json)?\s*(.*?)\s*```',raw,re.S|re.I)
        if match:raw=match.group(1)
        if len(raw)>35000:raise ValueError('output_budget')
        try:raw=json.loads(raw,object_pairs_hook=_unique_object)
        except json.JSONDecodeError:raise ValueError('invalid_json') from None
    elif isinstance(raw,dict) and set(raw)<={'content','finish_reason'} and isinstance(raw.get('content'),str):
        if raw.get('finish_reason') not in (None,'stop'):raise ValueError('provider_incomplete')
        body=_object(raw['content'])
        # A compact HTTP response never gets the legacy full packet's
        # authority to choose off-site actions or inject a speaker map.
        if isinstance(raw,WritingReply) and body.get('status') not in ('clarify','unsupported'):
            if 'voices' not in body or 'actors' in body or 'npc_actions' in body:
                raise ValueError('invalid_actor_map')
        return body
    if not isinstance(raw,dict):raise ValueError('root_shape')
    return _atom(raw)

def normalize_scene_fields(raw,issues=None):
    """Canonicalize only syntax, exact aliases, and empty optional arrays.
    Unknown semantic fields, conflicting aliases, invalid types still fail.
    """
    trace=[] if issues is None else issues
    out=deepcopy(raw)
    def repaired(code,path):trace.append(_issue('P1',code,path,True))
    for alias,key in (('narrative','prose'),('npc_actions','actors')):
        if alias in out:
            if key in out:raise ValueError('unknown_top_level_fields')
            out[key]=out.pop(alias);repaired('alias_normalized',key)
    for key in ('new_facts','assertions'):
        if key in out and out[key] is None:out[key]=[];repaired('empty_optional_defaulted',key)
    src=out.get('actors')
    if isinstance(src,list):
        actors={}
        for entry in src:
            if not isinstance(entry,dict) or len(set(entry)&{'id','actor_id'})!=1:raise ValueError('invalid_actor_map')
            e=deepcopy(entry);aid=e.pop('id',None) if 'id' in e else e.pop('actor_id')
            if not isinstance(aid,str) or aid in actors:raise ValueError('invalid_actor_map')
            actors[aid]=e
        out['actors']=src=actors;repaired('actor_list_normalized','actors')
    if isinstance(src,dict):
        for aid,entry in src.items():
            if not isinstance(entry,dict):continue
            if 'action' not in entry and 'kind' in entry:
                # Exact direct action dictionary only; all fields are later
                # passed through the real actor action validator.
                entry={'action':{k:deepcopy(v) for k,v in entry.items() if k!='beliefs'},'beliefs':entry.get('beliefs',[])}
                src[aid]=entry;repaired('actor_action_wrapped','actors')
            if entry.get('action') in ('wait','rest','wake'):
                entry['action']={'kind':entry['action']};repaired('zero_arg_action_wrapped','actors')
            if 'beliefs' in entry and entry['beliefs'] is None:entry['beliefs']=[];repaired('empty_optional_defaulted','actors')
    return out

_QUOTES=re.compile(r'「([^」]*)」|“([^”]*)”|『([^』]*)』|"([^"\n]*)"')
def normalize_visible_dialogue(prose,action,actors,player,issues,extra=()):
    if not isinstance(prose,str):return prose
    # Use only exact declared actions; the kernel subsequently requires each
    # planned action to settle and reruns its immutable receipt/prose guard.
    speeches=[]
    if action.get('kind')=='say':speeches.append((action.get('text'),'你说：'))
    for entry in actors.values():
        act=entry['action']
        if act.get('kind')=='say' and isinstance(act.get('targets'),list) and player in act['targets']:
            speeches.append((act.get('text'),'对方说：'))
    true=[q for q,_ in speeches if isinstance(q,str) and q]+list(extra)
    matches=list(_QUOTES.finditer(prose))
    quoted=[next(v for v in m.groups() if v is not None) for m in matches]
    if any(q not in true for q in quoted):
        # A creative quotation that is not an actual action is still P0.
        issues.append(_issue('P0','unverified_dialogue','prose'))
        return prose
    repaired=False
    # Only exact recognized ASCII quotes are converted; don't touch arbitrary
    # typography or guess missing punctuation within the utterance.
    for m in reversed(matches):
        if m.group(4) is not None:
            prose=prose[:m.start()]+'「'+m.group(4)+'」'+prose[m.end():];repaired=True
    for q,label in speeches:
        if not isinstance(q,str) or not q or q in quoted:continue
        if any(x in q for x in '「」“”『』"'):continue # ambiguous nested quotation
        if label=='对方说：' and re.search(r'(?:没有回答|没有回应|没回答|没回应|没说话|一言不发|沉默不语)',prose):
            issues.append(_issue('P0','dialogue_contradiction','prose'));return prose
        covered=[m.span() for m in _QUOTES.finditer(prose)]
        open_matches=[m for m in re.finditer(re.escape(q),prose)
                      if not any(m.start()<end and m.end()>start for start,end in covered)]
        if len(open_matches)==1:
            m=open_matches[0];prose=prose[:m.start()]+'「'+q+'」'+prose[m.end():]
        elif not open_matches:
            # Preserve prose rather than replace it with a status report.
            # This line is the exact candidate utterance, never a new reply.
            line=label+'「'+q+'」'
            # If the model only quoted the respondent, the player's actual
            # question still precedes that reply in the restored text.
            prose=line+'\n\n'+prose.lstrip() if label=='你说：' and quoted else prose.rstrip()+'\n\n'+line
        else:
            # Multiple unquoted copies cannot be identified uniquely.
            continue
        quoted.append(q);repaired=True
    if repaired:issues.append(_issue('P1','exact_dialogue_restored','prose',True))
    return prose

def validate_proposal(raw,context,*,action,validator=None,voice_parts=None):
    """Classify proposal only; no player/NPC actions or new facts are executed here.

    P0 is a state/agency/privacy/schema violation. P1 optional omissions may
    be repaired locally; unrepairable P1 and any P0 fail closed. P2 is a
    permissible new detail or subjective/unknown distinction: proposal only.
    """
    issues=[]
    def fail(code,path='root',level='P0'):
        issues.append(_issue(level,code,path))
    try:packet,privacy=_prepare(context,action)
    except (ValueError,TypeError,OverflowError,RecursionError):
        return _result('rejected',[_issue('P0','invalid_context','context')])
    try:raw=normalize_scene_fields(bind_voices(_object(raw),context,action),issues)
    except (ValueError,TypeError,OverflowError,RecursionError,KeyError,AttributeError) as exc:
        diagnostic=native_diagnostic('envelope',[str(exc)])
        code=diagnostic['codes'][0]
        return _result('rejected',[_issue('P0',code if code!='unknown_validation_failure' else 'invalid_envelope','root')])
    voice_parts=raw.pop('voice_parts',voice_parts)
    if set(raw)-{'prose','actors','new_facts','assertions','patch'}:
        return _result('rejected',[_issue('P0','unknown_top_level_fields','root')])
    prose=raw.get('prose')
    if not isinstance(prose,str) or not prose.strip() or len(prose)>12000:fail('invalid_prose','prose')
    elif re.search(r'</?(?:think|analysis|reasoning)\b',prose,re.I):fail('reasoning_not_prose','prose')
    actors={};facts=[];assertions=[]
    proposed=raw.get('actors',{})
    if 'actors' not in raw:issues.append(_issue('P1','missing_actor_map_defaulted','actors',True))
    if not isinstance(proposed,dict) or len(proposed)>12:fail('invalid_actor_map','actors')
    else:
        for aid,entry in proposed.items():
            path='actors.'+aid
            if aid==packet['player']:
                if not isinstance(entry,dict) or entry.get('action')!=packet['action'] or entry.get('beliefs',[]):fail('player_intent_modified',path)
                else:issues.append(_issue('P1','redundant_player_ignored',path,True))
                continue
            if aid not in packet['actors']:fail('unknown_actor',path);continue
            if not isinstance(entry,dict) or set(entry)-{'action','beliefs'} or not isinstance(entry.get('action'),dict):fail('invalid_actor_action',path);continue
            actor_action=entry['action'];kind=actor_action.get('kind')
            beliefs=entry.get('beliefs',[])
            if not isinstance(kind,str) or not _KEY.fullmatch(kind) or not isinstance(beliefs,list) or len(beliefs)>12 or any(not isinstance(x,dict) for x in beliefs):fail('invalid_actor_decision',path);continue
            hidden=privacy['foreign'].get(aid,set())|privacy['absolute']
            if any(t in _js(entry) for t in hidden):fail('foreign_actor_private_memory',path);continue
            if 'beliefs' not in entry:issues.append(_issue('P1','missing_beliefs_defaulted',path,True))
            if validator is not None:
                try:valid=validator(aid,deepcopy(actor_action),deepcopy(beliefs)) is True
                except Exception:valid=False
                if not valid:fail('actor_action_validator_rejected',path);continue
            actors[aid]={'action':deepcopy(actor_action),'beliefs':deepcopy(beliefs)}
    # A character may disclose its OWN previously private knowledge via
    # an exact current proposed utterance to the player. It remains testimony,
    # not objective canon. Never allow a protected opaque canary or another
    # actor's memory to reach the narrator through an unrelated action.
    disclosed=set()
    for aid,entry in actors.items():
        a=entry['action']
        if a.get('kind')=='say' and isinstance(a.get('targets'),list) and packet['player'] in a['targets'] and isinstance(a.get('text'),str):
            disclosed.update(t for t in privacy['by_actor'].get(aid,()) if t in a['text'] and t not in privacy['absolute'])
    patch,steps=raw.get('patch',{}),context.get('local_steps',[])
    extra=[]
    if 'patch' in raw and not isinstance(patch,dict):
        fail('invalid_continuity','patch')
    elif patch or steps:
        from .native_continuity import envelope,verify
        try:
            stage=context.get('stage')
            if not context.get('public',{}).get('can_visit') or any(t in _js(patch) for t in privacy['reader_hidden']):
                raise ValueError('invalid_continuity')
            extra=verify(stage,envelope(stage,steps,patch),prose,packet['action'])
        except (ValueError,TypeError,KeyError,AttributeError):
            fail('invalid_continuity','patch')
    elif context.get('stage'):
        from .native_continuity import check_presence
        try:check_presence(context['stage'],prose)
        except ValueError:fail('invalid_continuity','prose')
    if voice_parts is None:
        prose=normalize_visible_dialogue(prose,packet['action'],actors,packet['player'],issues,extra)
    else:
        from .native_continuity import verify_voice_parts
        try:
            actions={k:v['action'] for k,v in actors.items()}
            actions[packet['player']]=packet['action']
            verify_voice_parts(prose,packet['player'],actions,voice_parts,extra,patch)
        except (TypeError,ValueError,KeyError):
            fail('unverified_dialogue','prose')
    if isinstance(prose,str) and len(prose)>12000:fail('invalid_prose','prose')
    if isinstance(prose,str) and any(t in prose for t in privacy['reader_hidden']-disclosed):
        fail('private_text_in_public_prose','prose')
    rawfacts=raw.get('new_facts',[])
    if 'new_facts' not in raw:issues.append(_issue('P1','missing_new_facts_defaulted','new_facts',True))
    seen=set()
    if not isinstance(rawfacts,list) or len(rawfacts)>32:fail('invalid_new_facts','new_facts')
    else:
        for i,fact in enumerate(rawfacts):
            path=f'new_facts.{i}'
            if not isinstance(fact,dict) or set(fact)-{'key','category','value','actor'} or not {'key','category','value'}<=set(fact):fail('invalid_fact_shape',path);continue
            key,category,value,owner=fact['key'],fact['category'],fact['value'],fact.get('actor')
            if not isinstance(key,str) or not _KEY.fullmatch(key) or not key.startswith(('scene.','world.')) or not isinstance(category,str) or category not in _CATEGORIES:fail('invalid_fact_category_or_key',path);continue
            if category=='subjective':
                if not isinstance(owner,str) or owner not in set(packet['actors'])|{packet['player']}:fail('unknown_subjective_actor',path);continue
                if owner==packet['player']:fail('player_belief_invented',path);continue
            elif owner is not None:fail('objective_fact_has_owner',path);continue
            if category=='subjective' and any(t in _js(value) for t in privacy['foreign'].get(owner,())):
                fail('foreign_actor_private_memory',path);continue
            if category=='established' and (not isinstance(value,str) or not value.strip() or len(value)>600 or any(t in value for t in privacy['reader_hidden'])):
                fail('invalid_or_private_objective_detail',path);continue
            if category in {'undefined','unknown'} and value is not None:fail('unknown_fact_cannot_assert_value',path,'P1');continue
            if category in {'unknown','undefined'} and key in context.get('established_facts',{}):
                fail('established_fact_cannot_be_unknown',path);continue
            if category=='established' and key in context.get('established_facts',{}):
                # Type-sensitive JSON equality: true cannot overwrite one.
                if _js(value)!=_js(context['established_facts'][key]):fail('established_fact_conflict',path);continue
                issues.append(_issue('P2','already_established',path,True));continue
            identity=(key,owner if category=='subjective' else None)
            if identity in seen:fail('duplicate_fact_key',path);continue
            seen.add(identity);facts.append(deepcopy(fact));issues.append(_issue('P2','proposed_'+category,path))
    claims=raw.get('assertions',[])
    if not isinstance(claims,list) or len(claims)>32:fail('invalid_assertions','assertions')
    else:
        seen=set()
        for i,claim in enumerate(claims):
            path=f'assertions.{i}'
            if not isinstance(claim,dict) or set(claim)!={'key','value'} or not isinstance(claim['key'],str) or not _KEY.fullmatch(claim['key']):fail('invalid_assertion',path);continue
            key=claim['key'];value=claim['value']
            if key=='place':
                valid=isinstance(value,str) and bool(_KEY.fullmatch(value))
            else:
                valid=(key in ('cash','time') or key.startswith(('inventory.','knowledge.'))) and type(value)is int and value>=0
            if not valid:fail('unsupported_assertion',path);continue
            if key in seen:fail('duplicate_assertion',path);continue
            seen.add(claim['key']);assertions.append(deepcopy(claim))
    if any(x['level']=='P0' or x['level']=='P1' and not x['repaired'] for x in issues):return _result('rejected',issues)
    result=_result('candidate',issues,prose=prose.strip(),actors=actors,new_facts=facts,assertions=assertions)
    if voice_parts:result['voice_parts']=deepcopy(voice_parts)
    if patch:result['patch']=deepcopy(patch)
    return result

def create_proposal(provider,context,*,action,validator=None,max_tokens=4200):
    """One provider call only. The caller owns the actual settlement transaction."""
    if type(max_tokens)is not int or not 256<=max_tokens<=6000:
        return _result('rejected',[_issue('P0','invalid_token_budget','provider')])
    try:payload,_=_prepare(context,action)
    except (ValueError,TypeError,OverflowError,RecursionError):return _result('rejected',[_issue('P0','invalid_context','context')])
    channel=getattr(provider,'presentation',None)
    channel=channel if callable(channel) else provider
    if not callable(channel):return _result('rejected',[_issue('P0','provider_unavailable','provider')])
    usage={}
    try:
        raw,usage=channel(CORE_PROMPT,payload,max_tokens)
        result=validate_proposal(raw,context,action=action,validator=validator)
    except Exception as exc:
        usage=getattr(exc,'usage',{})
        result=_result('rejected',[_issue('P0',safe_error(exc),'provider')])
    result['provider_calls']=1
    result['provider_usage']={k:v for k,v in usage.items() if k in ('prompt_tokens','completion_tokens','total_tokens','prompt_cache_hit_tokens','prompt_cache_miss_tokens') and type(v)is int and v>=0} if isinstance(usage,dict) else {}
    return result

