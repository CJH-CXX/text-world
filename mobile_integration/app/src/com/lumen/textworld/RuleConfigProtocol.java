package com.lumen.textworld;

import org.json.JSONArray;
import org.json.JSONObject;
import java.util.*;
import java.math.BigDecimal;

/** Typed boundary for author-rule configuration. Never constructs an executable
 * candidate or a new actor. Host-only token binds the full actual preview. */
final class RuleConfigProtocol {
    static final String SCHEMA="textworld.domain-rule-candidate/1";
    static final long LIMIT=1_000_000_000_000L;
    static final Set<String> KINDS=Collections.unmodifiableSet(new LinkedHashSet<>(Arrays.asList(
        "exchange","draw","direct_gift","training","cultivation_feedback","summon","gift_policy","discipleship_policy","disciple_accepted")));
    private RuleConfigProtocol(){}
    static JSONObject copy(JSONObject o){try{return new JSONObject(o.toString());}catch(org.json.JSONException e){throw invalid("规则结构不可读。");}}
    static void set(JSONObject o,String key,Object value){try{if(value!=null)o.put(key,value);}catch(org.json.JSONException e){throw invalid("规则字段格式无效。");}}
    static IllegalArgumentException invalid(String msg){return new IllegalArgumentException(msg);}
    static String required(Object value,int max,String label){
        if(!(value instanceof String)||!nonBlank((String)value)||((String)value).codePointCount(0,((String)value).length())>max)
            throw invalid(label+"未填写或格式不正确。");
        return (String)value;
    }
    static boolean nonBlank(String value){return value!=null&&value.codePoints().anyMatch(c->!Character.isWhitespace(c)&&!Character.isSpaceChar(c))&&value.indexOf('\0')<0;}
    static String optional(Object value,int max){
        if(value==null||value==JSONObject.NULL)return null;
        return required(value,max,"文字");
    }
    static boolean bool(JSONObject o,String key){
        Object v=o.opt(key);if(!(v instanceof Boolean))throw invalid("后端未明确给出 "+key+" 状态。");return Boolean.TRUE.equals(v);
    }
    static long integer(Object v,long low,long high,String field){
        if(!(v instanceof Integer)&&!(v instanceof Long))throw invalid(field+"必须为明确整数。");
        long n=((Number)v).longValue();if(n<low||n>high)throw invalid(field+"超出可确认范围。");return n;
    }
    static Long nullableAmount(Object v){
        if(v==null||v==JSONObject.NULL)return null;return integer(v,0,LIMIT,"数量");
    }
    static Long positive(String s,long max,String label){
        if(s==null||s.trim().isEmpty())return null;
        if(!s.trim().matches("[0-9]{1,13}"))throw invalid(label+"请输入正整数。");
        try{long n=Long.parseLong(s.trim());if(n<1||n>max)throw invalid(label+"超出允许范围。");return n;}
        catch(NumberFormatException e){throw invalid(label+"超出允许范围。");}
    }
    static Double scalar01(String s,String label){
        if(s==null||s.trim().isEmpty())return null;
        try{
            BigDecimal n=new BigDecimal(s.trim());
            if(n.compareTo(BigDecimal.ZERO)<0||n.compareTo(BigDecimal.ONE)>0||n.scale()>8)throw invalid(label+"需要 0–1 的明确数值。");
            return n.doubleValue();
        }catch(NumberFormatException e){throw invalid(label+"需要 0–1 的明确数值。");}
    }
    static boolean id(String s){return s!=null&&s.matches("[A-Za-z0-9_.:-]{1,150}");}
    static boolean world(String s){return s!=null&&s.matches("[a-f0-9]{32}");}
    static boolean hash(String s){return s!=null&&s.matches("[a-f0-9]{64}");}
    static boolean token(String s){return s!=null&&s.matches("[A-Za-z0-9_.:-]{16,240}");}
    static String kindLabel(String kind){
        switch(kind){
            case "exchange":return "有限物资兑换";
            case "draw":return "有限奖池抽取";
            case "direct_gift":return "真实赠礼返还";
            case "training":return "独立人物定时修习";
            case "cultivation_feedback":return "真实修习结果返还";
            case "summon":return "独立人物一次性到达";
            case "gift_policy":return "独立赠礼许可";
            case "discipleship_policy":return "真实自主收徒许可";
            case "disciple_accepted":return "真实接受后一次奖励";
            default:return "尚未支持的规则";
        }
    }
    static String amount(Long n){return n==null?"未确认":String.valueOf(n);}
    static String textValue(Object raw){
        if(raw==null||raw==JSONObject.NULL)return "未确认";
        if(raw instanceof String)return (String)raw;
        if(raw instanceof Boolean)return (Boolean)raw?"是":"否";
        if(raw instanceof Number)return String.valueOf(raw);
        return "未确认";
    }
    static String labelField(String field){
        if(field==null)return "规则资料";
        if(field.startsWith("fields.profile."))return "独立人物资料";
        if(field.contains("funding"))return "有限储备来源";
        if(field.contains("cost"))return "费用";
        if(field.contains("reward")||field.contains("prize"))return "奖励与奖池";
        if(field.contains("unit"))return "已确认修习单位";
        if(field.contains("actor")||field.contains("target"))return "实际独立人物";
        if(field.contains("source"))return "原始来源";
        if(field.contains("condition"))return "已确认条件";
        if(field.equals("title"))return "规则名称";
        if(field.equals("kind"))return "执行机制";
        return "规则资料";
    }
    static JSONArray array(JSONObject o,String key,int max,boolean necessary){
        JSONArray out=o.optJSONArray(key);
        if(out==null){if(necessary)throw invalid("后端规则资料不完整。");return new JSONArray();}
        if(out.length()>max)throw invalid("规则资料超过安全显示上限。");
        return out;
    }
    static List<String> notices(JSONObject o,String key,int max,int len){
        JSONArray rows=array(o,key,max,false);ArrayList<String> out=new ArrayList<>();
        for(int i=0;i<rows.length();i++)out.add(required(rows.opt(i),len,"提示"));
        return Collections.unmodifiableList(out);
    }
    static final class Option {
        final String id,label;final Object current;final JSONObject raw;
        Option(String id,String label,Object current,JSONObject raw){this.id=id;this.label=label;this.current=current;this.raw=raw;}
    }
    static final class Asset {
        final String id,label,kind;final Long owned,reserve,fundable,reserved;
        final boolean known,reserveRegistered,reservedAll;
        Asset(JSONObject o){
            id=required(o.opt("id"),150,"资产");label=required(o.opt("label"),240,"资产名称");kind=required(o.opt("kind"),16,"资产类别");
            if(!id(id)||!("balances".equals(kind)||"inventory".equals(kind))||!id.startsWith(kind+":"))throw invalid("资产类别不一致。");
            owned=nullableAmount(o.opt("owned"));reserve=nullableAmount(o.opt("reserve"));fundable=nullableAmount(o.opt("fundable"));reserved=nullableAmount(o.opt("reserved_quantity"));
            known=bool(o,"quantity_known");reserveRegistered=bool(o,"reserve_registered");reservedAll=bool(o,"reserved_all");
            if(known!=(owned!=null)||reserveRegistered!=(reserve!=null)||(!known&&fundable!=null)||
                (known&&(fundable==null||fundable>owned))||(reservedAll&&known&&fundable!=0))throw invalid("资产数量状态矛盾。");
        }
        String summary(){return label+" · 持有 "+amount(owned)+" · 可转入 "+amount(fundable)+" · 储备 "+(reserveRegistered?amount(reserve):"未建立");}
    }
    static final class Hint {
        final String field,asset,sourceSpan;final long quantity;
        Hint(JSONObject row,Map<String,Asset> assets){
            field=required(row.opt("field"),32,"原文字段");
            asset=required(row.opt("asset"),150,"资产");
            quantity=integer(row.opt("quantity"),1,LIMIT,"原文数量");
            sourceSpan=required(row.opt("source_span"),4000,"原文依据");
            if(!Arrays.asList("costs","rewards").contains(field)||!assets.containsKey(asset)||
               !"explicit_source_needs_confirmation".equals(row.optString("status")))throw invalid("原文明确信息未通过确认边界。");
        }
    }
    static final class Source {
        final String id,description,execution,kind;
        final List<String> hints;
        final List<Hint> facts;
        Source(JSONObject row,Map<String,Asset> assets){
            id=required(row.opt("id"),100,"来源编号");description=required(row.opt("description"),4000,"原文规则");
            execution=optional(row.opt("execution_status"),80);kind=optional(row.opt("source_kind"),80);
            if(!id(id)||bool(row,"auto_enabled"))throw invalid("原始文字不可自动启用为规则。");
            ArrayList<String> k=new ArrayList<>();
            for(String v:notices(row,"kind_hints",8,80))if(KINDS.contains(v))k.add(v);
            hints=Collections.unmodifiableList(k);
            JSONArray values=array(row,"determinate_fields",24,false);List<Hint> f=new ArrayList<>();
            for(int i=0;i<values.length();i++){
                JSONObject item=values.optJSONObject(i);if(item==null)throw invalid("原文字段格式错误。");
                Hint fact=new Hint(item,assets);
                // Even a host's stated fact should carry a literal source span.
                if(!description.contains(fact.sourceSpan))throw invalid("原文依据与来源描述不一致。");
                f.add(fact);
            }
            facts=Collections.unmodifiableList(f);
        }
        boolean narrativeOnly(){return "narrative_preference".equals(kind)||"preference_only".equals(execution);}
    }
    static final class Inspect {
        final String world;final long revision;
        final String currentPlace,currentPlaceLabel,domainSchema;
        final GiftPolicy policy;
        final Integer pendingGiftCount;
        final DiscipleProtocol.Options discipleship;
        final Map<String,Asset> assets;
        final Map<String,Source> sources;
        final List<String> kinds;
        final JSONObject ownerAttrs;
        final List<Option> entities,held,groups,registered,arrival;
        Inspect(JSONObject response,String world,long rev){
            if(!world(world)||response==null||!SCHEMA.equals(response.optString("schema"))||bool(response,"uses_model"))
                throw invalid("规则来源响应无效，未改动世界。");
            if(array(response,"errors",256,false).length()>0)throw invalid(messages(response,"errors").get(0));
            if(integer(response.opt("revision"),1,Integer.MAX_VALUE,"世界进度")!=rev)throw invalid("世界已经变化，请重新读取规则。");
            this.world=world;this.revision=rev;
            domainSchema=required(response.opt("domain_schema"),24,"领域版本");
            if(!domainSchema.matches("TW-domain-[12345]"))throw invalid("该领域版本尚未支持。");
            JSONObject rawPolicy=response.optJSONObject("gift_policy");
            if(DiscipleProtocol.giftEnabled(domainSchema)){
                if(rawPolicy==null)throw invalid("已启用赠礼的领域缺少实际授权政策。");
                policy=new GiftPolicy(rawPolicy);
                pendingGiftCount=(int)integer(response.opt("pending_gift_count"),0,policy.maxPending,"实际待回应赠礼数量");
            }else{
                if(rawPolicy!=null)throw invalid("未启用赠礼的领域不应存在赠礼许可。");
                policy=null;
                pendingGiftCount=response.has("pending_gift_count")?(int)integer(response.opt("pending_gift_count"),0,0,"待回应赠礼数量"):null;
            }
            if(response.has("id")&&!world.equals(response.optString("id")))throw invalid("规则来源与当前世界不一致。");
            Map<String,Asset> a=new LinkedHashMap<>();JSONArray assetRows=array(response,"assets",8192,true);
            for(int i=0;i<assetRows.length();i++){
                JSONObject row=assetRows.optJSONObject(i);if(row==null)throw invalid("资产格式无效。");
                Asset asset=new Asset(row);if(a.put(asset.id,asset)!=null)throw invalid("资产重复。");
            }
            assets=Collections.unmodifiableMap(a);
            Map<String,Source> src=new LinkedHashMap<>();JSONArray sourceRows=array(response,"sources",4096,true);
            for(int i=0;i<sourceRows.length();i++){
                JSONObject row=sourceRows.optJSONObject(i);if(row==null)throw invalid("规则来源格式无效。");
                Source s=new Source(row,a);if(src.put(s.id,s)!=null)throw invalid("规则来源重复。");
            }
            sources=Collections.unmodifiableMap(src);
            List<String> allowed=new ArrayList<>();JSONArray kindRows=array(response,"kinds",32,true);
            for(int i=0;i<kindRows.length();i++){
                JSONObject row=kindRows.optJSONObject(i);if(row==null)continue;String k=row.optString("id");
                if(KINDS.contains(k)&&!allowed.contains(k))allowed.add(k);
            }
            JSONObject options=response.optJSONObject("discipleship_options");
            discipleship=options==null?null:new DiscipleProtocol.Options(options,domainSchema);
            if(DiscipleProtocol.enabled(domainSchema)&&discipleship==null)throw invalid("缺少实际V5收徒许可前置资料。");
            JSONArray newKinds=array(response,"new_kinds",8,false);
            for(int i=0;i<newKinds.length();i++){
                JSONObject item=newKinds.optJSONObject(i);String k=item==null?"":item.optString("id");
                String expected=DiscipleProtocol.enabled(domainSchema)?"disciple_accepted":"discipleship_policy";
                if(discipleship==null||!expected.equals(k)||allowed.contains(k))throw invalid("新领域机制与实际版本不一致。");
                allowed.add(k);
            }
            kinds=Collections.unmodifiableList(allowed);
            currentPlace=optional(response.opt("current_place"),100);
            currentPlaceLabel=optional(response.opt("current_place_label"),160);
            JSONObject oa=response.optJSONObject("owner_attributes");ownerAttrs=oa==null?new JSONObject():copy(oa);
            entities=options(response,"entities",200,"label");held=options(response,"held_items",2048,"label");
            groups=options(response,"groups",256,"label");registered=options(response,"registered_rules",2048,"title");
            arrival=options(response,"arrival_supply_options",256,"label");
        }
        List<Option> assetOptions(boolean costs,boolean funding){
            List<Option> out=new ArrayList<>();for(Asset a:assets.values()){
                if(!a.known||(costs&&!"balances".equals(a.kind))||(funding&&(a.fundable==null||a.fundable<=0)))continue;
                String amount=funding?"可转入 "+RuleConfigProtocol.amount(a.fundable):"持有 "+RuleConfigProtocol.amount(a.owned)+" · 储备 "+(a.reserveRegistered?RuleConfigProtocol.amount(a.reserve):"未建立");
                out.add(new Option(a.id,a.label+" · "+amount,a.owned,null));
            }return out;
        }
        List<Option> attributes(JSONObject map,String type,boolean publicOnly,boolean direct){
            if(map==null)return Collections.emptyList();
            List<Option> out=new ArrayList<>();Iterator<String> keys=map.keys();
            while(keys.hasNext()){
                String id=keys.next();JSONObject item=map.optJSONObject(id);if(item==null||!id(id))continue;
                if(publicOnly&&!"public".equals(item.optString("scope")))continue;
                if(type!=null&&!type.equals(item.optString("type")))continue;
                Object value=item.opt("value");if(value==null||value==JSONObject.NULL||direct&&!"a".equals(value))continue;
                String label=item.optString("label","");if(label.trim().isEmpty())continue;
                out.add(new Option(id,label+(direct?" · 已确认直属":(" · "+textValue(value))),value,item));
            }return out;
        }
        List<Option> actorOptions(){
            Map<String,Integer> labels=new HashMap<>();for(Option o:entities)labels.put(o.label,labels.getOrDefault(o.label,0)+1);
            List<Option> out=new ArrayList<>();for(Option o:entities)if(labels.get(o.label)==1)out.add(o);
            return out;
        }
        List<Option> relationOptions(Option entity){
            if(entity==null||entity.raw==null)return Collections.emptyList();
            if(DiscipleProtocol.enabled(domainSchema))
                return Collections.singletonList(new Option("registered_disciple","须实际自主接受并有有效绑定（仅登记未来规则）",null,null));
            LinkedHashMap<String,Option> choices=new LinkedHashMap<>();
            for(Option item:attributes(entity.raw.optJSONObject("attributes"),"text",true,true))choices.put(item.id,item);
            JSONArray verified=array(entity.raw,"author_confirmed_relationships",32,false);
            for(int i=0;i<verified.length();i++){
                JSONObject row=verified.optJSONObject(i);if(row==null||!"author_confirmed_original_binding".equals(row.optString("source")))continue;
                String key=row.optString("key"),label=row.optString("label");
                if(id(key)&&nonBlank(label)&&!choices.containsKey(key))choices.put(key,new Option(key,label+" · 原档已确认直属绑定",null,null));
            }
            return new ArrayList<>(choices.values());
        }
        List<Option> giftItemOptions(){
            LinkedHashMap<String,Option> rows=new LinkedHashMap<>();Set<String> collisions=new HashSet<>();
            for(Option item:held)rows.put(item.id,new Option(item.id,"世界物品 · "+item.label,null,item.raw));
            if(policy!=null)for(Asset a:assets.values())if("inventory".equals(a.kind)&&a.known){
                String key=a.id.substring("inventory:".length());
                if(rows.containsKey(key)){collisions.add(key);continue;}
                rows.put(key,new Option(key,"领域物资 · "+a.label+" · 可用 "+amount(a.owned),a.owned,null));
            }
            for(String key:collisions)rows.remove(key); // ambiguous source is not silently resolved
            return new ArrayList<>(rows.values());
        }
        String assetLabel(String id){Asset item=assets.get(id);return item==null?"未登记物资":item.label;}
    }
    static List<Option> options(JSONObject response,String key,int cap,String label){
        JSONArray arr=array(response,key,cap,false);List<Option> result=new ArrayList<>();Set<String> used=new HashSet<>();
        for(int i=0;i<arr.length();i++){
            JSONObject row=arr.optJSONObject(i);if(row==null)throw invalid("规则选项格式无效。");
            String id=required(row.opt("id"),150,"规则选项"),name=required(row.opt(label),240,"选项名称");
            if(!id(id)||!used.add(id))throw invalid("规则选项不明确。");
            Object current=row.opt("available");
            result.add(new Option(id,name,current,copy(row)));
        }
        return Collections.unmodifiableList(result);
    }
    static List<String> messages(JSONObject o,String key){
        JSONArray rows=array(o,key,256,false);ArrayList<String> result=new ArrayList<>();
        for(int i=0;i<rows.length();i++){
            JSONObject item=rows.optJSONObject(i);
            if(item==null)throw invalid("缺失项回执格式不正确。");
            String text=item.optString("message",item.optString("label",""));
            if(text.trim().isEmpty())text=labelField(item.optString("field"))+"仍需补充。";
            result.add(required(text,2000,"规则提示"));
        }return result;
    }
    // The client never constructs a machine rule, only checks that a returned
    // typed preview mirrors the explicitly submitted form. The authoritative
    // candidate digest is issued and consumed by the host, not recomputed here.
    static boolean same(Object left,Object right){
        if(left==null||left==JSONObject.NULL)return right==null||right==JSONObject.NULL;
        if(right==null||right==JSONObject.NULL)return false;
        if(left instanceof JSONObject&&right instanceof JSONObject){
            JSONObject x=(JSONObject)left,y=(JSONObject)right;
            if(x.length()!=y.length())return false;
            Iterator<String> keys=x.keys();while(keys.hasNext()){String k=keys.next();if(!y.has(k)||!same(x.opt(k),y.opt(k)))return false;}
            return true;
        }
        if(left instanceof JSONArray&&right instanceof JSONArray){
            JSONArray x=(JSONArray)left,y=(JSONArray)right;
            if(x.length()!=y.length())return false;
            for(int i=0;i<x.length();i++)if(!same(x.opt(i),y.opt(i)))return false;
            return true;
        }
        if(left instanceof Number&&right instanceof Number){
            try{return new BigDecimal(left.toString()).compareTo(new BigDecimal(right.toString()))==0;}
            catch(NumberFormatException bad){return false;}
        }
        return left.equals(right);
    }
    static void expectEffects(Map<String,Long> expected,JSONArray entered,int sign,Inspect inspect){
        if(entered==null)return;
        for(int i=0;i<entered.length();i++){
            JSONObject row=entered.optJSONObject(i);
            if(row==null)throw invalid("已填写物资格 式无效。");
            String key=row.optString("asset");Asset a=inspect.assets.get(key);
            if(a==null||!a.known)throw invalid("物资未明确确认。");
            long n=integer(row.opt("quantity"),1,LIMIT,"物资数量")*sign;
            if(expected.put(key,n)!=null||expected.put("reserves:"+key,-n)!=null)
                throw invalid("同一资产被重复扣发，不能确认。");
        }
    }
    static void validateEffects(JSONArray actual,JSONArray costs,JSONArray rewards,Inspect inspect){
        Map<String,Long> expected=new LinkedHashMap<>();expectEffects(expected,costs,-1,inspect);expectEffects(expected,rewards,1,inspect);
        if(actual==null||actual.length()!=expected.size())throw invalid("返回规则与已填写的费用、奖励不一致。");
        for(int j=0;j<actual.length();j++){
            JSONObject row=actual.optJSONObject(j);if(row==null)throw invalid("候选资产变化格式错误。");
            String key=row.optString("target")+":"+row.optString("key");
            Long value=expected.remove(key);
            if(value==null||integer(row.opt("amount"),-LIMIT,LIMIT,"候选变化")!=value||!row.has("cap")||!row.isNull("cap"))
                throw invalid("候选费用、奖励或储备变化不匹配。");
        }
    }
    static void validateCandidateForm(JSONObject candidate,JSONObject rule,JSONObject draft,Inspect inspect){
        JSONObject input=draft.optJSONObject("fields"),trigger=rule.optJSONObject("trigger");
        if(input==null||trigger==null)throw invalid("请选择明确的规则表单。");
        String kind=draft.optString("kind");
        if(bool(rule,"once")!=Arrays.asList("summon","disciple_accepted").contains(kind))throw invalid("候选规则次数与已选机制不符。");
        validateEffects(rule.optJSONArray("effects"),input.optJSONArray("costs"),input.optJSONArray("rewards"),inspect);
        if("draw".equals(kind)){
            JSONArray entered=input.optJSONArray("prizes"),returned=trigger.optJSONArray("prizes");
            if(entered==null||returned==null||entered.length()!=returned.length())throw invalid("奖池条目与输入不一致。");
            for(int i=0;i<entered.length();i++){
                JSONObject x=entered.optJSONObject(i),y=returned.optJSONObject(i);
                if(x==null||y==null||!same(x.opt("id"),y.opt("id"))||!same(x.opt("title"),y.opt("title"))||!same(x.opt("weight"),y.opt("weight")))
                    throw invalid("返回奖池的名称或整数权重与输入不一致。");
                validateEffects(y.optJSONArray("effects"),null,x.optJSONArray("rewards"),inspect);
            }
        }
        Iterator<String> fields=input.keys();
        while(fields.hasNext()){
            String f=fields.next();
            if(Arrays.asList("costs","rewards","prizes","conditions").contains(f))continue;
            if(!trigger.has(f)||!same(input.opt(f),trigger.opt(f)))throw invalid("返回的"+labelField(f)+"与已填写资料不一致。");
        }
        // Ensure the host did not add unexplained trigger conditions.
        Set<String> declared=new HashSet<>();declared.add("kind");
        fields=input.keys();while(fields.hasNext()){
            String k=fields.next();if(!Arrays.asList("costs","rewards","conditions").contains(k))declared.add(k);
        }
        Iterator<String> received=trigger.keys();while(received.hasNext())if(!declared.contains(received.next()))
            throw invalid("候选规则包含未明确设置的触发参数。");
        JSONArray conditions=rule.optJSONArray("conditions"),selected=input.optJSONArray("conditions");
        int count=selected==null?0:selected.length();
        if(conditions==null||conditions.length()!=count)throw invalid("候选额外条件与用户选择不一致。");
        for(int i=0;i<count;i++){
            JSONObject a=selected.optJSONObject(i),b=conditions.optJSONObject(i);
            if(a==null||b==null||!a.optString("asset").equals(b.optString("target")+":"+b.optString("key"))||
               !same(a.opt("op"),b.opt("op"))||!same(a.opt("value"),b.opt("value")))
                throw invalid("候选条件不是已明确的比较值。");
        }
        JSONArray desired=draft.optJSONArray("funding"),actual=candidate.optJSONArray("funding_transfers");
        int n=desired==null?0:desired.length();
        if(actual==null||actual.length()!=n)throw invalid("配置资金转移与用户明确选择不一致。");
        Set<String> seen=new HashSet<>();
        for(int i=0;i<n;i++){
            JSONObject x=desired.optJSONObject(i),y=actual.optJSONObject(i);
            if(x==null||y==null||!same(x.opt("asset"),y.opt("asset"))||!same(x.opt("quantity"),y.opt("quantity"))||
               !"owner".equals(x.optString("source"))||!"owner".equals(y.optString("source")))throw invalid("配置资金来源或数量不一致。");
            String asset=y.optString("asset");Asset a=inspect.assets.get(asset);
            long q=integer(y.opt("quantity"),1,LIMIT,"储备转入");
            if(a==null||a.owned==null||a.fundable==null||q>a.fundable||!seen.add(asset))throw invalid("储备并非可用的本人资产。");
            long r=a.reserveRegistered?a.reserve:0;
            if(integer(y.opt("owner_before"),0,LIMIT,"本人持有")!=a.owned||
               integer(y.opt("owner_after"),0,LIMIT,"转入后持有")!=a.owned-q||
               integer(y.opt("reserve_before"),0,LIMIT,"原储备")!=r||
               integer(y.opt("reserve_after"),0,LIMIT,"新储备")!=r+q)
                throw invalid("候选资金转移不满足真实余额和守恒。");
        }
    }

