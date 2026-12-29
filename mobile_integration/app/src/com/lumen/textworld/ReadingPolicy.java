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

    /** Only actionable playback problems or actual stage outcomes belong in prose.
     * Accept old stored diagnostic shapes without rewriting the saved entry. */
    static String failureNotice(String outcome,String editorial){
        String result=outcome==null?"":outcome.trim();
        String edit=editorial==null?"":editorial;
        if(result.startsWith("阶段修习 · "))return result;
        if(result.contains("材料、工作机会或前置条件不足"))return "当前条件不足，行动已暂停。";
        if(result.contains("实验未达到条件")||result.contains("修习未达到条件"))return "遇到瓶颈，已暂停继续消耗材料。";
        if(result.contains("阶段尚未达成"))return "修习暂未完成，可选择继续。";
        if(result.contains("新的可见事件或接触"))return "遇到新的事件，等待你决定。";
        if(result.contains("身体需求已进入紧急范围"))return "身体状态需要处理，行动已暂停。";
        if(result.contains("本次自动推进的时间上限")||result.contains("本次真实结算批次数上限")||result.contains("本次在线模型批次上限"))
            return "本次推进已暂停，可选择继续。";
        if(result.contains("行动出现真实结算冲突"))return "行动未完成，请调整行动后重试。";
        if(result.contains("行动未完成")||result.contains("行动失败")||result.contains("行动未结算")
                ||result.contains("行动被拒绝")||result.contains("行动无法执行"))
            return "行动未完成，请调整行动后重试。";
        if(result.contains("已停止后续生成")||edit.contains("已停止后续生成"))
            return "已停止后续生成，保留实际可用的正文。";
        if(edit.contains("流式中断"))return "本次生成中断，保留实际可用的正文。";
        if(edit.startsWith("保留事实正文 · ")){
            if(edit.contains("网络")||edit.contains("连接"))return "网络连接失败，可重写正文。";
            if(edit.contains("额度")||edit.contains("预算"))return "生成额度不足，请检查设置。";
            if(edit.contains("密钥")||edit.contains("授权"))return "请检查模型设置后重写正文。";
            return "正文生成未完成，可重写。";
        }
        // Routine settlements, model review/length metadata, raw ledger
        // diagnostics and decision notices remain invisible in the reader.
        return "";
    }

    static boolean readerEvent(WorldDetailCard card){
        if(card==null||card.status==WorldDetailCard.Status.SETTING_ONLY)return false;
        switch(card.kind){
            case CHARACTER:return card.status==WorldDetailCard.Status.OBSERVED||card.status==WorldDetailCard.Status.KNOWN_CONTACT;
            case SKILL:return true;
            case EQUIPMENT:return card.status==WorldDetailCard.Status.HELD;
            case ORGANIZATION:return true;
            default:return false;
        }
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
