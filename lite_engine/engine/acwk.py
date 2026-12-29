"""V4.1 experimental discrete-event kernel. Trusted host owns database; agents receive packets only."""
import sqlite3, json, hashlib, math, re
from pathlib import Path
from . import cognition as cog
from . import world
from . import memory, social
from . import civilization as civ
from . import practice
from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor

def dump(x): return json.dumps(x, ensure_ascii=False, sort_keys=True, allow_nan=False)
def check(ok, msg):
    if not ok: raise ValueError(msg)

def dialogue_outcomes(kernel, viewer, after, through=None):
    """Read-only actor-visible outcomes for actual addressed speech.

    Refusal or silence is never replaced with an invented response. Sleeping
    and departures are concrete only when the player actually shared the
    scene. No motives, hidden practice status, belongings or remote plans
    are exposed. Legacy rows require no metadata or migration.
    """
    rows=kernel.records();bound=len(rows) if through is None else through
    check(type(after) is int and type(bound) is int and 0<=after<=bound<=len(rows),'invalid dialogue outcome range')
    out=[]
    for seq,row in enumerate(rows[after:bound],after+1):
        if row.get('kind')!='batch':continue
        results=row.get('results',[])
        utterances=[r for r in results if r.get('actor')==viewer and (r.get('action') or {}).get('kind')=='say']
        if not utterances:continue
        state=kernel.state(through=seq)
        check(viewer in state['actors'],'dialogue viewer unavailable')
        w=state.get('world') or {};near=set(world.view(w,viewer).get('nearby',[])) if w and viewer in w.get('positions',{}) else set()
        # Use the existing actor-view naming contract, including anonymous
        # labels for newly encountered spawned residents. Generic fallback
        # never reveals an unseen actor's private identity.
        try:
            from ane_engine.actor_views import visible_actor_labels
            labels=visible_actor_labels(kernel,viewer,through=seq,rows=rows,state=state)
        except ImportError:labels={}
        actual={r.get('actor'):r for r in results}
        for utterance in utterances:
            for target in utterance['action'].get('targets',[]):
                r=actual.get(target) or {};a=r.get('action') or {};accepted=utterance.get('status')=='accepted'
                name=labels.get(target,'对方')
                if not accepted:
                    status='unreachable' if target not in near else 'not_delivered'
                    text=(name+'不在眼前，这次没能搭上话。') if status=='unreachable' else ('这句话没能传达给'+name+'。')
                elif r.get('status')=='accepted' and a.get('kind')=='say' and viewer in a.get('targets',[]):
                    status='responded';text=''
                elif r.get('status')=='accepted' and a.get('kind')=='move':
                    status='departing';text=name+'动身离开了，没有接话。'
                elif target in near and state.get('cognition',{}).get(target,{}).get('sleeping') is True:
                    status='sleeping';text=name+'正在休息，没有回应。'
                elif target in near and r.get('status')=='accepted' and a.get('kind')=='wake':
                    status='waking';text=name+'刚醒，还没有接话。'
                else:
                    # The current player's speech was delivered, but no
                    # visible verbal answer was committed. Do not infer a
                    # private reason, mood or social rejection.
                    status='unanswered';text=name+'没有接话。'
                out.append({'target':target,'name':name,'status':status,'text':text,'event_ref':utterance['id'],'revision':seq})
    return out

def native_scene_index(rows):
    """Immutable narrative-only additions, not mechanical world values."""
    out={}
    for row in rows:
        meta=row.get('native_scene')
        if not isinstance(meta,dict):continue
        for f in meta.get('new_facts',[]):
            if f.get('category')=='established':
                key=f['key'];check(key not in out,'native fact cannot overwrite canon')
                out[key]=deepcopy(f['value'])
    return out

