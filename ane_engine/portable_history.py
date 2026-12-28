"""Private imported-save continuation, not a new chapter or world event.

Only the bound player may request the owner-facing continuation. Historical
reading excerpts are a separate data path from the limited model context.
Original archives, summaries, current receipts and unexecuted choices have
different provenance; none can implicitly update a world.
"""
from copy import deepcopy
from hashlib import sha256
import re,json

ROOT_SCHEMA='textworld.portable-root/1'
MAX_VISIBLE_PAST_CHARS=2400
MAX_VISIBLE_PAST_ITEMS=5
MAX_READER_EXCERPT_CHARS=1800
HASH=re.compile(r'[a-f0-9]{64}\Z')
_ATTR_LABELS={'realm':'境界','root':'灵根','physique':'体质','aptitude':'资质','age':'年龄','gender':'性别','body_strength':'肉身','soul_strength':'神魂','physique_development_percent':'体质开发度（%）','sword_intent_percent':'剑意进度（%）'}

class PortableHistoryError(ValueError):pass

def is_portable_root(root):
    meta=root.get('textworld_genesis') if isinstance(root,dict) else None
    # Even malformed markers are never treated as a fresh original opening.
    return isinstance(meta,dict) and 'portable_world' in meta

def _extension(root,viewer):
    if not is_portable_root(root):raise PortableHistoryError('not_portable')
    try:
        meta=root['textworld_genesis'];ext=meta['portable_world']
        from portable_engine.portable import verify_root_extension
        if not isinstance(ext,dict) or ext.get('schema')!=ROOT_SCHEMA or verify_root_extension(ext) is not True:raise PortableHistoryError('portable_integrity')
        p=ext['portable']
        if viewer!=p['player']['id'] or viewer!=meta['textworld']['actor'] or viewer not in root['actors']:
            raise PermissionError('迁移接续仅允许已绑定玩家')
        return ext,p
    except PermissionError:raise
    except (ValueError,TypeError,KeyError,AttributeError,ImportError,RecursionError):
        raise PortableHistoryError('portable_integrity') from None

def continuation_revision(kernel,rows=None):
    rows=kernel.records() if rows is None else rows
    if not isinstance(rows,list) or not rows or not is_portable_root(rows[0]):return None
    meta=rows[0]['textworld_genesis'];marker=meta.get('portable_continuation_revision')
    if marker is None:
        try:
            from portable_engine.portable import initial_revision
        except ImportError:initial_revision=None
        if initial_revision is not None:
            try:marker=initial_revision(meta['portable_world']['portable'])
            except (ValueError,TypeError,KeyError,AttributeError):raise PortableHistoryError('portable_checkpoint_invalid') from None

    if marker is not None:
        if type(marker)is not int or not 1<=marker<=len(rows) or any(r.get('kind')!='schedule' for r in rows[1:marker]):
            raise PortableHistoryError('portable_checkpoint_invalid')
        return marker
    # Older pre-release files have no explicit boundary. Never scan across
    # a committed turn or transaction: only contiguous root schedule rows
    # may be part of the initial imported checkpoint.
    end=1
    while end<len(rows) and rows[end].get('kind')=='schedule':end+=1
    return end

def _text(x,limit=4000):
    if not isinstance(x,str) or not x.strip() or any(ord(c)<32 and c not in '\r\n\t' for c in x):return None
    return x if len(x)<=limit else None
def _hash(x):return sha256(x.encode('utf-8')).hexdigest()
def _entry_rank(row,i):
    ch=row.get('chapter');return (ch if type(ch)is int else -1,i)
def _entries(p):
    cp=p['current_state'].get('chapter')
    # Unknown chapter summary remains an archive summary; explicit future
    # numbered entries are never used to continue this earlier node.
    return sorted([(i,row) for i,row in enumerate(p['historical_archive']['entries'])
                   if row['kind'] in ('original','summary_only') and isinstance(row.get('text'),str) and row['text'].strip()
                   and not(type(cp)is int and type(row.get('chapter'))is int and row['chapter']>cp)],
                  key=lambda x:_entry_rank(x[1],x[0]))
