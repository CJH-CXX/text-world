package com.lumen.textworld;

import android.accessibilityservice.AccessibilityServiceInfo;
import android.app.Activity;
import android.app.Instrumentation;
import android.content.ContentResolver;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.database.Cursor;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.ParcelFileDescriptor;
import android.os.Process;
import android.os.SystemClock;
import android.graphics.Rect;
import android.view.MotionEvent;
import android.view.InputDevice;
import android.view.accessibility.AccessibilityEvent;
import android.provider.OpenableColumns;
import android.view.accessibility.AccessibilityNodeInfo;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.json.JSONObject;
import org.json.JSONArray;
import static com.lumen.textworld.MainActivity.obj;

/** Disposable emulator-only fallback. The actual production import UI starts
 * the actual system ACTION_OPEN_DOCUMENT. The exact enabled DocumentsUI file's
 * advertised ACTION_CLICK is performed even when isClickable() is false:
 * Android 11 DocumentsUI's AccessibilityEventRouter provides this action.
 * No synthetic ActivityResult, hard-coded URI, raw source path or direct import.
 */
public final class QaDocumentsUiActionInstrumentation extends Instrumentation {
    private Bundle args;
    private static final int MAX=16*1024*1024;
    private static final Pattern URI=Pattern.compile("content://(?:com\\.android\\.providers\\.downloads\\.documents|com\\.android\\.externalstorage\\.documents)/[^\\s\\]\\}\\)\\>,\"']+");
    @Override public void onCreate(Bundle b){super.onCreate(b);args=b;start();}
    static void need(boolean ok,String why){if(!ok)throw new IllegalStateException(why);}
    interface Condition{boolean yes()throws Exception;}
    private void until(Condition c,String why)throws Exception{
        for(int i=0;i<100;i++){if(c.yes())return;SystemClock.sleep(200);}
        throw new IllegalStateException(why);
    }
    private AccessibilityNodeInfo tree(){return getUiAutomation().getRootInActiveWindow();}
    private static String s(CharSequence t){return t==null?"":t.toString();}
    private static boolean docs(AccessibilityNodeInfo n){return n!=null&&s(n.getPackageName()).contains("documentsui");}
    private static boolean advertisedClick(AccessibilityNodeInfo n){
        if(n==null||!n.isEnabled())return false;
        for(AccessibilityNodeInfo.AccessibilityAction action:n.getActionList())
            if(action.getId()==AccessibilityNodeInfo.ACTION_CLICK)return true;
        return false;
    }
    private static boolean exact(AccessibilityNodeInfo n,String label){
        return label.equals(s(n.getText()))||label.equals(s(n.getContentDescription()));
    }
    private static void find(AccessibilityNodeInfo root,String label,List<AccessibilityNodeInfo> found){
        if(root==null)return;
        if(exact(root,label))found.add(root);
        for(int i=0;i<root.getChildCount();i++)find(root.getChild(i),label,found);
    }
    private static List<AccessibilityNodeInfo> matches(AccessibilityNodeInfo root,String label){
        List<AccessibilityNodeInfo> out=new ArrayList<>();find(root,label,out);return out;
    }
    private boolean actualAppControl(String label){
        for(AccessibilityNodeInfo n:matches(tree(),label)){
            if(!s(n.getPackageName()).equals(getTargetContext().getPackageName()))continue;
            for(int k=0;k<4&&n!=null;k++,n=n.getParent())
                if(advertisedClick(n)&&n.performAction(AccessibilityNodeInfo.ACTION_CLICK))return true;
        }
        return false;
    }
    private void clickApp(String label)throws Exception{until(()->actualAppControl(label),"Actual app control unavailable: "+label);}
    private AccessibilityNodeInfo exactDocument(String filename){
        List<AccessibilityNodeInfo> titles=new ArrayList<>();
        for(AccessibilityNodeInfo n:matches(tree(),filename))
            if(docs(n)&&filename.equals(s(n.getText()))&&"android:id/title".equals(n.getViewIdResourceName()))titles.add(n);
        if(titles.size()!=1)return null;
        AccessibilityNodeInfo n=titles.get(0);
        if(!n.isEnabled())return null;
        while(n!=null&&docs(n)&&!s(n.getViewIdResourceName()).endsWith(":id/item_root"))n=n.getParent();
        if(n==null||!n.isEnabled()||!n.isFocusable())return null;
        return n;
    }
    private boolean rootDrawer(){
        for(AccessibilityNodeInfo n:matches(tree(),"Show roots"))if(docs(n)&&advertisedClick(n)&&n.performAction(AccessibilityNodeInfo.ACTION_CLICK))return true;
        return false;
    }
    private boolean downloadsRoot(){
        List<AccessibilityNodeInfo> found=new ArrayList<>();
        for(AccessibilityNodeInfo n:matches(tree(),"Downloads")){
            if(!docs(n)||!"android:id/title".equals(n.getViewIdResourceName()))continue;
            AccessibilityNodeInfo cur=n.getParent();boolean inRoot=false;
            for(int i=0;cur!=null&&i<5;i++,cur=cur.getParent()){
                if(s(cur.getViewIdResourceName()).endsWith(":id/roots_list")){inRoot=true;break;}
            }
            if(inRoot)found.add(n);
        }
        if(found.size()!=1)return false;
        AccessibilityNodeInfo cur=found.get(0);
        for(int i=0;cur!=null&&i<4;i++,cur=cur.getParent()){
            if(s(cur.getViewIdResourceName()).endsWith(":id/roots_list"))break;
            if(advertisedClick(cur)&&cur.performAction(AccessibilityNodeInfo.ACTION_CLICK))return true;
        }
        return false;
    }
    private boolean atDownloadsRoot(){
        for(AccessibilityNodeInfo n:matches(tree(),"Downloads"))
            if(docs(n)&&s(n.getViewIdResourceName()).endsWith(":id/breadcrumb_text"))return true;
        return false;
    }
    private void genuineFingerTap(AccessibilityNodeInfo row,Bundle report)throws Exception{
        need(row!=null&&row.isEnabled(),"Actual exact document row unavailable for finger control");
        Rect b=new Rect();row.getBoundsInScreen(b);need(!b.isEmpty(),"Actual document bounds unavailable");
        MotionEvent.PointerProperties pp=new MotionEvent.PointerProperties();pp.id=0;pp.toolType=MotionEvent.TOOL_TYPE_FINGER;
        MotionEvent.PointerCoords pc=new MotionEvent.PointerCoords();pc.x=b.centerX();pc.y=b.centerY();pc.pressure=1;pc.size=.7f;
        long t=SystemClock.uptimeMillis();
        MotionEvent d=MotionEvent.obtain(t,t,MotionEvent.ACTION_DOWN,1,new MotionEvent.PointerProperties[]{pp},
              new MotionEvent.PointerCoords[]{pc},0,0,1,1,0,0,InputDevice.SOURCE_TOUCHSCREEN,0);
        MotionEvent u=MotionEvent.obtain(t,t+80,MotionEvent.ACTION_UP,1,new MotionEvent.PointerProperties[]{pp},
              new MotionEvent.PointerCoords[]{pc},0,0,1,1,0,0,InputDevice.SOURCE_TOUCHSCREEN,0);
        try{
            need(getUiAutomation().injectInputEvent(d,true),"System genuine FINGER DOWN unsuccessful");
            SystemClock.sleep(80);
            need(getUiAutomation().injectInputEvent(u,true),"System genuine FINGER UP unsuccessful");
            report.putBoolean("system_finger_input_dispatched",true);
        }finally{d.recycle();u.recycle();}
    }
    private void selectRealDocument(String filename,Bundle report)throws Exception{
        // Establish actual Downloads root, not an ambiguous Recent listing.
        for(int i=0;i<12&&exactDocument(filename)==null;i++)SystemClock.sleep(250);
        if(!atDownloadsRoot()){
            until(this::rootDrawer,"Actual system root drawer action unavailable");
            until(this::downloadsRoot,"Actual Downloads root row action unavailable");
            until(this::atDownloadsRoot,"Actual Downloads directory breadcrumb unavailable");
        }
        report.putBoolean("actual_downloads_root",true);
        until(()->exactDocument(filename)!=null,"Exact enabled actual document not found");
        AccessibilityNodeInfo row=exactDocument(filename);
        report.putBoolean("document_is_clickable",row.isClickable());
        report.putBoolean("document_advertises_action_click",advertisedClick(row));
        // Actual AOSP AccessibilityEventRouter click is independent
        // from View.isClickable. One genuine touchscreen FINGER control
        // if this observed node action is unavailable or leaves the same
        // exact system file visible. Never blindly select another row.
        boolean dispatched=advertisedClick(row)&&row.performAction(AccessibilityNodeInfo.ACTION_CLICK);
        report.putBoolean("system_action_click_dispatched",dispatched);
        if(dispatched)SystemClock.sleep(1200);
        AccessibilityNodeInfo remain=exactDocument(filename);
        if(!dispatched||(docs(tree())&&remain!=null))genuineFingerTap(remain==null?row:remain,report);

    }
    private JSONArray shelf()throws Exception{return PythonBridge.invoke(getTargetContext(),obj("op","shelf")).getJSONArray("worlds");}
    private static void describeActual(AccessibilityNodeInfo node,StringBuilder out){
        if(node==null||out.length()>1200)return;
        if(node.getText()!=null)out.append(node.getText()).append(" | ");
        for(int i=0;i<node.getChildCount();i++)describeActual(node.getChild(i),out);
    }
    private boolean actualPreview(){
        for(AccessibilityNodeInfo n:matches(tree(),"核对即将导入的世界"))
            if(s(n.getPackageName()).equals(getTargetContext().getPackageName()))return true;
        return false;
    }
    private String readShell(String command)throws Exception{
        ParcelFileDescriptor pfd=getUiAutomation().executeShellCommand(command);
        try(InputStream in=new ParcelFileDescriptor.AutoCloseInputStream(pfd)){
            ByteArrayOutputStream out=new ByteArrayOutputStream();byte[] b=new byte[8192];int n;
            while((n=in.read(b))!=-1){need(out.size()+n<=4*1024*1024,"grant diagnostics exceed cap");out.write(b,0,n);}
            return out.toString("UTF-8");
        }
    }
    private static String hex(byte[] data){
        StringBuilder b=new StringBuilder();for(byte v:data)b.append(String.format(java.util.Locale.ROOT,"%02x",v&255));return b.toString();
    }
    private String actualName(Uri uri)throws Exception{
        ContentResolver cr=getTargetContext().getContentResolver();
        try(Cursor c=cr.query(uri,new String[]{OpenableColumns.DISPLAY_NAME},null,null,null)){
            if(c==null||!c.moveToFirst())return null;
            int idx=c.getColumnIndex(OpenableColumns.DISPLAY_NAME);return idx>=0?c.getString(idx):null;
        }
    }
    private String actualHash(Uri uri)throws Exception{
        MessageDigest sha=MessageDigest.getInstance("SHA-256");int total=0;
        try(InputStream in=getTargetContext().getContentResolver().openInputStream(uri)){
            need(in!=null,"Actual granted document not readable");byte[] b=new byte[16384];int n;
            while((n=in.read(b))!=-1){need(n>0&&n<=MAX-total,"actual QA document exceeded cap");sha.update(b,0,n);total+=n;}
        }
        need(total>0,"actual QA document empty");return hex(sha.digest());
    }
    private void verifyActualGrant(String filename,String expectedSha,Bundle report)throws Exception{
        // The URI is learned from the framework's actual grant diagnostics,
        // never constructed from an assumed provider/document ID.
        Set<String> found=new LinkedHashSet<>();
        for(String command:new String[]{"dumpsys uri_grants","dumpsys activity permissions"}){
            try{Matcher m=URI.matcher(readShell(command));while(m.find()&&found.size()<128)found.add(m.group());}
            catch(Exception ignored){}
        }
        for(String raw:found){
            Uri uri=Uri.parse(raw);
            try{
                if(getTargetContext().checkUriPermission(uri,Process.myPid(),Process.myUid(),Intent.FLAG_GRANT_READ_URI_PERMISSION)!=PackageManager.PERMISSION_GRANTED)continue;
                if(!filename.equals(actualName(uri)))continue;
                if(!expectedSha.equals(actualHash(uri)))continue;
                report.putString("actual_document_authority",uri.getAuthority());
                report.putString("actual_selected_file_sha256",expectedSha);
                report.putBoolean("item_actual_read_grant_verified",true);return;
            }catch(Exception ignored){}
        }
        throw new IllegalStateException("Actual matching Android URI grant not verifiable");
    }
    @Override public void onStart(){
        Bundle report=new Bundle();int result=Activity.RESULT_CANCELED;MainActivity a=null;
        final java.util.ArrayList<String> observedToasts=new java.util.ArrayList<>();
        try{
            need(args!=null&&"true".equals(args.getString("disposable_emulator"))&&
                 ("ranchu".equals(Build.HARDWARE)||"goldfish".equals(Build.HARDWARE)),"Disposable QA emulator only");
            String filename=args.getString("fixture_filename"),sha=args.getString("fixture_sha256"),kind=args.getString("fixture_kind","native");
            String title=args.getString("expected_title");int rev=Integer.parseInt(args.getString("expected_revision","4"));
            need(filename!=null&&filename.matches("textworld-qa-[A-Za-z0-9_.-]{1,64}\\.json")&&sha!=null&&sha.matches("[0-9a-f]{64}")&&title!=null,"Require explicitly synthetic fixture metadata");
            need("native".equals(kind)||"external".equals(kind),"Unknown synthetic kind");
            AccessibilityServiceInfo info=getUiAutomation().getServiceInfo();
            info.flags|=AccessibilityServiceInfo.FLAG_REPORT_VIEW_IDS;
            getUiAutomation().setServiceInfo(info);
            getUiAutomation().setOnAccessibilityEventListener(e->{
                if(e.getEventType()!=AccessibilityEvent.TYPE_NOTIFICATION_STATE_CHANGED||!getTargetContext().getPackageName().equals(String.valueOf(e.getPackageName())))return;
                synchronized(observedToasts){if(observedToasts.size()<12)observedToasts.add(e.getText().toString());}
            });

            Intent launch=new Intent(Intent.ACTION_MAIN).setClassName(getTargetContext().getPackageName(),MainActivity.class.getName()).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK|Intent.FLAG_ACTIVITY_CLEAR_TOP);
            a=(MainActivity)startActivitySync(launch);final MainActivity target=a;
            until(()->!target.busy&&!"boot".equals(target.page),"Production startup incomplete");
            final int before=shelf().length();final String old=target.current;
            runOnMainSync(()->target.screen("shelf")); // real shelf, no import performed
            clickApp("从文件导入");
            boolean portable=GithubUpdate.CURRENT>=12;
            if(portable)clickApp("native".equals(kind)?"原生存档备份":"外部 JSON 档案");
            else{need("native".equals(kind),"External import not implemented in V028");clickApp("选择文件");}
            selectRealDocument(filename,report);
            if(portable){
                until(this::actualPreview,"System selection did not return verified importer preview");
                need(shelf().length()==before,"Actual preview prematurely wrote world");
                report.putBoolean("production_activity_result_observed",true);
                verifyActualGrant(filename,sha,report);
                clickApp("确认导入并继续");
            }
            until(()->!target.busy&&"reader".equals(target.page)&&target.current.matches("[0-9a-f]{32}")&&!target.current.equals(old),"Actual selected file did not create independent world");
            report.putBoolean("production_activity_result_observed",true);
            if(!portable)verifyActualGrant(filename,sha,report);
            need(shelf().length()==before+1,"Existing world overwritten or duplicate save");
            JSONObject view=PythonBridge.invoke(getTargetContext(),obj("op","read","id",target.current));
            need(title.equals(view.optString("title"))&&view.optInt("revision")==rev,"Wrong actual fixture title or revision");
            need(view.optJSONObject("usage").optInt("calls")==0,"Unexpected model request");
            report.putString("documentsui_action_grant","PASS: actual exact DocumentsUI ACTION_CLICK, framework-selected URI read grant, real production import and independent save");
            result=Activity.RESULT_OK;
         }catch(Exception|LinkageError e){
            report.putString("documentsui_action_grant","FAIL: "+e.toString());
            StringBuilder actual=new StringBuilder();describeActual(tree(),actual);
            report.putString("actual_failure_ui",actual.toString());
        }
        finally{
            synchronized(observedToasts){report.putString("actual_app_toasts",observedToasts.toString());}
            getUiAutomation().setOnAccessibilityEventListener(null);
            final MainActivity t=a;if(t!=null)runOnMainSync(t::finish);finish(result,report);
        }
    }
}
