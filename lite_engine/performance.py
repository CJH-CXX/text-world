"""Opt-in verified event replay cache. Does not change the SQLite log or simulation.
No persistent checkpoint is trusted; the first open always validates the complete chain.
"""
import hashlib,json,sqlite3,threading
from collections import OrderedDict
from copy import deepcopy
from pathlib import Path
from engine import cognition as cog,memory,social,civilization as civ,narrative
from engine.acwk import Kernel,check
from lite import LiteWorld

EMPTY=''
def _root(event):
    check(event.get('kind')=='root','missing root')
    actors=event['actors']
    s=dict(time=0,actors=actors,resources=event['resources'],inbox={a:[] for a in actors},beliefs={a:{} for a in actors},
           pending=[],history={a:[] for a in actors},world=event.get('world'))
    if 'civilization'in event:s['civilization']=event['civilization']
    if cog.routine_actor(event):s['routine_actor']=cog.routine_actor(event)
    from domain_ledger import seed_at,initialize
    seed=seed_at(event)
    if seed is not None:s['domain']=initialize(seed)
    s['social']={a:social.initial(p) for a,p in actors.items()}
    s['memory']={a:memory.initial() for a in actors}
    s['cognition']={a:cog.initial(p) for a,p in actors.items()}
    return s

def _apply(s,e):
    """Exact M9 state replay reducer: no actions or logic are decided here."""
    if e['kind']=='schedule':s['pending'].append(e)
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
        if 'civilization'in e:s['civilization']=e['civilization']
        s['social'].update(e.get('social',{}));s['world']=e.get('world',s['world']);s['time']=e['time'];s['cognition'].update(e.get('cognition',{}))
        ids=set(e['consumed']);s['pending']=[p for p in s['pending'] if p['id'] not in ids]
        for p in e['observations']:
            obs={'id':p['id'],'text':p['text']};s['inbox'][p['actor']].append(obs);memory.observe(s['memory'][p['actor']],obs,e['time'])
        for r in e['results']:
            a=r['actor'];s['history'][a].append(r)
            for b in r['beliefs']:
                s['beliefs'][a][b['claim']]=b;memory.revise(s['memory'][a],b,e['time'])
            s['memory'][a]['cursor']=e.get('memory_cursors',{}).get(a,s['memory'][a]['cursor'])
            if r['status']=='accepted' and r['action']['kind'] in ('take','eat'):s['resources'][r['action']['resource']]-=1
            if r['status']=='accepted' and r['action']['kind']=='say':
                for target in r['action']['targets']:
                    obs={'id':r['id'],'text':r['action']['text'],'speaker':a};s['inbox'][target].append(obs);memory.observe(s['memory'][target],obs,e['time'])
        if e.get('domain_gift_receipts'):
            from domain_gifts import observe_responses
            observe_responses(s,e)
        if e.get('domain_disciple_receipts'):
            from domain_disciples import observe_responses
            observe_responses(s,e)

