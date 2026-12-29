"""Local-only JNI entry: player identity is fixed by WGS, never trusted from a UI action."""
import json,os,re,sqlite3,time,uuid,threading,copy,tempfile
from pathlib import Path
from lite import LiteWorld,DeepSeek,ResponseUsageError
from performance import FastWorld,VerifiedWorldPool,revision,record,collect,narrative_rows
WORLD_POOL=VerifiedWorldPool(2)
from billing import budget_settings,set_budget,reserve,settle,totals
from genesis_system import catalogue,propose,validate,initialize,panels,system_command
from genesis_system.adapter import metadata
from ane_engine import Studio
from actor_projection import actor_labels,actor_label
import mobile_episode as episodes
import world_shelf as shelf
import world_editor as editor
from engine.narrative import RESOURCE_LABELS
from save_publish import seal_sqlite,publish_new,recover,is_publish_pending
PENDING={}; INTENTS={}; NATIVE_INTENTS={}; PLANS={}; RULE_CONFIG_PLANS={}; PRACTICE_GOALS={}; PLAYER='device-reader'; ORG_MIGRATION_PLANS={}
def require(x,m):
 if not x:raise ValueError(m)
def wpath(root,id):return shelf.active_path(root,id)
def j(x):return json.dumps(x,ensure_ascii=False,allow_nan=False)
class RequestEvents:
 # Only public presentation callbacks; no transaction depends on delivery.
 def __init__(self,sink=None,cancel=None):
  self.sink=sink if callable(sink) else None;self.cancel=cancel if callable(cancel) else None
 @property
 def live(self):return self.sink is not None
 def cancelled(self):
  try:return bool(self.cancel and self.cancel())
  except Exception:return True
 def send(self,event):
  if self.sink is None:return
  try:
   raw=j(event)
   if len(raw.encode('utf-8'))<=262144:self.sink(raw)
  except Exception:pass
 def phase(self,stage,revision=None,worldtime=None,world=None):
  entry={'schema':'tw.mobile.stream/1','type':'phase','stage':stage}
  if type(revision)is int:entry['revision']=revision
  if type(worldtime)is int:entry['worldtime']=worldtime
  if isinstance(world,str) and shelf.ID.fullmatch(world):entry['world']=world
  self.send(entry)
 def ane(self,event):
  if isinstance(event,dict) and event.get('schema')=='tw.ane.stream/1' and event.get('type') in ('start','paragraph','final'):self.send(event)
 def advisor(self,delta):
  if isinstance(delta,str) and delta:self.send({'schema':'tw.mobile.stream/1','type':'advisor_delta','text':delta[:65536]})
def _log_submission(root,world,rev,words):
 # Noncanonical private display copy after the real batch commit. Recovers
 # user's bubble after interruption during presentation, never executes it.
 if not isinstance(words,str) or len(words)>4096:return
 try:
  with closing(sqlite3.connect(root/'submissions.db')) as db:
   with db:
    db.execute('CREATE TABLE IF NOT EXISTS submissions(world TEXT,revision INTEGER,words TEXT,PRIMARY KEY(world,revision))')
    db.execute('INSERT OR IGNORE INTO submissions VALUES(?,?,?)',(world,rev,words))
 except sqlite3.Error:pass
def _read_submission(root,world,rev):
 try:
  p=root/'submissions.db'
  if not p.exists():return ''
  with closing(sqlite3.connect(p)) as db:
   row=db.execute('SELECT words FROM submissions WHERE world=? AND revision=?',(world,rev)).fetchone()
   return row[0] if row else ''
 except sqlite3.Error:return ''

def book(w,id,root,listing=None):
 m=metadata(w);local=listing if listing is not None else shelf.status(root,id)
 return dict(id=id,title=editor.title(root,id,local.get('title_override') or m['title']),original_title=m['title'],genre=m['textworld']['family'],mode=w.mode,archived=bool(local.get('archived')))
def narrative_mode(w):
 # Experimental and reversible; never infer online authorization from a save.
 row=w.kernel.db.execute("SELECT value FROM lite_settings WHERE key='narrative_mode'").fetchone()
 return 'native' if row and row[0]=='native' else 'legacy'

def native_scene_at(kernel,seq):
 e=record(kernel,seq)
 scene=e.get('native_scene')
 if not isinstance(scene,dict) or scene.get('schema')!='tw.native-scene/1':return None
 prose=scene.get('prose')
 if not isinstance(prose,str) or not prose.strip() or len(prose)>24000:return None
 return scene

def native_scene_span(kernel,seq,ep):
 # For an explicitly authorized native stage, every committed sub-batch
 # has atomic, verified prose. Keep the exact chronology, not just its
 # last paragraph. A mixed/legacy span is never reinterpreted retrospectively.
 end=native_scene_at(kernel,seq)
 if end is None:return None,episodes.range_start(kernel,seq,ep)
 after=episodes.range_start(kernel,seq,ep)
 if seq-after>12:return end['prose'],seq-1
 rows=[native_scene_at(kernel,i) for i in range(after+1,seq+1)]
 if any(row is None for row in rows):return end['prose'],seq-1
 return '\n\n'.join(row['prose'] for row in rows),after

def brief_scene_fallback(w,seq):
 # Never fall back to w.story('a') across the whole saved world. An empty
 # current visible-event interval is a short action outcome, not a recap.
 e=record(w.kernel,seq)
 if e.get('kind')!='batch':return ''
 current=w.kernel.state(through=seq);prior=w.kernel.state(through=seq-1)
 now=current.get('world') or {};before=prior.get('world') or {}
 oldpos=before.get('positions',{}).get('a');newpos=now.get('positions',{}).get('a')
 transit=now.get('busy',{}).get('a')
 if newpos!=oldpos and not transit and newpos in now.get('places',{}):
  label=now['places'][newpos].get('label')
  if isinstance(label,str) and label:return '你到了'+label+'。'
 own=next((r for r in e.get('results',[]) if r.get('actor')=='a'),None)
 if own is None:return ''
 act=own.get('action') or {};kind=act.get('kind')
 if own.get('status')!='accepted':return '这次行动没有完成。'
 if transit:return '你继续赶路。'
 if kind=='say':
  return '你说：'+'「'+act.get('text','')+'」' if act.get('text') else ''
 if kind=='wait':return '你等了一会儿。'
 if kind=='rest':return '你停下来休息。'
 if kind=='wake':return '你醒了过来。'
 return ''

def native_context(w,id,root,words):
 # Narrator-only history is selected by relevance across actual prior
 # events; NPC-specific memory is provided separately by native_step.
 from ane_engine.native_memory import scene_memory
 end=revision(w.kernel);rows=w.kernel.records()[:end]
 visible=collect(w.kernel,'actor','a',0,end)['facts']
 history=scene_memory(rows,'a',str(words or '')[:500],visible)
 with closing(Studio(root/'reader.db')) as st:
  pref=episodes.prefs(st,PLAYER)
 m=metadata(w);packet=w.view('a');raw=record(w.kernel,1)
 names=actor_labels(w,packet,raw)
 visible={aid:actor_label(names,aid) for aid in (packet.get('world') or {}).get('nearby',[]) if aid!='a'}
 locations=raw.get('world',{}).get('places',{})
 routes={r['to']:locations.get(r['to'],{}).get('label',r['to']) for r in (packet.get('world') or {}).get('routes',[])}
 return {'public':{'world':{'title':book(w,id,root)['title'],'genre':m['textworld']['family']},
         'visible_people':visible,'visible_routes':routes,
         **history,'narrative_preferences':{k:pref[k] for k in ('style','pace','dialogue','psychology','detail','perspective','custom_style') if k in pref},
         'player_input':str(words or '')[:500],'confirmed_author_notes':editor.author_context(root,id)},
         'start_time':w.view('a')['time']}

def currency(w):
 from presentation_units import currency_for_metadata
 return currency_for_metadata(metadata(w))
def visible_panel(w):
 from presentation_units import label_panel
 from portable_projection import imported,panel_scope
 panel=panel_scope(label_panel(panels(w,'a'),currency(w)),imported(w))
 if metadata(w).get('daily_life')!='survival-v1':
  panel['panels']=[group for group in panel['panels'] if group['id']!='needs']
  for group in panel['panels']:
   if group['id']=='status':group['rows']=[row for row in group['rows'] if row['label']!='身体状态']
 return panel
def offer_actions(w):
 coin=currency(w);p=w.view('a'); v=p['civilization']; raw=record(w.kernel,1); names=actor_labels(w,p,raw)
 places={k:i.get('label',k) for k,i in raw['world']['places'].items()}
 aa=[]
 def add(label,kind,**kwargs):aa.append({'label':label,'action':dict(kind=kind,**kwargs)})
 if p['cognition']['sleeping']:add('醒来','wake')
 else:
  for n,s in v['jobs'].items():
   if s['remaining']>0:add(s['label']+' · 报酬 '+str(s['wage'])+' '+coin,'civ_work',job=n)
  for n,amt in v['stocks'].items():
   if amt>0:add('就地取'+RESOURCE_LABELS.get(n,n),'civ_harvest',resource=n,amount=1)
  for n,amt in v['inventory'].items():
   if n in ('food','water') and amt:add('吃点东西' if n=='food' else '喝水','civ_consume',resource=n,amount=1)
  for b in v['nearby']:add('找'+actor_label(names,b)+'聊聊','civ_socialize',target=b)
  for r in p['world']['routes']:add('前往'+places[r['to']]+' · '+str(r['minutes'])+'分钟','move',destination=r['to'])
  for k,recipe in v['recipes'].items():add('制作'+RESOURCE_LABELS.get(k,k),'civ_produce',recipe=k)
  for o in v['offers'].values():add('向'+actor_label(names,o['seller'])+'买'+RESOURCE_LABELS.get(o['resource'],o['resource']),'civ_buy',seller=o['seller'],resource=o['resource'],amount=1)
  add('歇一会儿','rest')
 add('暂且不动，看看接下来会发生什么','wait')
 return aa,[{'id':i,'name':actor_label(names,i)} for i in v['nearby']]
