"""QA-only exact DocumentsUI keyboard focus probe for a real single document.
Never opens a URI directly, changes app code, injects ActivityResult, or infers
selection from an enabled row. Integrate in device test just before final failure.
"""
from dataclasses import dataclass
import re,time

TAB,UP,DOWN,LEFT,RIGHT,ENTER,CENTER=61,19,20,21,22,66,23

def saf(node):
    return 'documentsui' in node.get('package','') and node.get('bounds')

def _item(node):
    return saf(node) and node.get('resource-id','').endswith(':id/item_root')

def _xy(node):
    x,y,r,b=map(int,re.findall(r'\d+',node.get('bounds','')))
    if not x<r or not y<b:raise AssertionError('invalid visible bounds')
    return ((x+r)/2,(y+b)/2)

def exact_document(tree,filename):
    titles=[n for n in tree.iter('node') if saf(n) and n.get('text')==filename and n.get('resource-id')=='android:id/title']
    if len(titles)!=1:raise AssertionError('Exact QA filename absent or ambiguous')
    title=titles[0];parents={kid:par for par in tree.iter('node') for kid in par};row=title
    while row is not None and not _item(row):row=parents.get(row)
    if row is None or row.get('enabled')!='true' or title.get('enabled')!='true' or row.get('focusable')!='true':
        raise AssertionError('Exact QA item root is not enabled and focusable')
    _xy(row)
    return row

def _preview(node):
    return node.get('resource-id','').endswith(':id/preview_icon') or node.get('content-desc','').lower().startswith('preview the file')

def exact_focused(tree,filename):
    target=exact_document(tree,filename)
    focus=[n for n in tree.iter('node') if saf(n) and n.get('focused')=='true']
    # A document row receives Android *input* focus. A focused preview
    # button is deliberately NOT an authorization to open the file.
    return len(focus)==1 and focus[0] is target

def next_key(tree,filename):
    target=exact_document(tree,filename)
    focused=[n for n in tree.iter('node') if saf(n) and n.get('focused')=='true']
    if len(focused)!=1:return TAB
    f=focused[0]
    if f is target:return ENTER
    if _preview(f):return TAB
    if _item(f):
        if f.get('enabled')!='true' or f.get('focusable')!='true':return TAB
        a,b=_xy(f);x,y=_xy(target)
        if abs(x-a)>abs(y-b):return RIGHT if x>a else LEFT
        if y!=b:return DOWN if y>b else UP
        return TAB
    if f.get('resource-id','').endswith(':id/dir_list'):
        # Focus entered the actual RecyclerView; let its real layout manager
        # move down to a child. No ACTION_CLICK on the nonclickable container.
        return DOWN
    return TAB

def keyboard_select_exact(filename, state, sh, returned, check_after, tries=22):
    """Return true only when the supplied real UI check observes app return.
    On a failed probe report False; caller retains all failure artifacts.
    check_after is the existing post-selection check; it may click an actual
    explicit Open/Select only after the exact file had keyboard focus.
    """
    if not 4<=tries<=32:raise ValueError('invalid focus probe cap')
    trace=[]
    for _ in range(tries):
        tree=state()
        if returned(tree):return True
        key=next_key(tree,filename);trace.append(key)
        if key==ENTER:
            assert exact_focused(tree,filename),'failed exact keyboard focus'
            sh('input','keyboard','keyevent',str(ENTER))
            if check_after():
                print('DocumentsUI exact keyboard focus ENTER yielded expected actual UI transition',flush=True)
                return True
            tree=state()
            if returned(tree):return True
            # Center action only while still focused on the same exact file.
            if exact_focused(tree,filename):
                sh('input','keyboard','keyevent',str(CENTER));trace.append(CENTER)
                if check_after():
                    print('DocumentsUI exact focus DPAD_CENTER yielded expected actual UI transition',flush=True)
                    return True
            break
        sh('input','keyboard','keyevent',str(key))
        time.sleep(.15)
    print('DocumentsUI exact focus trace (real keyevents only):',','.join(map(str,trace)),flush=True)
    return False

def breadcrumb_titles(tree):
    return [n.get('text','') for n in tree.iter('node') if saf(n) and n.get('resource-id','').endswith(':id/breadcrumb_text')]

