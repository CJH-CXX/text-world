"""Local-only JNI entry: player identity is fixed by WGS, never trusted from a UI action."""
import json,os,re,sqlite3,time,uuid,threading
from pathlib import Path
from lite import LiteWorld,DeepSeek
from genesis_system import catalogue,propose,validate,initialize,panels,system_command
from genesis_system.adapter import metadata
from ane_engine import Studio
from engine.narrative import RESOURCE_LABELS
PENDING={}; INTENTS={}; PLAYER='device-reader'
def require(x,m):
 if not x:raise ValueError(m)
def wpath(root,id):
 require(isinstance(id,str) and re.fullmatch('[a-f0-9]{32}',id),'存档编号无效')
 p=root/(id+'.sqlite');require(p.is_file(),'找不到这个世界存档');return p
def j(x):return json.dumps(x,ensure_ascii=False,allow_nan=False)
def book(w,id):
 m=metadata(w);return dict(id=id,title=m['title'],genre=m['textworld']['family'],mode=w.mode)
def offer_actions(w):
 p=w.view('a'); v=p['civilization']; raw=w.kernel.records()[0]; names={k:o.get('name',k) for k,o in raw['actors'].items()}
 places={k:i.get('label',k) for k,i in raw['world']['places'].items()}
 aa=[]
 def add(label,kind,**kwargs):aa.append({'label':label,'action':dict(kind=kind,**kwargs)})
 if p['cognition']['sleeping']:add('醒来','wake')
 else:
  for n,s in v['jobs'].items():
   if s['remaining']>0:add(s['label']+' · 报酬 '+str(s['wage']),'civ_work',job=n)
  for n,amt in v['stocks'].items():
   if amt>0:add('就地取'+RESOURCE_LABELS.get(n,n),'civ_harvest',resource=n,amount=1)
  for n,amt in v['inventory'].items():
   if n in ('food','water') and amt:add('吃点东西' if n=='food' else '喝水','civ_consume',resource=n,amount=1)
  for b in v['nearby']:add('找'+names[b]+'聊聊','civ_socialize',target=b)
  for r in p['world']['routes']:add('前往'+places[r['to']]+' · '+str(r['minutes'])+'分钟','move',destination=r['to'])
  for k,recipe in v['recipes'].items():add('制作'+RESOURCE_LABELS.get(k,k),'civ_produce',recipe=k)
  for o in v['offers'].values():add('向'+names[o['seller']]+'买'+RESOURCE_LABELS.get(o['resource'],o['resource']),'civ_buy',seller=o['seller'],resource=o['resource'],amount=1)
  add('歇一会儿','rest')
 add('暂且不动，看看接下来会发生什么','wait')
 return aa,[{'id':i,'name':names[i]} for i in v['nearby']]
def action_preview(w,opt):
 a=opt['action'];kind=a['kind'];rid=a.get('resource','');name=RESOURCE_LABELS.get(rid,rid)
 if kind=='civ_harvest':return f"就地取{name} ×{a['amount']}"
 if kind=='civ_consume':return f"用掉{name} ×{a['amount']}"
 if kind=='civ_offer':return f"为{name}报价：数量 {a['amount']}，单价 {a['price']}"
 aa,nearby=offer_actions(w)
 if kind=='say':
  person={i['id']:i['name'] for i in nearby}
  return '对'+('、'.join(person.get(k,k) for k in a.get('targets',[])) or '眼前的人')+'说：「'+a.get('text','')+'」'
 for row in aa:
  current=row['action']
  if current==a:return row['label']
 # All values shown are from the strict parser's already-validated, actor-visible option.
 return opt['label']+(' · '+' / '.join(map(str,opt['args'].values())) if opt.get('args') else '')
def accounting(root):
 con=sqlite3.connect(root/'usage.db',timeout=5)
 con.execute('CREATE TABLE IF NOT EXISTS usage(id INTEGER PRIMARY KEY,day TEXT,status TEXT,input INTEGER,output INTEGER)');con.commit();return con
def totals(root):
 with closing(accounting(root)) as c:
  r=c.execute("SELECT count(*),coalesce(sum(input),0),coalesce(sum(output),0),sum(CASE WHEN status!='ok' THEN 1 ELSE 0 END) FROM usage WHERE day=date('now','localtime')").fetchone()
  return dict(calls=r[0],input=r[1],output=r[2],unconfirmed=r[3] or 0)
