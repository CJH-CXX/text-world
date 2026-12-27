package com.lumen.textworld;

import org.json.JSONArray;
import org.json.JSONObject;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.*;

/** JVM validates exact real M9 DTOs and renderer's pure policy, not Android GUI pixels. */
public final class WorldDetailCardTest {
    static int assertions;
    static void need(boolean ok,String msg){assertions++;if(!ok)throw new AssertionError(msg);}
    static JSONObject copy(JSONObject obj)throws Exception{return new JSONObject(obj.toString());}
    static JSONObject row(String key,String label,String type,Object value)throws Exception{
        return new JSONObject().put("key",key).put("label",label).put("type",type).put("value",value);
    }
    static JSONObject fake(WorldDetailCard.Kind kind,WorldDetailCard.Status state)throws Exception{
        return new JSONObject().put("schema","TW-card-1").put("ref",kind.wire+":0123456789abcdef01234567")
                .put("kind",kind.wire).put("title","测试记录").put("status",state.wire).put("status_label",state.label)
                .put("rarity_tier",JSONObject.NULL).put("grade_label",JSONObject.NULL).put("grade_source",JSONObject.NULL)
                .put("rows",new JSONArray().put(row("scope","记录范围","text","仅测试")))
                .put("model_text",new JSONObject()).put("model_basis",new JSONArray()).put("model_text_status","none");
    }
    static JSONObject grade(JSONObject obj,WorldDetailCard.Tier tier,String label)throws Exception{
        return obj.put("rarity_tier",tier==WorldDetailCard.Tier.UNKNOWN?JSONObject.NULL:tier.wire)
                .put("grade_label",label)
                .put("grade_source",new JSONObject().put("kind","world_rule").put("ref","confirmed.public.tier"));
    }
    static void reject(JSONObject obj){
        try{WorldDetailCard.fromJson(obj);throw new AssertionError("invalid card accepted");}
        catch(IllegalArgumentException expected){assertions++;}
    }
    static WorldDetailCard find(List<WorldDetailCard> cards,WorldDetailCard.Kind kind,WorldDetailCard.Status state){
        for(WorldDetailCard card:cards)if(card.kind==kind&&card.status==state)return card;
        throw new AssertionError("missing actual card "+kind+" "+state);
    }
    static void colorPairs(ThemePalette p){
        Set<Integer> distinct=new HashSet<>();
        for(WorldDetailCard.Tier tier:WorldDetailCard.Tier.values()){
            int color=CardRenderer.rarityColor(p,tier),chip=CardRenderer.rarityChip(p,tier);
            for(int surface:p.surfaces())
                need(ThemePalette.contrast(color,surface)>=4.5,"rarity title lacks contrast: "+p.id+" "+tier);
            need(ThemePalette.contrast(color,chip)>=4.5,"rarity chip color lacks contrast");
            need(ThemePalette.contrast(p.text,chip)>=4.5,"chip facts lack contrast");
            need(ThemePalette.contrast(p.muted,chip)>=4.5,"chip labels lack contrast");
            if(tier==WorldDetailCard.Tier.UNKNOWN)need(color==p.muted,"unknown rarity must be neutral");
            else distinct.add(color);
        }
        if(!p.id.equals("custom"))need(distinct.size()==5,"preset rarity colors should be distinct");
    }
    public static void main(String[] args)throws Exception{
        need(args.length==1,"pass real M9 DTO fixture");
        JSONObject fixture=new JSONObject(new String(Files.readAllBytes(Paths.get(args[0])),StandardCharsets.UTF_8));
        JSONObject actual=fixture.getJSONObject("base"),enriched=fixture.getJSONObject("enriched");
        List<WorldDetailCard> cards=WorldDetailCard.parseCatalogue(actual,"a",actual.getLong("revision"));
        List<WorldDetailCard> described=WorldDetailCard.parseCatalogue(enriched,"a",actual.getLong("revision"));
        Set<WorldDetailCard.Kind> categories=new HashSet<>();
        for(int i=0;i<cards.size();i++){
            WorldDetailCard card=cards.get(i);categories.add(card.kind);
            WorldDetailCard after=described.get(i);
            need(card.ref.equals(after.ref)&&card.title.equals(after.title)&&card.status==after.status
                    &&card.tier==after.tier&&Objects.equals(card.gradeLabel,after.gradeLabel),"model changed immutable identity");
            need(card.rows.size()==after.rows.size(),"model changed row count");
            for(int j=0;j<card.rows.size();j++){
                WorldDetailCard.Row beforeRow=card.rows.get(j),afterRow=after.rows.get(j);
                need(beforeRow.key.equals(afterRow.key)&&beforeRow.label.equals(afterRow.label)&&beforeRow.type==afterRow.type
                        &&beforeRow.value.equals(afterRow.value),"model changed typed facts");
                need(!beforeRow.display().contains("B_PRIVATE_HIDDEN_THOUGHT"),"hidden NPC context exposed");
            }
            if(after.hasModelText){
                need(!after.modelBasis.isEmpty(),"model commentary missing own fact reference");
                for(String key:after.modelBasis)need(after.row(key)!=null,"cross-card model reference");
            }
        }
        need(categories.size()==9,"actual M9 catalogue should cover all fixed card kinds");
        need(cards.size()==described.size(),"model added/deleted cards");
        WorldDetailCard own=find(cards,WorldDetailCard.Kind.CHARACTER,WorldDetailCard.Status.SELF);
        need(own.number("cash")!=null&&own.tier==WorldDetailCard.Tier.UNKNOWN,"cash or ungraded own display");
        WorldDetailCard equipment=find(cards,WorldDetailCard.Kind.EQUIPMENT,WorldDetailCard.Status.HELD);
        need(equipment.title.equals("木工护腕")&&equipment.tier==WorldDetailCard.Tier.UNCOMMON
                &&equipment.gradeSource.label().equals("公开记录"),"public equipment grading");
        WorldDetailCard setting=find(cards,WorldDetailCard.Kind.SKILL,WorldDetailCard.Status.SETTING_ONLY);
        need(setting.tier==WorldDetailCard.Tier.UNKNOWN&&setting.gradeSource==null,"authored skill must remain ungraded");
        WorldDetailCard trade=find(cards,WorldDetailCard.Kind.TRADE,WorldDetailCard.Status.OFFER);
        need(trade.number("unit_price")==2&&trade.number("amount")==1,"actual registered offer");
        WorldDetailCard quest=find(cards,WorldDetailCard.Kind.TASK,WorldDetailCard.Status.TASK_CLAIMED);
        CardRenderer.Progress pr=CardRenderer.progress(quest);
        need(pr!=null&&pr.currentValue>=0&&pr.targetValue>0,"actual task progress missing");
        WorldDetailCard receipt=find(cards,WorldDetailCard.Kind.REWARD,WorldDetailCard.Status.COMMITTED);
        boolean hasDelta=false,hasRuleReward=false;
        for(WorldDetailCard.Row r:receipt.rows)if(CardRenderer.group(r,receipt.kind)==CardRenderer.Group.DELTA)hasDelta=true;
        for(WorldDetailCard.Row r:quest.rows)if(CardRenderer.group(r,quest.kind)==CardRenderer.Group.REWARD)hasRuleReward=true;
        need(hasDelta&&hasRuleReward,"recorded reward and settled change must be distinct");

        for(WorldDetailCard.Status status:WorldDetailCard.Status.values()){
            JSONObject raw=fake(WorldDetailCard.Kind.CHARACTER,status);
            need(WorldDetailCard.fromJson(raw).statusLabel.equals(status.label),"deterministic status mapping");
        }
        for(WorldDetailCard.Tier tier:WorldDetailCard.Tier.values()){
            JSONObject obj=grade(fake(WorldDetailCard.Kind.EQUIPMENT,WorldDetailCard.Status.HELD),tier,
                    tier==WorldDetailCard.Tier.UNKNOWN?"玄阶":tier.label);
            WorldDetailCard parsed=WorldDetailCard.fromJson(obj);
            need(parsed.tier==tier&&parsed.gradeSource.label().equals("世界规则"),"authoritative known/unmapped grade");
        }
        need(!WorldDetailCard.Tier.UNKNOWN.label.equals(WorldDetailCard.Tier.COMMON.label),"ungraded is not common");

        JSONObject base=fake(WorldDetailCard.Kind.TASK,WorldDetailCard.Status.TASK_OPEN);
        JSONObject task=copy(base).put("rows",new JSONArray().put(row("current","记录进度","int",6))
                .put(row("target","目标进度","int",4)));
        CardRenderer.Progress extra=CardRenderer.progress(WorldDetailCard.fromJson(task));
        need(extra.currentValue==6&&extra.targetValue==4&&extra.permille()==1000,"visual cap changed actual progress values");
        task.getJSONArray("rows").getJSONObject(1).put("value",0);
        need(CardRenderer.progress(WorldDetailCard.fromJson(task))==null,"zero target must not create progress");
        task.getJSONArray("rows").getJSONObject(0).put("value",1).put("type","text");
        reject(task);

        reject(copy(base).put("rarity_tier","legendary"));
        reject(grade(fake(WorldDetailCard.Kind.SKILL,WorldDetailCard.Status.SETTING_ONLY),WorldDetailCard.Tier.EPIC,"史诗"));
        reject(copy(base).put("status_label","已领取"));
        reject(copy(base).put("status","secret_admin"));
        reject(copy(base).put("schema","custom-UI"));
        reject(copy(base).put("ref","skill:0123456789abcdef01234567"));
        reject(copy(base).put("render_html","<script>bad()</script>"));
        reject(copy(base).put("title","伪造\u202E状态"));
        reject(copy(base).put("rows",new JSONArray().put(row("a","重复","int",1)).put(row("a","重复","int",2))));
        reject(copy(base).put("rows",new JSONArray().put(row("stock:1234567890","库存","int",-2))));
        reject(copy(base).put("rows",new JSONArray().put(row("reward:1234567890","奖励","text","999"))));
        reject(copy(base).put("rows",new JSONArray().put(row("delta:1234567890","实际变化","int",2))));
        reject(copy(base).put("rows",new JSONArray().put(row("available","可领取","text","true"))));
        reject(copy(base).put("rows",new JSONArray().put(row("current","记录进度","int",1.2))));
        reject(copy(base).put("rows",new JSONArray().put(row("current","巨额","int",1000000000000001L))));
        JSONObject goodReward=fake(WorldDetailCard.Kind.REWARD,WorldDetailCard.Status.COMMITTED)
            .put("rows",new JSONArray().put(row("delta:1234567890","库存变化","int",-3)));
        need(WorldDetailCard.fromJson(goodReward).number("delta:1234567890")==-3,"negative settled delta is legitimate");

        JSONObject model=fake(WorldDetailCard.Kind.CHARACTER,WorldDetailCard.Status.OBSERVED);
        model.put("model_text",new JSONObject().put("style","沉静的表达").put("explanation","依据公开记录观察当前处境。"))
                .put("model_basis",new JSONArray().put("scope")).put("model_text_status","unverified_explanation");
        need(WorldDetailCard.fromJson(model).hasModelText,"valid separated commentary");
        reject(copy(model).put("model_basis",new JSONArray().put("unknown")));
        reject(copy(model).put("model_basis",new JSONArray().put("scope").put("scope")));
        reject(copy(model).put("model_text_status","none"));
        reject(copy(model).put("model_text",new JSONObject().put("layout","full_screen")));
        reject(copy(model).put("model_text",new JSONObject().put("explanation","已获得999贡献点")));
        reject(copy(model).put("model_text",new JSONObject().put("explanation","<script>alert(x)</script>")));
        reject(copy(model).put("model_text",new JSONObject().put("explanation","访问 https://example.com")));
        JSONObject forbiddenStyle=copy(base).put("model_text",new JSONObject().put("style","视觉表达"))
                .put("model_basis",new JSONArray().put("scope")).put("model_text_status","unverified_explanation");
        reject(forbiddenStyle);
        JSONObject stale=copy(actual).put("revision",actual.getLong("revision")+1);
        try{WorldDetailCard.parseCatalogue(stale,"a",actual.getLong("revision"));throw new AssertionError("stale revision accepted");}
        catch(IllegalArgumentException expected){assertions++;}
        try{WorldDetailCard.parseCatalogue(actual,"b",actual.getLong("revision"));throw new AssertionError("wrong player accepted");}
        catch(IllegalArgumentException expected){assertions++;}
        try{WorldDetailCard.parseList(new JSONArray().put(base).put(copy(base)));throw new AssertionError("duplicate card accepted");}
        catch(IllegalArgumentException expected){assertions++;}
        try{new CardRenderer.ActionBinding("执行",true,null);throw new AssertionError("empty host action accepted");}
        catch(IllegalArgumentException expected){assertions++;}

        for(ThemePalette p:ThemePalette.presets())colorPairs(p);
        colorPairs(ThemePalette.custom("#070D18","#F8F7F4","#98DEFF"));
        colorPairs(ThemePalette.custom("#FFF8EC","#2F2319","#765027"));
        Random rng=new Random(2701);
        for(int i=0;i<80;i++){
            boolean dark=i%2==0;int lo=dark?0:220,hi=dark?220:0;
            int bg=0xff000000|((lo+rng.nextInt(35))<<16)|((lo+rng.nextInt(35))<<8)|(lo+rng.nextInt(35));
            int fg=0xff000000|((hi+rng.nextInt(35))<<16)|((hi+rng.nextInt(35))<<8)|(hi+rng.nextInt(35));
            int ac=0xff000000|((hi+rng.nextInt(35))<<16)|((hi+rng.nextInt(35))<<8)|(hi+rng.nextInt(35));
            colorPairs(ThemePalette.custom(bg,fg,ac));
        }
        System.out.println("PASS "+assertions+" assertions; "+cards.size()+" actual M9 cards in 9 categories; "
            +"typed attributes, strict provenance, private reader/revision, separate model explanation/refusal, "
            +"actual task progress/rewards vs committed deltas, 5 presets and 82 custom palette contrast checks.");
    }
}
