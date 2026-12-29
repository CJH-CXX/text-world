package com.lumen.textworld;

import org.json.JSONArray;
import org.json.JSONObject;
import java.util.*;

/** Presentation order only. Every entry keeps its original server index, ID and guard. */
final class SceneMenu {
    final List<Integer> order=new ArrayList<>();
    final int primary;
    private static final Set<String> ROUTINE=new HashSet<>(Arrays.asList(
            "move","rest","wait","sleep","civ_consume","civ_deposit","civ_withdraw","civ_practice_cancel"));
    private static String kind(JSONObject row){
        JSONObject x=row==null?null:row.optJSONObject("action");
        return x==null?"":x.optString("kind");
    }
    private static boolean routine(JSONObject row){
        String kind=kind(row);
        // Local discoveries spend a normal time interval, but their
        // destination or active lead is a distinct, server-bound choice.
        JSONArray step=row.optJSONArray("local_step");
        if("wait".equals(kind)&&step!=null&&step.length()==2&&!step.optString(1).isEmpty()
                &&("visit".equals(step.optString(0))||"inspect".equals(step.optString(0))))return false;
        if(ROUTINE.contains(kind))return true;
        JSONObject x=row.optJSONObject("action");
        if("civ_harvest".equals(kind)||"civ_buy".equals(kind)){
            String material=x.optString("resource");
            if("water".equals(material)||"food".equals(material))return true;
        }
        return "say".equals(kind)&&"你好。".equals(x.optString("text"));
    }
    private static String intent(JSONObject row){
        JSONObject action=row.optJSONObject("action");String kind=kind(row);
        if("say".equals(kind)){
            JSONArray people=action.optJSONArray("targets");
            if(people!=null&&people.length()==1)return "talk:"+people.optString(0);
        }
        if("civ_socialize".equals(kind))return "talk:"+action.optString("target");
        return kind+":"+row.optString("label");
    }
    SceneMenu(JSONArray rows){this(rows,null);}
    SceneMenu(JSONArray rows,JSONObject view){
        Set<String> seenIds=new HashSet<>(),intents=new HashSet<>(),labels=new HashSet<>();
        Map<String,Integer> categories=new HashMap<>();
        List<Integer> all=new ArrayList<>();
        for(int i=0;i<rows.length();i++){
            JSONObject item=rows.optJSONObject(i);
            if(item==null||kind(item).isEmpty()||item.optString("label").trim().isEmpty())continue;
            String id=item.optString("id");
            if(id.isEmpty()||seenIds.add(id))all.add(i);
        }
        // A native chapter can legitimately end without a decision. Never
        // backfill a quiet scene from the full catalogue, even if it is long.
        if(view!=null&&view.optBoolean("scene_focus",false)&&"native".equals(view.optString("narrative_mode"))){
            int count=Math.max(0,Math.min(5,view.optInt("suggested_count",0)));
            order.addAll(all);
            int n=0;
            for(int index:all)if(index<count)n++;
            primary=n;
            return;
        }
        // Respect the engine's actor-scoped ranking within a category. Show breadth
        // before another similar interaction. Never invent options to fill a quota.
        for(int round=1;round<=2;round++){
            for(int index:all){
                if(order.size()>=5)break;
                JSONObject item=rows.optJSONObject(index);
                String category=item.optString("category",kind(item));
                String label=item.optString("label"),meaning=intent(item);
                if(routine(item)||labels.contains(label)||intents.contains(meaning)||
                        categories.getOrDefault(category,0)>=round)continue;
                if("say".equals(kind(item))&&intents.contains("words:"+item.optJSONObject("action").optString("text")))continue;
                if("say".equals(kind(item)))intents.add("words:"+item.optJSONObject("action").optString("text"));
                order.add(index);labels.add(label);intents.add(meaning);
                categories.put(category,round);
            }
        }
        // If the engine offers only ordinary actions, keep a usable menu
        // rather than hiding every valid choice behind an expansion control.
        if(order.isEmpty()){
            for(int index:all){
                JSONObject item=rows.optJSONObject(index);
                String label=item.optString("label"),meaning=intent(item);
                if(labels.contains(label)||intents.contains(meaning))continue;
                order.add(index);labels.add(label);intents.add(meaning);
                if(order.size()>=3)break;
            }
        }
        primary=order.size();
        for(int i:all)if(!order.contains(i))order.add(i);
    }
    static String conflict(Collection<JSONObject> chosen,JSONObject next){
        if(chosen.size()>=5)return "一次最多选 5 项行动";
        for(JSONObject previous:chosen){
            if("stop_after".equals(previous.optString("plan_policy")))return "这项行动会结束当前场景，请将它放在最后。";
            if(intent(previous).equals(intent(next)))return "这两项意图相同，请先选其中一项。";
            if("civ_join".equals(kind(previous))&&"civ_join".equals(kind(next)))return "请先确认一项身份变更。";
        }
        return "";
    }
}
