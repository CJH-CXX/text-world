package com.lumen.textworld;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Process;
import android.os.SystemClock;
import android.provider.DocumentsContract;
import android.view.accessibility.AccessibilityNodeInfo;
import org.json.JSONObject;
import org.json.JSONArray;
import java.util.concurrent.atomic.AtomicReference;
import static com.lumen.textworld.MainActivity.obj;

/** Disposable emulator-only test. Real Android activity result and provider
 * grant from a separate QA picker Activity, read by the production app.
 * This does not test or claim a successful DocumentsUI Downloads selection. */
public final class QaActivityResultInstrumentation extends Instrumentation {
    private boolean allowed;
    @Override public void onCreate(Bundle args){
        super.onCreate(args);
        allowed=args!=null&&"true".equals(args.getString("disposable_emulator"))
                    &&("ranchu".equals(Build.HARDWARE)||"goldfish".equals(Build.HARDWARE));
        start();
    }
    private static void need(boolean yes,String why){if(!yes)throw new IllegalStateException(why);}
    private interface Check{void run()throws Exception;}
    private interface Condition{boolean test()throws Exception;}
    private void main(Check c)throws Exception{
        AtomicReference<Exception> e=new AtomicReference<>();
        runOnMainSync(()->{try{c.run();}catch(Exception x){e.set(x);}});
        if(e.get()!=null)throw e.get();
    }
    private void until(Condition c,String why)throws Exception{
        for(int i=0;i<150;i++){if(c.test())return;SystemClock.sleep(130);}
        throw new IllegalStateException(why);
    }
    private static AccessibilityNodeInfo exact(AccessibilityNodeInfo n,String label){
        if(n==null)return null;
        CharSequence t=n.getText(),d=n.getContentDescription();
        if(label.equalsIgnoreCase(t==null?"":t.toString())||label.equalsIgnoreCase(d==null?"":d.toString()))return n;
        for(int i=0;i<n.getChildCount();i++){
            AccessibilityNodeInfo x=exact(n.getChild(i),label);if(x!=null)return x;
        }return null;
    }
    private static void visible(AccessibilityNodeInfo n,StringBuilder out){
        if(n==null||out.length()>800)return;
        CharSequence text=n.getText(),desc=n.getContentDescription();
        if(text!=null&&text.length()>0)out.append(text).append(" | ");
        if(desc!=null&&desc.length()>0)out.append(desc).append(" | ");
        for(int i=0;i<n.getChildCount();i++)visible(n.getChild(i),out);
    }
    private void click(String label)throws Exception{
        for(int i=0;i<150;i++){
            AccessibilityNodeInfo n=exact(getUiAutomation().getRootInActiveWindow(),label);
            if(n!=null&&n.isEnabled()){
                AccessibilityNodeInfo clickable=n;
                while(clickable!=null&&!clickable.isClickable())clickable=clickable.getParent();
                if(clickable!=null&&clickable.performAction(AccessibilityNodeInfo.ACTION_CLICK))return;
            }
            SystemClock.sleep(130);
        }
        AccessibilityNodeInfo root=getUiAutomation().getRootInActiveWindow();
        StringBuilder observed=new StringBuilder();
        visible(root,observed);
        throw new IllegalStateException("Actual clickable UI missing: "+label+"; foreground="+(root==null?"null":root.getPackageName())+"; visible="+observed);

    }
    private JSONArray shelf()throws Exception{return PythonBridge.invoke(getTargetContext(),obj("op","shelf")).getJSONArray("worlds");}
    private void runFixture(MainActivity a,String variant,int request,boolean preview,String title)throws Exception{
        final int count=shelf().length();
        final String old=a.current;
        main(()->{
            need(!a.busy&&!a.useApi,"Synthetic instance must be idle/offline");
            // Actual external Activity start/return -- do not invoke callbacks.
            Intent pick=new Intent("com.lumen.textworld.qafixture.QA_PICK")
                .setClassName("com.lumen.textworld.qafixture","com.lumen.textworld.QaFixturePickerActivity")
                .putExtra("variant",variant);
            a.startActivityForResult(pick,request);
        });
        click("Select synthetic "+variant+" document");
        if(preview){
            until(()->exact(getUiAutomation().getRootInActiveWindow(),"核对即将导入的世界")!=null,
                  "Real selected content URI did not generate verified preview");
            need(shelf().length()==count,"Preview prematurely committed");
            click("确认导入并继续");
        }
        until(()->!a.busy&&"reader".equals(a.page)&&a.current.matches("[0-9a-f]{32}")&&!a.current.equals(old),
            "Returned URI did not create and open an independent world");
        JSONArray after=shelf();
        need(after.length()==count+1,"Import did not preserve existing independent worlds");
        final String fresh=a.current;JSONObject view=PythonBridge.invoke(getTargetContext(),obj("op","read","id",fresh));
        need(title.equals(view.optString("title")),"Wrong actual imported title");
        Uri uri=DocumentsContract.buildDocumentUri("com.lumen.textworld.qafixture.documents",variant);
        need(getTargetContext().checkUriPermission(uri,Process.myPid(),Process.myUid(),Intent.FLAG_GRANT_READ_URI_PERMISSION)
            ==PackageManager.PERMISSION_GRANTED,"Actual Android URI permission missing");
        if("native-qa".equals(variant))need(view.optInt("revision")==4,"Actual old ledger replay revision changed");
        else{
            need(view.optBoolean("portable_world"),"External file not imported as portable");
            JSONObject history=PythonBridge.invoke(getTargetContext(),obj("op","portable_history","id",fresh,"offset",0,"limit",20));
            need(history.toString().contains("这是合成档案的原文句子。此段必须逐字保留。"),"Exact original chapter not available");
        }
        need(view.getJSONObject("usage").optInt("calls")==0,"Unexpected model call in QA");
    }
    private void runShared(MainActivity a,String variant)throws Exception{
        final int count=shelf().length();final String old=a.current;
        Uri uri=DocumentsContract.buildDocumentUri("com.lumen.textworld.qafixture.documents",variant);
        need(getTargetContext().checkUriPermission(uri,Process.myPid(),Process.myUid(),Intent.FLAG_GRANT_READ_URI_PERMISSION)
             !=PackageManager.PERMISSION_GRANTED,"Share control unexpectedly already has permission");
        main(()->a.startActivity(new Intent("com.lumen.textworld.qafixture.QA_SHARE")
                 .setClassName("com.lumen.textworld.qafixture","com.lumen.textworld.QaFixturePickerActivity")
                 .putExtra("variant",variant)));
        click("Share synthetic "+variant+" document");
        until(()->exact(getUiAutomation().getRootInActiveWindow(),"导入已分享文档")!=null,"Actual file-share source sheet absent");
        need(shelf().length()==count,"Share gateway implicitly created a world");
        need(getTargetContext().checkUriPermission(uri,Process.myPid(),Process.myUid(),Intent.FLAG_GRANT_READ_URI_PERMISSION)
             ==PackageManager.PERMISSION_GRANTED,"Framework transfer did not preserve actual read URI grant");
        click("外部 JSON 档案，核对已分享文档");
        until(()->exact(getUiAutomation().getRootInActiveWindow(),"核对即将导入的世界")!=null,"Actual shared document preview missing");
        need(shelf().length()==count,"Preview implicitly committed");
        click("确认导入并继续");
        until(()->!a.busy&&"reader".equals(a.page)&&a.current.matches("[0-9a-f]{32}")&&!a.current.equals(old),"Shared document did not produce independent save");
        need(shelf().length()==count+1,"Shared import replaced or duplicated a save");
        JSONObject view=PythonBridge.invoke(getTargetContext(),obj("op","read","id",a.current));
        need("V029合成导入验收".equals(view.optString("title"))&&view.optInt("revision")==2&&view.optBoolean("portable_world"),"Shared file exact title/revision mismatch");
        JSONObject history=PythonBridge.invoke(getTargetContext(),obj("op","portable_history","id",a.current,"offset",0,"limit",20));
        need(history.toString().contains("这是合成档案的原文句子。此段必须逐字保留。"),"Shared file original chapter changed");
        need(view.getJSONObject("usage").optInt("calls")==0,"Share test unexpectedly called paid model");
    }
    @Override public void onStart(){
        MainActivity a=null;Bundle report=new Bundle();int code=Activity.RESULT_CANCELED;
        try{
            need(allowed,"Disposable emulator required");
            Intent app=new Intent(Intent.ACTION_MAIN).setClassName(getTargetContext().getPackageName(),MainActivity.class.getName())
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK|Intent.FLAG_ACTIVITY_CLEAR_TOP);
            a=(MainActivity)startActivitySync(app);final MainActivity target=a;
            until(()->!target.busy&&!"boot".equals(target.page),"Actual app initialization incomplete");
            boolean portable=GithubUpdate.CURRENT>=12;
            runFixture(a,"native-qa",portable?1431:GameBackup.OPEN,portable,"旧系统存档");
            if(portable)runFixture(a,"external-qa",1432,true,"V029合成导入验收");
            if(GithubUpdate.CURRENT>=13){
                runShared(a,"share-send-qa");
                runShared(a,"share-view-qa");
                report.putString("real_share_view_grant","PASS: separate companion SEND and VIEW, real non-preexisting individual content grants via production gateway, no write before preview/confirm, exact archive/title/revision/new IDs.");
            }

            report.putString("real_uri_grant","PASS: real external QA Activity selection, Android framework result and content URI grant; production ContentResolver + native replay"+(portable?" + external preview/explicit confirm + exact archive":"")+", independent world. Does NOT establish Downloads/DocumentsUI selection.");
            code=Activity.RESULT_OK;
        }catch(Exception|LinkageError e){report.putString("real_uri_grant","FAIL: "+e.getMessage());}
        finally{final MainActivity x=a;if(x!=null)runOnMainSync(x::finish);finish(code,report);}
    }
}
