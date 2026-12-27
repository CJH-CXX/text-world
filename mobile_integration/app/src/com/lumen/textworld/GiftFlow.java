package com.lumen.textworld;

import android.app.Dialog;
import android.graphics.Color;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.GradientDrawable;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.view.Window;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import org.json.JSONObject;
import java.util.*;
import java.util.function.Consumer;
import static com.lumen.textworld.RuleConfigProtocol.*;

/** Owner-visible gift invitations are escrow, never automatically accepted.
 * Only actual kernel receipts can show a transferred gift or a paid return. */
final class GiftFlow {
    private final MainActivity a;
    private final MainActivity.Done applied;
    private GiftProtocol.View view;

    static void open(MainActivity a){
        String destination=a.page;
        open(a,result->{a.view=result;a.story.updated(result);a.screen(destination);});
    }
    static void open(MainActivity a,MainActivity.Done applied){
        if(a.busy||a.isFinishing()||a.isDestroyed()||a.view==null)return;
        JSONObject domain=a.view.optJSONObject("domain");
        if(domain==null||!"a".equals(domain.optString("owner"))){a.toast("当前没有已确认的本人领域账本。");return;}
        if(!DiscipleProtocol.giftEnabled(domain.optString("schema"))){RuleConfigSheet.openPolicy(a);return;}
        GiftFlow flow=new GiftFlow(a,applied);
        try{flow.view=new GiftProtocol.View(a.view,a.current);flow.overview();}
        catch(RuntimeException invalid){a.problem("当前赠礼状态尚未完整核验，请重新读取世界。\n"+safe(invalid.getMessage()));}
    }
    private GiftFlow(MainActivity a,MainActivity.Done applied){this.a=a;this.applied=applied;}
    private boolean current(){
        return !a.busy&&!a.isFinishing()&&!a.isDestroyed()&&a.view!=null&&view.world.equals(a.current)&&a.view.optLong("revision",-1)==view.revision;
    }
    private static String safe(String raw){
        if(raw==null||raw.trim().isEmpty()||raw.length()>800||raw.contains("Traceback")||raw.contains("Bearer ")||raw.contains("/workspace/"))
            return "尚未获得完整回执。";
        return raw;
    }
    private void overview(){
        if(!current())return;
        Panel p=new Panel("赠礼邀约","真实库存锁定 · 对方独立决定");
        String count=view.pendingCount==null?"实际待回应总量未提供":("待回应 "+view.pendingCount+" / "+view.policy.maxPending+" 份");
        p.note(count+"；单次最多 "+view.policy.maxQuantity+" 份。");
        p.note("提出邀约只锁定本人有限库存。对方可独立接受或拒绝；未回应并不代表礼物已送出。");
        if(view.pendingCount==null||view.lockedByItem==null)p.note("目前只显示后端提供的近期邀约；完整锁定总量未提供，不从近期记录猜测。");
        final List<GiftProtocol.Item> stock=available();
        if(view.targetChoices().isEmpty())p.warn("当前没有可明确区分的实际在场受赠人物。");
        else if(stock.isEmpty())p.warn("当前没有明确可用的领域随身物资。");
        else if(view.full())p.warn("待回应邀约达到已确认上限。等待对方自行回应，或明确取消一份待回应邀约。");
        else p.button("提出赠礼邀约",()->{p.close();invite();});
        if(view.targetChoices().size()<view.recipients.size())p.note("同名且未能区分的在场人物不会成为默认赠礼目标。");
        // Keep the full inventory in the existing state panel. Only display
        // actual nonzero locked totals here, not the entire carried inventory.
        if(view.lockedByItem!=null){
            boolean heading=false;
            for(GiftProtocol.Item item:view.inventory.values())if(item.locked!=null&&item.locked>0){
                if(!heading){p.heading("当前真实锁定");heading=true;}
                p.row(item.label,"已锁定 "+item.locked+" · 本人可用 "+amount(item.available),null);
            }
        }
        boolean pending=false;
        for(GiftProtocol.Offer offer:view.offers.values())if("pending".equals(offer.status)){
            if(!pending){p.heading("等待对方回应");pending=true;}
            LinearLayout card=p.card(offer.label+" × "+offer.quantity,view.person(offer.target)+" · "+GiftProtocol.stateLabel(offer.status));
            a.margin(card,a.text("发出于 "+a.clockTime((int)Math.min(Integer.MAX_VALUE,offer.time)),12,a.MUTED),2,1);
            a.margin(card,a.btn("取消此邀约并恢复库存",()->{
                if(!current())return;GiftProtocol.Command command;
                try{command=GiftProtocol.Command.cancel(view,offer.id);}catch(RuntimeException bad){a.toast(safe(bad.getMessage()));return;}
                ReadingActionSheet.confirm(a,"确认取消待回应邀约",
                    Arrays.asList(view.person(offer.target),offer.label+" × "+offer.quantity,"本人当前可用 "+command.availableBefore),
                    "仅取消该份实际待回应的邀约；如果先被对方回应则不强行取消。后端确认后才恢复锁定库存。",
                    "确认取消",()->send(command,p));
            }),4,0);
        }
        if(!pending)p.note("当前清单没有待回应的邀约。");
        List<GiftProtocol.Offer> history=new ArrayList<>();
        for(GiftProtocol.Offer offer:view.offers.values())if(!"pending".equals(offer.status))history.add(offer);
        history.sort((x,y)->Long.compare(y.created,x.created));
        if(!history.isEmpty()){
            p.heading("近期已回应或取消");
            for(int i=0;i<Math.min(10,history.size());i++){
                GiftProtocol.Offer gift=history.get(i);String status=GiftProtocol.stateLabel(gift.status);
                // The visible offer state is a replayed actual state. A
                // recent receipt may have aged out; never invent its details.
                if(!view.hasReply(gift))status+="（较早记录；近期凭证未列出）";
                p.row(gift.label+" × "+gift.quantity,view.person(gift.target)+" · "+status,null);
            }
        }
        if(!view.returned.isEmpty()){
            p.heading("近期已确认的返还");
            for(int i=view.returned.size()-1;i>=Math.max(0,view.returned.size()-8);i--){
                GiftProtocol.Returned r=view.returned.get(i);
                p.row(r.title,android.text.TextUtils.join("；",r.changes)+" · 已实际结算",null);
            }
        }
        if(!view.eligibleReturns.isEmpty()){
            p.heading("尚未领取的真实返还");
            for(String r:view.eligibleReturns)p.note(r);
            p.note("对方实际接受只是可核对证据；奖励须按已有有限规则另行结算，不自动发放。");
            p.secondary("查看当前可结算规则",()->{p.close();a.screen(a.systemEnabled()?"system":"panel");});
        }
        p.secondary("调整赠礼许可",()->{p.close();RuleConfigSheet.openPolicy(a);});
        p.secondary("关闭",p::close);
        p.open();
    }
    private List<GiftProtocol.Item> available(){
        return view.availableItems();
    }
    private void invite(){
        if(!current())return;
        Panel panel=new Panel("提出实际赠礼邀约","只从本人当前可用库存选择");
        panel.note("对方接受前不会取得礼物；取消或拒绝时恢复实际锁定数量。");
        final String[] who={null},item={null};
        Button target=a.btn("选择当前在场人物",()->{});
        target.setOnClickListener(v->{
            List<String> ids=new ArrayList<>(),labels=new ArrayList<>();
            for(Map.Entry<String,String> e:view.targetChoices().entrySet()){ids.add(e.getKey());labels.add(e.getValue());}
            if(labels.isEmpty()){a.toast("暂无实际在场人物");return;}
            pick("选择实际受赠者",labels,i->{who[0]=ids.get(i);target.setText(labels.get(i));});
        });
        a.margin(panel.body,a.text("受赠人物",13,a.MUTED),5,3);a.margin(panel.body,target,0,5);
        Button material=a.btn("选择已知可用物资",()->{});
        material.setOnClickListener(v->{
            List<GiftProtocol.Item> options=available();List<String> labels=new ArrayList<>();
            for(GiftProtocol.Item x:options)labels.add(x.label+" · 可用 "+x.available+(x.locked==null?"":" · 已锁定 "+x.locked));
            if(labels.isEmpty()){a.toast("暂无确知可用物资");return;}
            pick("选择真实物资",labels,i->{GiftProtocol.Item picked=options.get(i);item[0]=picked.id;material.setText(labels.get(i));});
        });
        a.margin(panel.body,a.text("实际赠礼物资",13,a.MUTED),5,3);a.margin(panel.body,material,0,5);
        EditText quantity=new EditText(a);quantity.setSaveEnabled(false);quantity.setSingleLine(true);
        quantity.setTextSize(16);quantity.setTextColor(a.TEXT);quantity.setHintTextColor(a.MUTED);quantity.setHint("1–"+view.policy.maxQuantity+"，请明确填写");
        quantity.setInputType(InputType.TYPE_CLASS_NUMBER);quantity.setBackground(a.bg(a.CARD,9));a.pad(quantity,11,7);a.styleControl(quantity);
        a.margin(panel.body,a.text("锁定数量",13,a.MUTED),5,3);a.margin(panel.body,quantity,0,5);
        panel.button("核对赠礼邀约",()->{
            if(!current())return;
            try{
                Long value=positive(quantity.getText().toString(),view.policy.maxQuantity,"赠礼数量");
                if(value==null||who[0]==null||item[0]==null)throw invalid("请选择实际受赠者、物资及明确数量。");
                GiftProtocol.Command command=GiftProtocol.Command.invite(view,who[0],item[0],value);
                a.hideKeyboard();
                ReadingActionSheet.confirm(a,"确认提出赠礼邀约",
                    Arrays.asList("实际受赠者："+view.person(command.target),command.label+" × "+command.quantity,
                        "本人可用 "+command.availableBefore+"；如结算成功将变为 "+(command.availableBefore-command.quantity)),
                    "只锁定这份实际物品并发出邀约；来者是否接受由本人独立决定，不自动付款或领取返还。",
                    "确认邀约",()->send(command,panel));
            }catch(RuntimeException bad){panel.feedback(safe(bad.getMessage()));}
        });
        panel.secondary("返回邀约",()->{panel.close();overview();});panel.open();
    }
    private void pick(String title,List<String> labels,Consumer<Integer> selection){
        if(labels.size()<=60){
            ReadingActionSheet.pick(a,title,labels,"来自当前真实可见记录，不猜测持有或人物。",selection::accept);
            return;
        }
        Panel panel=new Panel(title,"输入可见名称查找真实记录");
        EditText filter=new EditText(a);filter.setSingleLine(true);filter.setSaveEnabled(false);filter.setHint("查找名称");filter.setTextSize(15);filter.setTextColor(a.TEXT);
        filter.setHintTextColor(a.MUTED);filter.setBackground(a.bg(a.CARD,8));a.pad(filter,10,5);a.styleControl(filter);panel.body.addView(filter);
        LinearLayout rows=a.col();panel.body.addView(rows);
        Runnable refresh=()->{
            rows.removeAllViews();String query=filter.getText().toString().trim().toLowerCase(Locale.ROOT);int matches=0;
            for(int i=0;i<labels.size();i++)if(labels.get(i).toLowerCase(Locale.ROOT).contains(query)){
                if(matches++>=60)continue;final int index=i;a.margin(rows,a.btn(labels.get(i),()->{panel.close();selection.accept(index);}),2,2);
            }
            if(matches==0)a.margin(rows,a.text("没有匹配的真实记录。",13,a.MUTED),3,2);
            if(matches>60)a.margin(rows,a.text("请继续输入名称筛选，其余 "+(matches-60)+" 项。",13,a.MUTED),3,2);
        };
        filter.addTextChangedListener(new android.text.TextWatcher(){public void beforeTextChanged(CharSequence s,int st,int co,int af){} public void onTextChanged(CharSequence s,int st,int b,int n){refresh.run();} public void afterTextChanged(android.text.Editable e){}});
        refresh.run();panel.secondary("取消",panel::close);panel.open();
    }
    private void send(GiftProtocol.Command command,Panel author){
        if(!current())return;
        try{GiftProtocol.View latest=new GiftProtocol.View(a.view,a.current);if(!command.matches(latest)){a.toast("库存、人物或邀约状态已变化，请重新核对。");return;}}
        catch(RuntimeException invalid){a.toast("赠礼状态无法核验，请重新读取。");return;}
        String request=UUID.randomUUID().toString().replace("-","");
        author.close();
        Panel progress=new Panel("正在核对赠礼","等待实际结算回执");
        progress.note("不自动重试，不替对方决定。");progress.dialog.setCancelable(false);progress.dialog.setCanceledOnTouchOutside(false);
        progress.button("等待真实回执…",null);progress.open();
        JSONObject q=command.command(request);
        a.runJob("正在核对实际赠礼记录…",()->PythonBridge.invoke(a.getApplicationContext(),q),result->{
            if(!progress.visible())return;
            try{
                GiftProtocol.View verified=GiftProtocol.confirmed(result,command,request);
                progress.close();
                applied.run(result);
                view=verified;
                a.toast("invite".equals(command.operation)?"实际邀约已发出，物资已锁定，等待对方独立回应。":"实际邀约已取消，锁定库存已恢复。");
                if(current())overview();
            }catch(RuntimeException invalid){failure(progress,invalid.getMessage());}
        },reason->{if(progress.visible())failure(progress,reason);});
    }
    private void failure(Panel p,String reason){
        p.dialog.setCancelable(true);p.body.removeAllViews();p.footer.removeAllViews();
        p.warn(safe(reason));p.note("没有获得可核对的完整回执。交易可能已完成，请重新读取世界和实际库存；不自动重试。");
        p.button("重新读取世界",()->{p.close();a.open(view.world);});p.secondary("关闭",p::close);
    }

