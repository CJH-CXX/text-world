"""M8 optional deterministic civilization layer; independently implemented, no third-party code."""
from copy import deepcopy
from . import practice
import math,re
PRACTICE_FIELDS={'civ_practice':{'kind','topic'},'civ_practice_cancel':{'kind'}}
FIELDS={**PRACTICE_FIELDS,
 'civ_work':{'kind','job'},'civ_harvest':{'kind','resource','amount'},'civ_produce':{'kind','recipe'},'civ_consume':{'kind','resource','amount'},
 'civ_offer':{'kind','resource','amount','price'},'civ_buy':{'kind','seller','resource','amount'},
 'civ_loan_offer':{'kind','target','amount','repayment'},'civ_borrow':{'kind','lender'},'civ_repay':{'kind','lender','amount'},
 'civ_teach':{'kind','target','topic'},'civ_experiment':{'kind','topic'},'civ_socialize':{'kind','target'},
 'civ_form':{'kind','group','group_type'},'civ_join':{'kind','group'},'civ_leave':{'kind','group'},
 'civ_deposit':{'kind','group','resource','amount'},'civ_withdraw':{'kind','group','resource','amount'},
 'civ_vote_close':{'kind','group'},'civ_dissolve':{'kind','group'},'civ_rule_propose':{'kind','group','policy'},'civ_rule_vote':{'kind','group','accept'}}
# TextWorld reserves this exact identifier for private system reward/shop.
# All ordinary resources (including cash, credits and other coins) are unchanged.
SYSTEM_MERIT='tw_merit'
def ordinary_materials(mapping):return SYSTEM_MERIT not in mapping
GROUP_TYPES={'family','friend','interest','commercial','religious','political','academic','informal'}
def need(ok,why):
    if not ok:raise ValueError(why)
def integer(v,lo=0,hi=10**9):return type(v) is int and lo<=v<=hi
def identifier(v):return isinstance(v,str) and re.fullmatch(r'[\w.-]{1,60}',v) is not None
def money_map(m):
    need(isinstance(m,dict) and all(identifier(k) and integer(v) for k,v in m.items()),'invalid quantity map');return deepcopy(m)
def clamp(x):return max(0.,min(1.,x))
def add(m,k,n):
    m[k]=m.get(k,0)+n
    need(m[k]>=0,'negative ledger')
def event(s,t,a,kind,**data):
    s['event_count']+=1;s['events'].append({'seq':s['event_count'],'time':t,'actor':a,'kind':kind,**data});s['events']=s['events'][-160:]
def total_material(s):
    out={}
    for ledger in list(s['stocks'].values())+list(s['inventories'].values())+list(s['reserves'].values())+[g['vault'] for g in s['groups'].values()]:
        for k,v in ledger.items():add(out,k,v)
    return out
def conservation(s):
    actual=total_material(s);keys=set(actual)|set(s['initial_total'])|set(s['created'])|set(s['destroyed'])
    expected={k:s['initial_total'].get(k,0)+s['created'].get(k,0)-s['destroyed'].get(k,0) for k in keys}
    return {'ok':all(actual.get(k,0)==expected[k] for k in keys) and sum(s['cash'].values())==s['initial_cash'],'material':actual,'expected':expected,'currency':sum(s['cash'].values()),'initial_currency':s['initial_cash']}
