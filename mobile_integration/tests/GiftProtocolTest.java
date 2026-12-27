package com.lumen.textworld;
import org.json.JSONArray;
import org.json.JSONObject;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.nio.charset.StandardCharsets;
import java.util.*;
import static com.lumen.textworld.RuleConfigProtocol.*;

public final class GiftProtocolTest {
    static int checks;
    interface Run{void run()throws Exception;}
    static void ok(boolean b,String what){checks++;if(!b)throw new AssertionError(what);}
    static void bad(Run r,String what)throws Exception{checks++;try{r.run();}catch(IllegalArgumentException expected){return;}throw new AssertionError("accepted "+what);}
    static JSONObject change(JSONObject source,String k,Object value){JSONObject r=copy(source);set(r,k,value==null?JSONObject.NULL:value);return r;}
    static final String BAD="f".repeat(64);
    static JSONObject fixture(String path)throws Exception{return new JSONObject(new String(Files.readAllBytes(Paths.get(path)),StandardCharsets.UTF_8));}
    static Inspect inspect(JSONObject d,String world)throws Exception{
        JSONObject ins=d.getJSONObject("inspect");
        return new Inspect(ins,world,ins.getLong("revision"));
    }
    static Preview config(JSONObject d,String world,Inspect ins)throws Exception{
        Preview p=new Preview(d.getJSONObject("preview"),ins,d.getJSONObject("draft"));
        ok(p.ready&&p.canCommit&&token(p.token),"real backend opaque candidate token");
        JSONObject r=confirmed(d.getJSONObject("after"),ins,p,d.getString("request"));
        ok(r.getString("rule_id").equals(p.ruleId),"actual real configuration receipt");
        bad(()->confirmed(d.getJSONObject("duplicate"),ins,p,d.getString("request")),"idempotent configuration retry not new settlement");
        return p;
    }
    public static void main(String[] args)throws Exception{
        JSONObject f=fixture(args[0]);String world=f.getString("world");
        JSONObject enable=f.getJSONObject("enable"),rule=f.getJSONObject("rule"),normal=f.getJSONObject("normal"),amend=f.getJSONObject("amend");
        Inspect first=inspect(enable,world);
        ok(first.policy==null&&first.kinds.contains("gift_policy"),"actual V1 admits explicit policy preview");
        Preview ep=config(enable,world,first);
        ok(ep.rule==null&&"gift_policy".equals(ep.ruleId)&&ep.giftPolicy.maxPending==4&&ep.giftPolicy.maxQuantity==10&&"TW-domain-4".equals(ep.toSchema),"actual policy candidate null rule/no reward");
        JSONObject enableReceipt=enable.getJSONObject("after").getJSONObject("rule_config_receipt");
        ok(enableReceipt.getJSONArray("changes").length()==0&&enableReceipt.isNull("previous_rule_sha256"),"true enable doesn't debit");
        JSONObject raw=enable.getJSONObject("preview"),draft=enable.getJSONObject("draft");
        JSONObject changed=copy(raw);set(changed.getJSONObject("candidate").getJSONObject("gift_policy"),"max_pending",5);
        bad(()->new Preview(changed,first,draft),"altered quantity limits");
        final JSONObject fakeRule=copy(raw);set(fakeRule.getJSONObject("candidate"),"rule",new JSONObject());
        bad(()->new Preview(fakeRule,first,draft),"policy cannot create a reward rule");
        JSONObject wrongTransfer=copy(raw);set(wrongTransfer.getJSONObject("candidate"),"funding_transfers",new JSONArray().put(new JSONObject()));
        bad(()->new Preview(wrongTransfer,first,draft),"policy cannot lock inventory");
        JSONObject wrongReceipt=copy(enable.getJSONObject("after"));set(wrongReceipt.getJSONObject("domain").getJSONObject("gift_policy"),"max_quantity",11);
        bad(()->confirmed(wrongReceipt,first,ep,enable.getString("request")),"actual policy differs");
        JSONObject wrongAsset=copy(enable.getJSONObject("after"));set(wrongAsset.getJSONObject("domain").getJSONObject("inventory").getJSONObject("guide"),"amount",0);
        bad(()->confirmed(wrongAsset,first,ep,enable.getString("request")),"policy no inventory mutation");
        JSONObject noToken=copy(raw);noToken.remove("token");bad(()->new Preview(noToken,first,draft),"eligible policy cannot confirm without exact session");
        bad(()->new Preview(change(raw,"revision",first.revision+1),first,draft),"wrong preview revision");
        bad(()->new Preview(change(raw,"id","wrong-world"),first,draft),"wrong preview world");
        JSONObject missingWorld=copy(raw);missingWorld.remove("id");bad(()->new Preview(missingWorld,first,draft),"unbound preview world");
        JSONObject falseToken=change(raw,"can_commit",false);bad(()->new Preview(falseToken,first,draft),"preview-only with misleading token");
        JSONObject badOp=copy(raw);set(badOp.getJSONObject("candidate"),"operation","amend_gift_policy");bad(()->new Preview(badOp,first,draft),"wrong policy operation");
        bad(()->new GiftPolicy(change(draft.getJSONObject("fields"),"max_pending",33)),"too many pending");
        bad(()->new GiftPolicy(change(draft.getJSONObject("fields"),"max_quantity",0)),"quantity 0");
        Inspect v4=inspect(rule,world);ok(v4.policy!=null&&v4.pendingGiftCount==0,"V4 actual policy inspect");
        String target=rule.getJSONObject("draft").getJSONObject("fields").getString("target");
        Option actor=v4.entities.stream().filter(o->o.id.equals(target)).findFirst().orElseThrow();
        ok(v4.relationOptions(actor).stream().anyMatch(o->o.id.equals("master")&&o.label.contains("原档已确认直属绑定")),"explicit authorized original relation available");
        ok(v4.giftItemOptions().stream().anyMatch(o->o.id.equals("guide")&&o.label.contains("领域物资")),"actual V4 known domain item key");
        Preview dp=config(rule,world,v4);ok(dp.giftPolicy==null&&"direct_gift".equals(dp.kind)&&"TW-domain-4".equals(dp.toSchema),"actual V4 direct return rule, no policy rewrite");
        Preview ordinary=config(normal,world,inspect(normal,world));
        ok("exchange".equals(ordinary.kind)&&ordinary.toSchema.equals("TW-domain-4"),"ordinary V4 rule not downgrade");
        JSONObject blocked=f.getJSONObject("blockedAmend");
        Inspect lockedPolicy=inspect(blocked,world);ok(lockedPolicy.pendingGiftCount==1,"actual total from policy inspect");
        Preview bp=new Preview(blocked.getJSONObject("preview"),lockedPolicy,blocked.getJSONObject("draft"));
        ok(!bp.ready&&!bp.canCommit&&!bp.problems.isEmpty(),"would reduce below actual locked gift rejected");
        Preview ap=config(amend,world,inspect(amend,world));ok(ap.giftPolicy.maxPending==5&&ap.giftPolicy.maxQuantity==12,"actual amended policy");

        JSONObject entry=f.getJSONObject("lock"),cancel=f.getJSONObject("cancel");
        GiftProtocol.View before=new GiftProtocol.View(entry.getJSONObject("before"),world);
        ok(before.policy.maxPending==4&&before.recipients.containsKey(target)&&before.inventory.get("guide").available==6,"actual owner stock and visible actor");
        GiftProtocol.Command invite=GiftProtocol.Command.invite(before,entry.getString("target"),entry.getString("item"),entry.getLong("quantity"));
        JSONObject command=invite.command(entry.getString("request"));
        ok("domain_gift".equals(command.getString("op"))&&"invite".equals(command.getString("operation"))&&command.getBoolean("confirmed")&&!command.has("accept"),"owner invite only");
        bad(()->GiftProtocol.Command.invite(before,"unknown","guide",1),"unknown/remote recipient");
        bad(()->GiftProtocol.Command.invite(before,target,"unknown",1),"unknown stock");
        bad(()->GiftProtocol.Command.invite(before,target,"guide",8),"beyond actual available");
        bad(()->GiftProtocol.Command.invite(before,target,"guide",0),"0 gift");
        JSONObject sameName=copy(entry.getJSONObject("before"));
        sameName.getJSONArray("people").put(new JSONObject().put("id","another").put("name",before.recipients.get(target)));
        GiftProtocol.View ambiguous=new GiftProtocol.View(sameName,world);
        bad(()->GiftProtocol.Command.invite(ambiguous,target,"guide",1),"unresolved same-name recipient");
        GiftProtocol.View after=GiftProtocol.confirmed(entry.getJSONObject("after"),invite,entry.getString("request"));
        ok(after.inventory.get("guide").available==4&&"pending".equals(after.offers.get(entry.getString("offer")).status),"actual lock pending not transfer acceptance");
        ok(after.eligibleReturns.isEmpty()&&after.returned.isEmpty(),"pending no reward");
        bad(()->GiftProtocol.confirmed(entry.getJSONObject("duplicate"),invite,entry.getString("request")),"idempotent invite retry not new settlement");
        ok(!invite.matches(after),"stale revision refuses re-use");
        JSONObject fakeAnswer=copy(entry.getJSONObject("after"));
        set(fakeAnswer.getJSONObject("gift_receipt"),"status","accepted");
        bad(()->GiftProtocol.confirmed(fakeAnswer,invite,entry.getString("request")),"player cannot fake acceptance");
        JSONObject noReceipt=copy(entry.getJSONObject("after"));noReceipt.remove("gift_receipt");
        bad(()->GiftProtocol.confirmed(noReceipt,invite,entry.getString("request")),"no actual gift receipt");
        JSONObject wrongRequest=copy(entry.getJSONObject("after"));set(wrongRequest.getJSONObject("gift_receipt").getJSONObject("command"),"request_id","wrong");
        bad(()->GiftProtocol.confirmed(wrongRequest,invite,entry.getString("request")),"wrong invite request");
        JSONObject badInventory=copy(entry.getJSONObject("after"));set(badInventory.getJSONObject("domain").getJSONObject("inventory").getJSONObject("guide"),"amount",6);
        bad(()->GiftProtocol.confirmed(badInventory,invite,entry.getString("request")),"outgoing gift not locked");
        GiftProtocol.View cancelBefore=new GiftProtocol.View(cancel.getJSONObject("before"),world);
        GiftProtocol.Command cancelCmd=GiftProtocol.Command.cancel(cancelBefore,cancel.getString("offer"));
        ok("cancel".equals(cancelCmd.command(cancel.getString("request")).getString("operation")),"owner cancel only");
        GiftProtocol.View cancelAfter=GiftProtocol.confirmed(cancel.getJSONObject("after"),cancelCmd,cancel.getString("request"));
        ok(cancelAfter.inventory.get("guide").available==6&&"cancelled".equals(cancelAfter.offers.get(cancel.getString("offer")).status),"actual restoration");
        bad(()->GiftProtocol.Command.cancel(cancelAfter,cancel.getString("offer")),"already cancelled no repeat restore");
        bad(()->GiftProtocol.confirmed(cancel.getJSONObject("duplicate"),cancelCmd,cancel.getString("request")),"idempotent cancel retry not another refund");
        JSONObject cancelWrong=copy(cancel.getJSONObject("after"));set(cancelWrong.getJSONObject("gift_receipt"),"target","another");
        bad(()->GiftProtocol.confirmed(cancelWrong,cancelCmd,cancel.getString("request")),"wrong cancel target");
        JSONObject cancelStock=copy(cancel.getJSONObject("after"));set(cancelStock.getJSONObject("domain").getJSONObject("inventory").getJSONObject("guide"),"amount",4);
        bad(()->GiftProtocol.confirmed(cancelStock,cancelCmd,cancel.getString("request")),"cancel did not restore actual stock");

        JSONObject acceptedLock=f.getJSONObject("acceptedLock");
        GiftProtocol.Command send=GiftProtocol.Command.invite(new GiftProtocol.View(acceptedLock.getJSONObject("before"),world),target,"guide",1);
        GiftProtocol.View pending=GiftProtocol.confirmed(acceptedLock.getJSONObject("after"),send,acceptedLock.getString("request"));
        ok(pending.returned.isEmpty(),"second pending no reward");
        GiftProtocol.View accepted=new GiftProtocol.View(f.getJSONObject("accepted"),world);
        GiftProtocol.Offer acceptedOffer=accepted.offers.get(acceptedLock.getString("offer"));
        ok("accepted".equals(acceptedOffer.status)&&accepted.hasReply(acceptedOffer),"actual independently accepted reply");
        ok(!accepted.eligibleReturns.isEmpty()&&accepted.returned.isEmpty(),"actual eligible evidence still not returned");
        bad(()->GiftProtocol.Command.cancel(accepted,acceptedOffer.id),"accepted gift cannot cancel");
        GiftProtocol.View returned=new GiftProtocol.View(f.getJSONObject("returned"),world);
        ok(returned.returned.size()==1&&returned.returned.get(0).offer.equals(acceptedOffer.id),"actual settled return only");
        ok(returned.eligibleReturns.isEmpty(),"claimed return no repeat available");
        JSONObject acceptedView=f.getJSONObject("accepted"),returnedView=f.getJSONObject("returned");
        JSONObject actualRule=null;String ruleId=returnedView.getJSONObject("domain_receipt").getString("rule");
        JSONArray rules=acceptedView.getJSONObject("domain").getJSONArray("rules");
        for(int i=0;i<rules.length();i++)if(ruleId.equals(rules.getJSONObject(i).getString("id")))actualRule=rules.getJSONObject(i);
        final JSONObject returnRule=actualRule;
        JSONObject evidence=returnedView.getJSONObject("domain_receipt").getJSONObject("evidence");
        GiftProtocol.View paid=GiftProtocol.confirmedReturn(acceptedView,returnedView,returnRule,evidence,f.getString("returnRequest"));
        ok(!paid.returned.isEmpty(),"actual eligible evidence and matching return receipt validated");
        bad(()->GiftProtocol.confirmedReturn(acceptedView,f.getJSONObject("returnDuplicate"),returnRule,evidence,f.getString("returnRequest")),"idempotent return retry not a repeat award");
        bad(()->GiftProtocol.confirmedReturn(acceptedView,returnedView,returnRule,evidence,"0".repeat(32)),"return request mismatch");
        JSONObject wrongReturn=copy(returnedView);set(wrongReturn.getJSONObject("domain_receipt").getJSONArray("changes").getJSONObject(0),"delta",99);
        bad(()->GiftProtocol.confirmedReturn(acceptedView,wrongReturn,returnRule,evidence,f.getString("returnRequest")),"fabricated return amount");
        bad(()->GiftProtocol.confirmedReturn(acceptedView,returnedView,returnRule,change(evidence,"id",cancel.getString("offer")),f.getString("returnRequest")),"return based on cancelled item");
        JSONObject rejectLock=f.getJSONObject("rejectedLock");
        GiftProtocol.View rejected=new GiftProtocol.View(f.getJSONObject("rejected"),world);
        GiftProtocol.Offer rejectedOffer=rejected.offers.get(rejectLock.getString("offer"));
        ok("rejected".equals(rejectedOffer.status)&&rejected.hasReply(rejectedOffer),"actual independently rejected reply");
        ok(rejected.inventory.get("guide").available.equals(new GiftProtocol.View(rejectLock.getJSONObject("before"),world).inventory.get("guide").available),"actual rejected gift restores exact stock");
        ok(rejected.returned.size()==1&&!rejected.returned.get(0).offer.equals(rejectedOffer.id),"no return for rejection");
        if(before.pendingCount!=null&&after.pendingCount!=null){
            ok(before.pendingCount==0&&after.pendingCount==1,"actual full pending projection");
            ok(after.inventory.get("guide").locked==2,"actual aggregate lock");
            JSONObject tamper=copy(entry.getJSONObject("after"));
            set(tamper.getJSONObject("domain").getJSONObject("gift_locked_inventory"),"guide",3);
            bad(()->new GiftProtocol.View(tamper,world),"tampered aggregate");
        }else{
            ok(before.pendingCount==null&&after.inventory.get("guide").locked==null,"no invented aggregate for old incomplete DTO");
        }
        JSONObject wrongScope=copy(f.getJSONObject("accepted"));set(wrongScope.getJSONObject("domain"),"owner","b");
        bad(()->new GiftProtocol.View(wrongScope,world),"another owner's gifts");
        JSONObject longPending=f.getJSONObject("longPending"),oldCancel=longPending.getJSONObject("cancel");String clone=longPending.getString("world");
        GiftProtocol.View oldBefore=new GiftProtocol.View(oldCancel.getJSONObject("before"),clone);
        ok(oldBefore.offers.size()==52&&oldBefore.pendingCount==2&&oldBefore.inventory.get("guide").locked==3,"all pending survives >50 terminal gifts and native replay");
        ok(oldBefore.offers.get(longPending.getString("early")).status.equals("pending")&&oldBefore.offers.get(longPending.getString("late")).status.equals("pending"),"old pending remains actually cancellable");
        GiftProtocol.Command oldCommand=GiftProtocol.Command.cancel(oldBefore,longPending.getString("early"));
        GiftProtocol.View oldAfter=GiftProtocol.confirmed(oldCancel.getJSONObject("after"),oldCommand,oldCancel.getString("request"));
        ok(oldAfter.pendingCount==1&&oldAfter.inventory.get("guide").locked==1&&oldAfter.inventory.get("guide").available==oldBefore.inventory.get("guide").available+2,"cancel old pending restores exact lock and stock");
        JSONObject missingOld=copy(oldCancel.getJSONObject("before"));
        JSONArray actualPending=missingOld.getJSONObject("domain").getJSONArray("outgoing_gifts");
        for(int i=0;i<actualPending.length();i++)if(actualPending.getJSONObject(i).getString("id").equals(longPending.getString("early"))){actualPending.remove(i);break;}
        bad(()->new GiftProtocol.View(missingOld,clone),"partial pending projection cannot hide locked offer");
        System.out.println("V4 GiftProtocol: "+checks+" assertions passed with actual merged V031 policy/escrow/NPC response/return receipts.");
    }
}