from contextlib import closing
class Meter:
 def __init__(self,root,key,maxcalls,model='deepseek-flash'):
  require(model in ('deepseek-flash','deepseek-v4-flash','deepseek-chat'),'未验证的模型 ID')
  self.root=root;self.real=DeepSeek(key,model=model);self.cap=maxcalls
 def __call__(self,inst,pk,limit):
  # Reserve before sending, including failed requests, separately across NPC threads.
  with closing(accounting(self.root)) as c:
   c.execute('BEGIN IMMEDIATE');n=c.execute("SELECT count(*) FROM usage WHERE day=date('now','localtime')").fetchone()[0]
   if n>=self.cap:raise ValueError('今日请求已达上限，世界未结算')
   ref=c.execute("INSERT INTO usage(day,status) VALUES(date('now','localtime'),'unknown')").lastrowid;c.commit()
   result,usage=self.real(inst,pk,limit)
   usage=usage if isinstance(usage,dict) else {};a=usage.get('prompt_tokens');b=usage.get('completion_tokens')
   a=a if type(a) is int and a>=0 else None;b=b if type(b) is int and b>=0 else None
   c.execute('UPDATE usage SET status=?,input=?,output=? WHERE id=?',('ok' if a is not None and b is not None else 'partial',a,b,ref));c.commit();return result,usage