class FastKernel(Kernel):
    """One serialized connection; on external DB commits or untracked edits invalidate."""
    def __init__(self,path):
        self.db=sqlite3.connect(path,check_same_thread=False)
        self.db.execute('PRAGMA journal_mode=WAL')
        # Same append-only schema, no sidecar truth or alternate writer.
        self.db.executescript("""CREATE TABLE IF NOT EXISTS log(seq INTEGER PRIMARY KEY, body TEXT NOT NULL, hash TEXT NOT NULL);
        CREATE TRIGGER IF NOT EXISTS no_update BEFORE UPDATE ON log BEGIN SELECT RAISE(ABORT,'append only'); END;
        CREATE TRIGGER IF NOT EXISTS no_delete BEFORE DELETE ON log BEGIN SELECT RAISE(ABORT,'append only'); END;""")
        self._cache=None;self._appends=0;self._step_tip=None
        self.stats={'full_replays':0,'incremental_replays':0,'rows_verified':0}

    def append(self,event):
        if self._step_tip is not None:
            # Revalidate external/same-connection changes inside the append transaction.
            verified=self._run()
            check((verified['seq'],verified['tip'])==self._step_tip,'stale batch: verified prefix changed')
        before=self.db.total_changes
        super().append(event)
        self._appends+=self.db.total_changes-before

    def _version(self):
        return self.db.execute('PRAGMA data_version').fetchone()[0]

    def _tip(self):
        row=self.db.execute('SELECT seq,hash FROM log ORDER BY seq DESC LIMIT 1').fetchone()
        return tuple(row) if row else (0,EMPTY)

    def _run(self,through=None,cache_allowed=True):
        v=self._version();last,tip=self._tip()
        check(self.db.execute('SELECT count(*) FROM log').fetchone()[0]==last,'non-contiguous log sequence')
        target=last if through is None else through
        check(type(target)is int and 0<=target<=last,'invalid history point')
        old=self._cache
        reusable=(cache_allowed and old is not None and v==old['version'] and old['seq']<=target
           and self.db.total_changes-old['changes']==self._appends-old['appends'])
        if reusable and old['seq']:
            row=self.db.execute('SELECT hash FROM log WHERE seq=?',(old['seq'],)).fetchone()
            reusable=row is not None and row[0]==old['tip']
        if reusable and target==old['seq']:
            return old
        if reusable:
            n=old['seq'];prev=old['tip'];s=deepcopy(old['state']);prefix=old['prefix'].copy();summaries=list(old['system_rows'])
            self.stats['incremental_replays']+=1
        else:
            n=0;prev=EMPTY;s=None;prefix=hashlib.sha256(b'[');summaries=[]
            self.stats['full_replays']+=1
        for seq,body,h in self.db.execute('SELECT seq,body,hash FROM log WHERE seq>? AND seq<=? ORDER BY seq',(n,target)):
            check(seq==n+1,'non-contiguous log sequence')
            check(hashlib.sha256((prev+body).encode()).hexdigest()==h,'hash mismatch')
            e=json.loads(body)
            if n==0:s=_root(e)
            elif e['kind']=='civ_org_migration':
                from organization_migration import apply_event
                root=json.loads(self.db.execute('SELECT body FROM log WHERE seq=1').fetchone()[0]);apply_event(s,root,e,seq)
            else:_apply(s,e)
            # Narrow projection, solely for the optional existing system reward/receipt API.
            summary={'kind':e['kind']}
            if e['kind']=='batch':
                summary['results']=[{'id':x['id'],'actor':x['actor'],'status':x['status'],'action':x['action']}
                    for x in e['results'] if x['action']['kind']=='civ_harvest' and x['action'].get('resource')=='water']
            if 'textworld_receipt'in e:summary['textworld_receipt']=e['textworld_receipt']
            summaries.append(summary)
            if n:prefix.update(b',')
            prefix.update(narrative.canon(e).encode());n=seq;prev=h
            self.stats['rows_verified']+=1
        check(n==target,'log changed during replay')
        # Imported domains are optional. Every verified prefix recomputes
        # its extension transactions from immutable M9 evidence. Ordinary
        # legacy worlds keep the existing fast replay path.
        if s is not None and ('domain' in s or any(e.get('kind') in ('domain_tx','actor_spawn','domain_gift','domain_rule_config','domain_disciple') or e.get('domain_gift_receipts') or e.get('domain_disciple_receipts') for e in summaries)):
            from domain_ledger import replay
            verified_rows=[json.loads(body) for (body,) in self.db.execute('SELECT body FROM log WHERE seq<=? ORDER BY seq',(target,))]
            s['domain']=replay(verified_rows)
        if s is not None and 'civilization'in s:check(civ.conservation(s['civilization'])['ok'],'civilization ledger mismatch')
        return dict(seq=target,tip=prev,state=s,prefix=prefix,version=v,changes=self.db.total_changes,appends=self._appends,system_rows=summaries)

    def _verified(self,through=None):
        # A caller-owned write transaction can see uncommitted events. Replay them
        # without publishing a cache; rollback therefore cannot pollute it.
        if self.db.in_transaction:return self._run(through)
        for _ in range(3):
            self.db.execute('BEGIN')
            try:r=self._run(through)
            except BaseException:
                self.db.rollback();self._cache=None;raise
            self.db.commit()
            if self._version()==r['version']:
                if through is None:self._cache=r
                return r
            self._cache=None
        raise ValueError('concurrent world writes; reload')

    def state(self,through=None):
        r=self._verified(through)
        check(r['state'] is not None,'missing root')
        return deepcopy(r['state'])

    def verify(self):
        return self.state()

    def revision(self):
        return self._verified()['seq']

    def record_at(self,seq):
        check(type(seq)is int and seq>=1,'invalid record sequence')
        return self.records_range(seq-1,seq)[0]

    def records_range(self,after=0,through=None):
        owned=not self.db.in_transaction
        if owned:self.db.execute('BEGIN')
        try:
            r=self._run()
            n=r['seq'] if through is None else through
            check(type(after)is int and type(n)is int and 0<=after<=n<=r['seq'],'invalid record range')
            out=[json.loads(a[0]) for a in self.db.execute('SELECT body FROM log WHERE seq>? AND seq<=? ORDER BY seq',(after,n))]
            if owned:
                self.db.commit()
                if self._version()==r['version']:self._cache=r
                else:self._cache=None
            return out
        except BaseException:
            if owned:self.db.rollback();self._cache=None
            raise

    def records(self):
        # Original public list API, independent parsed snapshots.
        return self.records_range()

    def system_event_rows(self):
        return deepcopy(self._verified()['system_rows'])

    def prefix_digest(self,through):
        r=self._verified(through);h=r['prefix'].copy();h.update(b']');return h.hexdigest()

    def collect(self,mode='god',actor=None,after=0,through=None):
        """Use original narrative collector, replacing only irrelevant prefix.
        Prefix hash is computed from genuine verified records."""
        own=not self.db.in_transaction
        if own:self.db.execute('BEGIN')
        try:
            r=self._run();n=r['seq'] if through is None else through
            check(type(after)is int and type(n)is int and 0<=after<=n<=r['seq'] and n>=1,'invalid cursor')
            root=json.loads(self.db.execute('SELECT body FROM log WHERE seq=1').fetchone()[0])
            # Last world and civilization before the cursor are necessary for
            # arrivals, organization changes and environmental transfers.
            rows=[{}]*(max(1,after));rows[0]=root
            needs_world,needs_civ=True,True
            for seq,body in self.db.execute('SELECT seq,body FROM log WHERE seq>1 AND seq<=? ORDER BY seq DESC',(after,)):
                e=json.loads(body)
                if (needs_world and e.get('kind')=='batch') or (needs_civ and 'civilization'in e):
                    rows[seq-1]=e
                    if e.get('kind')=='batch':needs_world=False
                    if 'civilization'in e:needs_civ=False
                if not (needs_world or needs_civ):break
            # Spawn rows establish dynamic actor identities even when older
            # than the requested story cursor; retaining only the latest
            # state would lose the fact of arrival and visibility scope.
            if (r['state'].get('domain') or {}).get('schema') in ('TW-domain-3','TW-domain-4','TW-domain-5'):
                for seq,body in self.db.execute('SELECT seq,body FROM log WHERE seq>1 AND seq<=? ORDER BY seq',(after,)):
                    e=json.loads(body)
                    if e.get('kind')=='actor_spawn':rows[seq-1]=e
            rows.extend(json.loads(p[0]) for p in self.db.execute('SELECT body FROM log WHERE seq>? AND seq<=? ORDER BY seq',(max(after,1),n)))
            class Window:
                def records(self):return rows
            out=narrative.collect(Window(),mode,actor,after,n)
            q=r if n==r['seq'] else self._run(n)
            h=q['prefix'].copy();h.update(b']');out['source_hash']=h.hexdigest()
            if own:
                self.db.commit()
                if self._version()==r['version']:self._cache=r
                else:self._cache=None
            return out
        except BaseException:
            if own:self.db.rollback();self._cache=None
            raise

    def step(self,*args,**kw):
        r=self._verified();self._step_tip=(r['seq'],r['tip'])
        try:return super().step(*args,**kw)
        finally:self._step_tip=None

