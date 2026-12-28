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
TOKENS={'自动':3200,'短':1000,'中':2200,'长':4200,'超长':6000}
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
PREF_KEYS=('style','dialogue','detail','pace','psychology','perspective','custom_style')
def _studio_prefs(s,owner):
 return {k:v for k,v in asdict(s.settings(owner)).items() if k in PREF_KEYS}
def prefs(s,owner):
 setup(s);row=s.db.execute('SELECT prefs FROM mobile_episode_profile WHERE owner=?',(owner,)).fetchone()
 # V0.3.4 did not persist its implicit third-person default until the
 # user edited preferences. A prior actor passage records the actual
 # effective preference. Keep it for this owner; untouched V2 readers
 # default to second person. Explicit preference rows always win.
 saved=s.db.execute('SELECT settings FROM ane_profile WHERE player=?',(owner,)).fetchone()
 if saved is None:
  prior=s.db.execute("SELECT result FROM ane_passage WHERE owner=? AND scope='actor:a' ORDER BY rowid DESC LIMIT 1",(owner,)).fetchone()
  if prior:
   result=json.loads(prior[0])
   if result.get('settings',{}).get('perspective')=='第三人称限知':
    s.set_settings(owner,perspective='第三人称限知')
 return {**strict(json.loads(row[0]) if row else {}),**_studio_prefs(s,owner)}
def settings(root,owner,update=None):
 with closing(Studio(root/'reader.db')) as s:
  current=prefs(s,owner)
  if update is not None:
   from ane_engine import Settings
   if not isinstance(update,dict) or set(update)-set(DEFAULT)-set(PREF_KEYS):raise ValueError('无效的叙事设置')
   p=strict({k:update.get(k,current[k]) for k in DEFAULT})
   old=_studio_prefs(s,owner)
   target=Settings.load({**old,**{k:v for k,v in update.items() if k in PREF_KEYS}})
   data={k:v for k,v in asdict(target).items() if k in PREF_KEYS}
   # Validate every field before writing, then commit both profiles together.
   # Only a changed explicit pace selection clears the corresponding signal.
   with s.db:
    s.db.execute('INSERT OR REPLACE INTO ane_profile VALUES(?,?)',(owner,dumps(asdict(target))))
    s.db.execute('INSERT OR REPLACE INTO mobile_episode_profile VALUES(?,?)',(owner,dumps(p)))
    if old.get('pace')!=data.get('pace'):
     s.db.execute("DELETE FROM ane_weight WHERE owner=? AND dimension='signal' AND value='pace'",(owner,))
   return {**p,**data}
  return current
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
 result=json.loads(row[1])
 if row[0]=='started':return {**(result if isinstance(result,dict) else {}),'literary_status':'fallback','literary_reason':'interrupted_no_retry','provider_calls':0,'text':''}
 return result if isinstance(result,dict) else {}
def range_start(k,seq,previous):
 if seq==initial_revision(k):return 0
 after=previous.get('span_after')
 if type(after)is int and initial_revision(k)<=after<seq and previous.get('span_through')==seq:return after
 return seq-1
def advance_summary(report):
 # Only already committed public progress; no private NPC data, routes or raw requests.
 allowed=('before','through','minutes','batches','committed','completed_actions','stop_reason','stop_label','model_batches','calls','practice_completed','practice_goal')
 out={k:report[k] for k in allowed if k in report}
 return out
def mark_span(root,world,k,after,through,report=None,cancelled=False):
 if not(type(after)is int and type(through)is int and initial_revision(k)<=after<through<=revision(k)):
  raise ValueError('叙事区间与真实账本不一致')
 if record(k,through).get('kind')!='batch':raise ValueError('叙事区间末尾尚未结算')
 # Do not initialize the full ANE repository once per real sub-batch.
 # This is the exact existing cache table/schema, also covered by deletion.
 fp=source(k,through)
 with closing(sqlite3.connect(root/'reader.db')) as db:
  with db:
   db.execute("""CREATE TABLE IF NOT EXISTS mobile_episode_cache(
      world TEXT NOT NULL,seq INTEGER NOT NULL,source TEXT NOT NULL,
      state TEXT NOT NULL CHECK(state IN ('started','completed')),body TEXT NOT NULL,
      PRIMARY KEY(world,seq,source))""")
   prior=db.execute('SELECT state,body FROM mobile_episode_cache WHERE world=? AND seq=? AND source=?',(world,through,fp)).fetchone()
   if prior is not None:
    previous=json.loads(prior[1])
    if prior[0]!='completed' or not isinstance(previous,dict) or not previous.get('pending_presentation'):return
   body={'span_after':after,'span_through':through,'pending_presentation':True,'history_renderer':'reader-v2'}
   if report is not None:body['advance']=advance_summary(report)
   if cancelled:
    body.pop('pending_presentation',None);body.update(literary_status='fallback',literary_reason='provider_cancelled',provider_calls=0,stream_status='cancelled',stream_cancelled=True,text='')
   db.execute('INSERT OR REPLACE INTO mobile_episode_cache VALUES(?,?,?,?,?)',(world,through,fp,'completed',dumps(body)))

