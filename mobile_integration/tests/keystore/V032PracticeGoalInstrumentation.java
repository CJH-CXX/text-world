package com.lumen.textworld;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Intent;
import android.os.Build;
import android.os.Bundle;
import android.os.SystemClock;
import android.view.accessibility.AccessibilityNodeInfo;
import org.json.JSONObject;
import org.json.JSONArray;
import java.io.InputStream;
import java.io.ByteArrayOutputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.atomic.AtomicBoolean;
import static com.lumen.textworld.MainActivity.obj;

/** Real Android visible stage confirmation and packaged JNI on disposable
 * synthetic native backups. Stream cancel/resume is separately host-proven. */
public final class V032PracticeGoalInstrumentation extends Instrumentation {
    private boolean allowed;private String phase="boot";
    @Override public void onCreate(Bundle args){
        super.onCreate(args);allowed=args!=null&&"true".equals(args.getString("disposable_emulator"))&&
            ("ranchu".equals(Build.HARDWARE)||"goldfish".equals(Build.HARDWARE));start();
    }
    private static void need(boolean ok,String why){if(!ok)throw new IllegalStateException(why);}
    private interface Check{boolean ok()throws Exception;}
    private void until(Check check,String why)throws Exception{for(int i=0;i<300;i++){if(check.ok())return;SystemClock.sleep(100);}throw new IllegalStateException(why);}
    private static String text(CharSequence c){return c==null?"":c.toString();}
    private static String title(AccessibilityNodeInfo n){String a=text(n.getText());return a.isEmpty()?text(n.getContentDescription()):a;}
    private static void nodes(AccessibilityNodeInfo n,List<AccessibilityNodeInfo> list){if(n==null)return;list.add(n);for(int i=0;i<n.getChildCount();i++)nodes(n.getChild(i),list);}
    private List<AccessibilityNodeInfo> active(){List<AccessibilityNodeInfo> a=new ArrayList<>();nodes(getUiAutomation().getRootInActiveWindow(),a);return a;}
    private static boolean match(AccessibilityNodeInfo n,String s,boolean prefix){return n.isVisibleToUser()&&(prefix?title(n).startsWith(s):title(n).equals(s));}
    private static boolean perform(AccessibilityNodeInfo n){
        while(n!=null){if(n.isVisibleToUser()&&n.isEnabled()&&n.isClickable()&&n.performAction(AccessibilityNodeInfo.ACTION_CLICK))return true;n=n.getParent();}
        return false;
    }
    private static boolean scroll(List<AccessibilityNodeInfo> nodes,boolean down){
        int action=down?AccessibilityNodeInfo.ACTION_SCROLL_FORWARD:AccessibilityNodeInfo.ACTION_SCROLL_BACKWARD;
        for(int i=nodes.size()-1;i>=0;i--){
            AccessibilityNodeInfo n=nodes.get(i);if(n.isVisibleToUser()&&n.isScrollable()&&(n.getActions()&action)!=0&&n.performAction(action))return true;
        }return false;
    }
    private void find(String label,boolean prefix,boolean click,boolean scrolling)throws Exception{
        for(int i=0;i<140;i++){
            List<AccessibilityNodeInfo> rows=active();
            for(AccessibilityNodeInfo n:rows)if(match(n,label,prefix)&&(!click||perform(n)))return;
            if(scrolling&&i>3&&i%4==0)scroll(rows,(i/28)%2==0);
            SystemClock.sleep(130);
        }throw new IllegalStateException("Actual visible control missing: "+label);
    }
    private void click(String label,boolean prefix,boolean scrolling)throws Exception{find(label,prefix,true,scrolling);}
    private void see(String label,boolean prefix,boolean scrolling)throws Exception{find(label,prefix,false,scrolling);}
    private boolean ui(Check check)throws Exception{
        AtomicBoolean answer=new AtomicBoolean();final Exception[] error={null};
        runOnMainSync(()->{try{answer.set(check.ok());}catch(Exception e){error[0]=e;}});
        if(error[0]!=null)throw error[0];return answer.get();
    }
    private JSONObject q(JSONObject data)throws Exception{return PythonBridge.invoke(getTargetContext(),data);}
    private JSONObject read(String id)throws Exception{return q(obj("op","read","id",id));}
    private String nativeWorld(String name)throws Exception{
        byte[] bytes;
        try(InputStream in=getContext().getAssets().open("qa-v032-"+name+".json");ByteArrayOutputStream out=new ByteArrayOutputStream()){
            byte[] b=new byte[8192];int n;while((n=in.read(b))!=-1)out.write(b,0,n);bytes=out.toByteArray();
        }
        return q(obj("op","backup_import","content",new String(bytes,StandardCharsets.UTF_8))).getString("id");
    }
    private static long revision(JSONObject r)throws Exception{return r.getLong("revision");}
    private static JSONObject stage(JSONObject r)throws Exception{
        JSONArray rows=r.getJSONArray("practice_goals");need(rows.length()==1,"Expected one actual player-owned course");return rows.getJSONObject(0);
    }
    private static long stock(JSONObject r,String label)throws Exception{
        JSONArray rows=r.getJSONObject("panel").getJSONArray("panels");
        for(int i=0;i<rows.length();i++){
            JSONObject group=rows.getJSONObject(i);if(!"inventory".equals(group.optString("id")))continue;
            JSONArray contents=group.getJSONArray("rows");
            for(int j=0;j<contents.length();j++){JSONObject row=contents.getJSONObject(j);if(label.equals(row.optString("label")))return row.getLong("value");}
        }return 0; // absent actual ordinary inventory entry; no private NPC wallet.
    }
    private void open(MainActivity a,String id)throws Exception{
        runOnMainSync(()->a.open(id));until(()->ui(()->!a.busy&&id.equals(a.current)&&"reader".equals(a.page)),"Actual world didn't open");
    }
    private void unchanged(String id,JSONObject prior,String material)throws Exception{
        JSONObject fresh=read(id);
        need(revision(fresh)==revision(prior)&&stock(fresh,material)==stock(prior,material)&&
            stage(fresh).toString().equals(stage(prior).toString()),"Preview or dismissal mutated real state");
    }
    private JSONObject settled(MainActivity a,String id,long before)throws Exception{
        until(()->ui(()->!a.busy&&id.equals(a.current)&&a.view.optLong("revision")>before),"Stage failed to apply actual new batch");
        JSONObject now=read(id);need(now.getJSONObject("advance").getBoolean("committed")&&revision(now)>before,"Actual committed stage receipt missing");
        return now;
    }
    @Override public void onStart(){
        Bundle report=new Bundle();int code=Activity.RESULT_CANCELED;
        try{
            need(allowed,"Disposable emulator only");
            Intent launch=new Intent(Intent.ACTION_MAIN).setClassName(getTargetContext().getPackageName(),MainActivity.class.getName()).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK|Intent.FLAG_ACTIVITY_CLEAR_TOP);
            MainActivity a=(MainActivity)startActivitySync(launch);
            until(()->ui(()->!a.busy&&!"boot".equals(a.page)),"App not initialized");
            need(ui(()->!a.useApi),"Offline synthetic QA only");
            long calls=q(obj("op","usage")).getLong("calls");
            phase="actual paid resume preview";
            String paid=nativeWorld("paid");JSONObject before=read(paid),goal=stage(before);
            need(goal.getBoolean("already_paid_session")&&goal.getInt("max_new_sessions")==1&&stock(before,"药草")==3,"Initial actual paid course mismatch");
            open(a,paid);
            click("继续已支付修习",true,true);see("确认继续已付修习",false,false);
            see("已支付修习：剩余 60 分钟",true,true);see("最多新开始 1 次修习",true,true);see("修习课时最多 120 分钟",true,true);
            unchanged(paid,before,"药草");click("取消",false,false);unchanged(paid,before,"药草");
            report.putString("preview_no_debit","true");
            phase="actual paid resume";
            click("继续已支付修习",true,true);see("确认继续已付修习",false,false);unchanged(paid,before,"药草");click("确认继续",false,false);
            JSONObject after=settled(a,paid,revision(before));JSONObject progress=after.getJSONObject("advance").getJSONObject("practice_goal");
            need(progress.getBoolean("already_paid_session")&&progress.getInt("new_sessions")==1&&progress.getInt("current")==400&&stock(after,"药草")==2,"Actual paid resume duplicated spend or wrong goal");
            see("阶段修习 · 药草辨识与处置：400 / 400",true,true);
            open(a,paid);need(revision(read(paid))==revision(after)&&stock(read(paid),"药草")==2,"Reopen automatically spent again");
            report.putString("paid_resume_without_repeat","true");

            phase="science skill labels";
            String sci=nativeWorld("sci");JSONObject sciBefore=read(sci);need(stage(sciBefore).getString("label").equals("修理知识"),"Actual sci-fi goal");
            open(a,sci);click("继续已支付修习",true,true);see("修理知识",true,true);
            see("最多新开始 1 次修习；新增材料最多：零件 × 1",true,true);
            click("取消",false,false);unchanged(sci,sciBefore,"零件");
            report.putString("science_actual_skill","true");

            phase="actual imminent event boundary";
            String event=nativeWorld("event");JSONObject evt=read(event);need(!stage(evt).getBoolean("already_paid_session")&&stock(evt,"药草")==4,"Actual event fixture mismatch");
            open(a,event);click("阶段目标 ·",true,true);see("确认阶段修习",false,false);unchanged(event,evt,"药草");
            click("确认开始",false,false);JSONObject paused=settled(a,event,revision(evt));JSONObject ad=paused.getJSONObject("advance");
            need("new_event".equals(ad.getString("stop_reason"))&&ad.getJSONObject("practice_goal").getInt("new_sessions")==0&&stock(paused,"药草")==4,"Actual event boundary should not spend");
            see("阶段修习 · 药草辨识与处置：180 / 400，出现新事件",true,true);
            need(revision(read(event))==revision(paused),"Automatic continuation after new event");
            report.putString("new_event_before_spend","true");

            phase="ordinary world absence";
            String urban=nativeWorld("urban");JSONObject urbanRead=read(urban);need(urbanRead.getJSONArray("practice_goals").length()==0,"Unsupported world has fake goal");
            open(a,urban);for(int i=0;i<20;i++){
                List<AccessibilityNodeInfo> list=active();
                for(AccessibilityNodeInfo n:list)if(n.isVisibleToUser())need(!title(n).startsWith("阶段目标 ·")&&!title(n).startsWith("继续已支付修习"),"Unsupported world displayed goal");
                if(!scroll(list,true))break;SystemClock.sleep(140);
            }
            need(revision(read(urban))==revision(urbanRead)&&q(obj("op","usage")).getLong("calls")==calls,"Ordinary read advanced world or issued model request");
            report.putString("ordinary_no_fabricated_goal","true");
            report.putString("status","PASS actual JNI and Android controls; host stream cancellation covered separately");code=Activity.RESULT_OK;
        }catch(Throwable failure){
            report.putString("phase",phase);report.putString("failure",String.valueOf(failure));
            try{
                StringBuilder b=new StringBuilder();for(AccessibilityNodeInfo n:active())if(n.isVisibleToUser()&&!title(n).isEmpty()){
                    if(b.length()>4000)break;b.append(title(n)).append('\n');
                }report.putString("visible_synthetic_controls",b.toString());
            }catch(Throwable ignored){}
        }
        finish(code,report);
    }
}
