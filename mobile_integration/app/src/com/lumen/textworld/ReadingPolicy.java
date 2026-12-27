package com.lumen.textworld;

import org.json.JSONArray;
import org.json.JSONObject;
import java.util.*;

/** Pure presentation policy: never modifies world events, action DTOs or narrative content. */
final class ReadingPolicy {
    static final int DEFAULT_FONT=17,DEFAULT_LINE_PERCENT=180,MIN_LINE_PERCENT=170,MAX_LINE_PERCENT=190;
    private static final Set<String> RISKY=new HashSet<>(Arrays.asList("civ_buy","civ_deposit","civ_borrow",
            "civ_repay","civ_withdraw","pay","buy","give","civ_join","civ_leave","civ_form",
            "civ_dissolve","civ_rule_vote","civ_vote_close"));
    private static final Set<String> ORDINARY=new HashSet<>(Arrays.asList("wait","rest","wake","move","say","goal",
            "civ_work","civ_harvest","civ_consume","civ_produce","civ_experiment","civ_teach","civ_socialize"));

    static float lineScale(int percent){return Math.max(MIN_LINE_PERCENT,Math.min(MAX_LINE_PERCENT,percent))/100f;}
    static int fontSize(int sp){return Math.max(14,Math.min(28,sp));}
    static int suggested(int available,int preferred){
        if(available<=0)return 0;
        return Math.min(available,preferred<=0?Math.min(4,available):Math.min(8,preferred));
    }

    /** Separate native paragraph views, preserving every non-whitespace character and quote. */
    static List<String> blocks(String text){
        ArrayList<String> out=new ArrayList<>();
        if(text==null||text.isEmpty())return out;
        for(String raw:text.replace("\r\n","\n").replace('\r','\n').split("\n",-1)){
            String line=raw.trim();if(line.isEmpty())continue;
            int start=0;char close=0;boolean standalone=false;
            for(int i=0;i<line.length();i++){
                char c=line.charAt(i);
                if(close==0&&(c=='「'||c=='“')){
                    int prev=i-1;while(prev>=0&&Character.isWhitespace(line.charAt(prev)))prev--;
                    standalone=prev<start||(prev>=0&&"。！？…」”".indexOf(line.charAt(prev))>=0);
                    if(standalone&&i>start){add(out,line.substring(start,i));start=i;}
                    close=c=='「'?'」':'”';
                }else if(close!=0&&c==close){
                    close=0;
                    // A standalone dialogue followed by another paragraph may
                    // be visually separated; do not split dialogue tags or
                    // punctuation from the quote they qualify.
                    int next=i+1;
                    while(next<line.length()&&Character.isWhitespace(line.charAt(next)))next++;
                    if(standalone&&next<line.length()&&(line.charAt(next)=='「'||line.charAt(next)=='“')){
                        add(out,line.substring(start,i+1));start=next;i=next-1;
                    }
                    standalone=false;
                }
            }
            add(out,line.substring(start));
        }
        return Collections.unmodifiableList(out);
    }
    private static void add(List<String> out,String text){if(!text.trim().isEmpty())out.add(text.trim());}

    /** A false flag on real ordinary choices allows one-tap execution. Unknown risk is conservative. */
    static boolean needsConfirmation(JSONObject choice){
        if(choice==null)return true;
        JSONObject action=choice.optJSONObject("action");
        if(action==null)return true;
        String kind=action.optString("kind");
        if(RISKY.contains(kind))return true;
        Object flag=choice.opt("requires_confirmation");
        String risk=choice.optString("risk","");
        if(flag instanceof Boolean){
            return Boolean.TRUE.equals(flag)||!"ordinary".equals(risk);
        }
        // Old deterministic proposal DTOs may not yet carry risk fields. Only
        // this current legal single-action list can bypass another confirmation.
        return !risk.isEmpty()&&!"ordinary".equals(risk)||!ORDINARY.contains(kind);
    }

    static String failureNotice(String outcome,String editorial){
        String result=outcome==null?"":outcome.trim();
        String edit=editorial==null?"":editorial;
        if(!result.isEmpty()&&!result.equals("行动已结算")&&!result.equals("已结算 · 以下为已知事件回顾")
                &&!(result.startsWith("行动 ")&&result.endsWith(" · 行动已结算")&&!result.contains("停止")))
            return result;
        if(edit.startsWith("保留事实正文 · "))return edit.split("\n",2)[0];
        if(edit.contains("已停止后续生成"))return "已停止后续生成，保留实际可用的正文。";
        if(edit.contains("流式中断"))return "本次生成中断，保留实际可用的正文。";
        return "";
    }

    static String quietPhase(String phase,boolean stopped){
        if(stopped)return "正在安全停止…";
        if(phase==null||phase.isEmpty())return "正在处理…";
        if(phase.startsWith("阶段修习 · "))return phase;
        if(phase.contains("已结算"))return "行动已结算，正文生成中…";
        if(phase.contains("暂稿")||phase.contains("接收真实小说")||phase.contains("接收模型正文"))return "正文生成中（暂稿）…";
        if(phase.contains("确认最终"))return "正在完成正文…";
        if(phase.contains("重写")||phase.contains("改写"))return "正在改写，原文仍保留…";
        if(phase.contains("世界意识"))return "正在回答…";
        return "正在处理行动…";
    }

