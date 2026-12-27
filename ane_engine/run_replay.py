"""Run three real WGS worlds, switching kernels at committed boundaries and reading only actor a.
Invoke from TextWorld: PYTHONPATH=.:lite_engine python -m ane_engine.run_replay
"""
import json
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from lite import LiteWorld,genesis
from . import Studio,Settings

def evaluate(steps=40):
    scores=[]
    for genre in ('urban','cultivation','future'):
        with TemporaryDirectory() as d:
            db=Path(d)/'world.db';side=Path(d)/'read.db'
            w=LiteWorld(db,offline=True);s=Studio(side)
            try:
                w.initialize(genesis.build('离线自主世界；保留事件来源。',genre=genre),confirmed=True)
                r0=len(w.kernel.records());cursor=0;count=0;times=[];size=0;cites=0
                for i in range(steps):
                    if i==steps//2:w.set_mode('multi')
                    w.step()  # No artificial primary-character input.
                    if i%5==4 or i+1==steps:
                        start=time.perf_counter();r=s.render(w.kernel,genre,'reader','a',after=cursor,settings=Settings(psychology='关闭'))
                        times.append(round((time.perf_counter()-start)*1000,1))
                        if r['status']=='ok':
                            assert r['after']==cursor and r['through']>cursor and r['provider_calls']==0
                            for section in r['sections']:
                                assert section['scope']=='actor:a'
                                for para in section['paragraphs']:
                                    assert all(ref in section['source_index'] and cursor<section['source_index'][ref]['row']<=r['through'] for ref in para['refs'])
                                    cites+=len(para['refs'])
                            size+=len(r['text']);cursor=r['through'];count+=1
                assert w.kernel.verify() is not False
                total=len(w.kernel.records());assert total>r0
                # Reopen both stores; no changes to the world's history.
                w.close();s.close()
                w=LiteWorld(db,offline=True);s=Studio(side)
                assert s.db.execute('SELECT count(*) FROM ane_passage').fetchone()[0]==count
                assert len(w.kernel.records())==total and w.kernel.verify() is not False
                scores.append({'genre':genre,'mode_switch':f'ultra({steps//2})→multi({steps-steps//2})','batches':steps,'stored_records':total,'reading_intervals_tested':len(times),'published_passages':count,'source_references_verified':cites,'total_visible_chars':size,'render_ms_median':sorted(times)[len(times)//2],'render_ms_max':max(times),'provider_calls':0,'sqlite_reopen_checked':True})
            finally:w.close();s.close()
    return scores
if __name__=='__main__':print(json.dumps(evaluate(),ensure_ascii=False,indent=2))
