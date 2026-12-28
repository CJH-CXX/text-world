package com.lumen.textworld;

import android.graphics.Color;
import android.view.Gravity;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.TextView;
import org.json.JSONObject;
import java.util.*;
import java.util.function.Supplier;

/** A small row until the player asks for details. Never derive a gain from a promised reward. */
final class ReaderLine {
    private ReaderLine(){}
    static String delta(JSONObject values,String fallback){
        if(values==null)return fallback;
        List<String> changes=new ArrayList<>();
        for(Iterator<String> i=values.keys();i.hasNext();){
            String key=i.next(); Object value=values.opt(key);
            if(!(value instanceof Integer||value instanceof Long))continue;
            long amount=((Number)value).longValue();
            if(amount==0)continue;
            String label;
            switch(key){
                case "tw_merit":label="贡献点";break;
                case "herbs":label="药草";break;
                case "parts":label="零件";break;
                case "food":label="食物";break;
                case "water":label="水";break;
                default:label=CardRenderer.displayName(key);
            }
            changes.add(label+" "+(amount>0?"+":"")+amount);
        }
        return changes.isEmpty()?fallback:String.join("　",changes);
    }
    static void add(MainActivity a,LinearLayout parent,String summary,Supplier<View> details){
        if(summary==null||summary.trim().isEmpty())return;
        LinearLayout wrap=a.col();
        TextView row=a.text(summary,14,a.ACCENT);
        row.setGravity(Gravity.CENTER_VERTICAL);row.setMinHeight(a.dp(44));a.pad(row,2,4);
        row.setBackground(a.ripple(Color.TRANSPARENT,5));
        row.setCompoundDrawablePadding(a.dp(8));
        row.setCompoundDrawablesWithIntrinsicBounds(null,null,new Marks("right",a.MUTED,a.dp(16)),null);
        row.setContentDescription(summary+"，展开详情");
        row.setOnClickListener(v->{
            boolean expand=wrap.getChildCount()==1;
            if(expand)a.margin(wrap,details.get(),1,7);
            else wrap.removeViewAt(1);
            row.setCompoundDrawablesWithIntrinsicBounds(null,null,new Marks(expand?"down":"right",a.MUTED,a.dp(16)),null);
            row.setContentDescription(summary+(expand?"，收起详情":"，展开详情"));
        });
        wrap.addView(row);parent.addView(wrap);
    }
}
