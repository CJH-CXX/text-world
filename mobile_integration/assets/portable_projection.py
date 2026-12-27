"""Separate original-story domain assets from generic simulation baselines.
No numeric conversion, world writes, or expansion of player visibility.
"""
from copy import deepcopy
from performance import record
from ane_engine.portable_history import is_portable_root

def imported(w):
 return is_portable_root(record(w.kernel,1))

def panel_scope(panel,portable):
 if not portable:return panel
 out=deepcopy(panel);groups=[]
 for group in out.get('panels',[]):
  ident=group.get('id')
  if ident=='status':
   group['rows']=[r for r in group.get('rows',[]) if not str(r.get('label','')).startswith('资产') and r.get('label')!='身体状态']
  elif ident=='needs':
   # Private M9 scheduling baseline is not evidence of imported bodily state.
   continue
  elif ident in ('inventory','jobs','learning','organizations'):
   if not group.get('rows'):continue
   group['title']='当前模拟记录 · '+group.get('title','')
  groups.append(group)
 out['panels']=groups;out['portable_domain_separate']=True
 return out

def card_scope(catalogue,portable):
 if not portable:return catalogue
 out=deepcopy(catalogue)
 for card in out.get('cards',[]):
  if card.get('kind')=='character' and card.get('status')=='self':
   card['rows']=[r for r in card.get('rows',[]) if r.get('key')!='cash']
 from card_protocol import validate_catalogue
 return validate_catalogue(out)
