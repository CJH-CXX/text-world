package com.lumen.textworld;

import android.graphics.Color;
import android.view.Gravity;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.TextView;
import org.json.JSONObject;
import java.util.List;
import java.util.function.Consumer;

/** Small read-only continuation controls. Imported suggestions are not action IDs. */
final class ImportedSceneUi {
    private ImportedSceneUi(){}
    static boolean portable(MainActivity a){
        return a.view!=null&&Boolean.TRUE.equals(a.view.opt("portable_world"));
    }
    static void header(MainActivity a,LinearLayout parent){
        if(!portable(a))return;
        final String world=a.current;
        JSONObject c=a.view.optJSONObject("portable_continuation");
        LinearLayout bar=a.row();a.pad(bar,2,0);
        if(c!=null&&Boolean.TRUE.equals(c.opt("can_continue_import"))){
            a.flex(bar,a.text("接续档案",15,a.TEXT));
        }else{
            bar.addView(new View(a),new LinearLayout.LayoutParams(0,1,1));
        }
        TextView archive=link(a,"历史档案",()->{
            if(a.busy){a.toast("请等当前操作完成后再阅读历史档案");return;}
            if(world.equals(a.current)&&portable(a))ArchiveReader.open(a,world);
        });
        bar.addView(archive,-2,-2);a.margin(parent,bar,1,3);
    }
    static void suggestions(MainActivity a,LinearLayout parent,Consumer<String> fill){
        if(!portable(a))return;
        List<String> choices=ImportProtocol.pendingChoices(a.view);
        if(choices.isEmpty())return;
        final String world=a.current;final int revision=a.view.optInt("revision",-1);
        a.margin(parent,link(a,"原档待选 "+choices.size()+" 项",()->{
            if(a.busy||!world.equals(a.current)||a.view==null||a.view.optInt("revision",-1)!=revision)return;
            ReadingActionSheet.pick(a,"原档中未执行的选择",choices,
                "选择一项只填写输入框；发送时按当前规则重新核对，不会直接执行原档旧指令。",i->{
                    if(i<0||i>=choices.size()||a.busy||!world.equals(a.current)||a.view==null||
                       a.view.optInt("revision",-1)!=revision||
                       !ImportProtocol.pendingChoices(a.view).contains(choices.get(i))){
                        a.toast("当前场景已经变化，请使用最新行动建议。");return;
                    }
                    fill.accept(choices.get(i));
                });
        }),2,1);
    }
    private static TextView link(MainActivity a,String label,Runnable run){
        TextView t=a.text(label,13,a.ACCENT);a.pad(t,8,6);t.setGravity(Gravity.CENTER_VERTICAL);
        t.setMinHeight(a.dp(36));t.setBackground(a.ripple(Color.TRANSPARENT,7));a.click(t,run);return t;
    }
}