def initialize(spec,actors,world_state):
    need(isinstance(spec,dict) and isinstance(world_state,dict),'civilization requires spatial world')
    places=world_state['places'];ids=list(actors)
    def local_map(name,keys):
        cfg=spec.get(name,{}) or {};need(isinstance(cfg,dict) and set(cfg)<=set(keys),name+' keys');return {k:money_map(cfg.get(k,{})) for k in keys}
    cash=spec.get('cash',{});need(isinstance(cash,dict) and set(cash)<=set(ids) and all(integer(v) for v in cash.values()),'civilization cash')
    recipes=deepcopy(spec.get('recipes',{}));experiments=deepcopy(spec.get('experiments',{}))
    for k,r in recipes.items():
        need(identifier(k) and isinstance(r,dict) and isinstance(r.get('output'),dict) and bool(r['output']),'recipe')
        money_map(r.get('input',{}));money_map(r['output']);need(ordinary_materials(r.get('input',{})) and ordinary_materials(r['output']),'system merit is not a recipe material');need(bool(r.get('input')) and sum(r['input'].values())>0,'recipe requires material inputs');need(sum(r['output'].values())>0,'recipe output');need(isinstance(r.get('requires',[]),list) and all(identifier(x) for x in r.get('requires',[])),'recipe prerequisites')
    for k,r in experiments.items():
        need(identifier(k) and isinstance(r,dict) and bool(r.get('input')) and sum(money_map(r['input']).values())>0,'experiment requires material cost');need(isinstance(r.get('requires',[]),list) and all(identifier(x) for x in r.get('requires',[])),'experiment prerequisites');need(integer(r.get('threshold',500),0,1000),'experiment threshold');need(ordinary_materials(r['input']),'system merit is not an experimental input')
    regen=deepcopy(spec.get('regeneration',{}))
    for p,rr in regen.items():
        need(p in places,'regeneration place')
        for res,r in rr.items():need(res!=SYSTEM_MERIT and identifier(res) and isinstance(r,dict) and integer(r.get('period'),1) and integer(r.get('amount'),1),'regeneration bounded rate')
    people={};know={};known=spec.get('knowledge',{})
    need(set(known)<=set(ids),'knowledge actors')
    for a,p in actors.items():
        traits=p.get('personality',{});care=float(traits.get('cooperation',.5));trust=float(traits.get('trust',.5))
        tr={'cooperation':clamp(care),'trust':clamp(trust),'curiosity':clamp(float(p.get('curiosity',.5))),'prudence':clamp(float(p.get('prudence',.5)))}
        people[a]={'drives':{'hunger':.30,'thirst':.25,'safety':.25,'affiliation':.40,'esteem':.30,'purpose':.40,'wealth':.25},'traits':tr,'traits_history':[{'time':0,**tr}],'drive_history':[],'experiences':0,'last_action':None,'relations':{},'goal':None,'teaching':{},'experiments_tried':{},'preferences':{k:clamp(float(p.get('preferences',{}).get(k,.5))) for k in ('security','care','curiosity','wealth','purpose')},'values':deepcopy(p.get('values',[])),'aspirations':deepcopy(p.get('aspirations',[])),'fears':deepcopy(p.get('fears',[]))}
        drive_cfg=p.get('initial_drives',{})
        need(isinstance(drive_cfg,dict) and set(drive_cfg)<=set(people[a]['drives']) and all(type(v) in (int,float) and math.isfinite(v) and 0<=v<=1 for v in drive_cfg.values()),'invalid initial drives')
        people[a]['drives'].update(deepcopy(drive_cfg))
        know[a]={}
        for topic,level in known.get(a,{}).items():
            need(identifier(topic) and integer(level,0,1000),'knowledge level');know[a][topic]={'confidence':level,'understanding':level,'last_used':0,'last_decay':0,'sources':[{'kind':'initial','actor':a,'time':0}]}
    s={'at':0,'stocks':local_map('stocks',places),'reserves':local_map('reserves',places),'inventories':local_map('inventories',ids),'cash':{a:cash.get(a,0) for a in ids},'recipes':recipes,'experiments':experiments,'regeneration':regen,'people':people,'knowledge':know,'offers':{},'loan_offers':{},'debts':{},'groups':{},'organization_history':[],'price_history':[],'innovation_history':[],'knowledge_history':[],'events':[],'event_count':0,'created':{},'destroyed':{},'initial_cash':sum(cash.values()),'counts':{}}
    # Genesis may fund merit in a protected reserve; only the system adapter
    # may move it to the bound player's inventory through a validated reward.
    need(all(ordinary_materials(m) for m in s['stocks'].values()) and all(ordinary_materials(m) for m in s['inventories'].values()),'system merit may only be funded in genesis reserves')
    rel=spec.get('relations',{})
    need(isinstance(rel,dict) and set(rel)<=set(people),'initial relation map')
    for a,targets in rel.items():
        need(isinstance(targets,dict),'relationship targets')
        for b,r in targets.items():
            need(b!=a and b in people and isinstance(r,dict) and set(r)=={'trust','affinity','interactions'},'invalid initial relation')
            need(all(type(r[k]) in (int,float) and math.isfinite(r[k]) and 0<=r[k]<=1 for k in ('trust','affinity')) and integer(r['interactions']),'invalid relation value')
            people[a]['relations'][b]=deepcopy(r)
    groups=spec.get('groups',{})
    need(isinstance(groups,dict),'initial groups')
    for gid,g in groups.items():
        need(identifier(gid) and isinstance(g,dict) and g.get('type') in GROUP_TYPES and g.get('place') in places,'invalid initial organization')
        members=g.get('members',{});founder=g.get('founder');policy=g.get('rule','founder_withdrawal')
        need(isinstance(members,dict) and founder in members and set(members)<=set(people) and all(v in ('founder','member') for v in members.values()) and members[founder]=='founder' and sum(v=='founder' for v in members.values())==1 and policy in ('founder_withdrawal','member_withdrawal','treasury_lock'),'invalid organization membership')
        need(ordinary_materials(g.get('vault',{})),'system merit cannot fund a group treasury')
        s['groups'][gid]={'type':g['type'],'place':g['place'],'founder':founder,'members':deepcopy(members),'vault':money_map(g.get('vault',{})),'votes':[],'formed':0,'status':'active' if len(members)>=2 else 'proposed','goal':str(g.get('goal',g['type']))[:500],'rule':policy,'rule_proposal':None}
        s['organization_history'].append({'time':0,'group':gid,'event':'initial_import','actor':founder})
    jobs=spec.get('jobs',{})
    need(isinstance(jobs,dict),'initial job registry')
    s['jobs']={}
    for j,r in jobs.items():
        need(identifier(j) and isinstance(r,dict) and r.get('place') in places and r.get('employer') in people and integer(r.get('wage'),1) and integer(r.get('capacity'),1),'invalid job')
        topic=r.get('topic');need(topic is None or identifier(topic),'invalid job knowledge prerequisite')
        s['jobs'][j]={'place':r['place'],'employer':r['employer'],'wage':r['wage'],'capacity':r['capacity'],'topic':topic,'label':str(r.get('label',j))[:120],'period':-1,'used':0}
    if 'progression' in spec:s['progression']=practice.initialize(spec['progression'],actors,world_state)
    s['initial_total']=total_material(s);return s
