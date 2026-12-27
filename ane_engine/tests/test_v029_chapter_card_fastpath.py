"""Compare the preflight optimization to the original exact snapshot query."""
import unittest
from unittest.mock import patch
import test_v028_style_episode as previous
from ane_engine.chapter_cards import chapter_card_refs,_may_change

class CardFastPathTests(unittest.TestCase):
 def test_ordinary_real_turns_skip_historical_state_calls(self):
  t=previous.V028Test();t.setUp();self.addCleanup(t.doCleanups)
  w=t.make('sect','card-fast')
  for action in ({'kind':'wait'},{'kind':'civ_harvest','resource':'water','amount':1},{'kind':'say','targets':['b'],'text':'我晚一些回来。'}):
   before,through=t.settle(w,[('a',action)]);cat=t.catalogue(w);k=w.kernel
   # Catalogue generation can read state; chapter selector can avoid two
   # additional full historical reconstructions.
   self.assertEqual(_may_change(k,'a',before,through),(False,False))
   with patch.object(k,'state',wraps=k.state) as states:
    fast=chapter_card_refs(cat,k,'a',before,through)
    self.assertEqual(states.call_count,0)
   with patch('ane_engine.chapter_cards._may_change',return_value=(True,True)):
    old=chapter_card_refs(cat,k,'a',before,through)
   self.assertEqual(fast,old)
 def test_true_group_and_experiment_changes_keep_original_cards(self):
  t=previous.V028Test();t.setUp();self.addCleanup(t.doCleanups)
  for mode,actor,action in [('sect','b',{'kind':'civ_join','group':'opening_sect'}),('cultivation','a',{'kind':'civ_experiment','topic':'dry_herb_test'})]:
   w=t.make(mode,'card-change');k=w.kernel
   before,through=t.settle(w,[(actor,action)]);cat=t.catalogue(w)
   flags=_may_change(k,'a',before,through);self.assertEqual(flags,(True,False) if mode=='sect' else (False,True))
   fast=chapter_card_refs(cat,k,'a',before,through)
   with patch('ane_engine.chapter_cards._may_change',return_value=(True,True)):
    old=chapter_card_refs(cat,k,'a',before,through)
   self.assertEqual(fast,old);self.assertTrue(fast)
 def test_unknown_special_record_never_guesses(self):
  class K:
   def records_range(self,a,b):return [{'kind':'future_new_event'}]
  self.assertEqual(_may_change(K(),'a',1,2),(True,True))

if __name__=='__main__':unittest.main()
