"""V4.1 experimental discrete-event kernel. Trusted host owns database; agents receive packets only."""
import sqlite3, json, hashlib, math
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
    def step(self, decide, workers=4, autonomous=False, observer=None, force_actor=None, batch_decide=None, interactive_action=None):
        s=self.state(); base=self.db.execute('SELECT COUNT(*) FROM log').fetchone()[0]; check(s['pending'] or autonomous or force_actor is not None or (s['world'] and s['world']['busy']),'no pending events'); wakes={a:max(s['time'],cog.next_wake(c),c['at']+30 if 'civilization' in s and not c['sleeping'] else 0) for a,c in s['cognition'].items()} if autonomous else {}
        if force_actor is not None:
            check(force_actor in s['actors'],'unknown interactive actor')
            # Lite interactive action joins next naturally occurring batch rather than
            # looping repeatedly at the current instant and starving distant NPCs.
            if batch_decide is not None and autonomous:
                next_times=list(wakes.values())+[p['time'] for p in s['pending']]
                if s['world'] is not None:next_times += [b['until'] for b in s['world']['busy'].values()]
                next_times += practice.due_times(s.get('civilization',{}))
                wakes[force_actor]=min(next_times)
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
            if (isinstance(targets,list) and targets and len(targets)==len(set(targets)) and
                    all(isinstance(x,str) and x in s['actors'] and x!=force_actor for x in targets) and
                    isinstance(words,str) and 0<len(words)<=2000 and words.strip() and
                    set(targets)<=set(world.view(s['world'],force_actor)['nearby']) and
                    not s['cognition'][force_actor]['sleeping'] and
                    not practice.active(s.get('civilization',{}),force_actor)):
                speech_targets={a for a in targets if not s['cognition'][a]['sleeping'] and not practice.active(s.get('civilization',{}),a)}
                if speech_targets:
                    # The directed stimulus precedes the recipient's reply;
                    # settle the exact player action before any dependent NPC.
                    actors=[force_actor]+sorted((set(actors)|speech_targets)-{force_actor})
        packets=[self.packet(s,a) for a in actors]
        for p in packets:
            if p['actor'] not in speech_targets:continue
            # All extra context is from this recipient's own immediate place
            # or their own authored job posting. No private profiles of others.
            place=p['world']['place'];loc=s['world']['places'].get(place,{})
            p['pending_speech']={'speaker':force_actor,'text':words,'condition':'player_utterance_must_settle_first',
                'place_label':str(loc.get('label',place))[:120],
                'routes':[str(s['world']['places'].get(r['to'],{}).get('label',r['to']))[:120] for r in p['world'].get('routes',[])][:12],
                'own_jobs':[{'label':str(j.get('label',''))[:120],'open':j.get('capacity',0)>(j.get('used',0) if j.get('period')==t//1440 else 0)} for j in (s.get('civilization',{}).get('jobs') or {}).values() if j.get('place')==place and j.get('employer')==p['actor']][:12]}

        if batch_decide is not None:
            replies=batch_decide(deepcopy(packets))
            check(isinstance(replies,list) and len(replies)==len(packets),"invalid batch replies")
        else:
            with ThreadPoolExecutor(max_workers=workers) as pool: replies=list(pool.map(decide,packets))
        results=[]; cognition={}; gift_receipts=[]; disciple_receipts=[]
        for a,r in zip(actors,replies):
            if speech_targets and a==force_actor:
                check(isinstance(r,dict) and r.get('action')==interactive_action,'interactive utterance changed before settlement')
            if a in speech_targets:
                # Never commit an answer based on a failed/changed stimulus.
                check(results and results[0]['actor']==force_actor and results[0]['status']=='accepted','conversation stimulus not settled')
            if observer: observer('validating',dict(actor=a,reply=deepcopy(r)))
            check(isinstance(r,dict) and set(r)=={'action','beliefs'},'invalid reply'); action=r['action']; kind=action['kind']; check(kind in ('wait','say','take','eat','rest','wake','goal') or (s['world'] is not None and kind in world.FIELDS) or ('civilization' in s and kind in civ.FIELDS) or (kind=='domain_gift_response' and (s.get('domain') or {}).get('schema') in ('TW-domain-4','TW-domain-5')) or (kind=='domain_disciple_response' and (s.get('domain') or {}).get('schema')=='TW-domain-5'),'invalid action')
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
