package com.lumen.textworld;

import org.json.JSONObject;
import org.json.JSONArray;
import java.util.*;
import java.math.BigDecimal;
import static com.lumen.textworld.RuleConfigProtocol.*;

/** V5 owner-only, actual independent invitation/binding and verified policy.
 * No display inference from narrative kinship, original master field, or
 * aggregate disciple count; no player accept/reject operation. */
final class DiscipleProtocol {
    private DiscipleProtocol(){}
    static final String VERSION="TW-domain-5";
    static boolean enabled(String schema){return VERSION.equals(schema);}
    static boolean giftEnabled(String schema){return "TW-domain-4".equals(schema)||enabled(schema);}
    static boolean offerId(String raw){return raw!=null&&raw.matches("disciple_[a-f0-9]{24}");}
    private static JSONObject json(Object...pairs){JSONObject x=new JSONObject();for(int i=0;i<pairs.length;i+=2)set(x,(String)pairs[i],pairs[i+1]);return x;}
    private static JSONObject row(Object raw){if(!(raw instanceof JSONObject))throw invalid("真实收徒资料未完整核对。");return (JSONObject)raw;}
    private static String label(String raw){
        // Only existing M9 knowledge vocabulary, otherwise literal verified label.
        switch(raw){
            case "herbal_knowledge":return "药草知识";case "repair_knowledge":return "修理知识";
            case "service_knowledge":return "服务知识";case "opening_sect":return "初建宗门";
            case "local_circle":return "当地团体";default:return raw;
        }
    }
    static final class Group {
        final String id,label;final long members;
        Group(JSONObject r){id=required(r.opt("id"),120,"实际组织");label=DiscipleProtocol.label(required(r.opt("label"),200,"实际组织名称"));
            members=integer(r.opt("member_count"),1,10000,"真实组织成员数");if(!id(id))throw invalid("组织身份未核对。");}
    }
    static final class Qualification {
        final String kind,key,label,id;final BigDecimal current;
        Qualification(JSONObject r){
            kind=required(r.opt("kind"),40,"资格类型");key=required(r.opt("key"),120,"资格字段");
            label=DiscipleProtocol.label(required(r.opt("label"),200,"资格名称"));id=kind+":"+key;
            if(!Arrays.asList("knowledge","domain_attribute").contains(kind)||!id(key)||!(r.opt("current") instanceof Number))throw invalid("资格必须为已确认的实际数值。");
            try{current=new BigDecimal(r.opt("current").toString());}catch(NumberFormatException e){throw invalid("实际资格数值无效。");}
            if("knowledge".equals(kind)&&(current.scale()>0||current.signum()<0||current.compareTo(BigDecimal.valueOf(1000))>0))
                throw invalid("实际知识理解值无效。");
        }
        boolean meets(long minimum){return current.compareTo(BigDecimal.valueOf(minimum))>=0;}
        String display(){return label+" · 当前 "+current.toPlainString()+("knowledge".equals(kind)?"（知识理解）":"（已知数值）");}
    }
    static final class Policy {
        final String group,kind,key;final long maxPending,maxDisciples,minimum;final JSONObject raw;
        Policy(JSONObject r){
            if(r==null||r.length()!=4)throw invalid("缺少明确真实收徒政策。");
            group=required(r.opt("group"),120,"实际组织");
            maxPending=integer(r.opt("max_pending"),1,32,"待回应收徒上限");maxDisciples=integer(r.opt("max_disciples"),1,64,"最大真实绑定数");
            JSONObject q=row(r.opt("qualification"));
            kind=required(q.opt("kind"),40,"资格类型");key=required(q.opt("key"),120,"资格字段");
            if(q.length()!=3||!id(group)||!id(key)||!Arrays.asList("knowledge","domain_attribute").contains(kind))throw invalid("资格须明确已知数值或实际课程。");
            minimum=integer(q.opt("minimum"),1,"knowledge".equals(kind)?1000:LIMIT,"最低明确资格");
            raw=copy(r);
        }
        String qualificationId(){return kind+":"+key;}
        boolean samePolicy(Policy p){return p!=null&&same(raw,p.raw);}
    }
    static final class Options {
        final Policy current;final boolean requiresGift,canPropose;final Map<String,Group> groups;
        final Map<String,Qualification> qualifications;final List<String> blockers;
        Options(JSONObject o,String schema){
            if(o==null)throw invalid("尚未提供真实收徒前置资料。");
            current=o.optJSONObject("current_policy")==null?null:new Policy(o.optJSONObject("current_policy"));
            requiresGift=bool(o,"requires_gift_policy");canPropose=bool(o,"can_propose");
            if((current!=null)!=enabled(schema)||requiresGift==giftEnabled(schema))throw invalid("收徒与赠礼版本资料不一致。");
            LinkedHashMap<String,Group> g=new LinkedHashMap<>();JSONArray gg=array(o,"groups",256,true);
            for(int i=0;i<gg.length();i++){Group item=new Group(row(gg.opt(i)));if(g.put(item.id,item)!=null)throw invalid("组织选择重复。");}
            groups=Collections.unmodifiableMap(g);
            LinkedHashMap<String,Qualification> q=new LinkedHashMap<>();JSONArray qq=array(o,"qualifications",2048,true);
            for(int i=0;i<qq.length();i++){Qualification item=new Qualification(row(qq.opt(i)));if(q.put(item.id,item)!=null)throw invalid("资格选择重复。");}
            qualifications=Collections.unmodifiableMap(q);
            List<String> b=new ArrayList<>();JSONArray bb=array(o,"legacy_rule_blockers",2048,true);
            for(int i=0;i<bb.length();i++){JSONObject x=row(bb.opt(i));String title=required(x.opt("title"),240,"旧规则名称");if(!id(x.optString("id")))throw invalid("旧规则资料不完整。");b.add(title);}
            blockers=Collections.unmodifiableList(b);
            if(canPropose!=(!enabled(schema)&&!groups.isEmpty()&&!qualifications.isEmpty()&&blockers.isEmpty()))
                throw invalid("真实收徒候选资格不一致。");
        }
        List<Option> groupOptions(boolean onlyCurrent){
            List<Option> out=new ArrayList<>();for(Group g:groups.values())if(!onlyCurrent||current!=null&&current.group.equals(g.id))
                out.add(new Option(g.id,g.label+" · 实际成员 "+g.members,null,null));
            return out;
        }
        List<Option> qualificationOptions(){
            List<Option> out=new ArrayList<>();for(Qualification q:qualifications.values())out.add(new Option(q.id,q.display(),q.current,null));return out;
        }
        List<String> problems(){
            List<String> p=new ArrayList<>();if(groups.isEmpty())p.add("尚无你实际创立、仍为成员且已成立的组织；原文宗门和聚合人数不能代替。");
            if(qualifications.isEmpty())p.add("尚无已知数值资格或真实课程；文字境界不能换算。");
            if(!blockers.isEmpty())p.add("已有旧版文字绑定返还规则："+String.join("、",blockers)+"。须原样保存；当前不能安全升级，不删除或停用。");
            return p;
        }
        String groupLabel(String id){Group g=groups.get(id);return g==null?"原登记组织（当前未确认有效）":g.label;}
    }
    static void verifyPolicyCandidate(JSONObject draft,JSONObject c,Inspect inspect){
        Options o=inspect.discipleship;
        if(o==null||!o.canPropose||enabled(inspect.domainSchema)||!VERSION.equals(c.optString("target_schema"))||
           !"enable_discipleship".equals(c.optString("operation"))||!c.has("rule")||!c.isNull("rule")||
           array(c,"funding_transfers",24,true).length()!=0||array(c,"reserves",256,true).length()!=0||
           draft.has("definition")||array(draft,"funding",24,false).length()!=0)throw invalid("此收徒许可不能直接招募或扣除资产。");
        JSONObject f=copy(row(draft.opt("fields")));GiftPolicy gift;
        if(o.requiresGift){gift=new GiftPolicy(row(f.opt("gift_policy")));f.remove("gift_policy");}
        else{if(f.has("gift_policy")||inspect.policy==null)throw invalid("已有赠礼政策不可被收徒覆盖。");gift=inspect.policy;}
        Policy entered=new Policy(f),returned=new Policy(row(c.opt("discipleship_policy")));
        if(!entered.samePolicy(returned)||!gift.equalsPolicy(new GiftPolicy(row(c.opt("gift_policy"))))||
           !o.groups.containsKey(returned.group)||!o.qualifications.containsKey(returned.qualificationId()))
            throw invalid("实际收徒候选、资格、组织或赠礼设置与明确输入不一致。");
    }
    static void unchangedChapter(JSONObject a,JSONObject b){
        for(String k:Arrays.asList("worldtime","chapter_after","chapter_through","chapter_source"))
            if(!a.has(k)||!b.has(k)||!same(a.opt(k),b.opt(k)))throw invalid("该许可或邀约不应重写章节或推进时间。");
    }
    static void sameFields(JSONObject a,JSONObject b,String...fields){
        for(String k:fields)if(!same(a.opt(k),b.opt(k)))throw invalid("原有真实资料或账本不应变化。");
    }
    static void unchangedDisciple(JSONObject a,JSONObject b){
        sameFields(a,b,"discipleship_policy","disciple_offers","disciple_bindings","disciple_receipts");
    }
    static void migration(JSONObject before,JSONObject response,Preview p){
        if(p.disciplePolicy==null)return;
        JSONObject a=row(before.opt("domain")),b=row(response.opt("domain"));
        if(!p.fromSchema.equals(a.optString("schema"))||!VERSION.equals(b.optString("schema"))||
           !before.optString("id").equals(response.optString("id"))||before.optLong("revision")!=p.revision||response.optLong("revision")!=p.revision+1)
            throw invalid("收徒许可未绑定当前真实存档。");
        unchangedChapter(before,response);
        sameFields(a,b,"attributes","balances","inventory","entities","rules","receipts");
        if(giftEnabled(p.fromSchema))sameFields(a,b,"gift_policy","outgoing_gifts","gift_receipts","pending_gift_count","gift_locked_inventory");
        else if(array(b,"outgoing_gifts",128,true).length()!=0||array(b,"gift_receipts",128,true).length()!=0||
            b.optLong("pending_gift_count",-1)!=0||row(b.opt("gift_locked_inventory")).length()!=0)throw invalid("开启许可不应产生赠礼或锁定库存。");
        if(array(b,"disciple_offers",128,true).length()!=0||array(b,"disciple_receipts",128,true).length()!=0||
            row(b.opt("disciple_bindings")).length()!=0)throw invalid("开启收徒许可不应该凭空产生亲传或已接受邀请。");
    }
    private static final Set<String> STATES=new HashSet<>(Arrays.asList("pending","accepted","rejected","cancelled","ended"));
    static String status(String s){switch(s){
        case "pending":return "待对方独立回应";case "accepted":return "对方已实际接受";
        case "rejected":return "对方已拒绝，未登记关系";case "cancelled":return "已取消邀约";
        case "ended":return "真实师徒关系已结束";default:return "状态未确认";
    }}
    static final class Offer {
        final String id,target,group,status;final long revision,time;final Long settledTime;
        Offer(JSONObject r,Policy policy,long rev){
            id=required(r.opt("id"),64,"实际邀约");target=required(r.opt("target"),120,"受邀独立人物");group=r.optString("group");status=r.optString("status");
            revision=integer(r.opt("revision"),1,rev,"实际邀约进度");time=integer(r.opt("time"),0,LIMIT,"邀约时间");
            settledTime=r.has("settled_time")&&!r.isNull("settled_time")?integer(r.opt("settled_time"),time,LIMIT,"实际回应时间"):null;
            if(!offerId(id)||!id(target)||"a".equals(target)||!"a".equals(r.optString("master"))||!policy.group.equals(group)||
               !STATES.contains(status)||("pending".equals(status)!=(settledTime==null)))throw invalid("邀约状态与实际授权不一致。");
        }
        boolean sameIdentity(Offer x){return x!=null&&id.equals(x.id)&&target.equals(x.target)&&group.equals(x.group)&&revision==x.revision&&time==x.time;}
    }
    static final class Binding {
        final String target,offer,group,state;final long acceptedRevision,acceptedTime;final Long endedRevision;
        Binding(JSONObject r,String key,Policy policy,long rev){
            target=required(r.opt("target"),120,"实际绑定人物");offer=required(r.opt("offer"),64,"真实接受邀约");group=r.optString("group");state=r.optString("status");
            acceptedRevision=integer(r.opt("accepted_revision"),1,rev,"实际接受进度");acceptedTime=integer(r.opt("accepted_time"),0,LIMIT,"实际接受时间");
            endedRevision="ended".equals(state)?integer(r.opt("ended_revision"),acceptedRevision,rev,"实际结束进度"):null;
            if(endedRevision!=null)integer(r.opt("ended_time"),acceptedTime,LIMIT,"实际结束时间");
            if(!target.equals(key)||!id(target)||"a".equals(target)||!offerId(offer)||!"a".equals(r.optString("master"))||!policy.group.equals(group)||
               !Arrays.asList("active","ended").contains(state))throw invalid("实际师徒绑定与自主接受资料不一致。");
        }
    }
    static final class Receipt {
        final String schema,offer,target,group,status;final long revision,time;final JSONObject command,raw;
        Receipt(JSONObject r,Policy policy,long rev){
            schema=r.optString("schema");offer=r.optString("offer");target=r.optString("target");group=r.optString("group");status=r.optString("status");
            revision=integer(r.opt("revision"),1,rev,"真实收徒回执进度");time=integer(r.opt("time"),0,LIMIT,"真实回执时间");
            if(!offerId(offer)||!id(target)||"a".equals(target)||!"a".equals(r.optString("master"))||!policy.group.equals(group))throw invalid("回执与实际收徒对象不一致。");
            if("TW-disciple-command-1".equals(schema)){
                command=row(r.opt("command"));String operation=command.optString("operation");
                if(!"a".equals(command.optString("actor"))||!id(command.optString("request_id"))||
                   ("invite".equals(operation)?!(command.length()==4&&"pending".equals(status)&&target.equals(command.optString("target"))):
                    "cancel".equals(operation)?!(command.length()==4&&"cancelled".equals(status)&&offer.equals(command.optString("offer"))):true))
                    throw invalid("玩家仅能发出或取消真实邀约。");
            }else if("TW-disciple-response-1".equals(schema)){
                command=null;if(r.has("command")||!Arrays.asList("accepted","rejected","ended").contains(status))throw invalid("独立人物回应不能来自玩家命令。");
            }else throw invalid("未知收徒回执版本。");
            raw=copy(r);
        }
    }
    static final class View {
        final String world;final long revision;final Policy policy;final JSONObject domain,raw;
        final Map<String,String> targets,names;final Map<String,Offer> offers;final Map<String,Binding> bindings;
        final List<Receipt> receipts;final int pending,active,unidentified;
        View(JSONObject v,String id){
            if(v==null||!world(id)||!id.equals(v.optString("id")))throw invalid("收徒资料不属于当前世界。");
            world=id;revision=integer(v.opt("revision"),1,Integer.MAX_VALUE,"当前世界进度");raw=copy(v);
            domain=row(raw.opt("domain"));if(!VERSION.equals(domain.optString("schema"))||!"a".equals(domain.optString("owner"))||
               integer(domain.opt("revision"),1,Integer.MAX_VALUE,"收徒领域进度")!=revision)throw invalid("实际收徒机制尚未启用。");
            policy=new Policy(row(domain.opt("discipleship_policy")));
            Map<String,String> nearby=new LinkedHashMap<>(),known=new LinkedHashMap<>();JSONArray people=array(v,"people",200,false);
            for(int i=0;i<people.length();i++){JSONObject p=row(people.opt(i));String key=p.optString("id"),name=p.optString("name");if(id(key)&&!"a".equals(key)&&nonBlank(name)){nearby.put(key,name);known.put(key,name);}}
            JSONObject entities=domain.optJSONObject("entities");if(entities!=null){Iterator<String> k=entities.keys();while(k.hasNext()){
                String key=k.next();JSONObject p=entities.optJSONObject(key);if(p!=null&&"character".equals(p.optString("kind"))&&nonBlank(p.optString("label")))known.putIfAbsent(key,p.optString("label"));
            }}names=Collections.unmodifiableMap(known);
            LinkedHashMap<String,Offer> all=new LinkedHashMap<>();JSONArray os=array(domain,"disciple_offers",128,true);int pcount=0;
            for(int i=0;i<os.length();i++){Offer o=new Offer(row(os.opt(i)),policy,revision);if(all.put(o.id,o)!=null)throw invalid("重复收徒邀约。");if("pending".equals(o.status))pcount++;}
            offers=Collections.unmodifiableMap(all);pending=pcount;
            LinkedHashMap<String,Binding> bs=new LinkedHashMap<>();JSONObject b=row(domain.opt("disciple_bindings"));int ac=0;
            if(b.length()>4096)throw invalid("收徒绑定资料超出界面安全范围。");Iterator<String> keys=b.keys();
            while(keys.hasNext()){String k=keys.next();Binding x=new Binding(row(b.opt(k)),k,policy,revision);bs.put(k,x);boolean active="active".equals(x.state);if(active)ac++;
                Offer o=all.get(x.offer);if(o!=null&&(!x.target.equals(o.target)||!(active?"accepted":"ended").equals(o.status)||x.acceptedRevision<=o.revision))throw invalid("绑定不对应实际自主接受记录。");}
            bindings=Collections.unmodifiableMap(bs);active=ac;
            if(pending>policy.maxPending||active+pending>policy.maxDisciples)throw invalid("待回应与已登记数量超出许可。");
            Set<String> pendingTargets=new HashSet<>();for(Offer o:offers.values()){
                Binding x=bindings.get(o.target);
                if("pending".equals(o.status)&&(!pendingTargets.add(o.target)||x!=null))throw invalid("待回应不应产生实际师徒绑定。");
                if(Arrays.asList("accepted","ended").contains(o.status)&&(x==null||!x.offer.equals(o.id)))throw invalid("真实接受/结束记录缺少对应绑定。");
            }
            JSONArray rr=array(domain,"disciple_receipts",128,true);List<Receipt> read=new ArrayList<>();
            for(int i=0;i<rr.length();i++){Receipt r=new Receipt(row(rr.opt(i)),policy,revision);Offer o=offers.get(r.offer);
                if(o!=null&&(!o.target.equals(r.target)||r.revision<o.revision))throw invalid("回执与实际邀约身份冲突。");
                if("accepted".equals(r.status)){Binding x=bindings.get(r.target);if(x==null||!x.offer.equals(r.offer)||x.acceptedRevision!=r.revision)throw invalid("自主接受回执缺少绑定。");}
                read.add(r);
            }receipts=Collections.unmodifiableList(read);
            Map<String,String> t=new LinkedHashMap<>();Set<String> seen=new HashSet<>();Map<String,Integer> counts=new HashMap<>();
            for(String name:nearby.values())counts.put(name,counts.getOrDefault(name,0)+1);
            JSONArray candidates=array(domain,"eligible_disciple_targets",2048,true);int unknown=0;
            for(int i=0;i<candidates.length();i++){
                String k=required(candidates.opt(i),120,"实际合格邀约目标");
                if(!id(k)||"a".equals(k)||!seen.add(k)||pendingTargets.contains(k)||bindings.containsKey(k))throw invalid("候选未符合实际独立邀约条件。");
                String name=nearby.get(k);
                if(name==null||counts.get(name)!=1){unknown++;continue;}t.put(k,name);
            }
            if((pending>=policy.maxPending||active+pending>=policy.maxDisciples)&&!seen.isEmpty())throw invalid("已满的实际许可不能再邀请。");
            targets=Collections.unmodifiableMap(t);unidentified=unknown;
        }
        String person(String actor){return names.getOrDefault(actor,"此前已知人物（当前姓名未显示）");}
    }
    static final class Command {
        final View before;final String operation,target,offer;
        private Command(View v,String op,String target,String offer){before=v;operation=op;this.target=target;this.offer=offer;}
        static Command invite(View v,String who){if(v==null||!v.targets.containsKey(who))throw invalid("该独立人物尚未核对为实际同场合格对象。");return new Command(v,"invite",who,null);}
        static Command cancel(View v,String id){Offer o=v==null?null:v.offers.get(id);if(o==null||!"pending".equals(o.status))throw invalid("只有实际待回应邀约可以取消。");return new Command(v,"cancel",o.target,id);}
        boolean matches(View v){if(v==null||!before.world.equals(v.world)||before.revision!=v.revision||!before.policy.samePolicy(v.policy))return false;
            try{Command other="invite".equals(operation)?invite(v,target):cancel(v,offer);return target.equals(other.target);}catch(RuntimeException invalid){return false;}}
        JSONObject request(String req){
            if(!token(req))throw invalid("实际请求编号未确认。");
            JSONObject q=json("op","domain_disciple","id",before.world,"revision",before.revision,"request",req,"operation",operation,"confirmed",true);
            set(q,"invite".equals(operation)?"target":"offer","invite".equals(operation)?target:offer);return q;
        }
    }
    static View confirmed(JSONObject response,Command command,String request){
        if(response==null||command==null||!token(request)||!Boolean.TRUE.equals(response.opt("disciple_committed"))||
           !command.before.world.equals(response.optString("id"))||response.optLong("revision")!=command.before.revision+1)
            throw invalid("未取得真实收徒回执，请重新读取，不自动重试。");
        View after=new View(response,command.before.world);
        if(!command.before.policy.samePolicy(after.policy))throw invalid("收徒邀约不应调整许可证。");
        unchangedChapter(command.before.raw,response);
        sameFields(command.before.domain,after.domain,"attributes","balances","inventory","entities","rules","receipts","gift_policy","outgoing_gifts","gift_receipts","pending_gift_count","gift_locked_inventory","disciple_bindings");
        Receipt r=new Receipt(row(response.opt("disciple_receipt")),after.policy,after.revision);boolean invite="invite".equals(command.operation);
        if(r.command==null||!request.equals(r.command.optString("request_id"))||!command.operation.equals(r.command.optString("operation"))||
           !command.target.equals(r.target)||r.revision!=after.revision||!(invite?"pending":"cancelled").equals(r.status)||
           (invite?command.before.offers.containsKey(r.offer):!command.offer.equals(r.offer)))throw invalid("实际收徒回执与本次明确操作不符。");
        Offer o=after.offers.get(r.offer);if(o==null||!r.target.equals(o.target)||!r.status.equals(o.status)||
           (invite?o.revision!=r.revision:!o.sameIdentity(command.before.offers.get(command.offer))))throw invalid("未核对到实际邀约状态。");
        if(after.pending!=command.before.pending+(invite?1:-1)||after.active!=command.before.active||
           after.receipts.stream().noneMatch(x->same(x.raw,r.raw)))throw invalid("真实邀约未登记或虚构增加绑定。");
        return after;
    }
    static boolean eligibleReward(JSONObject before,JSONObject rule,JSONObject evidence){
        if(before==null||rule==null||evidence==null||!"disciple_accepted".equals(rule.optString("trigger"))||!Boolean.TRUE.equals(rule.opt("available")))return false;
        try{
            View v=new View(before,before.optString("id"));String offer=evidence.optString("id");
            if(!offerId(offer)||v.bindings.values().stream().noneMatch(b->"active".equals(b.state)&&offer.equals(b.offer)&&b.acceptedRevision==evidence.optLong("seq")))return false;
            JSONArray rs=array(v.domain,"rules",2048,true);boolean found=false;
            for(int i=0;i<rs.length();i++)if(same(rs.opt(i),rule)){found=true;break;}
            if(!found)return false;
            JSONArray evidenceRows=array(rule,"eligible_evidence",20,true);
            for(int i=0;i<evidenceRows.length();i++)if(same(row(evidenceRows.opt(i)).opt("evidence"),evidence))return true;
        }catch(RuntimeException invalid){return false;}return false;
    }
    static void confirmedReward(JSONObject before,JSONObject response,JSONObject rule,JSONObject evidence,String request){
        if(response==null||!eligibleReward(before,rule,evidence))throw invalid("当前实际独立接受凭证不符合奖励领取资格。");
        View a=new View(before,before.optString("id"));String offer=evidence.optString("id"),ruleId=rule.optString("id");
        if(!token(request)||!offerId(offer)||!"disciple_accepted".equals(rule.optString("trigger"))||!Boolean.TRUE.equals(rule.opt("available"))||
           !Boolean.TRUE.equals(response.opt("domain_committed"))||!a.world.equals(response.optString("id"))||response.optLong("revision")!=a.revision+1)
            throw invalid("尚未得到真实有限收徒奖励回执。");
        Binding binding=a.bindings.values().stream().filter(b->"active".equals(b.state)&&b.offer.equals(offer)&&b.acceptedRevision==evidence.optLong("seq")).findFirst().orElse(null);
        if(binding==null)throw invalid("未实际独立接受或关系已结束，不能领取奖励。");
        JSONObject selected=null;JSONArray rules=array(a.domain,"rules",2048,true);
        for(int i=0;i<rules.length();i++)if(same(rules.opt(i),rule)){selected=(JSONObject)rules.opt(i);break;}
        if(selected==null)throw invalid("已登记奖励规则已变化。");
        JSONObject permitted=null;JSONArray options=array(selected,"eligible_evidence",20,true);
        for(int i=0;i<options.length();i++){JSONObject row=row(options.opt(i));if(same(row.opt("evidence"),evidence)){permitted=row;break;}}
        if(permitted==null)throw invalid("没有可真实结算的本人接受凭证。");
        View b=new View(response,a.world);unchangedChapter(before,response);unchangedDisciple(a.domain,b.domain);
        sameFields(a.domain,b.domain,"gift_policy","outgoing_gifts","gift_receipts","pending_gift_count","gift_locked_inventory");
        JSONObject receipt=row(response.opt("domain_receipt")),r=row(receipt.opt("disciple_reward")),cmd=row(receipt.opt("command"));
        if(!ruleId.equals(receipt.optString("rule"))||!request.equals(receipt.optString("request_id"))||receipt.optLong("revision")!=b.revision||
           !same(receipt.opt("evidence"),evidence)||!offer.equals(r.optString("offer"))||!binding.target.equals(r.optString("target"))||
           !binding.group.equals(r.optString("group"))||!"a".equals(cmd.optString("actor"))||!request.equals(cmd.optString("request_id"))||
           !ruleId.equals(cmd.optString("rule"))||!same(cmd.opt("evidence"),evidence))throw invalid("真实奖励凭证与明确接受记录不一致。");
        List<String> wanted=new ArrayList<>(),observed=new ArrayList<>();JSONArray changes=array(permitted,"changes",128,true);
        for(int i=0;i<changes.length();i++){JSONObject c=row(changes.opt(i));wanted.add(required(c.opt("label"),240,"明确奖励")+":"+integer(c.opt("delta"),1,LIMIT,"有限奖励"));}
        JSONArray paid=array(receipt,"changes",128,true);
        Map<String,Long> ownerDeltas=new HashMap<>(),reserveDeltas=new HashMap<>();
        for(int i=0;i<paid.length();i++){JSONObject c=row(paid.opt(i));String target=c.optString("target"),key=c.optString("key");
            long prev=integer(c.opt("before"),0,LIMIT,"奖励前"),now=integer(c.opt("after"),0,LIMIT,"奖励后"),delta=integer(c.opt("delta"),-LIMIT,LIMIT,"真实奖励变化");
            if(now-prev!=delta)throw invalid("实际奖励账本不守恒。");
            if("reserves".equals(target)){if(delta>=0||reserveDeltas.put(key,delta)!=null)throw invalid("有限奖励储备异常。");continue;}
            if(!Arrays.asList("inventory","balances").contains(target)||delta<=0)throw invalid("实际奖励超出约定资产。");
            JSONObject x=row(row(a.domain.opt(target)).opt(key)),y=row(row(b.domain.opt(target)).opt(key));
            if(integer(x.opt("amount"),0,LIMIT,"真实旧量")!=prev||integer(y.opt("amount"),0,LIMIT,"真实新量")!=now)throw invalid("奖励未实际进入本人账本。");
            if(ownerDeltas.put(target+":"+key,delta)!=null)throw invalid("奖励资产变化重复。");
            observed.add(required(x.opt("label"),240,"实际奖励名称")+":"+delta);
        }
        if(ownerDeltas.size()!=reserveDeltas.size())throw invalid("有限储备与实际奖励不匹配。");
        for(Map.Entry<String,Long> x:ownerDeltas.entrySet())if(!Objects.equals(reserveDeltas.get(x.getKey()),-x.getValue()))throw invalid("实际有限储备未对应奖励支出。");
        for(String scope:Arrays.asList("inventory","balances")){
            JSONObject old=row(a.domain.opt(scope)),now=row(b.domain.opt(scope));if(old.length()!=now.length())throw invalid("奖励不应增加未明确物资种类。");
            Iterator<String> keys=old.keys();while(keys.hasNext()){String k=keys.next();JSONObject x=row(old.opt(k)),y=row(now.opt(k));
                if(!ownerDeltas.containsKey(scope+":"+k)&&!same(x,y))throw invalid("无关本人资产发生变化，回执无法核验。");}
        }
        Collections.sort(wanted);Collections.sort(observed);
        if(wanted.isEmpty()||!wanted.equals(observed))throw invalid("真实奖励数量与已确认预览不符。");
        JSONArray receipts=array(b.domain,"receipts",128,true);boolean found=false;
        for(int i=0;i<receipts.length();i++)if(same(receipts.opt(i),receipt)){found=true;break;}
        if(!found)throw invalid("奖励未见实际结算记录。");
        boolean claimed=false;JSONArray latest=array(b.domain,"rules",2048,true);
        for(int i=0;i<latest.length();i++){JSONObject x=row(latest.opt(i));if(ruleId.equals(x.optString("id"))&&"disciple_accepted".equals(x.optString("trigger"))&&Boolean.TRUE.equals(x.opt("claimed"))){
            boolean still=false;JSONArray es=array(x,"eligible_evidence",20,false);for(int j=0;j<es.length();j++){JSONObject ev=row(es.opt(j)).optJSONObject("evidence");if(same(ev,evidence))still=true;}
            claimed=!still;break;
        }}
        if(!claimed)throw invalid("一次性实际接受奖励没有标记已领取。");
    }
}
