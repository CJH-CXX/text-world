import unittest
from portable_engine.natural_import import parse_natural,NaturalImportError,SCHEMA,MODULES

class NaturalImportTests(unittest.TestCase):
 def setUp(self):
  self.text='第一章 初来\n林舟住在石桥镇。\n第二章 再见\n如今林舟在南门，七月初二。\n等待行动。'
 def provider(self,instruction,packet,limit):
  if 'source_part' in packet:
   return {'facts':[
    {'module':'player','field':'name','value':'林舟','quote':'如今林舟在南门'},
    {'module':'current_state','field':'location','value':'南门','quote':'如今林舟在南门'},
    {'module':'current_state','field':'time','value':'七月初二','quote':'七月初二'}]}, {'total_tokens':42}
  obj={'schema_version':'1.0','title':'示例故事','player':{'name':'林舟'},'save':{'location':'南门','date':'七月初二'},'world':{},'characters':[]}
  return {'draft':obj,'critical_refs':{'player_name':0,'current_location':1,'current_time':2},'uncertainties':[]},{'total_tokens':21}
 def test_original_provenance_and_no_write(self):
  seen=[];result=parse_natural(self.text,self.provider,phase=lambda *x:seen.append(x))
  self.assertTrue(result['can_confirm']);self.assertEqual(result['provider_requests'],2)
  chapters=result['archive'];self.assertEqual([x['number'] for x in chapters],[1,2]);self.assertIn('等待行动。',chapters[-1]['text'])
  source=result['draft']['source_document']
  self.assertEqual(source['source_text'],self.text)
  for fact in source['facts']:self.assertEqual(self.text[fact['source_start']:fact['source_end']],fact['quote'])
  self.assertEqual(seen[-1][0],'validating')
 def test_invalid_evidence_rejects(self):
  def provider(*a):
   return {'facts':[{'module':'player','field':'name','value':'不存在','quote':'不存在的人'}]},{}
  with self.assertRaises(NaturalImportError):parse_natural(self.text,provider)
 def test_fake_current_name_and_cancel_rejected(self):
  def provider(i,p,n):
   r,u=self.provider(i,p,n)
   if 'draft' in r:r['draft']['player']['name']='另一个不存在的人'
   return r,u
  with self.assertRaises(NaturalImportError):parse_natural(self.text,provider)
  with self.assertRaises(NaturalImportError):parse_natural(self.text,self.provider,cancel=lambda:True)
if __name__=='__main__':unittest.main()