_NATIVE_QUOTE=re.compile(r'「([^」]*)」|“([^”]*)”|『([^』]*)』')
_NATIVE_N=r'(?:[0-9]+|[零〇一二两三四五六七八九十百千万亿]+)'
_NATIVE_MONEY=r'(?:灵石|铜钱|白银|银两|金币|信用点|交易券|游戏币|积分|贡献点|元|货币|钱)'
_NATIVE_ITEMS=r'(?:食物|粮食|口粮|饮水|清水|药草|木材|材料|零件|丹药|功法|法宝|装备|道具|物品|资源|宝物|奖励)'
_NATIVE_CHANGE=re.compile(r'(?:获得(?:了)?|新增(?:了)?|取得(?:了)?|拿到(?:了)?|领取(?:了)?|发放(?:了)?|奖励(?:了)?|收到(?:了)?|赚得(?:了)?|赚了|增加(?:了)?|到账(?:了)?|支付(?:了)?|花费(?:了)?|花了|消耗(?:了)?|扣除(?:了)?|失去(?:了)?|减少(?:了)?|付了|用掉(?:了)?|赠予(?:了)?|赠送(?:了)?|赠给(?:了)?|收下(?:了)?)[^。！？；，\n]{0,20}(?:'+_NATIVE_MONEY+'|'+_NATIVE_ITEMS+')')
_NATIVE_REALM=re.compile(r'成功突破|正式晋升|修为(?:暴涨|提升了|增加了|大进)|突破(?:到|至)|晋升(?:到|至)|正式(?:拜师|入宗|收徒|成为.{0,8}弟子)|结为道侣|自动效忠')
_NATIVE_PLAYER_CONTROL=re.compile(r'(?:你|我)(?:当即|立刻|终于|毅然|毫不犹豫地|暗自|默默|突然){0,3}(?:决定|下定决心|答应了|选择了|爱上|喜欢上|彻底原谅|发誓)')
def _native_number(s):
    if s.isascii():return int(s)
    nums={'零':0,'〇':0,'一':1,'二':2,'两':2,'三':3,'四':4,'五':5,'六':6,'七':7,'八':8,'九':9};total=part=0
    if all(x in nums for x in s):return int(''.join(str(nums[x]) for x in s))
    section=0
    for x in s:
        if x in nums:part=nums[x]
        elif x in '十百千':section+=(part or 1)*{'十':10,'百':100,'千':1000}[x];part=0
        elif x in '万亿':total+=(section+part or 1)*{'万':10000,'亿':100000000}[x];section=part=0
        else:raise ValueError('unknown numeric form')
    return total+section+part

def _native_prose_guard(text, event, prior, player, lore=False, local_lines=(), scene=None):
    """Conservative explicit-claim checks, not general language entailment.
    Quoted testimony is allowed only as exact, currently observable speech.
    Major uncovered effects must stay hypotheses; numeric gains are checked
    against actual resource deltas, not merely model-supplied assertions.
    """
    if scene and 'voice_parts' in scene:
        from ane_engine.native_continuity import verify_voice_parts
        actions={r['actor']:r['action'] for r in event['results'] if r['status']=='accepted'}
        patch=scene.get('continuity',{}).get('patch',{})
        verify_voice_parts(text,player,actions,scene['voice_parts'],local_lines,patch)
    else:
        visible=[r['action']['text'] for r in event['results'] if r['status']=='accepted' and r['action']['kind']=='say' and (r['actor']==player or player in r['action']['targets'])]
        visible.extend(local_lines)
        matches=[next(v for v in m.groups() if v is not None) for m in _NATIVE_QUOTE.finditer(text)]
        if local_lines:
            check(sorted(matches)==sorted(visible),'native prose invented dialogue')
        check(all(t in visible for t in matches),'native prose invented dialogue')
        if not lore:
            check(all(q in matches for q in visible),'native prose omitted actual dialogue')
    bare=_NATIVE_QUOTE.sub('',text)
    check(not _NATIVE_PLAYER_CONTROL.search(bare),'native prose invents player decision')
    check(not _NATIVE_REALM.search(bare),'native prose claims unsupported realm or major relationship change')
    prev=next((row['civilization'] for row in reversed(prior) if 'civilization' in row),{})
    now=event.get('civilization') or {};oldinv=prev.get('inventories',{}).get(player,{})
    inv=now.get('inventories',{}).get(player,{})
    from presentation_units import currency_for_metadata
    currency=currency_for_metadata(prior[0]) if prior else None
    cash_before=prev.get('cash',{}).get(player,0);cash_now=now.get('cash',{}).get(player,0)
    labels={'食物':'food','粮食':'food','口粮':'food','饮水':'water','清水':'water','药草':'herbs','木材':'wood','材料':'materials','零件':'parts','贡献点':'tw_merit'}
    for m in _NATIVE_CHANGE.finditer(bare):
        prefix=bare[max(0,m.start()-12):m.start()]
        if re.search(r'(?:希望|想要|想|准备|打算|如果|可能|尚未|没有|并未|不是|不必|不能|不要|未|不)[^。！？；，\n]{0,6}$',prefix):continue
        check(not lore,'native lore cannot install mechanical effects')
        phrase=m.group()
        end=re.search('(?:'+_NATIVE_MONEY+'|'+_NATIVE_ITEMS+')$',phrase)
        resource=end.group() if end else ''
        loss=bool(re.match(r'支付|花费|花了|消耗|扣除|失去|减少|付了|用掉|赠予|赠送|赠给',phrase))
        if resource in labels:delta=inv.get(labels[resource],0)-oldinv.get(labels[resource],0)
        elif resource in (currency,'货币','钱'):delta=cash_now-cash_before
        else:raise ValueError('native prose claims unsupported inventory/realm award')
        numbers=re.findall(_NATIVE_N,phrase)
        check((delta<0 if loss else delta>0) and (not numbers or all(_native_number(n)==abs(delta) for n in numbers)),'native prose resource claim differs from settled ledger')
    # Explicit balance recitals must agree with actual balance.
    for m in re.finditer(r'(?:余额|账上|手头|现有|身上还(?:有|剩))[^。！？；，\n]{0,8}('+_NATIVE_N+r')\s*('+_NATIVE_MONEY+')',bare):
        value=inv.get('tw_merit',0) if m[2]=='贡献点' else cash_now if m[2] in (currency,'货币','钱') else None
        check(value is not None and _native_number(m[1])==value,'native prose balance differs from settled ledger')
    for m in re.finditer(r'('+_NATIVE_MONEY+r')\s*(?:余额|现有|剩余)\s*(?:为|是|[:：])?\s*('+_NATIVE_N+r')',bare):
        value=inv.get('tw_merit',0) if m[1]=='贡献点' else cash_now if m[1] in (currency,'货币','钱') else None
        check(value is not None and _native_number(m[2])==value,'native prose balance differs from settled ledger')

