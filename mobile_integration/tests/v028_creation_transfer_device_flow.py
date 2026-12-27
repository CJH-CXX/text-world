"""Actual native backup confirmation + Android DocumentsUI SAF round trip.

Run ONLY on a fresh isolated emulator; every transferred save is created by
this test, not a user save. Does not send network requests or call a model.
The real loading component is separately covered by the Android
CreationLoadingInstrumentation actual pending-worker test.
"""
from device_flow import sh,state,snap,query,cmd,art
from v026_device_flow import find,tap,menu
from v022_device_flow import picked,saf,coords,same_picker_doc,select_doc
from v027_shelf_device_flow import create,manage,menu_action,exact,tapx,shelf,button
import os,re,time,xml.etree.ElementTree as ET

TITLE='TransferFixture'

def qa_only():
    assert os.environ.get('TW_QA_ONLY')=='1'
    assert os.environ.get('ANDROID_SERIAL','').startswith('emulator-')
    assert sh('getprop','ro.kernel.qemu').decode().strip()=='1'
    sh('settings','put','secure','show_ime_with_hard_keyboard','1')

def backup_sheet():
    manage(TITLE);menu_action('导出世界备份')
    exact('导出完整世界备份')
    find('人物私密信息');find('隐藏剧情');find('不包含 API 密钥')
    ident=find('世界编号：').get('text','').split('：',1)[-1].strip()
    assert re.fullmatch('[0-9a-f]{32}',ident),ident
    return ident

def run():
    qa_only()
    exact('从哪里开始？',steps=24)
    create(TITLE,'人工智能');shelf();find('本机世界 · 1')
    target=backup_sheet();snap('v028-export-confirmation')
    button('取消');find('本机世界 · 1')
    assert backup_sheet()==target
    button('选择位置')
    name=picked(lambda n:saf(n) and n.get('class')=='android.widget.EditText'
                and n.get('text','').startswith('textworld-'),'Real SAF file-name field missing').get('text')
    prefix='textworld-'+target[:8]
    assert name.startswith(prefix),(name,prefix)
    snap('v028-actual-saf-create-document')
    coords(picked(lambda n:saf(n) and n.get('text','').strip().lower() in ('save','保存','儲存'),'System Save button missing'))
    find('本机世界 · 1',30);time.sleep(2)
    # Directly inspect the same selected file via real SAF, not an internal
    # shortcut or fabricated file. An actual import must make a new world.
    tapx('从文件导入',True);exact('导入世界备份')
    find('不会覆盖现有世界');find('不会调用 AI');snap('v028-import-confirmation')
    button('取消');find('本机世界 · 1')
    tapx('从文件导入',True);button('选择文件')
    node=same_picker_doc(prefix)
    if node is None:
        coords(picked(lambda n:saf(n) and any(x in n.get('content-desc','').lower()
           for x in ('show roots','open navigation','显示根目录','打开导航','显示位置')),'Real SAF navigation missing'))
        coords(picked(lambda n:saf(n) and n.get('text','').strip().lower() in ('downloads','下载','下载内容'),'Downloads location missing'))
        node=same_picker_doc(prefix,8)
    assert node is not None,'Actual exported file not found: '+prefix
    snap('v028-actual-saf-open-document')
    select_doc(prefix);find('剧情互动',30)
    shelf();find('本机世界 · 2',24)
    tree=state()
    actual=[n for n in tree.iter('node') if n.get('content-desc')=='管理 '+TITLE]
    assert len(actual)==2,'Import must create another independent save; it must not overwrite'
    snap('v028-independent-import')
    print('PASS: actual themed export/import confirmation, exact world ID, cancel, external SAF create/open selected backup, new independent world, no provider.',flush=True)

if __name__=='__main__':
    try:run()
    except BaseException:
        try:
            art.joinpath('v028-transfer-failure.png').write_bytes(cmd('exec-out','screencap','-p'))
            art.joinpath('v028-transfer-failure.xml').write_bytes(ET.tostring(state(),encoding='utf-8'))
        except Exception:pass
        raise
