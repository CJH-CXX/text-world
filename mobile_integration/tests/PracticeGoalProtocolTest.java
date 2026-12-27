package com.lumen.textworld;
import org.json.*;
import java.nio.file.*;
import java.nio.charset.StandardCharsets;
import java.util.*;

public final class PracticeGoalProtocolTest{
    static int assertions;
    interface Run{void run()throws Exception;}
    static void ok(boolean b,String what){assertions++;if(!b)throw new AssertionError(what);}
    static void bad(Run r,String what)throws Exception{assertions++;try{r.run();}catch(IllegalArgumentException expected){return;}throw new AssertionError("accepted "+what);}
    static JSONObject copy(JSONObject x)throws Exception{return new JSONObject(x.toString());}
    static JSONObject edit(JSONObject x,String key,Object value)throws Exception{return copy(x).put(key,value);}
    static PracticeGoalProtocol.Catalogue cat(JSONObject before){return new PracticeGoalProtocol.Catalogue(before,before.optString("id"));}
    static PracticeGoalProtocol.Preview preview(JSONObject scenario)throws Exception{
        PracticeGoalProtocol.Catalogue c=cat(scenario.getJSONObject("before"));
        return new PracticeGoalProtocol.Preview(scenario.getJSONObject("preview"),c,c.goals.get(0));
    }
    static void check(JSONObject scene,String key)throws Exception{
        JSONObject before=scene.getJSONObject("before"),actual=scene.getJSONObject("result");PracticeGoalProtocol.Catalogue c=cat(before);
        ok(c.goals.size()==1,key+" actual visible single stage");
        PracticeGoalProtocol.Goal g=c.goals.get(0);JSONObject query=c.previewRequest(g);
        ok(query.length()==4&&query.getString("op").equals("practice_goal_preview")&&!query.has("online")&&!query.has("key"),"local read-only preview request");
        PracticeGoalProtocol.Preview p=preview(scene);
        String words=String.join("\n",p.lines(true));
        ok(words.contains("掌握进度 "+g.current+" / "+g.target)&&words.contains("最多新开始 "+g.maxNew)&&words.contains("世界时间最多 720"),key+" real limits visible");
        ok(words.contains("修习课时最多 "+g.trainingMinutes)&&words.contains("每批可能有多个请求")&&words.contains("可能另有计费"),key+" distinguish real world/cost bounds");
        ok(p.lines(false).stream().noneMatch(t->t.contains("计费")),"no invented offline model fee");
        bad(()->p.verifyResponse(actual),"unexpected receipt before authorization");
        ok(p.matches(before,c.world),"fresh stage matches");
        ok(!p.matches(edit(before,"revision",c.revision+1),c.world),"stale rev mismatch");
        ok(!p.matches(before,"b".repeat(32)),"wrong world mismatch");
        JSONObject args=p.authorize(before,c.world);
        ok(args.length()==2&&args.getBoolean("confirmed")&&args.getString("practice_goal_token").equals(scene.getJSONObject("preview").getString("token"))&&!args.has("action"),"one authorized token only, no action or repeat");
        bad(()->p.authorize(before,c.world),"client one-shot no token reuse");
        p.verifyResponse(actual);
        String notice=PracticeGoalProtocol.recoveredNotice(actual);
        ok(notice.startsWith(PracticeGoalProtocol.NOTICE_PREFIX)&&notice.contains(g.label),key+" actual committed notice");
        ok(notice.equals(PracticeGoalProtocol.recoveredNotice(scene.getJSONObject("recovered"))),key+" same recovered receipt");
        bad(()->p.verifyResponse(edit(actual,"id","b".repeat(32))),"other world result");
        JSONObject invalid=copy(actual);invalid.getJSONObject("advance").getJSONObject("practice_goal").put("new_sessions",g.maxNew+1);
        bad(()->p.verifyResponse(invalid),"excess new attempts");
        ok(PracticeGoalProtocol.recoveredNotice(invalid).isEmpty(),"malformed receipt cannot show progress");
        JSONObject wrong=copy(actual);wrong.getJSONObject("advance").getJSONObject("practice_goal").put("initial",g.current+1);
        bad(()->p.verifyResponse(wrong),"wrong previous stage");
        JSONObject excessTime=copy(actual);excessTime.getJSONObject("advance").put("minutes",721);
        bad(()->p.verifyResponse(excessTime),"time bound");
        JSONObject excessBatch=copy(actual);excessBatch.getJSONObject("advance").put("batches",13);
        bad(()->p.verifyResponse(excessBatch),"batch bound");
        JSONObject excessModel=copy(actual);excessModel.getJSONObject("advance").put("model_batches",5);
        bad(()->p.verifyResponse(excessModel),"model bound");
        JSONObject noCommit=copy(actual);noCommit.getJSONObject("advance").put("committed",false);
        ok(PracticeGoalProtocol.recoveredNotice(noCommit).isEmpty(),"preview/uncertain cannot present settlement");
        ok(PracticeGoalProtocol.recoveredNotice(edit(actual,"chapter_through",actual.getInt("chapter_through")-1)).isEmpty(),"old chapter receipt cannot attach to wrong chapter");
    }
    public static void main(String[] args)throws Exception{
        JSONObject f=new JSONObject(new String(Files.readAllBytes(Paths.get(args[0])),StandardCharsets.UTF_8));
        for(String name:new String[]{"fresh","paid","sci","event","budget","cancel"})check(f.getJSONObject(name),name);
        JSONObject fresh=f.getJSONObject("fresh"),paid=f.getJSONObject("paid"),sci=f.getJSONObject("sci"),event=f.getJSONObject("event"),budget=f.getJSONObject("budget"),cancel=f.getJSONObject("cancel");
        PracticeGoalProtocol.Preview p=preview(fresh);PracticeGoalProtocol.Catalogue c=cat(fresh.getJSONObject("before"));PracticeGoalProtocol.Goal g=c.goals.get(0);
        ok(g.materialsText().equals("药草 × 2"),"real herb count/label");
        ok(fresh.getJSONObject("result").getJSONObject("advance").getInt("minutes")>g.trainingMinutes,"real elapsed time can legitimately exceed lesson hours");
        ok(preview(paid).goal.paid&&preview(paid).goal.maxNew==1&&preview(paid).goal.materialsText().equals("药草 × 1"),"previous paid consumes only one new material");
        ok(preview(sci).goal.label.equals("修理知识")&&preview(sci).goal.materialsText().equals("零件 × 1"),"sci-fi real skill, not cultivation");
        ok(preview(budget).goal.paid&&preview(budget).goal.maxNew==0&&preview(budget).goal.materialsText().equals("无新增材料"),"already paid with zero further material");
        ok(PracticeGoalProtocol.recoveredNotice(event.getJSONObject("result")).contains("出现新事件")&&event.getInt("initialStock")==event.getInt("finalStock"),"actual event stops before spending");
        ok(PracticeGoalProtocol.recoveredNotice(budget.getJSONObject("result")).contains("材料或实际条件不足"),"real material bottleneck");
        ok(PracticeGoalProtocol.recoveredNotice(cancel.getJSONObject("result")).contains("已停止")&&PracticeGoalProtocol.recoveredNotice(cancel.getJSONObject("result")).contains("仍有已付修习"),"actual stream stop retains paid course");
        check(cancel.getJSONObject("resume"),"cancel then fresh paid resume");
        ok(preview(cancel.getJSONObject("resume")).goal.paid,"requires new paid-resume token");
        ok(cat(f.getJSONObject("urban").getJSONObject("before")).goals.isEmpty(),"no stage UI ordinary unsupported genre");
        JSONObject legacy=copy(fresh.getJSONObject("before"));legacy.remove("practice_goals");
        ok(cat(legacy).goals.isEmpty(),"legacy without stage metadata unchanged");
        JSONObject raw=fresh.getJSONObject("preview");
        bad(()->new PracticeGoalProtocol.Preview(edit(raw,"token",""),c,g),"no token");
        bad(()->new PracticeGoalProtocol.Preview(edit(raw,"id","b".repeat(32)),c,g),"wrong preview world");
        bad(()->new PracticeGoalProtocol.Preview(edit(raw,"revision",c.revision+1),c,g),"wrong preview rev");
        bad(()->new PracticeGoalProtocol.Preview(edit(raw,"requires_confirmation",false),c,g),"no explicit confirm");
        JSONObject wrong=copy(raw);wrong.getJSONObject("goal").getJSONObject("max_materials").put("herbs",4);
        bad(()->new PracticeGoalProtocol.Preview(wrong,c,g),"actual material difference");
        JSONObject action=copy(raw);action.getJSONObject("goal").getJSONObject("action").put("kind","say");
        bad(()->new PracticeGoalProtocol.Preview(action,c,g),"arbitrary action in stage preview");
        JSONObject time=copy(raw);time.getJSONObject("limits").put("max_minutes",1440);
        bad(()->new PracticeGoalProtocol.Preview(time,c,g),"excess time authorization");
        JSONObject noMaterialName=copy(raw.getJSONObject("goal"));noMaterialName.put("max_materials",new JSONObject().put("unknown_code",2));
        bad(()->new PracticeGoalProtocol.Goal(noMaterialName),"unknown material code not displayed/confirmed");
        noMaterialName.put("material_labels",new JSONObject().put("unknown_code","已确认材料"));
        ok(new PracticeGoalProtocol.Goal(noMaterialName).materialsText().equals("已确认材料 × 2"),"true explicit material label support");
        noMaterialName.put("material_labels",new JSONObject().put("extra","别的材料"));
        bad(()->new PracticeGoalProtocol.Goal(noMaterialName),"unbound material label");
        JSONObject rawGoal=raw.getJSONObject("goal");
        bad(()->new PracticeGoalProtocol.Goal(edit(rawGoal,"max_new_sessions",13)),"too many starts");
        bad(()->new PracticeGoalProtocol.Goal(edit(rawGoal,"current",180.5)),"fractional actual progress rejected");
        bad(()->new PracticeGoalProtocol.Goal(edit(rawGoal,"already_paid_session",true)),"false resume with paid action mismatch");
        JSONObject duplicate=copy(fresh.getJSONObject("before"));duplicate.getJSONArray("practice_goals").put(copy(rawGoal));
        bad(()->cat(duplicate),"duplicate goal not ambiguous");
        System.out.println("V032 practice UI protocol: "+assertions+" assertions PASS, actual mobile bridge fixtures.");
    }
}
