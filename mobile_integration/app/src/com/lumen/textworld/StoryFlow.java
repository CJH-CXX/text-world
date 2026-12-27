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
    private String world="", draft="", question="";
    private final ArrayList<JSONObject> turns=new ArrayList<>();
    private final LinkedHashMap<Integer,JSONObject> selected=new LinkedHashMap<>();
    private final ArrayList<TextView> prose=new ArrayList<>();
    private EditText input;
    private LinearLayout transcript, actions, confirm;
    private View focus;
    private boolean expanded, earlier, logFailed, ready, showChoices;
    private int offset=-1, advisorOffset=-1;
    private String inputChannel="";

    StoryFlow(MainActivity activity) { a=activity;log=new LogBook(a.getApplicationContext()); }

    static final class LogBook extends SQLiteOpenHelper {
        LogBook(Context context){super(context,"story-transcript.db",null,2);}
        @Override public void onCreate(SQLiteDatabase db){
            db.execSQL("CREATE TABLE turns (world TEXT NOT NULL, rev INTEGER NOT NULL, "
                    +"player TEXT, prose TEXT, clock INTEGER, outcome TEXT, editorial TEXT DEFAULT '', PRIMARY KEY (world,rev))");
        }
        @Override public void onUpgrade(SQLiteDatabase db,int oldVersion,int version){if(oldVersion<2)db.execSQL("ALTER TABLE turns ADD COLUMN editorial TEXT DEFAULT ''");}
        void record(String id,JSONObject t) {
            ContentValues v=new ContentValues();
            v.put("world",id);v.put("rev",t.optInt("revision"));
            v.put("player",t.optString("player"));v.put("clock",t.optInt("worldtime"));
            v.put("prose",t.optString("text"));v.put("outcome",t.optString("outcome"));v.put("editorial",t.optString("editorial"));
            getWritableDatabase().insertOrThrow("turns",null,v);
        }
        void rewrite(String id,int rev,String prose,String editorial){
            ContentValues v=new ContentValues();v.put("prose",prose);v.put("editorial",editorial);
            getWritableDatabase().update("turns",v,"world=? AND rev=?",new String[]{id,Integer.toString(rev)});
        }
        ArrayList<JSONObject> read(String world,int through){
            ArrayList<JSONObject> page=new ArrayList<>();
            try(Cursor rows=getReadableDatabase().rawQuery(
                    "SELECT rev,player,prose,clock,outcome,editorial FROM turns WHERE world=? AND rev<=? ORDER BY rev DESC LIMIT "+(PAGE+1),
                    new String[]{world,Integer.toString(through)})){
                while(rows.moveToNext())page.add(obj("revision",rows.getInt(0),"player",rows.getString(1),
                        "text",rows.getString(2),"worldtime",rows.getInt(3),"outcome",rows.getString(4),"editorial",rows.getString(5)));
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
        if("reviewed".equals(status)||"verified".equals(status)){
            return "小说化表达 · "+e.optInt("length_chars")+" 字 · "+("verified".equals(status)?"已通过规则校验":"经模型审核；世界账本为准")+(e.optString("length_warning").isEmpty()?"":"\n"+e.optString("length_warning"));
        }
        if(!"fallback".equals(status)||reason.isEmpty()||Arrays.asList("routine_short","auto_disabled","offline_no_provider").contains(reason))return "";
        return "保留事实正文 · "+a.literaryReason(reason);
    }
    private JSONObject turn(JSONObject r,String player){
        return obj("revision",r.optInt("revision"),"worldtime",r.optInt("worldtime"),
                "player",player,"text",visibleText(r),"editorial",edition(r),"outcome","已知事件回顾".equals(r.optString("source"))&&"行动已结算".equals(r.optString("outcome"))?"已结算 · 以下为已知事件回顾":r.optString("outcome"));
    }
    // Runs on the serialized worker before switching the visible world.
    void load(JSONObject data) {
        String id=data.optString("id");
        int rev=data.optInt("revision");
        ArrayList<JSONObject> rows=new ArrayList<>();
        logFailed=false;
        try { rows=log.read(id,rev); } catch(SQLiteException e){logFailed=true;}
        boolean missed=rows.isEmpty()||rows.get(rows.size()-1).optInt("revision")!=rev;
        // A system exchange can advance the revision without producing a new chapter.
        if(rows.isEmpty()||(missed&&!"已知事件回顾".equals(data.optString("source")))){
            JSONObject entry=turn(data,"");
            if(!logFailed)try{log.record(id,entry);}catch(SQLiteException e){logFailed=true;}
            rows.add(entry);
        } else if(!missed&&!data.optString("passage").isEmpty()) {
            try {JSONObject last=rows.get(rows.size()-1);last.put("text",visibleText(data));last.put("editorial",edition(data));}catch(JSONException ignored){}
        }
        earlier=rows.size()>PAGE;
        turns.clear();turns.addAll(rows.subList(Math.max(0,rows.size()-PAGE),rows.size()));
    }
    void switchTo(String id){
        if(!id.equals(world)){
            draft="";question="";advisorOffset=-1;
        }
        world=id;selected.clear();expanded=false;showChoices=false;offset=-1;input=null;
    }
    void updated(JSONObject data){
        if(!turns.isEmpty()&&!data.optString("passage").isEmpty()){
            JSONObject last=turns.get(turns.size()-1);
            if(last.optInt("revision")==data.optInt("revision")){
                try {last.put("text",visibleText(data));last.put("editorial",edition(data));} catch(JSONException ignored){}
            }
        }
        selected.clear();expanded=false;
    }
    void rewrite(JSONObject data){
        int rev=data.optInt("target_revision");String prose=visibleText(data),status=edition(data);
        for(JSONObject t:turns)if(t.optInt("revision")==rev){try{t.put("text",prose).put("editorial",status);}catch(JSONException ignored){}}
        final String id=world;
        a.worker.execute(()->{try{log.rewrite(id,rev,prose,status);}catch(SQLiteException ignored){}});
        offset=-1;
    }
    void restore(Bundle state){
        world=state.getString("world","");
        draft=state.getString("input","");question=state.getString("question","");
    }
    void save(Bundle state){
        remember();
        state.putString("input",draft);state.putString("question",question);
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
        confirm=a.col();a.dock.addView(confirm);
        compose(false);
        options();
        if(offset<0)latest();else restoreOffset(offset);
    }
    private void restoreOffset(int y){
        ScrollView parent=a.scroll;
        parent.post(()->parent.scrollTo(0,y));
    }
    private void drawTurns() {
        transcript.removeAllViews();prose.clear();
        if(earlier)a.margin(transcript,a.btn("查看更早的对话",this::older),4,12);
        if(logFailed)transcript.addView(a.text("对话记录暂时不可用，请从人物与世界查看已知事件。",13,a.MUTED));
        for(JSONObject t:turns)append(t);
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
        t.setBackground(a.bg(a.TINT,18));a.pad(t,15,10);
        end.addView(t,-2,-2);a.margin(parent,end,16,10);
    }
    private void passage(LinearLayout parent,String text) {
        TextView v=a.text(text,a.readSize,a.TEXT);v.setLineSpacing(a.dp(a.leading),1f);
        v.setTextIsSelectable(true);v.setBreakStrategy(Layout.BREAK_STRATEGY_SIMPLE);
        a.margin(parent,v,7,12);prose.add(v);
    }
    private void append(JSONObject t) {
        LinearLayout entry=a.col();transcript.addView(entry);focus=entry;
        String who=t.optString("player");
        player(entry,who);
        TextView time=a.text(a.clockTime(t.optInt("worldtime")),12,a.MUTED);
        time.setCompoundDrawablesWithIntrinsicBounds(new Marks("story",a.ACCENT,a.dp(17)),null,null,null);
        time.setCompoundDrawablePadding(a.dp(8));time.setGravity(Gravity.CENTER_VERTICAL);
        a.margin(entry,time,12,4);
        String outcome=t.optString("outcome");
        if(outcome.contains("已知事件回顾")){
            a.margin(entry,a.text(outcome,13,a.MUTED),3,4);
            outcome="";
        }
        passage(entry,t.optString("text"));
        if(!t.optString("editorial").isEmpty())a.margin(entry,a.text(t.optString("editorial"),12,a.MUTED),0,8);
        if(!outcome.isEmpty()&&!"行动已结算".equals(outcome))
            a.margin(entry,a.text(outcome,14,0xffebc489),0,8);
    }
    void restyle(){
        for(TextView p:prose){p.setTextSize(a.readSize);p.setLineSpacing(a.dp(a.leading),1);}
    }
    void latest(){
        ScrollView viewport=a.scroll;
        View start=focus;
        viewport.post(()->{
            if(start==null||viewport!=a.scroll)return;
            int top=transcript.getTop()+start.getTop();
            viewport.scrollTo(0,Math.max(0,top-a.dp(8)));
        });
    }
    private String letter(int index){return index<26?String.valueOf((char)('A'+index)):Integer.toString(index+1);}
    private void options()throws JSONException {
        actions.removeAllViews();confirm.removeAllViews();
        JSONArray items=a.view.getJSONArray("actions");
        JSONObject prefs=a.view.optJSONObject("episode_options");
        boolean collapsed=prefs!=null&&"按需".equals(prefs.optString("suggestions"))&&!showChoices&&selected.isEmpty();
        if(collapsed){
            a.margin(actions,a.btn("显示行动建议",()->{showChoices=true;refreshOptions();}),5,2);
            return;
        }
        LinearLayout head=a.row();
        a.flex(head,a.label("当前行动",16,a.TEXT));
        TextView hint=a.text(selected.isEmpty()?"可多选":"已选 "+selected.size()+" 项  ·  清空",13,a.ACCENT);
        hint.setGravity(Gravity.CENTER);hint.setMinHeight(a.dp(44));
        if(!selected.isEmpty())a.click(hint,()->{selected.clear();refreshOptions();});
        head.addView(hint);a.margin(actions,head,5,0);
        if(selected.isEmpty()&&prefs!=null&&"按需".equals(prefs.optString("suggestions")))a.margin(actions,a.btn("收起行动建议",()->{showChoices=false;refreshOptions();}),1,3);
        int shown=expanded?items.length():Math.min(4,items.length());
        for(int i=0;i<shown;i++){
            final int index=i;
            JSONObject item=items.getJSONObject(i);
            boolean on=selected.containsKey(i);
            LinearLayout card=a.row();a.pad(card,13,10);card.setMinimumHeight(a.dp(54));
            GradientDrawable shape=a.bg(on?a.TINT:a.CARD,14);
            if(on)shape.setStroke(a.dp(1),a.ACCENT);
            card.setBackground(shape);card.setForeground(a.ripple(Color.TRANSPARENT,14));
            TextView letter=a.label(letter(i),14,on?a.BG:a.ACCENT);letter.setGravity(Gravity.CENTER);
            letter.setBackground(a.bg(on?a.ACCENT:a.EDGE,9));
            card.addView(letter,a.dp(30),a.dp(30));card.addView(a.space(12));
            TextView label=a.text(item.getString("label"),15,a.TEXT);
            a.flex(card,label);
            TextView order=a.text(on?String.valueOf(new ArrayList<>(selected.keySet()).indexOf(i)+1):"",13,on?a.BG:a.MUTED);
            order.setGravity(Gravity.CENTER);
            GradientDrawable dot=a.bg(on?a.ACCENT:Color.TRANSPARENT,11);
            if(!on)dot.setStroke(Math.max(1,a.dp(1)),0xff74827e);
            order.setBackground(dot);card.addView(order,a.dp(20),a.dp(20));
            card.setSelected(on);
            card.setContentDescription(letter(i)+"，"+item.optString("label")+(on?"，已选，第 "+order.getText()+" 项":"，未选"));
            a.click(card,()->{
                if(on)selected.remove(index);else selected.put(index,item);
                refreshOptions();
            });
            a.margin(actions,card,4,4);
        }
        if(items.length()>shown||expanded){
            Button all=a.btn(expanded?"收起行动":"展开其余 "+(items.length()-shown)+" 项",()->{expanded=!expanded;refreshOptions();});
            all.setBackground(a.ripple(Color.TRANSPARENT,12));all.setTextColor(a.MUTED);actions.addView(all,-1,-2);
        }
        if(!selected.isEmpty()){
            LinearLayout buttons=a.row();a.pad(buttons,16,4);
            ArrayList<String> names=new ArrayList<>();
            for(int i:selected.keySet())names.add(letter(i));
            TextView list=a.text(TextUtils.join("  →  ",names),15,a.ACCENT);
            list.setSingleLine(true);list.setEllipsize(TextUtils.TruncateAt.END);a.flex(buttons,list);
            buttons.addView(a.primary("确认行动",this::confirmPlan));confirm.addView(buttons);
        }
    }
    private void refreshOptions(){
        try{options();}catch(JSONException e){a.problem("当前行动列表无法读取，请重新打开存档。");}
    }
    private void confirmPlan(){
        StringBuilder list=new StringBuilder();
        for(Map.Entry<Integer,JSONObject> item:selected.entrySet())
            list.append(letter(item.getKey())).append("   ").append(item.getValue().optString("label")).append("\n");
        if(selected.size()>1)list.append("\n每项结算一个回合。遇到失败、地点变化或选项失效会停止，已完成的回合会保留。");
        if(a.useApi)list.append("\n将使用 DeepSeek，每回合可能额外调用最多两次生成与审核正文；重大叙事或生成失败会暂停后续计划。");
        new AlertDialog.Builder(a).setTitle("按选择顺序行动？").setMessage(list)
                .setNegativeButton("再想想",null).setPositiveButton("执行",(d,w)->{
                    ArrayDeque<JSONObject> plan=new ArrayDeque<>(selected.values());
                    selected.clear();refreshOptions();advance(plan);
                }).show();
    }
    private void advance(ArrayDeque<JSONObject> plan){
        if(plan.isEmpty())return;
        JSONObject wanted=plan.removeFirst();
        JSONArray now=a.view.optJSONArray("actions");
        for(int i=0;i<now.length();i++){
            JSONObject item=now.optJSONObject(i);
            // Never reuse a list index across revisions.
            if(wanted.optString("label").equals(item.optString("label"))
                    &&wanted.has("action")&&wanted.optString("action").equals(item.optString("action"))){
                submit(obj("choice",i),wanted.optString("label"),false,plan);return;
            }
        }
        a.problem("场景已变化，「"+wanted.optString("label")+"」已不可用。剩余行动已停止。");
    }
    private void submit(JSONObject args,String words,boolean typed,ArrayDeque<JSONObject> plan) {
        final int revision=a.view.optInt("revision");
        String startingPlace=a.panels.location();
        try {
            args.put("op","act").put("id",world).put("revision",revision)
                    .put("online",a.useApi);
            if(a.useApi&&!a.online(args))return;
        } catch(JSONException e){a.problem("请检查行动内容。");return;}
        a.hideKeyboard();
        String sent=input.getText().toString();
        // Do not present stale actions while the newly settled response is generating.
        actions.setVisibility(View.GONE);confirm.setVisibility(View.GONE);a.dock.setVisibility(View.GONE);
        a.runJob("正在结算与生成正文 · "+words.substring(0,Math.min(18,words.length())),()->{
            JSONObject r=PythonBridge.invoke(a.getApplicationContext(),args);
            if(r.getInt("revision")<=revision)throw new IllegalStateException("本次未推进，请重新打开世界核对。");
            try{log.record(world,turn(r,words));}catch(SQLiteException e){logFailed=true;}
            return r;
        },r->{
            actions.setVisibility(View.VISIBLE);confirm.setVisibility(View.VISIBLE);a.dock.setVisibility(View.VISIBLE);
            if(typed&&sent.equals(input.getText().toString()))input.setText("");
            a.view=r;expanded=false;showChoices=false;selected.clear();
            JSONObject entry=turn(r,words);turns.add(entry);
            if(turns.size()>PAGE*2){
                turns.subList(0,turns.size()-PAGE).clear();earlier=true;drawTurns();
            }else append(entry);
            a.updateClock();
            options();latest();
            if(!r.optString("decision_notice").isEmpty())a.toast(r.optString("decision_notice"));
            boolean ok="行动已结算".equals(r.optString("outcome"));
            if(ok&&plan!=null&&!plan.isEmpty()){
                if(!edition(r).isEmpty())a.toast("叙事已结束，已暂停剩余行动；请读完再决定。");
                else if(startingPlace.equals(a.panels.location()))advance(plan);
                else a.problem("地点已经改变，剩余行动已停止。请在新地点重新选择。");
            }
            else a.toast(!ok?r.optString("outcome","请核对本次结果")+(plan!=null&&!plan.isEmpty()?"，已停止后续行动":""):
                    logFailed?"已结算，对话记录保存失败":"已结算 · 已自动保存");
        },msg->{actions.setVisibility(View.VISIBLE);confirm.setVisibility(View.VISIBLE);a.dock.setVisibility(View.VISIBLE);a.problem(msg+(plan!=null&&!plan.isEmpty()?"\n后续行动已停止。":""));});
    }

    private void compose(boolean advisor) {
        inputChannel=advisor?"advisor":"reader";
        LinearLayout row=a.row();row.setBackground(a.bg(a.CARD,25));a.pad(row,4,3);
        if(!advisor)row.addView(a.icon("plus","对身边的人说话或用 AI 解析",a.TEXT,this::extras));
        input=new EditText(a);input.setBackground(null);input.setSaveEnabled(false);input.setTextColor(a.TEXT);
        input.setTextSize(16);input.setHintTextColor(a.MUTED);input.setMaxLines(4);
        input.setInputType(InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_FLAG_MULTI_LINE);
        input.setHint(advisor?"询问世界意识…":"写下你的行动…");
        input.setText(advisor?question:draft);input.setSelection(input.length());
        input.setPadding(a.dp(advisor?13:2),a.dp(9),a.dp(4),a.dp(9));
        input.setMinimumHeight(a.dp(48));input.setGravity(Gravity.CENTER_VERTICAL);a.flex(row,input);
        ImageButton send=a.icon("send",advisor?"发送问题":"发送行动",a.BG,()->{
            String words=input.getText().toString().trim();
            if(words.isEmpty()){input.setError(advisor?"请输入问题":"请输入当下行动");return;}
            int max=advisor?2000:500;
            if(words.codePointCount(0,words.length())>max){input.setError("最多 "+max+" 字");return;}
            if(advisor)ask(words);
            else if(!selected.isEmpty())a.toast("已选择行动。请先确认或清空选项，再发送文字。");
            else submit(obj("intent",words),words,true,null);
        });
        send.setBackground(a.ripple(a.ACCENT,24));row.addView(send,a.dp(48),a.dp(48));
        LinearLayout box=a.col();a.pad(box,14,8);
        box.addView(row);a.dock.addView(box);
        input.setOnFocusChangeListener((v,on)->{if(on&&"reader".equals(inputChannel))latest();});
    }
    private void extras() {
        if(!selected.isEmpty()){a.toast("请先确认或清空已选行动");return;}
        JSONArray nearby=a.view.optJSONArray("people");
        ArrayList<String> labels=new ArrayList<>();
        for(int i=0;i<nearby.length();i++)labels.add("对"+nearby.optJSONObject(i).optString("name")+"说话");
        labels.add("让 AI 解析输入 · 1 次请求");
        labels.add("查看近期已知事件");labels.add("叙事篇幅与节奏");
        new AlertDialog.Builder(a).setTitle("更多操作").setItems(labels.toArray(new String[0]),(d,i)->{
            if(i==nearby.length())propose();
            else if(i==nearby.length()+1)a.screen("history");
            else if(i==nearby.length()+2)a.settings.narrativeSettings();
            else{
                JSONObject target=nearby.optJSONObject(i);
                String prefix="对"+target.optString("name")+"说：";
                input.setText(prefix+input.getText().toString());
                input.setSelection(input.length());
                input.requestFocus();
                a.getSystemService(android.view.inputmethod.InputMethodManager.class).showSoftInput(input,0);
            }
        }).setNegativeButton("取消",null).show();
    }
    private void propose(){
        String t=input.getText().toString().trim();
        if(t.isEmpty()){input.setError("请先输入想做的事");return;}
        JSONObject q=obj("op","propose_action","revision",a.view.optInt("revision"),"id",world,"intent",t);
        if(!a.online(q))return;
        a.req(q,r->{
            JSONArray choices=r.getJSONArray("options");
            if(choices.length()==0){a.problem(r.optString("clarification","没有可执行的行动。"));return;}
            String[] labels=new String[choices.length()];
            for(int i=0;i<labels.length;i++){
                JSONObject item=choices.getJSONObject(i);labels[i]=item.optString("display",item.optString("label"));
            }
            new AlertDialog.Builder(a).setTitle("确认执行一项").setItems(labels,(d,i)->
                submit(obj("proposal_token",r.optString("token"),"index",i),t+"\n→ "+labels[i],
                        input.getText().toString().trim().equals(t),null)).setNegativeButton("取消",null).show();
        });
    }

    // No offline or simulated answers. Only the separate advisor endpoint can answer.
    void advisor(){
        ready=false;
        a.runJob("正在读取世界意识对话…",()->PythonBridge.invoke(a.getApplicationContext(),
                obj("op","advisor_history","id",world)),r->{
            ready=true;advisorContent(r);compose(true);
        },reason->{
            a.heading("世界意识");
            a.caption("只读建议，不会执行行动或推进回合。");
            boolean missing=reason.contains("不支持的操作");
            a.section(missing?"本版本尚未接入世界意识":"暂时无法读取对话");
            a.caption(missing?"此功能需要配套的世界问答接口。没有发起模型请求。":reason);
            if(!missing)a.add("重新读取",()->a.screen("advisor"));
        });
    }
    private void advisorContent(JSONObject data)throws JSONException{
        a.body.removeAllViews();prose.clear();
        JSONArray messages=data.getJSONArray("messages");
        a.heading("世界意识");
        a.caption("只读建议 · 不会执行行动、推进回合或改写存档");
        if(messages.length()==0){
            a.section("想了解这个世界的什么？");
            a.caption("可以询问当前处境、讨论下一步，或反馈世界设定。每次发送会请求一次 DeepSeek。");
        }else{
            if(data.optBoolean("truncated"))a.caption("仅显示最近的对话");
            a.add("清空本世界的问答",()->new AlertDialog.Builder(a).setTitle("清空这里的问答？")
                    .setMessage("只移除当前世界的世界意识对话，剧情和存档会保留。")
                    .setNegativeButton("取消",null).setPositiveButton("清空",(d,w)->a.req(
                            obj("op","advisor_clear","id",world),r->{advisorOffset=-1;advisorContent(r);})).show());
        }
        if(!a.useApi)a.add("前往设置验证 DeepSeek",()->a.screen("settings"));
        for(int i=0;i<messages.length();i++){
            JSONObject m=messages.getJSONObject(i);
            if("user".equals(m.optString("role")))player(a.body,m.optString("text"));
            else {
                a.margin(a.body,a.label("世界意识   ·   "+a.clockTime(m.optInt("worldtime")),13,a.ACCENT),10,4);
                passage(a.body,m.getString("text"));
            }
        }
        restoreOffset(advisorOffset<0?Integer.MAX_VALUE:advisorOffset);
    }
    private void ask(String t) {
        if(!ready)return;
        JSONObject request=obj("op","world_advisor","id",world,"question",t);
        if(!a.online(request))return;
        a.hideKeyboard();
        a.req(request,r->{
            if(t.equals(input.getText().toString().trim()))input.setText("");
            advisorOffset=-1;advisorContent(r);
        });
    }
}
