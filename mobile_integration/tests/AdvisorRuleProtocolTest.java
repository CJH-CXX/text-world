package com.lumen.textworld;
import org.json.*;
import java.nio.file.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import static com.lumen.textworld.RuleConfigProtocol.*;

public final class AdvisorRuleProtocolTest{
    static int checks;
    interface Test{void run()throws Exception;}
    static void ok(boolean b,String why){checks++;if(!b)throw new AssertionError(why);}
    static void bad(Test r,String why)throws Exception{checks++;try{r.run();}catch(IllegalArgumentException expected){return;}throw new AssertionError("accepted "+why);}
    static JSONObject change(JSONObject d,String k,Object v)throws Exception{return copy(d).put(k,v);}
    static AdvisorRuleProtocol.Proposal p(JSONObject x)throws Exception{return parse(x,x.getJSONObject("preview"));}
    static AdvisorRuleProtocol.Proposal parse(JSONObject x,JSONObject raw)throws Exception{return new AdvisorRuleProtocol.Proposal(raw,x.getJSONObject("inspect"),x.getString("world"),x.getLong("revision"),x.getString("raw"),x.getBoolean("allowModel"));}
    public static void main(String[] args)throws Exception{
        JSONObject f=new JSONObject(new String(Files.readAllBytes(Paths.get(args[0])),StandardCharsets.UTF_8));
        for(String name:new String[]{"exchange","draw","gift","json","definition","source","complexModel"}){
            JSONObject entry=f.getJSONObject(name);AdvisorRuleProtocol.Proposal p=p(entry);
            ok(p.canReview()&&p.ready&&p.serverCanCommit&&p.preview!=null,name+" actual verified candidate");
            ok(p.raw.equals(entry.getString("raw"))&&p.sha.equals(entry.getJSONObject("preview").getString("input_sha256")),"raw text and actual SHA preserved");
            JSONObject request=AdvisorRuleProtocol.request(p.world,p.revision,p.raw,false);
            ok(request.length()==5&&!request.getBoolean("allow_model")&&!request.has("online")&&!request.has("key")&&!request.has("confirmed"),"default purely local proposal");
            bad(()->p.handoff(p.world,p.revision+1,p.raw),"wrong revision");
            bad(()->p.handoff(p.world,p.revision,p.raw+" "),"changed author text");
            bad(()->p.handoff("b".repeat(32),p.revision,p.raw),"wrong world");
            Preview verified=p.handoff(p.world,p.revision,p.raw);
            ok(confirmed(entry.getJSONObject("after"),p.inspect,verified,entry.getString("request")).getString("rule_id").equals(verified.ruleId),"actual config receipt");
            bad(()->p.handoff(p.world,p.revision,p.raw),"one-shot UI handoff");
            bad(()->confirmed(entry.getJSONObject("duplicate"),p.inspect,verified,entry.getString("request")),"idempotent receipt not new commit");
            ok(!p.evidence.isEmpty(),name+" exact evidence");
        }
        for(String name:new String[]{"incomplete","reserve","unknown","complexLocal","invalidJson","negation","badModel"}){
            JSONObject x=f.getJSONObject(name);AdvisorRuleProtocol.Proposal p=p(x);
            ok(!p.canReview()&&!p.serverCanCommit&&!p.problems.isEmpty(),"blocked "+name);
            bad(()->p.handoff(p.world,p.revision,p.raw),"no commit token for incomplete proposal");
        }
        AdvisorRuleProtocol.Proposal exchange=p(f.getJSONObject("exchange")),source=p(f.getJSONObject("source")),gift=p(f.getJSONObject("gift")),model=p(f.getJSONObject("complexModel"));
        ok(exchange.canonical.equals(AdvisorRuleProtocol.normalized(exchange.raw))&&!exchange.canonical.equals(exchange.raw),"strip only for backend hash, original retained");
        ok(exchange.preview.candidate.getJSONArray("funding_transfers").getJSONObject(0).getInt("owner_after")==1,"actual funding cost");
        ok(source.sourceDescription.contains("每次消耗2贡献点")&&source.evidence.stream().anyMatch(e->e.source.equals("verified_original_rule")),"actual original known source");
        ok(gift.preview.giftPolicy.maxPending==4&&gift.preview.giftPolicy.maxQuantity==10&&gift.preview.operation.equals("enable_gifts"),"natural explicit gift policy, actual inferred operation");
        ok(model.usedModel&&model.attempted&&model.methodLabel().contains("逐字分段"),"explicit actual local substitute segmentation only");
        ok(p(f.getJSONObject("complexLocal")).modelEligible&&!p(f.getJSONObject("reserve")).modelEligible&&!p(f.getJSONObject("unknown")).modelEligible&&!p(f.getJSONObject("invalidJson")).modelEligible&&!p(f.getJSONObject("badModel")).modelEligible,"only eligible local segmentation ambiguity");
        ok(p(f.getJSONObject("reserve")).problems.stream().anyMatch(s->s.contains("示例手册")&&s.contains("缺少 1")),"actual exact material shortfall");
        JSONObject e=f.getJSONObject("exchange"),r=e.getJSONObject("preview");
        bad(()->parse(e,change(r,"input_text",exchange.canonical+"x")),"modified echoed original");
        bad(()->parse(e,change(r,"input_sha256","0".repeat(64))),"wrong original hash");
        bad(()->parse(e,change(r,"committed",true)),"preview pretending actual commit");
        bad(()->parse(e,change(r,"action_executed",true)),"preview pretending execution");
        bad(()->parse(e,change(r,"uses_model",true)),"unapproved model response");
        bad(()->parse(e,change(r,"model_attempted",true)),"unapproved model request");
        bad(()->parse(e,change(r,"token","")),"missing real token");
        bad(()->parse(e,change(r,"can_commit",false)),"misleading token on noncommit");
        bad(()->parse(e,change(r,"revision",e.getLong("revision")+1)),"stale response revision");
        JSONObject wrongEvidence=copy(r);wrongEvidence.getJSONArray("evidence").getJSONObject(2).put("quote","每次消耗1贡献点");
        bad(()->parse(e,wrongEvidence),"changed segmentation quote");
        JSONObject omitted=copy(r);omitted.getJSONArray("evidence").remove(2);
        bad(()->parse(e,omitted),"omitted source for cost");
        JSONObject changedQuantity=copy(r);changedQuantity.getJSONObject("draft").getJSONObject("fields").getJSONArray("costs").getJSONObject(0).put("quantity",9);
        changedQuantity.getJSONArray("evidence").getJSONObject(2).getJSONObject("value").put("quantity",9);
        bad(()->parse(e,changedQuantity),"invented number even if evidence value agrees with draft");
        JSONObject wrongCandidate=copy(r);wrongCandidate.getJSONObject("candidate").put("candidate_sha256","a".repeat(64));
        bad(()->parse(e,wrongCandidate),"outer digest differs from verified local candidate");
        JSONObject wrongSource=copy(f.getJSONObject("source").getJSONObject("preview"));wrongSource.getJSONObject("source").put("description","编造价格");
        bad(()->parse(f.getJSONObject("source"),wrongSource),"fake source description");
        JSONObject fakeNote=copy(r);fakeNote.getJSONObject("draft").put("author_note","模型建议");
        bad(()->parse(e,fakeNote),"author source hash replaced");
        JSONObject badModelFlag=copy(f.getJSONObject("complexModel").getJSONObject("preview"));badModelFlag.put("model_attempted",false);
        bad(()->parse(f.getJSONObject("complexModel"),badModelFlag),"model segmentation without recorded attempt");
        bad(()->AdvisorRuleProtocol.request(exchange.world,exchange.revision,"x".repeat(2001),true),"model text length cap");
        System.out.println("V033 advisor rule UI "+checks+" actual DTO assertions PASS");
    }
}