    static boolean sameAction(JSONObject a,JSONObject b){return same(a,b);}
    private static boolean same(Object a,Object b){
        if(a==null||a==JSONObject.NULL||b==null||b==JSONObject.NULL)
            return (a==null||a==JSONObject.NULL)&&(b==null||b==JSONObject.NULL);
        if(a instanceof JSONObject&&b instanceof JSONObject){
            JSONObject x=(JSONObject)a,y=(JSONObject)b;
            if(x.length()!=y.length())return false;
            for(Iterator<String> it=x.keys();it.hasNext();){
                String k=it.next();if(!y.has(k)||!same(x.opt(k),y.opt(k)))return false;
            }
            return true;
        }
        if(a instanceof JSONArray&&b instanceof JSONArray){
            JSONArray x=(JSONArray)a,y=(JSONArray)b;
            if(x.length()!=y.length())return false;
            for(int i=0;i<x.length();i++)if(!same(x.opt(i),y.opt(i)))return false;
            return true;
        }
        return a.equals(b);
    }
    static boolean sameTerms(JSONObject approved,JSONObject fresh){
        return approved!=null&&fresh!=null&&approved.optString("label").equals(fresh.optString("label"))
            &&approved.optJSONObject("action")!=null&&sameAction(approved.optJSONObject("action"),fresh.optJSONObject("action"))
            &&(!approved.has("charge")||!fresh.has("charge")||approved.optString("charge").equals(fresh.optString("charge")))
            &&approved.optString("plan_policy").equals(fresh.optString("plan_policy"))
            &&approved.optBoolean("requires_confirmation",true)==fresh.optBoolean("requires_confirmation",true)
            &&approved.optString("risk").equals(fresh.optString("risk"))
            &&approved.optString("detail").equals(fresh.optString("detail"))
            &&(!approved.has("guard")&&!fresh.has("guard")||
               !approved.optString("guard").isEmpty()&&approved.optString("guard").equals(fresh.optString("guard")));
    }

    /**
     * Inline cards are reserved for an actual meaningful change across real
     * revision snapshots, not routine proximity, ordinary skill points or
     * model commentary. Tasks/receipts are rendered through the real system path.
     */
    static List<WorldDetailCard> notable(List<WorldDetailCard> previous,List<WorldDetailCard> current){
        if(previous==null||current==null||previous.isEmpty()||current.isEmpty())return Collections.emptyList();
        Map<String,WorldDetailCard> before=new HashMap<>();
        for(WorldDetailCard card:previous)before.put(card.ref,card);
        ArrayList<WorldDetailCard> result=new ArrayList<>();
        for(WorldDetailCard now:current){
            WorldDetailCard old=before.get(now.ref);
            if(now.kind==WorldDetailCard.Kind.TASK||now.kind==WorldDetailCard.Kind.REWARD
                    ||now.kind==WorldDetailCard.Kind.TRADE||now.kind==WorldDetailCard.Kind.ITEM
                    ||now.status==WorldDetailCard.Status.SETTING_ONLY)continue;
            boolean gradeChanged=now.gradeSource!=null&&(old==null||old.gradeSource==null
                    ||!Objects.equals(now.gradeLabel,old.gradeLabel)||now.tier!=old.tier);
            boolean acquisition=now.kind==WorldDetailCard.Kind.EQUIPMENT&&now.status==WorldDetailCard.Status.HELD
                    &&(old==null||old.status!=now.status);
            boolean knowledge=now.kind==WorldDetailCard.Kind.SKILL&&now.status==WorldDetailCard.Status.KNOWN
                    &&(old==null||old.status!=now.status);
            boolean membership=now.kind==WorldDetailCard.Kind.ORGANIZATION&&now.status==WorldDetailCard.Status.MEMBER
                    &&(old==null||old.status!=now.status||!Objects.equals(role(old),role(now)));
            if(gradeChanged||acquisition||knowledge||membership)result.add(now);
        }
        // More records stay available in the detail gallery; don't turn the
        // novel into a repeated catalogue of every changing entity.
        return Collections.unmodifiableList(result.subList(0,Math.min(2,result.size())));
    }
    /** Server-selected, exact-revision references: empty/missing never expands the catalogue. */
    static List<WorldDetailCard> referenced(JSONArray refs,List<WorldDetailCard> catalogue,Set<String> exclude){
        if(refs==null)return Collections.emptyList();
        if(refs.length()>4)throw new IllegalArgumentException("剧情卡片引用过多");
        Map<String,WorldDetailCard> by=new HashMap<>();
        for(WorldDetailCard card:catalogue)by.put(card.ref,card);
        Set<String> seen=new HashSet<>();ArrayList<WorldDetailCard> result=new ArrayList<>();
        for(int i=0;i<refs.length();i++){
            Object id=refs.opt(i);
            if(!(id instanceof String)||!seen.add((String)id)||!by.containsKey((String)id))
                throw new IllegalArgumentException("剧情卡片引用与本回合不一致");
            if(result.size()<2&&(exclude==null||!exclude.contains((String)id)))result.add(by.get((String)id));
        }
        return Collections.unmodifiableList(result);
    }

    static int chapterThrough(JSONObject t){
        int rev=t.optInt("revision"),through=t.optInt("chapter_through",rev);
        return through>=1&&through<=rev?through:rev;
    }

    private static Object role(WorldDetailCard card){
        WorldDetailCard.Row r=card.row("role");return r==null?null:r.value;
    }

    private ReadingPolicy(){}
}
