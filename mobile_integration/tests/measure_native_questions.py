"""Compare two real mobile wire shapes with identical synthetic input and dialogue.
Usage: python -B mobile_integration/tests/measure_native_questions.py PATH_TO_CHECKOUT
Only use a trusted project checkout. The test creates a fresh world in a temporary directory.
"""
import sys,json,tempfile
from pathlib import Path
from unittest.mock import patch
from io import BytesIO
root=Path(sys.argv[1]).resolve()
sys.path[:0]=[str(root/'mobile_integration/assets'),str(root/'lite_engine'),str(root)]
import mobile
with tempfile.TemporaryDirectory() as d:
 def call(op,**kw):
  x=json.loads(mobile.dispatch(json.dumps({'op':op,'root':d,**kw},ensure_ascii=False)))
  if not x['ok']:raise RuntimeError(x.get('message'))
  return x['data']
 question='雨停了，药田今天还缺帮手吗？'
 answer='缺。你看，东边那垄还泡着呢。'
 story='「'+question+'」\n\n许清把斗笠往后一推，指了指田埂。「'+answer+'」'
 metrics=[]
 def wire(req,timeout):
  data=json.loads(req.data)
  system,user=[m['content'] for m in data['messages']]
  v=json.loads(user)
  modern='书名' in v
  if modern:
   out={'prose':story,'voices':{'b':2}}
   if '玩家动作' in v:out['selection']={'id':next(r[0] for r in v['玩家动作'] if r[1]=='说话'),'args':{'targets':['b'],'line':1}}
  else:
   out={'prose':story,'actors':{i:{'action':{'kind':'wait'}} for i in v['actors']},'new_facts':[],'assertions':[]}
   out['actors']['b']={'action':{'kind':'say','targets':['a'],'text':answer}}
   if 'candidates' in v:
    out['actors']={k:val for k,val in out['actors'].items() if k in v['base_due_npcs'] or k=='b'}
    out.update(status='proposal',selection={'id':next(c['id'] for c in v['candidates'] if c['action']['kind']=='say'),'args':{'targets':['b'],'text':question}})
  metrics.append(dict(system=len(system),content=len(user),total=len(system+user),utf8=len((system+user).encode()),fields=sorted(v),answer=story))
  if modern and '--show' in sys.argv: print(json.dumps(v,ensure_ascii=False,indent=1))
  return BytesIO(json.dumps({'choices':[{'finish_reason':'stop','message':{'content':json.dumps(out,ensure_ascii=False)}}],'usage':{}}).encode())
 with patch('socket.socket.connect',side_effect=AssertionError('network disabled')), patch('lite.open_model',side_effect=wire):
  for action in [{'say':question,'target':'b'},{'intent':'请问许清，'+question}]:
   p=call('preview',source='药田看守，雨后问路',config={'family':'东方仙侠','subgenre':'凡人修仙','seed':11,'character':{'name':'陆原'}})
   wid=call('create',token=p['token'],mode='ultra')['id']
   read=call('read',id=wid)
   call('narrative_mode',id=wid,mode='native',revision=read['revision'])
   r=call('act',id=wid,revision=read['revision'],online=True,key='OFFLINE_FIXTURE',model='deepseek-flash',**action)
   assert r['text']==story and r['revision']==read['revision']+1,r.get('native_intent')
 mobile.WORLD_POOL.close()
 assert len(metrics)==2
 print(json.dumps(metrics,ensure_ascii=False))