def system_snapshot(w):
 from genesis_system import system_cards
 return system_cards(w,'a')
def scene(w,panel=None,cards=None):
 from scene_choices import build_choices
 raw=record(w.kernel,1)
 packet=w.view('a')
 bundle=build_choices(packet,revision(w.kernel),people=actor_labels(w,packet,raw),
                      places={k:o.get('label',k) for k,o in raw['world']['places'].items()},panel=visible_panel(w) if panel is None else panel,system_cards=system_snapshot(w) if cards is None else cards,currency_name=currency(w))
 if narrative_mode(w)=='native':
  from ane_engine.native_continuity import reader_stage
  from scene_choices import local_choices
  chapter=record(w.kernel,bundle['revision']).get('native_scene')
  bundle=local_choices(bundle,packet,reader_stage(w.kernel,'a',(packet.get('world') or {}).get('place')),chapter)
 return bundle
def card_catalogue(w,panel=None,cards=None):
 # All rows originate from the same current server-bound reader projection.
 from card_protocol import build_card_catalogue
 raw=record(w.kernel,1)
 packet=w.view('a')
 catalogue=build_card_catalogue(packet,revision(w.kernel),
  people=actor_labels(w,packet,raw),
  places={k:o.get('label',k) for k,o in raw['world']['places'].items()},
  panel=visible_panel(w) if panel is None else panel,
  system_cards=system_snapshot(w) if cards is None else cards,currency_name=currency(w))
 from portable_projection import card_scope,imported
 return card_scope(catalogue,imported(w))
def card_refs(cards,display):
 # Only server-derived action bindings for current actual system DTOs.
 from card_protocol import ref_for
 valid={x['ref'] for x in display['cards']};out={}
 for c in cards.get('cards',[]):
  if c.get('kind') in ('gift','quest'):
   ref=ref_for('task','system:'+str(c['id']))
   if ref in valid:out[str(c['id'])]=ref
 for c in cards.get('events',[]):
  if c.get('kind')=='receipt':
   ref=ref_for('reward',str(c['id']))
   if ref in valid:out[str(c['id'])]=ref
 return out
def actor_card_refs(people,display):
 # Only the same actual current-revision validated character cards, not a
 # predicted summon's ID. This is a read-only reference for the receipt UI.
 from card_protocol import ref_for
 valid={r['ref'] for r in display['cards'] if r.get('kind')=='character'}
 return {x['id']:ref_for('character',x['id']) for x in people
         if ref_for('character',x['id']) in valid}
def action_preview(w,opt):
 a=opt['action'];kind=a['kind'];rid=a.get('resource','');name=RESOURCE_LABELS.get(rid,rid)
 coin=currency(w);view=w.view('a');c=view.get('civilization') or {}
 raw=record(w.kernel,1);names=actor_labels(w,view,raw)
 if kind=='civ_harvest':return f"就地取{name} ×{a['amount']}"
 if kind=='civ_consume':return f"用掉{name} ×{a['amount']}"
 if kind=='civ_offer':return f"为{name}报价：数量 {a['amount']}，单价 {a['price']} {coin}"
 if kind=='civ_buy':
  offer=c.get('offers',{}).get(a['seller']+':'+rid,{})
  price=offer.get('unit_price')
  if type(price)is int:return f"向{actor_label(names,a['seller'])}买{name} ×{a['amount']}，总价 {a['amount']*price} {coin}"
 if kind=='civ_loan_offer':return f"向{actor_label(names,a['target'])}借出 {a['amount']} {coin}，约定归还 {a['repayment']} {coin}"
 if kind=='civ_borrow':
  loan=c.get('loan_offers',{}).get(a['lender']+':'+view['actor'],{})
  if type(loan.get('amount'))is int and type(loan.get('repayment'))is int:return f"向{actor_label(names,a['lender'])}借入 {loan['amount']} {coin}，约定归还 {loan['repayment']} {coin}"
 if kind=='civ_repay':return f"向{actor_label(names,a['lender'])}偿还 {a['amount']} {coin}"
 if kind in ('civ_deposit','civ_withdraw'):
  group='开局宗门' if a['group']=='opening_sect' else a['group']
  return f"{'存入' if kind=='civ_deposit' else '按权限取出'}{group}的{name} ×{a['amount']}"
 if kind=='pay':return f"向{actor_label(names,a.get('target'))}支付 {a.get('amount')} {coin}"
 if kind in ('buy','offer'):return f"{'购买' if kind=='buy' else '报价'}物品 {a.get('item','')}，价格 {a.get('price')} {coin}"
 if kind=='give':return f"赠予{actor_label(names,a.get('target'))}物品 {a.get('item','')}"
 if kind in ('civ_produce','civ_experiment'):
  ref=a.get('recipe' if kind=='civ_produce' else 'topic')
  rule=c.get('recipes' if kind=='civ_produce' else 'experiments',{}).get(ref,{})
  inputs='、'.join(RESOURCE_LABELS.get(k,k)+' ×'+str(n) for k,n in rule.get('input',{}).items())
  return ('制作' if kind=='civ_produce' else '研究')+RESOURCE_LABELS.get(ref,ref)+'；消耗 '+(inputs or '无登记材料')
 if kind=='civ_teach':
  return '向'+actor_label(names,a.get('target'))+'传授'+RESOURCE_LABELS.get(a.get('topic'),a.get('topic',''))
 aa,nearby=offer_actions(w)
 if kind=='say':
  person={i['id']:i['name'] for i in nearby}
  return '对'+('、'.join(actor_label(person,k) for k in a.get('targets',[])) or '眼前的人')+'说：「'+a.get('text','')+'」'
 for row in aa:
  current=row['action']
  if current==a:return row['label']
 # All values shown are from the strict parser's already-validated, actor-visible option.
 return opt['label']+(' · '+' / '.join(map(str,opt['args'].values())) if opt.get('args') else '')
from contextlib import closing
# Official published context maximum is 1M; allow for the binary interpretation.
# Tokenizer estimates are explicitly not a billable upper bound. Reserve actual
# requested output cap plus all context at the most expensive input tariff.
OFFICIAL_INPUT_CEILING=1048576
class Meter:
 def __init__(self,root,key,model='deepseek-flash',turn=None,events=None):
  require(model in ('deepseek-flash','deepseek-v4-flash','deepseek-v4-pro','deepseek-chat'),'未验证的模型 ID')
  self.root=root;self.model=model;self.turn=turn or uuid.uuid4().hex;self.real=DeepSeek(key,model=model);self.events=events
 def is_cancelled(self):return bool(self.events and self.events.cancelled())
 def _meter(self,func,inst,pk,limit):
  if self.is_cancelled():raise ResponseUsageError({},'provider_cancelled')
  require(type(limit) is int and 0<limit<=393216,'无法确定输出上界，未发送请求')
  req=reserve(self.root,self.model,self.turn,OFFICIAL_INPUT_CEILING,limit)
  try:reply,usage=func(inst,pk,limit)
  except ResponseUsageError as exc:
   settle(self.root,req,exc.usage);raise
  except Exception as exc:
   settle(self.root,req,getattr(exc,'usage',None));raise
  settle(self.root,req,usage);return reply,usage
 def __call__(self,inst,pk,limit):
  reply,usage=self._meter(self.real,inst,pk,limit)
  # Strict decisions never stream; if already billed and then stopped,
  # keep the real usage, do not silently commit a cancelled response.
  if self.is_cancelled():raise ResponseUsageError(usage,'provider_cancelled')
  return reply,usage
 def presentation(self,inst,pk,limit):return self._meter(self.real.presentation,inst,pk,limit)
 def presentation_stream(self,inst,pk,limit,on_delta=None,cancel=None):
  return self._meter(lambda i,p,n:self.real.presentation_stream(i,p,n,on_delta=on_delta,cancel=cancel or self.is_cancelled),inst,pk,limit)
def portable_scope(w,include_continuation=True):
 from ane_engine.portable_history import is_portable_root,continuation_revision,portable_continuation,has_player_continuation
 raw=record(w.kernel,1)
 if not is_portable_root(raw):return {'portable_world':False,'portable_system_enabled':False,'portable_continuation':None,'domain':None}
 # The portable root and nested domain seed have already passed actual
 # kernel verification. Re-check the source extension before displaying.
 from portable_engine.portable import verify_root_extension
 from domain_ledger import view as domain_view
 ext=raw['textworld_genesis']['portable_world'];verify_root_extension(ext)
 rows=w.kernel.records();base=continuation_revision(w.kernel,rows)
 total=len(rows)
 p=ext['portable']
 systems=[{'id':x['id'],'label':x['label'],'currency_id':x.get('currency_id')} for x in p.get('systems',[]) if x.get('owner')=='a' and x.get('enabled') is True]
 result={'portable_world':True,'portable_system_enabled':bool(systems),'portable_systems':systems,
         'portable_continuation':None,'portable_anchor':base,'domain':domain_view(w.kernel,'a'),'organization_migrations':[r for r in w.kernel.verify().get('organization_migrations',{}).values() if r.get('owner')=='a']}
 # Only a real accepted bound-player batch consumes the old narrative choices.
 # Rule/organization configuration, trades, gifts and NPC-only or failed player
 # batches remain actual events, but do not execute an imported suggestion.
 if include_continuation and not has_player_continuation(rows,base,total,'a'):
  full=portable_continuation(w.kernel,'a',through=total)
  # Archive excerpts and source chapters are deliberately NOT repeated in
  # every UI response. The owner explicitly pages portable_history.
  result['portable_continuation']={k:full[k] for k in ('schema','actor','continuation_revision','through','can_continue_import','checkpoint','source_digest','pending_choices','pending_threads','domain_status','text')}
 return result
