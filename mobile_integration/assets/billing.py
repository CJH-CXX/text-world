"""Local, transactional conservative RMB budgets. No network access.
DeepSeek pricing reference verified by the integrator 2026-12-27:
https://api-docs.deepseek.com/zh-cn/quick_start/pricing/
Known units: yuan per million tokens; peak maximal, range for uncertain time.
"""
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from pathlib import Path
from contextlib import contextmanager
import json,re,sqlite3

RMB_SCALE=10**9
TOKEN_MAX=10_000_000
PRICING_SOURCE='https://api-docs.deepseek.com/zh-cn/quick_start/pricing/'
PRICE_VERIFIED='2026-12-27'
TZ=timezone(timedelta(hours=8))
OFFICIAL={
 'deepseek-flash':(('0.02','1','4'),('0.04','2','8')),
 'deepseek-v4-flash':(('0.02','1','4'),('0.04','2','8')),
 'deepseek-v4-pro':(('0.15','4.5','13.5'),('0.30','9','27')),
}
DEFAULT={'daily_yuan':'0','turn_yuan':'0','tariff':'official','custom_model':'','hit_per_m':'0','miss_per_m':'0','out_per_m':'0'}
class BudgetError(ValueError):pass
def need(ok,msg):
 if not ok:raise BudgetError(msg)
def _today():return datetime.now(TZ).date().isoformat()
def _stamp():return datetime.now(TZ).isoformat()
def _money(n):return None if n is None else format(Decimal(n)/RMB_SCALE,'f')
def _decimal(v,maximum,places):
 need(type(v) in (str,int) and len(str(v))<=32 and bool(re.fullmatch(r'[0-9]+(?:\.[0-9]+)?',str(v))),'请输入非负十进制金额')
 d=Decimal(str(v));need(d<=maximum and d==d.quantize(Decimal(1).scaleb(-places)),'金额超出支持范围/精度');return d
def _budget(v):return int(_decimal(v,1_000_000,9)*RMB_SCALE)
def _rate(v):return int(_decimal(v,100_000,3)*1000) # nano-yuan per token
def _config(raw):
 need(isinstance(raw,dict) and set(raw)<=set(DEFAULT),'无效预算字段')
 s={**DEFAULT,**raw}
 for k in ('daily_yuan','turn_yuan'):s[k]=_money(_budget(s[k]))
 need(s['tariff'] in ('official','custom'),'无效计价方式')
 need(isinstance(s['custom_model'],str) and len(s['custom_model'])<=120,'无效自定义模型')
 for k in ('hit_per_m','miss_per_m','out_per_m'):s[k]=format(Decimal(_rate(s[k]))/1000,'f')
 if s['tariff']=='custom':need(bool(s['custom_model'].strip()) and any(_rate(s[k]) for k in ('hit_per_m','miss_per_m','out_per_m')),'自定义模型及至少一项已确认非零价格必填')
 return s
def _rates(s,model):
 need(isinstance(model,str) and 0<len(model)<=120,'无效模型标识')
 if s['tariff']=='custom':
  need(s['custom_model']==model,'自定义价格未匹配当前模型')
  rates=tuple(_rate(s[k]) for k in ('hit_per_m','miss_per_m','out_per_m'));return rates,rates,'custom'
 need(model in OFFICIAL,'此模型没有核实的官方价格，请配置准确的自定义计价')
 low,high=OFFICIAL[model];return tuple(map(_rate,low)),tuple(map(_rate,high)),'official'
@contextmanager
def _db(root):
 root=Path(root);root.mkdir(exist_ok=True,parents=True)
 con=sqlite3.connect(root/'usage.db',timeout=30,isolation_level=None);con.row_factory=sqlite3.Row
 try:
  con.execute('BEGIN IMMEDIATE')
  con.execute('CREATE TABLE IF NOT EXISTS budget_config(id INTEGER PRIMARY KEY CHECK(id=1),data TEXT NOT NULL)')
  con.execute('''CREATE TABLE IF NOT EXISTS billing_requests(
   id INTEGER PRIMARY KEY,day TEXT NOT NULL,turn_id TEXT NOT NULL,model TEXT NOT NULL,
   source TEXT NOT NULL,started_at TEXT NOT NULL,status TEXT NOT NULL,
   max_in INTEGER NOT NULL,max_out INTEGER NOT NULL,reserved_n INTEGER NOT NULL,
   low_hit INTEGER NOT NULL,low_miss INTEGER NOT NULL,low_out INTEGER NOT NULL,
   high_hit INTEGER NOT NULL,high_miss INTEGER NOT NULL,high_out INTEGER NOT NULL,
   input INTEGER,output INTEGER,hit INTEGER,miss INTEGER,estimated_low_n INTEGER,estimated_high_n INTEGER)''')
  con.execute('CREATE INDEX IF NOT EXISTS billing_day ON billing_requests(day)')
  con.execute('CREATE INDEX IF NOT EXISTS billing_turn ON billing_requests(turn_id)')
  yield con;con.commit()
 except BaseException:con.rollback();raise
 finally:con.close()