def advance(s,t,routine_actor=None):
    need(integer(t) and t>=s['at'],'civilization time reversal');dt=t-s['at']
    if not dt:return s
    for p,rr in s['regeneration'].items():
        for res,r in rr.items():
            need(res!=SYSTEM_MERIT,'system merit regeneration forbidden')
            periods=t//r['period']-s['at']//r['period'];n=min(s['reserves'][p].get(res,0),periods*r['amount'])
            if n:
                add(s['reserves'][p],res,-n);add(s['stocks'][p],res,n);event(s,t,None,'environment_transfer',place=p,resource=res,amount=n)
    for a,p in s['people'].items():
        d=p['drives'];inv=s['inventories'][a];cash=s['cash'][a]
        if a!=routine_actor:
            d['hunger']=clamp(d['hunger']+dt/2880);d['thirst']=clamp(d['thirst']+dt/2160)
        d['affiliation']=clamp(d['affiliation']+dt/7200);d['purpose']=clamp(d['purpose']+dt/7200)
        if a!=routine_actor:d['safety']=clamp(d['safety']+dt*(.00011 if inv.get('food',0)<1 or inv.get('water',0)<1 else -.00004))
        if a!=routine_actor and d['safety']>.7 and min(inv.get('food',0),inv.get('water',0))==0:
            p['traits']['prudence']=clamp(p['traits']['prudence']+min(.002,dt/600000));p['traits']['trust']=clamp(p['traits']['trust']-min(.001,dt/1200000))
        d['wealth']=clamp(d['wealth']+dt*(.00005 if cash<5 else -.000035));d['esteem']=clamp(d['esteem']+dt/12000)
    for a,topics in s['knowledge'].items():
        for topic,k in topics.items():
            begin=max(k.get('last_used',0),k.get('last_decay',0));periods=(t-begin)//10080
            if periods>0:
                old=k['confidence'];k['confidence']=max(0,old-periods*12);k['understanding']=max(0,k['understanding']-periods*6);k['last_decay']=begin+periods*10080
                event(s,t,a,'knowledge_decay',topic=topic,old_confidence=old,new_confidence=k['confidence'])
    s['at']=t;practice.complete(s,t,event);return s
def shock(s,place,resource,amount,t):
    need(resource!=SYSTEM_MERIT and place in s['stocks'] and identifier(resource) and integer(amount,1) and t==s['at'],'invalid crisis')
    need(s['stocks'][place].get(resource,0)>=amount,'crisis exceeds stock')
    add(s['stocks'][place],resource,-amount);add(s['destroyed'],resource,amount)
    event(s,t,None,'resource_shock',place=place,resource=resource,amount=amount);need(conservation(s)['ok'],'conservation')
def on_conflict(s,a,kind,reason,t):
    p=s['people'][a];d=p['drives'];d['safety']=clamp(d['safety']+.012);d['esteem']=clamp(d['esteem']+.008);p['traits']['prudence']=clamp(p['traits']['prudence']+.0004);p['experiences']+=1
    if p['experiences']%5==0:
        p['traits_history'].append({'time':t,**p['traits']});p['traits_history']=p['traits_history'][-100:]
        p['drive_history'].append({'time':t,**d});p['drive_history']=p['drive_history'][-100:]
    event(s,t,a,'action_conflict',action_kind=kind,reason=reason)
