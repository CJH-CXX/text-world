"""Actual native backup confirmation + Android DocumentsUI SAF round trip.

Run ONLY on a fresh isolated emulator; every transferred save is created by
this test, not a user save. Does not send network requests or call a model.
The real loading component is separately covered by the Android
CreationLoadingInstrumentation actual pending-worker test.
"""
from device_flow import sh,state,snap,query,cmd,art
from v026_device_flow import find,tap,menu
from v022_device_flow import picked,saf,coords,same_picker_doc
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

def select_exact_file(filename, *, allow_internal_storage_control=False):
    """Real enabled JSON document, not a folder/screen/preview icon. Exercise
    the DocumentsUI title, actual row input/keyboard and grid selection.
    Never inject an activity result or bypass SAF; return only on app resume."""
    PKG='com.lumen.textworld.next'
    def returned(t):
        return any(n.get('package')==PKG for n in t.iter('node')) and not any(saf(n) for n in t.iter('node'))
    def exact_nodes(t):
        matches=[n for n in t.iter('node') if saf(n) and n.get('text')==filename and n.get('resource-id')=='android:id/title']
        assert len(matches)==1,('Exact selected .json document missing or ambiguous',filename)
        node=matches[0];parents={kid:par for par in t.iter('node') for kid in par};row=node
        while row is not None and not row.get('resource-id','').endswith(':id/item_root'):row=parents.get(row)
        assert row is not None and row.get('enabled')=='true' and node.get('enabled')=='true',('Disabled/incorrect document row',filename)
        # A confirmed actual filename, not the Downloads directory.
        assert filename.endswith('.twbackup.json') and node.get('text')!='Downloads'
        return node,row
    def check_after():
        time.sleep(.8);t=state()
        if returned(t):return True
        # Some picker layouts use explicit selected-document confirmation.
        confirm=next((n for n in t.iter('node') if saf(n) and n.get('text','').strip().lower() in ('open','打开','開啟','select','选择','選取') and n.get('enabled')=='true'),None)
        if confirm is not None:
            coords(confirm);time.sleep(.8);return returned(state())
        return False
    tree=state()
    to_list=next((n for n in tree.iter('node') if saf(n) and n.get('content-desc')=='List view'),None)
    if to_list is not None:
        coords(to_list);time.sleep(.8);tree=state()
    node,row=exact_nodes(tree)
    print('Actual JSON document exact title',node.get('bounds'),'row focused',row.get('focused'),'clickable',row.get('clickable'),flush=True)
    coords(node)
    if check_after():return
    # Real fast double-tap on the exact enabled file row. Some keyboard or
    # pointer configurations select on the first atom and open on the second.
    tree=state();node,row=exact_nodes(tree);x,y,X,Y=map(int,re.findall(r'\d+',node.get('bounds','')))
    xx=(x+X)//2;yy=(y+Y)//2
    sh(f'input touchscreen tap {xx} {yy}; input touchscreen tap {xx} {yy}')
    if check_after():return
    # AOSP list row may be focusable but report non-clickable. An explicit
    # tap on the document leading icon (never the trailing preview icon)
    # can focus/select it; keyboard confirmation uses the real framework.
    tree=state();node,row=exact_nodes(tree);x,y,X,Y=map(int,re.findall(r'\d+',row.get('bounds','')))
    sh('input','tap',str(x+min(36,(X-x)//5)),str((y+Y)//2))
    if check_after():return
    tree=state();node,row=exact_nodes(tree)
    if row.get('focused')=='true':
        sh('input','keyevent','66')
        if check_after():return
        sh('input','keyevent','23')
        if check_after():return
    # Grid uses a distinct accessible document tile. Choose the matching
    # filename again, not a folder and not the file preview icon.
    tree=state()
    grid=next((n for n in tree.iter('node') if saf(n) and n.get('content-desc')=='Grid view'),None)
    if grid is not None:
        coords(grid);time.sleep(.9);tree=state();node,row=exact_nodes(tree)
        print('Actual JSON grid title',node.get('bounds'),flush=True);coords(node)
        if check_after():return
        tree=state();node,row=exact_nodes(tree)
        x,y,X,Y=map(int,re.findall(r'\d+',row.get('bounds','')))
        sh('input','tap',str((x+X)//2),str(y+(Y-y)//3))
        if check_after():return
    # Explicit Android input focus. The actual failed captures show
    # focusable item_root but focused=false; prior tap-gated Enter never ran.
    from picker_keyboard_probe import keyboard_select_exact
    if keyboard_select_exact(filename,state,sh,returned,check_after):return
    # A final explicit long press can show a selection/Open action in list
    # or grid; no blind repeated center taps on the nonclickable container.
    tree=state();node,row=exact_nodes(tree);x,y,X,Y=map(int,re.findall(r'\d+',node.get('bounds','')))
    X0=(x+X)//2;Y0=(y+Y)//2
    sh('input','swipe',str(X0),str(Y0),str(X0),str(Y0),'750')
    if check_after():return
    snap('v028-picker-selection-unresolved')
    art.joinpath('qa-provider-picker-activity.txt').write_bytes(sh('dumpsys','activity','activities'))
    art.joinpath('qa-provider-picker-log.txt').write_bytes(cmd('logcat','-d','-t','500'))
    if allow_internal_storage_control:
        from picker_keyboard_probe import internal_download_control
        return internal_download_control(filename,state,sh,coords,snap,select_exact_file,art)
    raise AssertionError('System DocumentsUI did not return the exact enabled document after title/keyboard/grid/selection; no actual URI result')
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
    provider_control=select_exact_file(node.get('text'),allow_internal_storage_control=True);find('剧情互动',30)
    shelf();find('本机世界 · 2',24)
    tree=state()
    actual=[n for n in tree.iter('node') if n.get('content-desc')=='管理 '+TITLE]
    assert len(actual)==2,'Import must create another independent save; it must not overwrite'
    snap('v028-independent-import')
    if provider_control=='internal_storage_control':
        print('PASS CONTROL ONLY: actual same-file Internal Storage/Download import and independent world.',flush=True)
        raise AssertionError('Downloads picker unresolved; Internal Storage exact file actual import passed separately')
    print('PASS: actual themed export/import confirmation, exact world ID, cancel, external SAF create/open selected backup, new independent world, no provider.',flush=True)

if __name__=='__main__':
    try:run()
    except BaseException:
        try:
            art.joinpath('v028-transfer-failure.png').write_bytes(cmd('exec-out','screencap','-p'))
            art.joinpath('v028-transfer-failure.xml').write_bytes(ET.tostring(state(),encoding='utf-8'))
        except Exception:pass
        raise
