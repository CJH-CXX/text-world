package com.lumen.textworld;

import org.json.JSONArray;
import org.json.JSONObject;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashSet;
import java.util.Iterator;
import java.util.List;
import java.util.Set;
import java.util.regex.Pattern;

/**
 * Strict TW-card-1 data contract. This class parses data only; no HTML, scripts,
 * code, action handlers, dynamic styling, external links or model parameters.
 */
public final class WorldDetailCard {
    public static final String SCHEMA="TW-card-1";
    public static final int MAX_ROWS=22,MAX_CARDS=96;
    private static final Set<String> TOP=keys("schema","ref","kind","title","status","status_label",
            "rarity_tier","grade_label","grade_source","rows","model_text","model_basis","model_text_status");
    private static final Set<String> ROW=keys("key","label","type","value");
    private static final Set<String> NUMERIC=keys("current","target","wage","remaining","amount","unit_price","cash",
            "interaction_count","understanding","confidence","member_count","travel","attempts","repayment","principal","outstanding","receipt");
    private static final Set<String> BOOLEAN=keys("available","claimed","last_success");
    private static final Pattern MODEL_QUANT=Pattern.compile("[\\p{Nd}]|[零〇一二两三四五六七八九十百千万亿]+(?:级|层|阶|点|枚|件|个|金|元|贡献|倍|年|月|天|次|名|%)|[%％]");
    private static final Pattern MODEL_CLAIM=Pattern.compile("恶人|好人|坏人|奸诈|邪恶|恶毒|善良之人|忠诚无比|人格高下|天生恶|已(?:获得|装备|兑换|领取|习得|突破|升级|成功|入队|加入|掌握)|自动(?:获得|完成|兑换)|凭空|强制(?:加入|服从)|无敌|战力|善恶评级|保证(?:成功|得到)|未经授权");
    private static final Pattern MODEL_LINK=Pattern.compile("https?://|javascript:|data:|\\[[^\\]]*\\]\\(",Pattern.CASE_INSENSITIVE);

    public enum Kind {
        CHARACTER("character","人物"),SKILL("skill","技能"),ITEM("item","物品"),
        EQUIPMENT("equipment","装备"),ORGANIZATION("organization","组织"),
        FACILITY("facility","设施"),TASK("task","任务"),TRADE("trade","交易"),
        REWARD("reward","奖励");
        public final String wire,label;
        Kind(String w,String l){wire=w;label=l;}
        static Kind parse(String value){
            for(Kind k:values())if(k.wire.equals(value))return k;
            throw bad("未知卡片类型");
        }
    }

    public enum Tier {
        UNKNOWN(null,"稀有度未评定"),COMMON("common","普通"),UNCOMMON("uncommon","优良"),
        RARE("rare","稀有"),EPIC("epic","史诗"),LEGENDARY("legendary","传说");
        public final String wire,label;
        Tier(String w,String l){wire=w;label=l;}
        static Tier parse(String value){
            for(Tier t:values())if(value==null?t.wire==null:value.equals(t.wire))return t;
            throw bad("稀有度枚举无效");
        }
    }

    // The closed values follow the host's player-scoped CardDTO contract;
    // status labels are never interpreted as code or a permission to act.
    public enum Status {
        SELF("self","本人"),OBSERVED("observed","当前可见"),
        KNOWN_CONTACT("known_contact","曾有来往（非实时）"),KNOWN("known","已掌握的知识"),
        KNOWN_RECIPE("known_recipe","已知配方（不表示已完成）"),
        AVAILABLE_EXPERIMENT("available_experiment","已知实验（结果未保证）"),
        SETTING_ONLY("setting_only","设定/提案，尚未实现"),HELD("held","账本持有"),
        VISIBLE("visible","可见物品"),MEMBER("member","本人所属"),
        HERE("here","当前位置"),REACHABLE("reachable","可前往，非当前观测"),
        JOB_AVAILABLE("job_available","已登记岗位"),JOB_UNAVAILABLE("job_unavailable","岗位暂无余量"),
        TASK_OPEN("task_open","尚未完成"),TASK_LOCKED("task_locked","待解锁"),
        TASK_READY("task_ready","可领取"),TASK_CLAIMED("task_claimed","已领取"),
        TASK_BLOCKED("task_blocked","暂不能领取"),OFFER("offer","有效报价"),
        LOAN_OFFER("loan_offer","可见借贷提议"),DEBT("debt","已结算债务"),
        COMMITTED("committed","已结算回执");
        public final String wire,label;
        Status(String wire,String label){this.wire=wire;this.label=label;}
        static Status parse(String value){
            for(Status s:values())if(s.wire.equals(value))return s;
            throw bad("卡片状态枚举无效");
        }
    }

