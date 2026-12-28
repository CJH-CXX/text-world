"""Real synthetic external source for V033 Android proposal QA, no private data."""
import json,sys
from pathlib import Path
base=Path(sys.argv[1]).resolve();out=Path(sys.argv[2]);out.mkdir(parents=True,exist_ok=True)
sys.path[:0]=[str(base/'mobile_integration/assets'),str(base),str(base/'lite_engine'),str(base/'mobile_integration/tests')]
from test_v033_advisor_rule import synthetic,EXCHANGE,COMPLEX
(out/'qa-v033-author-rule.json').write_text(json.dumps(synthetic(),ensure_ascii=False),'utf-8')
(out/'qa-v033-author-text.json').write_text(json.dumps({'valid':'\u3000\n'+EXCHANGE+'\u00a0','complex':COMPLEX,
'incomplete':'设置商城规则「手册」；每次消耗2贡献点','gift':'设置赠礼上限；待回应上限4份；单次上限10件'},ensure_ascii=False),'utf-8')
print('Synthetic V033 author-rule device assets generated.')