def _settings(con):
 row=con.execute('SELECT data FROM budget_config WHERE id=1').fetchone()
 return _config(json.loads(row['data']) if row else {})
def budget_settings(root):
 with _db(root) as con:return _settings(con)
def set_budget(root,config):
 need(isinstance(config,dict),'无效预算设置')
 with _db(root) as con:
  s=_config({**_settings(con),**config});con.execute('INSERT OR REPLACE INTO budget_config VALUES(1,?)',(json.dumps(s,sort_keys=True),));return s
def _legacy(con,day):
 if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='usage'").fetchone():return []
 # Old device-local date is preserved; old price/cache split cannot be recovered.
 return list(con.execute('SELECT status,input,output FROM usage WHERE day=?',(day,)))
def _rows(con,key,val):return list(con.execute('SELECT * FROM billing_requests WHERE '+key+'=?',(val,)))
def _exposure(rows):
 return sum(r['estimated_high_n'] if r['status']=='ok' and r['estimated_high_n'] is not None else max(r['reserved_n'],r['estimated_high_n'] or 0) for r in rows)
def reserve(root,model,turn_id,max_input_tokens,max_output_tokens):
 need(isinstance(turn_id,str) and bool(turn_id) and len(turn_id)<=160,'无效回合编号')
 need(type(max_input_tokens) is int and 1<=max_input_tokens<=TOKEN_MAX and type(max_output_tokens) is int and 1<=max_output_tokens<=TOKEN_MAX,'无法验证输入/输出 token 上界')
 with _db(root) as con:
  s=_settings(con);low,high,source=_rates(s,model)
  amount=max(high[0],high[1])*max_input_tokens+high[2]*max_output_tokens
  now=_stamp();day=now[:10];dr=_rows(con,'day',day);tr=_rows(con,'turn_id',turn_id)
  daily=_budget(s['daily_yuan']);turn=_budget(s['turn_yuan'])
  if daily or turn:
   need(not _legacy(con,day),'今日旧版请求计费尚未确认，无法保证有限金额预算；可等次日或明确设置不限额')
   need(not any(r['status']=='overrun' for r in dr+tr),'存在超出上界的实际用量，暂停有限预算请求')
  if daily:need(_exposure(dr)+amount<=daily,'预计最坏费用超过每日人民币预算，未发送请求')
  if turn:need(_exposure(tr)+amount<=turn,'预计最坏费用超过本回合人民币预算，未发送请求')
  return con.execute("""INSERT INTO billing_requests(day,turn_id,model,source,started_at,status,max_in,max_out,reserved_n,low_hit,low_miss,low_out,high_hit,high_miss,high_out)
    VALUES(?,?,?,?,?,'pending',?,?,?,?,?,?,?,?,?)""",(day,turn_id,model,source,now,max_input_tokens,max_output_tokens,amount,*low,*high)).lastrowid
def _token(u,k):
 v=u.get(k);return v if type(v) is int and v>=0 and v<=TOKEN_MAX else None
def _offpeak(t):
 # China's official peak window is weekdays 09:00–12:00 and 14:00–18:00.
 # Actual dates may include working weekend adjustments, holidays/calendar
 # ambiguity; only non-peak hours are provably off-peak without holiday calendar.
 return not (9<=t.hour<12 or 14<=t.hour<18)
def _known_offpeak(start,end):
 a=datetime.fromisoformat(start);z=datetime.fromisoformat(end)
 # Only recognize intervals fully in one known outside-window segment and day.
 def block(t):
  return 0 if t.hour<9 else 1 if 12<=t.hour<14 else 2 if t.hour>=18 else -1
 return a.date()==z.date() and a<=z and _offpeak(a) and _offpeak(z) and block(a)==block(z)
