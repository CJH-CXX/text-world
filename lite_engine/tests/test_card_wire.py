"""Real M9 card snapshot and local synthetic response; no provider requests."""
import json,unittest,copy
from test_card_protocol import fixture_world,actual_catalogue
from card_wire import attach_card_request,accept_card_response,safe_display_cards
class WireTests(unittest.TestCase):
    def setUp(self):
        self.w=fixture_world();self.base=actual_catalogue(self.w)
        self.c=self.base['cards'][0]
        self.valid={'ref':self.c['ref'],'basis':[self.c['rows'][0]['key']],
                    'explanation':'按照现有记录理解人物，仍保留自主选择。'}
        self.envelope={'paragraphs':[{'refs':['E1'],'text':'正文'}],'cards':[self.valid]}
    def tearDown(self):self.w.close()
    def test_joint_payload_and_legitimate_reply(self):
        old={'facts':[{'id':'E1'}]}
        req=attach_card_request(old,self.base)
        self.assertNotIn('card_context',old)
        self.assertLessEqual(len(req['card_context']['cards']),12)
        self.assertNotIn('B_PRIVATE_HIDDEN_THOUGHT',str(req))
        self.assertNotIn('C_SECRET_FAR_PERSON',str(req))
        records=self.w.kernel.records()
        enriched=accept_card_response({'content':json.dumps(self.envelope),'finish_reason':'stop'},self.base)
        self.assertNotEqual(enriched,self.base)
        self.assertEqual(safe_display_cards(self.base,enriched),enriched)
        self.assertEqual(enriched['cards'][0]['model_text_status'],'unverified_explanation')
        self.assertEqual(self.w.kernel.records(),records)
    def test_partial_invalid_and_overflow_are_base(self):
        raw=json.dumps(self.envelope)
        for malformed in ({'content':raw,'finish_reason':'length'}, {'content':raw,'finish_reason':'cancelled'},
                          {'content':raw[:-1],'finish_reason':'stop'}, {'content':raw},raw+'trash',
                          '{"paragraphs":[],"cards":[],"cards":[]}', {**self.envelope,'private':'hidden'},
                          {'paragraphs':[],'cards':[dict(self.valid,rarity_tier='legendary')]},
                          {'paragraphs':[],'cards':[self.valid]*4}):
            self.assertEqual(accept_card_response(malformed,self.base),self.base)
        hidden=copy.deepcopy(self.envelope);hidden['cards'][0]['ref']='character:'+'1'*24
        self.assertEqual(accept_card_response(hidden,self.base),self.base)
    def test_cache_stale_or_tampered_is_base(self):
        enriched=accept_card_response(self.envelope,self.base)
        self.w.step('a',{'kind':'wait'})
        current=actual_catalogue(self.w)
        self.assertGreater(current['revision'],self.base['revision'])
        self.assertEqual(safe_display_cards(current,enriched),current)
        invalid=copy.deepcopy(enriched);invalid['cards'][0]['title']='换成假的人'
        self.assertEqual(safe_display_cards(self.base,invalid),self.base)
        self.assertEqual(safe_display_cards(self.base,{}),self.base)
        self.assertEqual(safe_display_cards(self.base,None),self.base)
if __name__=='__main__':unittest.main()