def settlement_notices_for(w,after,through):
 from ane_engine.settlement_facts import augment_settlement_facts,settlement_notices,CONFIG_KIND
 from ane_engine.disciple_facts import include_discipleship
 from ane_engine.archive_org import include_archive_registration,EVENT
 if type(after)is not int or type(through)is not int or not 0<=after<=through:return []
 relevant=False
 for i in range(after+1,through+1):
  e=record(w.kernel,i)
  if e.get('kind') in ('domain_gift','domain_disciple','domain_rule_config',CONFIG_KIND,EVENT) or (e.get('kind')=='batch' and (e.get('domain_gift_receipts') or e.get('domain_disciple_receipts'))) or (e.get('kind')=='domain_tx' and any(isinstance((e.get('receipt') or {}).get(key),dict) for key in ('gift_return','disciple_reward','feedback','training'))):
   relevant=True;break
 if not relevant:return []
 facts=collect(w.kernel,mode='actor',actor='a',after=after,through=through)['facts']
 rows=narrative_rows(w.kernel,after,through)
 facts=include_discipleship(w.kernel,rows,augment_settlement_facts(rows,facts,'a',after,through),'a',after,through)
 return settlement_notices(include_archive_registration(rows,facts,'a',after,through))
def read(w,id,root,client=None,events=None):
 m=metadata(w);coin=currency(w);panel=visible_panel(w);cards=system_snapshot(w);_,people=offer_actions(w);choices=scene(w,panel,cards);aa=choices['primary']+choices['more']
 # Current, player-visible prices only. This is display metadata, never
 # executable input or a promise that future market conditions stay fixed.
 civ=w.view('a')['civilization']
 for item in aa:
  action=item['action'];kind=action.get('kind')
  if kind=='civ_buy':
   q=civ['offers'].get(action['seller']+':'+action['resource'],{});price=q.get('unit_price')
   if type(price)is int and price>=0:item['charge']=str(price*action['amount'])+' '+coin
  elif kind=='civ_work':
   wage=civ['jobs'].get(action['job'],{}).get('wage')
   if type(wage)is int and wage>=0:item['charge']='报酬 '+str(wage)+' '+coin
 # Read-only player-visible real practice choices; no synthetic realm,
 # charge, or model action. An already-paid course can be resumed as a goal.
 from auto_advance import practice_preview
 pg=[];pp=w.view('a')
 for topic in sorted(civ.get('practice_courses',{})):
  try:pg.append(practice_preview(pp,topic))
  except ValueError:pass
 total=revision(w.kernel);is_batch=record(w.kernel,total)['kind']=='batch'
 imported=portable_scope(w)
 seq=total if is_batch else (episodes.last_batch(w.kernel) or episodes.initial_revision(w.kernel))
 output={'text':'','status':'insufficient'};ep={};span=seq
 base_cards=card_catalogue(w,panel,cards)
 with closing(Studio(root/'reader.db')) as st:
  options=episodes.prefs(st,PLAYER)
  native=native_scene_at(w.kernel,seq)
  ep=episodes.load(st,id,w.kernel,seq)
  if native is not None:
   prose,after=native_scene_span(w.kernel,seq,ep)
   ep={**ep,'text':prose,'literary_status':'native_committed','literary_reason':'native_atomic_scene','provider_calls':0,'length_chars':len(prose),'span_after':after,'span_through':seq}
  span=episodes.range_start(w.kernel,seq,ep)
  if is_batch and native is None:
   # The provider is available only for the just committed explicit action.
   # A normal read or current-system receipt cannot start another request.
   ep=episodes.episode(st,w,id,PLAYER,seq,client,events=events,card_catalogue=base_cards)
  from card_wire import safe_display_cards
  display=safe_display_cards(base_cards,ep.get('display_cards'))
  from ane_engine.chapter_cards import chapter_card_refs
  # Cards shown inline are only a small set grounded in actual chapter changes.
  # The complete current DTO remains available in the explicit state panel.
  valid_refs={c['ref'] for c in base_cards['cards']}
  cached_refs=ep.get('chapter_card_refs')
  if seq==total and isinstance(cached_refs,list) and len(cached_refs)<=4 and all(isinstance(x,str) and x in valid_refs for x in cached_refs) and len(set(cached_refs))==len(cached_refs):
   chapter_refs=cached_refs
  else:
   chapter_refs=chapter_card_refs(base_cards,w.kernel,'a',span if seq==total else total-1,total,opening=(seq==total==episodes.initial_revision(w.kernel)))
   if seq==total:episodes.remember_chapter_refs(st,id,w.kernel,seq,chapter_refs)
  override=editor.rewrite_override(root,id,seq,episodes.source(w.kernel,seq))
  progress=ep.get('advance',{})
  if override is not None and native is None:ep={**ep,**override}
  if episodes.ok(ep):
   output={'text':ep['text'],'passage_id':ep.get('passage_id','')}
  elif seq==episodes.initial_revision(w.kernel) and not imported.get('portable_continuation'):
   from ane_engine.longform import render_episode
   cfgkey=j({'settings':st.settings(PLAYER).__dict__,'after':span,'opening_projection':2})
   st.db.execute('CREATE TABLE IF NOT EXISTS mobile_render_cache(world TEXT, revision INTEGER, prefs TEXT, body TEXT, PRIMARY KEY(world,revision,prefs))')
   saved=st.db.execute('SELECT body FROM mobile_render_cache WHERE world=? AND revision=? AND prefs=?',(id,seq,cfgkey)).fetchone()
   if saved:output=json.loads(saved[0])
   else:
    output=render_episode(st,w.kernel,id,PLAYER,'a',through=seq,opening=True,provider=None)
    with st.db:st.db.execute('INSERT OR REPLACE INTO mobile_render_cache VALUES(?,?,?,?)',(id,seq,cfgkey,j(output)))
  elif seq!=episodes.initial_revision(w.kernel):
   cfgkey=j({'settings':st.settings(PLAYER).__dict__,'after':span})
   st.db.execute('CREATE TABLE IF NOT EXISTS mobile_render_cache(world TEXT, revision INTEGER, prefs TEXT, body TEXT, PRIMARY KEY(world,revision,prefs))')
   saved=st.db.execute('SELECT body FROM mobile_render_cache WHERE world=? AND revision=? AND prefs=?',(id,seq,cfgkey)).fetchone()
   if saved:output=json.loads(saved[0])
   else:
    output=st.render(w.kernel,id,PLAYER,'a',after=span,through=seq)
    with st.db:st.db.execute('INSERT OR REPLACE INTO mobile_render_cache VALUES(?,?,?,?)',(id,seq,cfgkey,j(output)))
 fallback=''
 if not output.get('text'):
  if seq==episodes.initial_revision(w.kernel):text=m['opening']['text']
  else:
   fallback=brief_scene_fallback(w,seq)
   text=fallback
 else:text=output['text']
 source=('当前回合 · 限知事实' if is_batch else '已知事件回顾') if output.get('text') else ('当前回合 · 简短结果' if seq!=episodes.initial_revision(w.kernel) else '已确认的开篇设定')
 # A genuinely blocked addressed conversation must have an honest outcome,
 # never a fabricated answer. Store nothing new: this is an exact historical
 # projection from the already verified batch and player-visible condition.
 if native is None and seq>episodes.initial_revision(w.kernel):
  from engine.acwk import dialogue_outcomes
  for note in dialogue_outcomes(w.kernel,'a',span,seq)[-2:]:
   if note.get('status')!='responded' and note.get('text') and note['text'] not in text:
    text=(text+'\n\n'+note['text']).strip()
 if episodes.ok(ep):source='已确认的小说开篇' if not is_batch and total==episodes.initial_revision(w.kernel) else ('当前回合 · 小说化表达' if is_batch else '已知事件回顾')
 # An imported archive is not a new creation or a simulated past turn.
 # The first read may expose a bounded known checkpoint; never request
 # opening prose or automatically perform a pending original choice.
 continuity=imported.get('portable_continuation')
 # If an independent actor or a rejected player attempt produced a real
 # post-import batch, keep that actual chapter visible and attach the still
 # unexecuted archive choices separately. Never replace new facts with old text.
 if continuity and seq<=imported.get('portable_anchor',0):
  text=continuity['text'];source='已确认接续档案' if continuity['can_continue_import'] else '已知事件回顾'
  output={'text':text,'passage_id':''};ep={'literary_status':'imported_continuation','literary_reason':'portable_archive_no_new_opening','provider_calls':0}
 return {**imported,**book(w,id,root),'survival':m.get('daily_life')=='survival-v1','narrative_mode':narrative_mode(w),'revision':total,'text':text,'source':source,'passage':output.get('passage_id',''),'episode':episodes.summary(ep),'episode_options':options,'chapter_after':span,'chapter_through':seq,'chapter_source':episodes.source(w.kernel,seq),'chapter_card_refs':chapter_refs,'settlement_notices':settlement_notices_for(w,span if seq==total else seq,total) if imported.get('domain') else [],'advance':progress,'practice_goals':pg,'currency_name':coin,'worldtime':w.view('a')['time'],'actions':aa,'suggested_count':len(choices['primary']),'scene_focus':choices.get('scene_focus',False),'people':people,'panel':panel,'system_cards':cards,'display_cards':display,'actor_card_refs':actor_card_refs(people,display),'card_refs':card_refs(cards,display),'submission':_read_submission(root,id,total),'usage':totals(root)}