def read(w,id,root):
 m=metadata(w); panel=panels(w,'a'); aa,people=offer_actions(w);rows=w.kernel.records();after=len(rows)-1 if rows[-1]['kind']=='batch' else len(rows);output={'text':'','status':'insufficient'}
 if after<len(rows):
  with closing(Studio(root/'reader.db')) as s:
   cfgkey=j(s.settings(PLAYER).__dict__) if hasattr(s,'settings') else ''
   s.db.execute('CREATE TABLE IF NOT EXISTS mobile_render_cache(world TEXT, revision INTEGER, prefs TEXT, body TEXT, PRIMARY KEY(world,revision,prefs))')
   saved=s.db.execute('SELECT body FROM mobile_render_cache WHERE world=? AND revision=? AND prefs=?',(id,len(rows),cfgkey)).fetchone()
   if saved:output=json.loads(saved[0])
   else:
    output=s.render(w.kernel,id,PLAYER,'a',after=after)
    with s.db:s.db.execute('INSERT OR REPLACE INTO mobile_render_cache VALUES(?,?,?,?)',(id,len(rows),cfgkey,j(output)))
 if not output.get('text'):
  chapter=w.story('a');fallback=chapter.get('text','').strip()
  text=fallback if fallback else m['opening']['text']
 else:text=output['text']
 return {**book(w,id),'revision':len(rows),'text':text,'source':('当前回合 · 限知事实' if output.get('text') else ('已知事件回顾' if fallback else '已确认的开篇设定')),'passage':output.get('passage_id',''),'worldtime':w.view('a')['time'],'actions':aa,'people':people,'panel':panel,'usage':totals(root)}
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
def handle(q):
 op=q['op'];root=Path(q['root']);root.mkdir(exist_ok=True,parents=True)
 if op=='catalog':return catalogue()
 if op=='usage':return totals(root)
 if op=='preview':
  source=q['source'];require(isinstance(source,str) and 0<len(source)<=4000,'请输入 1–4000 字设定')
  use_model=q.get('engine','rules')=='model'
  if use_model:
   require(q.get('online') is True,'请先在设置验证 DeepSeek；未生成世界，也没有切换为模板。')
   from genesis_system import propose_with_model,review_summary
   cap=q.get('daily_limit',20);require(type(cap) is int and 1<=cap<=200,'每日调用上限无效')
   m=propose_with_model(source,q['config'],Meter(root,q.get('key',''),cap,q.get('model','deepseek-flash')))
  else:m=propose(source,q['config'])
  v=validate(m);require(v['ok'],'；'.join(v['errors']))
  from genesis_system import review_summary
  PENDING.clear();token=uuid.uuid4().hex;PENDING[token]=m
  return {'title':m['title'],'opening':m['opening']['text'],'warnings':v['warnings'],'token':token,'generator':'DeepSeek · 已请求并收到结构化结果' if use_model else '本机规则候选 · 无模型请求','details':brief(m)}
 if op=='create':
  m=PENDING.get(q['token']);require(m is not None,'请重新预览开篇设定')
  id=uuid.uuid4().hex;stage=root/(id+'.pending');w=LiteWorld(stage,offline=True,mode=q['mode'])
  try:initialize(w,m,confirmed=True)
  finally:w.close()
  os.replace(stage,root/(id+'.sqlite'));PENDING.pop(q['token']);return {'id':id}
 if op=='shelf':
  result=[]
  for p in sorted(root.glob('*.sqlite'),key=lambda p:p.stat().st_mtime,reverse=True):
   with closing(LiteWorld(p,offline=True)) as w:result.append(book(w,p.stem))
  return {'worlds':result}
 id=q['id'];p=wpath(root,id)
 offline=not q.get('online',False);cap=q.get('daily_limit',20)
 require(type(cap) is int and 1<=cap<=200,'每日调用上限无效')
 client=Meter(root,q.get('key',''),cap,q.get('model','deepseek-flash')) if not offline else None
 with closing(LiteWorld(p,model_client=client,offline=offline)) as w:
  if op=='propose_action':
   require(not offline and client is not None,'AI 行动解析需先验证 DeepSeek；还没有执行行动。')
   from intent import IntentParser
   rev=len(w.kernel.records());require(type(q.get('revision')) is int and q['revision']==rev,'世界已变化，请刷新后再解析')
   text=q.get('intent');require(isinstance(text,str) and 0<len(text.strip())<=500,'请写 1–500 字当前意图')
   prop=IntentParser(client).propose(w.view('a'),text.strip(),rev)
   token='';opts=prop.get('options',[])
   if opts:
    # Single-user process memory only. Bound to selected save and revision, never accept edited actions from GUI.
    token=uuid.uuid4().hex;INTENTS.clear();INTENTS[token]=(id,prop)
   return {'status':prop['status'],'clarification':prop.get('clarification',''),'token':token,'options':[dict(o,display=action_preview(w,o)) for o in opts],'revision':rev}
  if op=='literary':
   require(not offline and client is not None,'此操作需先验证 DeepSeek，不会改写世界事实')
   from ane_engine.literary import render_literary
   rows=w.kernel.records();require(q.get('revision')==len(rows),'世界已变化，请刷新')
   last=max((i for i,r in enumerate(rows) if r.get('kind')=='batch'),default=-1)
   require(last>=0,'还没有已结算的行动，请先在世界里行动一次')
   with closing(Studio(root/'reader.db')) as st:
    r=render_literary(st,w.kernel,id,PLAYER,'a',after=last,provider=client,max_output_tokens=512)
   return {k:r.get(k,'') for k in ('text','status','literary_status','passage_id','literary_reason','through')}
  if op=='mode':w.set_mode(q['mode'])
  elif op=='act':
   rev=q['revision'];require(type(rev) is int and rev==len(w.kernel.records()),'世界已变化，请刷新后再行动')
   aa,people=offer_actions(w)
   if 'proposal_token' in q:
    from intent import validate_selected
    ref=q['proposal_token'];selected=INTENTS.get(ref)
    require(selected and selected[0]==id,'候选已失效或属于另一个存档')
    a=validate_selected(w.view('a'),selected[1],q.get('index'),rev)
    INTENTS.pop(ref,None)
   elif 'choice' in q:
    idx=q['choice'];require(type(idx) is int and 0<=idx<len(aa),'当前不可执行该选项');a=aa[idx]['action']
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
       for pref in ('对'+n['name']+'说：','跟'+n['name']+'说：'):
        if t.startswith(pref) and t[len(pref):].strip():a={'kind':'say','targets':[n['id']],'text':t[len(pref):].strip()}
     require(a is not None,'这句话还不能转为合法行动，世界没有推进。可写“去地点”“取水”“休息”，或对身边人物说话。')
   else:
    text=q.get('say','').strip();target=q.get('target');require(isinstance(text,str) and 0<len(text)<=500 and target in {p['id'] for p in people},'请选择身边的人，并写下想说的话（1–500 字）');a={'kind':'say','targets':[target],'text':text}
   r=w.player_turn('a',a,rev)
   res=read(w,id,root)
   statuses=[i['status'] for i in r['own_results']]
   res['outcome']='行动已结算' if statuses==['accepted'] else ('行动未完成：'+','.join(statuses) if statuses else '本批次没有玩家行动。')
   return res
  elif op=='system':system_command(w,'a',q['request'],q['revision'],q['operation'],q['item'])
  elif op=='history':
   # Render past facts actually observed, never observer's omniscient packets.
   rows=w.kernel.records();end=min(int(q.get('end',len(rows))),len(rows));start=max(0,end-10);out=[]
   from engine import narrative
   for seq in range(start,end):
    if rows[seq]['kind']!='batch':continue
    c=narrative.render(narrative.collect(w.kernel,'actor','a',after=seq,through=seq+1),title=metadata(w)['title'])
    if c.get('text'):out.append(c['text'])
   return {'lines':out,'before':start,'end':end}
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
def dispatch(raw):
 try: data=handle(json.loads(raw));return j({'ok':True,'data':data})
 except Exception as e:
  # Do not serialize HTTP requests, prompts, stack traces, headers or credentials.
  if isinstance(e,ValueError):msg=str(e)[:170]
  elif hasattr(e,'code'):msg='服务返回 HTTP '+str(e.code)+'，请核对密钥和模型可用性。'
  elif isinstance(e,(TimeoutError,OSError)):msg='网络或本机读写失败，请检查连接，可手动重试。'
  else:msg='无法完成本次操作（'+type(e).__name__+'）。请重新打开此存档。'
  return j({'ok':False,'message':msg})
