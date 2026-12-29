"""Trusted host runtime; remote models receive only actor packets, no tools."""
import json, os, urllib.request
from copy import deepcopy
from .acwk import Kernel
from .world import FIELDS
from . import civilization
import re

class RejectRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):raise ValueError('model endpoint redirect rejected')
def open_model(req,timeout):
    return urllib.request.build_opener(RejectRedirect()).open(req,timeout=timeout)

def _dialogue_reply(p):
    """Independent local response to the addressed, conditional utterance.
    Never controls the player, reveals hidden profiles, promises a real
    transaction, or claims unsupported cultivation/rank/relationships.
    """
    pending=p.get('pending_speech') or {};speaker=pending.get('speaker');text=pending.get('text')
    if not isinstance(text,str) or speaker==p['actor'] or speaker not in (p.get('world') or {}).get('nearby',[]):return None
    v=p.get('civilization') or {};profile=p.get('profile') or {};c=p['cognition']
    name=profile.get('name');role=profile.get('occupation');q=re.sub(r'\s+','',text)
    compact=(p.get('social',{}).get('traits',{}).get('assertiveness',.5)>=.58)
    # Strong biological needs are real grounds for ending an encounter.
    if c.get('fatigue',0)>=.85:return '我现在实在有些累，等我歇一会再说。'
    if max(v.get('drives',{}).get('hunger',0),v.get('drives',{}).get('thirst',0))>=.88:return '我得先解决吃喝的事，暂时顾不上聊。'
    if re.search(r'你(?:叫|是谁|的名字)|怎么称呼|尊姓大名|你叫什么|你名字|请问.{0,6}(?:姓名|名字)',q):
        if isinstance(name,str) and name:return ('我叫'+name+'。') if compact or not isinstance(role,str) or not role else '我叫'+name+'，平时是'+role+'。'
    if re.search(r'你.{0,8}(?:做什么|干什么|什么身份|职业|做哪行|什么人)|身份是',q):
        if isinstance(role,str) and role:return '我就是'+role+'。'
    if re.search(r'(?:这|此)(?:里|地|处).{0,8}(?:哪里|哪儿|叫什么)|现在在哪|这里是什么地方',q):
        place=pending.get('place_label')
        if isinstance(place,str) and place:return '这里是'+place+'。'
    if re.search(r'附近.{0,8}(?:哪里|哪儿|地方|能去)|怎么走|去哪儿',q):
        routes=pending.get('routes') or []
        if routes:return '从这里能去'+ '、'.join(routes)+'。'
        return '我不知道从这里还有哪条路。'
    if re.search(r'工作|帮工|活计|干活|谋生|挣钱|赚灵石|打工|招工|缺帮手|找帮手|招帮手|缺人(?:吗|么|不)|还(?:需|要)人',q):
        own=[j for j in pending.get('own_jobs',[]) if j.get('label')]
        jobs=[j for j in own if j.get('open') and j.get('funded',True)]
        other=[j for j in v.get('jobs',{}).values() if j.get('remaining',0)>0 and j.get('label')]
        currency=pending.get('currency_name')
        def describe(j):
            label=j['label'];pay=j.get('wage')
            detail=('，一次'+str(pay)+currency) if type(pay) is int and isinstance(currency,str) and currency and currency!='通用货币' else ''
            return label+detail
        if jobs:
            job=jobs[0];slots=job.get('remaining')
            return '有，'+describe(job)+('，还有'+str(slots)+'个名额' if type(slots) is int and slots>0 else '')+'。你有空的话，我们再谈。'
        if own and not other:return '我这儿现在没有能安排的活，先别白跑。'
        if other:return '附近有'+describe(other[0])+'，你去问问那边的人吧。'
        return '眼下没看到合适的活儿，有消息再说。'
    if re.search(r'宗门|门派|师门|组织',q):
        groups=v.get('groups',{});own=[(g,x) for g,x in groups.items() if p['actor'] in x.get('members',{})]
        if re.search(r'收徒|拜师|做(?:你|我)的弟子|加入|入门',q):
            return '这不是一句话就能定下来的事，我现在不能答应。'
        if len(own)==1:
            gid,g=own[0];label=g.get('label') or {'opening_sect':'初建宗门','local_circle':'当地团体'}.get(gid)
            if label and ('多少人' in q or '几个人' in q or '人数' in q or '成员' in q or '弟子' in q):
                return '我知道'+label+'现在有'+str(len(g['members']))+'名正式成员。弟子身份我不能乱说。'
            if label and ('你' in q or '哪个' in q):return '我属于'+label+'。'
        return '宗门的事我所知不多，不能随便告诉你一个答案。'
    if re.search(r'教我|擅长|会什么|什么功法|修习|功法|技能|懂什么|修为|境界',q):
        labels={'herbal_knowledge':'药草知识','repair_knowledge':'器械维护','service_knowledge':'服务技艺'}
        known=[labels.get(k,k) for k,b in v.get('knowledge',{}).items() if b.get('understanding',0)>=400 and isinstance(k,str) and (k in labels or re.fullmatch(r'[\u3400-\u9fff]{1,30}',k))]
        if known and not re.search(r'修为|境界|什么功法',q):return '我懂一些'+known[0]+'。要学什么，你可以具体问我。'
        return '这方面我没有把握，不能乱说。'
    if re.search(r'多少钱|买|卖|交换|价格|交易|有货吗',q):
        labels={'food':'食物','water':'饮水','herbs':'药草','materials':'材料','wood':'木材','parts':'零件'}
        offers=[labels.get(o.get('resource'),o.get('resource')) for o in v.get('offers',{}).values() if o.get('seller')==p['actor'] and o.get('resource') in labels]
        if offers:return '我现在有'+offers[0]+'的报价，真要买的话再确认条件。'
        return '我这边没有已经定好的报价，先别急着交易。'
    if re.search(r'愿意|喜欢|拜我|效忠|跟我|加入|帮我|交给我|借我|送给我|给我',q):
        return '我得先弄清楚具体是什么事，现在不能答应你。' if not compact else '这件事我暂时不答应。'
    if re.search(r'谢谢|多谢|辛苦了',q):return '不客气。'
    if re.fullmatch(r'(?:你好|您好|早上好|晚上好|你好啊)[。！!？?]*',q):return '你好。'
    # A narrow rules-only response must admit lack of domain knowledge;
    # it is a genuine autonomous response, not an authored summary.
    return '这件事我还不清楚，你能说得具体一点吗？' if '?' in q or '？' in q or re.search(r'请问|为什么|如何|什么|怎么|有吗|吗$',q) else '我听到了。现在还不能就这件事作决定。'

