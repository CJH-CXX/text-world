"""Versioned, reader-scoped fixed cards. DeepSeek describes, never sets state/UI.

Trusted host builds from Kernel.packet + actual panel/system snapshots at same
revision. Never accept client-supplied root state, grade registry or catalogue.
Model output is non-authoritative commentary, NOT verified new facts.
"""
from copy import deepcopy
from hashlib import sha256
import json,re,unicodedata
from engine.narrative import RESOURCE_LABELS
from presentation_units import currency_label,organization_label,ROLE_TEXT,ORG_STATUS,ORG_TYPE

SCHEMA='TW-cards-1';CARD_SCHEMA='TW-card-1'
KINDS=frozenset(('character','skill','item','equipment','organization','facility','task','trade','reward'))
TIERS=('common','uncommon','rare','epic','legendary')
TIER_TEXT={'普通':'common','优良':'uncommon','稀有':'rare','史诗':'epic','传说':'legendary'}
MAX_CARDS=96;MAX_ROWS=22;MAX_MODEL_CARDS=12
STATUS={
 'self':'本人','observed':'当前可见','known_contact':'曾有来往（非实时）',
 'known':'已掌握的知识','known_recipe':'已知配方（不表示已完成）',
 'available_experiment':'已知实验（结果未保证）','setting_only':'设定/提案，尚未实现',
 'held':'账本持有','visible':'可见物品','member':'本人所属','here':'当前位置',
 'reachable':'可前往，非当前观测','job_available':'已登记岗位','job_unavailable':'岗位暂无余量',
 'task_open':'尚未完成','task_locked':'待解锁','task_ready':'可领取','task_claimed':'已领取',
 'task_blocked':'暂不能领取','offer':'有效报价','loan_offer':'可见借贷提议','debt':'已结算债务',
 'committed':'已结算回执'}
MODEL_SLOTS={k:('style','explanation') if k in ('character','skill','equipment','facility','organization') else ('explanation',) for k in KINDS}
INSTRUCTION=(
 '你是统一详情卡的文字解说员，不是世界导演或UI开发者。只能从 supplied cards 选择真实ref。'
 '禁止添加实体、改变任何行、名称、数字、进度、奖励、关系、持有量、能力、稀有度、等级或颜色。'
 '每条解说必须提供该卡自己的 basis 键（rows.key），不可引用别的卡或不可见知识。'
 'style 是展示风格建议而非人物真实心理/善恶或能力；explanation 只是对已列字段的通俗解说。'
 '请勿补写新的事件、恩怨、身份、能力、关系、计划结果，不用任何数字/次数/品阶断言。'
 '纯设定不是已实现能力，不宣称获得、兑换、执行、升级、入队或成功。'
 '禁止HTML、Markdown代码、链接、执行指令或自定义UI。返回且只返回JSON：'
 '{"cards":[{"ref":"真实ref","basis":["同卡事实键"],"style":"可选风格","explanation":"可选说明"}]}。'
 '只使用该卡允许 text_slots，不必填写每张卡；没有合规描述可返回空数组。'
)
class CardError(ValueError):pass
def need(x,m):
 if not x:raise CardError(m)
def _ref(kind,key):
 # Stable opaque reference in this actor/world catalogue, not a model-created ID.
 raw=json.dumps([kind,key],ensure_ascii=False,sort_keys=True,separators=(',',':'))
 return kind+':'+sha256(raw.encode()).hexdigest()[:24]
def ref_for(kind,entity_key):
    need(kind in KINDS and isinstance(entity_key,str) and 0<len(entity_key)<=240,'invalid entity reference')
    return _ref(kind,entity_key)
def _safe_text(v,limit=200):
 # Data is rendered as native plain text. Preserve visible content but never
 # emit controls or executable markup in deterministic display fields.
 if not isinstance(v,str):v=str(v)
 v=' '.join(''.join(c if unicodedata.category(c)[0]!='C' else ' ' for c in v).split())
 return v.replace('<','＜').replace('>','＞')[:limit]
def _label(v,default='未命名',n=48):
 return _safe_text(v,n) if isinstance(v,str) and v.strip() else default
