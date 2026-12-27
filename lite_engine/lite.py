"""Direct M9 engine reuse: shared transactional chronicle, configurable decision routing."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
import os
import math
import urllib.request
import sqlite3
from pathlib import Path
from engine.acwk import Kernel
from engine import civilization, genesis, narrative, world
from engine.runtime import RuleAgent, open_model

MODES = ('ultra', 'multi')
PROVIDER_URL = 'https://api.deepseek.com/chat/completions'
MODEL = 'deepseek-flash'
# Inherited public action contracts, not arbitrary generated code.
COMMON = {'wait':{'kind'}, 'say':{'kind','targets','text'}, 'rest':{'kind'}, 'wake':{'kind'}, 'goal':{'kind','goal'}}
LEGACY = {'eat':{'kind','resource'}, 'take':{'kind','resource'}}
def fields(p):
    return {**COMMON, **({'move': world.FIELDS['move'], **civilization.FIELDS} if 'civilization' in p else {**world.FIELDS,**LEGACY})}

def validate(p, reply):
    if not isinstance(reply,dict) or set(reply) != {'action','beliefs'}: raise ValueError('invalid reply envelope')
    a = reply['action']; b = reply['beliefs']
    if not isinstance(a,dict) or not isinstance(a.get('kind'),str) or a['kind'] not in fields(p) or set(a) != fields(p)[a['kind']]:
        raise ValueError('invalid action')
    if a['kind']=='say':
        if not isinstance(a['text'],str) or not a['text'].strip() or len(a['text'])>2000 or not isinstance(a['targets'],list) or not a['targets'] or not all(isinstance(t,str) and t in (p.get('world') or {}).get('nearby',[]) and t!=p['actor'] for t in a['targets']):
            raise ValueError('recipient is not in private local perception')
    if not isinstance(b,list): raise ValueError('invalid beliefs')
    known={v['id'] for v in p['observations']}
    for x in b:
        if not isinstance(x,dict) or set(x)!={'claim','confidence','evidence'} or not isinstance(x['claim'],str) or not isinstance(x['confidence'],(int,float)) or not math.isfinite(x['confidence']) or not 0<=x['confidence']<=1 or not isinstance(x['evidence'],list) or not x['evidence'] or not all(isinstance(y,str) and y in known for y in x['evidence']):
            raise ValueError('belief evidence is not owned by actor')
    return reply

class ResponseUsageError(ValueError):
    """Even malformed model output may be billed. Never expose the raw text or key."""
    def __init__(self, usage):
        super().__init__('模型回执内容不可用，未推进世界；已有用量仍记账')
        self.usage=usage if isinstance(usage,dict) else {}

class DeepSeek:
    def __init__(self, key, model=MODEL, timeout=60):
        if not isinstance(key,str) or not (1<=len(key)<=4096) or any(not 33<=ord(c)<=126 for c in key): raise ValueError('DeepSeek key missing or invalid')
        self.key=key; self.model=model; self.timeout=timeout
    def __call__(self, instruction, packet, max_tokens):
        body={'model':self.model,'messages':[{'role':'system','content':instruction+' Return only valid JSON.'},{'role':'user','content':json.dumps(packet,ensure_ascii=False,allow_nan=False)}],'response_format':{'type':'json_object'},'max_tokens':max_tokens,'stream':False}
        if self.model==MODEL: body['thinking']={'type':'disabled'}
        req=urllib.request.Request(PROVIDER_URL,data=json.dumps(body).encode(),headers={'Authorization':'Bearer '+self.key,'Content-Type':'application/json'})
        with open_model(req,self.timeout) as r: obj=json.load(r)
        usage=obj.get('usage') if isinstance(obj,dict) else None
        try:
            choice=obj['choices'][0]
            if choice.get('finish_reason')=='length':raise ValueError('truncated')
            value=json.loads(choice['message']['content'])
        except (IndexError,KeyError,TypeError,ValueError):
            raise ResponseUsageError(usage) from None
        return value, usage if isinstance(usage,dict) else {}

RULE = ('You decide as an actual resident, not an author or servant of the player. '
        'Advance own needs, long-term goals, values, interests; other people have independent lives. '
        'Consider only the supplied private view and observation IDs. Never invent world resources, completed actions, or unobserved knowledge. '
        'The kernel settles simultaneous intents, not you. One action per actor. Reply object {action,beliefs}; beliefs are {claim,confidence,evidence:[own observation IDs]}.')
def private_instruction(packet):
    return RULE+' Allowed action field names: '+json.dumps({k:sorted(v) for k,v in fields(packet).items()})

class LiteWorld:
    """Caller uses a single connection; all database mutations take place on caller's thread."""
    def __init__(self,path,model_client=None,offline=False,mode=None):
        self.kernel=Kernel(path);self.client=model_client;self.offline=offline
        self.kernel.db.execute('CREATE TABLE IF NOT EXISTS lite_settings (key TEXT PRIMARY KEY,value TEXT NOT NULL)')
        self.kernel.db.commit()
        row=self.kernel.db.execute("SELECT value FROM lite_settings WHERE key='mode'").fetchone()
        self.mode=row[0] if row else 'ultra'
        if mode is not None:self.set_mode(mode)
        self.calls=[];self.routes={}
    def close(self):self.kernel.db.close()
    def set_mode(self,mode):
        if mode not in MODES:raise ValueError('mode must be ultra or multi')
        with self.kernel.db:
            self.kernel.db.execute("INSERT OR REPLACE INTO lite_settings VALUES('mode',?)",(mode,))
        self.mode=mode
    def initialize(self,manifest,confirmed=False):return genesis.initialize(self.kernel,manifest,confirmed)
    def view(self,actor):
        return self.kernel.packet(self.kernel.state(),actor)
    def import_save(self,source):
        # Import is lossless append-only history, never overwrites a destination world.
        original=Kernel.__new__(Kernel)
        original.db=sqlite3.connect(Path(source).resolve().as_uri()+"?mode=ro",uri=True)
        try:
            original.verify()
            rows=original.records()
            with self.kernel.db:
                self.kernel.db.execute('BEGIN IMMEDIATE')
                if self.kernel.records():raise ValueError('destination already initialized')
                for event in rows:self.kernel.append(event)
            self.kernel.verify()
        finally:original.db.close()
    def _invoke(self,label,instruction,packet,limit):
        try:
            reply,usage=self.client(instruction,deepcopy(packet),limit)
        except Exception:
            self.calls.append({'route':label,'status':'failed'});raise
        self.calls.append({'route':label,'status':'received','usage':{k:v for k,v in usage.items() if k in ('prompt_tokens','completion_tokens','total_tokens') and type(v) is int and v>=0}})
        return reply
    def decide_batch(self,packets,player=None,action=None):
        self.routes={};self.calls=[]
        others=[p for p in packets if p['actor']!=player or action is None]
        results={}
        if player is not None and action is not None:
            p=next(p for p in packets if p['actor']==player)
            results[player]=validate(p,{'action':action,'beliefs':[]})
            self.routes[player]='player'
        if self.offline:
            for p in others:
                results[p['actor']]=RuleAgent()(p);self.routes[p['actor']]='offline-rule'
        elif others:
            if self.client is None:raise ValueError('no API key; explicitly choose offline for rules only')
            if self.mode=='ultra':
                envelopes={p['actor']:{'private_view':p,'action_fields':{k:sorted(v) for k,v in fields(p).items()}} for p in others}
                output=self._invoke('ultra',RULE+' You are the single coordinator for all equally important residents. Role-play each separately: the private views are separate epistemic compartments. Never use one view as another actor knowledge, never privilege the player. Do not output narration or cross-actor messages unless expressed as a legal say action. Return {"actors":{"actor_id":{"action":{...},"beliefs":[]}}}, every supplied actor exactly once. ',envelopes, min(8192,512+512*len(others)))
                if not isinstance(output,dict) or set(output)!={'actors'} or not isinstance(output['actors'],dict) or set(output['actors'])!=set(envelopes):raise ValueError('incomplete/extra actor responses; no commit')
                for p in others:
                    results[p['actor']]=validate(p,output['actors'][p['actor']]);self.routes[p['actor']]='ultra'
            else:
                # Sleeping/busy are deterministic physiological/physical situations. Other due
                # actors are routed on private stimulation or periodic own-goal reconsideration,
                # regardless of distance from or existence of the human-controlled character.
                def route(p):
                    c=p['cognition'];w=p.get('world') or {};history=p.get('history') or []
                    stimulated=bool(p.get('memory_delta',{}).get('episodes'))
                    urgent=max((p.get('civilization') or {}).get('drives',{}).values(),default=0)>=.8
                    periodic=(len(history)%8==0)
                    return not c.get('sleeping') and not w.get('busy') and (stimulated or urgent or periodic)
                def choose(p):
                    if route(p):
                        return p['actor'],validate(p,self._invoke(p['actor'],private_instruction(p),p,1024)),'private-model'
                    return p['actor'],RuleAgent()(p),'background-rule'
                with ThreadPoolExecutor(max_workers=4) as pool:
                    for aid,reply,kind in pool.map(choose,others):
                        results[aid]=reply;self.routes[aid]=kind
        return [results[p['actor']] for p in packets]
    def step(self,player=None,action=None,expected_revision=None):
        if (player is None)!=(action is None):raise ValueError('interactive turn must supply player and action together')
        before=len(self.kernel.records())
        if expected_revision is not None and expected_revision!=before:raise ValueError('stale revision; refresh before retrying')
        try:
            results=self.kernel.step(None,autonomous=True,force_actor=player,batch_decide=lambda packets:self.decide_batch(packets,player,action))
        except Exception:
            # No fallback is silently substituted after an API error.
            raise
        self.kernel.verify()
        return {'time':self.kernel.state()['time'],'mode':self.mode,'offline':self.offline,'before':before,'through':len(self.kernel.records()),'routes':dict(self.routes),'calls':list(self.calls),'results':results}
    def player_turn(self,actor,action,expected_revision):
        report=self.step(actor,action,expected_revision=expected_revision)
        return {'revision':report['through'],'mode':report['mode'],'offline':report['offline'],'time':report['time'],'own_results':[r for r in report['results'] if r['actor']==actor],'packet':self.view(actor),'chapter':self.story(actor,after=report['before'])}
    def story(self,actor=None,after=0):
        return narrative.render(narrative.collect(self.kernel,mode='actor' if actor else 'god',actor=actor,after=after),title='文字世界')
