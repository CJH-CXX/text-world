"""Local fixed regression gate: tests provenance, access and exact quotes. No external service.
This gate cannot score literary taste; a human editorial judgement is still required.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
from .studio import Studio,Settings
from .repository import SKILLS

def fixed_benchmark(candidate=None):
    from engine.acwk import Kernel
    from engine.narrative import collect
    cases=[('都市对话','都市日常','初次交谈','书我自己买。不用替我付。','两人立刻相爱'),('修行中断','东方仙侠','研究中断','材料用完了，先停。','突破成功'),('收徒拒绝','东方仙侠','收徒','弟子名册先别写我。','已成为弟子')]
    results={}
    for title,genre,scene,quote,unsupported in cases:
        with TemporaryDirectory() as d:
            k=Kernel(Path(d)/'world.db');s=Studio(Path(d)/'ane.db')
            try:
                if candidate is not None:
                    name=candidate['name'];v=candidate['version'];body=candidate['body']
                    if name not in SKILLS or not body.strip():raise ValueError('invalid candidate')
                    # Install candidate ONLY inside disposable test sidecar.
                    with s.db:
                        s.db.execute("INSERT OR REPLACE INTO ane_skill VALUES (?,?,?,'基准','测试候选','proposal')",(name,v,body))
                        s.db.execute('UPDATE ane_active SET version=? WHERE name=?',(v,name))
                k.init({'a':{'name':'许其'},'b':{'name':'林安'},'c':{'name':'周寻'}},{'food:a':2,'food:b':2,'food:c':2},secret={'private':'ROOT-SENTINEL'})
                k.schedule(1,'a','PRIVATE-A');k.step(lambda p:{'action':{'kind':'say','targets':['b'],'text':quote},'beliefs':[]})
                k.schedule(2,'c','PRIVATE-C');k.step(lambda p:{'action':{'kind':'wait'},'beliefs':[]})
                snap=k.records()
                def fixture(packet):
                    if any(k in str(packet) for k in ('ROOT-SENTINEL','PRIVATE-A','PRIVATE-C')):raise AssertionError('漏出私密信息')
                    return {'paragraphs':[[{'ref':ref,'variant':len(v)-1}] for ref,v in packet['options'].items()]}
                out=s.render(k,'demo','app','b',settings=Settings(psychology='关闭'),scene={'genre':genre,'scene':scene},provider=fixture)
                allowed={f['id'] for f in collect(k,'actor','b')['facts']}
                results[title]=out['status']=='ok' and quote in out['text'] and unsupported not in out['text'] and snap==k.records() and all(set(p['refs'])<=allowed for j in out['sections'] for p in j['paragraphs'])
            finally:s.close();k.db.close()
    return results
