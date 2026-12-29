package com.lumen.textworld;

import org.json.JSONArray;
import org.json.JSONObject;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.*;

/** Synthetic presentation tests against actual V027 M9 card fixture. No Android UI, model or network. */
public final class ReadingPolicyTest {
    private static int checks;
    private static void need(boolean ok,String msg){checks++;if(!ok)throw new AssertionError(msg);}
    private static JSONObject obj(Object... pairs)throws Exception{
        JSONObject o=new JSONObject();for(int i=0;i<pairs.length;i+=2)o.put((String)pairs[i],pairs[i+1]);return o;
    }
    private static JSONObject copy(JSONObject o)throws Exception{return new JSONObject(o.toString());}
    private static JSONObject choice(String kind,String risk,boolean confirm)throws Exception{
        return obj("label","实际行动","detail","实际内容","action",obj("kind",kind),"risk",risk,
                "requires_confirmation",confirm,"guard","123456","plan_policy","local");
    }
    private static String nonspace(String text){return text.replaceAll("\\s+","");}
    private static void rejects(Runnable r){
        try{r.run();throw new AssertionError("invalid card refs accepted");}catch(IllegalArgumentException expected){checks++;}
    }
    public static void main(String[] args)throws Exception{
        need(args.length==1,"fixture required");
        JSONObject cat=new JSONObject(new String(Files.readAllBytes(Paths.get(args[0])),StandardCharsets.UTF_8)).getJSONObject("base");
        List<WorldDetailCard> cards=WorldDetailCard.parseCatalogue(cat,"a",cat.getLong("revision"));
        String text="山雨落在檐前。\n\n「先走吧。」\n「等等。」\n他抬起头。「路还很长。」「好。」";
        List<String> blocks=ReadingPolicy.blocks(text);
        need(blocks.size()>=5,"dialogue paragraphs not preserved");
        need(nonspace(String.join("",blocks)).equals(nonspace(text)),"reading layout changed story characters");
        need(ReadingPolicy.blocks("他问：「要去哪里？」").size()==1,"inline attribution split incorrectly");
        need(ReadingPolicy.blocks("").isEmpty(),"empty prose generated text");
        need(ReadingPolicy.blocks("「甲。」「乙。」").size()==2,"adjacent standalone dialogue separation");
        need(ReadingPolicy.DEFAULT_FONT>=16&&ReadingPolicy.DEFAULT_FONT<=18,"reader default font out of range");
        need(Math.abs(ReadingPolicy.lineScale(180)-1.8f)<.001&&ReadingPolicy.lineScale(50)==1.7f&&ReadingPolicy.lineScale(999)==1.9f,"line-height bounds");
        need(ReadingPolicy.suggested(15,4)==4&&ReadingPolicy.suggested(30,18)==8&&ReadingPolicy.suggested(2,4)==2
                &&ReadingPolicy.suggested(0,4)==0&&ReadingPolicy.suggested(8,1)==1,"bounded action suggestions");
        for(String kind:new String[]{"wait","move","say","civ_harvest","civ_work","civ_socialize"})
            need(!ReadingPolicy.needsConfirmation(choice(kind,"ordinary",false)),kind+" ordinary must be one tap");
        for(String kind:new String[]{"civ_buy","civ_deposit","civ_borrow","civ_repay","civ_withdraw","civ_join","civ_dissolve"})
            need(ReadingPolicy.needsConfirmation(choice(kind,"ordinary",false)),kind+" known risk must not be bypassed");
        need(ReadingPolicy.needsConfirmation(choice("civ_work","financial",false)),"contradictory risk flag");
        need(ReadingPolicy.needsConfirmation(choice("civ_work","ordinary",true)),"explicit confirmation flag");
        need(ReadingPolicy.needsConfirmation(obj("label","未知")),"unknown action fail closed");
        JSONObject prev=choice("civ_work","ordinary",false),same=copy(prev);
        need(ReadingPolicy.sameTerms(prev,same),"equal guarded action terms");
        need(!ReadingPolicy.sameTerms(prev,copy(same).put("guard","different")),"changed cost/route guard accepted");
        need(!ReadingPolicy.sameTerms(prev,copy(same).put("detail","变化的真实成本")),"changed actual detail accepted");
        need(!ReadingPolicy.sameTerms(prev,copy(same).put("plan_policy","stop_after")),"changed plan boundary accepted");
        need(ReadingPolicy.sameTerms(copy(prev).put("charge","报酬 2 灵石"),same),"preview missing cosmetic charge despite equal guard");
        need(!ReadingPolicy.sameTerms(copy(prev).put("charge","报酬 2 灵石"),copy(same).put("charge","报酬 1 灵石")),"actual displayed price changed");
        need(ReadingPolicy.sameAction(obj("kind","move","destination","a"),obj("destination","a","kind","move")),"key order is not action change");

        need(ReadingPolicy.failureNotice("行动已结算","小说化表达 · 1234 字 · 审核说明").isEmpty(),"normal technical metadata shown by default");
        need(ReadingPolicy.failureNotice("行动未完成：conflict","").contains("未完成"),"failed action hidden");
        need(ReadingPolicy.failureNotice("行动已结算","保留事实正文 · 网络连接失败。").contains("网络连接失败"),"real generation error hidden");
        need(ReadingPolicy.failureNotice("行动已结算","小说化表达 · 17字 · 流式中断").contains("中断"),"stream interruption hidden");
        need(!ReadingPolicy.quietPhase("正在接收模型正文 · 暂稿",false).contains("模型"),"technical phase displayed");
        need(ReadingPolicy.quietPhase("等待",true).contains("停止"),"real cancellation hidden");
        need(ReadingPolicy.chapterThrough(obj("revision",8,"chapter_through",3))==3,"system event created new chapter");
        need(ReadingPolicy.chapterThrough(obj("revision",8))==8&&ReadingPolicy.chapterThrough(obj("revision",8,"chapter_through",99))==8,"legacy/invalid chapter fallback");

        need(ReadingPolicy.referenced(null,cards,null).isEmpty()&&ReadingPolicy.referenced(new JSONArray(),cards,null).isEmpty(),"empty/legacy refs caused gallery expansion");
        JSONArray refs=new JSONArray().put(cards.get(0).ref).put(cards.get(1).ref).put(cards.get(2).ref);
        List<WorldDetailCard> pick=ReadingPolicy.referenced(refs,cards,null);
        need(pick.size()==2&&pick.get(0).ref.equals(cards.get(0).ref),"bounded explicit chapter refs");
        need(ReadingPolicy.referenced(refs,cards,Collections.singleton(cards.get(0).ref)).get(0).ref.equals(cards.get(1).ref),"system card exclusion");
        rejects(()->ReadingPolicy.referenced(new JSONArray().put("unknown"),cards,null));
        rejects(()->ReadingPolicy.referenced(new JSONArray().put(cards.get(0).ref).put(cards.get(0).ref),cards,null));
        need(ReadingPolicy.notable(Collections.emptyList(),cards).isEmpty(),"initial card catalogue auto-expanded");
        need(ReadingPolicy.notable(cards,cards).isEmpty(),"same person/equipment repeated");
        for(WorldDetailCard card:cards){
            if(card.kind==WorldDetailCard.Kind.ITEM||card.kind==WorldDetailCard.Kind.FACILITY||
                    card.kind==WorldDetailCard.Kind.TRADE||card.kind==WorldDetailCard.Kind.TASK||
                    card.kind==WorldDetailCard.Kind.REWARD||card.status==WorldDetailCard.Status.SELF)
                need(!ReadingPolicy.readerEvent(card),"snapshot-only card admitted to reader "+card.ref);
        }
        need(ReadingPolicy.failureNotice("已记录属性：实际库存变化 8","小说化表达 · 133 字 · 程序筛选的小说表达；正文短于目标").isEmpty(),
                "historical audit metadata shown");
        need(ReadingPolicy.failureNotice("行动已结算","保留事实正文 · 规则校验失败；非新增世界事实").equals("正文生成未完成，可重写。"),
                "technical generation fallback was not simplified");


        WorldDetailCard equipment=null,own=null,ungraded=null;
        for(WorldDetailCard d:cards){
            if(d.kind==WorldDetailCard.Kind.EQUIPMENT&&d.gradeSource!=null)equipment=d;
            if(d.kind==WorldDetailCard.Kind.CHARACTER&&d.status==WorldDetailCard.Status.SELF)own=d;
            if(d.kind==WorldDetailCard.Kind.ITEM&&d.tier==WorldDetailCard.Tier.UNKNOWN)ungraded=d;
        }
        need(equipment!=null&&CardRenderer.showGrade(equipment),"genuine grade not shown");
        need(ungraded!=null&&!CardRenderer.showGrade(ungraded),"unknown rarity badge shown");
        need(CardRenderer.displayName("opening_sect").equals("初建宗门")&&CardRenderer.displayName("founder").equals("创立者")
                &&CardRenderer.displayName("religious").equals("宗教组织")&&CardRenderer.displayName("proposed").equals("筹备中")
                &&CardRenderer.displayName("tw_merit").equals("贡献点"),"raw structural codes visible");
        need(CardRenderer.displayName("原话 opening_sect 不作替换").equals("原话 opening_sect 不作替换"),"global prose replacement");
        need(CardRenderer.displayName("cash").equals("cash"),"cash converted to arbitrary fixed currency");
        need(own!=null&&own.row("cash")!=null&&!CardRenderer.privateNpcAsset(own,own.row("cash")),"own account incorrectly hidden");
        JSONObject npc=null;
        JSONArray raw=cat.getJSONArray("cards");
        for(int i=0;i<raw.length();i++){
            JSONObject item=raw.getJSONObject(i);
            if("character".equals(item.optString("kind"))&&!"self".equals(item.optString("status"))){npc=copy(item);break;}
        }
        need(npc!=null,"fixture lacks NPC");
        npc.getJSONArray("rows").put(obj("key","cash","label","实际资产","type","int","value",299));
        WorldDetailCard simulatedLeak=WorldDetailCard.fromJson(npc);
        need(CardRenderer.privateNpcAsset(simulatedLeak,simulatedLeak.row("cash")),"NPC private wallet defense failed");
        System.out.println("PASS "+checks+" reading-policy assertions: paragraph preservation, bounded suggestions, one-tap safe vs risk, guarded plan, real error visibility, chapter refs and no repeated card, actual grade/Chinese labels/private wallet.");
    }
}