def _resource(k):return _label(RESOURCE_LABELS.get(k,k),'物资',24)
def _row(key,label,value):
 if type(value)is bool:t='bool'
 elif type(value)is int:t='int'
 else:t='text';value=_safe_text(value)
 return {'key':key,'label':_safe_text(label,48),'type':t,'value':value}
def _count_rows(prefix,label,m):
 if not isinstance(m,dict):return []
 return [_row(prefix+':'+sha256(str(k).encode()).hexdigest()[:10],label+' · '+_resource(k),v) for k,v in sorted(m.items()) if type(v)is int]
def _known_name(mapping,aid,actor,profile,known):
 if aid==actor:return _label(profile.get('name'), '我')
 return _label(mapping.get(aid),'已知人物') if aid in known else '未公开'
def _grade_for(ref,grades,grade_map):
 rec=grades.get(ref)
 if rec is None:return {'rarity_tier':None,'grade_label':None,'grade_source':None}
 # Grade registry is a trusted deterministic host input (e.g. confirmed public
 # world record or implemented game rule). Never read grades from model prose,
 # talent descriptions, personality, role name or skill understanding.
 need(isinstance(rec,dict) and set(rec)=={'label','source','source_ref'},'invalid authoritative grade record')
 need(rec['source'] in ('world_rule','public_record'),'grade source must be authoritative')
 need(isinstance(rec['label'],str) and 0<len(rec['label'].strip())<=24 and _safe_text(rec['label'],24)==rec['label'],'invalid grade label')
 need(isinstance(rec['source_ref'],str) and 0<len(rec['source_ref'])<=100 and _safe_text(rec['source_ref'],100)==rec['source_ref'],'invalid grade source reference')
 tier=grade_map.get(rec['label'])
 return {'rarity_tier':tier,'grade_label':rec['label'],'grade_source':{'kind':rec['source'],'ref':rec['source_ref']}}