    private final class Panel {
        final Dialog dialog;final LinearLayout root,body,footer;final TextView feedback;
        Panel(String title,String sub){
            dialog=new Dialog(a);dialog.requestWindowFeature(Window.FEATURE_NO_TITLE);
            root=a.col();a.pad(root,16,12);GradientDrawable bg=new GradientDrawable();bg.setColor(a.BAR);
            float r=a.dp(22);bg.setCornerRadii(new float[]{r,r,r,r,0,0,0,0});root.setBackground(bg);
            root.addView(a.label(title,20,a.TEXT));a.margin(root,a.text(sub,12,a.MUTED),4,8);
            ScrollView scroll=new ScrollView(a);body=a.col();scroll.addView(body,-1,-2);
            root.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));
            footer=a.col();feedback=a.text("",13,a.WARNING);feedback.setVisibility(View.GONE);footer.addView(feedback);
            root.addView(footer,-1,-2);dialog.setContentView(root,new android.view.ViewGroup.LayoutParams(-1,-1));
        }
        void open(){if(a.isDestroyed()||a.isFinishing())return;dialog.show();Window w=dialog.getWindow();if(w==null)return;
            w.setGravity(Gravity.BOTTOM|Gravity.CENTER_HORIZONTAL);w.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));w.addFlags(WindowManager.LayoutParams.FLAG_DIM_BEHIND);
            w.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);w.setLayout(Math.min(a.getResources().getDisplayMetrics().widthPixels,a.dp(610)),
                Math.min(a.dp(760),(int)(a.getResources().getDisplayMetrics().heightPixels*.84f)));
        }
        boolean visible(){return dialog.isShowing()&&!a.isDestroyed()&&!a.isFinishing();}
        void close(){dialog.dismiss();}
        void button(String title,Runnable run){Button b=a.primary(title,run==null?()->{}:run);b.setEnabled(run!=null);a.margin(footer,b,4,0);}
        void secondary(String title,Runnable run){a.margin(footer,a.btn(title,run),3,0);}
        void heading(String title){a.margin(body,a.label(title,15,a.TEXT),10,4);}
        void note(String t){a.margin(body,a.text(t,13,a.MUTED),4,4);}
        void warn(String t){a.margin(body,a.text(t,14,a.WARNING),4,4);}
        void feedback(String t){feedback.setText(t);feedback.setVisibility(t.isEmpty()?View.GONE:View.VISIBLE);}
        LinearLayout card(String title,String subtitle){
            LinearLayout box=a.col();a.pad(box,11,8);box.setBackground(a.bg(a.CARD,11));box.addView(a.label(title,15,a.TEXT));
            if(subtitle!=null)a.margin(box,a.text(subtitle,13,a.MUTED),4,1);a.margin(body,box,3,5);return box;
        }
        void row(String title,String subtitle,Runnable click){LinearLayout box=card(title,subtitle);if(click!=null)a.click(box,click);}
    }
}