    public enum ValueType {
        TEXT("text"),INT("int"),BOOL("bool");
        public final String wire;
        ValueType(String w){wire=w;}
        static ValueType parse(String value){
            for(ValueType t:values())if(t.wire.equals(value))return t;
            throw bad("属性类型无效");
        }
    }

    public static final class Row {
        public final String key,label;
        public final ValueType type;
        public final Object value;

        private Row(String key,String label,ValueType type,Object value){
            this.key=key;this.label=label;this.type=type;this.value=value;
        }

        public String display(){
            if(type==ValueType.BOOL)return Boolean.TRUE.equals(value)?"是":"否";
            return String.valueOf(value);
        }

        public Long integer(){return type==ValueType.INT?(Long)value:null;}
    }

    public static final class GradeSource {
        public final String kind,ref;
        private GradeSource(String kind,String ref){this.kind=kind;this.ref=ref;}
        public String label(){return "world_rule".equals(kind)?"世界规则":"公开记录";}
    }

    public final String ref,title,statusLabel,gradeLabel;
    public final Kind kind;
    public final Tier tier;
    public final Status status;
    public final GradeSource gradeSource;
    public final List<Row> rows;
    public final String modelStyle,modelExplanation;
    public final List<String> modelBasis;
    public final boolean hasModelText;

    private WorldDetailCard(String ref,Kind kind,String title,Status state,String label,Tier tier,
                            String grade,GradeSource source,List<Row> rows,String style,String explanation,
                            List<String> basis,boolean hasModel){
        this.ref=ref;this.kind=kind;this.title=title;status=state;statusLabel=label;this.tier=tier;
        gradeLabel=grade;gradeSource=source;this.rows=Collections.unmodifiableList(new ArrayList<>(rows));
        modelStyle=style;modelExplanation=explanation;
        modelBasis=Collections.unmodifiableList(new ArrayList<>(basis));hasModelText=hasModel;
    }

    public Row row(String key){
        for(Row row:rows)if(row.key.equals(key))return row;
        return null;
    }

    /** Optional number only when the kernel actually supplied a typed integer. */
    public Long number(String key){Row row=row(key);return row==null?null:row.integer();}

    private static IllegalArgumentException bad(String msg){
        return new IllegalArgumentException("世界卡片无效："+msg);
    }

    private static Set<String> keys(String... names){return new HashSet<>(Arrays.asList(names));}

    private static Set<String> fields(JSONObject o){
        Set<String> set=new HashSet<>();
        for(Iterator<String> it=o.keys();it.hasNext();)set.add(it.next());
        return set;
    }

    private static void exact(JSONObject obj,Set<String> expected,String what){
        if(obj==null||!fields(obj).equals(expected))throw bad(what+"字段不符合固定模板");
    }

    /** No markup interpretation. Reject control/override characters useful for spoofing UI. */
    private static String string(Object value,int max,boolean multiline,boolean empty,String what){
        if(!(value instanceof String))throw bad(what+"须为文本");
        String s=(String)value;
        if((!empty&&s.trim().isEmpty())||s.codePointCount(0,s.length())>max)throw bad(what+"长度无效");
        for(int i=0;i<s.length();){
            int cp=s.codePointAt(i);
            if((Character.isISOControl(cp)&&!(multiline&&(cp=='\n'||cp=='\r'||cp=='\t')))
                    ||(cp>=0x202a&&cp<=0x202e)||(cp>=0x2066&&cp<=0x2069)
                    ||(cp>=0xd800&&cp<=0xdfff))throw bad(what+"含有非法控制字符");
            i+=Character.charCount(cp);
        }
        return s;
    }