class RuleAgent:
    def __init__(self):self.basis={}
    def __call__(self,p):
        c=p['cognition']; a=p['actor']; w=p['world'] or {}
        if w.get('busy') or p.get('civilization',{}).get('practice_session'): x={'kind':'wait'}
        elif c['sleeping']: x={'kind':'wake'} if c['fatigue']<=.16 else {'kind':'wait'}
        elif p.get('pending_speech') and (answer:=_dialogue_reply(p)) is not None:
            x={'kind':'say','targets':[p['pending_speech']['speaker']],'text':answer}
        elif p.get('disciple_inbox'):
            # Explicitly refuse by conservative offline policy; no invented consent.
            x={'kind':'domain_disciple_response','offer':p['disciple_inbox'][0]['id'],'accept':False}
        elif p.get('gift_inbox'):
            # Conservative autonomous refusal under local rules. No implicit loyalty.
            x={'kind':'domain_gift_response','offer':p['gift_inbox'][0]['id'],'accept':False}
        elif 'civilization' in p:
            if c['fatigue']>=.7:x={'kind':'rest'}
            else:return civilization.decide(p,self.basis)
        elif c['hunger']>=.65: x={'kind':'eat','resource':'food:'+a}
        elif c['fatigue']>=.7: x={'kind':'rest'}
        else: x={'kind':'wait'}
        self.basis={'kind':'L1 physiological state','condition':{'sleeping':c['sleeping'],'hunger':c['hunger'],'fatigue':c['fatigue']}}
        return {'action':x,'beliefs':[]}