def build_card_catalogue(packet,revision,people=None,places=None,panel=None,system_cards=None,grades=None,grade_map=None,currency_name=None):
 """Create immutable presentation facts from actor-private legal projection.

 people/places may be server dictionaries: only known actor IDs / own current
 or reachable places are accessed. panel/system_cards are trusted snapshots
 from the same world+revision. grades is ONLY backend public/implemented rule
 provenance, absent in current M9 by default (no invented rarity).
 """
 need(isinstance(packet,dict) and isinstance(packet.get('actor'),str) and type(revision)is int and revision>=1,'invalid actor packet/revision')
 currency=currency_label(None,currency_name)
 actor=packet['actor'];p=packet.get('profile') or {};w=packet.get('world') or {};c=packet.get('civilization') or {}
 people=people if isinstance(people,dict) else {};places=places if isinstance(places,dict) else {}
 need(grades is None or isinstance(grades,dict),'invalid grade registry')
 need(grade_map is None or isinstance(grade_map,dict),'invalid grade mapping')
 gm=dict(TIER_TEXT)
 for label,tier in (grade_map or {}).items():
  need(isinstance(label,str) and 0<len(label)<=24 and tier in TIERS,'invalid custom grade mapping')
  if label in TIER_TEXT:need(TIER_TEXT[label]==tier,'cannot remap standard grade')
  gm[label]=tier
 grades=deepcopy(grades or {})
 near={a for a in w.get('nearby',[]) if isinstance(a,str) and a!=actor}
 relations=c.get('relations',{})
 contact={a for a,r in relations.items() if isinstance(a,str) and a!=actor and isinstance(r,dict)}
 heard={o.get('speaker') for o in packet.get('observations',[]) if isinstance(o,dict) and isinstance(o.get('speaker'),str) and o.get('speaker')!=actor}
 traded={o.get('buyer') if o.get('seller')==actor else o.get('seller') for o in c.get('known_trades',[]) if isinstance(o,dict) and actor in (o.get('buyer'),o.get('seller'))}
 known=near|contact|heard|{x for x in traded if isinstance(x,str) and x!=actor}
 here=w.get('place');routes={r['to']:r for r in w.get('routes',[]) if isinstance(r,dict) and isinstance(r.get('to'),str)}
 visible_places=set(routes)|({here} if isinstance(here,str) else set())
 def pname(a):return _known_name(people,a,actor,p,known)
 def loc(a):return _label(places.get(a),'相邻地点') if a in visible_places else '未公开地点'
 def integer(v):return type(v)is int
 cards=[];refs=set()
 def add(kind,key,title,status,rows):
  need(kind in KINDS and status in STATUS,'unknown card template')
  ref=_ref(kind,key)
  if ref in refs:return
  if len(cards)>=MAX_CARDS:return
  refs.add(ref);rows=rows[:MAX_ROWS]
  need(len({r['key'] for r in rows})==len(rows),'duplicate factual field')
  cards.append({'schema':CARD_SCHEMA,'ref':ref,'kind':kind,'title':_label(title),'status':status,'status_label':STATUS[status],
                **({'rarity_tier':None,'grade_label':None,'grade_source':None} if status=='setting_only' else _grade_for(ref,grades,gm)),'rows':rows,'model_text':{},'model_basis':[],'model_text_status':'none'})
 own=[_row('identity','当前身份',_label(p.get('occupation'),'未设定')),_row('location','当前地点',loc(here) if here else '途中')]
 if integer(c.get('cash')):own.append(_row('cash','本人资产（'+currency+'）',c['cash']))
 creation=p.get('creation_details',{})
 if isinstance(creation,dict):
  for k,caption in [('age','年龄'),('gender','性别'),('appearance','外貌设定'),('background','背景设定')]:
   fact=creation.get(k)
   if isinstance(fact,dict) and 'value' in fact:own.append(_row('profile:'+k,caption,fact['value']))
 add('character',actor,pname(actor),'self',own)
 for a in sorted(known):
  rows=[_row('contact_state','来往范围','当前在场' if a in near else '曾见/已知；不代表实时位置')]
  n=(relations.get(a) or {}).get('interactions')
  if integer(n):rows.append(_row('interaction_count','本人交往记录次数',n))
  # Never other personality, occupations, motives, affinity or secret status.
  add('character',a,pname(a),'observed' if a in near else 'known_contact',rows)
 for topic,k in sorted(c.get('knowledge',{}).items()):
  rows=[_row('kind','能力边界','已知知识；不等于无条件技能成功')]
  for code,label in [('understanding','理解度（0–1000）'),('confidence','可信度（0–1000）')]:
   if integer(k.get(code)):rows.append(_row(code,label,k[code]))
  course=c.get('practice_courses',{}).get(topic)
  if isinstance(course,dict):
   rows.append(_row('practice','修习规则（非修为）',course['status']))
   if integer(course.get('minutes')):rows.append(_row('duration','每次修习分钟',course['minutes']))
   if integer(course.get('target')):rows.append(_row('target','下一理解度阶段',course['target']));rows.append(_row('current','本人理解度',k['understanding']))
   rows+=_count_rows('input','每次真实消耗',course.get('input'))
   last=course.get('last',{})
   if isinstance(last,dict) and integer(last.get('attempts')):rows.append(_row('attempts','已完成或取消次数',last['attempts']))
   if isinstance(last,dict) and isinstance(last.get('status'),str):rows.append(_row('last_practice','最近修习结算',last['status']))
  session=c.get('practice_session')
  if isinstance(session,dict) and session.get('topic')==topic:
   rows.append(_row('ongoing','修习正在进行',True));rows.append(_row('until','已登记结束时间',session['until']))
  add('skill','known:'+topic,topic,'known',rows)
 for key,r in sorted(c.get('recipes',{}).items()):
  rows=[_row('rule','能力边界','已知配方；需实际材料及结算')]
  rows+=_count_rows('input','需要',r.get('input'))+_count_rows('output','理论产出',r.get('output'))
  add('skill','recipe:'+key,_resource(key),'known_recipe',rows)
 for key,r in sorted(c.get('experiments',{}).items()):
  rows=[_row('rule','实验边界','允许尝试；尚未保证成功')]+_count_rows('input','实验需消耗',r.get('input'))
  attempt=c.get('experiments_tried',{}).get(key,{})
  if integer(attempt.get('attempts')):rows.append(_row('attempts','真实尝试次数',attempt['attempts']))
  if type(attempt.get('last_success'))is bool:rows.append(_row('last_success','上次实验成功',attempt['last_success']))
  add('skill','experiment:'+key,key,'available_experiment',rows)
 # Fictional ability / talent is an authored design, not a learned skill.
 # No grade assigned from adjectives, even if user says 'legendary'.
 if isinstance(creation,dict):
  for key,caption in [('talents','天赋设定'),('abilities','能力/功法设定')]:
   val=creation.get(key)
   if isinstance(val,dict) and isinstance(val.get('value'),str) and val['value'].strip():
    add('skill','setting:'+key,caption,'setting_only',[_row('setting','玩家档案设定（未实现）',val['value']),_row('rule','权限','无额外战力、法术或资源授权')])
 for k,n in sorted(c.get('inventory',{}).items()):
  if integer(n) and n>0:add('item',k,_resource(k),'held',[_row('amount','当前账本持有量',n),_row('state','归属','本人库存')])
 for item,rec in sorted(w.get('items',{}).items()):
  if not isinstance(rec,dict):continue
  owner=rec.get('owner');holder=rec.get('holder')
  offer=rec.get('offer') if isinstance(rec.get('offer'),dict) else {}
  if owner!=actor and holder!=actor and (holder not in near or not (rec.get('public') is True or offer.get('buyer')==actor)):continue
  kind='equipment' if rec.get('kind') in ('equipment','weapon','armor','tool') or rec.get('type') in ('equipment','weapon','armor','tool') else 'item'
  # Existence and holder/owner are deterministic; do not infer equipped or
  # usable status from ownership or claimed magical equipment description.
  rows=[_row('owner','可知归属',pname(owner)),_row('holder','可知持有人',pname(holder)),_row('state','装备/功能边界','存在的物品；持有不等于已装备或能力生效')]
  public=rec.get('public_grade')
  ref=_ref(kind,'world:'+item)
  # M9 itself has no rarity mechanics. Only a specifically public,
  # confirmed visible item record may provide its displayed label. This
  # is a public record, not proof of functional power.
  if ref not in grades and isinstance(public,dict) and set(public)=={'public','label','source_ref'} and public['public'] is True:
   candidate={'label':public['label'],'source':'public_record','source_ref':public['source_ref']}
   try:_grade_for(ref,{ref:candidate},gm);grades[ref]=candidate
   except CardError:pass
  add(kind,'world:'+item,_label(rec.get('label'),item), 'held' if owner==actor and holder==actor else 'visible',rows)
 for gid,g in sorted(c.get('groups',{}).items()):
  members=g.get('members',{});mine=actor in members
  if not mine and g.get('place')!=here:continue
  rows=[_row('type','组织类型',ORG_TYPE.get(g.get('type'),'未公开')),_row('status','实际组织状态',ORG_STATUS.get(g.get('status'),'未公开')),
        _row('member_count','可知成员数',len(members))]
  if mine:
   rows.append(_row('role','本人角色','已确认现任管理者' if g.get('archive_existing') is True and members[actor]=='founder' else ROLE_TEXT.get(members[actor],'成员')))
   if g.get('archive_existing') is True:rows.append(_row('archive_treasury','原档金库','未知，未转入当前账本'))
   rows+=_count_rows('vault','本人权限内公共库存',g.get('vault'))
  if isinstance(g.get('goal'),str):rows.append(_row('public_goal','公开目标',g['goal']))
  add('organization',gid,_label(g.get('label'),organization_label(gid)),'member' if mine else 'observed',rows)
 if here is not None:
  rows=[_row('place','当前场所',loc(here)),_row('access','处境','身处此处，仅记录实际资源和工作')]
  rows+=_count_rows('stock','可见库存',c.get('stocks'))
  for j,r in sorted(c.get('jobs',{}).items()):
   rows.append(_row('job:'+sha256(j.encode()).hexdigest()[:8],'已登记岗位',_label(r.get('label'),j)))
  add('facility',here,loc(here),'here',rows)
 for dest,route in sorted(routes.items()):
  if dest==here:continue
  rows=[_row('access','可知范围','可以前往；尚未看见当前场所内部状态')]
  if integer(route.get('minutes')):rows.append(_row('travel','记录移动耗时（分钟）',route['minutes']))
  add('facility',dest,loc(dest),'reachable',rows)
 for j,r in sorted(c.get('jobs',{}).items()):
  remain=r.get('remaining');rows=[_row('boundary','状态','已登记工作；报酬仅在真实结算后入账')]
  if integer(r.get('wage')):rows.append(_row('wage','登记报酬（'+currency+'）',r['wage']))
  if integer(remain):rows.append(_row('remaining','剩余岗位容量',remain))
  if r.get('topic'):rows.append(_row('knowledge','工作条件',r['topic']))
  add('task','job:'+j,_label(r.get('label'),j),'job_available' if integer(remain) and remain>0 else 'job_unavailable',rows)
 for key,o in sorted(c.get('offers',{}).items()):
  if o.get('seller')!=actor and o.get('seller') not in near:continue
  rows=[_row('seller','公开报价者',pname(o.get('seller'))),_row('resource','交易物资',_resource(o.get('resource','物资')))]
  for field,label in [('amount','报价数量'),('unit_price','已登记单价（'+currency+'）')]:
   if integer(o.get(field)):rows.append(_row(field,label,o[field]))
  add('trade','offer:'+key,'物资报价 · '+_resource(o.get('resource','物资')),'offer',rows)
 for subtype,records,stat in [('loan',c.get('loan_offers',{}),'loan_offer'),('debt',c.get('debts',{}),'debt')]:
  for key,o in sorted(records.items()):
   if actor not in (o.get('lender'),o.get('target'),o.get('borrower')):continue
   rows=[_row('lender','出借人',pname(o.get('lender'))),_row('borrower','相关借款人',pname(o.get('target',o.get('borrower'))))]
   for field,label in [('amount','本金提议（'+currency+'）'),('repayment','应还提议（'+currency+'）'),('principal','结算本金（'+currency+'）'),('outstanding','当前欠款（'+currency+'）')]:
    if integer(o.get(field)):rows.append(_row(field,label,o[field]))
   add('trade',subtype+':'+key,'借贷信息' if subtype=='loan' else '债务记录',stat,rows)
 for o in c.get('known_trades',[])[-6:]:
  if actor not in (o.get('buyer'),o.get('seller')):continue
  rows=[_row('seller','实际卖方',pname(o.get('seller'))),_row('buyer','实际买方',pname(o.get('buyer'))),_row('resource','物资',_resource(o.get('resource','物资')))]
  if integer(o.get('amount')) and integer(o.get('unit_price')):
   rows+= [_row('amount','实际成交数量',o['amount']),_row('unit_price','实际成交单价（'+currency+'）',o['unit_price'])]
   add('trade','settled:'+json.dumps(o,ensure_ascii=False,sort_keys=True),'已成交 · '+_resource(o.get('resource','物资')),'committed',rows)
 # System cards must be provided by the deterministic system adapter for the
 # current PLAYER and same revision. Disabled/unverified snapshots never grant
 # or display system authority based on prose.
 if isinstance(panel,dict) and panel.get('schema')=='tw.panels/1' and panel.get('revision')==revision and panel.get('system_enabled') is True:
  if system_cards is not None:
   need(isinstance(system_cards,dict) and system_cards.get('schema')=='tw.system.cards/1' and system_cards.get('revision')==revision,'stale/unverified system snapshot')
   for t in system_cards.get('cards',[]):
    if t.get('kind') not in ('gift','quest'):continue
    state=t.get('status');stat={'待解锁':'task_locked','已领取':'task_claimed','可领取':'task_ready','尚未完成':'task_open'}.get(state,'task_blocked')
    rows=[_row('task_state','系统实际状态',state or '未确认'),_row('requirement','委托要求',t.get('text','')),
          _row('available','当前允许领取',t.get('available') is True),_row('claimed','已结算领取',t.get('claimed') is True)]
    progress=t.get('progress',{})
    for field,label in [('current','已记录进度'),('target','目标进度')]:
     if integer(progress.get(field)):rows.append(_row(field,label,progress[field]))
    # These are contingent/recorded reward entitlements, not obtained inventory.
    rows+=_count_rows('reward','规则奖励（领取后才入库）',t.get('rewards'))
    add('task','system:'+str(t['id']),t.get('title','系统委托'),stat,rows)
   for t in system_cards.get('events',[]):
    if t.get('kind')!='receipt' or not integer(t.get('seq')) or not 1<=t['seq']<=revision:continue
    rows=[_row('receipt','已结算事件序号',t['seq']),_row('event','记录类型',t.get('title','系统回执'))]
    rows+=_count_rows('delta','实际库存变化（负数为扣除）',t.get('delta'))
    add('reward',str(t['id']),t.get('title','系统回执'),'committed',rows)
 return {'schema':SCHEMA,'actor':actor,'revision':revision,'cards':cards}