    static final class GiftPolicy {
        final int maxPending,maxQuantity;
        GiftPolicy(JSONObject p){
            if(p==null||p.length()!=2)throw invalid("赠礼许可字段不明确。");
            maxPending=(int)integer(p.opt("max_pending"),1,32,"同时待回应上限");
            maxQuantity=(int)integer(p.opt("max_quantity"),1,1000,"单次赠礼上限");
        }
        boolean equalsPolicy(GiftPolicy p){return p!=null&&maxPending==p.maxPending&&maxQuantity==p.maxQuantity;}
    }
    static final class Preview {
        final GiftPolicy giftPolicy;
        final DiscipleProtocol.Policy disciplePolicy;
        final String token,digest,ruleId,title,kind,operation,sourceId,sourceDigest,fromSchema,toSchema;
        final JSONObject candidate,rule;
        final boolean ready,canCommit;
        final long revision;
        final List<String> problems,notes;
        final String blocker;
        Preview(JSONObject response,Inspect inspect,JSONObject draft){
            if(response==null||!SCHEMA.equals(response.optString("schema"))||bool(response,"uses_model")||bool(response,"committed"))
                throw invalid("收到不符合本机预览的响应。");
            if(response.has("id")&&!inspect.world.equals(response.optString("id")))throw invalid("预览世界不一致。");
            ready=bool(response,"ready_for_confirmation");canCommit=bool(response,"can_commit");
            if(canCommit&&(!inspect.world.equals(response.optString("id"))||integer(response.opt("revision"),1,Integer.MAX_VALUE,"预览世界进度")!=inspect.revision))throw invalid("确认凭证不属于当前世界进度。");
            if(canCommit&&!ready)throw invalid("预览未通过完整校验，不能确认。");
            problems=new ArrayList<>();
            JSONArray lacks=array(response,"missing_fields",256,false);
            for(int i=0;i<lacks.length();i++){
                JSONObject item=lacks.optJSONObject(i);if(item==null)throw invalid("缺失项回执错误。");
                if(item.has("asset")&&item.has("required")&&item.has("available")&&item.has("shortfall")){
                    String name=inspect.assetLabel(item.optString("asset"));
                    long need=integer(item.opt("required"),0,LIMIT,"需储备"),have=integer(item.opt("available"),0,LIMIT,"当前储备"),lack=integer(item.opt("shortfall"),0,LIMIT,"实际缺口");
                    if(need-have!=lack||lack<=0)throw invalid("储备缺口不一致。");
                    String prize=item.optString("prize"),prizeTitle="";
                    JSONObject selectedFields=draft.optJSONObject("fields");
                    JSONArray selectedPrizes=selectedFields==null?null:selectedFields.optJSONArray("prizes");
                    if(!prize.isEmpty()&&selectedPrizes!=null)for(int j=0;j<selectedPrizes.length();j++){
                        JSONObject chosen=selectedPrizes.optJSONObject(j);
                        if(chosen!=null&&prize.equals(chosen.optString("id")))prizeTitle=chosen.optString("title");
                    }
                    problems.add((prize.isEmpty()?"":(prizeTitle.isEmpty()?"奖项储备 · ":prizeTitle+" · "))+name+"：需 "+need+"，现有 "+have+"，缺少 "+lack+"。");
                }else problems.add(item.optString("label",labelField(item.optString("field"))+"尚未明确"));
            }
            problems.addAll(messages(response,"errors"));
            notes=notices(response,"notes",128,2000);blocker=optional(response.opt("commit_blocker"),2000);
            revision=inspect.revision;
            token=optional(response.opt("token"),240);
            if(!ready){
                if(canCommit||response.optJSONObject("candidate")!=null||token!=null)throw invalid("未完整的规则候选不能携带提交凭证。");
                candidate=rule=null;giftPolicy=null;disciplePolicy=null;digest=ruleId=title=kind=operation=sourceId=sourceDigest=fromSchema=toSchema=null;return;
            }
            JSONObject c=response.optJSONObject("candidate");
            if(c==null||!SCHEMA.equals(c.optString("schema"))||!bool(c,"requires_author_confirmation")||
                integer(c.opt("base_revision"),1,Integer.MAX_VALUE,"候选世界进度")!=revision||!"a".equals(c.optString("owner"))||
                !hash(c.optString("base_tip"))||!hash(c.optString("state_digest"))||!hash(c.optString("draft_sha256"))||
                !"awaiting_author_confirmation".equals(response.optString("status"))||!problems.isEmpty())throw invalid("候选状态或来源校验不完整。");
            digest=c.optString("candidate_sha256");if(!hash(digest)||(!canCommit&&token!=null)||(canCommit&&!token(token)))
                throw invalid("缺少绑定本次预览的真实确认凭证。");
            operation=c.optString("operation");fromSchema=c.optString("base_schema");toSchema=c.optString("target_schema");
            if(!Arrays.asList("add","replace_unexecuted","enable_gifts","amend_gift_policy","enable_discipleship").contains(operation)||
               !operation.equals(draft.optString("operation","add"))||!fromSchema.equals(inspect.domainSchema)||
               !fromSchema.matches("TW-domain-[12345]")||!toSchema.matches("TW-domain-[2345]")||
               toSchema.charAt(toSchema.length()-1)<fromSchema.charAt(fromSchema.length()-1))
                throw invalid("候选机制或领域版本与实际输入不一致。");
            sourceId=optional(c.opt("source_id"),100);sourceDigest=optional(c.opt("source_digest"),64);
            String selected=optional(draft.opt("source_id"),100);
            if(!Objects.equals(sourceId,selected)||(sourceId!=null&&(!inspect.sources.containsKey(sourceId)||!hash(sourceDigest)))||
                (sourceId==null&&sourceDigest!=null))throw invalid("候选原始来源已变化。");
            if("discipleship_policy".equals(draft.optString("kind"))){
                DiscipleProtocol.verifyPolicyCandidate(draft,c,inspect);
                disciplePolicy=new DiscipleProtocol.Policy(c.optJSONObject("discipleship_policy"));
                giftPolicy=new GiftPolicy(c.optJSONObject("gift_policy"));
                kind="discipleship_policy";ruleId="discipleship_policy";title="开启真实自主收徒许可";
                rule=null;candidate=copy(c);return;
            }
            disciplePolicy=null;
            boolean isPolicy="gift_policy".equals(draft.optString("kind"));
            if(isPolicy){
                String expected=inspect.policy==null?"enable_gifts":"amend_gift_policy";
                if(!inspect.kinds.contains("gift_policy")||!expected.equals(operation)||!(DiscipleProtocol.enabled(fromSchema)?DiscipleProtocol.VERSION:"TW-domain-4").equals(toSchema)||
                    !c.has("rule")||!c.isNull("rule")||array(c,"funding_transfers",24,true).length()!=0||array(c,"reserves",256,true).length()!=0||
                    (draft.optJSONArray("funding")!=null&&draft.optJSONArray("funding").length()!=0))
                    throw invalid("赠礼许可不能发放奖励、创建人物或扣除资产。");
                GiftPolicy entered=new GiftPolicy(draft.optJSONObject("fields"));giftPolicy=new GiftPolicy(c.optJSONObject("gift_policy"));
                if(!entered.equalsPolicy(giftPolicy)||(inspect.pendingGiftCount!=null&&giftPolicy.maxPending<inspect.pendingGiftCount))
                    throw invalid("候选许可上限与实际填写或待回应邀约不一致。");
                kind="gift_policy";ruleId="gift_policy";title=inspect.policy==null?"开启独立赠礼许可":"调整独立赠礼上限";
                rule=null;candidate=copy(c);return;
            }
            giftPolicy=null;
            if(!Arrays.asList("add","replace_unexecuted").contains(operation))throw invalid("不能用普通规则修改赠礼许可。");
            JSONObject r=c.optJSONObject("rule");if(r==null||r.optJSONObject("trigger")==null)throw invalid("规则候选缺少机制。");
            kind=r.optJSONObject("trigger").optString("kind");title=r.optString("title");ruleId=r.optString("id");
            if(!id(ruleId)||!kind.equals(draft.optString("kind"))||!inspect.kinds.contains(kind)||
                !title.equals(draft.optString("title"))||(draft.has("id")&&!ruleId.equals(draft.optString("id"))))
                throw invalid("候选规则与用户所选名称或机制不一致。");
            array(r,"effects",256,true);array(r,"conditions",32,true);array(c,"funding_transfers",24,true);array(c,"reserves",256,true);
            validateCandidateForm(c,r,draft,inspect);
            candidate=copy(c);rule=copy(r);
        }
    }
    /** A real configuration receipt must identify the exact authorized rule,
     * candidate, source, revision and owner transfers. Registration is not execution. */
    static JSONObject confirmed(JSONObject response,Inspect inspect,Preview p,String request){
        if(p==null||!p.canCommit||!token(p.token)||!world(inspect.world)||!token(request)||
                response==null||!Boolean.TRUE.equals(response.opt("rule_config_committed"))||!inspect.world.equals(response.optString("id"))||
                integer(response.opt("revision"),1,Integer.MAX_VALUE,"回执进度")!=inspect.revision+1)
            throw invalid("规则确认回执不完整；请重新读取当前规则，勿自动重试。");
        JSONObject r=response.optJSONObject("rule_config_receipt");if(r==null)throw invalid("没有实际规则配置回执。");
        if(!request.equals(r.optString("request_id"))||!"a".equals(r.optString("actor"))||
           !p.operation.equals(r.optString("operation"))||!p.ruleId.equals(r.optString("rule_id"))||
           !p.digest.equals(r.optString("candidate_sha256"))||!p.fromSchema.equals(r.optString("from_schema"))||!p.toSchema.equals(r.optString("to_schema"))||
           !Objects.equals(p.sourceId,optional(r.opt("source_id"),100))||!Objects.equals(p.sourceDigest,optional(r.opt("source_digest"),64))||
           !hash(r.optString("command_sha256"))||!hash(r.optString("new_rule_sha256"))||
           integer(r.opt("revision"),1,Integer.MAX_VALUE,"配置记录进度")!=inspect.revision+1)
            throw invalid("规则确认回执与实际候选不一致。");
        Map<String,Long[]> wanted=new HashMap<>();JSONArray funds=p.candidate.optJSONArray("funding_transfers");
        for(int i=0;i<funds.length();i++){
            JSONObject f=funds.optJSONObject(i);if(f==null)throw invalid("资金候选格式不正确。");
            String asset=f.optString("asset");Asset a=inspect.assets.get(asset);if(a==null)throw invalid("资金候选物资不存在。");
            long qty=integer(f.opt("quantity"),1,LIMIT,"转入"),before=integer(f.opt("owner_before"),0,LIMIT,"转入前持有"),
                 after=integer(f.opt("owner_after"),0,LIMIT,"转入后持有"),r0=integer(f.opt("reserve_before"),0,LIMIT,"转入前储备"),r1=integer(f.opt("reserve_after"),0,LIMIT,"转入后储备");
            if(before-qty!=after||r0+qty!=r1)throw invalid("候选储备转移不守恒。");
            wanted.put(asset,new Long[]{before,after,-qty});wanted.put("reserves:"+asset,new Long[]{r0,r1,qty});
        }
        JSONArray changes=array(r,"changes",48,true);
        if(changes.length()!=wanted.size())throw invalid("配置回执的资产变化数量不一致。");
        for(int i=0;i<changes.length();i++){
            JSONObject c=changes.optJSONObject(i);if(c==null)throw invalid("资产变化回执错误。");
            String key=c.optString("target")+":"+c.optString("key");Long[] v=wanted.remove(key);
            if(v==null||integer(c.opt("before"),0,LIMIT,"变更前")!=v[0]||integer(c.opt("after"),0,LIMIT,"变更后")!=v[1]||
                integer(c.opt("delta"),-LIMIT,LIMIT,"资产变化")!=v[2])throw invalid("配置回执不匹配已确认有限转移。");
        }
        JSONObject domain=response.optJSONObject("domain");
        if(domain==null||!p.toSchema.equals(domain.optString("schema"))||!"a".equals(domain.optString("owner"))||integer(domain.opt("revision"),1,Integer.MAX_VALUE,"领域记录进度")!=inspect.revision+1)
            throw invalid("没有该世界新登记规则的实际状态。");
        if(p.giftPolicy!=null){
            GiftPolicy actualPolicy=new GiftPolicy(domain.optJSONObject("gift_policy"));
            boolean fresh="enable_gifts".equals(p.operation)||"enable_discipleship".equals(p.operation);
            if(!p.giftPolicy.equalsPolicy(actualPolicy)||changes.length()!=0||
               (fresh?!r.has("previous_rule_sha256")||!r.isNull("previous_rule_sha256"):!hash(r.optString("previous_rule_sha256"))))
                throw invalid("未能核对实际赠礼许可或无资产变更的回执。");
            JSONObject bal=domain.optJSONObject("balances"),inv=domain.optJSONObject("inventory");
            if(bal==null||inv==null||bal.length()+inv.length()!=inspect.assets.size())
                throw invalid("赠礼许可不应新增或移除任何物资。");
            for(Asset asset:inspect.assets.values()){
                JSONObject row=("inventory".equals(asset.kind)?inv:bal).optJSONObject(asset.id.substring(asset.kind.length()+1));
                if(row==null||!asset.label.equals(row.optString("label"))||!Objects.equals(asset.owned,nullableAmount(row.opt("amount"))))
                    throw invalid("赠礼许可不应扣除、锁定或发放资产。");
            }
            if(inspect.pendingGiftCount!=null&&domain.has("pending_gift_count")&&
                    integer(domain.opt("pending_gift_count"),0,p.giftPolicy.maxPending,"真实待回应总量")!=inspect.pendingGiftCount)
                throw invalid("调整赠礼许可不应改变实际邀约数量。");
            if(p.disciplePolicy!=null){
                if(!p.disciplePolicy.samePolicy(new DiscipleProtocol.Policy(domain.optJSONObject("discipleship_policy")))||
                   array(domain,"disciple_offers",128,true).length()!=0||array(domain,"disciple_receipts",128,true).length()!=0||
                   domain.optJSONObject("disciple_bindings")==null||domain.optJSONObject("disciple_bindings").length()!=0)
                    throw invalid("收徒许可登记不能凭空增加成员或已接受关系。");
            }else if(DiscipleProtocol.enabled(p.fromSchema)&&
                (inspect.discipleship==null||!inspect.discipleship.current.samePolicy(new DiscipleProtocol.Policy(domain.optJSONObject("discipleship_policy")))))
                throw invalid("调整赠礼不能覆盖实际收徒许可。");
            // No invitation runs automatically after policy changes.
            return r;
        }
        if(inspect.policy!=null&&!inspect.policy.equalsPolicy(new GiftPolicy(domain.optJSONObject("gift_policy"))))
            throw invalid("普通规则登记不能意外改变赠礼许可。");
        if(DiscipleProtocol.enabled(p.fromSchema)&&(inspect.discipleship==null||
            !inspect.discipleship.current.samePolicy(new DiscipleProtocol.Policy(domain.optJSONObject("discipleship_policy")))))
            throw invalid("普通规则登记不能意外改变真实收徒许可。");
        JSONArray actual=array(domain,"rules",2048,true);boolean found=false;
        for(int i=0;i<actual.length();i++){JSONObject x=actual.optJSONObject(i);if(x!=null&&p.ruleId.equals(x.optString("id"))&&p.kind.equals(x.optString("trigger"))){found=true;break;}}
        if(!found)throw invalid("尚未核验规则在新世界进度下已登记。");
        return r;
    }
}
