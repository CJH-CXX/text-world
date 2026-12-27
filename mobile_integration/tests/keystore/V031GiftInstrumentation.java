package com.lumen.textworld;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Intent;
import android.graphics.Rect;
import android.os.Build;
import android.os.Bundle;
import android.os.SystemClock;
import android.view.accessibility.AccessibilityNodeInfo;
import android.view.accessibility.AccessibilityWindowInfo;
import android.accessibilityservice.AccessibilityServiceInfo;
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

/** Actual visible Android controls and packaged PythonBridge JNI on disposable synthetic worlds.
 * Accepted/rejected receipts come from genuine local independent M9 batch callbacks
 * in host-generated native asset, never a player response or a production test hook. */
public final class V031GiftInstrumentation extends Instrumentation {
    private boolean allowed;
    private String stage="start";
    @Override public void onCreate(Bundle args){
        super.onCreate(args);
        allowed=args!=null&&"true".equals(args.getString("disposable_emulator"))&&
                ("ranchu".equals(Build.HARDWARE)||"goldfish".equals(Build.HARDWARE));
        start();
    }
    private static void need(boolean ok,String why){if(!ok)throw new IllegalStateException(why);}
    interface Test{boolean ok()throws Exception;}
    private void until(Test t,String why)throws Exception{
        for(int i=0;i<300;i++){if(t.ok())return;SystemClock.sleep(120);}
        throw new IllegalStateException(why);
    }
    private interface Action{boolean run(AccessibilityNodeInfo n);}
    private static String text(CharSequence s){return s==null?"":s.toString();}
    private static String title(AccessibilityNodeInfo n){String t=text(n.getText());return t.isEmpty()?text(n.getContentDescription()):t;}
    private static void nodes(AccessibilityNodeInfo n,List<AccessibilityNodeInfo> result){
        if(n==null)return;result.add(n);for(int i=0;i<n.getChildCount();i++)nodes(n.getChild(i),result);
    }
    private List<AccessibilityNodeInfo> active(){
        ArrayList<AccessibilityNodeInfo> list=new ArrayList<>();
        AccessibilityNodeInfo root=getUiAutomation().getRootInActiveWindow();
        String pkg=getTargetContext().getPackageName();
        if(root==null||!pkg.equals(text(root.getPackageName()))){
            int layer=-1;
            for(AccessibilityWindowInfo window:getUiAutomation().getWindows()){
                AccessibilityNodeInfo r=window.getRoot();
                if(r!=null&&pkg.equals(text(r.getPackageName()))&&window.getLayer()>layer){root=r;layer=window.getLayer();}
            }
        }
        nodes(root,list);return list;
    }
    private static boolean has(AccessibilityNodeInfo n,String label,boolean prefix){
        if(!n.isVisibleToUser())return false;
        String t=text(n.getText()),c=text(n.getContentDescription());
        return prefix?(t.startsWith(label)||c.startsWith(label)):(label.equals(t)||label.equals(c));
    }
    private boolean visible(String label,boolean prefix){for(AccessibilityNodeInfo n:active())if(has(n,label,prefix))return true;return false;}
    private static boolean clickable(AccessibilityNodeInfo n){
        while(n!=null){if(n.isVisibleToUser()&&n.isEnabled()&&n.isClickable()&&n.performAction(AccessibilityNodeInfo.ACTION_CLICK))return true;n=n.getParent();}
        return false;
    }
    private static boolean scroll(List<AccessibilityNodeInfo> list,boolean down){
        int action=down?AccessibilityNodeInfo.ACTION_SCROLL_FORWARD:AccessibilityNodeInfo.ACTION_SCROLL_BACKWARD;
        for(int i=list.size()-1;i>=0;i--){
            AccessibilityNodeInfo n=list.get(i);
            if(n.isVisibleToUser()&&n.isScrollable()&&(n.getActions()&action)!=0&&n.performAction(action))return true;
        }return false;
    }
    private void action(String label,boolean prefix,boolean searchScroll,Action action)throws Exception{
        for(int i=0;i<140;i++){
            List<AccessibilityNodeInfo> list=active();
            for(AccessibilityNodeInfo n:list)if(has(n,label,prefix)&&action.run(n))return;
            if(searchScroll&&i>3&&i%4==0)scroll(list,(i/28)%2==0);
            SystemClock.sleep(130);
        }throw new IllegalStateException("Visible Android control not found: "+label);
    }
    private void click(String label,boolean searchScroll)throws Exception{action(label,false,searchScroll,V031GiftInstrumentation::clickable);}
    private void clickPrefix(String label,boolean searchScroll)throws Exception{action(label,true,searchScroll,V031GiftInstrumentation::clickable);}
    private void see(String label,boolean prefix,boolean searchScroll)throws Exception{action(label,prefix,searchScroll,n->true);}
    private static boolean edit(AccessibilityNodeInfo n){return n.isEditable()||"android.widget.EditText".equals(text(n.getClassName()));}
    private static AccessibilityNodeInfo fieldAfter(List<AccessibilityNodeInfo> list,String label){
        for(int i=0;i<list.size();i++)if(label.equals(title(list.get(i)))){
            AccessibilityNodeInfo marker=list.get(i);
            for(int j=i+1;j<Math.min(i+7,list.size());j++)if(edit(list.get(j)))return list.get(j);
            if(marker.isVisibleToUser()){
                Rect m=new Rect();marker.getBoundsInScreen(m);
                AccessibilityNodeInfo best=null;int distance=Integer.MAX_VALUE;
                for(AccessibilityNodeInfo n:list)if(edit(n)&&n.isVisibleToUser()){
                    Rect b=new Rect();n.getBoundsInScreen(b);
                    int dy=b.top-m.bottom;if(dy>=-6&&dy<distance&&b.right>m.left&&b.left<m.right){best=n;distance=dy;}
                }if(best!=null&&distance<180)return best;
            }
        }return null;
    }
    private void setField(String label,String value)throws Exception{
        for(int i=0;i<120;i++){
            List<AccessibilityNodeInfo> list=active();AccessibilityNodeInfo field=fieldAfter(list,label);
            if(field!=null){
                if(field.isVisibleToUser()&&field.isEnabled()){
                    Bundle args=new Bundle();args.putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE,value);
                    if(field.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT,args)){
                        SystemClock.sleep(180);
                        AccessibilityNodeInfo actual=fieldAfter(active(),label);
                        if(actual!=null&&value.equals(text(actual.getText())))return;
                    }
                }else field.performAction(AccessibilityNodeInfo.AccessibilityAction.ACTION_SHOW_ON_SCREEN.getId());
            }
            if(i>3&&i%4==0)scroll(list,(i/24)%2==0);
            SystemClock.sleep(140);
        }throw new IllegalStateException("Visible Android EditText could not be set: "+label);
    }
    private JSONObject q(JSONObject data)throws Exception{return PythonBridge.invoke(getTargetContext(),data);}
    private JSONObject read(String id)throws Exception{return q(obj("op","read","id",id));}
    private static JSONObject domain(JSONObject r)throws Exception{return r.getJSONObject("domain");}
    private static long rev(JSONObject r)throws Exception{return r.getLong("revision");}
    private static long stock(JSONObject r,String item)throws Exception{return domain(r).getJSONObject("inventory").getJSONObject(item).getLong("amount");}
    private static long pending(JSONObject r)throws Exception{return domain(r).getLong("pending_gift_count");}
    private static long locked(JSONObject r,String item)throws Exception{return domain(r).getJSONObject("gift_locked_inventory").optLong(item,0);}
    private static JSONObject offer(JSONObject r,String id)throws Exception{
        JSONArray arr=domain(r).getJSONArray("outgoing_gifts");
        for(int i=0;i<arr.length();i++)if(id.equals(arr.getJSONObject(i).getString("id")))return arr.getJSONObject(i);
        throw new IllegalStateException("Actual gift offer not in owner projection");
    }
    private static JSONObject rule(JSONObject r,String id)throws Exception{
        JSONArray rows=domain(r).getJSONArray("rules");
        for(int i=0;i<rows.length();i++)if(id.equals(rows.getJSONObject(i).getString("id")))return rows.getJSONObject(i);
        throw new IllegalStateException("Actual registered return rule missing");
    }
    private static void sameChapter(JSONObject a,JSONObject b)throws Exception{
        for(String k:new String[]{"chapter_after","chapter_through","chapter_source","worldtime"})
            need(a.has(k)&&b.has(k)&&String.valueOf(a.opt(k)).equals(String.valueOf(b.opt(k))),"Chapter or time changed without story event: "+k);
    }
    private static void unchanged(JSONObject a,JSONObject b)throws Exception{
        need(rev(a)==rev(b)&&domain(a).toString().equals(domain(b).toString()),"Preview/cancel-before-confirm wrote ledger");
        sameChapter(a,b);
    }
    private String history(String id)throws Exception{
        JSONObject h=q(obj("op","portable_history","id",id,"offset",0,"limit",50));
        need(h.has("items")&&h.getJSONArray("items").length()>=3,"Actual history is incomplete");
        return h.toString();
    }
    private String backup(String id)throws Exception{return q(obj("op","backup_export","id",id)).getString("content");}
    private byte[] asset(String name)throws Exception{
        try(InputStream in=getContext().getAssets().open(name);ByteArrayOutputStream out=new ByteArrayOutputStream()){
            byte[] b=new byte[8192];int n;while((n=in.read(b))!=-1)out.write(b,0,n);return out.toByteArray();
        }
    }
    private static String sha(byte[] bytes)throws Exception{
        StringBuilder s=new StringBuilder();for(byte b:MessageDigest.getInstance("SHA-256").digest(bytes))s.append(String.format(Locale.ROOT,"%02x",b&255));return s.toString();
    }
    private String external(String name)throws Exception{
        byte[] bytes=asset(name);
        JSONObject p=q(obj("op","portable_preview","kind","external_json","format","json","content",new String(bytes,StandardCharsets.UTF_8),"source_digest",sha(bytes),"online",false));
        need(p.optBoolean("can_confirm")&&sha(bytes).equals(p.optString("source_digest")),"Actual synthetic external validation failed");
        return q(obj("op","portable_confirm","token",p.getString("token"),"source_digest",p.getString("source_digest"),"confirmed",true,"mode","multi")).getString("id");
    }
    private String nativeWorld(String name)throws Exception{return q(obj("op","backup_import","content",new String(asset(name),StandardCharsets.UTF_8))).getString("id");}
    private boolean ui(MainActivity a,Test test)throws Exception{
        AtomicBoolean answer=new AtomicBoolean(false);final Exception[] error={null};
        runOnMainSync(()->{try{answer.set(test.ok());}catch(Exception ex){error[0]=ex;}});
        if(error[0]!=null)throw error[0];return answer.get();
    }
    private void open(MainActivity a,String id)throws Exception{
        runOnMainSync(()->a.open(id));
        until(()->ui(a,()->!a.busy&&id.equals(a.current)&&"reader".equals(a.page)),"Actual world did not open");
    }
    private JSONObject after(MainActivity a,String id,long revision)throws Exception{
        until(()->ui(a,()->!a.busy&&id.equals(a.current)&&a.view!=null&&a.view.optLong("revision")==revision),"Actual UI did not apply expected revision "+revision);
        JSONObject r=read(id);need(rev(r)==revision,"Persisted revision differs from UI");return r;
    }
    private void system(MainActivity a)throws Exception{
        if(!ui(a,()->"system".equals(a.page)))click("系统",false);
        until(()->ui(a,()->!a.busy&&"system".equals(a.page)),"System panel did not open");
    }
    private void overview(MainActivity a)throws Exception{
        for(int i=0;i<10&&!visible("真实库存锁定 · 对方独立决定",false);i++)SystemClock.sleep(80);
        if(!visible("真实库存锁定 · 对方独立决定",false)){system(a);click("赠礼邀约",true);}
        see("真实库存锁定 · 对方独立决定",false,false);
    }
    private void assertNoResponseButtons()throws Exception{
        for(AccessibilityNodeInfo n:active())if(n.isVisibleToUser()&&n.isClickable()){
            String t=title(n);
            need(!t.equals("接受赠礼")&&!t.equals("拒绝赠礼")&&!t.equals("确认接受")&&!t.equals("确认拒绝"),
                 "Player-facing NPC response operation must not exist");
        }
    }
    private void fillPolicy(int maxPending,int maxQuantity)throws Exception{
        see("完善独立赠礼许可",false,false);
        setField("作者明确许可（必填）","合成作者明确许可范围，仅测试实际规则");
        setField("同时待回应上限（1–32）",String.valueOf(maxPending));
        setField("单次赠礼数量上限（1–1000）",String.valueOf(maxQuantity));
        click("校验赠礼许可预览",true);
    }
    private void inviteForm(JSONObject before)throws Exception{
        JSONArray people=before.getJSONArray("people");need(people.length()==1,"Fixture must provide one actual visible uniquely named recipient");
        String target=people.getJSONObject(0).getString("name");
        String label=domain(before).getJSONObject("inventory").getJSONObject("guide").getString("label");
        click("提出赠礼邀约",false);click("选择当前在场人物",true);
        click(target,true);click("选择已知可用物资",true);
        clickPrefix(label+" · 可用 "+stock(before,"guide"),true);
        setField("锁定数量","2");click("核对赠礼邀约",false);
        see("确认提出赠礼邀约",false,false);
    }
    @Override public void onStart(){
        Bundle result=new Bundle();int status=Activity.RESULT_CANCELED;
        try{
            need(allowed,"Disposable emulator required");
            AccessibilityServiceInfo info=getUiAutomation().getServiceInfo();
            if(info!=null){info.flags|=AccessibilityServiceInfo.FLAG_RETRIEVE_INTERACTIVE_WINDOWS;getUiAutomation().setServiceInfo(info);}
            Intent launch=new Intent(Intent.ACTION_MAIN).setClassName(getTargetContext().getPackageName(),MainActivity.class.getName()).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK|Intent.FLAG_ACTIVITY_CLEAR_TOP);
            MainActivity a=(MainActivity)startActivitySync(launch);
            until(()->ui(a,()->!a.busy&&!"boot".equals(a.page)),"Actual app not initialized");
            need(ui(a,()->!a.useApi),"Offline synthetic test only");
            long usage=q(obj("op","usage")).getLong("calls");

            stage="synthetic legacy preservation";
            String old=nativeWorld("qa-v031-old-native.json"),oldBackup=backup(old);
            String id=external("qa-v031-gift-policy.json");need(!old.equals(id),"Old world overwritten by import");
            JSONObject base=read(id);long initial=rev(base),guide=stock(base,"guide");
            need("TW-domain-1".equals(domain(base).getString("schema"))&&guide==8,"Actual initial fixture mismatch");
            String history=history(id);
            need(history.contains("实际规则配置与赠礼不得改变此句。")&&history.contains("summary_only")&&history.contains("missing"),"Preserved source archive labels missing");
            open(a,id);system(a);

            stage="policy enable preview dismiss";
            click("开启独立赠礼许可",true);fillPolicy(4,10);
            see("核对规则候选",false,false);see("确认赠礼许可",false,false);
            unchanged(base,read(id));click("关闭",false);unchanged(base,read(id));

            stage="policy enable confirmation";
            click("开启独立赠礼许可",true);fillPolicy(4,10);
            see("确认赠礼许可",false,false);unchanged(base,read(id));click("确认赠礼许可",false);
            JSONObject enabled=after(a,id,initial+1);
            need("TW-domain-4".equals(domain(enabled).getString("schema"))&&stock(enabled,"guide")==guide&&pending(enabled)==0&&locked(enabled,"guide")==0,"Policy must not debit or invite");
            need(domain(enabled).getJSONObject("gift_policy").getInt("max_pending")==4&&domain(enabled).getJSONObject("gift_policy").getInt("max_quantity")==10,"Actual initial policy mismatch");
            need(domain(base).getJSONObject("balances").toString().equals(domain(enabled).getJSONObject("balances").toString()),"Policy changed balance");
            sameChapter(base,enabled);result.putString("policy_without_auto_settlement","true");

            stage="invite preview dismiss";
            overview(a);assertNoResponseButtons();inviteForm(enabled);unchanged(enabled,read(id));
            click("取消",false);unchanged(enabled,read(id));
            see("核对赠礼邀约",false,false);click("核对赠礼邀约",false);unchanged(enabled,read(id));
            stage="actual invite lock";
            click("确认邀约",false);JSONObject lock=after(a,id,initial+2);
            need(stock(lock,"guide")==guide-2&&pending(lock)==1&&locked(lock,"guide")==2,"Actual two-item escrow did not lock exactly");
            JSONArray rows=domain(lock).getJSONArray("outgoing_gifts");need(rows.length()==1,"Expected one actual pending gift");
            String gift=rows.getJSONObject(0).getString("id");
            need("pending".equals(offer(lock,gift).getString("status"))&&domain(lock).getJSONArray("receipts").length()==0,"Pending invite wrongly transferred or rewarded");
            sameChapter(enabled,lock);overview(a);assertNoResponseButtons();
            see("已锁定 2 · 本人可用 "+(guide-2),false,true);result.putString("pending_actual_lock","true");

            stage="amend shortfall rejected";
            click("调整赠礼许可",false);fillPolicy(4,1);
            see("仍需完善规则",false,false);need(!visible("确认赠礼许可",false),"Insufficient policy may not offer confirm");
            unchanged(lock,read(id));click("关闭",false);overview(a);

            stage="cancel preview dismiss and actual refund";
            click("取消此邀约并恢复库存",true);see("确认取消待回应邀约",false,false);
            unchanged(lock,read(id));click("取消",false);unchanged(lock,read(id));
            click("取消此邀约并恢复库存",true);unchanged(lock,read(id));click("确认取消",false);
            JSONObject cancelled=after(a,id,initial+3);
            need(stock(cancelled,"guide")==guide&&pending(cancelled)==0&&locked(cancelled,"guide")==0&&"cancelled".equals(offer(cancelled,gift).getString("status")),"Actual cancellation must restore precisely");
            sameChapter(lock,cancelled);result.putString("actual_cancel_restores","true");

            stage="amend explicit policy";
            overview(a);click("调整赠礼许可",false);fillPolicy(5,12);
            see("确认赠礼许可",false,false);unchanged(cancelled,read(id));click("确认赠礼许可",false);
            JSONObject amended=after(a,id,initial+4);
            need(domain(amended).getJSONObject("gift_policy").getInt("max_pending")==5&&domain(amended).getJSONObject("gift_policy").getInt("max_quantity")==12&&stock(amended,"guide")==guide&&pending(amended)==0,"Actual amended policy incorrect");
            sameChapter(cancelled,amended);need(history.equals(history(id)),"Config/gift rewrote historical archive");
            need(oldBackup.equals(backup(old)),"Another pre-V031 native save changed");
            result.putString("old_chapter_and_world_unchanged","true");

            stage="independent native responses";
            byte[] nativeBytes=asset("qa-v031-gift-responses.json");
            JSONObject expect=new JSONObject(new String(asset("qa-v031-gift-expect.json"),StandardCharsets.UTF_8));
            need(sha(nativeBytes).equals(expect.getString("sha256")),"Host genuine-response asset mismatch");
            String independent=nativeWorld("qa-v031-gift-responses.json");need(!independent.equals(id)&&!independent.equals(old),"Native restore overwrote existing world");
            JSONObject response=read(independent);long r0=rev(response);
            need(r0==expect.getLong("revision")&&stock(response,"guide")==expect.getLong("guide")&&stock(response,"gem")==expect.getLong("gem"),"Actual accepted/rejected restore incorrect");
            need("accepted".equals(offer(response,expect.getString("accepted")).getString("status"))&&"rejected".equals(offer(response,expect.getString("rejected")).getString("status")),"Real NPC reply state missing");
            need(domain(response).getJSONArray("receipts").length()==0&&pending(response)==0&&locked(response,"guide")==0,"Fixture return pre-paid or uncleared lock");
            JSONObject eligible=rule(response,expect.getString("rule"));
            need(eligible.optBoolean("available")&&eligible.getJSONArray("eligible_evidence").length()==1&&eligible.getJSONArray("eligible_evidence").getJSONObject(0).getJSONObject("evidence").getString("id").equals(expect.getString("accepted")),"Only actual accepted gift must supply one evidence");
            String independentHistory=history(independent);
            open(a,independent);overview(a);assertNoResponseButtons();
            see(expect.getString("target_name")+" · 对方已实际接受",true,true);
            see(expect.getString("target_name")+" · 对方已拒绝 · 已恢复",true,true);
            result.putString("actual_independent_reply_native_restore","true");
            click("查看当前可结算规则",false);system(a);

            stage="return preview dismiss";
            clickPrefix("凭对方实际接受记录核对返还",true);see("确认结算",false,false);unchanged(response,read(independent));
            click("取消",false);unchanged(response,read(independent));
            stage="return actual settlement";
            clickPrefix("凭对方实际接受记录核对返还",true);unchanged(response,read(independent));click("确认结算",false);
            JSONObject returned=after(a,independent,r0+1);
            need(stock(returned,"gem")==expect.getLong("gem")+expect.getLong("reward_quantity")&&stock(returned,"guide")==stock(response,"guide"),"Returned one finite real reward or changed gift stock");
            JSONArray actualReceipts=domain(returned).getJSONArray("receipts");
            need(actualReceipts.length()==1&&actualReceipts.getJSONObject(0).getString("rule").equals(expect.getString("rule"))&&actualReceipts.getJSONObject(0).getJSONObject("evidence").getString("id").equals(expect.getString("accepted")),"Actual return receipt differs from accepted evidence");
            JSONArray options=rule(returned,expect.getString("rule")).optJSONArray("eligible_evidence");
            need(options==null||options.length()==0,"A returned gift may not pay again");
            sameChapter(response,returned);need(independentHistory.equals(history(independent)),"Return changed the old archive");
            overview(a);see("近期已确认的返还",false,true);assertNoResponseButtons();
            need(oldBackup.equals(backup(old))&&history.equals(history(id)),"Another world's history or saved stream changed");
            need(q(obj("op","usage")).getLong("calls")==usage,"Fixture triggered a real model request");
            result.putString("actual_finite_return_only","true");result.putString("status","PASS actual JNI + visible gift UI; host independent callback only");
            status=Activity.RESULT_OK;
        }catch(Throwable failure){
            result.putString("stage",stage);result.putString("failure",String.valueOf(failure));
            try{
                StringBuilder dump=new StringBuilder();
                for(AccessibilityNodeInfo n:active())if(n.isVisibleToUser()&&!title(n).isEmpty()){
                    if(dump.length()>6000)break;dump.append(title(n)).append('\n');
                }result.putString("visible_synthetic_controls",dump.toString());
            }catch(Throwable ignored){}
        }
        finish(status,result);
    }
}
