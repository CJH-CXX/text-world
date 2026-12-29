package com.lumen.textworld;

import android.app.AlertDialog;
import android.content.*;
import android.database.Cursor;
import android.database.sqlite.*;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.text.*;
import android.view.*;
import android.widget.*;
import java.util.*;
import org.json.*;
import static com.lumen.textworld.MainActivity.obj;

/** Only visible prose and confirmed player input enter the local transcript.
 * The kernel's revision, actions and permissions always come from a live response. */
final class StoryFlow {
    static final int PAGE=24;
    final MainActivity a;
    final LogBook log;
    private final AdvisorRuleFlow advisorRules;
    private final AuthorDesk author;
    private int desk;
    private String world="", draft="", question="", nativeNotice="";
    private final ArrayList<JSONObject> turns=new ArrayList<>();
    private final LinkedHashMap<Integer,JSONObject> selected=new LinkedHashMap<>();
    private final ArrayList<TextView> prose=new ArrayList<>();
    private EditText input;
    private LinearLayout transcript, actions, confirm;
    private View focus;
    private boolean expanded, earlier, logFailed, ready, showChoices=true, multiMode;
    private int offset=-1, advisorOffset=-1, extraShown=0;
    private final LinkedHashMap<String,Integer> readerPositions=new LinkedHashMap<>();
    private String planWarning="";
    private String inputChannel="";
    private JSONObject advisorData,editorData;
    private Pending actionPending, advicePending, rewritePending;
    private TextView pendingText,pendingLabel;
    private Pending shownPending;
    private boolean jumpReader, jumpAdvisor;
    private static final class Pending {
        final String words; final JSONObject args; final int revision;
        final int historySize; boolean active=true; String error="",phase="等待请求",reason="";
        String bubble; StringBuilder live=new StringBuilder();int nextParagraph=0,committedRevision=0;
        PythonBridge.StreamSession session; boolean nativeDraft;
        Pending(String w,JSONObject q,int r,int n){words=w;bubble=w;args=q;revision=r;historySize=n;}
        boolean stopped(){return session!=null&&session.cancelled();}
    }
    static final class Plan {
        final ArrayDeque<JSONObject> queue;final String display,token;final int total;int submitted;
        Plan(List<JSONObject> ordered,String token){
            queue=new ArrayDeque<>(ordered);total=queue.size();this.token=token;ArrayList<String> lines=new ArrayList<>();
            for(JSONObject x:queue)lines.add(x.optString("label"));
            display=total==1?lines.get(0):"行动计划\n• "+String.join("\n• ",lines);
        }
    }
    boolean chatPending(){return (actionPending!=null&&actionPending.active)||(advicePending!=null&&advicePending.active)||(rewritePending!=null&&rewritePending.active);}
    boolean practicePending(){return actionPending!=null&&actionPending.active&&actionPending.args.has("practice_goal_token");}
    String pendingStatus(){
        Pending p=advicePending!=null&&advicePending.active?advicePending:actionPending!=null&&actionPending.active?actionPending:rewritePending;
        return p==null?"正在读取…":p.stopped()?"已请求停止 · 等待安全结算…":p.phase;
    }
    private Pending streamPending(Pending p){
        p.session=new PythonBridge.StreamSession(event->onStream(p,event));return p;
    }
    private void onStream(Pending p,JSONObject e){
        if(!p.active||a.isDestroyed()||a.isFinishing())return;
        if(p.nativeDraft&&p.committedRevision<=p.revision&&!"phase".equals(e.optString("type")))return;
        String type=e.optString("type");
        if("phase".equals(type)){
            switch(e.optString("stage")){
                case "settling":p.phase=p.args.has("practice_goal_token")?"阶段修习 · 正在核对真实条件…":"正在结算真实行动…";break;
                case "committed":p.committedRevision=e.optInt("revision");p.phase=p.args.has("practice_goal_token")?"阶段修习 · 已核对一段真实进度…":"行动已结算 · 正在准备正文…";break;
                case "advisor":p.phase="世界意识 · 正在请求模型…";break;
                default:break;
            }
        }else if("start".equals(type)){
            p.phase="开始接收真实小说段落…";p.live.setLength(0);p.nextParagraph=0;
        }else if("paragraph".equals(type)){
            int index=e.optInt("index",-1);
            if(index>=p.nextParagraph){
                // A lost provisional UI event never fabricates text. The
                // final authoritative response will replace this draft.
                if(p.live.length()>0)p.live.append("\n\n");
                p.live.append(e.optString("text"));p.nextParagraph=index+1;p.phase="正在接收模型正文 · 暂稿";
            }
        }else if("advisor_delta".equals(type)){
            p.live.append(e.optString("text"));p.phase="世界意识 · 正在接收真实回复";
        }else if("final".equals(type)){p.phase="正在确认最终正文…";p.reason=e.optString("reason");}
        if(p.live.length()>72000)p.live.setLength(72000);
        a.streamPhase(p.phase);
        if(shownPending==p&&pendingLabel!=null&&pendingLabel.isAttachedToWindow()&&a.progress!=null)
            a.progress.setVisibility(View.GONE);
        updatePending(p);
    }
    private void updatePending(Pending p){
        if(shownPending!=p||pendingText==null||pendingLabel==null||!pendingText.isAttachedToWindow())return;
        // Streaming text extends the page in place. Do not scroll on deltas;
        // the reader may be inspecting the opening or an earlier paragraph.
        pendingLabel.setText(ReadingPolicy.quietPhase(p.phase,p.stopped()));
        pendingText.setText(p.live.toString());pendingText.setVisibility(p.live.length()==0?View.GONE:View.VISIBLE);
    }
    private void pendingBubble(LinearLayout parent,Pending p,boolean user){
        if(user)player(parent,p.bubble);
        if(!p.active){
            a.margin(parent,a.text("本次响应未确认 · "+p.error,13,a.WARNING),1,8);return;
        }
        shownPending=p;
        pendingLabel=a.text(ReadingPolicy.quietPhase(p.phase,p.stopped()),12,a.MUTED);a.margin(parent,pendingLabel,5,4);
        pendingText=a.text(p.live.toString(),a.readSize,a.TEXT);pendingText.setTextIsSelectable(true);
        pendingText.setLineSpacing(0,a.readingScale());pendingText.setBreakStrategy(Layout.BREAK_STRATEGY_SIMPLE);
        a.margin(parent,pendingText,2,9);pendingText.setVisibility(p.live.length()==0?View.GONE:View.VISIBLE);prose.add(pendingText);
    }
    private void redrawGame(){if(!a.isFinishing()&&!a.isDestroyed())a.screen(a.page);}


    StoryFlow(MainActivity activity) { a=activity;log=new LogBook(a.getApplicationContext());advisorRules=new AdvisorRuleFlow(a);author=new AuthorDesk(a,this); }