def _tail(text,max_chars,max_paragraphs=3):
    # Exact contiguous source excerpt; no paraphrase, sentence fabrication
    # or arbitrary trimming of the original metadata. Prefer paragraph
    # boundaries and otherwise keep a safe final contiguous slice.
    if len(text)<=max_chars:return 0,len(text)
    starts=[0]+[m.end() for m in re.finditer(r'\n\s*\n',text)]
    start=next((s for s in starts[-max_paragraphs:] if len(text)-s<=max_chars),None)
    if start is None:
        # Exact slice is marked as an excerpt; avoid a partial direct quote
        # heading where a sentence boundary exists near the cut.
        start=len(text)-max_chars
        m=re.search(r'[。！？\n]\s*',text[start:start+min(100,max_chars//4)])
        if m and start+m.end()<len(text):start+=m.end()
    return start,len(text)

def _source_row(row,i,max_chars):
    t=row['text']
    a,b=_tail(t,max_chars)
    q=t[a:b]
    return {'id':f'P{i+1}.1','entry_id':row['id'],'chapter':row.get('chapter'),'title':row.get('title'),'date':row.get('date'),
            'kind':row['kind'],'text':q,'source_path':row.get('source_path'),'start':a,'end':b,
            'excerpt':a!=0 or b!=len(t),'excerpt_sha256':_hash(q),'entry_sha256':_hash(t)}

def _actual_dialogues(p):
    cur=p['current_state'];scene=set(cur.get('scene_actor_ids',[]));out=[]
    for i,c in enumerate(p['characters']):
        if c.get('id') not in scene or c.get('location_id')!=cur.get('location_id') or c.get('position_status') not in ('reported','dialogue_scene'):continue
        q=_text(c.get('attributes',{}).get('current_dialogue'),1000)
        name=_text(c.get('name'),160)
        if q is None or name is None:continue
        out.append({'id':f'P0.{i+1}','actor_id':c['id'],'actor':name,'quote':q,'kind':'known_history_quote',
                    'source_type':'checkpoint_dialogue','phase':'past','time':0,
                    'text':'导入节点中已确认的先前原话：'+name+'说过：',
                    'locator':{'row':1,'source':'portable_checkpoint_dialogue','actor_id':c['id'],'source_path':c.get('source_path'),'quote_sha256':_hash(q)}})
    return out[-3:]

def _past_projection(p,viewer,*,recent_anchor=True,max_chars=MAX_VISIBLE_PAST_CHARS):
    """A limited, actor-authorized source projection. No archive-wide prompt."""
    if type(max_chars)is not int or not 200<=max_chars<=MAX_VISIBLE_PAST_CHARS:raise ValueError('invalid history budget')
    budget=max_chars;out=[]
    for f in reversed(_actual_dialogues(p)) if recent_anchor else ():
        cost=len(f['text'])+len(f['quote'])
        if cost<=budget:out.append(f);budget-=cost
    history=[]
    for i,h in reversed(_entries(p)):
        if viewer not in h.get('known_to',[]):continue
        if len(out)+len(history)>=MAX_VISIBLE_PAST_ITEMS or budget<120:break
        # Keep small source snippets, not the chapter or model instructions.
        rec=_source_row(h,i,min(850,budget-60))
        label='导入历史原文摘录（过去）' if h['kind']=='original' else '导入存档摘要（非原文，过去）'
        t=label+'：'+rec['text']
        if len(t)>budget:continue
        history.append({'id':rec['id'],'kind':'known_history','phase':'past','source_type':h['kind'],'time':0,'text':t,
                        'locator':{'row':1,'source':'portable_visible_history','entry_id':h['id'],'source_path':rec['source_path'],'kind':rec['kind'],
                                   'start':rec['start'],'end':rec['end'],'entry_sha256':rec['entry_sha256'],'excerpt_sha256':rec['excerpt_sha256']}})
        budget-=len(t)
    return list(reversed(history))+list(reversed(out))

def portable_history_facts(root,viewer,*,recent_anchor=True,max_chars=MAX_VISIBLE_PAST_CHARS):
    """Only explicitly authorized prior events; never output raw extensions,
    pending events, narrative instructions, entire archive, or other profiles.
    """
    _,p=_extension(root,viewer)
    return _past_projection(p,viewer,recent_anchor=recent_anchor,max_chars=max_chars)

def _reader_archive(p):
    # Reader owns this uploaded source. A small reading excerpt is separate
    # from character knowledge and never leaves the device as model input.
    entries=_entries(p);pieces=[];budget=MAX_READER_EXCERPT_CHARS
    for i,h in reversed(entries):
        if budget<100 or len(pieces)>=3:break
        if h['kind']!='original':continue
        rec=_source_row(h,i,min(budget,1000));pieces.append(rec);budget-=len(rec['text'])
    if not pieces:
        for i,h in reversed(entries):
            if budget<100 or len(pieces)>=2:break
            if h['kind']!='summary_only':continue
            rec=_source_row(h,i,min(budget,600));pieces.append(rec);budget-=len(rec['text'])
    return list(reversed(pieces))

def _domain_rows(rows,viewer,through):
    # Import domain ledger is a separate, replay-verified source of current
    # owner state. The M9 sandbox's zero ordinary coins is NOT story wealth.
    try:
        from domain_ledger import replay
        d=replay(rows[:through])
        if not isinstance(d,dict) or d.get('owner')!=viewer:raise PortableHistoryError('portable_domain_unavailable')
    except (ValueError,TypeError,KeyError,AttributeError,ImportError):return [],'unavailable'
    out=[];i=0
    def append(kind,key,label,val,field):
        nonlocal i
        if val is None or type(val) not in (int,float,str,bool) or (isinstance(val,str) and (_text(val,150) is None)):return
        if not isinstance(label,str) or not _text(label,120):return
        i+=1
        shown=('是' if val is True else '否' if val is False else str(val))
        out.append({'id':f'S{through}.{9000+i}','kind':kind,'source_type':'domain_snapshot','phase':'snapshot','time':rows[through-1].get('time',0),
                    'text':f'已确认本人领域账本当前状态：{label} {shown}。不是本轮新获。',
                    'locator':{'row':through,'source':'verified_domain_owner_snapshot','field':field,'key':key}})
    for key,value in sorted(d.get('attributes',{}).items()):
        if key not in _ATTR_LABELS:continue
        append('portable_attribute',key,_ATTR_LABELS[key],value.get('value'),'attributes')
    for key,value in sorted(d.get('balances',{}).items()):
        if len(out)>=16:break
        append('portable_balance',key,value.get('label'),value.get('amount'),'balances')
    # No private entities, rules, NPC balances, nested inventories, or
    # unsupported inferred conversions. Unknown amounts are not zero.
    return out[:16],('rules_available' if d.get('rules') else 'rules_unimplemented')

def portable_domain_facts(rows,viewer,through):
    _extension(rows[0],viewer)
    return _domain_rows(rows,viewer,through)

def portable_model_projection(rows,viewer,through,after,anchor):
    _,p=_extension(rows[0],viewer)
    if type(through)is not int or type(after)is not int or not 1<=anchor<=through<=len(rows) or not 0<=after<=through:
        raise PortableHistoryError('portable_checkpoint_invalid')
    facts=_past_projection(p,viewer,recent_anchor=after-anchor<=12)
    domain,status=_domain_rows(rows,viewer,through)
    return facts,domain,status

def is_initial_import_observation(f,rows,viewer,anchor):
    """M9 may deliver an authorized imported memory when first stepping.
    It is a prior known item, not a newly occurred encounter or dialogue.
    Use actual consumed schedule IDs, not string matching all later events.
    """
    if f.get('kind')!='observation' or type(f.get('seq'))is not int or type(f.get('index'))is not int:return False
    seq=f['seq']
    if not 1<=seq<=len(rows):return False
    past_ids={r.get('id') for r in rows[1:anchor] if r.get('kind')=='schedule' and r.get('actor')==viewer}
    obs=[x for x in rows[seq-1].get('observations',[]) if x.get('actor')==viewer]
    pos=f['index']-1
    return 0<=pos<len(obs) and obs[pos].get('id') in past_ids and obs[pos].get('text')==f.get('quote')

def has_player_continuation(rows,base,through,viewer='a'):
    """Only an accepted actual player batch executes a story choice.

    The caller supplies the already verified history, not proposed actions,
    pending choices, or an independently acting NPC. Administrative
    registration and rule changes, and other transactions, do not by
    themselves decide the imported player's still-unexecuted choice.
    This matches portable exchange's accepted-player-action criterion.
    """
    if not isinstance(rows,list) or type(base)is not int or type(through)is not int or not 1<=base<=through<=len(rows) or not isinstance(viewer,str) or not viewer:
        raise PortableHistoryError('portable_checkpoint_invalid')
    return any(r.get('kind')=='batch' and any(x.get('actor')==viewer and x.get('status')=='accepted' for x in r.get('results',[])) for r in rows[base:through])

def administrative_import_only(rows,base,through):
    """A read of an imported checkpoint after only verified settings.

    This is deliberately NOT the negation of has_player_continuation:
    independent NPC events and explicit transactions still deserve truthful
    newly settled prose, alongside the still-visible historical pending list.
    """
    if not isinstance(rows,list) or type(base)is not int or type(through)is not int or not 1<=base<=through<=len(rows):
        raise PortableHistoryError('portable_checkpoint_invalid')
    for r in rows[base:through]:
        if r.get('kind')=='schedule':continue
        if r.get('kind')=='civ_org_migration' and r.get('version') in ('TW-org-migration-1','TW-org-migration-2') and (r.get('receipt') or {}).get('schema')==r.get('version') and (r.get('receipt') or {}).get('status')=='historical_organization_registered':continue
        if r.get('kind')=='domain_rule_config' and r.get('version')=='textworld.domain-rule-config-event/1' and isinstance(r.get('receipt'),dict):continue
        return False
    return True

def portable_continuation(kernel,viewer,through=None):
    """Owner-facing initial read, no API call, no scheduling, no action."""
    verifier=getattr(kernel,'verify',None)
    if callable(verifier):verifier()
    rows=kernel.records()
    if not rows:raise PortableHistoryError('portable_unavailable')
    ext,p=_extension(rows[0],viewer)
    current=len(rows) if through is None else through
    base=continuation_revision(kernel,rows)
    if type(current)is not int or not base<=current<=len(rows):raise PortableHistoryError('portable_checkpoint_invalid')
    pristine=not has_player_continuation(rows,base,current,viewer)
    # Only a real accepted player action archives their old pending choice.
    # Administrative changes or another actor's actions do not perform it.
    cur=p['current_state'];point={k:cur.get(k) for k in ('chapter','chapter_title','date','location')}
    history=_past_projection(p,viewer,recent_anchor=pristine);reader=_reader_archive(p)
    domain,domain_status=_domain_rows(rows,viewer,current)
    choices=[];threads=[]
    if pristine:
        for e in p['pending_events']:
            row={'id':e.get('id'),'text':e['text'],'status':'pending_not_executed'}
            if e['kind']=='pending_choice' and len(choices)<32:choices.append(row)
            elif e['kind']=='open_thread' and len(threads)<16:threads.append(row)
    heading='已确认接续节点'
    if type(point.get('chapter'))is int:heading+=f" · 第{point['chapter']}章"
    if point.get('chapter_title'):heading+=' · '+point['chapter_title']
    if not pristine:heading='原导入节点（已开始续写）'+heading.removeprefix('已确认接续节点')
    blocks=[heading];paras=[]
    for k,label in (('date','原档日期'),('location','原档地点')):
        if _text(point.get(k),512):blocks.append(label+'：'+point[k])
    paras.append({'refs':['P0.0'],'text':'\n\n'.join(blocks),'provenance':'portable_existing_checkpoint'})
    # Historical evidence and latest known quotes appear in the read-only
    # continuation. General archival excerpts remain a separate DTO because
    # owner-readable prose need not be known by the game character.
    for f in history:
        text='【原档已知先前对白】\n'+f['actor']+'：'+f['quote'] if f['kind']=='known_history_quote' else f['text']
        blocks.append(text);paras.append({'refs':[f['id']],'text':text,'provenance':f['source_type']})
    notes=[]
    if domain_status=='unavailable':notes.append('领域规则或账本无法验证；不推测境界、余额或奖励。')
    elif domain_status=='rules_unimplemented':notes.append('原档领域状态已保留，未提供可执行规则；不自动增加境界、贡献点或物品。')
    if pristine:notes.append('原档待选择尚未执行；从当前节点继续。')
    if notes:
        text='\n\n'.join(notes);blocks.append(text);paras.append({'refs':['P0.0'],'text':text,'provenance':'portable_continuation_notice'})
    return {'schema':'tw.ane.portable_continuation/1','actor':viewer,'continuation_revision':base,'through':current,
            'can_continue_import':pristine,'checkpoint':point,'source_digest':ext['source_digest'],
            'reader_archive':reader,'known_history':history,'domain_facts':domain,'domain_status':domain_status,
            'pending_choices':choices,'pending_threads':threads,'paragraphs':paras,'text':'\n\n'.join(x['text'] for x in paras)}