def exact_internal_root(tree):
    # Only the known disposable API30 emulator root from real failure XML.
    # Never choose Recent, Downloads, Photos or an arbitrary provider.
    matches=[n for n in tree.iter('node') if saf(n) and n.get('resource-id')=='android:id/title'
             and n.get('text') in ('Android SDK built for x86_64','Internal storage','内部存储','内部共享存储') and n.get('enabled')=='true']
    if len(matches)!=1:raise AssertionError('Exact internal storage root absent or ambiguous')
    return matches[0]

def visible_file_size(tree,filename):
    row=exact_document(tree,filename)
    vals=[n.get('text','') for n in row.iter('node') if saf(n) and n.get('resource-id','').endswith(':id/details')]
    return vals[0] if len(vals)==1 else None

def internal_download_control(filename, state, sh, coords, snap, select_file, art, timeout=15):
    """Independent real provider-path control after confirmed Downloads
    selection failure. Keeps caller in the same ACTION_OPEN_DOCUMENT flow.
    Returns only after actual selected file transitions back to game; never
    substitutes the URI or touches raw files. Must be reported separately.
    """
    t=state()
    if not breadcrumb_titles(t) or breadcrumb_titles(t)[-1].lower() not in ('downloads','下载','下载内容'):
        raise AssertionError('not at actual Downloads root; no same-file control')
    old_size=visible_file_size(t,filename)
    drawer=next((n for n in t.iter('node') if saf(n) and n.get('content-desc') in ('Show roots','显示根目录','打开导航','显示位置') and n.get('enabled')=='true'),None)
    if drawer is None:raise AssertionError('actual root drawer control absent')
    coords(drawer);end=time.monotonic()+timeout
    root=None
    while time.monotonic()<end:
        t=state()
        try:root=exact_internal_root(t);break
        except AssertionError:time.sleep(.2)
    if root is None:raise AssertionError('internal storage root not shown')
    root_title=root.get('text');coords(root);end=time.monotonic()+timeout
    while time.monotonic()<end:
        t=state()
        if root_title in breadcrumb_titles(t):break
        time.sleep(.2)
    else:raise AssertionError('internal storage root not reached')
    # Learn the canonical Download directory through the actual file UI.
    # A root with label Downloads is deliberately not this path.
    folder=None
    for _ in range(5):
        t=state()
        try:folder=exact_document(t,'Download');break
        except AssertionError:
            listing=next((n for n in t.iter('node') if saf(n) and n.get('resource-id','').endswith(':id/dir_list')),None)
            if listing is None:break
            l,top,r,b=map(int,re.findall(r'\d+',listing.get('bounds','')))
            x=(l+r)//2
            sh('input','swipe',str(x),str(top+(b-top)*4//5),str(x),str(top+(b-top)//3),'300')
            time.sleep(.3)
    if folder is None:raise AssertionError('actual internal Download directory absent')
    # Success predicate verifies both breadcrumbs and exact original filename.
    def folder_ready(tree):
        crumbs=breadcrumb_titles(tree)
        if not crumbs or crumbs[-1]!='Download':return False
        try:exact_document(tree,filename);return True
        except AssertionError:return False
    # Use real touch first, then exact keyboard focus on the directory.
    coords(folder);time.sleep(.8)
    if not folder_ready(state()):
        if not keyboard_select_exact('Download',state,sh,folder_ready,lambda:folder_ready(state()),tries=18):
            raise AssertionError('could not enter actual internal Download directory')
    t=state();assert folder_ready(t)
    new_size=visible_file_size(t,filename)
    if old_size is not None and new_size is not None and old_size!=new_size:
        raise AssertionError('internal Download file size differs from earlier exact Downloads item')
    snap('qa-provider-internal-same-file')
    # Original selector only, without fallback recursion.
    select_file(filename)
    # Actual URI grants are evidence, not a fabricated pass criterion;
    # the calling UI test must still verify real preview, confirm and state.
    for name,args in (('qa-provider-internal-uri-grants.txt',('dumpsys','uri_grants')),
                      ('qa-provider-internal-activity-permissions.txt',('dumpsys','activity','permissions'))):
        try:
            raw=sh(*args).decode(errors='replace')
            hits=[line for line in raw.splitlines() if ('com.android.externalstorage.documents' in line or 'com.lumen.textworld.next' in line)]
            art.joinpath(name).write_text('\n'.join(hits))
        except Exception:pass
    print('LIMITATION: original Downloads selection unresolved; independent Internal Storage/Download exact file actually returned; application-level import verification still required.',flush=True)
    return 'internal_storage_control'
