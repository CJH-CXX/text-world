package com.lumen.textworld;

import org.json.JSONArray;
import org.json.JSONObject;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.*;
import static com.lumen.textworld.RuleConfigProtocol.*;

public final class RuleConfigProtocolTest {
    private static int checks;
    interface Run {void run()throws Exception;}
    static void ok(boolean b,String note){checks++;if(!b)throw new AssertionError(note);}
    static void bad(Run r,String note)throws Exception{checks++;try{r.run();}catch(IllegalArgumentException accepted){return;}throw new AssertionError("accepted "+note);}
    static JSONObject mutate(JSONObject d,String k,Object v){JSONObject c=copy(d);set(c,k,v==null?JSONObject.NULL:v);return c;}
    static JSONObject fixture(String path)throws Exception{return new JSONObject(new String(Files.readAllBytes(Paths.get(path)),StandardCharsets.UTF_8));}
    static JSONObject ruleInView(JSONObject view,JSONObject rule)throws Exception{
        JSONObject r=copy(view);JSONArray rows=r.getJSONObject("domain").getJSONArray("rules");
        for(int i=0;i<rows.length();i++)if(rule.getString("id").equals(rows.getJSONObject(i).getString("id"))){rows.put(i,rule);return r;}
        throw new AssertionError("missing rule");
    }
    static final String BAD="f".repeat(64);

    public static void main(String[] args)throws Exception{
        JSONObject m=fixture(args[0]);
        Inspect old=new Inspect(m.getJSONObject("inspect"),m.getString("world"),m.getLong("revision"));
        ok(old.sources.values().stream().anyMatch(x->x.facts.size()==2),"exact original facts");
        ok(old.sources.values().stream().anyMatch(x->x.hints.contains("draw")&&x.facts.isEmpty()),"vague lottery not guessed");
        ok(old.assets.values().stream().anyMatch(a->!a.known&&a.owned==null),"unknown amount not 0");
        ok(old.assetOptions(true,true).stream().allMatch(x->old.assets.get(x.id).known&&old.assets.get(x.id).fundable>0),"only actual fundable cash");
        bad(()->new Inspect(m.getJSONObject("inspect"),m.getString("world"),m.getLong("revision")+1),"stale inspect");
        Preview before=new Preview(m.getJSONObject("preview"),old,m.getJSONObject("draft"));
        ok(before.ready&&!before.canCommit&&before.token==null,"V030 ACTUAL ready preview only no token");
        Preview missing=new Preview(m.getJSONObject("missing"),old,mutate(m.getJSONObject("draft"),"funding",new JSONArray()));
        ok(!missing.ready&&!missing.canCommit&&missing.problems.stream().anyMatch(x->x.contains("缺少 1")),"actual missing reserve display");
        bad(()->confirmed(new JSONObject(),old,before,"a".repeat(32)),"V030 cannot confirm even when ready");
        bad(()->new Preview(mutate(m.getJSONObject("preview"),"can_commit",true),old,m.getJSONObject("draft")),"ready without token");
        bad(()->new Preview(mutate(m.getJSONObject("preview"),"token","a".repeat(32)),old,m.getJSONObject("draft")),"preview-only must not carry submit token");
        bad(()->new Preview(mutate(m.getJSONObject("preview"),"uses_model",true),old,m.getJSONObject("draft")),"model cannot decide executable rule");
        bad(()->new Preview(mutate(m.getJSONObject("preview"),"committed",true),old,m.getJSONObject("draft")),"preview does not commit");
        JSONObject falseReady=mutate(m.getJSONObject("missing"),"can_commit",true);
        bad(()->new Preview(falseReady,old,m.getJSONObject("draft")),"not ready cannot commit");

        for(JSONObject x:Collections.singletonList(m)){
            JSONObject v=x.getJSONObject("summonBefore"),rule=x.getJSONObject("summonRule");
            String world=v.getString("id"),request=x.getString("summonRequest");
            SummonRuleProtocol.Preview p=new SummonRuleProtocol.Preview(world,v,rule);
            ok(p.available&&!rule.getJSONObject("arrival_preview").has("actor_id")&&!p.costs.isEmpty(),"actual registered rule no prearrival actor");
            JSONObject arrived=x.getJSONObject("summonAfter");
            SummonRuleProtocol.Arrival rr=SummonRuleProtocol.confirmed(arrived,p,request);
            ok(rr.rosterVisible&&rr.actorId.startsWith("spawn_")&&rr.cardRef!=null,"real committed actor + actual mapped card");
            JSONObject falseActor=copy(rule);set(falseActor.getJSONObject("arrival_preview"),"actor_id",rr.actorId);
            JSONObject alteredView=ruleInView(v,falseActor);
            bad(()->new SummonRuleProtocol.Preview(world,alteredView,falseActor),"prearrival actor rejected");
            JSONObject falseStatus=copy(rule);set(falseStatus.getJSONObject("arrival_preview"),"status","arrived");
            JSONObject alteredStatusView=ruleInView(v,falseStatus);
            bad(()->new SummonRuleProtocol.Preview(world,alteredStatusView,falseStatus),"fake arrival preview");
            JSONObject wrongReceipt=copy(arrived);set(wrongReceipt.getJSONObject("domain_receipt"),"request_id","wrong");
            bad(()->SummonRuleProtocol.confirmed(wrongReceipt,p,request),"wrong receipt request");
            JSONObject wrongSpawn=copy(arrived);set(wrongSpawn.getJSONObject("domain_receipt").getJSONObject("spawned"),"name","另一人物");
            bad(()->SummonRuleProtocol.confirmed(wrongSpawn,p,request),"different actor from preview");
            JSONObject wrongDebit=copy(arrived);set(wrongDebit.getJSONObject("domain_receipt").getJSONArray("changes").getJSONObject(0),"delta",-99);
            bad(()->SummonRuleProtocol.confirmed(wrongDebit,p,request),"unconfirmed charge");
            JSONObject missingReceipts=copy(arrived);set(missingReceipts.getJSONObject("domain"),"receipts",new JSONArray());
            bad(()->SummonRuleProtocol.confirmed(missingReceipts,p,request),"no actual settlement evidence");
            JSONObject noRoster=copy(arrived);set(noRoster,"people",new JSONArray());
            SummonRuleProtocol.Arrival noCard=SummonRuleProtocol.confirmed(noRoster,p,request);
            ok(!noCard.rosterVisible&&noCard.cardRef==null,"actual receipt but no invented absent roster/card");
            JSONObject noMap=copy(arrived);noMap.remove("actor_card_refs");
            ok(SummonRuleProtocol.confirmed(noMap,p,request).cardRef==null,"actual arrival without mapping not fabricated card");
        }
        System.out.println("Rule/Summon protocol: "+checks+" assertions passed with actual V030 preview-only and paid-in-world independent arrival fixture.");
    }
}
