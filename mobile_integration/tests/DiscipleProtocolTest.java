package com.lumen.textworld;
import org.json.*;
import java.nio.file.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import static com.lumen.textworld.RuleConfigProtocol.*;

public final class DiscipleProtocolTest {
    static int checks;
    interface Run{void run()throws Exception;}
    static void ok(boolean b,String what){checks++;if(!b)throw new AssertionError(what);}
    static void bad(Run r,String what)throws Exception{checks++;try{r.run();}catch(IllegalArgumentException expected){return;}throw new AssertionError("accepted "+what);}
    static JSONObject change(JSONObject o,String k,Object v)throws Exception{return copy(o).put(k,v);}
    static String world(JSONObject e)throws Exception{return e.getJSONObject("before").getString("id");}
    static Inspect inspect(JSONObject e)throws Exception{return new Inspect(e.getJSONObject("inspect"),world(e),e.getJSONObject("before").getLong("revision"));}
    static Preview config(JSONObject e)throws Exception{
        Inspect ins=inspect(e);Preview p=new Preview(e.getJSONObject("preview"),ins,e.getJSONObject("draft"));
        ok(p.canCommit&&p.ready,"actual V5 config candidate");
        JSONObject r=confirmed(e.getJSONObject("after"),ins,p,e.getString("request"));
        ok(r.getString("rule_id").equals(p.ruleId),"actual V5 configuration receipt");
        bad(()->confirmed(e.getJSONObject("duplicate"),ins,p,e.getString("request")),"duplicate actual config");
        return p;
    }
    static DiscipleProtocol.View view(JSONObject r){return new DiscipleProtocol.View(r,r.optString("id"));}
    static JSONObject rule(JSONObject r,String id)throws Exception{
        JSONArray rows=r.getJSONObject("domain").getJSONArray("rules");
        for(int i=0;i<rows.length();i++)if(id.equals(rows.getJSONObject(i).getString("id")))return rows.getJSONObject(i);
        throw new AssertionError("actual rule absent");
    }
    static void notice(JSONObject r,String kind,String status,boolean reward)throws Exception{
        JSONArray rows=r.getJSONArray("settlement_notices");
        for(int i=0;i<rows.length();i++){JSONObject n=rows.getJSONObject(i);
            if(n.getString("kind").equals(kind)&&n.getString("status").equals(status)){ok(n.getBoolean("reward")==reward&&n.getLong("revision")<=r.getLong("revision"),"actual notice reward distinction "+status);return;}}
        throw new AssertionError("actual notice missing: "+kind+"/"+status);
    }
    public static void main(String[]args)throws Exception{
        JSONObject f=new JSONObject(new String(Files.readAllBytes(Paths.get(args[0])),StandardCharsets.UTF_8));
        JSONObject v1=f.getJSONObject("v1"),v4=f.getJSONObject("v4"),high=f.getJSONObject("high"),legacy=f.getJSONObject("legacy"),rejected=f.getJSONObject("rejected");
        for(JSONObject group:Arrays.asList(v1,v4)){
            JSONObject e=group.getJSONObject("enable");Inspect ins=inspect(e);Preview p=config(e);
            ok(ins.discipleship!=null&&ins.discipleship.canPropose&&ins.discipleship.groups.containsKey("school"),"actual founder group and qualification");
            ok(p.disciplePolicy!=null&&p.disciplePolicy.minimum==5&&p.disciplePolicy.maxPending==2&&p.disciplePolicy.maxDisciples==4&&p.toSchema.equals("TW-domain-5"),"actual finite author policy");
            DiscipleProtocol.migration(e.getJSONObject("before"),e.getJSONObject("after"),p);
            ok(p.rule==null&&p.candidate.getJSONArray("funding_transfers").length()==0,"registration alone no reward or expense");
            DiscipleProtocol.View enabled=view(e.getJSONObject("after"));
            ok(enabled.active==0&&enabled.pending==0&&enabled.targets.containsKey(group.getString("target")),"no fictitious historical binding, real qualified actor");
            JSONObject tampered=copy(e.getJSONObject("preview"));tampered.getJSONObject("candidate").getJSONObject("discipleship_policy").put("max_disciples",5);
            bad(()->new Preview(tampered,ins,e.getJSONObject("draft")),"changed cap");
            JSONObject otherGift=copy(e.getJSONObject("preview"));otherGift.getJSONObject("candidate").getJSONObject("gift_policy").put("max_quantity",9);
            bad(()->new Preview(otherGift,ins,e.getJSONObject("draft")),"changed gift policy");
            JSONObject wrongGroup=copy(e.getJSONObject("preview"));wrongGroup.getJSONObject("candidate").getJSONObject("discipleship_policy").put("group","imagined");
            bad(()->new Preview(wrongGroup,ins,e.getJSONObject("draft")),"invented group");
            JSONObject forced=copy(e.getJSONObject("after"));forced.getJSONObject("domain").getJSONArray("disciple_offers").put(new JSONObject());
            bad(()->confirmed(forced,ins,p,e.getString("request")),"policy created fake disciple");
            JSONObject rewrote=copy(e.getJSONObject("after"));rewrote.getJSONObject("domain").getJSONObject("inventory").getJSONObject("guide").put("amount",99);
            bad(()->DiscipleProtocol.migration(e.getJSONObject("before"),rewrote,p),"migration changes actual owner ledger");
            JSONObject noGroup=group.getJSONObject("unjoined");
            ok(!inspect(noGroup).discipleship.canPropose&&inspect(noGroup).discipleship.groups.isEmpty(),"unknown/no actual group blocks policy");
            Preview blocked=new Preview(noGroup.getJSONObject("preview"),inspect(noGroup),noGroup.getJSONObject("draft"));
            ok(!blocked.canCommit&&!blocked.problems.isEmpty(),"no group backend blocked");
            notice(e.getJSONObject("after"),"configuration","configured",false);
        }
        JSONObject legacyBlock=legacy.getJSONObject("blocked");
        ok(!inspect(legacyBlock).discipleship.canPropose&&!inspect(legacyBlock).discipleship.blockers.isEmpty(),"old explicit rule preserved, upgrade blocked");
        ok(!new Preview(legacyBlock.getJSONObject("preview"),inspect(legacyBlock),legacyBlock.getJSONObject("draft")).canCommit,"legacy old receipt never migrated");
        Preview highP=config(high.getJSONObject("enable"));
        ok(highP.disciplePolicy.minimum==20&&!inspect(high.getJSONObject("enable")).discipleship.qualifications.get("domain_attribute:level_count").meets(20),"higher author-defined threshold actual not satisfied");
        ok(view(high.getJSONObject("enable").getJSONObject("after")).targets.isEmpty(),"not qualified cannot invite");
        JSONObject v4Up=v4.getJSONObject("enable");
        AdvisorRuleProtocol.Proposal proposal=new AdvisorRuleProtocol.Proposal(v4Up.getJSONObject("advisor"),v4Up.getJSONObject("inspect"),world(v4Up),v4Up.getJSONObject("before").getLong("revision"),v4Up.getString("raw"),false);
        ok(proposal.canReview()&&proposal.preview.disciplePolicy!=null,"actual world-awareness JSON enables only verified policy");
        DiscipleProtocol.migration(v4Up.getJSONObject("before"),v4Up.getJSONObject("after"),proposal.handoff(world(v4Up),v4Up.getJSONObject("before").getLong("revision"),v4Up.getString("raw")));
        JSONObject oldGift=v4.getJSONObject("priorGift"),oldCancel=v4.getJSONObject("cancelGift");
        GiftProtocol.View oldView=new GiftProtocol.View(oldCancel.getJSONObject("before"),world(oldCancel));
        ok(oldView.pendingCount==1&&oldView.inventory.get("guide").locked==1,"V4 pending asset preserved in V5");
        GiftProtocol.Command cancelGift=GiftProtocol.Command.cancel(oldView,oldCancel.getString("offer"));
        GiftProtocol.View restored=GiftProtocol.confirmed(oldCancel.getJSONObject("after"),cancelGift,oldCancel.getString("request"));
        ok(restored.pendingCount==0&&restored.inventory.get("guide").locked==0,"true V5 old gift cancel restores locked inventory");
        for(JSONObject group:Arrays.asList(v1,v4,rejected)){
            JSONObject reward=group.getJSONObject("reward");Preview p=config(reward);ok("disciple_accepted".equals(p.kind)&&p.rule.getBoolean("once"),"actual registered one-time accepted rule");
            JSONObject entry=group.getJSONObject("invite");DiscipleProtocol.View before=view(entry.getJSONObject("before"));
            DiscipleProtocol.Command invite=DiscipleProtocol.Command.invite(before,entry.getString("target"));
            JSONObject req=invite.request(entry.getString("request"));
            ok("domain_disciple".equals(req.getString("op"))&&"invite".equals(req.getString("operation"))&&req.getBoolean("confirmed")&&!req.has("accept"),"real owner invite only");
            bad(()->DiscipleProtocol.Command.invite(before,"fake-actor"),"unknown actor");
            DiscipleProtocol.View pending=DiscipleProtocol.confirmed(entry.getJSONObject("after"),invite,entry.getString("request"));
            ok(pending.pending==1&&pending.active==0&&pending.bindings.isEmpty(),"pending never becomes binding");
            bad(()->DiscipleProtocol.confirmed(entry.getJSONObject("duplicate"),invite,entry.getString("request")),"idempotent invite");
            bad(()->DiscipleProtocol.Command.invite(pending,entry.getString("target")),"same pending actor");
            notice(entry.getJSONObject("after"),"disciple","pending",false);
            JSONObject fake=copy(entry.getJSONObject("after"));fake.getJSONObject("disciple_receipt").put("status","accepted");
            bad(()->DiscipleProtocol.confirmed(fake,invite,entry.getString("request")),"player cannot fake independent acceptance");
            JSONObject noReceipt=copy(entry.getJSONObject("after"));noReceipt.remove("disciple_receipt");
            bad(()->DiscipleProtocol.confirmed(noReceipt,invite,entry.getString("request")),"missing actual invitation receipt");
            JSONObject asset=copy(entry.getJSONObject("after"));asset.getJSONObject("domain").getJSONObject("inventory").getJSONObject("guide").put("amount",99);
            bad(()->DiscipleProtocol.confirmed(asset,invite,entry.getString("request")),"invitation cannot charge or reward");
        }
        JSONObject cancel=v1.getJSONObject("cancel");DiscipleProtocol.Command cancelCmd=DiscipleProtocol.Command.cancel(view(cancel.getJSONObject("before")),cancel.getString("offer"));
        DiscipleProtocol.View cancelled=DiscipleProtocol.confirmed(cancel.getJSONObject("after"),cancelCmd,cancel.getString("request"));
        ok(cancelled.pending==0&&cancelled.active==0&&"cancelled".equals(cancelled.offers.get(cancel.getString("offer")).status),"actual cancel has no binding");
        notice(cancel.getJSONObject("after"),"disciple","cancelled",false);
        bad(()->DiscipleProtocol.Command.cancel(cancelled,cancel.getString("offer")),"cannot cancel twice");
        bad(()->DiscipleProtocol.confirmed(cancel.getJSONObject("duplicate"),cancelCmd,cancel.getString("request")),"duplicate cancel not new result");
        JSONObject acceptance=v4.getJSONObject("responded"),payment=v4.getJSONObject("paid");
        DiscipleProtocol.View actual=view(acceptance);
        String target=v4.getString("target"),offer=v4.getJSONObject("invite").getString("offer");
        ok(actual.active==1&&actual.pending==0&&actual.bindings.get(target).offer.equals(offer),"actual independent active binding");
        notice(acceptance,"disciple","accepted",false);
        bad(()->DiscipleProtocol.Command.cancel(actual,offer),"accepted actor not cancelable");
        JSONObject actualReward=rule(acceptance,"actual-disciple-reward"),evidence=payment.getJSONObject("domain_receipt").getJSONObject("evidence");
        ok(DiscipleProtocol.eligibleReward(acceptance,actualReward,evidence),"actual accepted evidence is eligible");
        ok(!DiscipleProtocol.eligibleReward(payment,actualReward,evidence),"paid evidence cannot reopen confirm");
        DiscipleProtocol.confirmedReward(acceptance,payment,actualReward,evidence,v4.getString("paidRequest"));
        notice(payment,"disciple_reward","rewarded",true);
        bad(()->DiscipleProtocol.confirmedReward(acceptance,v4.getJSONObject("paidDuplicate"),actualReward,evidence,v4.getString("paidRequest")),"duplicate actual reward");
        JSONObject incorrect=copy(payment);incorrect.getJSONObject("domain_receipt").getJSONArray("changes").getJSONObject(0).put("delta",99);
        bad(()->DiscipleProtocol.confirmedReward(acceptance,incorrect,actualReward,evidence,v4.getString("paidRequest")),"fake reward amount");
        JSONObject refused=rejected.getJSONObject("responded");DiscipleProtocol.View no=view(refused);
        ok(no.active==0&&no.bindings.isEmpty()&&"rejected".equals(no.offers.get(rejected.getJSONObject("invite").getString("offer")).status),"actual NPC independently rejected; no binding");
        notice(refused,"disciple","rejected",false);
        bad(()->DiscipleProtocol.confirmedReward(refused,payment,rule(refused,"actual-disciple-reward"),evidence,v4.getString("paidRequest")),"rejected cannot supply actual reward");
        Preview amended=config(v4.getJSONObject("giftAmend"));
        ok("TW-domain-5".equals(amended.toSchema)&&amended.giftPolicy.maxPending==5&&amended.giftPolicy.maxQuantity==9,"V5 gift policy amend does not downgrade");
        DiscipleProtocol.unchangedDisciple(v4.getJSONObject("giftAmend").getJSONObject("before").getJSONObject("domain"),v4.getJSONObject("giftAmend").getJSONObject("after").getJSONObject("domain"));
        JSONObject summon=v4.getJSONObject("summon");Preview summonCfg=config(summon.getJSONObject("config"));
        ok("summon".equals(summonCfg.kind)&&"TW-domain-5".equals(summonCfg.toSchema),"V5 actual arrival configuration not downgrade");
        SummonRuleProtocol.Preview arrival=new SummonRuleProtocol.Preview(world(summon),summon.getJSONObject("before"),summon.getJSONObject("rule"));
        SummonRuleProtocol.Arrival arrived=SummonRuleProtocol.confirmed(summon.getJSONObject("after"),arrival,summon.getString("request"));
        ok(arrived.actorId.startsWith("spawn_")&&!view(summon.getJSONObject("after")).bindings.containsKey(arrived.actorId),"actual arrived NPC not automatic disciple");
        ok(no.targets.isEmpty(),"actual rejected target cooldown not represented as eligible");
        ok(view(v4.getJSONObject("restored")).active==1,"native replay preserves actual accepted binding");
        System.out.println("V5 DiscipleProtocol: "+checks+" actual integrated mobile assertions PASS.");
    }
}