class ChatAgent:
    def __init__(self, config, api_key=None, strict_credentials=False): self.config=config; self.last_usage=None; self.api_key=api_key;self.strict_credentials=strict_credentials
    def __call__(self,p):
        c=self.config
        fields={**FIELDS,'wait':{'kind'},'say':{'kind','targets','text'},'eat':{'kind','resource'},'rest':{'kind'},'wake':{'kind'}}
        if 'civilization' in p:fields={k:v for k,v in fields.items() if k in ('wait','say','rest','wake','move')};fields.update(civilization.FIELDS)
        system='You are the actor, not the narrator. Use only your packet. Testimony may be false. Return JSON with action and beliefs only. Beliefs are {claim,confidence,evidence:[observation IDs]}. Choose one action with exact fields: '+json.dumps({k:sorted(v) for k,v in fields.items()})
        body={'model':c['model'],'messages':[{'role':'system','content':system},{'role':'user','content':json.dumps(p,ensure_ascii=False)}]}
        if c['base_url']=='https://api.deepseek.com' and c['model']=='deepseek-flash':
            body.update(response_format={'type':'json_object'},thinking={'type':'disabled'},max_tokens=1024,stream=False)
            body['messages'][0]['content']+=' Return valid JSON, for example {"action":{"kind":"wait"},"beliefs":[]}.'
        headers={'Content-Type':'application/json'}
        key=self.api_key
        if key is None and c.get('key_env') and not self.strict_credentials:key=os.environ[c['key_env']]
        if (c.get('key_env') or c['base_url']=='https://api.deepseek.com') and not key:raise ValueError('provider credential missing')
        if key:headers['Authorization']='Bearer '+key
        req=urllib.request.Request(c['base_url'].rstrip('/')+'/chat/completions',data=json.dumps(body).encode(),headers=headers)
        with open_model(req,c.get('timeout',30)) as r: result=json.load(r)
        raw=result.get('usage')
        if isinstance(raw,dict):
            u={k:v for k,v in raw.items() if k in ('prompt_tokens','completion_tokens','total_tokens') and type(v) is int and v>=0}
            self.last_usage=u or None
        choice=result['choices'][0];content=choice['message']['content']
        if choice.get('finish_reason')=='length' or not isinstance(content,str) or not content.strip():raise ValueError('truncated or empty model response')
        return json.loads(content)

class Runtime:
    def __init__(self,kernel,config=None,api_keys=None,model_times=None):
        self.kernel=kernel;self.config=config or {};self.errors=[];self.usage={};self.basis={};self.api_keys=api_keys;self.model_times={} if model_times is None else model_times
    def route(self,p):
        route=self.config.get('actors',{}).get(p['actor'],self.config.get('default','rule'))
        if route!='rule' and 'civilization' in p and self.model_times is not None:
            last=self.model_times.get(p['actor'])
            if last is not None and p['time']-last<720:
                fresh=bool(p.get('memory_delta',{}).get('episodes'))
                if not fresh or p['time']-last<120:return 'rule'
        return route
    def decide(self,p):
        route=self.route(p)
        try:
            if route=='rule':
                agent=RuleAgent();result=agent(deepcopy(p));self.basis[p['actor']]=agent.basis;return result
            if 'civilization' in p:self.model_times[p['actor']]=p['time']
            agent=ChatAgent(self.config['providers'][route],api_key=(self.api_keys or {}).get(route),strict_credentials=self.api_keys is not None)
            try: result=agent(deepcopy(p))
            finally:
                if agent.last_usage is not None:self.usage[p['actor']]=agent.last_usage
            if not isinstance(result,dict) or set(result)!={'action','beliefs'}:raise ValueError('invalid response')
            if 'civilization' in p:
                fields={**civilization.FIELDS,'move':FIELDS['move'],'wait':{'kind'},'say':{'kind','targets','text'},'rest':{'kind'},'wake':{'kind'}}
                action=result.get('action');kind=action.get('kind') if isinstance(action,dict) else None
                if not isinstance(kind,str) or kind not in fields or set(action)!=fields[kind] or not isinstance(result.get('beliefs'),list):raise ValueError('invalid M8 model reply')
                if kind=='say' and (not isinstance(action.get('text'),str) or not isinstance(action.get('targets'),list) or any(not isinstance(x,str) or x==p['actor'] or x not in (p.get('world') or {}).get('nearby',[]) for x in action['targets'])):raise ValueError('illegal M8 recipient')
                known={v['id'] for v in p['observations']}|{v['id'] for v in p.get('recall',[])}
                for b in result['beliefs']:
                    if not isinstance(b,dict) or set(b)!={'claim','confidence','evidence'} or not isinstance(b['claim'],str) or not isinstance(b['confidence'],(int,float)) or not 0<=b['confidence']<=1 or not isinstance(b['evidence'],list) or not b['evidence'] or any(not isinstance(i,str) or i not in known for i in b['evidence']):raise ValueError('invalid M8 evidence')
            return result
        except Exception as e:
            self.errors.append({'actor':p['actor'],'error':type(e).__name__})
            if 'civilization' in p:
                agent=RuleAgent();result=agent(deepcopy(p));self.basis[p['actor']]=agent.basis;return result
            return {'action':{'kind':'wait'},'beliefs':[]}
    def run(self,steps=1,workers=4):
        if not 1<=steps<=10000: raise ValueError('steps out of range')
        return [self.kernel.step(self.decide,workers=workers,autonomous=True) for _ in range(steps)]
    def reader(self,actor):
        s=self.kernel.state(); p=self.kernel.packet(s,actor)
        return {k:p[k] for k in ('actor','time','world','observations','history','civilization') if k in p}
