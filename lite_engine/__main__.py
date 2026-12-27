"""Local demo CLI; no outbound requests unless expressly supplied --online and a key."""
import argparse,json,os
from lite import LiteWorld,DeepSeek,genesis
p=argparse.ArgumentParser(description='TextWorld M9 lightweight world engine')
p.add_argument('--db',required=True);p.add_argument('--mode',choices=['ultra','multi'])
p.add_argument('--online',action='store_true');p.add_argument('--init',choices=['urban','cultivation','future']);p.add_argument('--confirm-template',action='store_true')
p.add_argument('--steps',type=int,default=1);p.add_argument('--actor');p.add_argument('--import-save')
args=p.parse_args()
if not 0<=args.steps<=1000:p.error('steps must be 0..1000')
w=LiteWorld(args.db,DeepSeek(os.environ.get('DEEPSEEK_API_KEY')) if args.online else None,offline=not args.online,mode=args.mode)
try:
    if args.import_save:w.import_save(args.import_save)
    if args.init:w.initialize(genesis.build('离线候选世界',genre=args.init),confirmed=args.confirm_template)
    for _ in range(args.steps):
        info=w.step()
        # Actor view exposes only own legal context. Omit global route/decisions.
        print(json.dumps(info if not args.actor else {'time':info['time'],'mode':info['mode'],'offline':info['offline'],'own_results':[r for r in info['results'] if r['actor']==args.actor]},ensure_ascii=False))
    print(w.story(args.actor).get('text',''))
finally:w.close()
