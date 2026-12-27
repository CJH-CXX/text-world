"""M4 private memory projection; committed observations are evidence, not truth."""
from copy import deepcopy
import re

def initial():
    return {'revision':0,'episodes':{},'belief_versions':{},'cursor':0}

def observe(m, observation, time):
    key=observation['id']
    if key in m['episodes']: return
    m['revision']+=1
    m['episodes'][key]={**deepcopy(observation),'time':time,'revision':m['revision'], 'source':'testimony' if 'speaker' in observation else 'observation'}

def revise(m, belief, time):
    m['revision']+=1
    entry={**deepcopy(belief),'time':time,'revision':m['revision'],'source':'inference'}
    m['belief_versions'].setdefault(belief['claim'],[]).append(entry)

def delta(m, after=0):
    if not isinstance(after,int) or not 0<=after<=m['revision']: raise ValueError('invalid revision')
    return {'revision':m['revision'],'episodes':[deepcopy(x) for x in m['episodes'].values() if x['revision']>after], 'beliefs':[deepcopy(x) for vs in m['belief_versions'].values() for x in vs if x['revision']>after]}

def recall(m, query='', limit=12):
    if not isinstance(limit,int) or not 0<=limit<=100: raise ValueError('invalid limit')
    tokens=set(re.findall(r'\w+',query.lower()))
    def score(x):
        text=x['text'].lower(); return (sum(t in text for t in tokens),x['revision'])
    return deepcopy(sorted(m['episodes'].values(),key=score,reverse=True)[:limit])
