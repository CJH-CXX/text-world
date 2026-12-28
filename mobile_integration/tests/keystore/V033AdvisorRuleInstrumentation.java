package com.lumen.textworld;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Intent;
import android.os.Build;
import android.os.Bundle;
import android.os.SystemClock;
import android.accessibilityservice.AccessibilityServiceInfo;
import android.view.accessibility.AccessibilityNodeInfo;
import android.view.accessibility.AccessibilityWindowInfo;
import org.json.JSONObject;
import org.json.JSONArray;
import java.io.InputStream;
import java.io.ByteArrayOutputStream;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.atomic.AtomicBoolean;
import static com.lumen.textworld.MainActivity.obj;

/** Genuine Android visible author-rule input, local preview, explicit second
 * confirmation and real packaged JNI with a synthetic external world.
 * No actual provider request; explicit segmentation authorization/cancel only. */
public final class V033AdvisorRuleInstrumentation extends Instrumentation {
    private boolean allowed;private String stage="boot";
    @Override public void onCreate(Bundle args){super.onCreate(args);
        allowed=args!=null&&"true".equals(args.getString("disposable_emulator"))&&("ranchu".equals(Build.HARDWARE)||"goldfish".equals(Build.HARDWARE));start();}
    private static void need(boolean b,String why){if(!b)throw new IllegalStateException(why);}
    private interface Check{boolean ok()throws Exception;}
    private void until(Check check,String why)throws Exception{for(int i=0;i<300;i++){if(check.ok())return;SystemClock.sleep(120);}throw new IllegalStateException(why);}
    private static String t(CharSequence s){return s==null?"":s.toString();}
    private static String title(AccessibilityNodeInfo n){String s=t(n.getText());return s.isEmpty()?t(n.getContentDescription()):s;}
    private static void nodes(AccessibilityNodeInfo n,List<AccessibilityNodeInfo> out){if(n==null)return;out.add(n);for(int i=0;i<n.getChildCount();i++)nodes(n.getChild(i),out);}
    private List<AccessibilityNodeInfo> active(){
        AccessibilityNodeInfo root=getUiAutomation().getRootInActiveWindow();String pkg=getTargetContext().getPackageName();
        if(root==null||!pkg.equals(t(root.getPackageName()))){
            int layer=-1;for(AccessibilityWindowInfo w:getUiAutomation().getWindows()){
                AccessibilityNodeInfo r=w.getRoot();if(r!=null&&pkg.equals(t(r.getPackageName()))&&w.getLayer()>layer){root=r;layer=w.getLayer();}
            }
        }
        List<AccessibilityNodeInfo> out=new ArrayList<>();nodes(root,out);return out;
    }
    private static boolean match(AccessibilityNodeInfo n,String s,boolean prefix){return n.isVisibleToUser()&&(prefix?title(n).startsWith(s):s.equals(title(n)));}
    private static boolean clickNode(AccessibilityNodeInfo n){
        while(n!=null){if(n.isVisibleToUser()&&n.isEnabled()&&n.isClickable()&&n.performAction(AccessibilityNodeInfo.ACTION_CLICK))return true;n=n.getParent();}return false;
    }
    private static boolean scroll(List<AccessibilityNodeInfo> rows,boolean down){
        int action=down?AccessibilityNodeInfo.ACTION_SCROLL_FORWARD:AccessibilityNodeInfo.ACTION_SCROLL_BACKWARD;
        for(int i=rows.size()-1;i>=0;i--){AccessibilityNodeInfo n=rows.get(i);
            if(n.isVisibleToUser()&&n.isScrollable()&&(n.getActions()&action)!=0&&n.performAction(action))return true;}return false;
    }
    private void find(String label,boolean prefix,boolean click,boolean scrolling)throws Exception{
        for(int i=0;i<150;i++){
            List<AccessibilityNodeInfo> list=active();
            for(AccessibilityNodeInfo n:list)if(match(n,label,prefix)&&(!click||clickNode(n)))return;
            if(scrolling&&i>3&&i%4==0)scroll(list,(i/30)%2==0);
            SystemClock.sleep(130);
        }throw new IllegalStateException("Visible application control missing: "+label);
    }
    private void click(String s,boolean scrolling)throws Exception{find(s,false,true,scrolling);}
    private void see(String s,boolean prefix,boolean scrolling)throws Exception{find(s,prefix,false,scrolling);}
    private boolean visible(String s){for(AccessibilityNodeInfo n:active())if(match(n,s,false))return true;return false;}
    private AccessibilityNodeInfo input(){for(AccessibilityNodeInfo n:active())if(n.isVisibleToUser()&&n.isEnabled()&&(n.isEditable()||"android.widget.EditText".equals(t(n.getClassName()))))return n;return null;}
    private void enter(String raw)throws Exception{
        until(()->input()!=null,"Actual author EditText unavailable");
        for(int i=0;i<40;i++){
            AccessibilityNodeInfo n=input();if(n!=null){
                Bundle args=new Bundle();args.putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE,raw);
                if(n.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT,args)){
                    SystemClock.sleep(180);if(input()!=null&&raw.equals(t(input().getText())))return;
                }
            }
            SystemClock.sleep(100);
        }throw new IllegalStateException("Exact author input text not preserved");
    }
    private void preserved(String raw)throws Exception{until(()->input()!=null&&raw.equals(t(input().getText())),"Original author text was cleared or altered");}
    private boolean ui(Check check)throws Exception{
        AtomicBoolean out=new AtomicBoolean();final Exception[] error={null};runOnMainSync(()->{try{out.set(check.ok());}catch(Exception e){error[0]=e;}});
        if(error[0]!=null)throw error[0];return out.get();
    }
    private JSONObject q(JSONObject args)throws Exception{return PythonBridge.invoke(getTargetContext(),args);}
    private JSONObject read(String id)throws Exception{return q(obj("op","read","id",id));}
    private byte[] asset(String name)throws Exception{
        try(InputStream in=getContext().getAssets().open(name);ByteArrayOutputStream out=new ByteArrayOutputStream()){
            byte[] b=new byte[8192];int n;while((n=in.read(b))!=-1)out.write(b,0,n);return out.toByteArray();
        }
    }
    private String setup()throws Exception{
        byte[] bytes=asset("qa-v033-author-rule.json");StringBuilder h=new StringBuilder();
        for(byte x:MessageDigest.getInstance("SHA-256").digest(bytes))h.append(String.format(Locale.ROOT,"%02x",x&255));
        JSONObject p=q(obj("op","portable_preview","kind","external_json","format","json","content",new String(bytes,StandardCharsets.UTF_8),"source_digest",h.toString(),"online",false));
        need(p.getBoolean("can_confirm"),"Synthetic external world failed real validation");
        return q(obj("op","portable_confirm","source_digest",p.getString("source_digest"),"token",p.getString("token"),"confirmed",true,"mode","multi")).getString("id");
    }
    private static long rev(JSONObject r)throws Exception{return r.getLong("revision");}
    private static JSONObject domain(JSONObject r)throws Exception{return r.getJSONObject("domain");}
    private static long guide(JSONObject r)throws Exception{return domain(r).getJSONObject("inventory").getJSONObject("guide").getLong("amount");}
    private static long contribution(JSONObject r)throws Exception{return domain(r).getJSONObject("balances").getJSONObject("contribution").getLong("amount");}
    private static void sameChapter(JSONObject x,JSONObject y)throws Exception{
        for(String k:new String[]{"chapter_after","chapter_through","chapter_source","worldtime"})
            need(String.valueOf(x.opt(k)).equals(String.valueOf(y.opt(k))),"Rule registration altered chapter/time: "+k);
        JSONObject cx=x.getJSONObject("portable_continuation"),cy=y.getJSONObject("portable_continuation");
        need(cy.getBoolean("can_continue_import")&&cx.getJSONArray("pending_choices").length()>0,"Pure rule configuration consumed original choice");
        for(String k:new String[]{"pending_choices","pending_threads","checkpoint"})
            need(RuleConfigProtocol.same(cx.opt(k),cy.opt(k)),"Rule registration changed pending source: "+k);

    }
    private void unchanged(String id,JSONObject before)throws Exception{
        JSONObject actual=read(id);need(rev(actual)==rev(before)&&domain(actual).toString().equals(domain(before).toString()),"Proposal or first review changed real ledger");
        sameChapter(before,actual);
    }
    private void open(MainActivity a,String id)throws Exception{
        runOnMainSync(()->a.open(id));until(()->ui(()->!a.busy&&id.equals(a.current)),"Real world not opened");
    }
    private void advisor(MainActivity a)throws Exception{
        if(!ui(()->"advisor".equals(a.page)))click("世界意识",false);
        until(()->ui(()->!a.busy&&"advisor".equals(a.page)),"Advisor page never loaded");
        click("世界设定",false);click("按原话提出规则",true);
        see("本机核对，不会自动写入世界",false,false);
    }
    private void local()throws Exception{click("本机核对规则",false);}
    @Override public void onStart(){
        Bundle out=new Bundle();int status=Activity.RESULT_CANCELED;
        try{
            need(allowed,"Disposable emulator only");
            AccessibilityServiceInfo info=getUiAutomation().getServiceInfo();if(info!=null){info.flags|=AccessibilityServiceInfo.FLAG_RETRIEVE_INTERACTIVE_WINDOWS;getUiAutomation().setServiceInfo(info);}
            Intent launch=new Intent(Intent.ACTION_MAIN).setClassName(getTargetContext().getPackageName(),MainActivity.class.getName()).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK|Intent.FLAG_ACTIVITY_CLEAR_TOP);
            MainActivity a=(MainActivity)startActivitySync(launch);
            until(()->ui(()->!a.busy&&!"boot".equals(a.page)),"App startup failed");
            need(ui(()->!a.useApi),"Offline disposable synthetic device only");
            long calls=q(obj("op","usage")).getLong("calls");
            JSONObject texts=new JSONObject(new String(asset("qa-v033-author-text.json"),StandardCharsets.UTF_8));
            String id=setup();JSONObject base=read(id);
            need(guide(base)==3&&contribution(base)==10,"Synthetic initial actual ledger mismatch");
            open(a,id);advisor(a);
            stage="local missing values";
            String incomplete=texts.getString("incomplete");enter(incomplete);local();
            see("仍需完善规则",false,false);see("发放什么已有物资、多少",false,true);
            need(!visible("确认登记规则")&&!visible("核对来源与登记成本"),"Incomplete rule exposed a commit path");
            unchanged(id,base);click("继续完善原话",false);preserved(incomplete);
            out.putString("incomplete_no_commit_original_preserved","true");

            stage="explicit one-time model consent declined";
            String complex=texts.getString("complex");enter(complex);local();
            see("仍需完善规则",false,false);click("仅这段原话用 DeepSeek 分段",false);
            see("确认仅发送这段原话",false,false);click("取消",false);
            unchanged(id,base);need(q(obj("op","usage")).getLong("calls")==calls,"Canceled model consent sent request");
            click("继续完善原话",false);preserved(complex);
            out.putString("separate_segmentation_consent_no_send","true");

            stage="valid local first and second review";
            String valid=texts.getString("valid");enter(valid);local();
            see("规则候选已核对",false,false);unchanged(id,base);
            click("核对来源与登记成本",false);see("确认登记作者规则",false,false);
            read(id);unchanged(id,base);
            see("示例手册：2（持有 3 → 1；储备 0 → 2）",false,true);
            click("返回原话（保留全部输入）",false);preserved(valid);unchanged(id,base);
            out.putString("two_reviews_no_debit","true");

            stage="actual author-confirmed registration";
            local();click("核对来源与登记成本",false);see("确认登记作者规则",false,false);unchanged(id,base);
            click("确认登记规则",false);until(()->ui(()->!a.busy&&id.equals(a.current)&&a.view.optLong("revision")==rev(base)+1),"Actual registration did not update UI");
            JSONObject registered=read(id);need(rev(registered)==rev(base)+1&&guide(registered)==1&&contribution(registered)==contribution(base),"Actual finite escrow not transferred exactly");
            need(domain(registered).getJSONArray("rules").length()==1&&domain(registered).getJSONArray("receipts").length()==0,"Registration auto-executed or omitted rule");
            sameChapter(base,registered);advisor(a);preserved(valid);
            out.putString("actual_rule_registered_without_execution","true");

            stage="gift policy literal author proposal";
            String gift=texts.getString("gift");enter(gift);local();see("规则候选已核对",false,false);
            click("核对来源与登记成本",false);see("赠礼许可上限",false,true);unchanged(id,registered);
            click("确认登记规则",false);
            until(()->ui(()->!a.busy&&id.equals(a.current)&&a.view.optLong("revision")==rev(registered)+1),"Actual policy did not update UI");
            JSONObject enabled=read(id);need("TW-domain-4".equals(domain(enabled).getString("schema"))&&guide(enabled)==guide(registered)&&contribution(enabled)==contribution(registered),"Policy improperly spent/rewarded assets");
            JSONObject policy=domain(enabled).getJSONObject("gift_policy");
            need(policy.getInt("max_pending")==4&&policy.getInt("max_quantity")==10&&domain(enabled).getLong("pending_gift_count")==0,"Actual author gift limits incorrect");
            sameChapter(registered,enabled);advisor(a);preserved(gift);
            need(q(obj("op","usage")).getLong("calls")==calls,"Local UI unexpectedly sent model request");
            out.putString("actual_literal_gift_policy_no_auto_gift","true");
            out.putString("status","PASS actual Android controls and JNI; no real provider");status=Activity.RESULT_OK;
        }catch(Throwable failure){
            out.putString("stage",stage);out.putString("failure",String.valueOf(failure));
            try{StringBuilder b=new StringBuilder();for(AccessibilityNodeInfo n:active())if(n.isVisibleToUser()&&!title(n).isEmpty()){if(b.length()>5000)break;b.append(title(n)).append('\n');}
                out.putString("visible_synthetic_controls",b.toString());}catch(Throwable ignored){}
        }
        finish(status,out);
    }
}
