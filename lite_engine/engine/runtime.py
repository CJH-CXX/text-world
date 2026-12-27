"""Trusted host runtime; remote models receive only actor packets, no tools."""
import json, os, urllib.request
from copy import deepcopy
from .acwk import Kernel
from .world import FIELDS
from . import civilization

class RejectRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):raise ValueError('model endpoint redirect rejected')
def open_model(req,timeout):
    return urllib.request.build_opener(RejectRedirect()).open(req,timeout=timeout)

class RuleAgent:
    def __init__(self):self.basis={}
    def __call__(self,p):
        c=p['cognition']; a=p['actor']; w=p['world'] or {}
        if w.get('busy') or p.get('civilization',{}).get('practice_session'): x={'kind':'wait'}
        elif c['sleeping']: x={'kind':'wake'} if c['fatigue']<=.16 else {'kind':'wait'}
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
