"""Read-only source replay. Run with PYTHONPATH=.:lite_engine python -m ane_engine --help from TextWorld."""
import argparse,json,sqlite3
from pathlib import Path
from .studio import Studio
def main():
    ap=argparse.ArgumentParser(description='TextWorld ANE · 只读世界，独立存储叙事')
    ap.add_argument('--benchmark',action='store_true');ap.add_argument('--world');ap.add_argument('--viewer')
    ap.add_argument('--profile',default='reader');ap.add_argument('--sidecar',default='textworld_ane.sqlite');ap.add_argument('--after',type=int,default=0)
    args=ap.parse_args()
    if args.benchmark:
        from .benchmark import fixed_benchmark
        result=fixed_benchmark();print(json.dumps(result,ensure_ascii=False,indent=2));return 0 if all(result.values()) else 1
    if not args.world or not args.viewer:ap.error('需要 --world 和 --viewer，或使用 --benchmark')
    if Path(args.world).resolve()==Path(args.sidecar).resolve():ap.error('叙事库与世界库必须分开')
    from engine.acwk import Kernel
    k=Kernel.__new__(Kernel);k.db=sqlite3.connect(Path(args.world).resolve().as_uri()+'?mode=ro',uri=True)
    try:
        k.verify();s=Studio(args.sidecar)
        try:print(json.dumps(s.render(k,str(Path(args.world).resolve()),args.profile,args.viewer,after=args.after),ensure_ascii=False,indent=2))
        finally:s.close()
    finally:k.db.close()
    return 0
if __name__=='__main__':raise SystemExit(main())
