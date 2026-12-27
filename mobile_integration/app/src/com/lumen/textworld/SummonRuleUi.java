package com.lumen.textworld;

import android.app.Dialog;
import android.graphics.Color;
import android.graphics.drawable.ColorDrawable;
import android.view.Gravity;
import android.view.Window;
import android.widget.LinearLayout;
import org.json.JSONObject;
import java.util.*;
import static com.lumen.textworld.MainActivity.obj;

/** One registered arrival, one explicit confirmation, one actual receipt.
 * No precursor character card, no forced affiliation, no inferred loyalty. */
final class SummonRuleUi {
    private SummonRuleUi(){}
    static void render(MainActivity a,LinearLayout parent,JSONObject rule,MainActivity.Done applied){
        LinearLayout block=a.col();a.pad(block,12,10);block.setBackground(a.bg(a.CARD,12));
        a.margin(parent,block,5,5);
        final SummonRuleProtocol.Preview p;
        try{p=new SummonRuleProtocol.Preview(a.current,a.view,rule);}
        catch(RuntimeException bad){a.margin(block,a.text("到达规则尚未完整验证，未执行。",13,a.WARNING),3,3);return;}
        block.addView(a.label(p.title,16,a.TEXT));
        if(!p.available){a.margin(block,a.text(p.reason,13,a.WARNING),3,3);return;}
        String where=a.panels.location();if(where==null||where.trim().isEmpty())where="当前实际地点";
        a.margin(block,a.text("预定来者："+p.name+" · "+where+"（尚未到达）",14,a.TEXT),4,4);
        List<String> lines=new ArrayList<>();
        lines.add("预定来者："+p.name+"；"+where);
        for(SummonRuleProtocol.Cost c:p.costs){
            String line=c.label+" × "+c.amount+"（实际持有 "+c.owned+"）";
            a.margin(block,a.text("费用："+line,13,a.MUTED),2,2);lines.add("扣除："+line);
        }
        a.margin(block,a.text("登记到达不保证加入组织、服从或承诺关系。",12,a.MUTED),3,3);
        a.margin(block,a.btn("核对一次到达",()->{
            if(a.busy||!current(a,p))return;
            ReadingActionSheet.confirm(a,"确认一次真实到达",lines,
                    "确认后仅按实际规则扣除费用并尝试一次到达；来者仍具有独立目标，不自动加入组织或服从。","确认到达",()->{
                if(a.busy||!current(a,p))return;
                String request=UUID.randomUUID().toString().replace("-","");
                JSONObject q=obj("op","domain_apply","id",p.world,"revision",p.revision,"rule",p.rule,"request",request,"confirmed",true,"evidence",JSONObject.NULL);
                a.runJob("正在结算确认的到达规则…",()->PythonBridge.invoke(a.getApplicationContext(),q),result->{
                    SummonRuleProtocol.Arrival arrival;
                    try{arrival=SummonRuleProtocol.confirmed(result,p,request);}
                    catch(RuntimeException invalid){
                        a.toast("未能核对完整到达回执；请重新打开世界，勿自动重试。");a.open(p.world);return;
                    }
                    applied.run(result);showArrival(a,result,arrival);
                },reason->{a.problem("到达未获得确认。请先刷新实际世界核对；不会自动重试。\n"+reason);});
            });
        }),4,2);
    }
    private static boolean current(MainActivity a,SummonRuleProtocol.Preview p){
        if(a.view==null||!p.world.equals(a.current)||a.view.optLong("revision",-1)!=p.revision){
            a.toast("世界已变化，请重新核对到达规则。");return false;}
        JSONObject rows=a.view.optJSONObject("domain");
        org.json.JSONArray rules=rows==null?null:rows.optJSONArray("rules");
        try{
            if(rules!=null)for(int i=0;i<rules.length();i++){
                JSONObject r=rules.optJSONObject(i);if(r==null||!p.rule.equals(r.optString("id")))continue;
                SummonRuleProtocol.Preview fresh=new SummonRuleProtocol.Preview(a.current,a.view,r);
                boolean same=fresh.available&&p.name.equals(fresh.name)&&p.place.equals(fresh.place)&&p.source.equals(fresh.source)&&fresh.costs.size()==p.costs.size();
                if(same)for(int j=0;j<p.costs.size();j++){
                    SummonRuleProtocol.Cost before=p.costs.get(j),after=fresh.costs.get(j);
                    if(!before.key.equals(after.key)||!before.label.equals(after.label)||before.amount!=after.amount||before.owned!=after.owned){same=false;break;}
                }
                if(!same)a.toast("费用或到达资料已变化，请重新核对。");
                return same;
            }
        }catch(RuntimeException ignored){}
        a.toast("到达规则已变化，请重新核对。");return false;
    }
    /** Optional one compact card from the fresh backend card catalogue, never
     * from the preview name or an independently fabricated actor ID/ref. */
    private static void showArrival(MainActivity a,JSONObject read,SummonRuleProtocol.Arrival actual){
        if(!actual.rosterVisible){a.toast("已有真实到达凭证；当前人物列表尚待重新读取。");return;}
        WorldDetailCard card=null;
        if(actual.cardRef!=null)try{
            for(WorldDetailCard entry:CardGallery.parsed(read.optJSONObject("display_cards"),read.optLong("revision")))
                if(entry.kind==WorldDetailCard.Kind.CHARACTER&&actual.cardRef.equals(entry.ref)&&actual.name.equals(entry.title)){card=entry;break;}
        }catch(RuntimeException ignored){}
        if(card==null){a.toast(actual.name+" 已实际到达；在人物与世界查看真实记录。");return;}
        Dialog d=new Dialog(a);d.requestWindowFeature(Window.FEATURE_NO_TITLE);
        LinearLayout box=a.col();a.pad(box,14,11);box.setBackground(a.bg(a.BAR,17));
        box.addView(a.label("实际到达",19,a.TEXT));
        a.margin(box,new CardRenderer(a,a.palette).renderCompact(card,null),5,6);
        a.margin(box,a.text("此人仍自主行动；没有自动加入组织或承诺效忠。",13,a.MUTED),6,4);
        a.margin(box,a.primary("关闭",d::dismiss),4,0);d.setContentView(box);d.show();
        Window w=d.getWindow();if(w!=null){w.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));w.setGravity(Gravity.BOTTOM);w.setLayout(Math.min(a.getResources().getDisplayMetrics().widthPixels,a.dp(610)),-2);}
    }
}