class VerifiedWorldPool:
    """Opt-in Android process-local bounded pool with an exclusive lease."""
    def __init__(self,max_worlds=2):
        check(type(max_worlds)is int and 1<=max_worlds<=4,'invalid world cache capacity')
        self.max=max_worlds;self.lock=threading.RLock();self.cache=OrderedDict();self.active=False

    @staticmethod
    def _identity(p):
        st=p.stat();return (st.st_dev,st.st_ino)

    def acquire(self,path):
        p=Path(path).resolve();self.lock.acquire()
        if self.active:
            self.lock.release();raise ValueError('nested world lease not supported')
        self.active=True
        try:
            if p in self.cache:
                kid,k=self.cache.pop(p)
                if not p.exists() or self._identity(p)!=kid:
                    k.db.close();k=None
                else:
                    self.cache[p]=(kid,k);return k
            k=FastKernel(p);self.cache[p]=(self._identity(p),k)
            while len(self.cache)>self.max:
                _,(_,old)=self.cache.popitem(last=False);old.db.close()
            return k
        except BaseException:
            self.active=False;self.lock.release();raise

    def release(self,k):
        try:
            if k.db.in_transaction:
                k.db.rollback();k._cache=None
        finally:self.active=False;self.lock.release()

    def evict(self,path):
        """Discard precisely one idle world connection; never wait behind a lease."""
        p=Path(path).resolve()
        check(self.lock.acquire(blocking=False),'world pool is busy')
        try:
            check(not self.active,'release world lease before evicting a world')
            row=self.cache.pop(p,None)
            if row is not None:row[1].db.close()
        finally:self.lock.release()

    def close(self):
        with self.lock:
            check(not self.active,'release world lease before closing pool')
            for _,k in self.cache.values():k.db.close()
            self.cache.clear()

