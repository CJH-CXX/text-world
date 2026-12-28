package com.lumen.textworld;

import org.json.JSONArray;
import org.json.JSONObject;
import java.util.*;
import static com.lumen.textworld.RuleConfigProtocol.*;

/** A registered arrival rule does not yet represent an existing person.
 * Only an actual owner-scoped, settled actor_spawn receipt can identify them. */
final class SummonRuleProtocol {
    private SummonRuleProtocol(){}
    static final class Cost {
        final String key,label;
        final long amount,owned;
        Cost(JSONObject row){
            key=required(row.opt("key"),150,"费用资产");
            label=required(row.opt("label"),240,"资产名称");
            if(!id(key))throw invalid("费用资产无效。");
            amount=integer(row.opt("amount"),1,LIMIT,"实际费用");
            owned=integer(row.opt("owned"),0,LIMIT,"本人持有");
            if(amount>owned)throw invalid("实际费用超过本人持有的已确认余额。");
        }
    }
    static final class Preview {
        final String world,rule,title,name,place,source;
        final long revision;
        final boolean available;
        final List<Cost> costs;
        final String reason;final JSONObject priorDomain;
        Preview(String world,JSONObject view,JSONObject dto){
            if(!world(world)||view==null||dto==null||!world.equals(view.optString("id"))||
                !"summon".equals(dto.optString("trigger")))throw invalid("不是当前世界的实际到达规则。");
            this.world=world;revision=integer(view.opt("revision"),1,Integer.MAX_VALUE,"世界进度");
            JSONObject domain=view.optJSONObject("domain");
            if(domain==null||!("TW-domain-3".equals(domain.optString("schema"))||DiscipleProtocol.giftEnabled(domain.optString("schema")))||!"a".equals(domain.optString("owner"))||
                integer(domain.opt("revision"),1,Integer.MAX_VALUE,"领域进度")!=revision)throw invalid("当前领域状态未通过实际校验。");
            priorDomain=copy(domain);
            JSONArray actual=array(domain,"rules",2048,true);
            String nameOfRule=dto.optString("id");boolean matched=false;
            for(int i=0;i<actual.length();i++){
                JSONObject row=actual.optJSONObject(i);
                if(row!=null&&nameOfRule.equals(row.optString("id"))&&row.toString().equals(dto.toString())){matched=true;break;}
            }
            if(!matched)throw invalid("到达规则已过期或不是实际登记项。");
            rule=required(dto.opt("id"),150,"规则");if(!id(rule))throw invalid("规则编号无效。");
            title=required(dto.opt("title"),240,"实际规则名称");
            available=bool(dto,"available");reason=dto.optString("reason","当前条件不满足。");
            if(!available){name=place=source=null;costs=Collections.emptyList();return;}
            JSONObject arrival=dto.optJSONObject("arrival_preview");
            if(arrival==null||!"not_executed".equals(arrival.optString("status"))||
                arrival.has("actor_id")||arrival.has("card")||arrival.has("ref"))throw invalid("到达预览不能携带已创建人物或卡片。");
            name=required(arrival.opt("name"),80,"预定来者姓名");place=required(arrival.opt("place"),150,"已确认地点");
            source=required(arrival.opt("source"),512,"规则来源");
            if(!id(place))throw invalid("地点尚未确认。");
            List<Cost> result=new ArrayList<>();Set<String> keys=new HashSet<>();
            JSONArray values=array(dto,"costs",12,true);if(values.length()==0)throw invalid("没有已确认的实际到达费用。");
            for(int i=0;i<values.length();i++){
                JSONObject row=values.optJSONObject(i);if(row==null)throw invalid("费用资料未确认。");
                Cost c=new Cost(row);if(!keys.add(c.key))throw invalid("费用资产重复。");result.add(c);
            }
            costs=Collections.unmodifiableList(result);
        }
    }
    static final class Arrival {
        final String actorId,name,place,cardRef;final boolean rosterVisible;
        Arrival(String id,String name,String place,String cardRef,boolean roster){
            actorId=id;this.name=name;this.place=place;this.cardRef=cardRef;rosterVisible=roster;
        }
    }
    static Arrival confirmed(JSONObject response,Preview preview,String request){
        if(preview==null||!preview.available||!token(request)||response==null||!preview.world.equals(response.optString("id"))||
            integer(response.opt("revision"),1,Integer.MAX_VALUE,"到达回执进度")!=preview.revision+1)
            throw invalid("未能核对实际到达回执。请重新打开世界，不自动重试。");
        JSONObject receipt=response.optJSONObject("domain_receipt");
        if(receipt==null||!preview.rule.equals(receipt.optString("rule"))||!request.equals(receipt.optString("request_id"))||
           integer(receipt.opt("revision"),1,Integer.MAX_VALUE,"到达记录进度")!=preview.revision+1||
           !preview.title.equals(receipt.optString("title"))||!preview.source.equals(receipt.optString("source")))
            throw invalid("没有匹配当前确认凭证的实际到达记录。");
        JSONObject command=receipt.optJSONObject("command");
        if(command==null||!"a".equals(command.optString("actor"))||!request.equals(command.optString("request_id"))||
           !preview.rule.equals(command.optString("rule"))||!command.has("evidence")||!command.isNull("evidence"))
            throw invalid("到达执行者或规则回执不一致。");
        JSONObject actual=receipt.optJSONObject("spawned");
        if(actual==null||!preview.name.equals(actual.optString("name"))||!preview.place.equals(actual.optString("place"))||
           !preview.source.equals(actual.optString("source")))throw invalid("尚未确认预定来者的真实到达。");
        String actor=actual.optString("actor_id");
        if(!actor.matches("spawn_[a-f0-9]{20}"))throw invalid("来者身份未通过实际内核回执。");
        Map<String,Cost> expected=new HashMap<>();
        for(Cost c:preview.costs){expected.put("balances:"+c.key,c);expected.put("reserves:balances:"+c.key,c);}
        JSONArray changes=array(receipt,"changes",24,true);if(changes.length()!=expected.size())throw invalid("真实费用回执未完整。");
        for(int i=0;i<changes.length();i++){
            JSONObject d=changes.optJSONObject(i);if(d==null)throw invalid("费用记录格式无效。");
            String target=d.optString("target"),key=target+":"+d.optString("key");
            Cost c=expected.remove(key);if(c==null)throw invalid("出现未经确认的费用或奖励。");
            long before=integer(d.opt("before"),0,LIMIT,"资产变化前"),after=integer(d.opt("after"),0,LIMIT,"资产变化后"),
                 delta=integer(d.opt("delta"),-LIMIT,LIMIT,"资产变化");
            if(after-before!=delta||("balances".equals(target)?before!=c.owned||delta!=-c.amount:delta!=c.amount))
                throw invalid("到达费用与确认数值不一致。");
        }
        JSONObject domain=response.optJSONObject("domain");
        if(domain==null||!"a".equals(domain.optString("owner"))||(DiscipleProtocol.giftEnabled(domain.optString("schema"))&&!Boolean.TRUE.equals(response.opt("domain_committed")))||
           integer(domain.opt("revision"),1,Integer.MAX_VALUE,"到达领域进度")!=preview.revision+1)throw invalid("未读到到达后的实际领域记录。");
        if(DiscipleProtocol.enabled(preview.priorDomain.optString("schema")))DiscipleProtocol.unchangedDisciple(preview.priorDomain,domain);
        boolean settled=false;JSONArray receipts=array(domain,"receipts",64,true);
        for(int i=0;i<receipts.length();i++){
            JSONObject row=receipts.optJSONObject(i);
            if(row!=null&&request.equals(row.optString("request_id"))&&row.optJSONObject("spawned")!=null&&
               actor.equals(row.optJSONObject("spawned").optString("actor_id"))){settled=true;break;}
        }
        if(!settled)throw invalid("尚未读到实际领域到达凭证。");
        // Do not infer an actor using a name, a proposed path or a card ID.
        // Read only the currently visible dynamic actor roster.
        boolean visible=false;JSONArray people=array(response,"people",200,false);
        for(int i=0;i<people.length();i++){
            JSONObject row=people.optJSONObject(i);
            if(row!=null&&actor.equals(row.optString("id"))&&preview.name.equals(row.optString("name"))){visible=true;break;}
        }
        String cardRef=null;
        JSONObject actorRefs=response.optJSONObject("actor_card_refs");
        if(visible&&actorRefs!=null){
            String ref=actorRefs.optString(actor);
            if(ref.matches("character:[a-f0-9]{24}"))cardRef=ref;
        }
        return new Arrival(actor,preview.name,preview.place,cardRef,visible);
    }
}