    static final class LogBook extends SQLiteOpenHelper {
        LogBook(Context context){super(context,"story-transcript.db",null,4);}
        @Override public void onCreate(SQLiteDatabase db){
            db.execSQL("CREATE TABLE turns (world TEXT NOT NULL, rev INTEGER NOT NULL, "
                    +"player TEXT, prose TEXT, clock INTEGER, outcome TEXT, editorial TEXT DEFAULT '', cards TEXT DEFAULT '', chapter_through INTEGER DEFAULT 0, chapter_refs TEXT DEFAULT '', PRIMARY KEY (world,rev))");
        }
        @Override public void onUpgrade(SQLiteDatabase db,int oldVersion,int version){
            if(oldVersion<2)db.execSQL("ALTER TABLE turns ADD COLUMN editorial TEXT DEFAULT ''");
            if(oldVersion<3)db.execSQL("ALTER TABLE turns ADD COLUMN cards TEXT DEFAULT ''");
            if(oldVersion<4){db.execSQL("ALTER TABLE turns ADD COLUMN chapter_through INTEGER DEFAULT 0");db.execSQL("ALTER TABLE turns ADD COLUMN chapter_refs TEXT DEFAULT ''");}
        }
        private static String encodeRefs(JSONObject t){
            JSONArray refs=t.optJSONArray("chapter_card_refs");
            if(refs==null)return "";
            try{
                List<WorldDetailCard> catalogue=CardGallery.parsed(t.optJSONObject("display_cards"),t.optInt("revision"));
                ReadingPolicy.referenced(refs,catalogue,null);
                return refs.toString();
            }catch(RuntimeException e){return "[]";}
        }
        void record(String id,JSONObject t) {
            ContentValues v=new ContentValues();
            v.put("world",id);v.put("rev",t.optInt("revision"));
            v.put("player",t.optString("player"));v.put("clock",t.optInt("worldtime"));
            v.put("prose",t.optString("text"));v.put("outcome",t.optString("outcome"));v.put("editorial",t.optString("editorial"));
            v.put("cards",CardHistory.encode(t.optJSONObject("display_cards"),id,t.optInt("revision")));
            v.put("chapter_through",ReadingPolicy.chapterThrough(t));v.put("chapter_refs",encodeRefs(t));
            getWritableDatabase().insertOrThrow("turns",null,v);
        }
        void rewrite(String id,int rev,String prose,String editorial,JSONObject cards){
            ContentValues v=new ContentValues();v.put("prose",prose);v.put("editorial",editorial);if(cards!=null)v.put("cards",CardHistory.encode(cards,id,rev));
            getWritableDatabase().update("turns",v,"world=? AND rev=?",new String[]{id,Integer.toString(rev)});
        }
        void replaceCards(String id,int rev,JSONObject cards,JSONArray refs,int through){
            if(cards==null)return;ContentValues v=new ContentValues();v.put("cards",CardHistory.encode(cards,id,rev));
            if(through>=1&&through<=rev)v.put("chapter_through",through);
            if(refs!=null)v.put("chapter_refs",encodeRefs(obj("revision",rev,"display_cards",cards,"chapter_card_refs",refs)));
            getWritableDatabase().update("turns",v,"world=? AND rev=?",new String[]{id,Integer.toString(rev)});
        }
        ArrayList<JSONObject> read(String world,int through){
            ArrayList<JSONObject> page=new ArrayList<>();
            try(Cursor rows=getReadableDatabase().rawQuery(
                    "SELECT rev,player,prose,clock,outcome,editorial,cards,chapter_through,chapter_refs FROM turns WHERE world=? AND rev<=? ORDER BY rev DESC LIMIT "+(PAGE+1),
                    new String[]{world,Integer.toString(through)})){
                while(rows.moveToNext()){
                    int revision=rows.getInt(0);String packed=rows.getString(6);
                    JSONObject row=obj("revision",revision,"player",rows.getString(1),"text",rows.getString(2),"worldtime",rows.getInt(3),"outcome",rows.getString(4),"editorial",rows.getString(5));
                    JSONObject snapshot=CardHistory.decode(packed,world,revision);
                    if(snapshot!=null)try{row.put("display_cards",snapshot);}catch(JSONException ignored){}
                    else if(packed!=null&&!packed.isEmpty())try{row.put("cards_warning","此回合详情快照超出安全保存边界或校验失败，未伪造历史。");}catch(JSONException ignored){}
                    int chapter=rows.getInt(7);if(chapter>0&&chapter<=revision)try{row.put("chapter_through",chapter);}catch(JSONException ignored){}
                    String stored=rows.getString(8);
                    if(stored!=null&&!stored.isEmpty()){
                        try{
                            JSONArray refs=new JSONArray(stored);
                            ReadingPolicy.referenced(refs,CardGallery.parsed(snapshot,revision),null);
                            row.put("chapter_card_refs",refs);
                        }catch(JSONException|RuntimeException invalid){
                            try{row.put("chapter_card_refs",new JSONArray());row.put("cards_warning","历史卡片索引无法核验，未显示。");}catch(JSONException ignored){}
                        }
                    }
                    page.add(row);
                }
            }
            Collections.reverse(page);return page;
        }
    }
    // Only expand a known nearby actor at a sentence boundary, never rewrite player input.
    private String visibleText(JSONObject r){
        String value=r.optString("text");
        JSONArray people=r.optJSONArray("people");
        if(people!=null)for(int i=0;i<people.length();i++){
            JSONObject person=people.optJSONObject(i);
            String id=person.optString("id"),name=person.optString("name");
            if(!id.matches("[a-z]")||name.isEmpty())continue;
            value=value.replaceAll("(?m)(^|[。！？])"+id+"(?=向[^。！？\\n]+传授了)",
                    "$1"+java.util.regex.Matcher.quoteReplacement(name));
        }
        return value;
    }
    private String edition(JSONObject r){
        JSONObject e=r.optJSONObject("episode");if(e==null)return "";
        String status=e.optString("literary_status","factual"),reason=e.optString("literary_reason","");
        if(Arrays.asList("editorial","partial","reviewed","verified").contains(status)){
            String label="verified".equals(status)?"已通过有限规则校验":"reviewed".equals(status)?"经模型审核；以账本为准":"partial".equals(status)?"部分采纳并补回事实；世界账本为准":"程序筛选的小说表达；非新增世界事实";
            return "小说化表达 · "+e.optInt("length_chars")+" 字 · "+label+(e.optBoolean("stream_cancelled")?" · 已停止后续生成":e.optString("stream_status").equals("interrupted")?" · 流式中断":"")+(e.optString("length_warning").isEmpty()?"":"\n"+e.optString("length_warning"));
        }
        if(!"fallback".equals(status)||reason.isEmpty()||Arrays.asList("routine_short","auto_disabled","offline_no_provider").contains(reason))return "";
        return "保留事实正文 · "+a.literaryReason(reason);
    }
    private JSONObject turn(JSONObject r,String player){
        String detail=edition(r),decision=r.optString("decision_notice"),stage=PracticeGoalProtocol.recoveredNotice(r);
        if(!decision.isEmpty())detail+=(detail.isEmpty()?"":"\n")+decision;
        return obj("revision",r.optInt("revision"),"chapter_through",ReadingPolicy.chapterThrough(r),
                "chapter_card_refs",r.optJSONArray("chapter_card_refs"),"worldtime",r.optInt("worldtime"),
                "player",player,"text",visibleText(r),"editorial",detail,"display_cards",r.optJSONObject("display_cards"),"outcome",
                (!stage.isEmpty()?stage:!r.optString("plan_result").isEmpty()?r.optString("plan_result")+" · "+r.optString("outcome"):
                 "已知事件回顾".equals(r.optString("source"))&&"行动已结算".equals(r.optString("outcome"))?"已结算 · 以下为已知事件回顾":r.optString("outcome")));
    }
    // Runs on the serialized worker before switching the visible world.
    void load(JSONObject data) {
        String id=data.optString("id");
        int rev=data.optInt("revision");
        ArrayList<JSONObject> rows=new ArrayList<>();
        logFailed=false;
        try { rows=log.read(id,rev); } catch(SQLiteException e){logFailed=true;}
        boolean missed=rows.isEmpty()||rows.get(rows.size()-1).optInt("revision")!=rev;
        int chapter=ReadingPolicy.chapterThrough(data);
        boolean sameChapter=!rows.isEmpty()&&ReadingPolicy.chapterThrough(rows.get(rows.size()-1))==chapter;
        // System exchanges may advance the world revision without a new prose
        // chapter. Do not duplicate it or replace historical cards with today's.
        if(rows.isEmpty()||(missed&&!sameChapter&&!data.optString("text").isEmpty())){
            JSONObject entry=turn(data,data.optString("submission"));
            if(!logFailed)try{log.record(id,entry);}catch(SQLiteException e){logFailed=true;}
            rows.add(entry);
        } else if(!missed) {
            try{
                JSONObject last=rows.get(rows.size()-1);
                if(!data.optString("passage").isEmpty()){last.put("text",visibleText(data));last.put("editorial",edition(data));}
                JSONObject fresh=data.optJSONObject("display_cards");
                // Only the CURRENT exact revision may be recovered from
                // the server on upgrade; never backfill old history with today.
                if(fresh!=null&&fresh.optInt("revision")==rev){
                    last.put("display_cards",fresh);last.remove("cards_warning");
                    JSONArray refs=data.optJSONArray("chapter_card_refs");
                    if(refs!=null){
                        try{ReadingPolicy.referenced(refs,CardGallery.parsed(fresh,rev),null);last.put("chapter_card_refs",refs);}
                        catch(RuntimeException invalid){last.put("chapter_card_refs",new JSONArray());refs=new JSONArray();}
                    }
                    last.put("chapter_through",chapter);
                    if(!logFailed)try{log.replaceCards(id,rev,fresh,refs,chapter);}catch(SQLiteException e){logFailed=true;}
                }
            }catch(JSONException ignored){}
        }
        earlier=rows.size()>PAGE;
        turns.clear();turns.addAll(rows.subList(Math.max(0,rows.size()-PAGE),rows.size()));
    }
    void switchTo(String id){
        if(!id.equals(world)){
            remember();
            if(!world.isEmpty()){
                readerPositions.put(world,Math.max(0,offset));
                while(readerPositions.size()>24)readerPositions.remove(readerPositions.keySet().iterator().next());
            }
            draft="";question="";nativeNotice="";advisorOffset=0;offset=readerPositions.getOrDefault(id,0);advisorData=null;editorData=null;actionPending=null;advicePending=null;rewritePending=null;
            desk=0;
        }
        world=id;selected.clear();expanded=false;showChoices=true;multiMode=false;extraShown=0;planWarning="";input=null;
    }
    // Called only when this specific world has been closed/archived/tombstoned.
    // This is in-memory view disposal, not deletion of any stored rows.
    void forgetWorldView(String id){
        if(!id.equals(world))return;
        switchTo("");readerPositions.remove(id);turns.clear();prose.clear();
        earlier=false;ready=false;logFailed=false;jumpReader=false;jumpAdvisor=false;
        shownPending=null;pendingText=null;pendingLabel=null;
        transcript=null;actions=null;confirm=null;focus=null;
    }
    void updated(JSONObject data){
        if(!turns.isEmpty()&&!data.optString("passage").isEmpty()){
            JSONObject last=turns.get(turns.size()-1);
            if(last.optInt("revision")==data.optInt("revision")){
                try {last.put("text",visibleText(data));last.put("editorial",edition(data));} catch(JSONException ignored){}
            }
        }
        selected.clear();expanded=false;extraShown=0;multiMode=false;planWarning="";
    }
    boolean rewrite(JSONObject receipt,JSONObject data){
        if(!RewriteReceipt.canApply(world,receipt,data)){
            a.toast("未核验到当前章节的改写回执；没有修改历史正文。");return false;
        }
        int rev=receipt.optInt("target_revision"),storedRevision=rev;String prose=visibleText(data),status=edition(data);
        JSONObject current=data.optJSONObject("display_cards"),matched=null;
        for(int i=turns.size()-1;i>=0;i--){
            JSONObject t=turns.get(i);if(ReadingPolicy.chapterThrough(t)==rev||t.optInt("revision")==rev){matched=t;storedRevision=t.optInt("revision");break;}
        }
        if(matched==null){a.toast("正文已保存在世界档案，请重新打开存档读取；旧历史未修改。");return false;}
        final int destination=storedRevision;
        final JSONObject cards=current!=null&&current.optInt("revision")==destination?current:null;
        if(matched!=null)try{matched.put("text",prose).put("editorial",status);if(cards!=null)matched.put("display_cards",cards);}catch(JSONException ignored){}
        final String id=world;
        a.worker.execute(()->{try{log.rewrite(id,destination,prose,status,cards);}catch(SQLiteException ignored){}});
        // Rewriting presentation never forces the reader to the latest paragraph.
        return true;
    }
    void restore(Bundle state){
        world=state.getString("world","");desk=Math.max(0,Math.min(2,state.getInt("author_section",0)));
        draft=state.getString("input","");question=state.getString("question","");
        offset=Math.max(0,state.getInt("reader_scroll",0));advisorOffset=Math.max(0,state.getInt("advisor_scroll",0));
    }
    void save(Bundle state){
        remember();
        state.putInt("author_section",desk);
        state.putString("input",draft);state.putString("question",question);
        state.putInt("reader_scroll",Math.max(offset,0));state.putInt("advisor_scroll",Math.max(advisorOffset,0));
    }
    void remember(){
        if(input==null)return;
        if("advisor".equals(inputChannel)){
            question=input.getText().toString();advisorOffset=a.scroll.getScrollY();
        }else{
            draft=input.getText().toString();offset=a.scroll.getScrollY();
        }
        input=null;
    }
    void render()throws Exception {
        prose.clear();
        transcript=a.col();a.body.addView(transcript);
        drawTurns();
        actions=a.col();a.body.addView(actions);
        confirm=a.col(); // Plan controls stay in the scrolling reading surface, never a permanent dock.
        compose(false);
        options();
        jumpReader=false;
        // New world or opening starts at zero; navigation and generation retain the user's previous scroll.
        restoreOffset(Math.max(0,offset));
    }
    private void restoreOffset(int y){
        ScrollView parent=a.scroll;
        parent.post(()->{if(parent==a.scroll)parent.scrollTo(0,Math.max(0,y));});
    }
    // Sending is an explicit navigation gesture: reveal the start of the
    // newly submitted turn once, not its end. Streaming never moves the viewport.
    private void revealSubmittedTurn(View anchor,String page){
        if(anchor==null)return;
        final ScrollView viewport=a.scroll;
        final String scopedWorld=world;
        viewport.post(()->{
            if(viewport!=a.scroll||!page.equals(a.page)||!scopedWorld.equals(world)
                    ||!anchor.isAttachedToWindow()||a.isFinishing()||a.isDestroyed())return;
            int[] top=new int[2],window=new int[2];
            anchor.getLocationInWindow(top);viewport.getLocationInWindow(window);
            int y=viewport.getScrollY()+top[1]-window[1]-a.dp(8);
            viewport.scrollTo(0,Math.max(0,y));
        });
    }
    private void drawTurns() {
        transcript.removeAllViews();prose.clear();shownPending=null;pendingText=null;pendingLabel=null;
        ImportedSceneUi.header(a,transcript);
        if(earlier)a.margin(transcript,smallLink("阅读更早的剧情",a.MUTED,this::older),2,7);
        if(logFailed)transcript.addView(a.text("本机历史暂时不可用，可从世界档案查看已知事件。",13,a.WARNING));
        ArrayList<JSONObject> cards=systemItems();int next=0;
        Map<String,String> resourceNames=ReaderLine.shopNames(a.view,world);
        JSONObject map=a.view==null||!world.equals(a.view.optString("id"))?null:a.view.optJSONObject("card_refs");
        HashSet<String> shownSystemRefs=new HashSet<>();
        if(map!=null)for(JSONObject system:cards){String ref=map.optString(system.optString("id"));if(!ref.isEmpty())shownSystemRefs.add(ref);}
        int lastChapter=-1;String lastText="";
        for(JSONObject t:turns){
            int chapter=ReadingPolicy.chapterThrough(t);String words=t.optString("player");
            boolean duplicate=words.isEmpty()&&(chapter==lastChapter||(!lastText.isEmpty()&&lastText.equals(t.optString("text"))));
            if(!duplicate){append(t);lastChapter=chapter;lastText=t.optString("text");}
            int revision=t.optInt("revision"),systemEnd=next;JSONObject snapshot=t.optJSONObject("display_cards");
            while(systemEnd<cards.size()&&cards.get(systemEnd).optInt("seq")<=revision)systemEnd++;
            int availableSlots=Math.max(0,2-(systemEnd-next));
            if(snapshot!=null){
                try{
                    List<WorldDetailCard> now=CardGallery.parsed(snapshot,revision);
                    // Exact chapter events only, never expand the snapshot into a gallery.
                    List<WorldDetailCard> picks=ReadingPolicy.referenced(t.optJSONArray("chapter_card_refs"),now,shownSystemRefs);
                    int shown=0;
                    if(!duplicate)for(WorldDetailCard card:picks){
                        if(shown>=availableSlots)break;
                        if(!ReadingPolicy.readerEvent(card))continue;
                        String label=CardRenderer.displayName(card.title);
                        if(card.status==WorldDetailCard.Status.KNOWN)label="已掌握 · "+label;
                        else if(card.status==WorldDetailCard.Status.HELD)label="已获得 · "+label;
                        else label=card.kind.label+" · "+label;
                        // Details stay in the separate archive even when this row is tapped.
                        a.margin(transcript,smallLink(label,a.ACCENT,()->a.screen("panel")),1,2);
                        shown++;
                    }
                }catch(RuntimeException ignored){/* invalid/legacy refs are not presented */}
            }
            renderSystemSlice(cards,next,systemEnd,resourceNames);next=systemEnd;
        }
        renderSystemSlice(cards,next,cards.size(),resourceNames);
        if(a.view!=null&&world.equals(a.view.optString("id"))){
            JSONArray notices=a.view.optJSONArray("settlement_notices");
            java.util.HashSet<String> seen=new java.util.HashSet<>();int shown=0;long rev=a.view.optLong("revision");
            if(notices!=null)for(int i=0;i<notices.length()&&shown<4;i++){
                JSONObject n=notices.optJSONObject(i);if(n==null)continue;
                String ref=n.optString("ref"),kind=n.optString("kind"),state=n.optString("status");
                String title=n.optString("title"),text=n.optString("text");
                boolean valid=("gift".equals(kind)&&java.util.Arrays.asList("pending","accepted","rejected","cancelled").contains(state))
                    ||("gift_return".equals(kind)&&"returned".equals(state))
                    ||("configuration".equals(kind)&&"configured".equals(state))
                    ||("disciple".equals(kind)&&java.util.Arrays.asList("pending","accepted","rejected","cancelled","ended").contains(state))
                    ||("disciple_reward".equals(kind)&&"rewarded".equals(state))
                    ||("disciple_feedback".equals(kind)&&"credited".equals(state))
                    ||("domain_training".equals(kind)&&java.util.Arrays.asList("training_started","training_completed","training_interrupted").contains(state))
                    ||("organization_migration".equals(kind)&&"registered".equals(state));
                boolean realReward=java.util.Arrays.asList("returned","rewarded","credited").contains(state);
                if(!valid||!ref.matches("E[1-9][0-9]*\\.[1-9][0-9]*")||n.optLong("revision")<=0||n.optLong("revision")>rev
                    ||n.optBoolean("reward")!=realReward||title.isEmpty()||title.length()>100||text.isEmpty()||text.length()>600||!seen.add(ref))continue;
                ReaderLine.add(a,transcript,title,()->a.text(text,14,a.MUTED));shown++;
            }
        }
        if(actionPending!=null){
            LinearLayout waiting=a.col();transcript.addView(waiting);focus=waiting;
            pendingBubble(waiting,actionPending,!actionPending.nativeDraft);
            if(!actionPending.active){
                if(actionPending.nativeDraft)
                    a.margin(waiting,smallLink("核对世界，不重复发送",a.ACCENT,()->checkAction(false)),2,6);
                else if(actionPending.args.has("practice_goal_token"))
                    a.margin(waiting,smallLink("刷新世界，重新预览阶段",a.ACCENT,()->checkAction(false)),2,6);
                else{
                    a.margin(waiting,smallLink(a.useApi?"核对后重试（可能再次计费）":"核对后重试",a.ACCENT,()->checkAction(true)),2,1);
                    a.margin(waiting,smallLink("刷新世界，不重试",a.MUTED,()->checkAction(false)),1,6);
                }
            }
        }
        if(rewritePending!=null){LinearLayout waiting=a.col();transcript.addView(waiting);focus=waiting;pendingBubble(waiting,rewritePending,false);}
    }
    private void renderSystemSlice(ArrayList<JSONObject> items,int start,int end,Map<String,String> names){
        ArrayList<Integer> selectedRows=new ArrayList<>();
        // Recent actual changes are more meaningful than an old starter receipt.
        for(int i=end-1;i>=start&&selectedRows.size()<2;i--)
            if("receipt".equals(items.get(i).optString("kind")))selectedRows.add(i);
        for(int i=end-1;i>=start&&selectedRows.size()<2;i--)
            if(!"receipt".equals(items.get(i).optString("kind")))selectedRows.add(i);
        Collections.sort(selectedRows);
        for(int i:selectedRows)systemBubble(items.get(i),names);
        if(end-start>selectedRows.size())a.margin(transcript,smallLink("更多系统记录",a.MUTED,()->a.screen("system")),1,2);
    }
    private ArrayList<JSONObject> systemItems(){
        ArrayList<JSONObject> list=new ArrayList<>();
        if(a.view==null||!world.equals(a.view.optString("id"))||!a.systemEnabled())return list;
        JSONObject dto=a.view.optJSONObject("system_cards");if(dto==null||dto.optInt("revision")!=a.view.optInt("revision"))return list;
        JSONArray cards=dto.optJSONArray("cards"),events=dto.optJSONArray("events");
        int earliest=turns.isEmpty()?a.view.optInt("revision"):turns.get(0).optInt("revision"),readyCount=0;
        if(cards!=null)for(int i=0;i<cards.length()&&readyCount<2;i++){
            JSONObject c=cards.optJSONObject(i);
            if(c!=null&&(!earlier||c.optInt("seq")>=earliest)&&!c.optBoolean("claimed")&&c.optBoolean("available")&&"claim".equals(c.optString("operation"))){
                list.add(c);readyCount++;
            }
        }
        if(events!=null){
            int start=Math.max(0,events.length()-40);
            for(int i=start;i<events.length();i++){JSONObject e=events.optJSONObject(i);if(e!=null&&"receipt".equals(e.optString("kind"))&&(!earlier||e.optInt("seq")>=earliest))list.add(e);}
        }
        // Stable sequence positioning. Card snapshot and real receipts are not new chat turns.
        list.sort(Comparator.comparingInt(x->x.optInt("seq")));
        return list;
    }
    private void systemBubble(JSONObject c,Map<String,String> names){
        boolean receipt="receipt".equals(c.optString("kind"));
        String title=c.optString("title").trim();
        String summary=receipt?ReaderLine.receipt(c,names):title+" · 可领取";
        if(summary.isEmpty())return;
        final String id=world,item=c.optString("item");final int rev=a.view.optInt("revision");
        ReaderLine.add(a,transcript,summary,()->{
            boolean claim=!receipt&&c.optBoolean("available")&&"claim".equals(c.optString("operation"));
            LinearLayout detail=a.col();
            detail.addView(a.label(title,15,a.TEXT));
            // Show a confirmed claim's description only; receipts already show
            // actual deltas. Technical/raw card fields belong in the archive.
            if(claim){
                String text=c.optString("text");
                if(!text.isEmpty())a.margin(detail,a.text(text,14,a.MUTED),4,4);
                if(!c.optString("reward_text").isEmpty())detail.addView(a.text(c.optString("reward_text"),14,a.MUTED));
                a.margin(detail,a.btn("领取奖励",()->claimSystem(id,item,rev)),5,0);
            }
            return detail;
        });
    }
    private void claimSystem(String id,String item,int rev){
        if(a.busy||!id.equals(a.current)||a.view==null||rev!=a.view.optInt("revision")||!a.systemEnabled()){a.toast("世界已经变化，请刷新任务。");return;}
        a.req(obj("op","system","id",id,"revision",rev,"request",UUID.randomUUID().toString(),"operation","claim","item",item),r->{
            if(!id.equals(r.optString("id")))throw new IllegalStateException("响应世界不一致");
            a.view=r;updated(r);jumpReader=true;a.screen("reader");a.toast("已领取奖励");
        });
    }
    private void older() {
        int before=turns.get(0).optInt("revision")-1;
        a.runJob("正在读取对话…",()->obj("rows",new JSONArray(log.read(world,before))),r->{
            int from=a.scroll.getScrollY(),height=transcript.getHeight();
            JSONArray items=r.getJSONArray("rows");
            earlier=items.length()>PAGE;
            for(int i=items.length()-1;i>=(earlier?1:0);i--)turns.add(0,items.getJSONObject(i));
            drawTurns();
            a.scroll.post(()->a.scroll.scrollTo(0,from+transcript.getHeight()-height));
        },null);
    }
    private void player(LinearLayout parent,String words) {
        if(words.isEmpty())return;
        LinearLayout end=a.row();end.setGravity(Gravity.END);
        end.setPadding(a.dp(38),0,0,0);
        TextView t=a.text(words,16,a.TEXT);t.setTextIsSelectable(true);
        if("advisor".equals(a.page)){
            t.setBackground(a.bg(a.TINT,10));a.pad(t,13,9);
        }else{
            t.setTextColor(a.ACCENT);t.setGravity(Gravity.END);t.setTextSize(15);
            t.setCompoundDrawablesWithIntrinsicBounds(null,null,new Marks("story",a.MUTED,a.dp(17)),null);
            t.setCompoundDrawablePadding(a.dp(8));a.pad(t,1,5);
        }
        end.addView(t,-2,-2);a.margin(parent,end,16,10);
    }
    private TextView smallLink(String label,int color,Runnable action){
        TextView link=a.text(label,13,color);link.setGravity(Gravity.CENTER_VERTICAL);a.pad(link,4,7);
        link.setMinHeight(a.dp(40));link.setBackground(a.ripple(Color.TRANSPARENT,8));a.click(link,action);return link;
    }
    private void passage(LinearLayout parent,String text) {
        for(String block:ReadingPolicy.blocks(text)){
            TextView v=a.text(block,a.readSize,a.TEXT);v.setLineSpacing(0,a.readingScale());
            v.setTextIsSelectable(true);v.setBreakStrategy(Layout.BREAK_STRATEGY_SIMPLE);
            a.margin(parent,v,0,11);prose.add(v);
        }
    }
    private void append(JSONObject t) {
        LinearLayout entry=a.col();transcript.addView(entry);focus=entry;
        player(entry,t.optString("player"));
        passage(entry,t.optString("text"));
        String outcome=t.optString("outcome"),editorial=t.optString("editorial");
        String notice=ReadingPolicy.failureNotice(outcome,editorial);
        if(!notice.isEmpty())a.margin(entry,a.text(notice,12,notice.startsWith(PracticeGoalProtocol.NOTICE_PREFIX)?a.MUTED:a.WARNING),2,8);
    }
    void restyle(){
        for(TextView p:prose){p.setTextSize(ReadingPolicy.fontSize(a.readSize));p.setLineSpacing(0,a.readingScale());}
    }
    /** Invoked only by an explicit reader tap (toolbar or active narrative tab). */
    void latest(){
        ScrollView viewport=a.scroll;
        if(viewport!=null)viewport.post(()->{if(viewport==a.scroll)viewport.fullScroll(View.FOCUS_DOWN);});
    }
    private String letter(int index){return index<26?String.valueOf((char)('A'+index)):Integer.toString(index+1);}
    // Render or reopen a chapter without moving the reading position.
    private void options() throws JSONException {options(-1);}
    private void options(int reveal) throws JSONException {
        actions.removeAllViews();confirm.removeAllViews();
        if(actionPending!=null||rewritePending!=null||a.busy)return;
        JSONArray items=a.view.optJSONArray("actions");if(items==null)items=new JSONArray();
        SceneMenu menu=new SceneMenu(items,a.view);
        boolean quiet=menu.primary==0&&!menu.order.isEmpty()&&selected.isEmpty()&&extraShown==0;
        LinearLayout tools=a.row();
        JSONObject continuation=a.view.optJSONObject("portable_continuation");
        if(continuation==null||!continuation.optBoolean("can_continue_import")){
            tools.addView(smallLink("重写",a.MUTED,a.panels::literary),-2,-2);
            tools.addView(a.space(12));
        }
        tools.addView(new View(a),new LinearLayout.LayoutParams(0,1,1));
        if(quiet){
            tools.addView(smallLink("全部行动",a.ACCENT,()->{
                showChoices=true;extraShown=5;refreshOptions(0);
            }),-2,-2);
            tools.addView(a.space(12));
        }
        tools.addView(smallLink("世界档案",a.MUTED,()->a.screen("panel")),-2,-2);
        a.margin(actions,tools,2,5);a.line(actions);
        ImportedSceneUi.suggestions(a,actions,this::fillImportedChoice);
        String practiceEntry=PracticeGoalFlow.entryLabel(a);
        if(!practiceEntry.isEmpty())
            a.margin(actions,smallLink(practiceEntry,a.ACCENT,()->PracticeGoalFlow.open(a,this::practiceAllowed,this::startPracticeGoal)),1,2);
        if(items.length()==0)return;
        if(quiet)return;
        if(!showChoices&&selected.isEmpty()){
            a.margin(actions,smallLink("显示行动建议",a.ACCENT,()->{showChoices=true;refreshOptions(0);}),2,1);return;
        }
        LinearLayout head=a.row();
        a.flex(head,a.label(menu.primary==0?"全部行动":"下一步",16,a.TEXT));
        head.addView(smallLink(multiMode?"退出多选":"多选",a.MUTED,()->{
            multiMode=!multiMode;selected.clear();planWarning="";refreshOptions();
        }),-2,-2);
        head.addView(a.space(8));
        head.addView(smallLink("收起",a.MUTED,()->{
            selected.clear();multiMode=false;planWarning="";extraShown=0;showChoices=false;refreshOptions();
        }),-2,-2);a.margin(actions,head,4,1);
        int suggested=menu.primary;
        int shown=Math.min(menu.order.size(),suggested+extraShown);
        for(int position=0;position<shown;position++){
            final int i=menu.order.get(position);
            final int index=i;JSONObject item=items.getJSONObject(i);
            boolean on=selected.containsKey(i);boolean risky=ReadingPolicy.needsConfirmation(item);
            LinearLayout row=a.row();a.pad(row,2,6);row.setMinimumHeight(a.dp(48));
            row.setBackground(a.ripple(on?a.TINT:Color.TRANSPARENT,9));
            TextView mark=a.label(letter(position)+".",14,on?a.ACCENT:a.MUTED);
            mark.setGravity(Gravity.TOP|Gravity.CENTER_HORIZONTAL);row.addView(mark,a.dp(28),-2);
            LinearLayout copy=a.col();
            copy.addView(a.text(item.optString("label"),15,a.TEXT));
            JSONObject act=item.optJSONObject("action");
            if(act!=null&&"say".equals(act.optString("kind"))&&!act.optString("text").isEmpty())
                a.margin(copy,a.text("「"+act.optString("text")+"」",13,a.MUTED),2,0);
            String charge=item.optString("charge");
            if(item.optString("label").replace(" ","").contains(charge.replace(" ","")))charge="";
            if(!charge.isEmpty()||risky)a.margin(copy,a.text((charge.isEmpty()?"":charge)+(risky?(charge.isEmpty()?"":" · ")+"需确认":""),12,risky?a.WARNING:a.MUTED),2,0);
            a.flex(row,copy);
            if(multiMode){
                TextView order=a.text(on?String.valueOf(new ArrayList<>(selected.keySet()).indexOf(i)+1):"",13,on?a.ON_ACCENT:a.MUTED);
                order.setGravity(Gravity.CENTER);GradientDrawable dot=a.bg(on?a.ACCENT:Color.TRANSPARENT,10);
                if(!on)dot.setStroke(Math.max(1,a.dp(1)),a.CONTROL_EDGE);
                order.setBackground(dot);row.addView(a.space(6));row.addView(order,a.dp(21),a.dp(21));
            }
            row.setSelected(on);
            row.setContentDescription(letter(position)+"，"+item.optString("label")+(risky?"，需确认":"")+(multiMode?(on?"，已选":"，未选"):"，执行"));
            a.click(row,()->{
                if(!multiMode){chooseSingle(item,index,false);return;}
                if(on)selected.remove(index);
                else{
                    String conflict=SceneMenu.conflict(selected.values(),item);
                    if(!conflict.isEmpty()){a.toast(conflict);return;}
                    selected.put(index,item);
                }
                planWarning="";refreshOptions();
            });
            if(position==reveal){
                // The old reading position may be at the bottom of the
                // footer. Reveal only the first row the reader just opened.
                final int ticket=optionsEpoch;
                row.addOnLayoutChangeListener(new View.OnLayoutChangeListener(){
                    public void onLayoutChange(View v,int l,int t,int r,int b,int ol,int ot,int or,int ob){
                        v.removeOnLayoutChangeListener(this);
                        v.post(()->{
                            if(ticket==optionsEpoch&&v.isAttachedToWindow()&&"reader".equals(a.page))
                                v.requestRectangleOnScreen(new android.graphics.Rect(0,0,v.getWidth(),v.getHeight()),true);
                        });
                    }
                });
            }
            a.margin(actions,row,1,1);
            if(position<shown-1)a.line(actions);
        }
        if(menu.order.size()>shown){
            a.margin(actions,smallLink("更多行动",a.MUTED,()->{extraShown+=5;refreshOptions(shown);}),2,1);
        }
        if(suggested>0&&extraShown>0&&menu.order.subList(0,suggested).containsAll(selected.keySet())){
            a.margin(actions,smallLink("收起更多行动",a.MUTED,()->{extraShown=0;refreshOptions();}),2,1);
        }
        if(!planWarning.isEmpty())a.margin(actions,a.text(planWarning,13,a.WARNING),4,3);
        if(multiMode&&!selected.isEmpty()){
            LinearLayout buttons=a.row();a.pad(buttons,4,3);
            a.flex(buttons,a.text("已选 "+selected.size()+" 项",13,a.MUTED));
            buttons.addView(smallLink("清空",a.MUTED,()->{selected.clear();planWarning="";refreshOptions();}),-2,-2);
            buttons.addView(a.primary("执行 "+selected.size()+" 项",this::confirmPlan),-2,-2);
            confirm.addView(buttons);a.margin(actions,confirm,3,1);
        }
    }
    private void fillImportedChoice(String words){
        if(input==null||a.busy||chatPending()||!selected.isEmpty()){
            a.toast("请先核对当前输入或行动计划。");return;
        }
        String old=input.getText().toString();
        if(!old.trim().isEmpty()&&!old.equals(words)){
            a.toast("输入框还有未发送的文字，请先处理。");return;
        }
        input.setText(words);input.setSelection(input.length());
        a.toast("已填写原档待选，发送后按当前场景核对。");
    }
    private int optionsEpoch=0;
    private void refreshOptions(){refreshOptions(-1);}
    private void refreshOptions(int reveal){
        final android.widget.ScrollView viewport=a.scroll;
        final LinearLayout section=actions;
        final int position=viewport==null?0:viewport.getScrollY();
        final String scopedWorld=world;
        final int ticket=++optionsEpoch;
        try{
            options(reveal);
            if(reveal<0&&viewport!=null)viewport.post(()->{
                if(ticket==optionsEpoch&&viewport==a.scroll&&section==actions&&scopedWorld.equals(world)
                        &&"reader".equals(a.page)&&viewport.isAttachedToWindow()&&!a.isFinishing()&&!a.isDestroyed()
                        &&actionPending==null&&rewritePending==null)viewport.scrollTo(0,position);
            });
        }catch(JSONException e){a.problem("当前行动列表无法读取，请重新打开存档。");}
    }
    private JSONObject sceneArgs(JSONObject item,int index){
        return item.has("id")?obj("scene_choice_id",item.optString("id")):obj("choice",index);
    }
    private String confirmationLine(JSONObject item){
        StringBuilder line=new StringBuilder(item.optString("display",item.optString("label")));
        String detail=item.optString("detail"),charge=item.optString("charge");
        if(!detail.isEmpty())line.append("\n").append(detail);
        if(!charge.isEmpty())line.append("\n").append(charge);
        return line.toString();
    }
    private void chooseSingle(JSONObject item,int index,boolean typed){
        if(a.busy||a.view==null)return;
        final int current=a.view.optInt("revision");final String id=world;
        JSONObject args=sceneArgs(item,index);
        Runnable send=()->{
            if(a.busy||a.view==null||current!=a.view.optInt("revision")||!id.equals(world)){a.toast("场景已变化，请重新选择");return;}
            if(multiMode){selected.clear();multiMode=false;planWarning="";}
            submit(args,item.optString("label"),typed,null);
        };
        if(ReadingPolicy.needsConfirmation(item)){
            ReadingActionSheet.confirm(a,"确认这项行动",Collections.singletonList(confirmationLine(item)),
                "请核对这项行动的条件与消耗。","执行行动",()->{
                    try{args.put("confirmed",true);}catch(JSONException ignored){}
                    send.run();
                });
        }else send.run();
    }
    private void confirmPlan(){
        if(a.busy||selected.isEmpty()||a.view==null)return;
        if(selected.size()==1){
            Map.Entry<Integer,JSONObject> single=selected.entrySet().iterator().next();
            chooseSingle(single.getValue(),single.getKey(),false);return;
        }
        final ArrayList<JSONObject> chosen=new ArrayList<>(selected.values());
        final int rev=a.view.optInt("revision");final String id=world;
        JSONArray ids=new JSONArray();
        for(JSONObject item:chosen){
            if(item.optString("id").isEmpty()){planWarning="行动版本无法验证，请刷新后再选择。";refreshOptions();return;}
            ids.put(item.optString("id"));
        }
        a.req(obj("op","scene_plan_preview","id",id,"revision",rev,"choice_ids",ids),r->{
            if(!id.equals(world)||a.view==null||a.view.optInt("revision")!=rev||r.optInt("revision")!=rev
                    ||!"tw.scene-plan/1".equals(r.optString("schema"))){planWarning="场景已变化，未执行计划。";refreshOptions();return;}
            if(!r.optBoolean("ok")){
                JSONArray conflicts=r.optJSONArray("conflicts");ArrayList<String> why=new ArrayList<>();
                if(conflicts!=null)for(int i=0;i<Math.min(8,conflicts.length());i++){
                    JSONObject conflict=conflicts.optJSONObject(i);if(conflict!=null&&!conflict.optString("message").isEmpty())why.add(conflict.optString("message"));
                }
                planWarning=why.isEmpty()?"行动计划存在冲突，请调整已选项。":TextUtils.join("\n",why);
                refreshOptions();return;
            }
            JSONArray steps=r.optJSONArray("steps");String token=r.optString("plan_token");
            if(steps==null||steps.length()!=chosen.size()||token.isEmpty()){
                planWarning="计划没有取得可验证令牌，未执行。";refreshOptions();return;
            }
            ArrayList<JSONObject> approved=new ArrayList<>();ArrayList<String> lines=new ArrayList<>();
            for(int i=0;i<steps.length();i++){
                JSONObject step=steps.optJSONObject(i);
                if(step==null||step.optInt("step")!=i+1||!step.optString("id").equals(chosen.get(i).optString("id"))
                        ||!ReadingPolicy.sameTerms(chosen.get(i),step)){
                    planWarning="预检行动与已选择项不一致，未执行。";refreshOptions();return;
                }
                JSONObject displayStep=new JSONObject(step.toString());
                // Current visible display charge comes from the same guarded
                // snapshot; the server guard includes the authoritative detail.
                if(!displayStep.has("charge")&&chosen.get(i).has("charge"))displayStep.put("charge",chosen.get(i).optString("charge"));
                approved.add(displayStep);lines.add((i+1)+". "+confirmationLine(displayStep));
            }
            ReadingActionSheet.confirm(a,"确认 "+approved.size()+" 项行动",lines,
                    "将按顺序行动。场景或条件变化、行动失败或手动停止时，剩余计划暂停。",
                    "执行计划",()->{if(a.view==null||a.view.optInt("revision")!=rev||!id.equals(world)){a.toast("场景已变化，未执行");return;}
                Plan plan=new Plan(approved,token);selected.clear();multiMode=false;planWarning="";refreshOptions();advance(plan);
            });
        });
    }
    private void advance(Plan plan){
        if(plan.queue.isEmpty())return;
        JSONObject wanted=plan.queue.removeFirst();
        JSONArray now=a.view.optJSONArray("actions");
        if(now!=null)for(int i=0;i<now.length();i++){
            JSONObject item=now.optJSONObject(i);
            // The stable guard/action/terms must still match; use a fresh ID, never an old index.
            if(ReadingPolicy.sameTerms(wanted,item)){
                JSONObject args=sceneArgs(item,i);submit(args,wanted.optString("label"),false,plan);return;
            }
        }
        a.toast("场景已变化，剩余行动已停止。已完成的回合仍保留。");
    }
    private boolean practiceAllowed(){
        if(a.busy||a.view==null||!"reader".equals(a.page)||!world.equals(a.current)||actionPending!=null||rewritePending!=null)return false;
        if(multiMode||!selected.isEmpty()){a.toast("阶段目标是独立行动，请先退出多选或清空行动计划。");return false;}
        String unsent=input!=null&&"reader".equals(inputChannel)?input.getText().toString():draft;
        if(unsent!=null&&!unsent.trim().isEmpty()){a.toast("请先处理输入框尚未发送的行动。");return false;}
        return true;
    }
    private void startPracticeGoal(PracticeGoalProtocol.Preview goal){
        if(!practiceAllowed()||goal==null||!goal.matches(a.view,world))return;
        try{submit(goal.authorize(a.view,world),(goal.goal.paid?"继续已付修习：":"修习至阶段：")+goal.goal.label+"（"+goal.goal.target+"）",false,null,goal);}
        catch(RuntimeException invalid){a.toast("阶段条件已变化，请重新预览。");}
    }
    private void submit(JSONObject args,String words,boolean typed,Plan plan){submit(args,words,typed,plan,null);}
    private void submit(JSONObject args,String words,boolean typed,Plan plan,PracticeGoalProtocol.Preview goal) {
        if(a.busy||a.view==null||args.has("practice_goal_token")!=(goal!=null))return;
        if(goal!=null&&(typed||plan!=null||args.length()!=2||!Boolean.TRUE.equals(args.opt("confirmed"))
            ||goal.revision!=a.view.optInt("revision")||!world.equals(goal.world)))return;
        final int revision=a.view.optInt("revision");String startingPlace=a.panels.location();
        final String bubble=plan==null?words:plan.submitted==0?plan.display:"";
        final int ordinal=plan==null?1:++plan.submitted;
        // Keep only the original user action in retry state. The API Key is
        // attached to a separate, transient request, never logged or retained.
        final JSONObject request;
        try{request=new JSONObject(args.toString());request.put("op","act").put("id",world).put("revision",revision).put("online",a.useApi).put("display_words",bubble);
            if(plan!=null)request.put("plan_token",plan.token).put("plan_index",ordinal-1).put("confirmed",true);
            if(a.useApi&&!a.online(request))return;}
        catch(JSONException e){a.problem("请检查行动内容。");return;}
        final Pending pending=streamPending(new Pending(words,args,revision,0));pending.bubble=bubble;pending.phase="正在结算行动…";actionPending=pending;
        if(typed&&input!=null&&"reader".equals(inputChannel)){input.setText("");draft="";}
        int position=a.scroll==null?Math.max(0,offset):a.scroll.getScrollY();
        a.hideKeyboard();drawTurns();refreshOptions();restoreOffset(position);
        revealSubmittedTurn(focus,"reader");
        final String save=world;
        a.runStreamJob("正在结算行动…",pending.session,()->{
            JSONObject r=PythonBridge.invoke(a.getApplicationContext(),request,pending.session);
            if(!save.equals(r.optString("id")))throw new IllegalStateException("响应世界与请求不一致，请核对已结算进度。");
            if(r.getInt("revision")<=revision)throw new IllegalStateException("本次未推进，请核对世界状态。");
            if(goal!=null)goal.verifyResponse(r);
            if(plan!=null&&plan.total>1){
                r.put("plan_result","行动 "+ordinal+"/"+plan.total+" · "+words+(pending.stopped()?" · 已停止后续生成":""));
            }
            try{log.record(save,turn(r,bubble));}catch(SQLiteException e){logFailed=true;}
            return r;
        },r->{
            actionPending=null;a.view=r;expanded=false;showChoices=true;selected.clear();multiMode=false;extraShown=0;planWarning="";
            turns.add(turn(r,bubble));if(turns.size()>PAGE*2){turns.subList(0,turns.size()-PAGE).clear();earlier=true;}
            jumpReader=true;boolean onReader="reader".equals(a.page);redrawGame();
            JSONObject advance=r.optJSONObject("advance");
            boolean ok=advance!=null?advance.optBoolean("committed"):r.optString("outcome").startsWith("行动已结算");
            if(ok&&plan!=null&&!plan.queue.isEmpty()){
                if(pending.stopped()||!onReader||!r.optBoolean("plan_continue",false)||!startingPlace.equals(a.panels.location()))
                    a.toast(r.optString("plan_stop").isEmpty()?"已暂停剩余行动；已完成的回合保留。":r.optString("plan_stop"));
                else advance(plan);
            }else if(logFailed)a.toast("行动已结算，但本机对话记录保存失败");
        },msg->{pending.active=false;pending.error=msg+(plan!=null&&!plan.queue.isEmpty()?"；后续行动已停止。":"");jumpReader=true;redrawGame();});
    }
    private void submitNative(String words,NativeIntentProtocol.Result preview){
        if(a.busy||a.view==null||actionPending!=null||!selected.isEmpty()||
                !world.equals(a.current)||!"reader".equals(a.page)||!NativeIntentProtocol.enabled(a.view))return;
        final int revision=a.view.optInt("revision");final String save=world;
        final String bubble=preview==null?words:words+"\n→ "+preview.display;
        final JSONObject request;
        if(preview==null){
            request=obj("op","act","id",save,"revision",revision,"intent",words,"display_words",bubble);
            if(!a.online(request))return;
        }else{
            if(!preview.matches(a.view,world)){a.toast("场景已变化，请重新输入行动。");return;}
            // No a.online() here. The exact token settles offline, once.
            request=preview.confirmRequest(a.view,world,bubble);
        }
        nativeNotice="";draft=words;
        final Pending p=streamPending(new Pending(words,obj("intent",words),revision,0));
        p.nativeDraft=true;p.bubble=bubble;p.phase=preview==null?"正在理解行动…":"正在核对已确认的行动…";actionPending=p;
        a.hideKeyboard();
        // Until a revision actually commits, retain the draft and the
        // unchanged chapter. Do not add a player bubble or reveal a turn.
        a.runStreamJob(p.phase,p.session,()->{
            JSONObject r=PythonBridge.invoke(a.getApplicationContext(),request,p.session);
            NativeIntentProtocol.Result result=new NativeIntentProtocol.Result(r,save,revision);
            if(preview!=null&&!result.committed)throw new IllegalStateException("确认结果未结算，请核对世界。");
            if(result.committed)try{log.record(save,turn(r,bubble));}catch(SQLiteException e){logFailed=true;}
            return r;
        },r->{
            NativeIntentProtocol.Result result=new NativeIntentProtocol.Result(r,save,revision);
            actionPending=null;
            if(!result.committed){
                // These responses are proposals or clarification, not read
                // updates. Never assign a.view, append prose, or clear input.
                nativeNotice=p.stopped()?"已停止，世界未推进。":result.confirmation?"尚未执行。可确认，或修改输入后再发。":result.notice();
                redrawGame();
                if(result.confirmation&&!p.stopped()&&preview==null&&"reader".equals(a.page)&&result.matches(a.view,world)){
                    ReadingActionSheet.confirm(a,"确认解析出的行动",Collections.singletonList(result.display),
                        result.riskNotice()+"\n确认后只结算，不再请求模型；取消不会推进世界。","确认执行",()->submitNative(words,result));
                }else if(!nativeNotice.isEmpty())a.toast(nativeNotice);
                return;
            }
            nativeNotice="";
            // The submitter may have edited a different draft while waiting;
            // only clear the exact submitted text.
            if(input!=null&&"reader".equals(inputChannel)&&input.getText().toString().trim().equals(words))input.setText("");
            if(draft.trim().equals(words))draft="";
            a.view=r;expanded=false;showChoices=true;selected.clear();multiMode=false;extraShown=0;planWarning="";
            turns.add(turn(r,bubble));if(turns.size()>PAGE*2){turns.subList(0,turns.size()-PAGE).clear();earlier=true;}
            redrawGame();
            if(logFailed)a.toast("行动已结算，但本机对话记录保存失败");
        },msg->{
            // Failure may be a dropped response after settlement; reconcile
            // by reading the world. Never repeat paid inference or token.
            p.active=false;p.error=msg;nativeNotice="行动结果未确认；请先核对世界。";redrawGame();
        });
    }

