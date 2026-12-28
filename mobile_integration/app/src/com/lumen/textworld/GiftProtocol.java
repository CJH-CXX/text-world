package com.lumen.textworld;

import org.json.JSONArray;
import org.json.JSONObject;
import java.util.*;
import static com.lumen.textworld.RuleConfigProtocol.*;

/** Owner-facing actual gift escrow/receipt boundary. No NPC response operation.
 * Unknown balances/partial history cannot be inferred into actual quantities. */
final class GiftProtocol {
    private GiftProtocol(){}
    static final Set<String> STATES=Collections.unmodifiableSet(new HashSet<>(Arrays.asList("pending","accepted","rejected","cancelled")));
    static boolean offerId(String id){return id!=null&&id.matches("gift_[a-f0-9]{24}");}
    static String stateLabel(String state){
        switch(state){
            case "pending":return "待对方回应 · 已锁定";
            case "accepted":return "对方已实际接受";
            case "rejected":return "对方已拒绝 · 已恢复";
            case "cancelled":return "已取消 · 已恢复";
            default:return "状态未确认";
        }
    }
    static final class Item {
        final String id,label;final Long available,locked;
        Item(String id,String label,Long available,Long locked){this.id=id;this.label=label;this.available=available;this.locked=locked;}
    }
    static final class Offer {
        final String id,target,item,label,status;final long quantity,created,time;
        Offer(JSONObject row,long revision,Map<String,Item> inventory){
            id=required(row.opt("id"),64,"邀约");target=required(row.opt("target"),150,"实际受赠人物");
            item=required(row.opt("item"),150,"礼物");label=required(row.opt("label"),240,"礼物名称");
            status=required(row.opt("status"),32,"邀约状态");quantity=integer(row.opt("quantity"),1,1000,"真实赠礼数量");
            created=integer(row.opt("created_revision"),1,revision,"邀约记录");time=integer(row.opt("time"),0,LIMIT,"邀约时间");
            Item asset=inventory.get(item);
            if(!offerId(id)||!id(target)||"a".equals(target)||!"a".equals(row.optString("sender"))||
                !STATES.contains(status)||asset==null||!asset.label.equals(label))
                throw invalid("赠礼邀约与已确认的本人库存或人物状态不符。");
        }
        boolean sameIdentity(Offer other){return other!=null&&id.equals(other.id)&&target.equals(other.target)&&item.equals(other.item)&&label.equals(other.label)&&quantity==other.quantity&&created==other.created&&time==other.time;}
    }
    static final class Receipt {
        final String schema,offer,target,item,label,status;
        final long quantity,time;
        final Long revision;
        final JSONObject command,raw;
        Receipt(JSONObject r,Map<String,Item> items,long rev){
            schema=required(r.opt("schema"),80,"赠礼凭证");
            offer=required(r.opt("offer"),64,"邀约");target=required(r.opt("target"),150,"人物");
            item=required(r.opt("item"),150,"礼物");label=required(r.opt("label"),240,"礼物名称");
            status=required(r.opt("status"),32,"实际回应状态");
            quantity=integer(r.opt("quantity"),1,1000,"实际数量");time=integer(r.opt("time"),0,LIMIT,"回应时间");
            Item a=items.get(item);
            if(!offerId(offer)||!id(target)||"a".equals(target)||!"a".equals(r.optString("sender"))||
               !STATES.contains(status)||a==null||!a.label.equals(label))throw invalid("赠礼凭证与真实对象不一致。");
            if("TW-gift-receipt-1".equals(schema)){
                revision=integer(r.opt("revision"),1,rev,"真实邀请/取消记录进度");command=r.optJSONObject("command");
                if(command==null||!"a".equals(command.optString("actor"))||!id(command.optString("request_id")))
                    throw invalid("邀约回执缺少本人执行凭证。");
                String operation=command.optString("operation");
                if("invite".equals(operation)){
                    if(!"pending".equals(status)||!target.equals(command.optString("target"))||
                        !item.equals(command.optString("item"))||quantity!=integer(command.opt("quantity"),1,1000,"邀约数量"))
                        throw invalid("邀约记录与真实请求不一致。");
                }else if("cancel".equals(operation)){
                    if(!"cancelled".equals(status)||!offer.equals(command.optString("offer")))throw invalid("取消记录与实际邀约不一致。");
                }else throw invalid("本人不能代替其他人物回应。");
            }else if("TW-gift-response-1".equals(schema)){
                if(!"accepted".equals(status)&&!"rejected".equals(status))throw invalid("独立人物回应状态错误。");
                if(r.has("command"))throw invalid("独立人物回应不能来自玩家指令。");
                command=null;revision=null;
            }else throw invalid("赠礼凭证版本未知。");
            raw=copy(r);
        }
        boolean sameOffer(Offer g){return g!=null&&offer.equals(g.id)&&target.equals(g.target)&&item.equals(g.item)&&label.equals(g.label)&&quantity==g.quantity;}
    }
    static final class Returned {
        final String title,offer;final long revision;final List<String> changes;
        Returned(String title,String offer,long revision,List<String> changes){this.title=title;this.offer=offer;this.revision=revision;this.changes=changes;}
    }
    static final class View {
        final String world;
        final long revision;
        final Long time;
        final GiftPolicy policy;
        final Map<String,Item> inventory;
        final Map<String,String> recipients,knownNames;
        final Map<String,Offer> offers;
        final List<Receipt> receipts;
        final Integer pendingCount;
        final Map<String,Long> lockedByItem;
        final JSONObject balances,ownerDomain;
        final List<Returned> returned;
        final List<String> eligibleReturns;
        View(JSONObject view,String world){
            if(view==null||!world(world)||!world.equals(view.optString("id")))throw invalid("赠礼视图不属于当前世界。");
            this.world=world;revision=integer(view.opt("revision"),1,Integer.MAX_VALUE,"当前世界进度");
            Object clock=view.opt("worldtime");time=clock==null||clock==JSONObject.NULL?null:integer(clock,0,LIMIT,"世界时间");
            JSONObject domain=view.optJSONObject("domain");
            if(domain==null||!id(domain.optString("owner"))||!"a".equals(domain.optString("owner"))||
               integer(domain.opt("revision"),1,Integer.MAX_VALUE,"领域进度")!=revision)throw invalid("本人领域库存未核验。");
            if(!DiscipleProtocol.giftEnabled(domain.optString("schema")))throw invalid("独立赠礼许可尚未真实开启。");
            policy=new GiftPolicy(domain.optJSONObject("gift_policy"));
            JSONObject inv=domain.optJSONObject("inventory");JSONObject balanceRows=domain.optJSONObject("balances");
            if(inv==null||balanceRows==null)throw invalid("真实持有物资资料未返回。");
            balances=copy(balanceRows);ownerDomain=copy(domain);
            Map<String,Long> locked=new LinkedHashMap<>();
            JSONObject lockedMap=domain.optJSONObject("gift_locked_inventory");
            if(lockedMap!=null){
                Iterator<String> keys=lockedMap.keys();while(keys.hasNext()){
                    String k=keys.next();if(!inv.has(k))throw invalid("锁定物资不属于实际库存。");
                    locked.put(k,integer(lockedMap.opt(k),0,LIMIT,"实际锁定库存"));
                }
            }
            lockedByItem=lockedMap==null?null:Collections.unmodifiableMap(locked);
            Map<String,Item> stock=new LinkedHashMap<>();Iterator<String> names=inv.keys();int count=0;
            while(names.hasNext()){
                String item=names.next();JSONObject row=inv.optJSONObject(item);
                if(++count>4096||row==null||!id(item))throw invalid("库存条目无效。");
                String label=required(row.opt("label"),240,"实际物资名称");
                Long available=nullableAmount(row.opt("amount"));
                // The sum is from the real backend aggregation, not the recent receipt list.
                Long held=lockedMap==null?null:locked.getOrDefault(item,0L);
                stock.put(item,new Item(item,label,available,held));
            }inventory=Collections.unmodifiableMap(stock);
            Map<String,String> people=new LinkedHashMap<>();
            JSONArray nearby=array(view,"people",200,false);
            for(int i=0;i<nearby.length();i++){
                JSONObject row=nearby.optJSONObject(i);if(row==null)throw invalid("当前人物资料无效。");
                String who=row.optString("id"),label=row.optString("name");
                if(!id(who)||"a".equals(who)||!nonBlank(label))continue;
                people.put(who,required(label,240,"可见人物姓名"));
            }
            recipients=Collections.unmodifiableMap(people);
            Map<String,String> known=new LinkedHashMap<>(people);
            // Only explicitly public labels in this owner's actual domain, not
            // raw private profiles or other users' inventories.
            JSONObject entities=domain.optJSONObject("entities");if(entities!=null){
                Iterator<String> keys=entities.keys();while(keys.hasNext()){
                    String who=keys.next();JSONObject row=entities.optJSONObject(who);
                    if(row!=null&&"character".equals(row.optString("kind"))&&id(who)&&nonBlank(row.optString("label")))
                        known.putIfAbsent(who,row.optString("label"));
                }
            }
            knownNames=Collections.unmodifiableMap(known);
            JSONObject pendingField=domain;
            pendingCount=pendingField.has("pending_gift_count")?(int)integer(pendingField.opt("pending_gift_count"),0,policy.maxPending,"实际待回应总量"):null;
            Map<String,Offer> byId=new LinkedHashMap<>();
            // A new backend guarantees all pending even when the recent history is truncated.
            JSONArray pending=array(domain,"pending_gifts",32,false),outgoing=array(domain,"outgoing_gifts",128,true);
            for(JSONArray list:Arrays.asList(pending,outgoing))for(int i=0;i<list.length();i++){
                JSONObject row=list.optJSONObject(i);if(row==null)throw invalid("赠礼邀约格式错误。");
                Offer g=new Offer(row,revision,inventory);
                if(list==pending&&!"pending".equals(g.status))throw invalid("待回应列表出现已结算邀约。");
                Offer old=byId.putIfAbsent(g.id,g);
                if(old!=null&&(!old.sameIdentity(g)||!old.status.equals(g.status)))throw invalid("重复赠礼邀约状态冲突。");
            }
            Map<String,Long> totals=new HashMap<>();int pendingRows=0;
            for(Offer g:byId.values())if("pending".equals(g.status)){
                if(g.quantity>policy.maxQuantity)throw invalid("待回应数量超过真实许可。");
                pendingRows++;totals.put(g.item,totals.getOrDefault(g.item,0L)+g.quantity);
            }
            if(pendingRows>policy.maxPending||(pendingCount!=null&&pendingRows!=pendingCount))throw invalid("待回应记录未完整，须刷新全部锁定邀约。");
            if(lockedMap!=null&&pendingCount!=null){
                for(Item asset:inventory.values())if(!Objects.equals(asset.locked,totals.getOrDefault(asset.id,0L)))
                    throw invalid("实际锁定数量与完整待回应清单不一致。");
            }
            offers=Collections.unmodifiableMap(byId);
            List<Receipt> received=new ArrayList<>();JSONArray rr=array(domain,"gift_receipts",128,true);
            for(int i=0;i<rr.length();i++){
                JSONObject row=rr.optJSONObject(i);if(row==null)throw invalid("赠礼凭证格式错误。");
                Receipt r=new Receipt(row,inventory,revision);Offer g=offers.get(r.offer);
                if(g!=null&&!r.sameOffer(g))throw invalid("赠礼凭证与实际邀约身份冲突。");
                if(g!=null&&"TW-gift-response-1".equals(r.schema)&&!r.status.equals(g.status))throw invalid("实际独立回应与邀约状态冲突。");
                received.add(r);
            }
            receipts=Collections.unmodifiableList(received);
            // Only real configured direct-gift rules and their actual eligible
            // accepted evidence may surface possible future refunds.
            Map<String,String> returnRules=new HashMap<>();List<String> eligible=new ArrayList<>();
            JSONArray rules=array(domain,"rules",2048,false);
            for(int i=0;i<rules.length();i++){
                JSONObject r=rules.optJSONObject(i);if(r==null||!"direct_gift".equals(r.optString("trigger")))continue;
                returnRules.put(r.optString("id"),r.optString("title","已登记赠礼返还"));
                if(!Boolean.TRUE.equals(r.opt("available")))continue;
                JSONArray evidence=array(r,"eligible_evidence",20,false);
                for(int j=0;j<evidence.length();j++){
                    JSONObject item=evidence.optJSONObject(j);JSONObject ev=item==null?null:item.optJSONObject("evidence");
                    if(ev==null)continue;
                    Offer actual=offers.get(ev.optString("id"));
                    if(actual!=null&&"accepted".equals(actual.status)&&integer(ev.opt("seq"),1,revision,"真实回应记录")>actual.created)
                        eligible.add(r.optString("title","真实赠礼返还")+" · "+actual.label+"（已实际接受；返还尚未领取）");
                }
            }
            eligibleReturns=Collections.unmodifiableList(eligible);
            List<Returned> settled=new ArrayList<>();JSONArray realReturns=array(domain,"receipts",64,false);
            for(int i=0;i<realReturns.length();i++){
                JSONObject r=realReturns.optJSONObject(i);if(r==null||!returnRules.containsKey(r.optString("rule")))continue;
                JSONObject ev=r.optJSONObject("evidence"),cmd=r.optJSONObject("command");
                if(ev==null||cmd==null||!"a".equals(cmd.optString("actor"))||!offerId(ev.optString("id")))continue;
                Offer g=offers.get(ev.optString("id"));
                if(g!=null&&!"accepted".equals(g.status))throw invalid("未接受邀约不能显示实际返还。");
                long record=integer(r.opt("revision"),1,revision,"返还记录进度");
                if(integer(ev.opt("seq"),1,revision,"接受凭证进度")>=record)throw invalid("返还须发生在实际接受之后。");
                List<String> changes=new ArrayList<>();JSONArray delta=array(r,"changes",128,true);
                for(int j=0;j<delta.length();j++){
                    JSONObject d=delta.optJSONObject(j);if(d==null)continue;
                    long n=integer(d.opt("delta"),-LIMIT,LIMIT,"实际返还变化");
                    String key=d.optString("key"),target=d.optString("target");
                    if(n<=0)continue;
                    if("inventory".equals(target)&&inventory.containsKey(key))changes.add(inventory.get(key).label+" +"+n);
                    else if("balances".equals(target)){
                        JSONObject b=balances.optJSONObject(key);if(b!=null)changes.add(b.optString("label","已登记余额")+" +"+n);
                    }
                }
                if(!changes.isEmpty())settled.add(new Returned(returnRules.get(r.optString("rule")),ev.optString("id"),record,changes));
            }
            returned=Collections.unmodifiableList(settled);
        }
        String person(String id){return knownNames.getOrDefault(id,"此前邀约的人物（当前姓名未显示）");}
        Map<String,String> targetChoices(){
            Map<String,Integer> labels=new HashMap<>();for(String label:recipients.values())labels.put(label,labels.getOrDefault(label,0)+1);
            Map<String,String> choices=new LinkedHashMap<>();
            for(Map.Entry<String,String> e:recipients.entrySet())if(labels.get(e.getValue())==1)choices.put(e.getKey(),e.getValue());
            return choices;
        }
        List<Item> availableItems(){
            Map<String,Integer> counts=new HashMap<>();
            for(Item x:inventory.values())if(x.available!=null&&x.available>0)counts.put(x.label,counts.getOrDefault(x.label,0)+1);
            List<Item> items=new ArrayList<>();
            for(Item x:inventory.values())if(x.available!=null&&x.available>0&&counts.get(x.label)==1)items.add(x);
            return items;
        }
        boolean full(){return pendingCount!=null&&pendingCount>=policy.maxPending;}
        boolean hasReply(Offer g){
            for(Receipt r:receipts)if(r.sameOffer(g)&&r.status.equals(g.status))return true;
            return false;
        }
    }
    static final class Command {
        final View before;final String operation,target,item,offer,label;
        final long quantity,availableBefore;
        private Command(View v,String op,String target,String item,String offer,String label,long n,long available){
            before=v;operation=op;this.target=target;this.item=item;this.offer=offer;this.label=label;quantity=n;availableBefore=available;
        }
        static Command invite(View v,String target,String item,long quantity){
            if(v==null||!v.targetChoices().containsKey(target)||v.full()||quantity<1||quantity>v.policy.maxQuantity)
                throw invalid("待回应上限、真实在场人物或赠礼数量不满足。");
            Item x=null;for(Item choice:v.availableItems())if(choice.id.equals(item)){x=choice;break;}
            if(x==null||x.available==null||quantity>x.available)
                throw invalid("只有当前本人明确可区分的实际可用库存可以锁定赠礼。");
            return new Command(v,"invite",target,item,null,x.label,quantity,x.available);
        }
        static Command cancel(View v,String offer){
            Offer g=v==null?null:v.offers.get(offer);
            if(g==null||!"pending".equals(g.status))throw invalid("此邀约不是当前真实待回应状态，不能取消。");
            Item x=v.inventory.get(g.item);if(x==null||x.available==null)throw invalid("当前可用库存尚未核验。");
            return new Command(v,"cancel",g.target,g.item,g.id,g.label,g.quantity,x.available);
        }
        boolean matches(View v){
            if(v==null||!before.world.equals(v.world)||before.revision!=v.revision||!before.policy.equalsPolicy(v.policy))return false;
            try{
                Command fresh="invite".equals(operation)?invite(v,target,item,quantity):cancel(v,offer);
                return fresh.availableBefore==availableBefore&&fresh.quantity==quantity&&fresh.label.equals(label)&&fresh.item.equals(item)&&fresh.target.equals(target)&&
                        ("invite".equals(operation)||before.offers.get(offer).sameIdentity(v.offers.get(offer)));
            }catch(RuntimeException bad){return false;}
        }
        JSONObject command(String request){
            if(!token(request))throw invalid("请求编号无效。");
            JSONObject out=new JSONObject();set(out,"op","domain_gift");set(out,"id",before.world);set(out,"revision",before.revision);
            set(out,"request",request);set(out,"confirmed",true);set(out,"operation",operation);
            if("invite".equals(operation)){set(out,"target",target);set(out,"item",item);set(out,"quantity",quantity);}
            else set(out,"offer",offer);
            return out;
        }
    }
    /** Validate a V4 return using the actual accepted-evidence row shown to
     * the player, not a proposed reward or an invitation's pending state. */
    static View confirmedReturn(JSONObject before,JSONObject response,JSONObject rule,JSONObject evidence,String request){
        String world=before.optString("id");View initial=new View(before,world);
        String ruleId=rule.optString("id"),offer=evidence.optString("id");
        if(!offerId(offer)||!"direct_gift".equals(rule.optString("trigger"))||!token(request)||
                response==null||!Boolean.TRUE.equals(response.opt("domain_committed"))||!world.equals(response.optString("id"))||
                integer(response.opt("revision"),1,Integer.MAX_VALUE,"返还实际进度")!=initial.revision+1)
            throw invalid("没有匹配当前赠礼的实际返还记录。");
        JSONObject domain=before.optJSONObject("domain");JSONObject selected=null;
        JSONArray actualRules=array(domain,"rules",2048,true);
        for(int i=0;i<actualRules.length();i++){
            JSONObject row=actualRules.optJSONObject(i);if(row!=null&&ruleId.equals(row.optString("id"))&&same(row,rule)){selected=row;break;}
        }
        if(selected==null||!Boolean.TRUE.equals(selected.opt("available")))throw invalid("返还规则已过期或条件不满足。");
        JSONObject eligible=null;JSONArray options=array(selected,"eligible_evidence",20,true);
        for(int i=0;i<options.length();i++){
            JSONObject row=options.optJSONObject(i);if(row!=null&&same(row.opt("evidence"),evidence)){eligible=row;break;}
        }
        Offer actual=initial.offers.get(offer);
        if(eligible==null||(actual!=null&&!"accepted".equals(actual.status)))throw invalid("尚未实际接受，不能认定返还。");
        View updated=new View(response,world);
        if(!initial.policy.equalsPolicy(updated.policy)||!Objects.equals(initial.time,updated.time))throw invalid("返还不改变赠礼许可或世界时间。");
        if(DiscipleProtocol.enabled(initial.ownerDomain.optString("schema")))DiscipleProtocol.unchangedDisciple(initial.ownerDomain,updated.ownerDomain);
        JSONObject r=response.optJSONObject("domain_receipt");
        if(r==null||!ruleId.equals(r.optString("rule"))||!request.equals(r.optString("request_id"))||
           integer(r.opt("revision"),1,Integer.MAX_VALUE,"真实返还记录")!=updated.revision||
           !same(r.opt("evidence"),evidence))throw invalid("返还回执与确认的真实接受凭证不符。");
        JSONObject cmd=r.optJSONObject("command");
        if(cmd==null||!"a".equals(cmd.optString("actor"))||!ruleId.equals(cmd.optString("rule"))||
           !request.equals(cmd.optString("request_id"))||!same(cmd.opt("evidence"),evidence))throw invalid("返还请求身份不一致。");
        List<String> expected=new ArrayList<>();JSONArray desired=array(eligible,"changes",128,true);
        for(int i=0;i<desired.length();i++){
            JSONObject c=desired.optJSONObject(i);if(c==null)throw invalid("返还预览格式错误。");
            expected.add(required(c.opt("label"),240,"返还物资")+":"+integer(c.opt("delta"),1,LIMIT,"返还数量"));
        }
        JSONObject afterDomain=response.optJSONObject("domain");List<String> observed=new ArrayList<>();
        JSONArray returned=array(r,"changes",128,true);
        for(int i=0;i<returned.length();i++){
            JSONObject c=returned.optJSONObject(i);if(c==null)throw invalid("返还变化格式错误。");
            String scope=c.optString("target"),key=c.optString("key");
            long delta=integer(c.opt("delta"),-LIMIT,LIMIT,"实际资产变化");
            long old=integer(c.opt("before"),0,LIMIT,"返还前"),now=integer(c.opt("after"),0,LIMIT,"返还后");
            if(now-old!=delta)throw invalid("返还回执资产变化不守恒。");
            if(!"inventory".equals(scope)&&!"balances".equals(scope)){if(!"reserves".equals(scope)||delta>=0)throw invalid("出现未明确的返还资产变化。");continue;}
            JSONObject a=domain.optJSONObject(scope),b=afterDomain.optJSONObject(scope);
            JSONObject x=a==null?null:a.optJSONObject(key),y=b==null?null:b.optJSONObject(key);
            if(x==null||y==null||delta<=0||integer(x.opt("amount"),0,LIMIT,"实际原值")!=old||
               integer(y.opt("amount"),0,LIMIT,"实际新值")!=now)throw invalid("实际返还尚未入本人账本。");
            observed.add(required(x.opt("label"),240,"返还物资")+":"+delta);
        }
        Collections.sort(expected);Collections.sort(observed);
        if(expected.isEmpty()||!expected.equals(observed))throw invalid("实际返还数量不同于确认的有限奖励。");
        boolean recorded=false;
        for(Returned row:updated.returned)if(row.offer.equals(offer)&&row.revision==updated.revision){recorded=true;break;}
        if(!recorded)throw invalid("尚未读到真实返还记录。");
        return updated;
    }