def settle(root,request_id,usage):
 need(type(request_id) is int and request_id>0,'无效请求编号')
 with _db(root) as con:
  r=con.execute('SELECT * FROM billing_requests WHERE id=?',(request_id,)).fetchone();need(r is not None,'请求预留记录不存在')
  u=usage if isinstance(usage,dict) else {}
  vals=[_token(u,k) for k in ('prompt_tokens','completion_tokens','prompt_cache_hit_tokens','prompt_cache_miss_tokens')]
  keys=('input','output','hit','miss')
  # Preserve known parts; subsequent complete provider receipt can reconcile.
  for i,k in enumerate(keys):
   if vals[i] is None:vals[i]=r[k]
   elif r[k] is not None:need(vals[i]==r[k],'与先前用量报告不一致')
  inp,out,hit,miss=vals
  complete=all(x is not None for x in vals) and hit+miss==inp
  status='ok' if complete else 'partial' if any(x is not None for x in vals) else 'unknown'
  # Do not treat internally inconsistent cache split as valid price computation.
  lo=hi=None
  if complete:
   lo=hit*r['low_hit']+miss*r['low_miss']+out*r['low_out'];hi=hit*r['high_hit']+miss*r['high_miss']+out*r['high_out']
   # Off-peak guaranteed only inside a verified non-peak time interval;
   # cannot infer statutory holidays or charge time on a crossed interval.
   if r['source']=='official' and _known_offpeak(r['started_at'],_stamp()):hi=lo
  overrun=(inp is not None and inp>r['max_in']) or (out is not None and out>r['max_out']) or (hit is not None and hit>r['max_in']) or (miss is not None and miss>r['max_in']) or (hit is not None and miss is not None and hit+miss>r['max_in'])
  if overrun:status='overrun'
  if r['status'] in ('ok','overrun'):
   need((r['status'],r['input'],r['output'],r['hit'],r['miss'])==(status,*vals),'结算记录已确认，不能覆盖');return
  con.execute('UPDATE billing_requests SET status=?,input=?,output=?,hit=?,miss=?,estimated_low_n=?,estimated_high_n=? WHERE id=?',(status,*vals,lo,hi,request_id))
def _summary(rows,legacy=()):
 known=[r for r in rows if r['estimated_high_n'] is not None];incomplete=[r for r in rows if r['status']!='ok']
 esthi=sum(r['estimated_high_n'] for r in known) if known else None if rows or legacy else 0
 estlo=sum(r['estimated_low_n'] for r in known) if known else None if rows or legacy else 0
 held=sum(r['reserved_n'] if r['estimated_high_n'] is None else max(0,r['reserved_n']-r['estimated_high_n']) for r in incomplete)
 unknown=len(legacy)+sum(r['status']=='overrun' and r['estimated_high_n'] is None for r in rows)
 def ksum(k,s):
  vals=[x[k] for x in s if x[k] is not None]
  return sum(vals) if vals else None if rows or legacy else 0
 return dict(calls=len(rows)+len(legacy),input=ksum('input',list(rows)+list(legacy)),output=ksum('output',list(rows)+list(legacy)),
  hit=ksum('hit',rows),miss=ksum('miss',rows),unconfirmed=len(incomplete)+len(legacy),unknown_holds=unknown,
  estimated_yuan=_money(esthi),estimated_low_yuan=_money(estlo),estimated_high_yuan=_money(esthi),
  held_yuan=None if unknown else _money(held),exposure_yuan=None if unknown else _money(_exposure(rows)),
  overrun=sum(r['status']=='overrun' for r in rows),missing_token_reports=len(legacy)+sum(any(r[k] is None for k in ('input','output','hit','miss')) or r['status']=='partial' for r in rows),
  cost_is_estimate=True)
def totals(root):
 with _db(root) as con:
  day=_today();rows=_rows(con,'day',day);res=_summary(rows,_legacy(con,day))
  last=con.execute('SELECT turn_id FROM billing_requests ORDER BY id DESC LIMIT 1').fetchone()
  res['last_turn']=dict(turn_id=last['turn_id'],**_summary(_rows(con,'turn_id',last['turn_id']))) if last else None
  res['budget']=_settings(con);res['day']=day;res['pricing_source']=PRICING_SOURCE;res['pricing_verified']=PRICE_VERIFIED
  return res
