"""Exercise real offline v029 import runtime; write only synthetic DTO fixture.

Natural language provider is a deterministic test function, NOT a network request.
Run: python make_bridge_fixtures.py <V029 runtime checkout> <output.json>
"""
import hashlib,json,pathlib,sys,tempfile,uuid
base=pathlib.Path(sys.argv[1]).resolve()
dest=pathlib.Path(sys.argv[2])
sys.path[:0]=[str(base/'mobile_integration/assets'),str(base),str(base/'lite_engine')]
from portable_runtime import preview,confirm,history
from portable_engine.portable import canonical,PortableError
from world_backup import export_world
from genesis_system import propose,initialize
from lite import LiteWorld

external={'schema_version':'1.0','title':'石桥行旅·测试档','player':{'name':'林舟','identity':'旅人'},
          'save':{'chapter':4,'chapter_title':'渡河前','date':'七月初二','location':'南门'},
          'world':{},'characters':[{'name':'顾竹','role':'朋友','location':'南门'}],
          'history':[{'chapter':1,'title':'初来','kind':'original','text':'林舟走到桥边。\n\n石桥镇正在下雨。'},
                     {'chapter':2,'title':'借伞','kind':'summary_only','event':'林舟向商贩借伞。'},
                     {'chapter':3,'title':'缺失的章','kind':'missing'},
                     {'title':'独立笔记','kind':'unknown','text':'尚未确认笔记性质。'}]}
raw=canonical(external)
natural='第一章 石桥\n林舟到达石桥镇。\n第二章 南门\n如今林舟在南门，七月初二。\n他还未选择下一步。'
def mock_provider(instruction,packet,limit):
    if 'source_part' in packet:
        return {'facts':[
            {'module':'player','field':'name','value':'林舟','quote':'如今林舟在南门'},
            {'module':'current_state','field':'location','value':'南门','quote':'如今林舟在南门'},
            {'module':'current_state','field':'time','value':'七月初二','quote':'七月初二'}]},{}
    return {'draft':{'schema_version':'1.0','title':'南门测试档','player':{'name':'林舟'},
              'save':{'chapter':2,'chapter_title':'南门','location':'南门','date':'七月初二'},'world':{},'characters':[]},
            'critical_refs':{'player_name':0,'current_location':1,'current_time':2},'uncertainties':[]},{}
def sha(s):return hashlib.sha256(s.encode('utf-8')).hexdigest()
def work(root,content,kind,allow=False):
    phases=[]
    p=preview(root,content,kind,provider=mock_provider if allow else None,
              events=lambda s,i,t:phases.append({'stage':s,'index':i,'total':t}))
    assert p['source_digest']==sha(content),(p['source_digest'],sha(content))
    assert p['uses_model']==allow
    return {'digest':sha(content),'preview':p,'phases':phases}
with tempfile.TemporaryDirectory(prefix='tw-ui-fixtures-') as tmp:
    root=pathlib.Path(tmp)
    data={'external':work(root,raw,'external_json'),'naturalBlocked':work(root,natural,'natural')}
    assert data['external']['preview']['can_confirm'],data['external']['preview']
    assert not data['naturalBlocked']['preview']['can_confirm']
    assert not list(root.glob('*.sqlite'))
    dto=data['external']['preview']
    try:confirm(root,dto['token'],confirmed=True,source_digest='0'*64)
    except PortableError:pass
    else:raise AssertionError('wrong source SHA accepted')
    result=confirm(root,dto['token'],confirmed=True,source_digest=sha(raw))
    data['confirmed']=result
    w=LiteWorld(root/(result['id']+'.sqlite'),offline=True)
    try:data['history']=history(w,0,4)
    finally:w.close()
    assert data['history']['items'][0]['text']==external['history'][0]['text']
    assert data['history']['items'][2]['kind']=='missing'
    assert data['history']['items'][3]['chapter'] is None
    data['naturalAuthorized']=work(root,natural,'natural',True)
    # If actual natural backend cannot validate this test candidate, the UI must
    # preserve the blocked state rather than presenting a fabricated success.
    assert data['naturalAuthorized']['preview']['source_type']=='natural'
    # Native deliberately created from standard original M9, not the source of a private save.
    orig=uuid.uuid4().hex
    world=LiteWorld(root/(orig+'.sqlite'),offline=True,mode='multi')
    try:initialize(world,propose('林舟在河边。',{'family':'自定义','title':'原生测试档','system':False}),confirmed=True)
    finally:world.close()
    old=export_world(root,orig)['content']
    data['native']=work(root,old,'native_backup')
    native=data['native']['preview']
    assert native['can_confirm']
    result2=confirm(root,native['token'],confirmed=True,source_digest=sha(old))
    assert result2['id']!=orig
    data['nativeConfirmed']=result2
    assert (root/(orig+'.sqlite')).exists()
    assert (root/(result['id']+'.sqlite')).exists()
    dest.write_text(json.dumps(data,ensure_ascii=False,indent=2),'utf-8')
print('ACTUAL LOCAL RUNTIME: external preview+new ID, native replay+new ID, natural blocked/authorized mock, exact 4 archive kinds')