    static View confirmed(JSONObject response,Command command,String request){
        if(response==null||!Boolean.TRUE.equals(response.opt("gift_committed"))||command==null||!token(request)||!command.before.world.equals(response.optString("id"))||
            integer(response.opt("revision"),1,Integer.MAX_VALUE,"真实赠礼回执进度")!=command.before.revision+1)
            throw invalid("未核对到赠礼真实结算回执；请刷新世界，不要自动重试。");
        View after=new View(response,command.before.world);
        if(DiscipleProtocol.enabled(command.before.ownerDomain.optString("schema")))DiscipleProtocol.unchangedDisciple(command.before.ownerDomain,after.ownerDomain);
        if(!after.policy.equalsPolicy(command.before.policy)||!same(command.before.balances,after.balances)||
            !Objects.equals(after.time,command.before.time))throw invalid("赠礼操作不应改变许可、余额或世界时间。");
        JSONObject raw=response.optJSONObject("gift_receipt");if(raw==null)throw invalid("后端没有实际赠礼回执。");
        Receipt r=new Receipt(raw,after.inventory,after.revision);boolean invite="invite".equals(command.operation);
        String status=invite?"pending":"cancelled";
        if(!"TW-gift-receipt-1".equals(r.schema)||r.revision==null||r.revision!=after.revision||r.command==null||
           !request.equals(r.command.optString("request_id"))||!command.operation.equals(r.command.optString("operation"))||
           !status.equals(r.status)||!command.target.equals(r.target)||!command.item.equals(r.item)||
           !command.label.equals(r.label)||command.quantity!=r.quantity||(invite?command.before.offers.containsKey(r.offer):!command.offer.equals(r.offer)))
            throw invalid("真实赠礼回执与当前用户确认不一致。");
        Offer g=after.offers.get(r.offer);
        if(g==null||!r.sameOffer(g)||!status.equals(g.status)||(invite&&g.created!=r.revision))
            throw invalid("实际邀约状态没有得到核验。");
        if(!invite&&!command.before.offers.get(command.offer).sameIdentity(g))throw invalid("取消回执不是原锁定邀约。");
        boolean recorded=false;for(Receipt row:after.receipts)if(same(row.raw,r.raw)){recorded=true;break;}
        if(!recorded)throw invalid("未读到该赠礼的真实记录。");
        if(!command.before.inventory.keySet().equals(after.inventory.keySet()))throw invalid("赠礼操作不应新增或移除物资类型。");
        long change=invite?-command.quantity:command.quantity;
        for(Item before:command.before.inventory.values()){
            Item now=after.inventory.get(before.id);
            Long expected=before.id.equals(command.item)?Long.valueOf(command.availableBefore+change):before.available;
            if(!before.label.equals(now.label)||!Objects.equals(expected,now.available))throw invalid("实际可用库存没有按确认数量锁定/恢复。");
            if(before.locked!=null&&now.locked!=null){
                long held=before.locked+(before.id.equals(command.item)?-change:0);
                if(now.locked!=held)throw invalid("实际锁定库存变化不匹配。");
            }
        }
        if(command.before.pendingCount!=null&&after.pendingCount!=null&&after.pendingCount!=command.before.pendingCount+(invite?1:-1))
            throw invalid("真实待回应邀约总数变化不一致。");
        return after;
    }
}