def validated_native_scene(meta,event,prior,player):
    """Recompute all receipt and state assertions against the actual event
    before append, including on native backup replay. Prose/lore have no
    executable rights: unknown or subjective facts remain non-objective.
    """
    check(isinstance(meta,dict) and set(meta)-{'continuity','voice_parts'}=={'schema','player','prose','new_facts','assertions','claims'} and meta['schema']=='tw.native-scene/1' and meta['player']==player,'invalid native scene envelope')
    text=meta['prose']
    check(isinstance(text,str) and 0<len(text.strip())<=12000 and not re.search(r'</?(?:think|analysis|reasoning)\b',text,re.I) and all(ord(c)>=32 or c in '\r\n\t' for c in text),'invalid native prose')
    # A native chapter must match real action outcomes, not promise effects of
    # a failed transaction. Existing kernel still settles every action.
    claims=[{k:r[k] for k in ('actor','action','status')} for r in event['results']]
    check(meta['claims']==claims and all(r['status']=='accepted' for r in claims) and sum(r['actor']==player for r in claims)==1,'native scene receipt mismatch or rejected action')
    cv=event.get('civilization') or {};w=event.get('world') or {};actor_ids={r['actor'] for r in claims}
    def observed(key):
        if key=='time':return event['time']
        if key=='place':return None if player in w.get('busy',{}) else w.get('positions',{}).get(player)
        if key=='cash':return cv.get('cash',{}).get(player,0)
        if key.startswith('inventory.'):return cv.get('inventories',{}).get(player,{}).get(key.split('.',1)[1],0)
        if key.startswith('knowledge.'):return cv.get('knowledge',{}).get(player,{}).get(key.split('.',1)[1],{}).get('understanding',0)
        raise ValueError('unsupported native state assertion')
    assertions=meta['assertions'];seen=set()
    check(isinstance(assertions,list) and len(assertions)<=32,'invalid native assertions')
    for x in assertions:
        check(isinstance(x,dict) and set(x)=={'key','value'} and isinstance(x['key'],str) and re.fullmatch(r'[A-Za-z0-9_.\-\u3400-\u9fff]{1,100}',x['key']) and x['key'] not in seen,'invalid native assertion')
        actual=observed(x['key'])
        check(type(actual) is type(x['value']) and actual==x['value'],'native state assertion mismatch: '+x['key'])
        seen.add(x['key'])
    if 'native_initiative' in event:
        from ane_engine.native_continuity import project,stationary_inspection
        stage=project(prior,player,w['positions'][player],event['time'])
        continuity=meta.get('continuity',{})
        check(isinstance(continuity,dict) and not stage['site'],'native initiative crosses local scene')
        if continuity.get('actions'):
            check(stationary_inspection(continuity['actions'],stage['site']) and
                  any(r['actor']==event['native_initiative'] and r['action']['kind']=='say' for r in claims),
                  'native initiative crosses local scene')
    local_lines=[]
    if 'continuity' in meta:
        from ane_engine.native_continuity import settled_lines
        local_lines=settled_lines(meta,prior,event,player)
    if 'voice_parts' in meta:
        check(isinstance(meta['voice_parts'],dict) and meta['voice_parts'],'invalid native voice bindings')
    _native_prose_guard(text,event,prior,player,local_lines=local_lines,scene=meta)
    facts=meta['new_facts'];seen=set();established=native_scene_index(prior)
    check(isinstance(facts,list) and len(facts)<=32,'invalid native facts')
    for f in facts:
        check(isinstance(f,dict) and {'key','category','value'}<=set(f)<= {'key','category','value','actor'},'invalid native fact')
        key=f['key'];kind=f['category'];owner=f.get('actor');value=f['value']
        check(isinstance(key,str) and re.fullmatch(r'(?:scene|world)\.[A-Za-z0-9_.\-\u3400-\u9fff]{1,90}',key) and kind in ('established','subjective','unknown','undefined'),'invalid native fact class/key')
        check((key,owner) not in seen,'duplicate native fact key');seen.add((key,owner))
        if kind=='subjective':check(isinstance(owner,str) and owner in actor_ids and owner!=player,'native subjective owner violated autonomy')
        else:check(owner is None,'native objective fact cannot have owner')
        if kind in ('unknown','undefined'):check(value is None,'unknown/undefined native fact cannot have value')
        else:check(isinstance(value,str) and 0<len(value.strip())<=600 and all(ord(c)>=32 or c in '\n\r\t' for c in value),'invalid native lore text')
        if kind=='established':
            check(key not in established,'native fact cannot overwrite canon')
            _native_prose_guard(value,event,prior,player,lore=True)
            established[key]=value
    return deepcopy(meta)

