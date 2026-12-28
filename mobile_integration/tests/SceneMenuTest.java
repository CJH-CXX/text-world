package com.lumen.textworld;

import org.json.JSONArray;
import org.json.JSONObject;
import java.util.Arrays;

public final class SceneMenuTest {
    static JSONObject row(String id,String kind,String label,String category)throws Exception {
        return new JSONObject().put("id",id).put("label",label).put("category",category)
            .put("action",new JSONObject().put("kind",kind));
    }
    static void check(boolean value,String description){
        if(!value)throw new AssertionError(description);
    }
    public static void main(String[] args)throws Exception{
        JSONArray routine=new JSONArray();
        routine.put(row("r1","rest","休息","日常"));
        routine.put(row("r2","wait","等待","日常"));
        routine.put(row("r3","move","前往山门","移动"));
        routine.put(row("r4","sleep","睡觉","日常"));
        SceneMenu fallback=new SceneMenu(routine);
        check(fallback.primary==3,"ordinary-only scene hides valid actions");
        check(fallback.order.equals(Arrays.asList(0,1,2,3)),"server indices lost");
        JSONArray mixed=new JSONArray().put(row("r1","rest","休息","日常"))
            .put(row("s1","research","研究功法","成长"))
            .put(row("s2","civ_job","调查药园","工作"))
            .put(row("s1","research","重复","成长"));
        SceneMenu menu=new SceneMenu(mixed);
        check(menu.primary==2,"ordinary actions displaced meaningful choices");
        check(menu.order.equals(Arrays.asList(1,2,0)),"ranking or identity deduplication failed");
        check(new SceneMenu(new JSONArray()).primary==0,"fabricated choices");
        System.out.println("PASS 5 SceneMenu assertions: ordinary fallback, true indices, diversity, duplicate identity, empty scene.");
    }
}