def brief(m):
 """Only author-facing public names, confirmed/suggested settings and pending rules. No NPC private profiles in UI DTO."""
 from genesis_system import review_summary
 raw=review_summary(m)
 def one(v):
  if isinstance(v,str):return v[:140]
  if isinstance(v,dict):return str(next((v[k] for k in ('name','label','summary','text','description','title','id') if isinstance(v.get(k),str)),''))[:140]
  return ''
 def names(src):
  seq=list(src.values()) if isinstance(src,dict) else (src if isinstance(src,list) else [])
  return [v for it in seq if (v:=one(it))][:12]
 return {'places':names(raw.get('places')),'people':names(raw.get('people')),'organizations':names(raw.get('organizations')),'history':names(raw.get('history')),'rules':names(raw.get('constraints')),'warnings':names(raw.get('warnings'))}
def config_token(root,wid,revision,draft,candidate):
 # Short-lived server-side token binds *exact* author input and verified
 # candidate. Do not accept replacement commands/candidate from the UI.
 now=time.monotonic();scope=str(root.resolve())
 for key,row in list(RULE_CONFIG_PLANS.items()):
  if row['expires']<=now:RULE_CONFIG_PLANS.pop(key,None)
 while len(RULE_CONFIG_PLANS)>=64:RULE_CONFIG_PLANS.pop(next(iter(RULE_CONFIG_PLANS)))
 token=uuid.uuid4().hex
 RULE_CONFIG_PLANS[token]={'root':scope,'world':wid,'revision':revision,'draft':copy.deepcopy(draft),'candidate':copy.deepcopy(candidate),'digest':candidate['candidate_sha256'],'expires':now+1800,'request':None}
 return token
def purge_config_tokens(root,wid):
 scope=str(root.resolve())
 for token,row in list(RULE_CONFIG_PLANS.items()):
  if row['root']==scope and row['world']==wid:RULE_CONFIG_PLANS.pop(token,None)
def handle(q,events=None):
 import world_delete as deletion
 if q.get('op') in ('world_delete_preview','world_delete_confirm'):
  return _handle(q,events)
 with deletion.operation():
  return _handle(q,events)