def _catalog(catalogue):
 need(isinstance(catalogue,dict) and set(catalogue)=={'schema','actor','revision','cards'} and catalogue.get('schema')==SCHEMA and isinstance(catalogue.get('actor'),str) and type(catalogue.get('revision'))is int and isinstance(catalogue.get('cards'),list) and len(catalogue['cards'])<=MAX_CARDS,'invalid card catalogue')
 out={}
 for c in catalogue['cards']:
  need(isinstance(c,dict) and set(c)=={'schema','ref','kind','title','status','status_label','rarity_tier','grade_label','grade_source','rows','model_text','model_basis','model_text_status'} and c['schema']==CARD_SCHEMA and c['kind'] in KINDS and c['status'] in STATUS and c['status_label']==STATUS[c['status']] and c['ref'] not in out and re.fullmatch(r'('+c['kind']+r'):[0-9a-f]{24}',c['ref']),'invalid fixed card template')
  need(isinstance(c['title'],str) and 1<=len(c['title'])<=48 and c['title']==_safe_text(c['title'],48),'invalid card title')
  need(isinstance(c['rows'],list) and len(c['rows'])<=MAX_ROWS,'invalid rows')
  keys=set()
  for row in c['rows']:
   need(isinstance(row,dict) and set(row)=={'key','label','type','value'} and isinstance(row['key'],str) and row['key'] not in keys and isinstance(row['label'],str),'invalid fixed field')
   need((row['type']=='int' and type(row['value'])is int) or (row['type']=='bool' and type(row['value'])is bool) or (row['type']=='text' and isinstance(row['value'],str)),'field type mismatch')
   need(1<=len(row['key'])<=100 and 1<=len(row['label'])<=48 and _safe_text(row['label'],48)==row['label'],'invalid row key or label')
   if row['type']=='int':need(abs(row['value'])<=10**15,'card integer outside safe bound')
   if row['type']=='text':need(_safe_text(row['value'])==row['value'],'invalid card row text')
   keys.add(row['key'])
  need(c['rarity_tier'] is None or c['rarity_tier'] in TIERS,'invalid rarity')
  if c['grade_source'] is None:need(c['rarity_tier'] is None and c['grade_label'] is None,'grade needs provenance')
  else:need(isinstance(c['grade_source'],dict) and set(c['grade_source'])=={'kind','ref'} and c['grade_source']['kind'] in ('world_rule','public_record') and isinstance(c['grade_label'],str),'invalid grade provenance')
  if c['status']=='setting_only':need(c['rarity_tier'] is None and c['grade_label'] is None and c['grade_source'] is None,'setting cannot claim rarity')
  text=c['model_text'];basis=c['model_basis'];status=c['model_text_status']
  if status=='none':need(text=={} and basis==[],'unexpected model text')
  else:
   need(status=='unverified_explanation' and isinstance(text,dict) and bool(text) and set(text)<=set(MODEL_SLOTS[c['kind']]),'invalid commentary fields')
   need(isinstance(basis,list) and basis and all(isinstance(x,str) and x in keys for x in basis) and len(set(basis))==len(basis),'invalid commentary basis')
   for k,v in text.items():_model_text(v,100 if k=='style' else 320)
   if c['status']=='setting_only' and 'explanation'in text:need(text['explanation'].startswith(('设定参考：','提案参考：')),'setting explanation must mark unimplemented')
  out[c['ref']]=c
 return out

