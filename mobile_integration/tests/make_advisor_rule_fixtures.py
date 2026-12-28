"""Actual V033 mobile bridge with synthetic world, isolated local provider only."""
import json,sys,tempfile,uuid
from pathlib import Path
from hashlib import sha256
from unittest.mock import patch
base=Path(sys.argv[1]).resolve();out=Path(sys.argv[2]);sys.path[:0]=[str(base/'mobile_integration/assets'),str(base),str(base/'lite_engine'),str(base/'mobile_integration/tests')]
import mobile,lite
from test_v033_advisor_rule import synthetic,EXCHANGE,COMPLEX,SEGMENTS,DRAW,GIFT,USAGE
with tempfile.TemporaryDirectory(prefix='tw-advisor-rule-ui-') as td:
    root=Path(td);calls=[]
    def q(op,**args):return mobile.handle(dict(op=op,root=str(root),**args))
    def world():
        raw=json.dumps(synthetic(),ensure_ascii=False);digest=sha256(raw.encode()).hexdigest()
        p=q('portable_preview',kind='external_json',content=raw,source_digest=digest)
        return q('portable_confirm',token=p['token'],source_digest=digest,confirmed=True,mode='multi')['id']
    def local(id,text,allow=False,provider=False):
        before=q('read',id=id);rev=before['revision'];ins=q('rule_config_inspect',id=id,revision=rev)
        r=q('advisor_rule_preview',id=id,revision=rev,text=text,allow_model=allow,**({'online':True,'key':'TEST-ONLY'} if provider else {}))
        assert r['input_text']==text.strip() and r['input_sha256']==sha256(text.strip().encode()).hexdigest()
        assert q('read',id=id)['domain']==before['domain'] and q('read',id=id)['revision']==rev
        return {'world':id,'revision':rev,'raw':text,'allowModel':allow,'inspect':ins,'before':before,'preview':r}
    def settle(row,other):
        r=row['preview'];assert r['can_commit'] and r['ready_for_confirmation'] and not r['committed'] and not r['action_executed']
        args=dict(id=row['world'],revision=row['revision'],token=r['token'],candidate_sha256=r['candidate']['candidate_sha256'],request=uuid.uuid4().hex,confirmed=True)
        for bad in ({**args,'confirmed':False},{**args,'candidate_sha256':'0'*64},{**args,'id':other},{**args,'revision':row['revision']+1}):
            try:q('rule_config_confirm',**bad)
            except ValueError:pass
            else:raise AssertionError('unsafe advisor commit')
            assert q('read',id=row['world'])['revision']==row['revision']
        row['request']=args['request'];row['after']=q('rule_config_confirm',**args)
        row['duplicate']=q('rule_config_confirm',**args)
        assert row['after']['rule_config_committed'] and not row['duplicate']['rule_config_committed']
        assert row['after']['revision']==row['revision']+1
        assert row['after']['domain']['balances']==row['before']['domain']['balances']
        return row
    other=world();cases={}
    with patch.object(lite.DeepSeek,'__call__',side_effect=AssertionError('unapproved model call')):
        for tag,text in [('exchange','\u3000\n'+EXCHANGE+'\u00a0'),('draw',DRAW),('gift',GIFT)]:
            cases[tag]=settle(local(world(),text),other)
        for tag,text in [('incomplete','设置商城规则「手册」；每次消耗2贡献点'),
                         ('reserve','设置商城规则「手册」；每次消耗2贡献点；获得1示例手册'),
                         ('unknown','设置商城规则「手册」；每次消耗2贡献点；获得1无此物'),
                         ('complexLocal',COMPLEX),('invalidJson','{"kind":"exchange","kind":"draw"}'),
                         ('negation',EXCHANGE+'；若对方拒绝则强制获得')]:
            row=local(world(),text);assert not row['preview']['can_commit'] and 'token' not in row['preview'];cases[tag]=row
        draft=cases['exchange']['preview']['draft'];cases['json']=settle(local(world(),'规则草案JSON：'+json.dumps(draft,ensure_ascii=False)),other)
        d={'definition':cases['exchange']['preview']['candidate']['rule'],'funding':draft['funding']}
        cases['definition']=settle(local(world(),json.dumps(d,ensure_ascii=False)),other)
        id=world();ins=q('rule_config_inspect',id=id,revision=q('read',id=id)['revision'])
        source=next(x for x in ins['sources'] if x['determinate_fields'])
        text='设置商城规则「依据原文兑换」；来源规则='+source['id']+'；沿用原文明确的费用和奖励；从本人库存转入2示例手册作为储备'
        cases['source']=settle(local(id,text),other)
        assert q('usage')['calls']==0
    def provider(self_,instruction,packet,limit):
        calls.append((packet,limit));assert packet=={'text':COMPLEX} and limit<=1200
        return {'segments':SEGMENTS},USAGE
    with patch.object(lite.DeepSeek,'__call__',provider):
        cases['complexModel']=settle(local(world(),COMPLEX,True,True),other)
        assert len(calls)==1
    def changed(self_,instruction,packet,limit):
        calls.append((packet,limit));return {'segments':[SEGMENTS[0],'每次消耗1贡献点',*SEGMENTS[2:]]},USAGE
    with patch.object(lite.DeepSeek,'__call__',changed):
        cases['badModel']=local(world(),COMPLEX,True,True)
        assert not cases['badModel']['preview']['can_commit'] and 'token' not in cases['badModel']['preview']
    assert len(calls)==2 and q('usage')['calls']==2
    out.write_text(json.dumps(cases,ensure_ascii=False,indent=2),'utf-8');mobile.WORLD_POOL.close()
print('Real V033 mobile bridge: local/JSON/definition/gift/draw/source, incomplete/unknown, explicit one-shot provider segmentation and changed-text rejection; synthetic meter only, no actual API.')