def _handle(q,events=None):
 import world_delete as deletion
 events=events or RequestEvents()
 op=q['op'];root=Path(q['root']);root.mkdir(exist_ok=True,parents=True)
 if op in ('shelf','create','backup_import','portable_confirm','world_delete_preview','world_delete_confirm'):publication_recovery=recover(root)
 else:publication_recovery=[]
 if op=='world_delete_preview':
  return deletion.preview(root,q.get('id'),evict=WORLD_POOL.evict)
 if op=='world_delete_confirm':
  result=deletion.confirm(root,q.get('id'),q.get('token'),q.get('confirmed'),evict=WORLD_POOL.evict)
  if result.get('status') in ('deleted','pending_cleanup'):
   for token,(wid,_) in list(INTENTS.items()):
    if wid==q['id']:INTENTS.pop(token,None)
   for token,row in list(NATIVE_INTENTS.items()):
    if row['world']==q['id'] and row['root']==str(root.resolve()):NATIVE_INTENTS.pop(token,None)
   for token,row in list(PLANS.items()):
    if row['world']==q['id']:PLANS.pop(token,None)
   purge_config_tokens(root,q['id'])
   for tok,row in list(PRACTICE_GOALS.items()):
    if row['root']==str(root.resolve()) and row['world']==q['id']:PRACTICE_GOALS.pop(tok,None)
   for tok,row in list(ORG_MIGRATION_PLANS.items()):
    if row['root']==str(root.resolve()) and row['world']==q['id']:ORG_MIGRATION_PLANS.pop(tok,None)
  return result
 if op=='portable_preview':
  from portable_runtime import preview
  from hashlib import sha256
  content=q.get('content');kind=q.get('kind')
  require(isinstance(content,str) and kind in ('native_backup','external_json','natural'),'请选择有效的导入文件和方式')
  raw=content.encode('utf-8');require(0<len(raw)<=16*1024*1024,'文件为空或超过16 MiB')
  fingerprint=sha256(raw).hexdigest();require(q.get('source_digest')==fingerprint,'导入文件内容与来源摘要不一致')
  require(q.get('format','auto') in ('auto','json','text','txt','md','markdown'),'不支持此导入格式')
  client=None
  if kind=='natural' and q.get('online') is True:
   client=Meter(root,q.get('key',''),q.get('model','deepseek-flash'),turn='portable:'+fingerprint[:32],events=events)
  # Local/native/JSON preview can never send a model request.
  result=preview(root,content,kind=kind,provider=client,events=events)
  require(result.get('source_digest')==fingerprint,'迁移预览的原文摘要不匹配')
  return {**result,'usage':totals(root)}
 if op=='portable_confirm':
  from portable_runtime import confirm
  require(isinstance(q.get('token'),str) and q.get('confirmed') is True and isinstance(q.get('source_digest'),str),'请确认当前真实迁移预览')
  return confirm(root,q['token'],confirmed=True,mode=q.get('mode','ultra'),source_digest=q['source_digest'],events=events)
 if op=='backup_export':
  from world_backup import export_world
  wpath(root,q['id']);return export_world(root,q['id'])
 if op=='backup_import':
  from world_backup import import_world
  return import_world(root,q.get('content'),cancel=events.cancelled)
 if op=='catalog':return catalogue()
 if op=='randomize':
  from genesis_system import randomize
  return randomize(q['config'],fields=q.get('fields',['all']),source=q.get('source',''),seed=q.get('seed'),overwrite=True)
 if op=='usage':return totals(root)
 if op=='episode_settings':return episodes.settings(root,PLAYER)
 if op=='set_episode_settings':return episodes.settings(root,PLAYER,q['settings'])
 if op=='budget_settings':return budget_settings(root)
 if op=='set_budget':return set_budget(root,q['settings'])
 if op=='preview':
  source=q['source'];require(isinstance(source,str) and 0<len(source)<=4000,'请输入 1–4000 字设定')
  use_model=q.get('engine','rules')=='model'
  if use_model:
   require(q.get('online') is True,'请先在设置验证 DeepSeek；未生成世界，也没有切换为模板。')
   from genesis_system import propose_with_model,review_summary
   m=propose_with_model(source,q['config'],Meter(root,q.get('key',''),q.get('model','deepseek-flash')))
  else:m=propose(source,q['config'])
  v=validate(m);require(v['ok'],'；'.join(v['errors']))
  from genesis_system import review_summary
  # Bind the optional mobile lifestyle rule to the exact reviewed candidate.
  # It is not model input. Older hosts and all existing saves keep legacy rules.
  daily=q.get('daily_life')
  require(daily in (None,'story-v1','survival-v1'),'起居规则无效')
  PENDING.clear();token=uuid.uuid4().hex;PENDING[token]=(m,daily)
  return {'title':m['title'],'opening':m['opening']['text'],'warnings':v['warnings'],'token':token,'generator':'DeepSeek · 已请求并收到结构化结果' if use_model else '本机规则候选 · 无模型请求','details':brief(m)}
 if op=='create':
  # Explicit online opening is permitted only after the user confirmed the candidate.
  opening_client=Meter(root,q.get('key',''),q.get('model','deepseek-flash'),events=events) if q.get('online') is True and q.get('write_opening') is True else None
  candidate=PENDING.get(q['token']);require(candidate is not None,'请重新预览开篇设定')
  m,daily=candidate
  events.phase('creating')
  td=tempfile.TemporaryDirectory(prefix='.twcreate-',dir=root)
  pub=None
  try:
   stage=Path(td.name)/'world.sqlite'
   w=LiteWorld(stage,offline=True,mode=q['mode'])
   try:
    init=initialize(w,m,confirmed=True,**({'daily_life':daily} if daily else {}));w.kernel.verify();tip=seal_sqlite(w.kernel.db)
    require(tip[0]==init['revision'],'初始化游标不匹配')
   finally:w.close()
   pub=publish_new(stage,root,blocked=lambda identifier:deletion.is_blocked(root,identifier),
       cancel=events.cancelled,preferred='rename_noreplace',allow_reservation=True,expected_tip=tip)
   id=pub['id'];PENDING.pop(q['token'])
  finally:
   try:td.cleanup()
   except OSError:
    if pub is None:raise
    pub['warnings'].append('已保存完整新世界，隐藏暂存文件暂未清理。')
  events.phase('world_created',revision=init['revision'],world=id)
  if opening_client is not None:
   # Creation already committed. Failure to render does not conceal the created save.
   try:
    with closing(FastWorld(root/(id+'.sqlite'),offline=True,pool=WORLD_POOL)) as live, closing(Studio(root/'reader.db')) as st:
     require(episodes.initial_revision(live.kernel)==init['revision'],'初始化游标不匹配')
     episodes.episode(st,live,id,PLAYER,init['revision'],opening_client,events=events,card_catalogue=card_catalogue(live))
   except Exception:pass
  return {'id':id,'initial_revision':init['revision'],'publication_warnings':pub['warnings']}
 if op=='world_rename':
  id=q['id'];title=shelf._title(q.get('title'));p=wpath(root,id)
  with closing(FastWorld(p,offline=True,pool=WORLD_POOL)) as w:
   preview=editor.preview(root,id,w,{'kind':'title','text':title})
   editor.confirm(root,id,w,preview['token'],preview['revision'])
  return {'id':id,'title_override':title,'archived':False}
 if op in ('world_archive','world_restore'):
  result=shelf.change(root,q['id'],op[6:],confirmed=q.get('confirmed',False))
  purge_config_tokens(root,q['id'])
  return result
 if op=='shelf':
  result=[];archived=[];listing=shelf.statuses(root)
  for p in sorted(root.glob('*.sqlite'),key=lambda p:p.stat().st_mtime,reverse=True):
   if not shelf.ID.fullmatch(p.stem) or deletion.is_blocked(root,p.stem) or is_publish_pending(root,p.stem):continue
   local=listing.get(p.stem,{})
   with closing(FastWorld(p,offline=True,pool=WORLD_POOL)) as w:
    revision(w.kernel);item=book(w,p.stem,root,local)
    (archived if item['archived'] else result).append(item)
  return {'worlds':result,'archived_worlds':archived,'pending_cleanup_worlds':deletion.pending(root),'publication_recovery':publication_recovery}

 id=q['id'];p=wpath(root,id)
 offline=op in ('advisor_setting_preview','advisor_setting_adopt','advisor_setting_revert','advisor_discard','portable_history','portable_export','domain_command','domain_apply','rule_config_inspect','rule_config_preview','rule_config_confirm','domain_gift','domain_disciple','practice_goal_preview','organization_import_inspect','organization_import_preview','organization_import_confirm') or not q.get('online',False)
 # Advisor rule proposals default offline; ordinary advisor calls still use their existing stream protocol.
 if op=='advisor_rule_preview':
  require(type(q.get('allow_model',False)) is bool,'模型解析授权必须明确')
  # Keep the actual M9 world offline. Only a separately authorized, lazy
  # meter may service one text segmentation request; no NPC or advisor calls.
  offline=True
 turn=(f"world:{id}:{q.get('revision')}" if op in ('propose_action','act','advisor_confirm') else (f"literary:{id}:{q.get('revision')}" if op=='literary' else uuid.uuid4().hex))
 client=Meter(root,q.get('key',''),q.get('model','deepseek-flash'),turn,events) if not offline else None
 if op in ('advisor_history','advisor_clear'):
  from world_advisor import history,clear
  return {**(history if op=='advisor_history' else clear)(root,id),'editor':editor.status(root,id)}
 if op=='advisor_status':return editor.status(root,id)
 with closing(FastWorld(p,model_client=client,offline=offline,pool=WORLD_POOL)) as w:
  if op=='portable_history':
   from portable_runtime import history
   offset=q.get('offset',0);limit=q.get('limit',20)
   require(type(offset)is int and offset>=0 and type(limit)is int and 1<=limit<=50,'档案分页参数不合法')
   return {'id':id,**history(w,offset,limit)}
  if op=='portable_export':
   from portable_runtime import export_portable
   return {'id':id,**export_portable(w)}
  if op=='advisor_rule_preview':
   from advisor_rule import propose as propose_author_rule
   rev=q.get('revision');require(type(rev)is int and rev>=1,'无效规则版本')
   require(rev==revision(w.kernel),'世界已变化，请刷新后重试')
   # A designated user request, not a tool callable by the model. Existing
   # rule_config_confirm is the ONLY real transaction route.
   def segment_once(instruction,packet,limit):
    return Meter(root,q.get('key',''),q.get('model','deepseek-flash'),turn,events)(instruction,packet,limit)
   provider=segment_once if q.get('allow_model') is True and q.get('online') is True else None
   result=propose_author_rule(w.kernel,'a',rev,q.get('text'),allow_model=q.get('allow_model',False) is True,
                  provider=provider,cancel=events.cancelled)
   if result.get('ready_for_confirmation') is True and result.get('can_commit') is True:
    candidate=result.get('candidate');draft=result.get('draft')
    require(isinstance(draft,dict) and isinstance(candidate,dict) and isinstance(candidate.get('candidate_sha256'),str) and re.fullmatch('[0-9a-f]{64}',candidate['candidate_sha256']),'没有完整的已验证规则候选')
    if events.cancelled():raise ResponseUsageError({},'provider_cancelled')
    require(rev==revision(w.kernel),'世界已变化，请重新核对规则')
    result['token']=config_token(root,id,rev,draft,candidate)
   return {'id':id,'revision':rev,**result,'usage':totals(root)}
  if op in ('organization_import_inspect','organization_import_preview','organization_import_confirm'):
   from organization_migration import inspect_sources,preview as org_preview,execute as org_execute
   rev=q.get('revision');require(type(rev)is int and rev>=1,'迁移版本无效')
   path=str(root.resolve());now=time.monotonic()
   if op=='organization_import_inspect':
    require(rev==revision(w.kernel),'世界已变化，请刷新')
    return {'id':id,**inspect_sources(w.kernel,'a')}
   if op=='organization_import_preview':
    require(rev==revision(w.kernel),'世界已变化，请重新核对')
    result=org_preview(w.kernel,'a',q.get('org_id'),q.get('members'),rev);candidate=result['candidate']
    for token,row in list(ORG_MIGRATION_PLANS.items()):
     if row['expires']<=now or (row['root']==path and row['world']==id):ORG_MIGRATION_PLANS.pop(token,None)
    while len(ORG_MIGRATION_PLANS)>=32:ORG_MIGRATION_PLANS.pop(next(iter(ORG_MIGRATION_PLANS)))
    token=uuid.uuid4().hex;ORG_MIGRATION_PLANS[token]={'root':path,'world':id,'revision':rev,'candidate':candidate,'expires':now+600,'request':None}
    return {'id':id,'revision':rev,'token':token,**result}
   require(q.get('confirmed') is True and isinstance(q.get('token'),str) and isinstance(q.get('request'),str),'需明确确认具名历史组织名单')
   stored=ORG_MIGRATION_PLANS.get(q['token'])
   require(stored and stored['root']==path and stored['world']==id and stored['revision']==rev and stored['expires']>now,'源组织迁移预览已失效')
   c=stored['candidate'];require(q.get('candidate_sha256')==c['candidate_sha256'] and q.get('source_digest')==c['source_digest'],'确认的来源或名单与实际预览不一致')
   require(stored['request'] in (None,q['request']),'此预览已用于另一请求')
   if events.cancelled():raise ResponseUsageError({},'provider_cancelled')
   stored['request']=q['request'];events.phase('settling');before=revision(w.kernel)
   receipt=org_execute(w.kernel,'a',q['request'],rev,c['org_id'],[m['actor'] for m in c['selected_members']],c['candidate_sha256'],c['source_digest'],confirmed=True)
   changed=revision(w.kernel)>before
   if changed:events.phase('committed',revision=revision(w.kernel),worldtime=w.view('a')['time'],world=id)
   return {**read(w,id,root),'organization_migration_receipt':receipt,'organization_migration_committed':changed,'outcome':'原有组织已按明确确认的具名名单登记，不算新成立、新入宗或收徒，未发奖励。' if changed else '此组织迁移已结算，未重复登记。'}
  if op in ('rule_config_inspect','rule_config_preview','rule_config_confirm'):
   from rule_config import inspect_sources,preview_rule,commit_rule
   rev=q.get('revision')
   require(type(rev)is int and rev>=1,'无效规则版本')
   if op=='rule_config_inspect':
    require(rev==revision(w.kernel),'世界已变化，请刷新后重试')
    return {'id':id,'revision':rev,**inspect_sources(w.kernel,'a',rev)}
   if op=='rule_config_preview':
    require(rev==revision(w.kernel),'世界已变化，请刷新后重试')
    draft=q.get('draft')
    require(isinstance(draft,dict) and len(j(draft).encode('utf-8'))<=65536,'规则草案格式或长度不合法')
    result=preview_rule(w.kernel,'a',rev,draft)
    if result.get('ready_for_confirmation') is True and result.get('can_commit') is True:
     candidate=result.get('candidate')
     require(isinstance(candidate,dict) and isinstance(candidate.get('candidate_sha256'),str) and re.fullmatch('[0-9a-f]{64}',candidate['candidate_sha256']),'没有完整的已验证规则候选')
     return {'id':id,'revision':rev,**result,'token':config_token(root,id,rev,draft,candidate)}
    return {'id':id,'revision':rev,**result,'can_commit':False}
   require(q.get('confirmed') is True,'必须明确确认真实规则设置')
   token=q.get('token');request=q.get('request')
   require(isinstance(token,str) and isinstance(request,str) and re.fullmatch('[A-Za-z0-9_.:-]{1,150}',request),'规则确认参数不合法')
   stored=RULE_CONFIG_PLANS.get(token)
   require(stored and stored['root']==str(root.resolve()) and stored['world']==id and stored['expires']>time.monotonic(),'此预览已失效，请重新核对')
   require(stored['revision']==rev and stored['digest']==q.get('candidate_sha256'),'所确认的规则与真实预览不一致')
   require(stored['request'] is None or stored['request']==request,'此预览已用于另一确认请求，请重新核对')
   if events.cancelled():raise ResponseUsageError({},'provider_cancelled')
   stored['request']=request
   before=revision(w.kernel);events.phase('settling')
   receipt=commit_rule(w.kernel,'a',request,rev,stored['draft'],stored['candidate'],confirmed=True)
   changed=revision(w.kernel)>before
   if changed:events.phase('committed',revision=revision(w.kernel),worldtime=w.view('a')['time'],world=id)
   return {**read(w,id,root),'rule_config_receipt':receipt,'rule_config_committed':changed,'outcome':'已按真实确认设置规则，未自动执行奖励或行动' if changed else '此规则确认已结算，未重复执行'}
  if op=='domain_disciple':
   from domain_disciples import execute
   require(q.get('confirmed') is True,'请明确确认收徒邀请或取消')
   rev=q.get('revision');request=q.get('request');operation=q.get('operation')
   require(type(rev)is int and isinstance(request,str) and operation in ('invite','cancel'),'只能邀请或取消，不能替人物接受')
   if events.cancelled():raise ResponseUsageError({},'provider_cancelled')
   before=revision(w.kernel);events.phase('settling')
   kwargs={'target':q.get('target')} if operation=='invite' else {'offer':q.get('offer')}
   receipt=execute(w.kernel,'a',request,rev,operation,**kwargs)
   changed=revision(w.kernel)>before
   if changed:events.phase('committed',revision=revision(w.kernel),worldtime=w.view('a')['time'],world=id)
   outcome='已提出实际收徒邀请，对方尚未作出决定。' if receipt['status']=='pending' else '已取消待回应收徒邀请。'
   return {**read(w,id,root),'disciple_receipt':receipt,'disciple_committed':changed,'outcome':outcome if changed else '此请求已结算，未重复执行'}
  if op=='domain_gift':
   from domain_gifts import execute
   require(q.get('confirmed') is True,'请明确确认赠礼邀请或取消')
   rev=q.get('revision');request=q.get('request');operation=q.get('operation')
   require(type(rev)is int and isinstance(request,str) and operation in ('invite','cancel'),'赠礼参数不合法；玩家不能替NPC回应')
   kwargs={'target':q.get('target'),'item':q.get('item'),'quantity':q.get('quantity')} if operation=='invite' else {'offer':q.get('offer')}
   if events.cancelled():raise ResponseUsageError({},'provider_cancelled')
   before=revision(w.kernel);events.phase('settling')
   receipt=execute(w.kernel,'a',request,rev,operation,**kwargs)
   changed=revision(w.kernel)>before
   if changed:events.phase('committed',revision=revision(w.kernel),worldtime=w.view('a')['time'],world=id)
   message='库存已按真实规则锁定，等待对方自主回应；尚未转交。' if receipt['status']=='pending' else '已取消该待回应赠礼，锁定库存已恢复。'
   return {**read(w,id,root),'gift_receipt':receipt,'gift_committed':changed,'outcome':message if changed else '该赠礼请求已结算，未重复执行'}
  if op in ('domain_command','domain_apply'):
   from domain_ledger import apply
   require(q.get('confirmed') is True,'请确认实际已登记的领域规则')
   require(type(q.get('revision'))is int and isinstance(q.get('request'),str) and isinstance(q.get('rule'),str),'领域规则参数不合法')
   if events.cancelled():raise ResponseUsageError({},'provider_cancelled')
   events.phase('settling')
   before=revision(w.kernel)
   receipt=apply(w.kernel,'a',q['request'],q['revision'],q['rule'],q.get('evidence'))
   changed=revision(w.kernel)>before
   if changed:events.phase('committed',revision=revision(w.kernel),worldtime=w.view('a')['time'],world=id)
   # Domain receipts are independent of chapter prose; no model call and
   # no generic WGS contribution/reward fabricated. A reused request is
   # the original receipt, never presented as another new deduction/draw.
   return {**read(w,id,root),'domain_receipt':receipt,'domain_committed':changed,'outcome':'领域规则已真实结算' if changed else '该请求已结算，未重复执行'}
  if op in ('advisor_setting_preview','advisor_setting_adopt','advisor_setting_revert','advisor_discard'):
   # This route never requests narration, calls player_turn or returns an executable action.
   rev=q.get('revision')
   require(type(rev)is int and rev==revision(w.kernel),'世界已变化，请重新打开提案')
   if op=='advisor_setting_preview':
    receipt=editor.preview(root,id,w,q.get('proposal'),expected_revision=rev,coauthor=True,
                           replaces=q.get('replaces'),revises=q.get('revises'))
   elif op=='advisor_discard':
    receipt=editor.discard(root,id,q.get('token'))
   else:
    require(q.get('confirmed') is True,'请先核对并确认这项设定')
    if op=='advisor_setting_adopt':
     receipt=editor.confirm(root,id,w,q.get('token'),rev,allow_action=False,author_only=True)
    else:
     receipt=editor.undo(root,id,w,q.get('token'),rev,author_only=True)
   return {'id':id,'revision':rev,'title':book(w,id,root)['title'],'action_executed':False,
           'receipt':receipt,'editor':editor.status(root,id)}
  if op=='world_advisor':
   from world_advisor import ask
   require(not offline and client is not None,'世界助手需要在设置里验证 DeepSeek Key；离线不会生成假回答。')
   events.phase('advisor')
   kwargs={'on_delta':events.advisor,'cancel':events.cancelled} if events.live else {}
   return {**ask(root,id,w,q.get('question'),client,request_id=q.get('request_id'),coauthor=True,**kwargs),'editor':editor.status(root,id),'usage':totals(root)}
  if op=='advisor_preview':
   require(isinstance(q.get('proposal'),dict) and q['proposal'].get('kind')!='act','请在剧情页执行行动')
   result=editor.preview(root,id,w,q.get('proposal'))
   return {**result,'editor':editor.status(root,id)}
  if op in ('advisor_confirm','advisor_undo'):
   current=revision(w.kernel)
   def rewrite(w,seq,instruction,author_context):
    require(client is not None,'重写当前正文需要验证 DeepSeek；未修改原文')
    from ane_engine.longform import render_episode,EpisodeConfig
    with closing(Studio(root/'reader.db')) as st:
     pref=episodes.prefs(st,PLAYER);initial=seq==episodes.initial_revision(w.kernel)
     cfg=EpisodeConfig(enabled=True,length=pref['length'],generation_tokens=episodes.TOKENS[pref['length']],review_tokens=1200,max_calls=2,review_mode='严格')
     return render_episode(st,w.kernel,id,PLAYER,'a',after=episodes.range_start(w.kernel,seq,episodes.load(st,id,w.kernel,seq)),through=seq,provider=client,config=cfg,force=True,opening=initial,author_context=author_context,rewrite_instruction=instruction,**({'on_stream':events.ane,'cancel':events.cancelled} if events.live else {}))
   if op=='advisor_confirm':
    if events.cancelled():raise ResponseUsageError({},'provider_cancelled')
    events.phase('settling');result=editor.confirm(root,id,w,q.get('token'),q.get('revision'),rewriter=rewrite if client is not None else None,allow_action=False)
   else:result=editor.undo(root,id,w,q.get('edit_id'),q.get('revision'))
   # Only a genuinely newly committed action may trigger normal presentation.
   if result.get('action_executed') and revision(w.kernel)>current:events.phase('committed',revision=revision(w.kernel),worldtime=w.view('a')['time'],world=id)
   return {**result,'view':read(w,id,root,client if result.get('action_executed') and revision(w.kernel)>current else None,events),'editor':editor.status(root,id)}
  if op=='propose_action':
   require(narrative_mode(w)!='native','原生模式请直接发送自由行动，避免重复模型请求。')
   require(not offline and client is not None,'AI 行动解析需先验证 DeepSeek；还没有执行行动。')
   from intent import IntentParser
   rev=revision(w.kernel);require(type(q.get('revision')) is int and q['revision']==rev,'世界已变化，请刷新后再解析')
   text=q.get('intent');require(isinstance(text,str) and 0<len(text.strip())<=500,'请写 1–500 字当前意图')
   prop=IntentParser(client).propose(w.view('a'),text.strip(),rev)
   token='';opts=prop.get('options',[])
   if opts:
    # Single-user process memory only. Bound to selected save and revision, never accept edited actions from GUI.
    token=uuid.uuid4().hex;INTENTS.clear();INTENTS[token]=(id,prop)
   return {'status':prop['status'],'clarification':prop.get('clarification',''),'token':token,'options':[dict(o,display=action_preview(w,o)) for o in opts],'revision':rev}
  if op=='literary':
   current=revision(w.kernel); require(q.get('revision')==current,'世界已变化，请刷新')
   target=episodes.last_batch(w.kernel) or episodes.initial_revision(w.kernel)
   require(native_scene_at(w.kernel,target) is None,'AI 原生剧情已与世界事件一起保存；当前实验版不改写其原文。')
   imported=portable_scope(w,False)
   require(not imported['portable_world'] or target>imported['portable_anchor'],'原导入历史档案保留原文，开始真实后续行动后才能重写新正文。')
   require(not offline and client is not None,'此操作需先验证 DeepSeek，不会改写世界事实')
   with closing(Studio(root/'reader.db')) as st:
    r=episodes.episode(st,w,id,PLAYER,target,client,force=True,events=events,card_catalogue=card_catalogue(w) if target==current else None)
   view=read(w,id,root);return {**view,'target_revision':target,'target_source':episodes.source(w.kernel,target),'attempt':episodes.summary(r),'literary_status':r.get('literary_status','fallback'),'literary_reason':r.get('literary_reason',''),'through':target,'status':'ok'}
  if op=='practice_goal_preview':
   from auto_advance import practice_preview
   rev=q.get('revision');require(type(rev)is int and rev==revision(w.kernel),'世界已变化，请刷新后再选择')
   packet=w.view('a');course=(packet.get('civilization',{}).get('practice_session') or {}).get('topic')
   topic=q.get('topic',course);require(isinstance(topic,str),'请先选择实际可修习的功法或技能')
   result=practice_preview(packet,topic)
   now=time.monotonic();path=str(root.resolve())
   for tok,row in list(PRACTICE_GOALS.items()):
    if row['expires']<=now or (row['root']==path and row['world']==id):PRACTICE_GOALS.pop(tok,None)
   while len(PRACTICE_GOALS)>=32:PRACTICE_GOALS.pop(next(iter(PRACTICE_GOALS)))
   token=uuid.uuid4().hex
   PRACTICE_GOALS[token]={'root':path,'world':id,'revision':rev,'expires':now+600,'goal':result}
   return {'id':id,'revision':rev,'token':token,'goal':result,'limits':{'max_batches':12,'max_minutes':720,'max_model_batches':4},'requires_confirmation':True}
  if op=='scene_plan_preview':
   from scene_choices import validate_scene_plan
   rev=q.get('revision')
   require(type(rev)is int and rev==revision(w.kernel),'世界已变化，请刷新后再选择')
   bundle=scene(w);PLANS.clear();result=validate_scene_plan(w.view('a'),bundle,q.get('choice_ids'),rev)
   if result.get('ok'):
    items={x['id']:x for x in bundle['primary']+bundle['more']}
    ordered=[items[x] for x in q['choice_ids']]
    token=uuid.uuid4().hex
    PLANS[token]={'world':id,'revision':rev,'index':0,'steps':ordered}
    result={**result,'plan_token':token}
   return result
  if op=='mode':w.set_mode(q['mode'])
  elif op=='narrative_mode':
   require(type(q.get('revision'))is int and q['revision']==revision(w.kernel),'场景已变化，请刷新后切换')
   require(q.get('mode') in ('legacy','native'),'叙事模式无效')
   for token,row in list(NATIVE_INTENTS.items()):
    if row['world']==id and row['root']==str(root.resolve()):NATIVE_INTENTS.pop(token,None)
   with w.kernel.db:w.kernel.db.execute("INSERT OR REPLACE INTO lite_settings VALUES('narrative_mode',?)",(q['mode'],))
  elif op=='act':
   rev=q['revision'];require(type(rev) is int and rev==revision(w.kernel),'世界已变化，请刷新后再行动')
   aa,people=offer_actions(w);selected_choice=None;intent_ref=None;goal_plan=None
   native_prepared=None;native_inferred=False;native_ref=None
   if 'native_intent_token' in q:
    require(narrative_mode(w)=='native' and q.get('confirmed') is True,'请确认实际解析出的行动')
    require(not any(k in q for k in ('proposal_token','scene_choice_id','choice_id','choice','intent','say','target','plan_token','practice_goal_token')) and q.get('repeat',1)==1,'不能修改已预览的行动')
    native_ref=q['native_intent_token'];require(isinstance(native_ref,str),'无效预览')
    stored=NATIVE_INTENTS.get(native_ref)
    require(stored and stored['root']==str(root.resolve()) and stored['world']==id and stored['revision']==rev and stored['expires']>time.monotonic(),'行动预览已失效，请重新输入')
    native_prepared=stored['prepared'];a=native_prepared['action']
   elif narrative_mode(w)=='native' and 'intent' in q and not any(k in q for k in ('proposal_token','scene_choice_id','choice_id','choice','practice_goal_token')):
    require(client is not None and not offline,'AI 原生自由行动需先启用 DeepSeek；本次未推进')
    require(not any(k in q for k in ('say','target','plan_token')) and q.get('repeat',1)==1,'自由输入只解析一项当前行动')
    words=q['intent'];require(isinstance(words,str) and 0<len(words.strip())<=500,'请输入 1–500 字当下行动')
    context=native_context(w,id,root,words)
    prepared=w.native_freeform_proposal('a',words.strip(),rev,context=context,provider=client,cancel=events.cancelled)
    native_inferred=True
    if prepared.get('status')!='proposal':
     outcome={k:prepared[k] for k in ('status','clarification','provider_calls','provider_usage','diagnostic') if k in prepared}
     return {**read(w,id,root),'native_intent':outcome,'outcome':prepared.get('clarification','本次未执行。')}
    native_prepared=prepared;a=prepared['action']
    if prepared.get('requires_confirmation'):
     # Never expose uncommitted draft prose, private NPC decisions or key.
     # Token is one-use, bound to actual world/root/revision and exact plan.
     now=time.monotonic();path=str(root.resolve())
     for token,row in list(NATIVE_INTENTS.items()):
      if row['expires']<=now or (row['root']==path and row['world']==id):NATIVE_INTENTS.pop(token,None)
     while len(NATIVE_INTENTS)>=32:NATIVE_INTENTS.pop(next(iter(NATIVE_INTENTS)))
     token=uuid.uuid4().hex
     display=action_preview(w,{'action':a,'label':prepared['candidate_label'],'args':prepared['selection']['args']})
     NATIVE_INTENTS[token]={'root':path,'world':id,'revision':rev,'expires':now+600,'prepared':prepared}
     preview={'status':'confirmation_required','token':token,'revision':rev,'display':display,'action':a,'risk':prepared['risk'],'requires_confirmation':True,'provider_calls':prepared['provider_calls']}
     return {**read(w,id,root),'native_intent':preview,'outcome':'已解析行动，确认后才结算，不再请求模型。'}
   elif 'practice_goal_token' in q:
    from auto_advance import practice_preview
    token=q['practice_goal_token'];require(isinstance(token,str) and q.get('confirmed') is True,'请确认已预览的阶段目标及材料上限')
    require(not any(k in q for k in ('proposal_token','scene_choice_id','choice_id','choice','intent','say','target','plan_token')) and q.get('repeat',1)==1,'阶段目标不能混合其他行动或重复次数')
    goal_plan=PRACTICE_GOALS.get(token)
    require(goal_plan and goal_plan['root']==str(root.resolve()) and goal_plan['world']==id and goal_plan['revision']==rev and goal_plan['expires']>time.monotonic(),'阶段预览已失效，请重新确认')
    actual=practice_preview(w.view('a'),goal_plan['goal']['topic']);require(actual==goal_plan['goal'],'阶段条件已变化，请重新确认')
    a=actual['action']
   elif 'proposal_token' in q:
    require(narrative_mode(w)!='native','旧解析候选不能用于原生模式，请直接输入。')
    from intent import validate_selected
    ref=q['proposal_token'];selected=INTENTS.get(ref)
    require(selected and selected[0]==id,'候选已失效或属于另一个存档')
    a=validate_selected(w.view('a'),selected[1],q.get('index'),rev)
    intent_ref=ref
   elif 'scene_choice_id' in q or 'choice_id' in q or 'choice' in q:
    from scene_choices import validate_scene_choice
    choices=scene(w);available=choices['primary']+choices['more']
    if 'scene_choice_id' in q or 'choice_id' in q:cid=q.get('scene_choice_id',q.get('choice_id'))
    else:
     idx=q['choice'];require(type(idx) is int and 0<=idx<len(available),'当前不可执行该选项');cid=available[idx]['id']
    a=validate_scene_choice(w.view('a'),choices,cid,rev)
    selected_choice=next(x for x in available if x['id']==cid)
   elif 'intent' in q:
    t=q['intent'].strip().rstrip('。？！!');require(0<len(t)<=500,'请输入 1–500 字当下行动')
    choices={z['label']:z['action'] for z in aa};choices.update({z['label'].split(' · ')[0]:z['action'] for z in aa})
    simple={'等待':'wait','等一会':'wait','休息':'rest','睡觉':'rest','起身':'wake','喝水':'civ_consume'}
    if t in choices:a=choices[t]
    elif t in simple:
     opts=[z['action'] for z in aa if z['action']['kind']==simple[t] and (t!='喝水' or z['action'].get('resource')=='water')]
     require(opts,'当前状态不允许该行动');a=opts[0]
    else:
     a=next((z['action'] for z in aa if z['action']['kind']=='move' and t in ['去'+z['label'][2:].split(' · ')[0], '走到'+z['label'][2:].split(' · ')[0]]),None)
     if a is None:
      amt={'取水':'water','打水':'water','采药草':'herbs','采集药草':'herbs','取食物':'food','采集零件':'parts'}.get(t)
      a=next((z['action'] for z in aa if z['action']['kind']=='civ_harvest' and z['action'].get('resource')==amt),None)
     if a is None:
      for n in people:
       for pref in ('对'+n['name']+'说：','跟'+n['name']+'说：','询问'+n['name'],'问'+n['name'],'向'+n['name']+'询问'):
        if t.startswith(pref) and t[len(pref):].strip(' ：:，,'):
         question=t[len(pref):].strip(' ：:，,')
         if pref.startswith(('询问','问','向')) and not question.endswith(('？','?')):question+='？'
         a={'kind':'say','targets':[n['id']],'text':question}
     require(a is not None,'这句话还不能转为合法行动，世界没有推进。可写“去地点”“取水”“休息”，或对身边人物说话。')
   else:
    text=q.get('say','').strip();target=q.get('target');require(isinstance(text,str) and 0<len(text)<=500 and target in {p['id'] for p in people},'请选择身边的人，并写下想说的话（1–500 字）');a={'kind':'say','targets':[target],'text':text}
   # Safety is enforced by the bridge, not merely a button label. The
   # proposed/typed action cannot bypass financial/irreversible confirmation.
   from scene_choices import confirmation_for
   safety=confirmation_for(w.view('a'),a)
   if selected_choice and selected_choice.get('requires_confirmation') is True:safety=True
   if safety:require(q.get('confirmed') is True,'此行动涉及重要消耗或不可逆变化，请确认实际内容后再执行')
   repeat=q.get('repeat',1);require(type(repeat)is int and 1<=repeat<=12,'连续行动次数无效')
   if repeat>1:require(q.get('confirmed') is True,'连续行动必须先确认明确次数及条件')
   plan_token=q.get('plan_token');plan=None
   if plan_token is not None:
    plan=PLANS.get(plan_token)
    require(plan and plan['world']==id and plan['revision']==rev and type(q.get('plan_index'))is int and q['plan_index']==plan['index'],'连续选择已失效，请重新预览')
    expect=plan['steps'][plan['index']]
    require(q.get('confirmed') is True and repeat==1 and selected_choice is not None and selected_choice['action']==expect['action'],'行动内容或确认已变化，连续选择停止')
    # Prices, quantities, visible target detail and confirmation class must
    # still match the exact terms shown during the single preview.
    for field in ('label','detail','risk','requires_confirmation','plan_policy','guard'):
     require(selected_choice.get(field)==expect.get(field),'行动条件已变化，请重新预览')
    # Consume before any model request: a lost reply cannot repeat this step.
    PLANS.pop(plan_token,None)
   if events.cancelled():raise ResponseUsageError({},'provider_cancelled')
   if intent_ref is not None:INTENTS.pop(intent_ref,None)
   if native_ref is not None:NATIVE_INTENTS.pop(native_ref,None)
   if goal_plan is not None:PRACTICE_GOALS.pop(q['practice_goal_token'],None)
   events.phase('settling')
   from auto_advance import advance
   def on_commit(report):
    committed=report['through']
    # Cache an interval marker after each actual commit. No API in this callback.
    _log_submission(root,id,committed,q.get('display_words'))
    episodes.mark_span(root,id,w.kernel,rev,committed)
    events.phase('committed',revision=committed,worldtime=report['time'],world=id)
   if narrative_mode(w)=='native':
    require(native_prepared is not None or (client is not None and not offline),'AI 原生叙事需先启用已验证的 DeepSeek；本次未推进')
    require(repeat==1,'原生叙事暂不支持普通重复次数，请使用已确认的阶段目标；本次未推进')
    if goal_plan is not None:
     # The existing confirmed preview is the only authorization to start
     # more paid sessions. Use the same scheduler, stop guards and allowance;
     # each sub-batch is independently native and never falls back to legacy.
     attempted=[0]
     channel=getattr(client,'presentation',None)
     if not callable(channel):channel=client
     def counted_provider(prompt,payload,limit):
      attempted[0]+=1
      return channel(prompt,payload,limit)
     def native_stage_step(actor,act,through,routine):
      attempted[0]=0
      words='' if routine else q.get('display_words','')
      context=native_context(w,id,root,words)
      return w.native_step(actor,act,through,context=context,provider=counted_provider,cancel=events.cancelled)
     r=advance(w,'a',a,rev,repeat=1,cancel=events.cancelled,on_commit=on_commit,until_stage=True,
               step_batch=native_stage_step,failed_calls=lambda:attempted[0])
    else:
     context=native_prepared['context'] if native_prepared is not None else native_context(w,id,root,q.get('display_words',q.get('intent',q.get('say',''))))
     if native_prepared is not None:
      batch=w.native_commit_prepared('a',native_prepared,rev,confirmed=q.get('confirmed') is True,cancel=events.cancelled)
     else:batch=w.native_step('a',a,rev,context=context,provider=client,cancel=events.cancelled,
                              local_step=(selected_choice or {}).get('local_step'))
     own=[row for row in batch['results'] if row['actor']=='a']
     r={**batch,'own_results':own,'committed':batch['through']>rev,'batches':1,
        'minutes':max(0,batch['time']-context.get('start_time',batch['time'])),'completed_actions':int(bool(own and all(x['status']=='accepted' for x in own))),
        'stop_reason':'completed','stop_label':'已完成当前剧情节点','model_batches':int(native_inferred or batch['provider_calls']>0)}
     on_commit(r)
   else:r=advance(w,'a',a,rev,repeat=repeat,cancel=events.cancelled,on_commit=on_commit,until_stage=goal_plan is not None)
   committed=revision(w.kernel);require(committed==r['through'],'连续推进的账本游标不一致')
   if committed==rev:
    if r['stop_reason']=='cancelled':raise ResponseUsageError({},'provider_cancelled')
    raise ValueError(r['stop_label'])
   if committed>rev:
    # Durable final chapter interval and user-visible stop reason. A process
    # death during generation can recover the same facts without auto retry.
    episodes.mark_span(root,id,w.kernel,rev,committed,r,cancelled=events.cancelled())
    _log_submission(root,id,committed,q.get('display_words'))
   # A failed/no-commit action or cancelled request never starts a prose request.
   res=read(w,id,root,client if committed>rev and not events.cancelled() else None,events)
   statuses=[i['status'] for i in r['own_results']]
   issues=r.get('decision_issues',{});issues={k:v for k,v in issues.items() if k in ('discarded_beliefs','normalized_aliases','fallback_actions','invalid_belief_envelopes') and type(v) is int and v>=0}
   res['decision_issues']=issues;res['advance']=episodes.advance_summary(r)
   if narrative_mode(w)=='native':res['native_validation']={'repairs':r.get('validation_repairs',[])}
   notices=[]
   if issues.get('discarded_beliefs') or issues.get('invalid_belief_envelopes'):notices.append('部分 NPC 的无效记忆依据未被采纳')
   if issues.get('fallback_actions'):notices.append(str(issues['fallback_actions'])+' 个 NPC 的无效行为由规则接管')
   res['decision_notice']='；'.join(notices)
   res['outcome']='行动已结算' if statuses and all(x=='accepted' for x in statuses) else ('行动未完成：'+','.join(statuses) if statuses else r['stop_label'])
   if r['stop_reason'] not in ('completed','target_reached'):res['outcome']+='；'+r['stop_label']
   if plan is not None:
    next_index=plan['index']+1
    continuation=bool(committed>rev and all(x=='accepted' for x in statuses) and r['stop_reason'] in ('completed','target_reached') and next_index<len(plan['steps']) and not events.cancelled())
    if continuation:
     # Exact selected current action must still appear in the newly visible
     # server catalogue. No auto-created substitute and no crossing a scene.
     fresh=scene(w);target=plan['steps'][next_index]
     continuation=any(x['action']==target['action'] and all(x.get(k)==target.get(k) for k in ('label','detail','risk','requires_confirmation','plan_policy','guard')) for x in fresh['primary']+fresh['more'])
    if continuation:
     PLANS[plan_token]={**plan,'revision':committed,'index':next_index}
    res['plan_continue']=continuation
    res['plan_stop']='' if continuation or next_index==len(plan['steps']) else r['stop_label'] if r['stop_reason'] not in ('completed','target_reached') else '后续行动条件已变化，请重新选择'
   return res
  elif op=='system':system_command(w,'a',q['request'],q['revision'],q['operation'],q['item'])
  elif op=='history':
   # Render past facts actually observed, never observer's omniscient packets.
   total=revision(w.kernel);end=max(0,min(int(q.get('end',total)),total));start=max(0,end-10);out=[]
   from engine import narrative
   with closing(Studio(root/'reader.db')) as st:
    seq=end
    while seq>start:
     if record(w.kernel,seq).get('kind')!='batch':seq-=1;continue
     ep=episodes.load(st,id,w.kernel,seq);after=episodes.range_start(w.kernel,seq,ep)
     override=editor.rewrite_override(root,id,seq,episodes.source(w.kernel,seq))
     if override is not None:ep={**ep,**override}
     native=native_scene_at(w.kernel,seq)
     if native is not None:text,after=native_scene_span(w.kernel,seq,ep)
     elif episodes.ok(ep):text=ep.get('text')
     elif ep.get('history_renderer')=='reader-v2':text=st.render(w.kernel,id,PLAYER,'a',after=after,through=seq).get('text') or brief_scene_fallback(w,seq)
     else:
      # Older factual history was a bounded ledger rendition, not an ANE
      # passage. Preserve that exact reader output across a runtime upgrade.
      # Do not change old text, event IDs, timestamps, paragraph boundaries,
      # or apply the new renderer retroactively to pre-upgrade spans.
      text=narrative.render(collect(w.kernel,'actor','a',after=after,through=seq),title=metadata(w)['title']).get('text')
     if native is None and ep.get('history_renderer')=='reader-v2':
      from engine.acwk import dialogue_outcomes
      for note in dialogue_outcomes(w.kernel,'a',after,seq)[-2:]:
       if note.get('status')!='responded' and note.get('text') and note['text'] not in text:text=(text+'\n\n'+note['text']).strip()
     if text:out.append(text)
     seq=after
    start=min(start,seq)
   return {'lines':out[::-1],'before':start,'end':end}
  elif op=='feedback':
   with closing(Studio(root/'reader.db')) as s:s.feedback(PLAYER,q['passage'],q['label'],approve_example=False)
   return {'recorded':True}
  elif op=='pref':
   with closing(Studio(root/'reader.db')) as s:
    s.set_settings(PLAYER,**q['settings'])
    with s.db:
     if s.db.execute("SELECT count(*) FROM sqlite_master WHERE type='table' AND name='mobile_render_cache'").fetchone()[0]:s.db.execute('DELETE FROM mobile_render_cache')

  else:require(op=='read','不支持的操作')
  return read(w,id,root)