def _eligible(catalogue,refs):
 by=_catalog(catalogue)
 if refs is None:return list(by)[:MAX_MODEL_CARDS]
 need(isinstance(refs,list) and len(refs)<=MAX_MODEL_CARDS and all(isinstance(x,str) and x in by for x in refs) and len(set(refs))==len(refs),'unknown or duplicate visible card reference')
 return refs
def model_context(catalogue,refs=None):
 by=_catalog(catalogue);selected=_eligible(catalogue,refs)
 return {'schema':'TW-card-context-1','revision':catalogue['revision'],'cards':[
  {**{k:deepcopy(by[ref][k]) for k in ('ref','kind','title','status','status_label','rarity_tier','grade_label','grade_source','rows')},'text_slots':list(MODEL_SLOTS[by[ref]['kind']])} for ref in selected]}

QUANT=re.compile(r'\d|[零〇一二两三四五六七八九十百千万亿]+(?:级|层|阶|点|枚|件|个|金|元|贡献|倍|年|月|天|次|名|%)|[%％]')
CLAIMS=re.compile(r'恶人|好人|坏人|奸诈|邪恶|恶毒|善良之人|忠诚无比|人格高下|天生恶|已(?:获得|装备|兑换|领取|习得|突破|升级|成功|入队|加入|掌握)|自动(?:获得|完成|兑换)|凭空|强制(?:加入|服从)|无敌|战力|善恶评级|保证(?:成功|得到)|未经授权')
def _model_text(value,limit):
 need(isinstance(value,str) and 1<=len(value.strip())<=limit,'model text missing/too long')
 need(value==value.strip() and not any(unicodedata.category(c)[0]=='C' or c in '<>`' for c in value) and not re.search(r'https?://|javascript:|data:|\[[^\]]*\]\(',value,re.I),'model text must be plain non-executable prose')
 need(not QUANT.search(value) and not CLAIMS.search(value),'state/quantity claim belongs only to factual fields')
 return value

