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
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import static com.lumen.textworld.MainActivity.obj;

/** Actual synthetic M9 V3 setup + genuine native summon UI interactions.
 * This test establishes real Android receipt/actor card and read-only rule UI,
 * not online NPC quality or production user's own archive. */
public final class V030SummonInstrumentation extends Instrumentation{
    private boolean allowed;
    @Override public void onCreate(Bundle args){super.onCreate(args);
        allowed=args!=null&&"true".equals(args.getString("disposable_emulator"))&&("ranchu".equals(Build.HARDWARE)||"goldfish".equals(Build.HARDWARE));start();}
    private static void need(boolean x,String why){if(!x)throw new IllegalStateException(why);}
    private interface Test{boolean ok()throws Exception;}
    private void until(Test t,String why)throws Exception{for(int i=0;i<150;i++){if(t.ok())return;SystemClock.sleep(120);}throw new IllegalStateException(why);}
    private static AccessibilityNodeInfo find(AccessibilityNodeInfo r,String text){
        if(r==null)return null;CharSequence a=r.getText(),b=r.getContentDescription();
        if(r.isVisibleToUser()&&(text.contentEquals(a==null?"":a)||text.contentEquals(b==null?"":b)))return r;
        for(int i=0;i<r.getChildCount();i++){AccessibilityNodeInfo n=find(r.getChild(i),text);if(n!=null)return n;}return null;
    }
    private static AccessibilityNodeInfo scrolling(AccessibilityNodeInfo r){
        if(r==null)return null;
        if(r.isVisibleToUser()&&r.isScrollable()&&(r.getActions()&AccessibilityNodeInfo.ACTION_SCROLL_FORWARD)!=0)return r;
        for(int i=0;i<r.getChildCount();i++){AccessibilityNodeInfo n=scrolling(r.getChild(i));if(n!=null)return n;}return null;
    }
    private void click(String text,boolean scroll)throws Exception{
        for(int i=0;i<75;i++){
            AccessibilityNodeInfo root=getUiAutomation().getRootInActiveWindow(),n=find(root,text);
            if(n!=null&&n.isEnabled()){
                while(n!=null&&!n.isClickable())n=n.getParent();
                if(n!=null&&n.performAction(AccessibilityNodeInfo.ACTION_CLICK))return;
            }
            if(scroll&&i>3&&i%4==0){AccessibilityNodeInfo s=scrolling(root);if(s!=null)s.performAction(AccessibilityNodeInfo.ACTION_SCROLL_FORWARD);}
            SystemClock.sleep(160);
        }throw new IllegalStateException("Actual UI click unavailable: "+text);
    }
    private JSONObject q(JSONObject data)throws Exception{return PythonBridge.invoke(getTargetContext(),data);}
    private static JSONObject balance(JSONObject view)throws Exception{return view.getJSONObject("domain").getJSONObject("balances").getJSONObject("contribution");}
    private String setup()throws Exception{
        byte[] bytes;
        try(InputStream in=getContext().getAssets().open("qa-actor-spawn.json");ByteArrayOutputStream out=new ByteArrayOutputStream()){
            byte[] b=new byte[8192];int n;while((n=in.read(b))!=-1)out.write(b,0,n);bytes=out.toByteArray();
        }
        StringBuilder hash=new StringBuilder();for(byte v:MessageDigest.getInstance("SHA-256").digest(bytes))hash.append(String.format(java.util.Locale.ROOT,"%02x",v&255));
        JSONObject p=q(obj("op","portable_preview","kind","external_json","content",new String(bytes,StandardCharsets.UTF_8),"format","json","source_digest",hash.toString(),"online",false));
        need(p.optBoolean("can_confirm"),"Synthetic real world validation failed");
        return q(obj("op","portable_confirm","token",p.getString("token"),"source_digest",p.getString("source_digest"),"confirmed",true,"mode","ultra")).getString("id");
    }
    @Override public void onStart(){
        MainActivity a=null;Bundle result=new Bundle();int status=Activity.RESULT_CANCELED;
        try{
            need(allowed,"Disposable emulator required");
            Intent launch=new Intent(Intent.ACTION_MAIN).setClassName(getTargetContext().getPackageName(),MainActivity.class.getName()).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK|Intent.FLAG_ACTIVITY_CLEAR_TOP);
            a=(MainActivity)startActivitySync(launch);final MainActivity target=a;
            until(()->!target.busy&&!"boot".equals(target.page),"Actual app not initialized");
            need(!target.useApi,"Offline synthetic run only");
            String id=setup();JSONObject before=q(obj("op","read","id",id));long rev=before.getLong("revision");
            need(balance(before).getLong("amount")==10,"Expected actual initial contribution balance");
            need(before.getJSONObject("actor_card_refs").length()<=before.getJSONArray("people").length(),"Invalid initial scoped card mapping");
            runOnMainSync(()->target.open(id));
            until(()->!target.busy&&id.equals(target.current)&&"reader".equals(target.page),"Fixture not opened in real user interface");
            click("系统",false);
            click("核对一次到达",true);
            until(()->find(getUiAutomation().getRootInActiveWindow(),"确认一次真实到达")!=null,"Actual confirmation sheet missing");
            need(q(obj("op","read","id",id)).getLong("revision")==rev,"Preview changed ledger");
            sendKeyDownUpSync(android.view.KeyEvent.KEYCODE_BACK);
            click("核对一次到达",true);
            click("确认到达",false);
            until(()->find(getUiAutomation().getRootInActiveWindow(),"实际到达")!=null,"Actual immutable receipt card missing");
            JSONObject after=q(obj("op","read","id",id));
            need(after.getLong("revision")==rev+1&&balance(after).getLong("amount")==7,"Actual finite debit or world revision mismatch");
            JSONArray receipts=after.getJSONObject("domain").getJSONArray("receipts");
            JSONObject spawn=receipts.getJSONObject(receipts.length()-1).getJSONObject("spawned");
            String actor=spawn.getString("actor_id"),card=after.getJSONObject("actor_card_refs").getString(actor);
            need(actor.startsWith("spawn_")&&"合成来客".equals(spawn.getString("name"))&&card.startsWith("character:"),"Actual new actor/receipt card mapping missing");
            click("关闭",false);
            click("核对与配置领域规则",true);
            until(()->find(getUiAutomation().getRootInActiveWindow(),"规则设置")!=null&&find(getUiAutomation().getRootInActiveWindow(),"新增作者规则")!=null,"Read-only rule sheet not shown");
            need(q(obj("op","read","id",id)).getLong("revision")==rev+1,"Opening author preview modified ledger");
            need(q(obj("op","usage")).getInt("calls")==0,"Unexpected paid model");
            result.putString("v030_summon","PASS: actual M9 synthetic setup, native preview and cancellation, explicit confirmed finite summon, exact paid-in-world balance change, actual dynamic actor card, no fake arrival, rule settings inspection (no commit by opening) and zero API calls.");
            status=Activity.RESULT_OK;
        }catch(Exception|LinkageError e){result.putString("v030_summon","FAIL: "+e.getMessage());}
        finally{final MainActivity x=a;if(x!=null)runOnMainSync(x::finish);finish(status,result);}
    }
}