class FastWorld(LiteWorld):
    """LiteWorld-equivalent public surface with optional connection pool."""
    def __init__(self,path,model_client=None,offline=False,mode=None,pool=None):
        self.pool=pool;self.kernel=pool.acquire(path) if pool is not None else FastKernel(path)
        try:
            self.client=model_client;self.offline=offline;self.closed=False
            self.kernel.db.execute('CREATE TABLE IF NOT EXISTS lite_settings (key TEXT PRIMARY KEY,value TEXT NOT NULL)')
            self.kernel.db.commit();row=self.kernel.db.execute("SELECT value FROM lite_settings WHERE key='mode'").fetchone()
            self.mode=row[0] if row else 'ultra';self.calls=[];self.routes={};self.decision_issues={}
            if mode is not None:self.set_mode(mode)
            self.kernel.revision() # Validate before any metadata/read endpoint uses this lease.
        except BaseException:
            self.close();raise

    def close(self):
        if getattr(self,'closed',False):return
        self.closed=True;self.client=None
        if self.pool is not None:self.pool.release(self.kernel)
        else:self.kernel.db.close()

    def step(self,player=None,action=None,expected_revision=None,*,routine=False):
        if (player is None)!=(action is None):raise ValueError('interactive turn must supply player and action together')
        before=self.kernel.revision()
        if expected_revision is not None and expected_revision!=before:raise ValueError('stale revision; refresh before retrying')
        results=self.kernel.step(None,autonomous=True,force_actor=player,
            batch_decide=lambda packets:self.decide_batch(packets,player,action,routine=routine),interactive_action=action)
        s=self.kernel.verify()
        return {'time':s['time'],'mode':self.mode,'offline':self.offline,'before':before,
                'through':self.kernel.revision(),'routes':dict(self.routes),'calls':list(self.calls),'decision_issues':dict(self.decision_issues),'results':results}

    def story(self,actor=None,after=0):
        return narrative.render(self.kernel.collect('actor' if actor else 'god',actor,after),title='文字世界')

def revision(k):
    return k.revision() if hasattr(k,'revision') else len(k.records())

def record(k,seq):
    return k.record_at(seq) if hasattr(k,'record_at') else k.records()[seq-1]

def collect(k,mode='god',actor=None,after=0,through=None):
    return k.collect(mode,actor,after,through) if hasattr(k,'collect') else narrative.collect(k,mode,actor,after,through)

def narrative_rows(k,after,through):
    """Row positions retained for absolute B refs; only fetch actual requested window."""
    if not hasattr(k,'records_range'):return k.records()
    check(type(after)is int and type(through)is int and 0<=after<=through<=k.revision(),'invalid cursor')
    if after==0:return k.records_range(0,through)
    return [k.record_at(1)]+[{}]*(after-1)+k.records_range(after,through)
