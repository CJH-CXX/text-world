package com.lumen.textworld;

import org.json.JSONObject;
import org.json.JSONArray;
import org.json.JSONTokener;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.*;
import static com.lumen.textworld.RuleConfigProtocol.*;

/** A rule proposal is never an operation. Bind the exact author's text,
 * source, verified local candidate and one opaque host token to the real
 * world revision; use the existing typed confirmation protocol only. */
final class AdvisorRuleProtocol {
    private AdvisorRuleProtocol(){}
    static final String SCHEMA="textworld.advisor-rule-proposal/1";
    static final int MAX_TEXT=12000,MAX_MODEL_TEXT=2000;
    // Python str.strip/split whitespace, not Java trim's narrower ASCII set.
    private static boolean whitespace(int c){return c>=9&&c<=13||c>=0x1c&&c<=0x20||c==0x85||c==0xa0||c==0x1680||
        c>=0x2000&&c<=0x200a||c==0x2028||c==0x2029||c==0x202f||c==0x205f||c==0x3000;}
    static String normalized(String raw){
        if(raw==null)throw invalid("请填写规则原话。");
        int start=0,end=raw.length();
        while(start<end&&whitespace(raw.codePointAt(start)))start+=Character.charCount(raw.codePointAt(start));
        while(end>start&&whitespace(raw.codePointBefore(end)))end-=Character.charCount(raw.codePointBefore(end));
        String input=raw.substring(start,end);
        if(input.isEmpty()||input.codePointCount(0,input.length())>MAX_TEXT)throw invalid("请输入1–12000字规则原话。");
        for(int i=0;i<input.length();){int c=input.codePointAt(i);if(c<32&&c!=9&&c!=10&&c!=13||c>=0xd800&&c<=0xdfff)throw invalid("原话含无效字符。");i+=Character.charCount(c);}
        return input;
    }
    static String inputHash(String canonical){
        try{StringBuilder h=new StringBuilder();for(byte b:MessageDigest.getInstance("SHA-256").digest(canonical.getBytes(StandardCharsets.UTF_8)))h.append(String.format(Locale.ROOT,"%02x",b&255));return h.toString();}
        catch(Exception e){throw invalid("无法核对原话摘要。");}
    }
    private static String collapse(String input){
        StringBuilder b=new StringBuilder();boolean gap=false;
        for(int i=0;i<input.length();){int c=input.codePointAt(i);i+=Character.charCount(c);
            if(whitespace(c)){gap=true;continue;}if(gap&&b.length()>0)b.append(' ');gap=false;b.appendCodePoint(c);
        }return b.toString();
    }
    private static String note(String input,String sha){
        String clean=collapse(input);int count=clean.codePointCount(0,clean.length());
        return "作者本次提出（原文SHA256="+sha+"）："+(count>135?clean.substring(0,clean.offsetByCodePoints(0,135))+"…":clean);
    }
    private static JSONObject obj(Object...pairs){JSONObject x=new JSONObject();for(int i=0;i<pairs.length;i+=2)set(x,(String)pairs[i],pairs[i+1]);return x;}
    private static boolean absent(Object raw){return raw==null||raw==JSONObject.NULL;}
    static JSONObject request(String id,long rev,String raw,boolean allowModel){
        if(!world(id)||rev<1||rev>Integer.MAX_VALUE)throw invalid("请先读取真实世界。");
        String input=normalized(raw);if(allowModel&&input.codePointCount(0,input.length())>MAX_MODEL_TEXT)
            throw invalid("复杂原话分段最多2000字，请改用本机逐项文字或JSON。");
        return obj("op","advisor_rule_preview","id",id,"revision",rev,"text",raw,"allow_model",allowModel);
    }
    private static String exact(Object raw,int max,String field){
        if(!(raw instanceof String)||((String)raw).isEmpty()||((String)raw).codePointCount(0,((String)raw).length())>max)
            throw invalid(field+"未完整核对。");return (String)raw;
    }
    private static JSONObject row(Object raw){if(!(raw instanceof JSONObject))throw invalid("规则依据结构不完整。");return (JSONObject)raw;}
    private static JSONArray list(Object raw){if(!(raw instanceof JSONArray))throw invalid("规则依据列表不完整。");return (JSONArray)raw;}
    private static String sourceId(JSONObject d){return d==null?null:optional(d.opt("source_id"),120);}
    private static JSONObject sourceRow(JSONObject inspect,String id){
        if(id==null)return null;JSONArray sources=array(inspect,"sources",4096,true);
        for(int i=0;i<sources.length();i++){JSONObject s=sources.optJSONObject(i);if(s!=null&&id.equals(s.optString("id")))return s;}
        return null;
    }
    static final class Evidence {
        final String field,quote,source;
        Evidence(String field,String quote,String source){this.field=field;this.quote=quote;this.source=source;}
        String label(){return "author_json".equals(source)?"作者提供的完整 JSON":labelField(field)+("verified_original_rule".equals(source)?"（已核对原文）":"（本次原话）");}
    }
    private static Object at(JSONObject draft,String field){
        if(field.startsWith("fields.")){
            JSONObject f=draft.optJSONObject("fields");return f==null?null:f.opt(field.substring(7));
        }
        return draft.opt(field);
    }
    private static boolean numberIn(String quote,long n){return java.util.regex.Pattern.compile("(?<![0-9])"+n+"(?![0-9])").matcher(quote).find();}
    private static void verifyQuotedValue(String field,Object value,String quote,Inspect inspect){
        if(value instanceof JSONObject){
            JSONObject x=(JSONObject)value;
            if(x.has("asset")&&x.has("quantity")){
                String k=x.optString("asset");Asset asset=inspect.assets.get(k);
                if(asset==null||(!quote.contains(asset.label)&&!quote.contains(k))||!numberIn(quote,integer(x.opt("quantity"),1,LIMIT,"明确数量")))
                    throw invalid("费用、奖励或储备不对应明确原话。");
                if(x.has("source")&&(!"owner".equals(x.optString("source"))||(!quote.contains("本人")&&!quote.contains("从我"))))throw invalid("资金来源不对应原话。");
            }else if("fields.prizes".equals(field)){
                String title=exact(x.opt("title"),120,"奖项名称");
                if(!quote.contains(title)||!numberIn(quote,integer(x.opt("weight"),1,10000000000L,"明确奖项权重")))throw invalid("奖项名称或权重不对应原话。");
                JSONArray rewards=list(x.opt("rewards"));for(int i=0;i<rewards.length();i++)verifyQuotedValue("fields.rewards",row(rewards.opt(i)),quote,inspect);
            }else throw invalid("本次原话不能核对该结构，请使用完整 JSON。");
        }else if(value instanceof Number){
            if(!numberIn(quote,integer(value,0,LIMIT,"原话数字")))throw invalid("候选数值不对应本次原话。");
        }else if(value instanceof JSONArray){
            if(((JSONArray)value).length()!=0||!"funding".equals(field)||!(quote.contains("不增加储备")||quote.contains("不额外转入储备")||quote.contains("无需额外转入储备")))
                throw invalid("未明确的列表值不能从原话自动填入。");
        }else if(value instanceof String){
            String v=(String)value;
            if("kind".equals(field)){
                Map<String,String[]> names=new HashMap<>();
                names.put("exchange",new String[]{"兑换","商城","exchange"});names.put("draw",new String[]{"抽奖","抽取","draw"});
                names.put("gift_policy",new String[]{"赠礼许可","赠礼上限","gift_policy"});names.put("direct_gift",new String[]{"赠礼返还","direct_gift"});
                names.put("training",new String[]{"修习","training"});names.put("cultivation_feedback",new String[]{"培养反馈","修为返还","cultivation_feedback"});
                names.put("summon",new String[]{"召唤","独立人物一次性到达","summon"});
                names.put("discipleship_policy",new String[]{"discipleship_policy"});names.put("disciple_accepted",new String[]{"disciple_accepted"});
                if(!names.containsKey(v)||Arrays.stream(names.get(v)).noneMatch(quote::contains))throw invalid("规则机制不对应原话。");
            }else if("source_id".equals(field)){
                Source s=inspect.sources.get(v);if(s==null||(!quote.contains(v)&&!quote.contains(s.description)))throw invalid("没有唯一匹配的原始规则出处。");
            }else if("id".equals(field)){
                if(!quote.contains(v)&&inspect.registered.stream().noneMatch(o->o.id.equals(v)&&quote.contains(o.label)))throw invalid("未执行规则名称不对应原话。");
            }else if("operation".equals(field)){
                if(!"replace_unexecuted".equals(v)||!quote.contains("替换未执行规则"))throw invalid("未明确替换操作。");
            }else if(!quote.contains(v))throw invalid("候选名称或单位不对应作者原话。");
        }else throw invalid("模型不能补填未明确的规则值。");
    }
    private static void originalFact(JSONObject e,JSONObject draft,Inspect inspect){
        String sid=exact(e.opt("source_id"),120,"原文来源"),field=e.optString("field"),quote=e.optString("quote");
        if(!Objects.equals(sid,sourceId(draft)))throw invalid("沿用的来源与作者所选不一致。");
        Source s=inspect.sources.get(sid);JSONObject v=row(e.opt("value"));
        if(s==null||s.facts.stream().noneMatch(h->("fields."+h.field).equals(field)&&h.sourceSpan.equals(quote)&&
            h.asset.equals(v.optString("asset"))&&h.quantity==integer(v.opt("quantity"),1,LIMIT,"原文数量")))
            throw invalid("未核对到沿用原文的真实费用或奖励。");
    }
    private static JSONObject parseJson(String input){
        String s=input;if(s.startsWith("规则草案JSON：")||s.startsWith("规则草案JSON:"))s=normalized(s.substring(9));
        else if(s.startsWith("```")){
            java.util.regex.Matcher m=java.util.regex.Pattern.compile("^```(?:json)?\\s*(.*?)\\s*```$",java.util.regex.Pattern.CASE_INSENSITIVE|java.util.regex.Pattern.DOTALL).matcher(s);
            if(!m.matches())throw invalid("请保留完整原始 JSON。");s=m.group(1);
        }
        try{JSONTokener tok=new JSONTokener(s);Object value=tok.nextValue();if(!(value instanceof JSONObject)||tok.nextClean()!=0)throw invalid("JSON草案不是单个完整对象。");return (JSONObject)value;}
        catch(Exception e){throw invalid("作者 JSON 无法逐项核对。");}
    }
    private static List<Evidence> evidence(JSONObject response,JSONObject draft,String method,String input,String sha,Inspect inspect){
        JSONArray rows=array(response,"evidence",256,true);List<Evidence> result=new ArrayList<>();
        if("unparsed".equals(method)){
            if(rows.length()!=0||draft!=null)throw invalid("未解析原话不能含有规则参数。");return result;
        }
        if(draft==null)throw invalid("已解析规则缺少实际草案。");
        if("author_json".equals(method)){
            if(rows.length()!=1||!same(parseJson(input),draft))throw invalid("返回草案不同于作者原始 JSON。");
            JSONObject e=row(rows.opt(0));if(!"author_json".equals(e.optString("source"))||!"draft".equals(e.optString("field"))||!input.equals(e.optString("quote")))
                throw invalid("JSON来源不同于完整作者原话。");
            result.add(new Evidence("draft",input,"author_json"));return result;
        }
        if(!note(input,sha).equals(draft.optString("author_note")))throw invalid("作者原话出处摘要已变化。");
        Map<String,List<Object>> covered=new HashMap<>();
        for(int i=0;i<rows.length();i++){
            JSONObject e=row(rows.opt(i));String field=exact(e.opt("field"),100,"已解析字段"),quote=exact(e.opt("quote"),12000,"原话片段"),source=e.optString("source");
            if(absent(at(draft,field))||!e.has("value"))throw invalid("已解析值没有对应草案字段。");
            Object value=e.opt("value");
            if("author_input".equals(source)){if(!input.contains(quote))throw invalid("分段回执改动了原话。");verifyQuotedValue(field,value,quote,inspect);}
            else if("verified_original_rule".equals(source))originalFact(e,draft,inspect);
            else throw invalid("规则字段没有明确来源。");
            covered.computeIfAbsent(field,k->new ArrayList<>()).add(value);result.add(new Evidence(field,quote,source));
        }
        Iterator<String> keys=draft.keys();Set<String> assigned=new HashSet<>();
        while(keys.hasNext()){
            String k=keys.next();if("author_note".equals(k))continue;
            if("fields".equals(k)){
                JSONObject fields=row(draft.opt(k));Iterator<String> it=fields.keys();while(it.hasNext())assigned.add("fields."+it.next());
            }else assigned.add(k);
        }
        if(!assigned.equals(covered.keySet()))throw invalid("草案含未明确说明或缺失来源的字段。");
        for(String field:assigned){
            Object target=at(draft,field);List<Object> actual=covered.get(field);
            if(actual.size()==1&&same(target,actual.get(0)))continue;
            if(!(target instanceof JSONArray)||((JSONArray)target).length()!=actual.size())throw invalid("草案字段值与原话片段不符。");
            for(int i=0;i<actual.size();i++)if(!same(((JSONArray)target).opt(i),actual.get(i)))throw invalid("数组字段值与原话片段不符。");
        }
        return Collections.unmodifiableList(result);
    }
    /** For literal author JSON DSL only: verify exact full rule, then convert
     * existing paired ledger entries to a DISPLAY-ONLY typed form for the old
     * validator. This object is never submitted as a replacement draft. */
    private static void effects(JSONArray rows,JSONObject fields,boolean prize){
        JSONArray costs=new JSONArray(),rewards=new JSONArray();
        for(int i=0;i<rows.length();i++){
            JSONObject e=row(rows.opt(i));String target=e.optString("target");
            if("reserves".equals(target))continue;
            if(!"inventory".equals(target)&&!"balances".equals(target))throw invalid("该完整JSON机制需用独立结构化表单核对。");
            long n=integer(e.opt("amount"),-LIMIT,LIMIT,"明确资产变化");
            if(n==0||!e.has("cap")||!e.isNull("cap")||(prize&&n<0))throw invalid("该完整JSON效果需用独立表单核对。");
            JSONObject item=obj("asset",target+":"+e.optString("key"),"quantity",Math.abs(n));
            (n<0?costs:rewards).put(item);
        }
        if(costs.length()>0)set(fields,"costs",costs);if(rewards.length()>0)set(fields,"rewards",rewards);
    }
    private static JSONObject form(JSONObject draft,JSONObject candidate,Inspect inspect){
        JSONObject display=copy(draft);
        if("discipleship_policy".equals(draft.optString("kind"))&&!draft.has("operation")){
            if(!"enable_discipleship".equals(candidate.optString("operation")))throw invalid("收徒许可操作不符合实际版本。");
            set(display,"operation","enable_discipleship");return display;
        }
        if("gift_policy".equals(draft.optString("kind"))&&!draft.has("operation")){
            // The host derives enable/amend from this actual existing schema.
            String expected=inspect.policy==null?"enable_gifts":"amend_gift_policy";
            if(!expected.equals(candidate.optString("operation")))throw invalid("实际赠礼版本与许可操作不一致。");
            set(display,"operation",expected);return display;
        }
        if(!draft.has("definition"))return display;
        JSONObject d=row(draft.opt("definition")),r=row(candidate.opt("rule"));
        JSONObject left=copy(d),right=copy(r);left.remove("source");right.remove("source");
        if(!same(left,right))throw invalid("候选完整定义不同于作者原始 JSON。");
        JSONObject t=row(d.opt("trigger")),fields=copy(t);String kind=t.optString("kind");fields.remove("kind");
        JSONArray prizes=t.optJSONArray("prizes");
        if(prizes!=null){
            JSONArray parsed=new JSONArray();for(int i=0;i<prizes.length();i++){
                JSONObject p=row(prizes.opt(i)),x=copy(p);x.remove("effects");effects(list(p.opt("effects")),x,true);parsed.put(x);
            }set(fields,"prizes",parsed);
        }
        effects(list(d.opt("effects")),fields,false);
        JSONArray conditions=list(d.opt("conditions")),attrs=new JSONArray();
        for(int i=0;i<conditions.length();i++){
            JSONObject c=row(conditions.opt(i));attrs.put(obj("asset",c.optString("target")+":"+c.optString("key"),"op",c.opt("op"),"value",c.opt("value")));
        }
        if(attrs.length()>0)set(fields,"conditions",attrs);
        display.remove("definition");set(display,"kind",kind);set(display,"title",d.optString("title"));set(display,"id",d.optString("id"));set(display,"fields",fields);
        return display;
    }
    static final class Proposal {
        final String world,raw,canonical,sha,method,status,sourceDescription,blocker;
        final long revision;
        final boolean ready,serverCanCommit,attempted,usedModel,modelEligible;
        final Inspect inspect;final Preview preview;
        final JSONObject originalDraft;
        final List<Evidence> evidence;final List<String> problems,notes;
        private boolean handedOff;
        Proposal(JSONObject response,JSONObject actualInspect,String id,long rev,String exactRaw,boolean allowModel){
            world=id;revision=rev;raw=exactRaw;canonical=normalized(raw);sha=inputHash(canonical);
            inspect=new Inspect(actualInspect,id,rev);
            if(response==null||!SCHEMA.equals(response.optString("schema"))||!id.equals(response.optString("id"))||
               integer(response.opt("revision"),1,Integer.MAX_VALUE,"预览世界进度")!=rev||!canonical.equals(response.opt("input_text"))||
               !sha.equals(response.opt("input_sha256"))||bool(response,"committed")||bool(response,"action_executed"))
                throw invalid("规则提案与原话、世界或进度不一致；没有提交任何规则。");
            ready=bool(response,"ready_for_confirmation");serverCanCommit=bool(response,"can_commit");attempted=bool(response,"model_attempted");usedModel=bool(response,"uses_model");
            method=response.optString("input_method");status=response.optString("status");
            if(!Arrays.asList("unparsed","local_text","author_json","model_segmented_exact_text").contains(method)||
               (serverCanCommit&&!ready)||(!allowModel&&(attempted||usedModel))||usedModel&&!attempted||(attempted&&!usedModel&&!"unparsed".equals(method))||
               ("model_segmented_exact_text".equals(method)&&!usedModel)||
               (usedModel&&!"model_segmented_exact_text".equals(method)&&!"unparsed".equals(method)))
                throw invalid("模型分段授权或候选状态不一致。");
            JSONObject draft=response.optJSONObject("draft");
            originalDraft=draft==null?null:copy(draft);
            evidence=evidence(response,draft,method,canonical,sha,inspect);
            String sid=sourceId(draft);JSONObject verified=sourceRow(actualInspect,sid),given=response.optJSONObject("source");
            if(given!=null&&(verified==null||!same(verified,given)))throw invalid("实际原始规则出处已变化。");
            if(ready&&sid!=null&&given==null)throw invalid("候选缺少已核对原文出处。");
            sourceDescription=given==null?null:given.optString("description");
            List<String> errors=messages(response,"errors");List<String> details=new ArrayList<>();
            JSONArray missing=array(response,"missing_fields",256,true);
            for(int i=0;i<missing.length();i++){
                JSONObject m=row(missing.opt(i));
                if(m.has("asset")&&m.has("required")&&m.has("available")&&m.has("shortfall")){
                    String name=inspect.assetLabel(m.optString("asset"));
                    long need=integer(m.opt("required"),0,LIMIT,"实际所需"),have=integer(m.opt("available"),0,LIMIT,"实际储备"),lack=integer(m.opt("shortfall"),1,LIMIT,"实际缺口");
                    if(need-have!=lack)throw invalid("实际储备缺口不一致。");
                    details.add(name+"：需要 "+need+"，已有储备 "+have+"，缺少 "+lack+"。");
                }else details.add(required(m.optString("label",labelField(m.optString("field"))+"尚未明确"),2000,"真实缺失字段"));
            }
            details.addAll(errors);problems=Collections.unmodifiableList(details);notes=notices(response,"notes",128,2000);
            JSONObject inner=response.optJSONObject("rule_preview"),candidate=response.optJSONObject("candidate");
            String token=optional(response.opt("token"),240);
            boolean eligible=false;
            JSONArray es=array(response,"errors",256,true);
            if(!ready&&!attempted&&"unparsed".equals(method)&&canonical.codePointCount(0,canonical.length())<=MAX_MODEL_TEXT)
                for(int i=0;i<es.length();i++)if("unsupported_clause".equals(row(es.opt(i)).optString("code")))eligible=true;
            modelEligible=eligible;
            if(!ready){
                if(candidate!=null||token!=null||serverCanCommit)throw invalid("未通过核对的原话不能持有提交凭证。");
                preview=null;blocker=null;return;
            }
            if(inner==null||candidate==null||draft==null||!"awaiting_author_confirmation".equals(status)||
               bool(inner,"uses_model")||bool(inner,"committed")||bool(inner,"ready_for_confirmation")!=ready||
               bool(inner,"can_commit")!=serverCanCommit||!status.equals(inner.optString("status"))||
               !same(candidate,inner.opt("candidate"))||!same(response.opt("errors"),inner.opt("errors"))||!same(response.opt("missing_fields"),inner.opt("missing_fields"))||
               !same(response.opt("notes"),inner.opt("notes"))||!same(response.opt("source"),inner.opt("source"))||!problems.isEmpty()||
               (serverCanCommit?!token(token):token!=null)||inner.has("token"))
                throw invalid("实际候选与原话核对回执不一致。");
            JSONObject rule=candidate.optJSONObject("rule");
            if(rule!=null){
                String author=optional(draft.opt("author_note"),240);JSONObject def=draft.optJSONObject("definition");
                String expected=(sid==null?"":"原始来源 "+sid+"；")+(author!=null?author:def!=null?def.optString("source"):"作者待确认的新配置");
                if(!expected.equals(rule.optString("source")))throw invalid("实际规则出处与作者原话不一致。");
            }
            JSONObject envelope=copy(inner);set(envelope,"id",id);set(envelope,"revision",rev);if(token!=null)set(envelope,"token",token);
            Preview checked=null;String warning=null;
            try{checked=new Preview(envelope,inspect,form(draft,candidate,inspect));}
            catch(RuntimeException unsupported){
                // An exact DSL shape outside the existing human review surface
                // is readable but not confirmable. Never bypass the old gate.
                if(draft.has("definition"))warning="已核对完整JSON原文，但当前确认界面无法逐项显示该结构。请保留原话，使用已有规则表单；本页面不提交。";
                else throw unsupported;
            }
            preview=checked;blocker=warning!=null?warning:optional(response.opt("commit_blocker"),2000);
        }
        String methodLabel(){return "author_json".equals(method)?"作者原始 JSON（本机核对）":"model_segmented_exact_text".equals(method)?"授权模型逐字分段，本机核对实际规则":"local_text".equals(method)?"本机逐项核对":"仍需完善原话";}
        boolean canReview(){return ready&&serverCanCommit&&preview!=null&&preview.canCommit&&!handedOff;}
        boolean current(String id,long rev,String text){return world.equals(id)&&revision==rev&&raw.equals(text);}
        Preview handoff(String id,long rev,String text){
            if(!canReview()||!current(id,rev,text))throw invalid("原话或世界已变化，请重新核对。");
            handedOff=true;return preview;
        }
    }
}