    private void checkAction(boolean retry){
        Pending p=actionPending;if(p==null||p.active||a.busy)return;
        a.runJob("核对真实存档版本…",()->PythonBridge.invoke(a.getApplicationContext(),obj("op","read","id",world)),r->{
            if(r.optInt("revision")!=p.revision){
                if(p.nativeDraft){nativeNotice="";if(input!=null&&"reader".equals(inputChannel)&&input.getText().toString().trim().equals(p.words))input.setText("");if(draft.trim().equals(p.words))draft="";}
                actionPending=null;a.open(world);a.toast("存档已经变化，未重复执行这次行动。");return;
            }
            if(p.nativeDraft){actionPending=null;nativeNotice="世界未推进，可以修改原输入后重新发送。";redrawGame();return;}
            if(p.args.has("practice_goal_token")){
                actionPending=null;a.view=r;jumpReader=true;redrawGame();a.toast("旧阶段授权不再发送。请按当前已付进度重新预览。");return;
            }
            if(!retry){actionPending=null;a.view=r;jumpReader=true;redrawGame();return;}
            if(p.args.has("proposal_token")){actionPending=null;draft=p.words;jumpReader=true;redrawGame();a.toast("候选已失效，请重新解析后确认。");return;}
            // Retry was explicitly tapped, with the possible additional
            // charge shown before the tap; only unchanged revision reaches here.
            submit(p.args,p.words,false,null);
        },msg->{p.error="无法核对真实状态，不会重发。"+msg;jumpReader=true;redrawGame();});
    }

