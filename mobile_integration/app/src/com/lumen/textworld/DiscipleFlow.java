package com.lumen.textworld;

import android.app.Dialog;
import android.graphics.Color;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.GradientDrawable;
import android.view.Gravity;
import android.view.View;
import android.view.Window;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import java.util.*;
import org.json.JSONObject;
import org.json.JSONArray;
import static com.lumen.textworld.MainActivity.obj;

/** Genuine reader/system owner view. A pending invitation is never a
 * disciple; only the addressed independent NPC may accept or reject. */
final class DiscipleFlow {
    private final MainActivity a;private final MainActivity.Done applied;
    private DiscipleProtocol.View view;private DiscipleProtocol.Options options;
    private DiscipleFlow(MainActivity host,MainActivity.Done applied){a=host;this.applied=applied;}
    static void open(MainActivity a){String page=a.page;open(a,r->{a.view=r;a.story.updated(r);a.screen(page);});}
    static void open(MainActivity a,MainActivity.Done applied){
        if(a.busy||a.isDestroyed()||a.isFinishing()||a.view==null)return;
        JSONObject d=a.view.optJSONObject("domain");
        if(d==null||!"a".equals(d.optString("owner"))||!a.view.optBoolean("portable_world")){a.toast("暂无已核验的本人领域。");return;}
        if(!DiscipleProtocol.enabled(d.optString("schema"))){RuleConfigSheet.openDisciplePolicy(a);return;}
        DiscipleFlow flow=new DiscipleFlow(a,applied);
        try{flow.view=new DiscipleProtocol.View(a.view,a.current);flow.inspect();}
        catch(RuntimeException invalid){a.toast("收徒状态尚未完整核验，请重新读取世界。");}
    }
    private boolean current(){
        return !a.busy&&!a.isDestroyed()&&!a.isFinishing()&&a.view!=null&&view.world.equals(a.current)&&view.revision==a.view.optLong("revision",-1);
    }
    private void inspect(){
        if(!current())return;
        Panel p=new Panel("正在核对自主收徒","读取实际组织、资格与全部待回应记录");p.button("等待本机核对…",null);p.open();
        a.runJob("正在核对真实收徒资料…",()->PythonBridge.invoke(a.getApplicationContext(),obj("op","rule_config_inspect","id",view.world,"revision",view.revision)),r->{
            p.close();if(!current())return;
            try{
                RuleConfigProtocol.Inspect checked=new RuleConfigProtocol.Inspect(r,view.world,view.revision);options=checked.discipleship;
                if(options==null||options.current==null||!view.policy.samePolicy(options.current))throw new IllegalArgumentException("实际许可信息不一");
                DiscipleProtocol.Qualification q=options.qualifications.get(view.policy.qualificationId());
                if((!options.groups.containsKey(view.policy.group)||q==null||!q.meets(view.policy.minimum))&&!view.targets.isEmpty())
                    throw new IllegalArgumentException("实际邀请资格不完整");
                overview();
            }catch(RuntimeException invalid){a.toast("真实组织或资格资料尚未完整核验，请刷新。");}
        },reason->{p.close();a.toast("未能核对真实收徒资料；不会发起邀约。");});
    }
    private void overview(){
        if(!current()||options==null)return;
        Panel p=new Panel("自主收徒","只有真实独立接受才建立师徒关系");
        p.note("实际登记组织："+options.groupLabel(view.policy.group));
        p.note("已生效绑定 "+view.active+" / "+view.policy.maxDisciples+"；待回应 "+view.pending+" / "+view.policy.maxPending+"。");
        p.note("原文所写亲传、旧历史人数与已登记新绑定分开保存；不意味着效忠、好感或自动获得奖励。");
        DiscipleProtocol.Qualification q=options.qualifications.get(view.policy.qualificationId());
        if(!options.groups.containsKey(view.policy.group))p.warn("原登记组织当前不符合实际创立、成员及有效条件，不能新发邀请。");
        if(q==null)p.warn("当前最低资格的真实数值尚未确认，不能新发邀请。");
        else{
            p.note("最低明确资格："+q.label+" ≥ "+view.policy.minimum+"；当前 "+q.current.toPlainString()+"。");
            if(!q.meets(view.policy.minimum))p.warn("当前实际资格尚未达标，不能发邀请。");
        }
        if(view.targets.isEmpty())p.note("暂无已核对同组织、同场、资格、容量和冷却期均符合的独立人物。");
        else p.button("提出收徒邀约",()->invite(p));
        if(view.unidentified>0)p.warn("部分实际候选姓名尚无法区分，不允许按不明确身份邀请。");
        boolean pending=false;
        for(DiscipleProtocol.Offer o:view.offers.values())if("pending".equals(o.status)){
            if(!pending){p.heading("待对方回应");pending=true;}
            LinearLayout box=p.card(view.person(o.target),DiscipleProtocol.status(o.status));
            a.margin(box,a.btn("取消此收徒邀约",()->{
                if(!current())return;
                try{DiscipleProtocol.Command cmd=DiscipleProtocol.Command.cancel(view,o.id);
                    ReadingActionSheet.confirm(a,"确认取消待回应邀约",Collections.singletonList(view.person(o.target)),
                        "只取消该份待回应邀约。若对方已经独立回应，不会强制撤回真实关系。","确认取消",()->send(cmd,p));}
                catch(RuntimeException invalid){a.toast(invalid.getMessage());}
            }),5,1);
        }
        if(!pending)p.note("目前没有待回应邀约。");
        if(!view.bindings.isEmpty()){
            p.heading("真实自主接受后的登记");
            for(DiscipleProtocol.Binding b:view.bindings.values()){
                String state="active".equals(b.state)?"实际生效的师徒关系":"实际已结束的师徒关系";
                p.card(view.person(b.target),state+" · 自主接受记录");
            }
        }
        List<DiscipleProtocol.Offer> history=new ArrayList<>();for(DiscipleProtocol.Offer o:view.offers.values())if("rejected".equals(o.status)||"cancelled".equals(o.status))history.add(o);
        history.sort((x,y)->Long.compare(y.revision,x.revision));
        if(!history.isEmpty()){p.heading("近期拒绝或取消");for(int i=0;i<Math.min(12,history.size());i++){DiscipleProtocol.Offer x=history.get(i);p.card(view.person(x.target),DiscipleProtocol.status(x.status));}}
        JSONArray paid=view.domain.optJSONArray("receipts");
        boolean heading=false;if(paid!=null)for(int i=paid.length()-1;i>=Math.max(0,paid.length()-12);i--){
            JSONObject r=paid.optJSONObject(i);JSONObject reward=r==null?null:r.optJSONObject("disciple_reward");
            if(reward==null)continue;
            if(!heading){heading=true;p.heading("近期实际收徒奖励");}
            p.card(r.optString("title","已登记有限奖励"),view.person(reward.optString("target"))+" · 已实际结算");
        }
        p.secondary("核对实际可结算规则",()->{p.close();a.screen(a.systemEnabled()?"system":"panel");});
        p.secondary("关闭",p::close);p.open();
    }
    private void invite(Panel p){
        if(!current())return;
        List<String> ids=new ArrayList<>(view.targets.keySet()),names=new ArrayList<>(view.targets.values());
        if(ids.isEmpty()){a.toast("没有真实合格且可区分的在场人物。");return;}
        ReadingActionSheet.pick(a,"选择实际受邀人物",names,"只显示后端已核对资格、同组织、同场及容量的对象。",i->{
            if(!current()||i<0||i>=ids.size())return;
            try{DiscipleProtocol.Command cmd=DiscipleProtocol.Command.invite(view,ids.get(i));
                ReadingActionSheet.confirm(a,"确认发出收徒邀约",Arrays.asList("实际受邀者："+view.person(cmd.target),"实际组织："+options.groupLabel(view.policy.group)),
                    "只提出邀约，不招募、不加入组织、不花费资产、不增加亲传或发奖励；是否接受由对方独立决定。",
                    "确认邀约",()->send(cmd,p));
            }catch(RuntimeException invalid){a.toast(invalid.getMessage());}
        });
    }
    private void send(DiscipleProtocol.Command cmd,Panel p){
        if(!current())return;
        try{if(!cmd.matches(new DiscipleProtocol.View(a.view,a.current))){a.toast("实际场景已变化，请重新核对。");return;}}
        catch(RuntimeException invalid){a.toast("真实资料已变化，请重新读取。");return;}
        String request=UUID.randomUUID().toString().replace("-","");JSONObject args=cmd.request(request);
        p.close();Panel progress=new Panel("正在核对实际收徒邀约","等待真实本机回执");
        progress.note("不自动替人物回应，不自动发奖励，不重试。");progress.dialog.setCancelable(false);progress.dialog.setCanceledOnTouchOutside(false);
        progress.button("等待真实回执…",null);progress.open();
        a.runJob("正在结算实际邀约…",()->PythonBridge.invoke(a.getApplicationContext(),args),r->{
            progress.close();
            try{
                DiscipleProtocol.View confirmed=DiscipleProtocol.confirmed(r,cmd,request);
                applied.run(r);view=confirmed;
                a.toast("invite".equals(cmd.operation)?"真实邀约已发出，等待对方独立回应。":"已取消实际待回应邀约。");
                open(a,applied);
            }catch(RuntimeException invalid){a.toast("未获得完整实际回执，请刷新世界，不自动重试。");a.open(cmd.before.world);}
        },reason->{progress.close();a.toast("真实邀约回执未核对，可能已写入；请重新读取，不自动重试。");a.open(cmd.before.world);});
    }
    private final class Panel {
        final Dialog dialog;final LinearLayout root,body,footer;
        Panel(String title,String sub){
            dialog=new Dialog(a);dialog.requestWindowFeature(Window.FEATURE_NO_TITLE);root=a.col();a.pad(root,16,12);
            GradientDrawable bg=new GradientDrawable();bg.setColor(a.BAR);float corner=a.dp(22);bg.setCornerRadii(new float[]{corner,corner,corner,corner,0,0,0,0});root.setBackground(bg);
            root.addView(a.label(title,20,a.TEXT));a.margin(root,a.text(sub,12,a.MUTED),4,8);
            ScrollView scroll=new ScrollView(a);body=a.col();scroll.addView(body,-1,-2);root.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));
            footer=a.col();root.addView(footer,-1,-2);dialog.setContentView(root,new android.view.ViewGroup.LayoutParams(-1,-1));
        }
        void open(){if(a.isDestroyed()||a.isFinishing())return;dialog.show();Window w=dialog.getWindow();if(w==null)return;
            w.setGravity(Gravity.BOTTOM|Gravity.CENTER_HORIZONTAL);w.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));w.addFlags(WindowManager.LayoutParams.FLAG_DIM_BEHIND);w.setDimAmount(a.palette.lightTheme?.28f:.46f);
            w.setLayout(Math.min(a.getResources().getDisplayMetrics().widthPixels,a.dp(610)),Math.min(a.dp(760),(int)(a.getResources().getDisplayMetrics().heightPixels*.84f)));}
        void close(){dialog.dismiss();}
        void heading(String s){a.margin(body,a.label(s,15,a.TEXT),9,4);}
        void note(String s){a.margin(body,a.text(s,13,a.MUTED),3,4);}
        void warn(String s){a.margin(body,a.text(s,14,a.WARNING),4,5);}
        void button(String s,Runnable action){Button b=a.primary(s,action==null?()->{}:action);b.setEnabled(action!=null);a.margin(footer,b,4,0);}
        void secondary(String s,Runnable action){a.margin(footer,a.btn(s,action),3,0);}
        LinearLayout card(String title,String sub){LinearLayout box=a.col();a.pad(box,11,8);box.setBackground(a.bg(a.CARD,11));box.addView(a.label(title,15,a.TEXT));
            a.margin(box,a.text(sub,13,a.MUTED),3,1);a.margin(body,box,3,5);return box;}
    }
}