def apply_model_cards(catalogue,reply,refs=None):
 by=_catalog(catalogue);allowed=set(_eligible(catalogue,refs))
 need(isinstance(reply,dict) and set(reply)=={'cards'} and isinstance(reply['cards'],list) and len(reply['cards'])<=MAX_MODEL_CARDS,'invalid model card envelope')
 enrich={}
 for raw in reply['cards']:
  need(isinstance(raw,dict) and isinstance(raw.get('ref'),str) and raw['ref'] in allowed and raw['ref'] not in enrich,'unknown/duplicate/invisible card')
  c=by[raw['ref']];slots=MODEL_SLOTS[c['kind']]
  need(set(raw)<={'ref','basis',*slots} and {'ref','basis'}<=set(raw) and bool(set(raw)&set(slots)),'model cannot set UI/immutable facts')
  basis=raw['basis'];keys={r['key'] for r in c['rows']}
  need(isinstance(basis,list) and 1<=len(basis)<=MAX_ROWS and all(isinstance(x,str) and x in keys for x in basis) and len(set(basis))==len(basis),'model basis must be own card facts')
  text={slot:_model_text(raw[slot],100 if slot=='style' else 320) for slot in slots if slot in raw}
  if c['status']=='setting_only' and 'explanation'in text:
   need(text['explanation'].startswith(('设定参考：','提案参考：')),'setting explanation must mark unimplemented')
  enrich[raw['ref']]=(text,deepcopy(basis))
 result=deepcopy(catalogue)
 for c in result['cards']:
  if c['ref'] in enrich:
   c['model_text'],c['model_basis']=enrich[c['ref']]
   c['model_text_status']='unverified_explanation'
 return validate_catalogue(result,catalogue)

def validate_catalogue(catalogue,trusted_catalogue=None):
    # Public DTO validator. With trusted snapshot, reject modifications to any
    # deterministic row/identity/status/grade and any new/deleted/reordered card.
    # No data is executed or written. Render validated DTOs as plain text.
    by=_catalog(catalogue)
    if trusted_catalogue is not None:
        old=_catalog(trusted_catalogue)
        need(catalogue['actor']==trusted_catalogue['actor'] and catalogue['revision']==trusted_catalogue['revision'] and list(by)==list(old),'card catalogue changed identity/revision')
        mutable={'model_text','model_basis','model_text_status'}
        for ref,c in by.items():
            need(all(c[k]==old[ref][k] for k in c if k not in mutable),'deterministic card fields modified')
    return deepcopy(catalogue)

def describe_cards(catalogue,provider,refs=None,max_tokens=1200):
 """Optional ONE strict provider call. Consumer handles error/usage accounting;
 existing deterministic cards remain usable. Do not run automatically on read."""
 need(callable(provider) and type(max_tokens)is int and 1<=max_tokens<=4096,'invalid model callback/budget')
 reply,usage=provider(INSTRUCTION,model_context(catalogue,refs),max_tokens)
 return apply_model_cards(catalogue,reply,refs),usage