def remember_chapter_refs(s,world,k,seq,refs):
 fp=source(k,seq)
 row=s.db.execute("SELECT state,body FROM mobile_episode_cache WHERE world=? AND seq=? AND source=?",(world,seq,fp)).fetchone()
 if row is not None and row[0]=='completed':
  body=json.loads(row[1])
  if isinstance(body,dict) and body.get('chapter_card_refs')!=refs:
   body['chapter_card_refs']=refs
   with s.db:s.db.execute("UPDATE mobile_episode_cache SET body=? WHERE world=? AND seq=? AND source=?",(dumps(body),world,seq,fp))

def ok(r):return r.get('literary_status') in ('reviewed','verified','editorial','partial','native_committed') and bool(r.get('text'))
def episode(s,w,world,owner,seq,client,*,force=False,events=None,card_catalogue=None,after=None):
 """One bounded presentation attempt after all actual settled batches.
 Pure reads never request or silently retry; a completed range is reusable.
 """
 p=prefs(s,owner)
 previous=load(s,world,w.kernel,seq)
 if previous and not previous.get('pending_presentation') and not force:return previous
 if client is None or (not p['enabled'] and not force):return previous
 fp=source(w.kernel,seq)
 inferred=range_start(w.kernel,seq,previous)
 if after is not None and after!=inferred:raise ValueError('叙事区间与已结算记录不一致')
 marker={'span_after':inferred,'span_through':seq}
 if previous.get('history_renderer')=='reader-v2':marker['history_renderer']='reader-v2'
 if isinstance(previous.get('advance'),dict):marker['advance']=previous['advance']
 if not ok(previous):
  # Durable attempt before network. A failed/crashed call may be billable.
  with s.db:s.db.execute('INSERT OR REPLACE INTO mobile_episode_cache VALUES(?,?,?,?,?)',(world,seq,fp,'started',dumps(marker)))
 cfg=EpisodeConfig(enabled=p['enabled'],length=p['length'],generation_tokens=TOKENS[p['length']],review_tokens=1000,max_calls=2 if p['review_mode']=='严格' else 1,review_mode=p['review_mode'])
 try:
  is_opening=seq==initial_revision(w.kernel)
  from world_editor import author_context
  result=render_episode(s,w.kernel,world,owner,'a',after=inferred,through=seq,provider=client,config=cfg,force=force,opening=is_opening,card_catalogue=card_catalogue,author_context=author_context(__import__('pathlib').Path(s.db.execute('PRAGMA database_list').fetchone()[2]).parent,world),**({'on_stream':events.ane,'cancel':events.cancelled} if events is not None and events.live else {}))
 except Exception:
  result={'literary_status':'fallback','literary_reason':'local_presentation_failure','text':'','provider_calls':0}
 # Never cache real provider packets, NPC private context, keys, prompt or review.
 result={**marker,**{k:v for k,v in result.items() if k in ('text','passage_id','literary_status','literary_reason','semantic_status','length_chars','target_chars','length_warning','provider_calls','output_format','partial_reason','rejected_paragraphs','factual_patch_count','stream_status','stream_delta_count','streamed_paragraph_count','stream_cancelled','stream_error','display_cards','cards_status','chapter_card_refs','settlement_notices')}}
 if ok(result) or not ok(previous):
  with s.db:s.db.execute('INSERT OR REPLACE INTO mobile_episode_cache VALUES(?,?,?,?,?)',(world,seq,fp,'completed',dumps(result)))
 return result
def summary(r):
 return {k:r.get(k,v) for k,v in (('literary_status','factual'),('literary_reason',''),('length_chars',None),('target_chars',[]),('length_warning',''),('semantic_status','factual_render'),('output_format',''),('partial_reason',''),('rejected_paragraphs',[]),('factual_patch_count',0),('provider_calls',0),('stream_status','not_used'),('stream_delta_count',0),('streamed_paragraph_count',0),('stream_cancelled',False),('stream_error',''),('cards_status','factual'),('settlement_notices',[]))}