    private static String required(JSONObject o,String key,int max,boolean multi){
        return string(o.opt(key),max,multi,false,key);
    }

    private static String nullable(JSONObject o,String key,int max){
        return o.isNull(key)?null:required(o,key,max,false);
    }

    private static long longNumber(Object value){
        // No string parsing, float rounding, type coercion or arithmetic on prose.
        if(!(value instanceof Integer)&&!(value instanceof Long))throw bad("整数属性类型无效");
        long n=((Number)value).longValue();
        if(n<-1000000000000000L||n>1000000000000000L)throw bad("整数超出安全显示范围");
        return n;
    }

    private static String modelText(Object value,int max){
        String text=string(value,max,false,false,"模型解说");
        if(!text.equals(text.trim())||text.indexOf('<')>=0||text.indexOf('>')>=0||text.indexOf('`')>=0
                ||MODEL_LINK.matcher(text).find()||MODEL_QUANT.matcher(text).find()||MODEL_CLAIM.matcher(text).find())
            throw bad("模型解说不能包含执行指令、链接、数字、能力或结算声明");
        return text;
    }

    public static WorldDetailCard fromJson(JSONObject obj){
        exact(obj,TOP,"卡片");
        if(!SCHEMA.equals(required(obj,"schema",20,false)))throw bad("模板版本不支持");
        String ref=required(obj,"ref",64,false);
        Kind kind=Kind.parse(required(obj,"kind",30,false));
        if(!ref.matches(kind.wire+":[0-9a-f]{24}"))throw bad("卡片引用与类型不一致");
        String title=required(obj,"title",48,false);
        Status state=Status.parse(required(obj,"status",32,false));
        String statusLabel=required(obj,"status_label",80,false);
        if(!statusLabel.equals(state.label))throw bad("卡片状态文字与固定状态不一致");
        Tier tier=Tier.parse(nullable(obj,"rarity_tier",16));
        String grade=nullable(obj,"grade_label",24);
        GradeSource source=null;
        if(!obj.isNull("grade_source")){
            JSONObject gradeObject=obj.optJSONObject("grade_source");
            exact(gradeObject,keys("kind","ref"),"等级来源");
            String sourceKind=required(gradeObject,"kind",32,false);
            if(!"world_rule".equals(sourceKind)&&!"public_record".equals(sourceKind))throw bad("等级来源无效");
            source=new GradeSource(sourceKind,required(gradeObject,"ref",100,false));
        }
        // A colored/worded rank must be backed by an explicitly recognized grade source.
        if(tier!=Tier.UNKNOWN&&grade==null)throw bad("稀有度缺少明确等级文字");
        if((grade==null)!=(source==null))throw bad("等级缺少规则或公开记录依据");
        if(state==Status.SETTING_ONLY&&(tier!=Tier.UNKNOWN||grade!=null||source!=null))
            throw bad("不可执行设定不能获得未经确认的实际等级");

        JSONArray array=obj.optJSONArray("rows");
        if(array==null||array.length()>MAX_ROWS)throw bad("属性列表过大或无效");
        Set<String> rowKeys=new HashSet<>();List<Row> rows=new ArrayList<>();
        for(int i=0;i<array.length();i++){
            JSONObject r=array.optJSONObject(i);exact(r,ROW,"属性");
            String key=required(r,"key",100,false),label=required(r,"label",48,false);
            if(!key.matches("[A-Za-z0-9_.:-]{1,100}")||!rowKeys.add(key))throw bad("属性标识重复或不合法");
            ValueType type=ValueType.parse(required(r,"type",12,false));
            Object raw=r.opt("value"),value;
            switch(type){
                case TEXT:value=string(raw,200,false,true,"文本属性");break;
                case INT:value=longNumber(raw);break;
                case BOOL:
                    if(!(raw instanceof Boolean))throw bad("布尔属性类型无效");
                    value=raw;break;
                default:throw bad("属性类型无效");
            }
            boolean quantity=NUMERIC.contains(key)||key.startsWith("reward:")||key.startsWith("stock:")
                    ||key.startsWith("vault:")||key.startsWith("input:")||key.startsWith("output:");
            if(quantity&&(type!=ValueType.INT||(Long)value<0))throw bad("数量字段必须为非负整数");
            if(BOOLEAN.contains(key)&&type!=ValueType.BOOL)throw bad("布尔字段类型不符");
            if(key.startsWith("delta:")&&(state!=Status.COMMITTED||type!=ValueType.INT))
                throw bad("只有已结算回执可声明资产变化");
            rows.add(new Row(key,label,type,value));
        }

        JSONObject model=obj.optJSONObject("model_text");
        boolean allowsStyle=kind==Kind.CHARACTER||kind==Kind.SKILL||kind==Kind.EQUIPMENT
                ||kind==Kind.FACILITY||kind==Kind.ORGANIZATION;
        Set<String> slots=allowsStyle?keys("style","explanation"):keys("explanation");
        if(model==null||!slots.containsAll(fields(model)))throw bad("模型解说字段无效");
        String flag=required(obj,"model_text_status",40,false);
        if(!"none".equals(flag)&&!"unverified_explanation".equals(flag))throw bad("模型解说状态无效");
        String style=model.has("style")?modelText(model.opt("style"),100):"";
        String explanation=model.has("explanation")?modelText(model.opt("explanation"),320):"";
        if(state==Status.SETTING_ONLY&&!explanation.isEmpty()&&!explanation.startsWith("设定参考：")
                &&!explanation.startsWith("提案参考："))throw bad("设定解说必须明确尚未实现");
        JSONArray refs=obj.optJSONArray("model_basis");
        if(refs==null||refs.length()>MAX_ROWS)throw bad("模型解说引用格式无效");
        List<String> basis=new ArrayList<>();Set<String> used=new HashSet<>();
        for(int i=0;i<refs.length();i++){
            String refKey=string(refs.opt(i),100,false,false,"模型引用");
            if(!rowKeys.contains(refKey)||!used.add(refKey))throw bad("模型解说引用未知或重复事实字段");
            basis.add(refKey);
        }
        boolean hasModel=!style.isEmpty()||!explanation.isEmpty();
        if("none".equals(flag)){
            if(model.length()!=0||!basis.isEmpty())throw bad("模型文字未经明确标注");
        }else if(!hasModel||basis.isEmpty())throw bad("模型解说缺少文字或本卡事实引用");
        return new WorldDetailCard(ref,kind,title,state,statusLabel,tier,grade,source,rows,style,explanation,basis,hasModel);
    }

    /** Match the current reader/revision before a host renders any catalogue. */
    public static List<WorldDetailCard> parseCatalogue(JSONObject envelope,String actor,long revision){
        exact(envelope,keys("schema","actor","revision","cards"),"卡片目录");
        if(!"TW-cards-1".equals(required(envelope,"schema",20,false))
                ||actor==null||!actor.equals(required(envelope,"actor",100,false))
                ||revision<1||longNumber(envelope.opt("revision"))!=revision)
            throw bad("卡片目录不是当前玩家或结算版本");
        return parseList(envelope.optJSONArray("cards"));
    }

    /** Reject duplicate identities instead of silently choosing one conflicting projection. */
    public static List<WorldDetailCard> parseList(JSONArray array){
        if(array==null||array.length()>MAX_CARDS)throw bad("卡片数量过多或格式无效");
        List<WorldDetailCard> result=new ArrayList<>();Set<String> references=new HashSet<>();
        for(int i=0;i<array.length();i++){
            WorldDetailCard card=fromJson(array.optJSONObject(i));
            if(!references.add(card.ref))throw bad("重复卡片标识");
            result.add(card);
        }
        return Collections.unmodifiableList(result);
    }
}
