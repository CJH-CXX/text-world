package com.lumen.textworld;

import org.json.JSONObject;
import java.util.*;
import java.util.function.BooleanSupplier;
import java.util.function.Consumer;

/** Small reader entry and one actual preview/confirmation sheet. No background
 * task, no automatic retry, no separate model call or imagined realm. */
final class PracticeGoalFlow {
    private PracticeGoalFlow(){}
    /** Visible even when ordinary action suggestions are collapsed. Never
     * invent a training entry from genre or an unvalidated server field. */
    static String entryLabel(MainActivity a){
        if(a.view==null||a.busy||!"reader".equals(a.page)||!a.view.has("practice_goals"))return "";
        try{
            PracticeGoalProtocol.Catalogue c=new PracticeGoalProtocol.Catalogue(a.view,a.current);
            if(c.goals.isEmpty())return "";
            if(c.goals.size()!=1)return "阶段目标 · 查看实际可修习项目";
            PracticeGoalProtocol.Goal g=c.goals.get(0);
            return (g.paid?"继续已支付修习":"阶段目标")+" · "+g.label;
        }catch(RuntimeException invalid){return "";}
    }
    static void open(MainActivity a,BooleanSupplier allowed,Consumer<PracticeGoalProtocol.Preview> submit){
        if(!allowed.getAsBoolean())return;
        final PracticeGoalProtocol.Catalogue catalogue;
        try{catalogue=new PracticeGoalProtocol.Catalogue(a.view,a.current);}
        catch(RuntimeException invalid){a.toast("修习资料已变化，请刷新后重试。");return;}
        if(catalogue.goals.isEmpty())return;
        if(catalogue.goals.size()==1)preview(a,catalogue,catalogue.goals.get(0),allowed,submit);
        else{
            List<String> choices=new ArrayList<>();
            for(PracticeGoalProtocol.Goal g:catalogue.goals)choices.add(g.display());
            ReadingActionSheet.pick(a,"选择阶段目标",choices,"选择后可核对所需时间和材料。",index->{
                if(index>=0&&index<catalogue.goals.size()&&allowed.getAsBoolean())preview(a,catalogue,catalogue.goals.get(index),allowed,submit);
            });
        }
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