def dispatch(raw,event_sink=None,cancelled=None):
 try: data=handle(json.loads(raw),RequestEvents(event_sink,cancelled));return j({'ok':True,'data':data})
 except Exception as e:
  # Do not serialize HTTP requests, prompts, stack traces, headers or credentials.
  if getattr(e,'reason_code',None)=='provider_cancelled':
   msg='已请求停止：未提交的模型行为不会入账；请核对当前世界进度，已发送请求可能计费。'
  elif isinstance(e,ValueError):
   safe={'belief evidence is not owned by actor':'模型返回了无权限记忆依据，本回合未写入，请重试。','invalid reply envelope':'模型行为格式无效，本回合未写入。','invalid beliefs':'模型记忆格式无效，本回合未写入。','invalid action':'模型返回非法行为，本回合未写入。','recipient is not in private local perception':'模型尝试联系不在场人物，本回合未写入。'}
   msg=safe.get(str(e),str(e)[:170])
  elif hasattr(e,'code'):msg='服务返回 HTTP '+str(e.code)+'，请核对密钥和模型可用性。'
  elif isinstance(e,(TimeoutError,OSError)):msg='网络或本机读写失败，请检查连接，可手动重试。'
  else:msg='无法完成本次操作（'+type(e).__name__+'）。请重新打开此存档。'
  return j({'ok':False,'message':msg})