class Kernel:
    def __init__(self, path):
        self.db=sqlite3.connect(path)
        self.db.execute('PRAGMA journal_mode=WAL')
        self.db.executescript('''CREATE TABLE IF NOT EXISTS log(seq INTEGER PRIMARY KEY, body TEXT NOT NULL, hash TEXT NOT NULL);
        CREATE TRIGGER IF NOT EXISTS no_update BEFORE UPDATE ON log BEGIN SELECT RAISE(ABORT,'append only'); END;
        CREATE TRIGGER IF NOT EXISTS no_delete BEFORE DELETE ON log BEGIN SELECT RAISE(ABORT,'append only'); END;''')
    def records(self): return [json.loads(r[0]) for r in self.db.execute('SELECT body FROM log ORDER BY seq')]
    def append(self, event):
        prev=self.db.execute('SELECT hash FROM log ORDER BY seq DESC LIMIT 1').fetchone()
        body=dump(event); digest=hashlib.sha256(((prev[0] if prev else '')+body).encode()).hexdigest()
        self.db.execute('INSERT INTO log(body,hash) VALUES(?,?)',(body,digest))
    def init(self, actors, resources, secret=None, world_state=None, civilization=None):
        with self.db:
            self.db.execute('BEGIN IMMEDIATE'); check(not self.records(),'already initialized')
            check(all(isinstance(v,int) and v>=0 for v in resources.values()),'invalid resources')
            root=dict(kind='root',actors=actors,resources=resources,secret=secret,world=world.initialize(world_state,actors) if world_state is not None else None)
            if civilization is not None:
                check(root['world'] is not None,'civilization requires a spatial world')
                root['civilization']=civ.initialize(civilization,actors,root['world'])
            self.append(root)
    def state(self,through=None):
        rows=self.records();
        if through is not None:
            check(type(through) is int and 1<=through<=len(rows),"invalid history point");rows=rows[:through]
        check(rows and rows[0]['kind']=='root','missing root')
        root=rows[0]; s=dict(time=0, actors=root['actors'], resources=root['resources'], inbox={a:[] for a in root['actors']}, beliefs={a:{} for a in root['actors']}, pending=[], history={a:[] for a in root['actors']})
        s['world']=root.get('world')
        if cog.routine_actor(root):s['routine_actor']=cog.routine_actor(root)
        if 'civilization' in root:s['civilization']=root['civilization']
        s['social']={a:social.initial(p) for a,p in s['actors'].items()}
        s['memory']={a:memory.initial() for a in s['actors']}
        s['cognition']={a:cog.initial(p) for a,p in s['actors'].items()}
        for seq,e in enumerate(rows[1:],2):
            if e['kind']=='civ_org_migration':
                from organization_migration import apply_event
                apply_event(s,root,e,seq)
            elif e['kind']=='schedule': s['pending'].append(e)
            elif e['kind'] in ('civ_shock','civ_upgrade'):s['civilization']=e['civilization']
            elif e['kind']=='actor_spawn':
                from domain_spawn import apply_m9
                apply_m9(s,e)
            elif e['kind']=='domain_gift':
                from domain_gifts import observe
                observe(s,e)
            elif e['kind']=='domain_disciple':
                from domain_disciples import observe
                observe(s,e)
            elif e['kind']=='batch':
                if 'civilization' in e:s['civilization']=e['civilization']
                s['social'].update(e.get('social',{})); s['world']=e.get('world',s['world']); s['time']=e['time']; s['cognition'].update(e.get('cognition',{})); ids=set(e['consumed']); s['pending']=[p for p in s['pending'] if p['id'] not in ids]
                for p in e['observations']:
                    obs={'id':p['id'],'text':p['text']}; s['inbox'][p['actor']].append(obs); memory.observe(s['memory'][p['actor']],obs,e['time'])
                for r in e['results']:
                    a=r['actor']; s['history'][a].append(r)
                    for b in r['beliefs']:
                        s['beliefs'][a][b['claim']]=b; memory.revise(s['memory'][a],b,e['time'])
                    s['memory'][a]['cursor']=e.get('memory_cursors',{}).get(a,s['memory'][a]['cursor'])
                    if r['status']=='accepted' and r['action']['kind'] in ('take','eat'): s['resources'][r['action']['resource']]-=1
                    if r['status']=='accepted' and r['action']['kind']=='say':
                        for target in r['action']['targets']:
                            obs={'id':r['id'],'text':r['action']['text'],'speaker':a}; s['inbox'][target].append(obs); memory.observe(s['memory'][target],obs,e['time'])
                if e.get('domain_gift_receipts'):
                    from domain_gifts import observe_responses
                    observe_responses(s,e)
                if e.get('domain_disciple_receipts'):
                    from domain_disciples import observe_responses
                    observe_responses(s,e)
        from domain_ledger import seed_at,replay
        if seed_at(root) is not None or any(e.get('kind') in ('domain_tx','actor_spawn','domain_gift','domain_rule_config','domain_disciple') or e.get('domain_gift_receipts') or e.get('domain_disciple_receipts') for e in rows):s['domain']=replay(rows)
        return s
    def schedule(self, time, actor, text):
        with self.db:
            self.db.execute('BEGIN IMMEDIATE'); s=self.state(); check(actor in s['actors'] and isinstance(time,int) and time>=s['time'] and isinstance(text,str),'invalid event')
            self.append(dict(kind='schedule',id='e'+str(len(self.records())),time=time,actor=actor,text=text))
    def memory_delta(self,a,after=0):
        return memory.delta(self.state()['memory'][a],after)
    def packet(self,s,a):
        packet=dict(social=deepcopy(s['social'][a]), memory_delta=memory.delta(s['memory'][a],s['memory'][a]['cursor']), recall=memory.recall(s['memory'][a]), world=world.view(s['world'],a) if s['world'] is not None else None,actor=a,time=s['time'],profile=s['actors'][a],observations=s['inbox'][a],beliefs=s['beliefs'][a],history=s['history'][a], cognition=cog.advance(s['cognition'][a],s['time'],a==s.get('routine_actor')), drives=cog.drives(cog.advance(s['cognition'][a],s['time'],a==s.get('routine_actor'))))
        if 'civilization' in s:
            packet['civilization']=civ.view(s['civilization'],a,packet['world'])
            packet['cognition']['hunger']=packet['civilization']['drives']['hunger'];packet['drives']['eat']=packet['civilization']['drives']['hunger']
            # M8 bounded actor context; full private history retained in kernel and inspector.
            packet['observations']=packet['observations'][-30:];packet['history']=packet['history'][-20:]
            for field in ('episodes','beliefs'):
                packet['memory_delta'][field]=packet['memory_delta'][field][-20:]
            goals=packet['civilization'].get('goals',[])
            query=' '.join(str(x)[:96] for x in goals)[:1000]
            packet['recall']=memory.recall(s['memory'][a],query,limit=12)
        from domain_gifts import packet as gift_packet
        packet.update(gift_packet(s.get('domain'),a,s['world']))
        from domain_disciples import packet as disciple_packet
        packet.update(disciple_packet(s.get('domain'),a,s['world'],s.get('civilization')))
        return packet
    def shock(self,place,resource,amount):
        with self.db:
            self.db.execute('BEGIN IMMEDIATE');s=self.state();check('civilization' in s,'not a civilization world')
            civ.shock(s['civilization'],place,resource,amount,s['time'])
            self.append(dict(kind='civ_shock',time=s['time'],place=place,resource=resource,amount=amount,civilization=s['civilization']))
    def step(self, decide, workers=4, autonomous=False, observer=None, force_actor=None, batch_decide=None, interactive_action=None, native_scene=None, native_initiative=None, native_pause=None):
        s=self.state(); base=self.db.execute('SELECT COUNT(*) FROM log').fetchone()[0]; check(s['pending'] or autonomous or force_actor is not None or (s['world'] and s['world']['busy']),'no pending events'); wakes={a:max(s['time'],cog.next_wake(c),c['at']+30 if 'civilization' in s and not c['sleeping'] else 0) for a,c in s['cognition'].items()} if autonomous else {}
        if native_pause is not None:
            check(type(native_pause) is int and 1<=native_pause<=120 and autonomous and batch_decide is not None
                  and force_actor in wakes and s['world'] is not None and force_actor not in s['world']['busy']
                  and not s['cognition'][force_actor]['sleeping']
                  and not practice.active(s.get('civilization',{}),force_actor),'invalid native pause')
        if force_actor is not None:
            check(force_actor in s['actors'],'unknown interactive actor')
            # Lite interactive action joins next naturally occurring batch rather than
            # looping repeatedly at the current instant and starving distant NPCs.
            if batch_decide is not None and autonomous:
                next_times=list(wakes.values())+[p['time'] for p in s['pending']]
                if s['world'] is not None:next_times += [b['until'] for b in s['world']['busy'].values()]
                next_times += practice.due_times(s.get('civilization',{}))
                wakes[force_actor]=min(next_times)
                # Only the player's wake can move earlier. When an existing
                # event wins, retain its original order and exact record.
                if native_pause is not None:
                    if s['time']+native_pause<wakes[force_actor]:
                        wakes[force_actor]=s['time']+native_pause
                    else:native_pause=None
            else:wakes[force_actor]=s['time']
        completions=practice.due_times(s.get('civilization',{}))
        t=min(([p['time'] for p in s['pending']]+list(wakes.values())+[b['until'] for b in s['world']['busy'].values()] if s['world'] is not None else [p['time'] for p in s['pending']]+list(wakes.values()))+completions); s['time']=t
        if s['world'] is not None: world.complete(s['world'],t)
        if 'civilization' in s:civ.advance(s['civilization'],t,s.get('routine_actor'))
        due=[p for p in s['pending'] if p['time']==t]; actors=sorted({p['actor'] for p in due}|{a for a,w in wakes.items() if w==t})
        for p in due:
            obs={'id':p['id'],'text':p['text']}; s['inbox'][p['actor']].append(obs); memory.observe(s['memory'][p['actor']],obs,t)
        frozen_civ=deepcopy(s.get("civilization"));frozen_world=deepcopy(s["world"]) if frozen_civ is not None else None
        # A targeted player utterance is a conditional current stimulus, not
        # previous knowledge. Only legal, awake, free, actually co-located
        # recipients can choose a response in this same batch. No new row,
        # fabricated memory/evidence ID, or extra player action is introduced.
        speech_targets=set()
        if batch_decide is not None and force_actor in actors and isinstance(interactive_action,dict) and interactive_action.get('kind')=='say' and s['world'] is not None:
            targets=interactive_action.get('targets');words=interactive_action.get('text')
            if (isinstance(targets,list) and targets and
                    all(isinstance(x,str) and x in s['actors'] and x!=force_actor for x in targets) and len(targets)==len(set(targets)) and
                    isinstance(words,str) and 0<len(words)<=2000 and words.strip() and
                    set(targets)<=set(world.view(s['world'],force_actor)['nearby']) and
                    not s['cognition'][force_actor]['sleeping'] and
                    not practice.active(s.get('civilization',{}),force_actor)):
                speech_targets={a for a in targets if not s['cognition'][a]['sleeping'] and not practice.active(s.get('civilization',{}),a)}
                if speech_targets:
                    # The directed stimulus precedes the recipient's reply;
                    # settle the exact player action before any dependent NPC.
                    actors=[force_actor]+sorted((set(actors)|speech_targets)-{force_actor})
        # A stationary native scene can bring one present resident into
        # this already scheduled batch. No clock change, player utterance,
        # invented observation, economic action or remote activation.
        if native_initiative is not None:
            other=native_initiative
            check(autonomous and batch_decide is not None and force_actor in actors and
                  interactive_action=={'kind':'wait'} and isinstance(other,str) and other not in actors and
                  s['world'] is not None and other in world.view(s['world'],force_actor)['nearby'] and
                  all(not s['cognition'][a]['sleeping'] and not practice.active(s.get('civilization',{}),a)
                      for a in (force_actor,other)), 'invalid native initiative')
            actors=[force_actor]+sorted((set(actors)|{other})-{force_actor})
        packets=[self.packet(s,a) for a in actors]
        if speech_targets:
            # The denomination is trusted root metadata, not an actor's guess.
            from presentation_units import currency_for_metadata
            denomination=currency_for_metadata(json.loads(self.db.execute('SELECT body FROM log WHERE seq=1').fetchone()[0]))
        for p in packets:
            if p['actor'] not in speech_targets:continue
            # All extra context is from this recipient's own immediate place
            # or their own authored job posting. No private profiles of others.
            place=p['world']['place'];loc=s['world']['places'].get(place,{})
            p['pending_speech']={'speaker':force_actor,'text':words,'condition':'player_utterance_must_settle_first',
                'place_label':str(loc.get('label',place))[:120],
                'routes':[str(s['world']['places'].get(r['to'],{}).get('label',r['to']))[:120] for r in p['world'].get('routes',[])][:12],
                'currency_name':denomination,
                'own_jobs':[{'label':str(j.get('label',''))[:120],
                             'open':j.get('capacity',0)>(j.get('used',0) if j.get('period')==t//1440 else 0),
                             'remaining':max(0,j.get('capacity',0)-(j.get('used',0) if j.get('period')==t//1440 else 0)),
                             'wage':j.get('wage'),
                             'funded':s.get('civilization',{}).get('cash',{}).get(p['actor'],0)>=j.get('wage',0)}
                            for j in (s.get('civilization',{}).get('jobs') or {}).values() if j.get('place')==place and j.get('employer')==p['actor']][:12]}

        if batch_decide is not None:
            replies=batch_decide(deepcopy(packets))
            check(isinstance(replies,list) and len(replies)==len(packets),"invalid batch replies")
        else:
            with ThreadPoolExecutor(max_workers=workers) as pool: replies=list(pool.map(decide,packets))
        results=[]; cognition={}; gift_receipts=[]; disciple_receipts=[]
        for a,r in zip(actors,replies):
            if (speech_targets or native_initiative is not None) and a==force_actor:
                check(isinstance(r,dict) and r.get('action')==interactive_action,'interactive utterance changed before settlement')
            if a in speech_targets:
                # Never commit an answer based on a failed/changed stimulus.
                check(results and results[0]['actor']==force_actor and results[0]['status']=='accepted','conversation stimulus not settled')
            if observer: observer('validating',dict(actor=a,reply=deepcopy(r)))
            check(isinstance(r,dict) and set(r)=={'action','beliefs'},'invalid reply'); action=r['action']; kind=action['kind']; check(kind in ('wait','say','take','eat','rest','wake','goal') or (s['world'] is not None and kind in world.FIELDS) or ('civilization' in s and kind in civ.FIELDS) or (kind=='domain_gift_response' and (s.get('domain') or {}).get('schema') in ('TW-domain-4','TW-domain-5')) or (kind=='domain_disciple_response' and (s.get('domain') or {}).get('schema')=='TW-domain-5'),'invalid action')
            if native_pause is not None and a==force_actor:
                check(native_scene is not None and action==interactive_action=={'kind':'wait'},'invalid native pause action')
            if a==native_initiative:
                check(native_scene is not None and not r['beliefs'] and
                      (action=={'kind':'rest'} or kind=='say' and action.get('targets')==[force_actor]
                       and isinstance(action.get('text'),str) and action['text'].strip()),
                      'invalid native initiative action')
            if kind in civ.PRACTICE_FIELDS:check('progression' in s.get('civilization',{}),'practice unavailable in legacy world')
            if 'civilization' in s:check(kind in {'wait','say','rest','wake','goal','move'} or kind in civ.FIELDS or kind in ('domain_gift_response','domain_disciple_response'),'legacy economic action unavailable in M8 world')
            check(set(action)==({**world.FIELDS,**(civ.FIELDS if 'civilization' in s else {}),'wait':{'kind'},'say':{'kind','targets','text'},'take':{'kind','resource'},'eat':{'kind','resource'},'rest':{'kind'},'wake':{'kind'},'goal':{'kind','goal'},'domain_gift_response':{'kind','offer','accept'},'domain_disciple_response':{'kind','offer','accept'}})[kind],'invalid action fields')
            known={x['id'] for x in s['inbox'][a]}; check(isinstance(r['beliefs'],list),'invalid beliefs')
            for b in r['beliefs']:
                check(set(b)=={'claim','confidence','evidence'} and isinstance(b['claim'],str) and isinstance(b['confidence'],(float,int)) and math.isfinite(b['confidence']) and 0<=b['confidence']<=1 and isinstance(b['evidence'],list) and b['evidence'] and set(b['evidence'])<=known,'invalid belief evidence')
            status='accepted';reason=None
            if kind=='say': check(isinstance(action['text'],str) and isinstance(action['targets'],list) and set(action['targets'])<=set(s['actors']) and a not in action['targets'],'invalid recipients')
            if kind=='goal': check(any(g['id']==action['goal'] and not g.get('done') for g in s['cognition'][a]['goals']),'unknown or completed goal')
            if kind=='eat': check(action['resource']=='food:'+a,'not actor food')
            if practice.active(s.get('civilization',{}),a) and kind not in ('wait','civ_practice_cancel'):
                status='conflict';reason='ongoing practice occupies this actor'
            elif kind=='domain_gift_response':
                from domain_gifts import answer
                from domain_ledger import DomainError
                try:
                    next_domain,receipt=answer(s['domain'],a,action,t,s['world'],frozen_world)
                except DomainError as error:status='conflict';reason=str(error)[:200]
                else:s['domain']=next_domain;gift_receipts.append(receipt)
            elif kind=='domain_disciple_response':
                from domain_disciples import answer
                from domain_ledger import DomainError
                try:next_domain,receipt=answer(s['domain'],a,action,t,s['world'],s['civilization'],frozen_world,frozen_civ,base+1)
                except DomainError as error:status='conflict';reason=str(error)[:200]
                else:s['domain']=next_domain;disciple_receipts.append(receipt)
            elif 'civilization' in s and kind in civ.FIELDS:
                candidate_civ=deepcopy(s['civilization'])
                try:
                    civ.apply(deepcopy(frozen_civ),a,action,t,frozen_world)
                    civ.apply(candidate_civ,a,action,t,s['world'])
                except (ValueError,TypeError,KeyError) as error:status='conflict';reason=str(error)[:200] if isinstance(error,ValueError) else "invalid civilization data"
                else:s['civilization']=candidate_civ
                if status=='conflict':civ.on_conflict(s['civilization'],a,kind,reason,t)
            elif s['world'] is not None:
                candidate=deepcopy(s['world'])
                try: world.apply(candidate,a,action,t)
                except ValueError: status='conflict'
                else: s['world']=candidate
            if kind in ('take','eat') and status=='accepted':
                check(action['resource'] in s['resources'],'unknown resource')
                if s['resources'][action['resource']]>0: s['resources'][action['resource']]-=1
                else: status='conflict'
            phys_action={'kind':'eat'} if kind=='civ_consume' and action.get('resource')=='food' else action
            cognition[a]=cog.settle(cog.advance(s['cognition'][a],t,a==s.get('routine_actor')),phys_action,status)
            if 'civilization' in s:cognition[a]['hunger']=s['civilization']['people'][a]['drives']['hunger']
            results.append(dict(id=f'b{base}:{a}',actor=a,action=action,beliefs=r['beliefs'],status=status))
            if reason is not None:results[-1]['reason']=reason
            if observer: observer('validated',deepcopy(results[-1]))
        if (s.get('domain') or {}).get('schema')=='TW-domain-5':
            from domain_disciples import reconcile
            s['domain'],ended=reconcile(s['domain'],s['civilization'],t,base+1);disciple_receipts+=ended
        with self.db:
            self.db.execute('BEGIN IMMEDIATE'); check(self.db.execute('SELECT COUNT(*) FROM log').fetchone()[0]==base,'stale batch')
            event=dict(kind='batch',time=t,consumed=[p['id'] for p in due],observations=due,results=results,cognition=cognition,social=social.settle(s['social'],results,t),world=s['world'],memory_cursors={a:s['memory'][a]['revision'] for a in actors})
            if 'civilization' in s:event['civilization']=s['civilization']
            if gift_receipts:event['domain_gift_receipts']=gift_receipts
            if disciple_receipts:event['domain_disciple_receipts']=disciple_receipts
            if speech_targets:
                event['interactive_speech']={'schema':'tw.addressed-speech/1','speaker':force_actor,'targets':sorted(speech_targets)}
            if native_pause is not None:event['native_pause']=native_pause
            if native_initiative is not None:
                event['native_initiative']=native_initiative
            if native_scene is not None:
                check(force_actor is not None and callable(native_scene),'native scene requires a bound actor and validated proposal callback')
                # Hook is local, trusted and read-only. Any exception rolls
                # back the entire transaction; no state/prose partial write.
                proposed=native_scene(deepcopy(event))
                event['native_scene']=validated_native_scene(proposed,event,self.records(),force_actor)
            self.append(event)
        return results
    def verify(self):
        prev=''
        for body,h in self.db.execute('SELECT body,hash FROM log ORDER BY seq'):
            check(hashlib.sha256((prev+body).encode()).hexdigest()==h,'hash mismatch'); prev=h
        s=self.state()
        if 'civilization' in s:check(civ.conservation(s['civilization'])['ok'],'civilization ledger mismatch')
        return s
    def fork(self,path,through=None):
        check(not Path(path).exists(),'destination exists'); rows=self.records(); n=len(rows) if through is None else through; check(1<=n<=len(rows),'invalid fork point'); child=type(self)(path)
        with child.db:
            for e in rows[:n]: child.append(e)
        return child
