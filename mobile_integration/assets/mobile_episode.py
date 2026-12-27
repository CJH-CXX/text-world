"""Persist presentation separately from the authoritative world ledger.
Reads never call a model. An interrupted automatic attempt is not silently retried.
"""
from contextlib import closing
from dataclasses import asdict
import json,sqlite3
from ane_engine import Studio
from ane_engine.longform import EpisodeConfig,render_episode
from performance import revision,record
from engine import narrative
DEFAULT={'enabled':True,'length':'自动','suggestions':'按需','review_mode':'按需'}
LENGTHS=('自动','短','中','长','超长')
PACE=('慢节奏','均衡','快节奏')
TOKENS={'自动':4200,'短':1000,'中':2200,'长':4200,'超长':6000}
def dumps(x):return json.dumps(x,ensure_ascii=False,allow_nan=False,separators=(',',':'))
def strict(x):
 if not isinstance(x,dict) or set(x)-set(DEFAULT):raise ValueError('无效的叙事设置')
 p={**DEFAULT,**x}
 if type(p['enabled']) is not bool or p['length'] not in LENGTHS or p['suggestions'] not in ('展开','按需') or p['review_mode'] not in ('按需','关闭','严格'):raise ValueError('无效的叙事篇幅或行动提示设置')
 return p
def setup(s):
 s.db.executescript("""
 CREATE TABLE IF NOT EXISTS mobile_episode_profile(owner TEXT PRIMARY KEY, prefs TEXT NOT NULL);
 CREATE TABLE IF NOT EXISTS mobile_episode_cache(world TEXT NOT NULL, seq INTEGER NOT NULL, source TEXT NOT NULL,
 state TEXT NOT NULL CHECK(state IN ('started','completed')), body TEXT NOT NULL,
 PRIMARY KEY(world,seq,source));
 """)
def prefs(s,owner):
 setup(s);row=s.db.execute('SELECT prefs FROM mobile_episode_profile WHERE owner=?',(owner,)).fetchone()
 return {**strict(json.loads(row[0]) if row else {}),'pace':s.settings(owner).pace}
def settings(root,owner,update=None):
 with closing(Studio(root/'reader.db')) as s:
  p=prefs(s,owner);pace=p.pop('pace')
  if update is not None:
   if not isinstance(update,dict) or set(update)-set(DEFAULT)-{'pace'}:raise ValueError('无效的叙事设置')
   p=strict({**p,**{k:v for k,v in update.items() if k!='pace'}});pace=update.get('pace',pace)
   if pace not in PACE:raise ValueError('无效的叙事节奏')
   if s.settings(owner).pace!=pace:s.set_settings(owner,pace=pace)
   with s.db:s.db.execute('INSERT OR REPLACE INTO mobile_episode_profile VALUES(?,?)',(owner,dumps(p)))
  return {**p,'pace':pace}
def source(kernel,seq):
 if hasattr(kernel,'prefix_digest'):return kernel.prefix_digest(seq)
 return narrative.digest(kernel.records()[:seq])
def last_batch(kernel):
 for n in range(revision(kernel),1,-1):
  if record(kernel,n).get('kind')=='batch':return n
 return 0
def initial_revision(kernel):
 """Genesis writes one root followed by zero or more initial schedule rows.
 Schedules are pending observations, not completed player turns. Later events
 (including system receipts) must never widen the opening's source window.
 """
 total=revision(kernel)
 if total<1 or record(kernel,1).get('kind')!='root':raise ValueError('世界初始化记录无效')
 for n in range(2,total+1):
  if record(kernel,n).get('kind')!='schedule':return n-1
 return total
def load(s,world,k,seq):
 setup(s);fingerprint=source(k,seq)
 row=s.db.execute('SELECT state,body FROM mobile_episode_cache WHERE world=? AND seq=? AND source=?',(world,seq,fingerprint)).fetchone()
 # v0.2.3 opened multi-row genesis at seq 1. Reuse its exact, verified
 # prefix cache, including interrupted attempts; never request the same
 # opening automatically again merely because its boundary was corrected.
 if row is None and seq>1 and record(k,seq).get('kind')=='schedule' and seq==initial_revision(k):
  row=s.db.execute('SELECT state,body FROM mobile_episode_cache WHERE world=? AND seq=1 AND source=?',(world,source(k,1))).fetchone()
 if row is None:return {}
 if row[0]=='started':return {'literary_status':'fallback','literary_reason':'interrupted_no_retry','provider_calls':0,'text':''}
 result=json.loads(row[1])
 return result if isinstance(result,dict) else {}
def ok(r):return r.get('literary_status') in ('reviewed','verified','editorial','partial') and bool(r.get('text'))
def episode(s,w,world,owner,seq,client,*,force=False,events=None,card_catalogue=None):
 """One bounded presentation attempt after settlement, or explicit rewrite.
 No attempt is ever initiated by a plain read. A failure keeps a successful
 earlier episode; a crash/kill may be charged, so no automatic retry.
 """
 p=prefs(s,owner)
 previous=load(s,world,w.kernel,seq)
 if previous and not force:return previous
 if client is None or (not p['enabled'] and not force):return previous
 fp=source(w.kernel,seq)
 # Commit "started" before any network. Keep a successful old result until
 # explicit regeneration completes; pending auto has no previous good result.
 if not ok(previous):
  with s.db:s.db.execute('INSERT OR REPLACE INTO mobile_episode_cache VALUES(?,?,?,?,?)',(world,seq,fp,'started','{}'))
 cfg=EpisodeConfig(enabled=p['enabled'],length=p['length'],generation_tokens=TOKENS[p['length']],review_tokens=1000,max_calls=2 if p['review_mode']=='严格' else 1,review_mode=p['review_mode'])
 try:
  is_opening=seq==initial_revision(w.kernel)
  from world_editor import author_context
  result=render_episode(s,w.kernel,world,owner,'a',after=0 if is_opening else seq-1,through=seq,provider=client,config=cfg,force=force,opening=is_opening,card_catalogue=card_catalogue,author_context=author_context(__import__('pathlib').Path(s.db.execute('PRAGMA database_list').fetchone()[2]).parent,world),**({'on_stream':events.ane,'cancel':events.cancelled} if events is not None and events.live else {}))
 except Exception:
  result={'literary_status':'fallback','literary_reason':'local_presentation_failure','text':'','provider_calls':0}
 # Cache only user-visible presentation fields. Never raw provider packets,
 # private NPC context, key, review prompts, or sources beyond player scope.
 result={k:v for k,v in result.items() if k in ('text','passage_id','literary_status','literary_reason','semantic_status','length_chars','target_chars','length_warning','provider_calls','output_format','partial_reason','rejected_paragraphs','factual_patch_count','stream_status','stream_delta_count','streamed_paragraph_count','stream_cancelled','stream_error','display_cards','cards_status')}
 if ok(result) or not ok(previous):
  with s.db:s.db.execute('INSERT OR REPLACE INTO mobile_episode_cache VALUES(?,?,?,?,?)',(world,seq,fp,'completed',dumps(result)))
 return result
def summary(r):
 return {k:r.get(k,v) for k,v in (('literary_status','factual'),('literary_reason',''),('length_chars',None),('target_chars',[]),('length_warning',''),('semantic_status','factual_render'),('output_format',''),('partial_reason',''),('rejected_paragraphs',[]),('factual_patch_count',0),('provider_calls',0),('stream_status','not_used'),('stream_delta_count',0),('streamed_paragraph_count',0),('stream_cancelled',False),('stream_error',''),('cards_status','factual'))}

