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
        JSONObject visit=row("p1","wait","去东渠","现场").put("local_step",new JSONArray().put("visit").put("东渠"));
        JSONObject follow=row("q1","wait","查看石缝","现场").put("local_step",new JSONArray().put("inspect").put("石缝"));
        mixed.put(visit).put(follow);
        SceneMenu places=new SceneMenu(mixed);
        check(places.primary==4&&places.order.subList(0,4).containsAll(Arrays.asList(4,5)),"local choices hidden behind routine wait");
        check(places.order.get(4)==0,"routine choice index changed");
        JSONObject view=new JSONObject().put("narrative_mode","native").put("scene_focus",true).put("suggested_count",0);
        SceneMenu quiet=new SceneMenu(mixed,view);
        check(quiet.primary==0,"generic actions reappeared after a self-contained reply");
        check(quiet.order.equals(Arrays.asList(0,1,2,4,5)),"lost an expandable action");
        JSONArray fork=new JSONArray().put(follow).put(visit).put(mixed.get(1)).put(mixed.get(2));
        SceneMenu current=new SceneMenu(fork,view.put("suggested_count",2));
        check(current.primary==2&&current.order.equals(Arrays.asList(0,1,2,3)),"local fork displaced by unrelated suggestions");
        SceneMenu old=new SceneMenu(fork,view.put("narrative_mode","legacy"));
        check(old.primary==4,"legacy presentation changed");
        System.out.println("PASS 11 SceneMenu assertions including quiet chapters, local choices and stable indices.");
    }
}
