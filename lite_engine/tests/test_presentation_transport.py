import io,json,unittest
from unittest.mock import patch
from lite import DeepSeek,ResponseUsageError
class PresentationTransport(unittest.TestCase):
 def test_text_markdown_and_length_through_raw_separate_channel(self):
  d=DeepSeek('TEST_NOT_REAL_KEY')
  for reason,text in (('stop','第一段。\n\n第二段。'),('stop','## 第一章\n\n第一段。'),('length','已完成段落。\n\n半句')):
   usage={'prompt_tokens':15,'completion_tokens':8,'prompt_cache_hit_tokens':10,'prompt_cache_miss_tokens':5}
   def fixture(req,timeout):
    self.assertNotIn('response_format',json.loads(req.data))
    self.assertNotIn('Return only valid JSON',json.loads(req.data)['messages'][0]['content'])
    return io.BytesIO(json.dumps({'choices':[{'message':{'content':text},'finish_reason':reason}],'usage':usage}).encode())
   with patch('lite.open_model',fixture):
    self.assertEqual(d.presentation('文学润色',{},100),({'content':text,'finish_reason':reason},usage))
 def test_strict_path_no_regression(self):
  d=DeepSeek('TEST_NOT_REAL_KEY')
  def f(req,timeout):
   self.assertEqual(json.loads(req.data)['response_format'],{'type':'json_object'})
   return io.BytesIO(b'{"usage":{"completion_tokens":3},"choices":[{"finish_reason":"length","message":{"content":"{}"}}]}')
  with patch('lite.open_model',f),self.assertRaises(ResponseUsageError) as ctx:d('rule',{},10)
  self.assertEqual(ctx.exception.usage,{'completion_tokens':3})
 def test_presentation_reject_missing_or_refusal_with_usage(self):
  d=DeepSeek('TEST_NOT_REAL_KEY')
  for choice in ({'finish_reason':'stop','message':{'content':None}}, {'finish_reason':'content_filter','message':{'content':'blocked'}}, {'finish_reason':'stop','message':{'content':''}}):
   with patch('lite.open_model',return_value=io.BytesIO(json.dumps({'choices':[choice],'usage':{'prompt_tokens':8}}).encode())),self.assertRaises(ResponseUsageError) as ctx:d.presentation('x',{},100)
   self.assertEqual(ctx.exception.usage,{'prompt_tokens':8})
if __name__=='__main__':unittest.main()
