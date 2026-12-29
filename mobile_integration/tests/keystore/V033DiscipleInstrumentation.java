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

/** Genuine Android V5 local explicit policy, invite/cancel and real finite reward.
 * The accepted synthetic native fixture contains a real independent M9 actor callback
 * from host; Android strictly replays it. No paid provider or fake response button. */
public final class V033DiscipleInstrumentation extends Instrumentation {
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

    private String nativeWorld(String name)throws Exception{
        String content=new String(asset(name),StandardCharsets.UTF_8);
        return q(obj("op","backup_import","content",content)).getString("id");
    }
    private void system(MainActivity a)throws Exception{
        if(!ui(()->"system".equals(a.page)))click("系统",false);
        until(()->ui(()->!a.busy&&"system".equals(a.page)),"Actual system page not ready");
    }
    private static boolean note(JSONObject r,String kind,String state,boolean reward){
        JSONArray notices=r.optJSONArray("settlement_notices");if(notices==null)return false;
        for(int i=0;i<notices.length();i++){JSONObject n=notices.optJSONObject(i);if(n!=null&&kind.equals(n.optString("kind"))&&state.equals(n.optString("status"))&&n.optBoolean("reward")==reward)return true;}
        return false;
    }
    private static JSONObject offer(JSONObject r,String target)throws Exception{
        JSONArray rows=domain(r).getJSONArray("disciple_offers");
        for(int i=0;i<rows.length();i++){JSONObject o=rows.getJSONObject(i);if(target.equals(o.optString("target")))return o;}
        throw new IllegalStateException("Actual disciple offer missing");
    }
    private static long gem(JSONObject r)throws Exception{return domain(r).getJSONObject("inventory").getJSONObject("gem").getLong("amount");}
    private String backup(String id)throws Exception{return q(obj("op","backup_export","id",id)).getString("content");}
    @Override public void onStart(){
        Bundle out=new Bundle();int status=Activity.RESULT_CANCELED;
        try{
            need(allowed,"Disposable emulator only");
            AccessibilityServiceInfo info=getUiAutomation().getServiceInfo();if(info!=null){info.flags|=AccessibilityServiceInfo.FLAG_RETRIEVE_INTERACTIVE_WINDOWS;getUiAutomation().setServiceInfo(info);}
            Intent launch=new Intent(Intent.ACTION_MAIN).setClassName(getTargetContext().getPackageName(),MainActivity.class.getName()).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK|Intent.FLAG_ACTIVITY_CLEAR_TOP);
            MainActivity a=(MainActivity)startActivitySync(launch);
            until(()->ui(()->!a.busy&&!"boot".equals(a.page)),"Actual application not ready");
            need(ui(()->!a.useApi),"Offline synthetic device test only");
            long calls=q(obj("op","usage")).getLong("calls");
            JSONObject meta=new JSONObject(new String(asset("qa-v033-disciple-meta.json"),StandardCharsets.UTF_8));
            String target=meta.getString("target");
            stage="native unconfigured policy and real advisor review";
            String id=nativeWorld("qa-v033-disciple-unconfigured.json");JSONObject base=read(id);
            need("TW-domain-4".equals(domain(base).getString("schema")),"Expected real previous V4");
            open(a,id);advisor(a);enter(meta.getString("policy"));local();see("规则候选已核对",false,false);unchanged(id,base);
            click("核对来源与登记成本",false);see("确认登记作者规则",false,false);unchanged(id,base);
            click("确认登记规则",false);
            until(()->ui(()->!a.busy&&id.equals(a.current)&&a.view.optLong("revision")==rev(base)+1),"Actual policy not registered");
            JSONObject enabled=read(id);need("TW-domain-5".equals(domain(enabled).getString("schema"))&&domain(enabled).getJSONObject("disciple_bindings").length()==0,"Policy fabricated a binding");
            need(gem(enabled)==gem(base)&&contribution(enabled)==contribution(base)&&note(enabled,"configuration","configured",false),"Policy improperly paid or omitted truthful notice");
            sameChapter(base,enabled);out.putString("policy_explicit_and_no_auto_relation","true");
            stage="real recipient invitation UI";
            system(a);click("自主收徒与真实关系",true);see("自主收徒",false,false);click("提出收徒邀约",true);
            see("选择实际受邀人物",false,false);find(meta.getString("name"),true,true,true);
            see("确认发出收徒邀约",false,false);unchanged(id,enabled);click("确认邀约",false);
            until(()->ui(()->!a.busy&&a.view.optLong("revision")==rev(enabled)+1),"Actual disciple invite did not settle");
            JSONObject pending=read(id),o=offer(pending,target);
            need("pending".equals(o.getString("status"))&&domain(pending).getJSONObject("disciple_bindings").length()==0&&note(pending,"disciple","pending",false),"Pending invitation is not an actual independent wait");
            need(gem(pending)==gem(enabled)&&contribution(pending)==contribution(enabled),"Invite paid automatically");
            boolean denied=false;try{q(obj("op","domain_disciple","id",id,"revision",rev(pending),"request",java.util.UUID.randomUUID().toString().replace("-",""),"operation","accept","offer",o.getString("id"),"confirmed",true));}
            catch(Exception rejected){denied=true;}
            need(denied&&rev(read(id))==rev(pending),"Player attempted acceptance was not rejected or altered the world");
            out.putString("actual_pending_no_player_accept","true");
            stage="genuine UI cancel";
            see("自主收徒",false,false);click("取消此收徒邀约",true);see("确认取消待回应邀约",false,false);unchanged(id,pending);
            click("确认取消",false);until(()->ui(()->!a.busy&&a.view.optLong("revision")==rev(pending)+1),"Actual cancel did not settle");
            JSONObject cancelled=read(id);need("cancelled".equals(offer(cancelled,target).getString("status"))&&domain(cancelled).getJSONObject("disciple_bindings").length()==0&&note(cancelled,"disciple","cancelled",false),"Actual cancellation not preserved");
            sameChapter(base,cancelled);out.putString("actual_invite_cancel_no_reward","true");
            see("自主收徒",false,false);click("关闭",false);
            String preserved=backup(id);
            stage="actual independent response restored through native import";
            String acceptedId=nativeWorld("qa-v033-disciple-accepted.json");JSONObject accepted=read(acceptedId);
            need(!acceptedId.equals(id)&&rev(accepted)==meta.getLong("accepted_revision"),"Native accepted world did not independently restore");
            JSONObject binding=domain(accepted).getJSONObject("disciple_bindings").getJSONObject(target);
            need("active".equals(binding.getString("status"))&&gem(accepted)==meta.getLong("gem"),"Actual independent accepted state missing");
            need(backup(id).equals(preserved),"Unrelated prior world altered by native restore");
            out.putString("actual_independent_accept_native_restore","true");
            stage="real UI finite accepted reward";
            open(a,acceptedId);system(a);find("凭真实自主接受记录核对奖励",true,true,true);
            see("确认结算",false,false);unchanged(acceptedId,accepted);click("确认结算",false);
            until(()->ui(()->!a.busy&&a.view.optLong("revision")==rev(accepted)+1),"Actual accepted reward not settled");
            JSONObject paid=read(acceptedId);
            need(gem(paid)==gem(accepted)+1&&note(paid,"disciple_reward","rewarded",true),"Real finite reward not transferred or truthful notice missing");
            long paidRev=rev(paid);
            try{q(obj("op","domain_apply","id",acceptedId,"revision",paidRev,"request",java.util.UUID.randomUUID().toString().replace("-",""),"rule",meta.getString("reward_rule"),"evidence",meta.getJSONObject("evidence"),"confirmed",true));}catch(Exception duplicateRejected){}
            need(rev(read(acceptedId))==paidRev&&gem(read(acceptedId))==gem(paid),"Paid accepted evidence reused");
            need(backup(id).equals(preserved)&&q(obj("op","usage")).getLong("calls")==calls,"Unrelated save/model expenditure changed");
            out.putString("finite_accepted_reward_once","true");
            out.putString("status","PASS actual Android UI and JNI; independent NPC response fixture generated by real host M9 callback, no live model");
            status=Activity.RESULT_OK;
        }catch(Throwable failure){
            out.putString("stage",stage);out.putString("failure",String.valueOf(failure));
            try{StringBuilder b=new StringBuilder();for(AccessibilityNodeInfo n:active())if(n.isVisibleToUser()&&!title(n).isEmpty()){if(b.length()>5000)break;b.append(title(n)).append('\n');}
                out.putString("visible_synthetic_controls",b.toString());}catch(Throwable ignored){}
        }
        finish(status,out);
    }
}
