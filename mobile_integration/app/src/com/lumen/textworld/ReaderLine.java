package com.lumen.textworld;

import android.graphics.Color;
import android.view.Gravity;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.TextView;
import org.json.JSONObject;
import org.json.JSONArray;
import java.util.*;
import java.util.function.Supplier;

/** A small row until the player asks for details. Never derive a gain from a promised reward. */
final class ReaderLine {
    private ReaderLine(){}
    /** Current world and revision only: catalogue labels never imply ownership or quantity. */
    static Map<String,String> shopNames(JSONObject view,String world){
        Map<String,String> names=new HashMap<>();
        if(view==null||world==null||world.isEmpty()||!world.equals(view.optString("id")))return names;
        JSONObject panel=view.optJSONObject("panel");
        if(panel==null||!panel.optBoolean("system_enabled")||panel.optLong("revision",-1)!=view.optLong("revision",-2))return names;
        JSONArray groups=panel.optJSONArray("panels");
        if(groups==null)return names;
        Set<String> conflicts=new HashSet<>();
        for(int i=0;i<groups.length();i++){
            JSONObject group=groups.optJSONObject(i);
            if(group==null||!"system".equals(group.optString("scope"))||!"system.shop".equals(group.optString("id")))continue;
            JSONArray rows=group.optJSONArray("rows");if(rows==null)continue;
            for(int j=0;j<rows.length();j++){
                JSONObject row=rows.optJSONObject(j);
                if(row==null||!(row.opt("item") instanceof String)||!(row.opt("label") instanceof String))continue;
                String item=row.optString("item"),name=row.optString("label").trim();
                if(item.isEmpty()||name.isEmpty()||name.length()>60||name.indexOf('\n')>=0||name.indexOf('\r')>=0)continue;
                if(names.containsKey(item)&&!names.get(item).equals(name))conflicts.add(item);
                names.put(item,name);
            }
        }
        for(String item:conflicts)names.remove(item);
        return names;
    }
    private static boolean localizedResourceKey(String key){
        if(key.isEmpty()||key.length()>60||!key.equals(key.trim()))return false;
        boolean han=false;
        for(int pos=0;pos<key.length();){
            int c=key.codePointAt(pos);pos+=Character.charCount(c);
            if(Character.UnicodeScript.of(c)==Character.UnicodeScript.HAN){han=true;continue;}
            if(Character.isDigit(c)||" ·　（）()《》、・－-".indexOf(c)>=0)continue;
            return false;
        }
        return han;
    }
    static String resource(String key,Map<String,String> names){
        switch(key){
            case "tw_merit":return "贡献点";
            case "herbs":return "药草";
            case "parts":return "零件";
            case "food":return "食物";
            case "water":return "水";
            case "wood":return "木材";
            case "materials":return "材料";
            default:
                String name=names.get(key);
                if(name!=null&&!name.equals(key))return name;
                String label=CardRenderer.displayName(key);
                return !label.equals(key)||localizedResourceKey(key)?label:"物品";
        }
    }
    static String delta(JSONObject values,String fallback,Map<String,String> names){
        if(values==null)return fallback;
        List<String> changes=new ArrayList<>();
        for(Iterator<String> i=values.keys();i.hasNext();){
            String key=i.next();Object value=values.opt(key);
            if(!(value instanceof Integer||value instanceof Long))continue;
            long amount=((Number)value).longValue();if(amount==0)continue;
            changes.add(resource(key,names)+" "+(amount>0?"+":"")+amount);
        }
        return changes.isEmpty()?fallback:String.join("　",changes);
    }
    static String receipt(JSONObject event,Map<String,String> names){
        String title=event.optString("title").trim();
        String summary=delta(event.optJSONObject("delta"),"",names);
        JSONObject effect=event.optJSONObject("effect");
        if(effect!=null&&"knowledge".equals(effect.optString("kind"))){
            String topic=effect.optString("topic"),label=CardRenderer.displayName(topic);
            if(!topic.isEmpty()&&(!topic.equals(label)||localizedResourceKey(topic)))
                summary+=(summary.isEmpty()?"":"　")+"研读 · "+label;
        }
        return summary.isEmpty()?title:summary;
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