def know_ok(s,a,requirements):return all(s['knowledge'][a].get(k,{}).get('understanding',0)>=400 for k in requirements)
def view(s,a,world_projection):
    w=world_projection or {};place=w.get('place');near=set(w.get('nearby',[]))-{a};p=s['people'][a]
    groups={}
    for k,g in s['groups'].items():
        if a in g['members']:
            groups[k]=g if 'archive_roles' not in g or a==g['founder'] else {**g,'archive_roles':{a:g['archive_roles'][a]} if a in g['archive_roles'] else {}}
        elif place is not None and g['place']==place:groups[k]={x:g[x] for x in ('type','place','founder','status','formed','goal','rule')};groups[k].update({'label':g['label']} if 'label' in g else {});groups[k]['members']={b:role for b,role in g['members'].items() if b in near}
    return deepcopy({**practice.projection(s,a,place),'actor':a,'place':place,'nearby':sorted(near),'at':s['at'],'drives':p['drives'],'traits':p['traits'],'traits_history':p['traits_history'][-8:],'drive_history':p['drive_history'][-8:],'goals':[p['goal']] if p['goal'] else [],'goal':p['goal'],'values':p['values'],'aspirations':p['aspirations'],'fears':p['fears'],'relations':p['relations'],'teaching':p['teaching'],'experiments_tried':p.get('experiments_tried',{}),'preferences':p.get('preferences',{}),'inventory':s['inventories'][a],'cash':s['cash'][a],'known_trades':[e for e in s['price_history'] if a in (e.get('buyer'),e.get('seller'))][-20:],'stocks':s['stocks'].get(place,{}),'jobs':{j:{**r,'remaining':r['capacity']-(r['used'] if r['period']==s['at']//1440 else 0)} for j,r in s.get('jobs',{}).items() if r['place']==place and r['employer']!=a},'recipes':{k:r for k,r in s['recipes'].items() if know_ok(s,a,r.get('requires',[]))},'experiments':{k:r for k,r in s['experiments'].items() if know_ok(s,a,r.get('requires',[]))},'knowledge':s['knowledge'][a],'offers':{k:o for k,o in s['offers'].items() if o['seller']==a or o['seller'] in near},'loan_offers':{k:o for k,o in s['loan_offers'].items() if o['target']==a or o['lender']==a},'debts':{k:d for k,d in s['debts'].items() if a in (d['lender'],d['borrower'])},'groups':groups,'recent_events':[e for e in s['events'] if e['actor']==a or e.get('target')==a][-20:]})
def apply(s,a,x,t,world_state):
    k=x['kind'];need(k in FIELDS and set(x)==FIELDS[k],'invalid civilization action');need(a in s['people'] and t==s['at'],'invalid actor/time')
    need(x.get('resource')!=SYSTEM_MERIT,'system merit only reward/shop')
    need(not practice.active(s,a) or k=='civ_practice_cancel','ongoing practice occupies this actor')
    if k=='civ_produce':
        recipe=s['recipes'].get(x['recipe']) or {}
        need(ordinary_materials(recipe.get('input',{})) and ordinary_materials(recipe.get('output',{})),'system merit only reward/shop')
    if k=='civ_experiment':
        experiment=s['experiments'].get(x['topic']) or {}
        need(ordinary_materials(experiment.get('input',{})),'system merit only reward/shop')
    w=world_state;need(a not in w['busy'],'in transit');place=w['positions'][a];inv=s['inventories'][a];p=s['people'][a];d=p['drives']
    def near(b):return isinstance(b,str) and b!=a and b in w['positions'] and b not in w['busy'] and w['positions'][b]==place
    def amount(n):need(integer(n,1),'invalid amount');return n
    def take(m,r,n):need(isinstance(r,str) and m.get(r,0)>=n,'insufficient material');add(m,r,-n)
    def input_material(m):
        for r,n in m.items():need(inv.get(r,0)>=n,'missing recipe inputs')
        for r,n in m.items():take(inv,r,n);add(s['destroyed'],r,n)
    def relation(other,effect):
        rel=p['relations'].setdefault(other,{'trust':.5,'affinity':.5,'interactions':0});rel['trust']=clamp(rel['trust']+.025*effect);rel['affinity']=clamp(rel['affinity']+.035*effect);rel['interactions']+=1
    def finish(goal):
        p['last_action']={'time':t,'kind':k};p['goal']=goal;p['experiences']+=1
        effect=.001 if k in ('civ_teach','civ_socialize','civ_deposit','civ_repay','civ_join') else .0002
        p['traits']['cooperation']=clamp(p['traits']['cooperation']+effect)
        p['traits']['curiosity']=clamp(p['traits']['curiosity']+(.001 if k=='civ_experiment' else 0));p['traits']['trust']=clamp(p['traits']['trust']+(.0005 if k in ('civ_buy','civ_teach','civ_repay','civ_join') else 0))
        if p['experiences']%5==0:
            p['traits_history'].append({'time':t,**p['traits']});p['traits_history']=p['traits_history'][-100:]
            p['drive_history'].append({'time':t,**d});p['drive_history']=p['drive_history'][-100:]
        s['counts'][k]=s['counts'].get(k,0)+1;event(s,t,a,k,action=deepcopy(x),target=x.get('target'))
    if k=='civ_practice':
        practice.start(s,a,x['topic'],t,place,input_material);finish('practice known technique')
    elif k=='civ_practice_cancel':
        practice.cancel(s,a,t,event);finish('interrupt private practice')
    elif k=='civ_work':
        job=s.get('jobs',{}).get(x['job']);need(job is not None and job['place']==place and job['employer']!=a,'job not locally available')
        period=t//1440;used=job['used'] if job['period']==period else 0
        need(used<job['capacity'] and (job['topic'] is None or know_ok(s,a,[job['topic']])),'job capacity or skill required')
        employer=job['employer'];wage=job['wage'];need(s['cash'][employer]>=wage,'wage not funded')
        s['cash'][employer]-=wage;s['cash'][a]+=wage;job['used']=used+1;job['period']=period
        d['wealth']=clamp(d['wealth']-.22);d['purpose']=clamp(d['purpose']-.10);relation(employer,1)
        event(s,t,a,'paid_work',job=x['job'],employer=employer,wage=wage);finish('earn livelihood through available work')
    elif k=='civ_harvest':
        r=x['resource'];n=amount(x['amount']);need(n<=3,'harvest capacity');take(s['stocks'][place],r,n);add(inv,r,n);d['safety']=clamp(d['safety']-.02);finish('acquire resources')
    elif k=='civ_consume':
        r=x['resource'];n=amount(x['amount']);need(n<=2 and r in ('food','water'),'not consumable');take(inv,r,n);add(s['destroyed'],r,n);drive='hunger' if r=='food' else 'thirst';d[drive]=clamp(d[drive]-.50*n);finish('satisfy biological need')
    elif k=='civ_produce':
        recipe=s['recipes'].get(x['recipe']);need(recipe is not None and know_ok(s,a,recipe.get('requires',[])),'recipe unknown');input_material(recipe.get('input',{}))
        for r,n in recipe['output'].items():add(inv,r,n);add(s['created'],r,n)
        for topic in recipe.get('requires',[]):s['knowledge'][a][topic]['last_used']=t
        d['purpose']=clamp(d['purpose']-.20);d['esteem']=clamp(d['esteem']-.08);finish('produce goods')
    elif k=='civ_offer':
        r=x['resource'];n=amount(x['amount']);price=amount(x['price']);need(inv.get(r,0)>=n,'cannot offer absent inventory');s['offers'][a+':'+r]={'seller':a,'resource':r,'amount':n,'unit_price':price,'time':t};finish('seek exchange')
    elif k=='civ_buy':
        b=x['seller'];r=x['resource'];n=amount(x['amount']);o=s['offers'].get(b+':'+r);need(near(b) and o and o['amount']>=n,'no local offer');total=o['unit_price']*n;need(s['cash'][a]>=total and s['inventories'][b].get(r,0)>=n,'insufficient assets');take(s['inventories'][b],r,n);add(inv,r,n);s['cash'][a]-=total;s['cash'][b]+=total;o['amount']-=n
        if not o['amount']:del s['offers'][b+':'+r]
        s['price_history'].append({'time':t,'buyer':a,'seller':b,'resource':r,'amount':n,'unit_price':o['unit_price']});s['price_history']=s['price_history'][-160:];relation(b,1);finish('complete voluntary exchange')
    elif k=='civ_loan_offer':
        b=x['target'];n=amount(x['amount']);rep=amount(x['repayment']);need(near(b) and s['cash'][a]>=n and rep>=n,'invalid credit offer');s['loan_offers'][a+':'+b]={'lender':a,'target':b,'amount':n,'repayment':rep};finish('offer credit')
    elif k=='civ_borrow':
        b=x['lender'];key=b+':'+a;o=s['loan_offers'].get(key);need(near(b) and o and key not in s['debts'] and s['cash'][b]>=o['amount'],'no funded loan offer');s['cash'][b]-=o['amount'];s['cash'][a]+=o['amount'];s['debts'][key]={'lender':b,'borrower':a,'principal':o['amount'],'outstanding':o['repayment'],'time':t};del s['loan_offers'][key];finish('accept credit')
    elif k=='civ_repay':
        b=x['lender'];key=b+':'+a;o=s['debts'].get(key);n=amount(x['amount']);need(near(b) and o and n<=o['outstanding'] and n<=s['cash'][a],'invalid repayment');s['cash'][a]-=n;s['cash'][b]+=n;o['outstanding']-=n
        if not o['outstanding']:del s['debts'][key]
        relation(b,1);finish('honor debt')
    elif k=='civ_teach':
        b=x['target'];topic=x['topic'];src=s['knowledge'][a].get(topic);need(near(b) and src and src['understanding']>=300,'knowledge not held/recipient inaccessible');r=s['people'][b];old=s['knowledge'][b].get(topic,{'confidence':0,'understanding':0,'sources':[]})
        under=int(src['understanding']*(.72+.22*r['traits']['curiosity']));conf=int(src['confidence']*(.65+.30*r['traits']['trust']));old['understanding']=max(old['understanding'],under);old['confidence']=max(old['confidence'],conf);old['sources'].append({'kind':'teaching','actor':a,'time':t,'received_understanding':under,'received_confidence':conf});old['sources']=old['sources'][-50:];old['last_used']=t;old['last_decay']=t;src['last_used']=t;s['knowledge'][b][topic]=old
        s['knowledge_history'].append({'time':t,'from':a,'to':b,'topic':topic,'understanding':under,'confidence':conf});s['knowledge_history']=s['knowledge_history'][-160:];p['teaching'][b+':'+topic]=t;d['affiliation']=clamp(d['affiliation']-.14);r['drives']['purpose']=clamp(r['drives']['purpose']-.07);relation(b,1);finish('transmit known technique')
    elif k=='civ_experiment':
        topic=x['topic'];e=s['experiments'].get(topic);need(e is not None and know_ok(s,a,e.get('requires',[])),'unknown experimental prerequisites');input_material(e['input']);pre=[s['knowledge'][a][v]['understanding'] for v in e.get('requires',[])];quality=int((sum(pre)/len(pre) if pre else 450)*.75+p['traits']['curiosity']*250);success=quality>=e.get('threshold',500)
        for required in e.get('requires',[]):s['knowledge'][a][required]['last_used']=t
        if success:
            old=s['knowledge'][a].get(topic,{'confidence':0,'understanding':0,'sources':[]});old['understanding']=max(old['understanding'],quality);old['confidence']=max(old['confidence'],quality);old['sources'].append({'kind':'experiment','actor':a,'time':t});old['sources']=old['sources'][-50:];old['last_used']=t;old['last_decay']=t;s['knowledge'][a][topic]=old
        attempt=p.setdefault('experiments_tried',{}).setdefault(topic,{'attempts':0});attempt.update(attempts=attempt['attempts']+1,last_quality=quality,last_success=success,time=t);s['innovation_history'].append({'time':t,'actor':a,'topic':topic,'quality':quality,'success':success,'inputs':deepcopy(e['input'])});s['innovation_history']=s['innovation_history'][-160:];d['purpose']=clamp(d['purpose']-.15 if success else d['purpose']+.02);finish('test bounded hypothesis')
    elif k=='civ_socialize':
        b=x['target'];need(near(b),'not nearby');relation(b,1);d['affiliation']=clamp(d['affiliation']-.23);finish('maintain social tie')
    elif k=='civ_form':
        g=x['group'];kind=x['group_type'];need(identifier(g) and g not in s['groups'] and kind in GROUP_TYPES,'invalid group')
        s['groups'][g]={'type':kind,'place':place,'founder':a,'members':{a:'founder'},'vault':{},'votes':[],'formed':t,'status':'proposed','goal':kind,'rule':'founder_withdrawal','rule_proposal':None};s['organization_history'].append({'time':t,'group':g,'event':'proposed','actor':a});d['affiliation']=clamp(d['affiliation']-.25);finish('propose organization')
    elif k in ('civ_join','civ_leave','civ_deposit','civ_withdraw','civ_vote_close','civ_dissolve','civ_rule_propose','civ_rule_vote'):
        g=x['group'];o=s['groups'].get(g);need(o is not None and place==o['place'],'group unavailable');m=o['members']
        if k=='civ_join':
            need(a not in m,'already member');m[a]='member';o['votes']=[];o['rule_proposal']=None;d['affiliation']=clamp(d['affiliation']-.18)
            if o['status']=='proposed' and len(m)>=2:o['status']='active';s['organization_history'].append({'time':t,'group':g,'event':'formed','actor':a,'members':sorted(m)})
            else:s['organization_history'].append({'time':t,'group':g,'event':'joined','actor':a})
        else:
            need(a in m,'not a member')
            if k=='civ_leave':
                need(a!=o['founder'],'founder must dissolve by vote');del m[a];o['votes']=[];o['rule_proposal']=None;s['organization_history'].append({'time':t,'group':g,'event':'left','actor':a})
                if len(m)<2:o['status']='proposed';s['organization_history'].append({'time':t,'group':g,'event':'inactive','actor':a})
            elif k=='civ_deposit':r=x['resource'];n=amount(x['amount']);take(inv,r,n);add(o['vault'],r,n)
            elif k=='civ_withdraw':need(o['rule']=='member_withdrawal' or (o['rule']=='founder_withdrawal' and a==o['founder']),'withdrawal not authorized');r=x['resource'];n=amount(x['amount']);take(o['vault'],r,n);add(inv,r,n)
            elif k=='civ_rule_propose':
                policy=x['policy'];need(o['status']=='active' and policy in ('member_withdrawal','founder_withdrawal','treasury_lock') and policy!=o['rule'] and not o.get('rule_proposal'),'invalid policy proposal')
                o['rule_proposal']={'policy':policy,'proposer':a,'eligible':sorted(m),'votes':{a:True},'time':t}
                s['organization_history'].append({'time':t,'group':g,'event':'rule_proposed','actor':a,'policy':policy})
            elif k=='civ_rule_vote':
                proposal=o.get('rule_proposal');need(proposal is not None and a in proposal['eligible'] and a not in proposal['votes'] and type(x['accept']) is bool,'invalid rule vote')
                proposal['votes'][a]=x['accept']
                if not x['accept']:
                    s['organization_history'].append({'time':t,'group':g,'event':'rule_rejected','actor':a,'policy':proposal['policy']});o['rule_proposal']=None
                elif set(proposal['votes'])==set(proposal['eligible']) and all(proposal['votes'].values()):
                    previous=o['rule'];o['rule']=proposal['policy'];s['organization_history'].append({'time':t,'group':g,'event':'rule_changed','actor':a,'policy':o['rule'],'previous':previous});o['rule_proposal']=None
            elif k=='civ_vote_close':need(a not in o['votes'],'already voted');o['votes'].append(a)
            elif k=='civ_dissolve':
                need(a==o['founder'] and set(o['votes'])==set(m),'unanimous consent required');need(not any(o['vault'].values()),'empty group treasury first');del s['groups'][g];s['organization_history'].append({'time':t,'group':g,'event':'dissolved','actor':a})
        s['organization_history']=s['organization_history'][-160:];finish('participate in group governance')
    need(conservation(s)['ok'],'civilization conservation violation');return s
def decide(packet,trace=None):
    """L1 compares private state utilities. Deterministic and low cost, not a language model."""
    v=packet.get('civilization')
    if not v:return None
    d=v['drives'];p=v['traits'];a=v['actor'];inv=v['inventory'];stock=v['stocks'];choices=[(.01,{'kind':'wait'})]
    if not v['place']:return {'action':{'kind':'wait'},'beliefs':[]}
    if v.get('practice_session'):return {'action':{'kind':'wait'},'beliefs':[]}
    def addc(score,kind,**params):
        preferences=v.get('preferences',{})
        dimension= 'security' if kind in ('civ_harvest','civ_consume','move') else 'care' if kind in ('civ_socialize','civ_teach','civ_form','civ_join','civ_deposit') else 'curiosity' if kind=='civ_experiment' else 'wealth' if kind in ('civ_work','civ_offer','civ_buy','civ_borrow','civ_repay') else 'purpose'
        choices.append((score*(.8+.4*preferences.get(dimension,.5)),{'kind':kind,**params}))
    for r,drive in (('food','hunger'),('water','thirst')):
        if inv.get(r,0)>0:addc(d[drive]*1.25,'civ_consume',resource=r,amount=1)
        if stock.get(r,0)>0 and inv.get(r,0)<3:addc(d[drive]*.68+d['safety']*.40,'civ_harvest',resource=r,amount=min(2,stock[r]))
        for o in v['offers'].values():
            if o['seller']!=a and o['resource']==r and o['amount'] and v['cash']>=o['unit_price']:addc(d[drive]*(.95 if inv.get(r,0)==0 else .35)+min(.12,v['cash']/100)-.025*o['unit_price'],'civ_buy',seller=o['seller'],resource=r,amount=1)
    for topic,course in v.get('practice_courses',{}).items():
        if course['status']=='ready':
            goals=' '.join(str(g)[:100] for g in v.get('aspirations',[]) if isinstance(g,str))[:500]
            focus=.13 if course['label'] in goals or any(w in goals for w in ('学习','习得','修习','研究','技艺')) else 0
            addc(d['purpose']*.72+p['curiosity']*.35+focus,'civ_practice',topic=topic)
    for j,r in v.get('jobs',{}).items():
        if r['remaining']>0 and (r['topic'] is None or v['knowledge'].get(r['topic'],{}).get('understanding',0)>=400):
            addc(d['wealth']*.72+d['purpose']*.32+(0.12 if v['cash']<5 else 0)+min(.10,r['wage']*.02),'civ_work',job=j)
    for key,r in v['recipes'].items():
        if not ordinary_materials(r['input']) or not ordinary_materials(r['output']):continue
        if all(inv.get(i,0)>=n for i,n in r['input'].items()):addc(d['purpose']*.60+d['esteem']*.18,'civ_produce',recipe=key)
        else:
            for i,n in r['input'].items():
                if stock.get(i,0)>0 and inv.get(i,0)<n:addc(d['purpose']*.45+p['curiosity']*.20,'civ_harvest',resource=i,amount=min(3,n-inv.get(i,0),stock[i]))
                if inv.get(i,0)<n:
                    for o in v['offers'].values():
                        if o['seller']!=a and o['resource']==i and o['amount'] and v['cash']>=o['unit_price']:addc(d['purpose']*.5+p['curiosity']*.22-.025*o['unit_price'],'civ_buy',seller=o['seller'],resource=i,amount=1)
    for topic,r in v['experiments'].items():
        if not ordinary_materials(r['input']):continue
        if topic not in v['knowledge'] and all(inv.get(i,0)>=n for i,n in r['input'].items()):
            attempts=v.get('experiments_tried',{}).get(topic,{}).get('attempts',0)
            addc(d['purpose']*.42+p['curiosity']*.35-attempts*.24,'civ_experiment',topic=topic)
    for other in v['nearby']:
        rel=v['relations'].get(other,{});addc(d['affiliation']*.68+p['cooperation']*.12+(rel.get('affinity',.5)-.5)*.12-rel.get('interactions',0)*.012,'civ_socialize',target=other)
        for topic,know in v['knowledge'].items():
            if know['understanding']>=300 and other+':'+topic not in v['teaching'] and not any(x.get('kind')=='teaching' and x.get('actor')==other for x in know.get('sources',[])):addc(d['purpose']*.35+d['affiliation']*.45+p['cooperation']*.22,'civ_teach',target=other,topic=topic)
    for gid,g in v['groups'].items():
        if a not in g['members'] and g['place']==v['place']:addc(d['affiliation']*.78+p['cooperation']*.20+(v['relations'].get(g['founder'],{}).get('affinity',.5)-.5)*.3,'civ_join',group=gid)
    if not any(a in g['members'] for g in v['groups'].values()) and sum(r.get('interactions',0) for r in v['relations'].values())>=3:addc(d['affiliation']*.62+p['cooperation']*.18,'civ_form',group='circle-'+a,group_type='informal')
    for r,n in inv.items():
        if r==SYSTEM_MERIT:continue
        if n>=4 and not v['offers'].get(a+':'+r):
            demand=sum(1 for o in v['offers'].values() if o['resource']==r and o['amount']>0)
            addc(d['wealth']*.65+d['affiliation']*.18+min(n-3,5)*.035,'civ_offer',resource=r,amount=n-2,price=max(1,1+int(d['wealth']*3)-demand))
    for (gid,g) in v['groups'].items():
        if a in g['members'] and g['status']=='active':
            proposal=g.get('rule_proposal')
            if proposal and a in proposal['eligible'] and a not in proposal['votes']:
                accept=proposal['policy']=='treasury_lock' and d['safety']<.65 or proposal['policy']=='member_withdrawal' and d['affiliation']>.3 or proposal['policy']=='founder_withdrawal' and p['trust']>.55
                addc(d['affiliation']*.45+p['cooperation']*.35,'civ_rule_vote',group=gid,accept=bool(accept))
            elif not proposal and sum(g.get('vault',{}).values())>=3 and g['rule']=='founder_withdrawal' and p['prudence']>.65:
                addc(p['prudence']*.45+d['safety']*.2,'civ_rule_propose',group=gid,policy='treasury_lock')
        if a in g['members'] and g['status']=='active' and inv.get('food',0)>=4:addc(d['affiliation']*.48+p['cooperation']*.22,'civ_deposit',group=gid,resource='food',amount=1)
    if (stock.get('food',0)==0 and inv.get('food',0)==0) or (stock.get('water',0)==0 and inv.get('water',0)==0):
        history=[r['action'].get('destination') for r in packet.get('history',[]) if r.get('status')=='accepted' and r.get('action',{}).get('kind')=='move']
        for route in (packet.get('world') or {}).get('routes',[]):addc(max(d['hunger'],d['thirst'])*.80-.05*history.count(route['to'])-(.12 if history and route['to']==history[-1] else 0),'move',destination=route['to'])
    score,x=max(choices,key=lambda z:z[0])
    if trace is not None:trace.update({'kind':'L1 utility','chosen_score':round(score,6),'candidates':[{'score':round(z[0],6),'action':deepcopy(z[1])} for z in sorted(choices,key=lambda z:z[0],reverse=True)[:8]]})
    return {'action':x,'beliefs':[]}
