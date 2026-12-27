package com.lumen.textworld;

import android.view.Gravity;
import android.widget.LinearLayout;
import android.widget.TextView;
import org.json.JSONObject;
import java.util.*;
import java.util.function.BooleanSupplier;
import java.util.function.Consumer;

/** Small reader entry and one actual preview/confirmation sheet. No background
 * task, no automatic retry, no separate model call or imagined realm. */
final class PracticeGoalFlow {
    private PracticeGoalFlow(){}
    static void render(MainActivity a,LinearLayout parent,BooleanSupplier allowed,Consumer<PracticeGoalProtocol.Preview> submit){
        if(a.view==null||a.busy||!"reader".equals(a.page))return;
        if(!a.view.has("practice_goals"))return;
        final PracticeGoalProtocol.Catalogue catalogue;
        try{catalogue=new PracticeGoalProtocol.Catalogue(a.view,a.current);}
        catch(RuntimeException invalid){
            a.margin(parent,a.text("当前修习资料未完整核对，刷新后再选择。",13,a.WARNING),3,3);return;
        }
        if(catalogue.goals.isEmpty())return;
        String title=catalogue.goals.size()==1
            ?(catalogue.goals.get(0).paid?"继续已支付修习":"阶段目标")+" · "+catalogue.goals.get(0).display()
            :"阶段目标 · 查看实际可修习项目";
        TextView row=a.text(title,14,a.ACCENT);row.setGravity(Gravity.CENTER_VERTICAL);
        a.pad(row,7,8);row.setMinHeight(a.dp(44));row.setBackground(a.ripple(a.CARD,9));
        a.click(row,()->{
            if(!allowed.getAsBoolean())return;
            if(catalogue.goals.size()==1)preview(a,catalogue,catalogue.goals.get(0),allowed,submit);
            else{
                List<String> choices=new ArrayList<>();for(PracticeGoalProtocol.Goal g:catalogue.goals)choices.add(g.display());
                ReadingActionSheet.pick(a,"选择实际阶段目标",choices,"按当前世界已登记的修习项目，不会自动开始。",index->{
                    if(index>=0&&index<catalogue.goals.size()&&allowed.getAsBoolean())preview(a,catalogue,catalogue.goals.get(index),allowed,submit);
                });
            }
        });
        a.margin(parent,row,1,5);
    }
    private static boolean still(MainActivity a,PracticeGoalProtocol.Catalogue c){
        return !a.isFinishing()&&!a.isDestroyed()&&a.view!=null&&"reader".equals(a.page)&&
            c.world.equals(a.current)&&c.revision==a.view.optInt("revision",-1);
    }
    private static void preview(MainActivity a,PracticeGoalProtocol.Catalogue catalogue,PracticeGoalProtocol.Goal g,BooleanSupplier allowed,Consumer<PracticeGoalProtocol.Preview> submit){
        if(!still(a,catalogue)||!allowed.getAsBoolean()){a.toast("当前场景已变化，请重新选择阶段。");return;}
        final JSONObject query=catalogue.previewRequest(g); // Always local; no key or online flag.
        a.runJob("正在核对实际阶段与材料…",()->PythonBridge.invoke(a.getApplicationContext(),query),response->{
            if(!still(a,catalogue)||!allowed.getAsBoolean()){a.toast("场景已变化，未开始修习。");return;}
            final PracticeGoalProtocol.Preview p;
            try{p=new PracticeGoalProtocol.Preview(response,catalogue,g);
                if(!p.matches(a.view,a.current))throw new IllegalArgumentException("当前条件已变化，请重新预览。");}
            catch(RuntimeException invalid){a.toast("无法核对实际阶段授权。请刷新当前世界。");return;}
            final boolean online=a.useApi;
            ReadingActionSheet.confirm(a,g.paid?"确认继续已付修习":"确认阶段修习",
                p.lines(online),"只推进所选阶段的实际有限修习。遇到新事件、紧急需求、条件变化、瓶颈或你停止便暂停；不替你作新决定。已结算部分保留。",
                g.paid?"确认继续":"确认开始",()->{
                    if(a.useApi!=online||!still(a,catalogue)||!allowed.getAsBoolean()||!p.matches(a.view,a.current)){
                        a.toast("当前条件已变化，必须重新预览阶段。");return;
                    }
                    submit.accept(p);
                });
        },reason->a.toast("未获得修习预览；世界未推进。请刷新后重试。"));
    }
}