    private void compose(boolean advisor) {
        inputChannel=advisor?"advisor":"reader";
        LinearLayout row=a.row();row.setBackground(a.bg(a.CARD,15));a.pad(row,4,3);
        if(!advisor)row.addView(a.icon("plus","更多行动与对话",a.TEXT,this::extras));
        input=new EditText(a);input.setBackground(null);input.setSaveEnabled(false);input.setTextColor(a.TEXT);
        input.setTextSize(16);input.setHintTextColor(a.MUTED);input.setMaxLines(4);
        input.setInputType(InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_FLAG_MULTI_LINE);
        input.setHint(advisor?"讨论你的世界设定……":"描述你的行动……");
        input.setText(advisor?question:draft);input.setSelection(input.length());
        input.setPadding(a.dp(advisor?13:2),a.dp(9),a.dp(4),a.dp(9));
        input.setMinimumHeight(a.dp(48));input.setGravity(Gravity.CENTER_VERTICAL);a.flex(row,input);
        ImageButton send=a.icon("send",advisor?"发送问题":"发送行动",a.ON_ACCENT,()->{
            String words=input.getText().toString().trim();
            if(words.isEmpty()){input.setError(advisor?"请输入问题":"请输入当下行动");return;}
            int max=advisor?2000:500;
            if(words.codePointCount(0,words.length())>max){input.setError("最多 "+max+" 字");return;}
            if(advisor){if(advicePending!=null){a.toast("请先核对上一条问答状态。");return;}ask(words);}
            else if(actionPending!=null)a.toast("请先核对上一条行动状态。");
            else if(!selected.isEmpty())a.toast("已选择行动。请先确认或清空选项，再发送文字。");
            else if(NativeIntentProtocol.enabled(a.view))submitNative(words,null);
            else{
                JSONArray choices=a.view.optJSONArray("actions");boolean matched=false;
                if(choices!=null)for(int i=0;i<choices.length();i++){
                    JSONObject item=choices.optJSONObject(i);
                    if(item!=null&&words.equals(item.optString("label"))){chooseSingle(item,i,true);matched=true;break;}
                }
                if(!matched)submit(obj("intent",words),words,true,null);
            }
        });
        send.setBackground(a.ripple(a.ACCENT,24));row.addView(send,a.dp(48),a.dp(48));
        LinearLayout box=a.col();a.pad(box,12,4);
        if(!advisor&&!nativeNotice.isEmpty()){TextView hint=a.text(nativeNotice,12,a.MUTED);hint.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);a.margin(box,hint,1,2);}
        box.addView(row);a.dock.addView(box);
        // Focusing the editor (including IME resize) does not move the reading position.
    }
    private void extras() {
        if(!selected.isEmpty()){a.toast("请先确认或清空已选行动");return;}
        JSONArray visible=a.view.optJSONArray("people");final JSONArray nearby=visible==null?new JSONArray():visible;
        ArrayList<String> labels=new ArrayList<>();
        for(int i=0;i<nearby.length();i++)labels.add("对"+nearby.optJSONObject(i).optString("name")+"说话");
        labels.add("解析我的自由输入");
        ReadingActionSheet.pick(a,"更多操作",labels,"",i->{
            if(i==nearby.length())propose();
            else{
                JSONObject target=nearby.optJSONObject(i);
                String prefix="对"+target.optString("name")+"说：";
                input.setText(prefix+input.getText().toString());
                input.setSelection(input.length());
                input.requestFocus();
                a.getSystemService(android.view.inputmethod.InputMethodManager.class).showSoftInput(input,0);
            }
        });
    }
    private void propose(){
        if(a.busy||actionPending!=null||input==null||a.view==null)return;
        String t=input.getText().toString().trim();
        if(t.isEmpty()){input.setError("请先输入想做的事");return;}
        if(NativeIntentProtocol.enabled(a.view)){if(t.codePointCount(0,t.length())>500){input.setError("最多 500 字");return;}submitNative(t,null);return;}
        JSONObject q=obj("op","propose_action","revision",a.view.optInt("revision"),"id",world,"intent",t);
        if(!a.online(q))return;
        a.req(q,r->{
            JSONArray choices=r.getJSONArray("options");
            if(choices.length()==0){a.problem(r.optString("clarification","没有可执行的行动。"));return;}
            ArrayList<String> labels=new ArrayList<>();
            for(int i=0;i<choices.length();i++){
                JSONObject item=choices.getJSONObject(i);labels.add(confirmationLine(item));
            }
            ReadingActionSheet.pick(a,"选择解析出的当前行动",labels,"解析未执行任何世界行动",i->{
                JSONObject item=choices.optJSONObject(i);JSONObject args=obj("proposal_token",r.optString("token"),"index",i);
                String words=t+"\n→ "+item.optString("display",item.optString("label"));
                Runnable send=()->submit(args,words,input!=null&&input.getText().toString().trim().equals(t),null);
                if(ReadingPolicy.needsConfirmation(item))ReadingActionSheet.confirm(a,"确认这项行动",Collections.singletonList(confirmationLine(item)),
                    "将真实结算所选行动；联网请求可能计费。","执行",()->{try{args.put("confirmed",true);}catch(JSONException ignored){}send.run();});
                else send.run();
            });
        });
    }

    // Ordinary questions are read-only. No answer is displayed before the real reply.
    void showDesk(int dest){
        if(!"advisor".equals(a.page)||dest<0||dest>2||a.busy&&!chatPending())return;
        remember();desk=dest;a.screen("advisor");
    }
    void authorResult(JSONObject r,int dest)throws JSONException{
        editorData=r.getJSONObject("editor");
        if(advisorData!=null)advisorData.put("editor",editorData);
        if(!r.optString("title").isEmpty())a.view.put("title",r.optString("title"));
        showDesk(dest);
    }
    void discuss(String note){
        if(a.busy)return;
        remember();
        if(question.trim().isEmpty())question="请一起推敲这项设定，检查与现有事实的矛盾。\n"+note;
        else a.toast("保留了你尚未发出的讨论内容。");
        showDesk(0);
        if(input!=null)input.requestFocus();
    }
    void advisor(){
        ready=advisorData!=null;
        SectionTabs.show(a,new String[]{"自由讨论","世界设定","变更记录"},desk,this::showDesk);
        if(advisorData!=null||chatPending()){
            try{
                advisorContent(advisorData==null?obj("messages",new JSONArray()):advisorData);
                if(desk==0)compose(true);
            }catch(JSONException e){a.caption("暂时无法显示对话。");}
            return;
        }
        final String id=world;
        a.runJob("正在读取世界意识…",()->PythonBridge.invoke(a.getApplicationContext(),obj("op","advisor_history","id",id)),r->{
            if(!id.equals(world)||!"advisor".equals(a.page))return;
            advisorData=r;ready=true;advisorContent(r);a.dock.removeAllViews();
            if(desk==0)compose(true);
        },reason->{a.caption("暂时无法读取记录。"+reason);a.add("重新读取",()->{advisorData=null;a.screen("advisor");});});
    }
    private void advisorContent(JSONObject data)throws JSONException{
        a.body.removeAllViews();prose.clear();shownPending=null;pendingText=null;pendingLabel=null;
        if(data.optJSONObject("editor")!=null)editorData=data.optJSONObject("editor");
        if(desk!=0){
            author.render(editorData,desk==2);
            if(desk==1&&AdvisorRuleFlow.supported(a.view)){
                a.section("可执行规则");
                a.caption("规则单独核对与确认。讨论和设定文字不会发放物品或改变数值。");
                a.margin(a.body,smallLink("按原话提出规则",a.ACCENT,advisorRules::open),2,4);
                a.margin(a.body,smallLink("核对原文与配置规则",a.MUTED,()->RuleConfigSheet.open(a)),2,4);
            }
            return;
        }
        JSONArray messages=data.getJSONArray("messages");
        a.margin(a.body,a.text("一起完善这个世界。讨论不推进剧情，采纳后才生效。",13,a.MUTED),8,7);
        if(advisorData==null)a.caption("本次生成结束后会载入讨论记录。");
        else if(messages.length()==0){
            a.section("还想补充什么？");
            a.caption("可以从一个地方、一段历史或一条规则谈起。也可以到世界设定直接起草。");
        }
        if(!a.useApi)a.margin(a.body,smallLink("设置讨论用的 DeepSeek",a.ACCENT,()->a.screen("settings")),1,4);
        if(data.optBoolean("truncated"))a.caption("仅显示最近的讨论");
        for(int i=0;i<messages.length();i++){
            JSONObject m=messages.getJSONObject(i);
            if("user".equals(m.optString("role")))player(a.body,m.optString("text"));
            else if("advisor".equals(m.optString("role"))){
                TextView reply=a.text(m.getString("text"),16,a.TEXT);
                reply.setTextIsSelectable(true);reply.setLineSpacing(0,1.35f);
                a.margin(a.body,reply,4,12);
                if(Arrays.asList("partial","interrupted","streaming").contains(m.optString("state")))
                    a.margin(a.body,a.text("回复中断，已保留收到的部分，未应用变更。",12,a.WARNING),0,7);
            }
        }
        if(advicePending!=null){
            LinearLayout waiting=a.col();a.body.addView(waiting);
            pendingBubble(waiting,advicePending,true);
            if(!advicePending.active){
                a.add("核对问答记录",this::checkAdvice);
                a.add("放弃这条待确认消息",()->{advicePending=null;redrawGame();});
            }
        }else{
            author.pending(editorData,true);
            if(messages.length()>0)a.margin(a.body,smallLink("清空讨论",a.MUTED,()->
                ReadingActionSheet.confirm(a,"清空讨论？",Collections.singletonList("只清空本世界的讨论，保留设定、剧情和存档。"),
                        "清空后无法找回。","清空讨论",()->a.req(obj("op","advisor_clear","id",world),r->{
                            advisorData=r;advisorOffset=0;redrawGame();
                        }))),10,2);
        }
        restoreOffset(Math.max(0,advisorOffset));jumpAdvisor=false;
    }
    private void openRewrite(JSONObject pending){
        if(a.busy||chatPending())return;
        String displayed=a.view==null?"":visibleText(a.view);
        RewriteSheet.show(a,displayed,pending,(receipt,snapshot,editor)->{
            // Keep the current real receipt and chapter-view separate. Never
            // infer an edit target from the old card or overwrite a historical row.
            if(!RewriteReceipt.canApply(world,receipt,snapshot)){a.open(world);return;}
            if(editor!=null){editorData=editor;if(advisorData!=null)advisorData.put("editor",editor);}
            a.view=snapshot;
            if(rewrite(receipt,snapshot))a.screen("reader");else a.open(world);
        });
    }
    void editText(String kind,String label){
        if("rewrite".equals(kind)&&"reader".equals(a.page))openRewrite(null);
    }
    private void ask(String t){
        if(!ready||advicePending!=null||a.busy){a.toast("请等真实问答记录载入。");return;}
        JSONObject request=obj("op","world_advisor","id",world,"question",t,"request_id",UUID.randomUUID().toString().replace("-",""));
        if(!a.online(request))return;
        final Pending p=streamPending(new Pending(t,obj(),a.view.optInt("revision"),advisorData.optJSONArray("messages").length()));p.phase="世界意识 · 请求模型中";advicePending=p;
        a.hideKeyboard();if(input!=null){input.setText("");question="";}
        try{
            advisorContent(advisorData);
            revealSubmittedTurn(pendingLabel==null?null:(View)pendingLabel.getParent(),"advisor");
        }catch(JSONException ignored){}
        a.runStreamJob("世界意识 · 正在请求模型…",p.session,()->PythonBridge.invoke(a.getApplicationContext(),request,p.session),r->{
            advisorData=r;advicePending=null;ready=true;jumpAdvisor=true;redrawGame();if("partial".equals(r.optString("status")))a.toast("回复未完整结束，已实际收到的文本被保留，未执行修改。");
        },msg->{p.active=false;p.error=msg;jumpAdvisor=true;redrawGame();});
    }
    private void checkAdvice(){
        Pending p=advicePending;if(p==null||p.active||a.busy)return;
        a.req(obj("op","advisor_history","id",world),r->{
            advisorData=r;JSONArray m=r.optJSONArray("messages");boolean recorded=false;
            if(m!=null&&m.length()>p.historySize){for(int i=p.historySize;i<m.length()-1;i++){JSONObject x=m.optJSONObject(i),y=m.optJSONObject(i+1);if(x!=null&&y!=null&&"user".equals(x.optString("role"))&&p.words.equals(x.optString("text"))&&"advisor".equals(y.optString("role"))){recorded=true;break;}}}
            advicePending=null;jumpAdvisor=true;redrawGame();
            if(recorded){a.toast("已找到保存的真实回答，未重新发送。");return;}
            new AlertDialog.Builder(a).setTitle("未找到新增的完整问答").setMessage("如需重新问，请再次确认；前一次请求可能已计费。")
              .setNegativeButton("取消",null).setPositiveButton("重新询问",(d,i)->ask(p.words)).show();
        });
    }
}
