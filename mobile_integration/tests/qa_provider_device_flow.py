"""Real Android DocumentsUI test-provider URI grant -> production import flow.
Only installed on a disposable emulator in the test APK; the source is a
deterministic actual previous-M9 fixture, never a user's file. No ActivityResult
injection, raw path access, fake import state, or external API call."""
import os,re,time,xml.etree.ElementTree as ET
from device_flow import sh,state,snap,cmd,art
from v026_device_flow import find,tap,menu
from v022_device_flow import coords,picked,saf,same_picker_doc
from v027_shelf_device_flow import create,shelf,button,tapx,exact
from v028_creation_transfer_device_flow import qa_only,select_exact_file

NATIVE='textworld-qa-native.twbackup.json'

def open_fixture(filename):
    coords(picked(lambda n:saf(n) and n.get('content-desc')=='Show roots','Actual DocumentsUI root drawer'))
    coords(picked(lambda n:saf(n) and n.get('text')=='TextWorld QA documents','QA provider root not shown',steps=20))
    n=same_picker_doc(filename,10)
    assert n is not None and n.get('text')==filename,'Actual QA doc missing'
    snap('qa-provider-document')
    select_exact_file(filename)

def run():
    qa_only()
    version=os.environ.get('TW_TEST_VERSION','028')
    exact('从哪里开始？',steps=24)
    create('ProviderByStand','人工智能');shelf();find('本机世界 · 1')
    sh('logcat','-c')
    tapx('从文件导入',True)
    if version=='029':
        exact('导入与接续');tap('原生存档备份')
    else:
        exact('导入世界备份');button('选择文件')
    open_fixture(NATIVE)
    if version=='029':
        exact('核对即将导入的世界',steps=30);find('未导入',18,True)
        snap('qa-provider-native-preview')
        tap('确认导入并继续')
    find('剧情互动',30)
    shelf();find('本机世界 · 2',24);find('旧系统存档',16,True);find('ProviderByStand',16,True)
    logs=cmd('logcat','-d','-s','TWQADoc:I','*:S',tm=20).decode(errors='replace')
    assert 'openDocument: native-qa' in logs,logs[:800]
    art.joinpath('qa-provider-grant.txt').write_text(logs)
    snap('qa-provider-independent-native-save')
    print('PASS: actual system DocumentsProvider root and selected fixture; Android content URI grant, production ContentResolver read, verified old M9 replay and independent save. No direct/injected activity result.',flush=True)

if __name__=='__main__':
    try:run()
    except BaseException:
        try:
            art.joinpath('qa-provider-failure.png').write_bytes(cmd('exec-out','screencap','-p'))
            art.joinpath('qa-provider-failure.xml').write_bytes(ET.tostring(state(),encoding='utf-8'))
            art.joinpath('qa-provider-failure-log.txt').write_bytes(cmd('logcat','-d','-t','400'))
            art.joinpath('qa-provider-failure-activity.txt').write_bytes(sh('dumpsys','activity','activities'))
        except Exception:pass
        raise
