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

/** Synthetic external organization migration through actual Android controls and JNI.
 * Runs only in an explicit disposable goldfish/ranchu emulator. No paid provider. */
public final class V034OrganizationInstrumentation extends Instrumentation {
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
    private String setup(String tag)throws Exception{
        byte[] bytes=asset("qa-v034-org-"+tag+".json");StringBuilder h=new StringBuilder();
        for(byte x:MessageDigest.getInstance("SHA-256").digest(bytes))h.append(String.format(Locale.ROOT,"%02x",x&255));
        JSONObject p=q(obj("op","portable_preview","kind","external_json","format","json","content",new String(bytes,StandardCharsets.UTF_8),"source_digest",h.toString(),"online",false));
        need(p.getBoolean("can_confirm"),"Actual external source not validated");
        return q(obj("op","portable_confirm","source_digest",p.getString("source_digest"),"token",p.getString("token"),"confirmed",true,"mode","multi")).getString("id");
    }
    private static long rev(JSONObject r)throws Exception{return r.getLong("revision");}
    private static void stable(JSONObject x,JSONObject y)throws Exception{
        for(String k:new String[]{"chapter_after","chapter_through","chapter_source","worldtime","people"})
            need(RuleConfigProtocol.same(x.opt(k),y.opt(k)),"Organization mapping changed plot, people or time: "+k);
        JSONObject a=x.optJSONObject("domain"),b=y.optJSONObject("domain");need((a==null)==(b==null),"Owner ledger disappeared or falsely appeared");
        if(a!=null)for(String k:new String[]{"schema","owner","attributes","balances","inventory","entities","receipts","gift_policy","outgoing_gifts","gift_receipts","pending_gift_count","gift_locked_inventory","discipleship_policy","disciple_offers","disciple_bindings","disciple_receipts"})
            need(RuleConfigProtocol.same(a.opt(k),b.opt(k)),"Owner assets or relationships changed: "+k);
    }
    private void unchanged(String id,JSONObject before)throws Exception{
        JSONObject actual=read(id);need(rev(actual)==rev(before)&&actual.getJSONArray("organization_migrations").length()==0,"Preview or back mutated real mapping");stable(actual,before);
    }
    private void open(MainActivity a,String id)throws Exception{
        runOnMainSync(()->a.open(id));until(()->ui(()->!a.busy&&id.equals(a.current)),"Actual world did not open");
    }
    private void org(MainActivity a)throws Exception{
        if(ui(()->"advisor".equals(a.page)||"system".equals(a.page)))click("剧情互动",false);
        if(!ui(()->"panel".equals(a.page)))click("人物与世界档案",false);
        until(()->ui(()->!a.busy&&"panel".equals(a.page)),"Archive not loaded");
        click("组织",false);
        click("原档组织映射",true);see("原档组织映射",false,false);
        see("晨雾书院",false,true);
    }
    private AccessibilityNodeInfo checkbox(String label)throws Exception{
        for(int i=0;i<120;i++){
            List<AccessibilityNodeInfo> list=active();
            for(AccessibilityNodeInfo n:list)if(match(n,label,false)&&n.isCheckable()&&"android.widget.CheckBox".equals(t(n.getClassName())))return n;
            if(i>3&&i%4==0)scroll(list,(i/24)%2==0);SystemClock.sleep(110);
        }throw new IllegalStateException("Missing actual checkbox: "+label);
    }
    private void noHistoricalCheckbox(String historical)throws Exception{
        // Inspect both ends of the scrollable form, including the exposed history card.
        for(int i=0;i<16;i++){
            List<AccessibilityNodeInfo> rows=active();for(AccessibilityNodeInfo n:rows)
                if(n.isCheckable()&&title(n).contains(historical))throw new IllegalStateException("Historical person represented as selectable member");
            scroll(rows,i<8);SystemClock.sleep(100);
        }
    }
    private void contains(String text,boolean scrolling)throws Exception{
        for(int i=0;i<140;i++){
            List<AccessibilityNodeInfo> list=active();for(AccessibilityNodeInfo n:list)if(n.isVisibleToUser()&&title(n).contains(text))return;
            if(scrolling&&i>2&&i%4==0)scroll(list,(i/26)%2==0);SystemClock.sleep(130);
        }throw new IllegalStateException("Actual explanation missing: "+text);
    }
    private JSONObject validate(String id,JSONObject before,JSONObject meta,int count,String status,boolean history)throws Exception{
        JSONObject actual=read(id);stable(before,actual);need(rev(actual)==rev(before)+1,"Organization mapping revision did not exactly advance once");
        JSONObject pendingBefore=before.getJSONObject("portable_continuation"),pendingAfter=actual.getJSONObject("portable_continuation");
        need(pendingAfter.getBoolean("can_continue_import")&&pendingBefore.getJSONArray("pending_choices").length()>0&&pendingBefore.getJSONArray("pending_threads").length()>0,"Administrative mapping consumed the imported choice");
        for(String k:new String[]{"pending_choices","pending_threads","checkpoint"})
            need(RuleConfigProtocol.same(pendingBefore.opt(k),pendingAfter.opt(k)),"Administrative mapping changed original pending evidence: "+k);

        JSONArray persisted=actual.getJSONArray("organization_migrations");need(persisted.length()==1,"Exactly one actual persisted migration required");
        JSONObject r=persisted.getJSONObject(0);need(r.getString("org_id").equals(meta.getString("org"))&&r.getInt("declared_member_count")==500&&r.getInt("operational_member_count")==count&&r.getString("operational_status").equals(status)&&r.getInt("new_join_count")==0&&!r.getBoolean("reward_issued"),"Actual receipt semantics wrong");
        need(r.getString("treasury_status").equals("unknown_archive_no_native_assets_transferred"),"Unknown original treasury was converted");
        JSONArray selected=r.getJSONArray("selected_members");need(selected.length()==count,"Confirmed and actual member count mismatch");
        java.util.Set<String> ids=new java.util.HashSet<>();for(int i=0;i<selected.length();i++)ids.add(selected.getJSONObject(i).getString("actor"));
        need(ids.contains("a")&&(count==2)==ids.contains(meta.getString("target")),"Only explicitly selected actual named actors allowed");
        if(history){JSONArray h=r.getJSONArray("historical_members");need(h.length()==1&&!ids.contains(h.getJSONObject(0).getString("actor"))&&h.getJSONObject(0).getString("name").equals(meta.getString("historical_name")),"Historical predecessor not preserved separately");}
        JSONArray notices=actual.getJSONArray("settlement_notices");int evidence=0;for(int i=0;i<notices.length();i++){
            JSONObject n=notices.getJSONObject(i);if(!"organization_migration".equals(n.optString("kind")))continue;
            evidence++;need("registered".equals(n.getString("status"))&&!n.getBoolean("reward")&&n.getInt("operational_member_count")==count&&n.getInt("declared_member_count")==500&&n.getLong("revision")==rev(actual),"True migration notice mislabeled as reward/join");
        }need(evidence==1,"Actual receipt notice missing or duplicated");
        int groups=0;JSONArray tabs=actual.getJSONObject("panel").getJSONArray("panels");for(int i=0;i<tabs.length();i++){
            JSONObject tab=tabs.getJSONObject(i);if(!"organizations".equals(tab.getString("id")))continue;
            JSONArray rows=tab.getJSONArray("rows");for(int j=0;j<rows.length();j++){JSONObject row=rows.getJSONObject(j);if(!row.optString("id").equals(meta.getString("org")))continue;
                groups++;need(row.getInt("known_members")==count&&"晨雾书院".equals(row.getString("label"))&&row.getBoolean("archive_existing")&&"已确认现任管理者".equals(row.getString("own_role_text")),"Actual runtime panel must not show historical count/founder");}
        }need(groups==1,"Actual runtime organization missing");return actual;
    }
    private String backup(String id)throws Exception{return q(obj("op","backup_export","id",id)).getString("content");}
    @Override public void onStart(){
        Bundle out=new Bundle();int status=Activity.RESULT_CANCELED;
        try{
            need(allowed,"Disposable emulator only");
            AccessibilityServiceInfo info=getUiAutomation().getServiceInfo();if(info!=null){info.flags|=AccessibilityServiceInfo.FLAG_RETRIEVE_INTERACTIVE_WINDOWS;getUiAutomation().setServiceInfo(info);}
            Intent launch=new Intent(Intent.ACTION_MAIN).setClassName(getTargetContext().getPackageName(),MainActivity.class.getName()).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK|Intent.FLAG_ACTIVITY_CLEAR_TOP);
            MainActivity a=(MainActivity)startActivitySync(launch);until(()->ui(()->!a.busy&&!"boot".equals(a.page)),"Actual app not ready");
            need(ui(()->!a.useApi),"Offline emulator fixture only");
            long calls=q(obj("op","usage")).getLong("calls");JSONObject metadata=new JSONObject(new String(asset("qa-v034-org-meta.json"),StandardCharsets.UTF_8));
            stage="historical actual named pick";JSONObject h=metadata.getJSONObject("historical");String id=setup("historical");JSONObject before=read(id);
            open(a,id);org(a);click("逐人核对具名名单",true);see("晨雾书院 · 具名核对",false,false);
            AccessibilityNodeInfo owner=checkbox("本人："+h.getString("owner_name"));need(owner.isChecked()&&!owner.isEnabled(),"Mandatory owner mapping not locked");
            AccessibilityNodeInfo other=checkbox(h.getString("target_name"));need(!other.isChecked()&&other.isEnabled(),"Non-owner was automatically selected");
            see("原档已故 · 仅历史人物（不可选择）",false,true);contains("六月初三坐化",true);noHistoricalCheckbox(h.getString("historical_name"));
            out.putString("historical_never_selectable","true");
            other=checkbox(h.getString("target_name"));need(clickNode(other),"Could not explicitly select named member");
            see("已明确选入 2 名（含本人）",false,false);unchanged(id,before);
            stage="real preview and second consent";click("核对明确具名名单",false);see("确认映射原有组织",false,false);
            contains("原档申报人数：500",true);contains("登记运行名单 2 人",true);contains("原档金库未知",true);unchanged(id,before);
            click("返回修改明确名单",false);see("晨雾书院 · 具名核对",false,false);need(checkbox(h.getString("target_name")).isChecked(),"Explicit selection lost when going back");unchanged(id,before);
            click("核对明确具名名单",false);see("确认映射原有组织",false,false);unchanged(id,before);
            out.putString("explicit_preview_no_commit","true");
            stage="actual second confirmation and receipt";click("确认登记原有组织",false);
            until(()->ui(()->!a.busy&&a.view.optLong("revision")==rev(before)+1),"Actual organization mapping did not commit");
            see("原有组织已实际登记",false,false);JSONObject after=validate(id,before,h,2,"active",true);click("关闭",false);
            click("返回剧情",false);see("原档待选 "+before.getJSONObject("portable_continuation").getJSONArray("pending_choices").length()+" 项",false,true);
            out.putString("administrative_preserved_pending","true");

            org(a);see("已实际登记的原档组织",false,true);click("查看已登记回执与原档名单",true);contains("实际登记时名单，不代表当前实时人数",false);contains("六月初三坐化",true);click("返回组织列表",false);click("关闭",false);
            out.putString("actual_named_mapping_no_reward","true");String preserved=backup(id);
            stage="only explicitly confirmed owner";JSONObject o=metadata.getJSONObject("ordinary");String sole=setup("ordinary");JSONObject solo=read(sole);open(a,sole);org(a);click("逐人核对具名名单",true);
            need(!checkbox(o.getString("target_name")).isChecked()&&!checkbox(o.getString("historical_name")).isChecked(),"Ordinary unselected available candidate auto-selected");
            click("核对明确具名名单",false);see("确认映射原有组织",false,false);contains("仅本人：运行组织暂未形成",true);unchanged(sole,solo);
            click("确认登记原有组织",false);until(()->ui(()->!a.busy&&a.view.optLong("revision")==rev(solo)+1),"Owner-only mapping did not commit");
            see("原有组织已实际登记",false,false);validate(sole,solo,o,1,"proposed",false);click("关闭",false);out.putString("owner_only_proposed","true");
            stage="uncertain source always read-only";String uncertain=setup("uncertain");JSONObject base=read(uncertain);open(a,uncertain);org(a);
            contains("来源存在多个领导者声明，须核对当前宗主。",true);need(!visible("逐人核对具名名单"),"Uncertain source shown as eligible");
            click("查看来源名单（只读）",true);contains("原档具名候选（当前不可映射）",true);need(!visible("核对明确具名名单")&&!visible("确认登记原有组织"),"Read-only source offered a commit control");
            unchanged(uncertain,base);need(backup(id).equals(preserved)&&q(obj("op","usage")).getLong("calls")==calls,"Other save or provider accounting changed");
            out.putString("uncertain_source_blocked","true");out.putString("status","PASS actual Android organization migration UI and JNI, synthetic external source only");status=Activity.RESULT_OK;
        }catch(Throwable failure){out.putString("stage",stage);out.putString("failure",String.valueOf(failure));
            try{StringBuilder b=new StringBuilder();for(AccessibilityNodeInfo n:active())if(n.isVisibleToUser()&&!title(n).isEmpty()){if(b.length()>5000)break;b.append(title(n)).append('\n');}out.putString("visible_synthetic_controls",b.toString());}catch(Throwable ignored){} }
        finish(status,out);
    }
}
