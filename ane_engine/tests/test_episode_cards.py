"""V027 same-call card enrichment: actual M9 projections, synthetic responses.
Cards are never direct SSE output, never alter state, and never cost extra calls.
"""
import copy,json,sys,tempfile,threading,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'lite_engine'),str(ROOT)]
from lite import LiteWorld,genesis,StreamFailure
from card_protocol import build_card_catalogue,validate_catalogue
from genesis_system import propose,initialize,panels,system_cards,system_command
from ane_engine import Studio,Settings
from ane_engine.longform import GEN,render_episode
from ane_engine.repository import js

class EpisodeCardTest(unittest.TestCase):
 def setUp(self):
  t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);p=Path(t.name)
  self.w=LiteWorld(p/'world.db',offline=True);self.addCleanup(self.w.close)
  initialize(self.w,propose('宗门卡片合成测试',{'family':'东方仙侠','subgenre':'宗门收徒','system':True,'character':{'name':'沈舟','identity':'宗主'},'seed':11}),confirmed=True);self.k=self.w.kernel
  system_command(self.w,'a','synthetic-card-claim',len(self.k.records()),'claim','starter')
  self.k.schedule(0,'b','NPC_PRIVATE_CARD_ONLY')
  self.k.step(lambda p:{'action':{'kind':'say','targets':['a'],'text':'这件事还没有答应。'} if p['actor']=='b' else {'kind':'wait'},'beliefs':[]},force_actor='b')
  self.k.step(lambda p:{'action':{'kind':'civ_harvest','resource':'water','amount':1} if p['actor']=='a' else {'kind':'wait'},'beliefs':[]},force_actor='a')
  self.s=Studio(p/'reader.db');self.addCleanup(self.s.close)
  root=self.k.records()[0];view=self.w.view('a');rev=len(self.k.records())
  self.cat=build_card_catalogue(view,rev,people={a:v.get('name',a) for a,v in root['actors'].items()},places={p:x.get('label',p) for p,x in root['world']['places'].items()},panel=panels(self.w,'a'),system_cards=system_cards(self.w,'a'))
  self.settings=Settings(perspective='第二人称',psychology='关闭')
  self.calls=[]
 def paragraph(self,p):
  self.assertNotIn('NPC_PRIVATE_CARD_ONLY',str(p))
  say=next(f for f in p['facts'] if f['kind']=='say');water=next(f for f in p['facts'] if f['kind']=='civ_harvest')
  return [{'refs':[say['id']],'text':'对方说道：{{Q:'+say['id']+'}}。'}, {'refs':[water['id']],'text':'你取得了一份水。'}]
 def good_card(self,p):
  c=next(x for x in p['card_context']['cards'] if x['kind']=='reward' and x['status']=='committed')
  return {'ref':c['ref'],'basis':['event'],'explanation':'以实际结算回执中的记录为准。'}
 def run_ep(self,provider,**kwargs):
  prior=self.k.records();extra={'provider':provider,'settings':self.settings,'card_catalogue':self.cat}|kwargs
  r=render_episode(self.s,self.k,'world','reader','a',**extra)
  self.assertEqual(prior,self.k.records());self.assertFalse(r['canonical'])
  return r
 def test_stream_valid_same_call_no_card_text_in_events(self):
  owner=self;ev=[]
  class P:
   def presentation_stream(self,i,p,l,on_delta=None,cancel=None):
    owner.calls.append(p)
    owner.assertIn('card_output_contract',p);owner.assertIn('cards 数组',i)
    raw={'paragraphs':owner.paragraph(p),'cards':[owner.good_card(p)]}
    text=json.dumps(raw,ensure_ascii=False)
    for k in range(0,len(text),4):on_delta(text[k:k+4])
    return {'content':text,'finish_reason':'stop'},{'total_tokens':33}
  r=self.run_ep(P(),on_stream=ev.append)
  self.assertEqual(len(self.calls),1);self.assertEqual(r['provider_calls'],1);self.assertEqual(r['provider_usage']['total_tokens'],33)
  self.assertIn(r['literary_status'],('editorial','verified'));self.assertEqual(r['cards_status'],'enriched',r)
  unverified=next(c for c in r['display_cards']['cards'] if c['model_text_status']=='unverified_explanation')
  self.assertEqual(unverified['model_text']['explanation'],'以实际结算回执中的记录为准。')
  self.assertEqual(validate_catalogue(r['display_cards'],self.cat),r['display_cards'])
  self.assertEqual(self.cat['cards'][0]['model_text'],{});self.assertEqual(len(r['chapter_card_refs']),1);self.assertEqual(r['chapter_card_refs'],[unverified['ref']]);self.assertLess(len(self.calls[0]['card_context']['cards']),len(self.cat['cards']))
  self.assertNotIn('以实际结算回执',str(ev));self.assertNotIn('display_cards',str(ev));self.assertIn('「这件事还没有答应。」',r['text'])
  self.assertEqual(r['streamed_paragraph_count'],2)
 def test_malformed_or_illegal_card_does_not_discard_good_prose(self):
  for bad in ('wrong_ref','extra_state','quantity','unknown_basis','wrong_envelope'):
   with self.subTest(bad=bad):
    def p(i,p,l):
     rows=self.paragraph(p);c=self.good_card(p)
     if bad=='wrong_ref':c['ref']='item:000000000000000000000000'
     if bad=='extra_state':c['rarity_tier']='legendary'
     if bad=='quantity':c['explanation']='获得1000枚灵石。'
     if bad=='unknown_basis':c['basis']=['missing']
     raw={'paragraphs':rows,'cards':[c]}
     if bad=='wrong_envelope':raw['private_debug']='not a card field'
     return raw,{'total_tokens':9}
    r=self.run_ep(p)
    self.assertEqual(r['cards_status'],'no_valid_model_card',r)
    self.assertIn(r['literary_status'],('editorial','verified'));self.assertEqual(r['display_cards'],self.cat)
    self.assertEqual(r['provider_calls'],1);self.assertNotIn('获得1000枚灵石。',str(r));self.assertNotIn('private_debug',str(r))
 def test_truncated_and_cancelled_card_tail_never_applied(self):
  owner=self
  for reason in ('length','cancel'):
   with self.subTest(reason=reason):
    flag=threading.Event();events=[]
    class P:
     def presentation_stream(self,i,p,l,on_delta=None,cancel=None):
      raw=json.dumps({'paragraphs':owner.paragraph(p),'cards':[owner.good_card(p)]},ensure_ascii=False)
      # All narrative objects closed, card JSON tail not complete.
      raw=raw[:raw.index('"cards"')+8]
      on_delta(raw)
      if reason=='cancel':
       flag.set();raise StreamFailure({'total_tokens':12},'provider_cancelled',raw)
      return {'content':raw,'finish_reason':'length'},{'total_tokens':12}
    r=self.run_ep(P(),on_stream=events.append,cancel=flag)
    self.assertEqual(r['literary_status'],'partial');self.assertEqual(r['cards_status'],'partial_no_enrichment')
    self.assertEqual(r['display_cards'],self.cat);self.assertEqual(r['provider_calls'],1)
    self.assertNotIn('card_context',str(events));self.assertNotIn('display_cards',str(events))
 def test_stale_or_other_actor_card_never_in_prompt(self):
  for cat in ({**self.cat,'revision':self.cat['revision']-1},{**self.cat,'actor':'b'}):
   def p(i,p,l):
    self.assertNotIn('card_context',p);return {'paragraphs':self.paragraph(p)},{}
   r=self.run_ep(p,card_catalogue=cat);self.assertEqual(r['cards_status'],'stale_catalogue')
   self.assertNotIn('display_cards',r);self.assertIn(r['literary_status'],('editorial','verified'))
 def test_budget_pressure_omits_optional_cards_not_facts(self):
  measured=[]
  def base(i,p,l):measured.append(len(i)+len(js(p)));return {'paragraphs':self.paragraph(p)},{}
  self.run_ep(base,card_catalogue=None)
  def limited(i,p,l):
   self.assertNotIn('card_context',p);self.assertTrue(p['facts']);return {'paragraphs':self.paragraph(p)},{}
  r=self.run_ep(limited,config={'max_input_chars':max(4000,measured[0]+20)})
  self.assertEqual(r['cards_status'],'omitted_budget',r);self.assertEqual(r['provider_calls'],1);self.assertIn(r['literary_status'],('editorial','verified'))
 def test_author_note_is_not_evidence_and_offline_fallback(self):
  def p(i,p,l):
   c=self.good_card(p);c['explanation']='构想：AUTHOR_CARD_PRIVATE_MARKER'
   return {'paragraphs':self.paragraph(p),'cards':[c]},{}
  r=self.run_ep(p,author_context={'setting':['AUTHOR_CARD_PRIVATE_MARKER']})
  self.assertEqual(r['cards_status'],'no_valid_model_card');self.assertNotIn('AUTHOR_CARD_PRIVATE_MARKER',str(r['display_cards']))
  r=self.run_ep(None)
  self.assertEqual(r['cards_status'],'factual');self.assertEqual(r['display_cards'],self.cat);self.assertEqual(r['provider_calls'],0)


 def test_real_http_sse_cards_after_first_novel_paragraph(self):
  # The local HTTP server withholds the second paragraph and cards until it
  # receives confirmation of the first visible narrative paragraph. This
  # checks actual transport timing and same-request card context, not fake typing.
  import lite
  from lite import DeepSeek
  from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
  from unittest.mock import patch
  owner=self;events=[];first=threading.Event();gate=[];requests=[]
  def event(obj):return ('data: '+json.dumps(obj,ensure_ascii=False)+'\r\n\r\n').encode()
  def content(v,finish=None):return event({'choices':[{'index':0,'delta':{'content':v},'finish_reason':finish}]})
  class Server(ThreadingHTTPServer):daemon_threads=True
  class Handler(BaseHTTPRequestHandler):
   def log_message(self,*a):pass
   def do_POST(self):
    req=json.loads(self.rfile.read(int(self.headers['Content-Length'])));requests.append(req)
    p=json.loads(req['messages'][1]['content']);rows=owner.paragraph(p);c=owner.good_card(p)
    self.send_response(200);self.send_header('Content-Type','text/event-stream');self.send_header('Connection','close');self.end_headers()
    try:
     self.wfile.write(content('{"paragraphs":['+json.dumps(rows[0],ensure_ascii=False)));self.wfile.flush()
     gate.append(first.wait(3))
     if not gate[-1]:return
     tail=','+json.dumps(rows[1],ensure_ascii=False)+'],"cards":['+json.dumps(c,ensure_ascii=False)+']}'
     self.wfile.write(content(tail)+content('','stop')+event({'choices':[],'usage':{'total_tokens':31}})+b'data: [DONE]\n\n');self.wfile.flush()
    except (OSError,BrokenPipeError,ConnectionResetError):pass
  srv=Server(('127.0.0.1',0),Handler);threading.Thread(target=srv.serve_forever,daemon=True).start()
  self.addCleanup(srv.server_close);self.addCleanup(srv.shutdown)
  def sink(e):
   events.append(e)
   if e['type']=='paragraph':first.set()
  with patch.object(lite,'PROVIDER_URL','http://127.0.0.1:'+str(srv.server_port)+'/chat/completions'):
   r=self.run_ep(DeepSeek('SYNTHETIC_TEST_ONLY',timeout=5),on_stream=sink)
  self.assertEqual(len(requests),1);self.assertEqual(gate,[True]);self.assertTrue(requests[0]['stream'])
  self.assertEqual(r['cards_status'],'enriched',r);self.assertEqual(r['provider_usage']['total_tokens'],31)
  self.assertNotIn('以实际结算回执',str(events));self.assertEqual(r['streamed_paragraph_count'],2)

if __name__=='__main__':unittest.main()

