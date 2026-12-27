"""Actual local V029 backend receipts for V030 regression; never call real DeepSeek.

Reuses V029's loopback-only synthetic SSE fixture (verified user-visible facts).
The temporary world, local server and DTO output are purely synthetic.
"""
import hashlib,json,pathlib,sys
from unittest.mock import patch
base=pathlib.Path(sys.argv[1]).resolve()
out=pathlib.Path(sys.argv[2])
sys.path[:0]=[str(base/'mobile_integration/tests'),str(base/'mobile_integration/assets'),str(base),str(base/'lite_engine')]
from test_stream_recovery import Recovery
import lite

r=Recovery()
r.setUp()
try:
    # Normal existing world: genuine committed action, actual preview, reviewed response,
    # history editor state and offline undo. Only the existing local fixture can answer.
    wid,initial=r.world()
    v=r.q('act',id=wid,revision=initial['revision'],intent=r.say(initial))
    before=r.records(wid)
    p=r.q('advisor_preview',id=wid,proposal={'kind':'rewrite','text':'忠实改写已确认的当前正文。'})
    status=r.q('advisor_status',id=wid)
    assert p['target_revision']==v['chapter_through']
    with patch.object(lite,'PROVIDER_URL',r.srv.url):
        confirmed=r.q('advisor_confirm',sink=lambda e:None,cancel=lambda:False,
                     **r.live(id=wid,token=p['token'],revision=v['revision']))
    assert confirmed['status']=='confirmed' and not confirmed['action_executed']
    assert confirmed['result']['rewrite']['literary_status'] in ('reviewed','verified')
    assert r.records(wid)==before
    edit_status=r.q('advisor_status',id=wid)
    requests=len(r.srv.received)
    undone=r.q('advisor_undo',id=wid,edit_id=p['id'],revision=v['revision'])
    assert undone['status']=='undone' and r.records(wid)==before
    assert len(r.srv.received)==requests
    old_pref=r.q('episode_settings')
    pref=r.q('set_episode_settings',settings={'style':'古典仙侠','dialogue':'丰富'})
    saved_pref=r.q('episode_settings')
    assert pref==saved_pref
    assert all(pref[k]==old_pref[k] for k in old_pref if k not in ('style','dialogue'))

    # Imported archive: source text is not a mutable episode. A current settled
    # chapter later becomes an ordinary rewritable presentation interval.
    raw={'schema_version':'1.0','title':'渡口测试档','player':{'name':'林舟','identity':'旅人'},
        'save':{'chapter':4,'chapter_title':'南门','location':'南门','date':'七月初二'},'world':{},
        'characters':[{'name':'顾竹','role':'友人','location':'南门'}],
        'pending_actions':[{'text':'先问候顾竹。'}],
        'history':[{'chapter':1,'kind':'original','text':'唯一合成原文。\n\n仅档案保留。'}]}
    content=json.dumps(raw,ensure_ascii=False)
    digest=hashlib.sha256(content.encode('utf-8')).hexdigest()
    prv=r.q('portable_preview',kind='external_json',content=content,source_digest=digest,format='json',online=False)
    imp=r.q('portable_confirm',token=prv['token'],source_digest=digest,confirmed=True,mode='ultra')['id']
    anchor=r.q('read',id=imp)
    assert anchor['portable_world'] and anchor['portable_continuation']['can_continue_import']
    rejected=r.fail('advisor_preview',id=imp,proposal={'kind':'rewrite','text':'不能改写导入开始节点。'})
    assert '导入' in rejected.get('message',''),rejected
    assert not r.q('advisor_status',id=imp)['pending']
    assert len(r.srv.received)==requests
    legal=next(x for x in anchor['actions'] if x['action']['kind']=='say')
    post=r.q('act',id=imp,revision=anchor['revision'],scene_choice_id=legal['id'],online=False)
    post=r.q('read',id=imp)
    assert post['chapter_through']>post['portable_anchor']
    assert post['chapter_after']>=post['portable_anchor'] and post['portable_continuation'] is None
    imported_before=r.records(imp)
    ip=r.q('advisor_preview',id=imp,proposal={'kind':'rewrite','text':'保留已确认的问候原话，调整语句。'})
    with patch.object(lite,'PROVIDER_URL',r.srv.url):
        ic=r.q('advisor_confirm',sink=lambda e:None,cancel=lambda:False,
              **r.live(id=imp,token=ip['token'],revision=post['revision']))
    assert r.records(imp)==imported_before
    assert ic['status']=='confirmed'
    archive=r.q('portable_history',id=imp,offset=0,limit=8)
    assert archive['items'][0]['text']==raw['history'][0]['text']
    data={'normal':v,'preview':p,'status':status,'rewritten':confirmed,'editStatus':edit_status,'undone':undone,
          'prefs':old_pref,'updatedPrefs':saved_pref,
          'importAnchor':anchor,'importPost':post,'importPreview':ip,'importRewrite':ic}
    # Do not distribute any synthetic billing, model packets, provider keys,
    # kernel records, or archive text: the DTOs are ephemeral JVM test input.
    out.write_text(json.dumps(data,ensure_ascii=False,indent=2),'utf-8')
    print('Actual current local bridge receipts: ordinary/rewrite/undo; preference delta; imported checkpoint and newly settled rewrite; immutable ledger and exact historical source.')
    print('Loopback fixture requests:',len(r.srv.received),'(test-only; no real provider)')
finally:
    r.doCleanups()
