"""Actual accelerated mobile world path with SQLite and local model fixtures."""
import io,json,unittest,sys,tempfile
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from lite import DeepSeek,genesis
from performance import FastWorld,VerifiedWorldPool
from engine import civilization
class FastEvidence(unittest.TestCase):
 def test_fastworld_player_commit_private_evidence_and_fallback(self):
  with tempfile.TemporaryDirectory() as d:
   path=Path(d)/'world.sqlite';w=FastWorld(path,model_client=DeepSeek('TEST_NOT_REAL_KEY'))
   try:
    w.initialize(genesis.build('修仙宗门',genre='cultivation'),True)
    w.kernel.schedule(0,'b','B-PRIVATE');w.kernel.schedule(0,'c','C-PRIVATE')
    rev=w.kernel.revision();calls=[]
    def transport(req,timeout):
     pk=json.loads(json.loads(req.data)['messages'][1]['content']);calls.append(pk)
     p=pk['b']['private_view'];q=pk['c']['private_view'];alias,eid=next(iter(p['evidence_aliases'].items()));foreign=next(iter(q['evidence_aliases'].values()))
     content={'actors':{'b':{'action':{'kind':'wait'},'beliefs':[{'claim':'valid-local','confidence':.7,'evidence':[alias]},{'claim':'cross-private','confidence':.7,'evidence':[foreign]}]},
                        'c':{'action':{'kind':'say','targets':['bad'],'text':'no'},'beliefs':[]}}}
     return io.BytesIO(json.dumps({'choices':[{'finish_reason':'stop','message':{'content':json.dumps(content)}}],
            'usage':{'prompt_tokens':100,'prompt_cache_hit_tokens':60,'prompt_cache_miss_tokens':40,'completion_tokens':10}}).encode())
    with patch('lite.open_model',transport):
     result=w.player_turn('a',{'kind':'civ_harvest','resource':'water','amount':1},rev)
    self.assertEqual(result['revision'],rev+1);self.assertEqual(result['own_results'][0]['status'],'accepted')
    self.assertEqual(result['decision_issues'],dict(discarded_beliefs=1,normalized_aliases=1,fallback_actions=1,invalid_belief_envelopes=0))
    self.assertNotIn('B-PRIVATE',str(result));self.assertNotIn('cross-private',str(result));self.assertEqual(len(calls),1)
    self.assertTrue(civilization.conservation(w.kernel.verify()['civilization'])['ok'])
   finally:w.close()
   w=FastWorld(path,offline=True)
   try:
    self.assertIn('valid-local',w.kernel.verify()['beliefs']['b']);self.assertNotIn('cross-private',w.kernel.verify()['beliefs']['b'])
   finally:w.close()
if __name__=='__main__':unittest.main()
