package com.lumen.textworld;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Intent;
import android.os.Build;
import android.os.Bundle;
import android.os.SystemClock;
import android.view.View;
import android.view.ViewGroup;
import android.view.accessibility.AccessibilityNodeInfo;
import android.widget.Button;
import android.widget.EditText;
import android.widget.ProgressBar;
import org.json.JSONObject;
import java.lang.reflect.Field;
import java.util.concurrent.atomic.AtomicReference;
import static com.lumen.textworld.MainActivity.obj;

/** Test-only on a disposable, offline Android emulator: actual UI clicks,
 * real local preview and creation. Inspect pending native UI before the
 * real worker can post its completion (no artificial delay/percentages). */
public final class CreationLoadingInstrumentation extends Instrumentation {
    private boolean allowed;
    @Override public void onCreate(Bundle args){
        super.onCreate(args);
        allowed=args!=null&&"true".equals(args.getString("disposable_emulator"))
                &&("ranchu".equals(Build.HARDWARE)||"goldfish".equals(Build.HARDWARE));
        start();
    }
    private static void need(boolean condition,String message) {
        if(!condition)throw new IllegalStateException(message);
    }
    private static Object get(Object target,String name)throws Exception{
        Field field=target.getClass().getDeclaredField(name);field.setAccessible(true);return field.get(target);
    }
    private interface Check {void run()throws Exception;}
    private void main(Check check)throws Exception{
        AtomicReference<Exception> failure=new AtomicReference<>();
        runOnMainSync(()->{try{check.run();}catch(Exception e){failure.set(e);}});
        if(failure.get()!=null)throw failure.get();
    }
    private interface Condition {boolean ok()throws Exception;}
    private void until(Condition condition,String message)throws Exception{
        for(int attempt=0;attempt<90;attempt++){
            final boolean[] yes={false};main(()->yes[0]=condition.ok());
            if(yes[0])return;
            SystemClock.sleep(130);
        }
        throw new IllegalStateException(message);
    }
    private static Button button(View root,String text){
        if(root instanceof Button&&text.equals(((Button)root).getText().toString()))return (Button)root;
        if(root instanceof ViewGroup)for(int i=0;i<((ViewGroup)root).getChildCount();i++){
            Button child=button(((ViewGroup)root).getChildAt(i),text);if(child!=null)return child;
        }
        return null;
    }
    private static EditText editor(View root){
        if(root instanceof EditText)return (EditText)root;
        if(root instanceof ViewGroup)for(int i=0;i<((ViewGroup)root).getChildCount();i++){
            EditText child=editor(((ViewGroup)root).getChildAt(i));if(child!=null)return child;
        }
        return null;
    }
    private static void click(MainActivity activity,String name){
        Button b=button(activity.root,name);need(b!=null&&b.isEnabled(),"Missing enabled button "+name);b.performClick();
    }
    private static void loading(MainActivity a,Button submit,EditText retained,String expected)throws Exception{
        Object loading=get(a.create,"loading");need(loading!=null&&a.busy,"No real pending creation operation");
        ProgressBar spinner=(ProgressBar)get(loading,"spinner");View strip=(View)get(loading,"strip");
        need(spinner.isIndeterminate()&&strip.getParent()==a.dock,"Expected attached native indeterminate indicator");
        need(spinner.getVisibility()==View.VISIBLE,"Loading indicator hidden");
        need(!submit.isEnabled(),"Duplicate submission control still enabled");
        if(retained!=null){
            need(!retained.isEnabled(),"Editor still enabled during same draft request");
            need(expected.equals(retained.getText().toString()),"Pending request changed the draft");
        }
        Bundle draft=(Bundle)get(a.create,"draft");
        need("LoadingFixture".equals(draft.getString("title")),"Draft title changed during request");
    }
    private static boolean contains(AccessibilityNodeInfo node,String words){
        if(node==null)return false;
        CharSequence text=node.getText(),desc=node.getContentDescription();
        if((text!=null&&text.toString().contains(words))||(desc!=null&&desc.toString().contains(words)))return true;
        for(int i=0;i<node.getChildCount();i++){
            AccessibilityNodeInfo child=node.getChild(i);
            if(contains(child,words))return true;
        }
        return false;
    }
    private void waitSheet(String title,String warning,String confirm)throws Exception{
        for(int attempt=0;attempt<25;attempt++){
            AccessibilityNodeInfo root=getUiAutomation().getRootInActiveWindow();
            if(contains(root,title)&&contains(root,warning)&&contains(root,confirm)&&contains(root,"取消"))return;
            SystemClock.sleep(200);
        }
        throw new IllegalStateException("Expected actual confirmation sheet: "+title);
    }
    @Override public void onStart(){
        Bundle result=new Bundle();int status=Activity.RESULT_CANCELED;MainActivity activity=null;
        try{
            need(allowed,"Not a disposable AOSP emulator");
            Intent launch=new Intent(Intent.ACTION_MAIN).setClassName(getTargetContext().getPackageName(),MainActivity.class.getName())
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK|Intent.FLAG_ACTIVITY_CLEAR_TOP);
            activity=(MainActivity)startActivitySync(launch);
            final MainActivity a=activity;
            until(()->!a.busy&&a.catalog!=null&&!"boot".equals(a.page),"Initial offline catalog not ready");
            main(()->need(!a.useApi,"QA instance must be offline; no real model request"));
            int before=PythonBridge.invoke(getTargetContext(),obj("op","shelf")).getJSONArray("worlds").length();
            main(()->{
                a.screen("create");
                EditText title=editor(a.body);need(title!=null,"Missing actual title input");
                title.setText("LoadingFixture");click(a,"下一步 · 角色设定");
                EditText name=editor(a.body);need(name!=null,"Missing actual role input");
                name.setText("FixturePlayer");
                Button submit=button(a.root,"预览开篇");need(submit!=null,"Missing real preview button");
                submit.performClick();
                loading(a,submit,name,"FixturePlayer");
                // Explicitly attempt repeat event while same actual task is pending.
                submit.performClick();
                need(a.busy,"Repeated tap changed pending lifecycle");
            });
            until(()->!a.busy&&get(a.create,"loading")==null&&button(a.root,"确认进入")!=null,"Actual preview not completed");
            need(PythonBridge.invoke(getTargetContext(),obj("op","shelf")).getJSONArray("worlds").length()==before,"Preview created a save");
            main(()->{
                Button confirm=button(a.root,"确认进入");
                need(confirm!=null&&confirm.isEnabled(),"No valid confirmation after real preview");
                confirm.performClick();loading(a,confirm,null,"");confirm.performClick();
            });
            until(()->!a.busy&&"reader".equals(a.page)&&a.view!=null&&get(a.create,"loading")==null,"Actual new world not opened");
            JSONObject shelf=PythonBridge.invoke(getTargetContext(),obj("op","shelf"));
            need(shelf.getJSONArray("worlds").length()==before+1,"Duplicate or missing real save");
            need(a.current.matches("[0-9a-f]{32}"),"Actual world ID required");
            need(PythonBridge.invoke(getTargetContext(),obj("op","read","id",a.current)).getJSONObject("usage").getInt("calls")==0,"Paid API result forbidden in QA");
            // These are actual themed bottom dialogs through the production entry
            // methods. Cancel without choosing/replacing any external document.
            main(a::startExport);
            waitSheet("导出完整世界备份","人物私密信息","选择位置");
            sendKeyDownUpSync(android.view.KeyEvent.KEYCODE_BACK);SystemClock.sleep(250);
            main(()->need(a.pendingBackupWorld.isEmpty(),"Cancel started a backup request"));
            main(a::startImport);
            waitSheet("导入与接续","不会覆盖现有世界","原生存档备份");
            sendKeyDownUpSync(android.view.KeyEvent.KEYCODE_BACK);SystemClock.sleep(250);
            need(PythonBridge.invoke(getTargetContext(),obj("op","shelf")).getJSONArray("worlds").length()==before+1,"Cancel changed real save list");
            result.putString("creation_transfer","PASS: actual Android local preview/create, indeterminate pending indicator, retained disabled form, repeated-press blocked, exactly one save, actual import/export confirmation dialogs, cancel preserves files. No paid API or synthetic provider.");
            status=Activity.RESULT_OK;
        }catch(Exception|LinkageError e){
            result.putString("creation_transfer","FAIL: "+(e.getMessage()==null?e.getClass().getSimpleName():e.getMessage()));
        }finally{
            final MainActivity a=activity;
            if(a!=null)runOnMainSync(a::finish);
            finish(status,result);
        }
    }
}
