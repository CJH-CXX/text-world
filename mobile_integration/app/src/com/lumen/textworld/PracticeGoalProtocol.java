package com.lumen.textworld;

import org.json.JSONObject;
import org.json.JSONArray;
import java.util.*;

/** Only a verified, finite, player-visible practice stage may be authorized.
 * No simulated realm, provider inference, token replay or arbitrary action. */
final class PracticeGoalProtocol {
    private PracticeGoalProtocol(){}
    static final String SCHEMA="TW-stage-preview-1";
    static final String NOTICE_PREFIX="阶段修习 · ";
    private static IllegalArgumentException bad(String message){return new IllegalArgumentException(message);}
    private static boolean world(String s){return s!=null&&s.matches("[a-f0-9]{32}");}
    private static boolean token(String s){return world(s);}
    private static String text(Object raw,int max,String field){
        if(!(raw instanceof String))throw bad(field+"未确认。");
        String v=(String)raw;
        if(v.trim().isEmpty()||v.length()>max||v.indexOf('\n')>=0||v.indexOf('\r')>=0)throw bad(field+"未确认。");
        return v;
    }
    private static String ident(Object raw,String field){
        String s=text(raw,60,field);
        if(!s.matches("[\\p{L}\\p{N}_.-]{1,60}"))throw bad(field+"无效。");return s;
    }
    private static int integer(Object raw,int lo,int hi,String field){
        if(!(raw instanceof Integer)&&!(raw instanceof Long))throw bad(field+"未确认。");
        long n=((Number)raw).longValue();if(n<lo||n>hi)throw bad(field+"超出真实上限。");return (int)n;
    }
    private static boolean bool(Object raw,String field){if(!(raw instanceof Boolean))throw bad(field+"未确认。");return (Boolean)raw;}
    private static int number(JSONObject o,String key,int lo,int hi,String field){return integer(o.opt(key),lo,hi,field);}
    private static JSONObject object(JSONObject o,String key){if(o==null||o.optJSONObject(key)==null)throw bad("缺少当前真实阶段记录。");return o.optJSONObject(key);}
    private static JSONObject copy(JSONObject o){try{return new JSONObject(o.toString());}catch(Exception e){throw bad("阶段资料无法读取。");}}
    private static JSONObject json(Object...pairs){JSONObject r=new JSONObject();try{for(int i=0;i<pairs.length;i+=2)r.put((String)pairs[i],pairs[i+1]);}catch(Exception e){throw bad("阶段请求无法建立。");}return r;}
    private static boolean same(Object x,Object y){
        if(x==null||x==JSONObject.NULL||y==null||y==JSONObject.NULL)return (x==null||x==JSONObject.NULL)&&(y==null||y==JSONObject.NULL);
        if(x instanceof JSONObject&&y instanceof JSONObject){
            JSONObject a=(JSONObject)x,b=(JSONObject)y;if(a.length()!=b.length())return false;
            Iterator<String> keys=a.keys();while(keys.hasNext()){String k=keys.next();if(!b.has(k)||!same(a.opt(k),b.opt(k)))return false;}return true;
        }
        if(x instanceof JSONArray&&y instanceof JSONArray){
            JSONArray a=(JSONArray)x,b=(JSONArray)y;if(a.length()!=b.length())return false;
            for(int i=0;i<a.length();i++)if(!same(a.opt(i),b.opt(i)))return false;return true;
        }
        return x.equals(y);
    }
    private static String knownMaterial(String code){
        switch(code){
            case "herbs":return "药草";case "parts":return "零件";case "food":return "食物";case "water":return "水";
            case "wood":return "木材";case "materials":return "材料";case "herbal_bundle":return "药草束";
            case "repair_kit":return "修理工具";case "prepared_goods":return "加工品";
            default:return code.matches(".*[\u3400-\u9fff].*")?code:null;
        }
    }
    static final class Goal {
        final String topic,label;final int current,target,maxNew,activeMinutes,trainingMinutes;
        final boolean paid,budgetReach;final Map<String,Integer> materials;final Map<String,String> labels;
        final JSONObject raw;
        Goal(JSONObject row){
            if(row==null||!SCHEMA.equals(row.optString("schema")))throw bad("阶段规则版本未知。");
            topic=ident(row.opt("topic"),"修习项目");label=text(row.opt("label"),100,"修习名称");
            current=number(row,"current",0,1000,"当前进度");target=number(row,"target",1,1000,"阶段目标");
            maxNew=number(row,"max_new_sessions",0,12,"新增修习次数");
            if(number(row,"max_sessions",0,12,"修习次数")!=maxNew)throw bad("修习授权次数不一致。");
            paid=bool(row.opt("already_paid_session"),"已支付修习");budgetReach=bool(row.opt("can_reach_with_initial_budget"),"材料预算");
            activeMinutes=number(row,"active_remaining_minutes",0,240,"已付课时");
            trainingMinutes=number(row,"max_training_minutes",0,3120,"修习课时");
            if((!paid&&(activeMinutes!=0||maxNew==0||current>=target))||trainingMinutes<activeMinutes||
               (maxNew==0&&trainingMinutes!=activeMinutes)||(maxNew>0&&
               ((trainingMinutes-activeMinutes)%maxNew!=0||(trainingMinutes-activeMinutes)/maxNew<15||(trainingMinutes-activeMinutes)/maxNew>240)))
                throw bad("当前修习课时或已付状态不一致。");
            JSONObject cost=object(row,"max_materials");
            if(cost.length()>8||(maxNew==0?cost.length()!=0:cost.length()==0))throw bad("未确认完整材料上限。");
            JSONObject materialLabels=row.optJSONObject("material_labels"); // new actual host may supply exact labels
            if(row.has("material_labels")&&(materialLabels==null||materialLabels.length()!=cost.length()))throw bad("材料名称不完整。");
            LinkedHashMap<String,Integer> quantities=new LinkedHashMap<>();LinkedHashMap<String,String> names=new LinkedHashMap<>();
            Set<String> used=new HashSet<>();ArrayList<String> keys=new ArrayList<>();Iterator<String> it=cost.keys();
            while(it.hasNext())keys.add(it.next());Collections.sort(keys);
            for(String key:keys){
                String resource=ident(key,"材料");if("tw_merit".equals(resource))throw bad("阶段修习不能隐含其他费用。");
                int n=number(cost,resource,1,12000,"新增材料上限");
                if(maxNew==0||n%maxNew!=0||n/maxNew>1000)throw bad("修习材料上限与次数不一致。");
                String display=materialLabels==null?knownMaterial(resource):text(materialLabels.opt(resource),100,"材料名称");
                if(display==null||!used.add(display))throw bad("实际材料名称尚不能区分，请刷新后再选择。");
                quantities.put(resource,n);names.put(resource,display);
            }
            materials=Collections.unmodifiableMap(quantities);labels=Collections.unmodifiableMap(names);
            JSONObject action=object(row,"action");
            if(paid?!(action.length()==1&&"wait".equals(action.optString("kind"))):!(action.length()==2&&"civ_practice".equals(action.optString("kind"))&&topic.equals(action.optString("topic"))))
                throw bad("候选修习动作不符合当前已付状态。");
            raw=copy(row);
        }
        String progress(){return "掌握进度 "+current+" / "+target;}
        String materialsText(){
            if(materials.isEmpty())return "无新增材料";
            ArrayList<String> rows=new ArrayList<>();for(String k:materials.keySet())rows.add(labels.get(k)+" × "+materials.get(k));return String.join("、",rows);
        }
        String display(){return label+" · "+progress()+(paid?" · 已支付修习可继续":"");}
    }
    static final class Catalogue {
        final String world;final int revision;final List<Goal> goals;
        Catalogue(JSONObject view,String id){
            if(view==null||!world(id)||!id.equals(view.optString("id")))throw bad("当前世界未核对。");
            world=id;revision=number(view,"revision",1,Integer.MAX_VALUE,"世界进度");
            Object data=view.opt("practice_goals");
            if(data==null||data==JSONObject.NULL){goals=Collections.emptyList();return;}
            if(!(data instanceof JSONArray))throw bad("阶段资料版本不完整。");
            JSONArray rows=(JSONArray)data;if(rows.length()>64)throw bad("阶段资料数量异常。");
            ArrayList<Goal> parsed=new ArrayList<>();Set<String> ids=new HashSet<>();int paid=0;
            for(int i=0;i<rows.length();i++){Goal g=new Goal(rows.optJSONObject(i));if(!ids.add(g.topic))throw bad("重复阶段目标。");if(g.paid)paid++;parsed.add(g);}
            if(paid>1||(paid==1&&parsed.size()>1))throw bad("只能继续实际在进行的修习。");
            goals=Collections.unmodifiableList(parsed);
        }
        JSONObject previewRequest(Goal goal){
            if(goal==null||goals.stream().noneMatch(g->g==goal))throw bad("此目标不属于当前实际资料。");
            return json("op","practice_goal_preview","id",world,"revision",revision,"topic",goal.topic);
        }
    }
    static final class Preview {
        final String world;final int revision,maxBatches,maxMinutes,maxModelBatches;final Goal goal;
        private final String token;private boolean used;
        Preview(JSONObject response,Catalogue current,Goal selected){
            if(current==null||selected==null||current.goals.stream().noneMatch(g->g==selected)||response==null||
               !current.world.equals(response.optString("id"))||number(response,"revision",1,Integer.MAX_VALUE,"预览进度")!=current.revision||
               !Boolean.TRUE.equals(response.opt("requires_confirmation")))throw bad("阶段预览与当前世界不一致。");
            world=current.world;revision=current.revision;token=text(response.opt("token"),32,"阶段确认凭证");if(!token(token))throw bad("未获得真实阶段确认凭证。");
            goal=new Goal(object(response,"goal"));
            if(!same(selected.raw,goal.raw))throw bad("阶段条件、材料或目标已变化，请重新核对。");
            JSONObject limits=object(response,"limits");
            maxBatches=number(limits,"max_batches",1,12,"世界推进批次");
            maxMinutes=number(limits,"max_minutes",1,720,"世界时间上限");
            maxModelBatches=number(limits,"max_model_batches",1,4,"模型批次上限");
        }
        boolean matches(JSONObject latest,String id){
            if(used||!world.equals(id))return false;
            try{Catalogue c=new Catalogue(latest,id);return revision==c.revision&&c.goals.stream().anyMatch(g->same(goal.raw,g.raw));}
            catch(RuntimeException invalid){return false;}
        }
        /** Exact one-shot client fragment. StoryFlow adds only the common
         * world/revision/online/display words transport envelope. */
        JSONObject authorize(JSONObject latest,String id){
            if(!matches(latest,id))throw bad("阶段条件已变化，必须重新预览。");
            used=true;return json("practice_goal_token",token,"confirmed",true);
        }
        List<String> lines(boolean online){
            ArrayList<String> l=new ArrayList<>();
            l.add(goal.label+"\n"+goal.progress());
            if(goal.paid)l.add("已支付修习：剩余 "+goal.activeMinutes+" 分钟；继续不重复扣材料。");
            l.add("最多新开始 "+goal.maxNew+" 次修习；新增材料最多："+goal.materialsText()+"。");
            l.add("修习课时最多 "+goal.trainingMinutes+" 分钟；含等待、独立人物活动的世界时间最多 "+maxMinutes+" 分钟，最多 "+maxBatches+" 批真实结算。");
            l.add(goal.budgetReach?"当前材料预算足以尝试达到目标，不保证成功。":"当前材料预算不足以完成整个阶段；只推进已支付或已确认的有限修习。");
            if(online)l.add("世界推进最多 "+maxModelBatches+" 个调用模型的批次（每批可能有多个请求）；正文生成依现有设置，可能另有计费。");
            return Collections.unmodifiableList(l);
        }
        void verifyResponse(JSONObject response){
            if(!used||response==null||!world.equals(response.optString("id")))throw bad("阶段回执未绑定当前确认。");
            Result r=new Result(response,true);
            if(r.before!=revision||!goal.topic.equals(r.topic)||!goal.label.equals(r.label)||r.initial!=goal.current||r.target!=goal.target||
               r.authorized!=goal.maxNew||r.paid!=goal.paid||r.minutes>maxMinutes||r.batches>maxBatches||r.modelBatches>maxModelBatches)
                throw bad("已收到的阶段回执与授权上限不一致，请重新读取实际世界，不重试旧授权。");
        }
    }
    private static final Map<String,String> STOPS;
    static {
        LinkedHashMap<String,String> m=new LinkedHashMap<>();
        m.put("target_reached","已达明确阶段目标");m.put("completed","本次已结算，等待下一步");
        m.put("practice_bottleneck","修习遇到瓶颈，暂停");m.put("research_bottleneck","条件不足，暂停");
        m.put("stage_plan_limit","达到本次确认次数上限");m.put("resource_limit","材料或实际条件不足，暂停");
        m.put("new_event","出现新事件，等待你决定");m.put("urgent_need","身体需求紧急，暂停");
        m.put("action_conflict","实际行动冲突，暂停");m.put("time_limit","达到本轮世界时间上限");
        m.put("batch_limit","达到本轮结算批次上限");m.put("model_limit","达到本轮模型批次上限");
        m.put("budget","预算限制，已结算部分保留");m.put("provider_failure","模型不可用，已结算部分保留");
        m.put("cancelled","已停止，已结算部分保留");STOPS=Collections.unmodifiableMap(m);
    }
    private static final class Result {
        final int before,through,minutes,batches,modelBatches,initial,target,current,newSessions,authorized,completed;
        final String topic,label,reason;final boolean paid,active;
        Result(JSONObject response,boolean exactRevision){
            JSONObject a=object(response,"advance"),g=object(a,"practice_goal");
            int revision=number(response,"revision",1,Integer.MAX_VALUE,"当前世界进度");
            before=number(a,"before",1,Integer.MAX_VALUE,"推进前进度");through=number(a,"through",1,revision,"推进后进度");
            if(through<=before||!Boolean.TRUE.equals(a.opt("committed"))||(exactRevision&&revision!=through)||
                number(response,"chapter_through",1,revision,"章进度")!=through)throw bad("缺少已结算阶段回执。");
            minutes=number(a,"minutes",0,720,"实际世界时间");batches=number(a,"batches",1,12,"实际批次");
            modelBatches=number(a,"model_batches",0,4,"实际模型批次");
            topic=ident(g.opt("topic"),"实际修习");label=text(g.opt("label"),100,"实际修习名称");
            initial=number(g,"initial",0,1000,"原进度");target=number(g,"target",1,1000,"明确目标");current=number(g,"current",0,1000,"实际进度");
            authorized=number(g,"authorized_new_sessions",0,12,"原授权次数");newSessions=number(g,"new_sessions",0,authorized,"实际新增次数");
            paid=bool(g.opt("already_paid_session"),"原已支付状态");active=bool(g.opt("active"),"当前已支付状态");
            completed=number(a,"practice_completed",0,newSessions+(paid?1:0),"真实完成次数");
            reason=text(a.opt("stop_reason"),40,"停止原因");
            if(!STOPS.containsKey(reason)||("target_reached".equals(reason)&&current<target)||
               (active&&!paid&&newSessions==0)||modelBatches>batches+1)throw bad("阶段停止状态无法核验。");
        }
        String notice(){
            StringBuilder s=new StringBuilder(NOTICE_PREFIX).append(label).append("：").append(current).append(" / ").append(target)
                .append("，").append(STOPS.get(reason)).append("。").append("本次新修习 ").append(newSessions).append(" 次");
            if(active)s.append("；仍有已付修习，重新预览可按当前条件继续");
            return s.append("。").toString();
        }
    }
    /** Recovered narrative notices are only from an actual committed chapter
     * interval, never from a preview, future goal or reused token. */
    static String recoveredNotice(JSONObject response){
        if(response==null||response.optJSONObject("advance")==null||response.optJSONObject("advance").optJSONObject("practice_goal")==null)return "";
        try{return new Result(response,false).notice();}catch(RuntimeException invalid){return "";}
    }
}
