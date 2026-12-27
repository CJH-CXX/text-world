package com.lumen.textworld;

import android.app.*;
import android.content.*;
import android.content.res.ColorStateList;
import android.graphics.*;
import android.graphics.drawable.*;
import android.os.*;
import android.text.TextUtils;
import android.view.*;
import android.view.inputmethod.InputMethodManager;
import android.widget.*;
import java.util.*;
import java.util.concurrent.*;
import java.util.function.Consumer;
import org.json.*;

/** Portrait navigation shell. All engine IO (including the local engine) is serialized. */
public final class MainActivity extends Activity {
    ThemePalette palette=ThemePalette.defaultPalette();
    int BG=palette.bg, CARD=palette.card, TEXT=palette.text, MUTED=palette.muted,
            ACCENT=palette.accent, EDGE=palette.edge, TINT=palette.tint, BAR=palette.bar,
            ON_ACCENT=palette.onAccent, WARNING=palette.warning, CONTROL_EDGE=palette.controlEdge;
    private void readPalette(ThemePalette p){
        palette=p;BG=p.bg;CARD=p.card;TEXT=p.text;MUTED=p.muted;ACCENT=p.accent;
        EDGE=p.edge;TINT=p.tint;BAR=p.bar;ON_ACCENT=p.onAccent;WARNING=p.warning;CONTROL_EDGE=p.controlEdge;
    }
    void styleControl(View control){ThemeFlow.styleControl(control,palette);}
    void applyPalette(ThemePalette selected){
        if(busy||story.chatPending()){toast("请等当前剧情操作结束后再更换配色");return;}
        if(!ThemeFlow.persist(this,selected)){toast("无法保存配色，请检查本机存储");return;}
        if(palette.encode().equals(selected.encode())){toast("已应用"+selected.label+"配色");return;}
        // Rebuild native platform chrome (dialogs, spinners, text fields) with
        // the proper brightness family; saved world/reader state is restored.
        recreate();
    }
    LinearLayout root, body, nav, dock;
    LinearLayout streamControls;
    PythonBridge.StreamSession activeStream;
    boolean imeVisible;
    ScrollView scroll;
    TextView progress,clock;
    final ExecutorService worker=Executors.newSingleThreadExecutor();
    boolean busy, useApi;
    String key="", modelId="deepseek-flash", current="", page="boot";
    String pendingBackupWorld="";
    int readSize, leading;
    JSONObject availableRelease, catalog, view;
    WorldDb legacy;
    CreateFlow create;
    SettingsFlow settings;
    ThemeFlow themeFlow;
    StoryFlow story;
    WorldPanels panels;
    Dialog drawer;
    String restore;

    interface Done { void run(JSONObject result) throws Exception; }
    static JSONObject obj(Object... pairs) {
        JSONObject o=new JSONObject();
        try {
            for(int i=0;i<pairs.length;i+=2) o.put((String)pairs[i],pairs[i+1]);
            return o;
        } catch(JSONException e) { throw new IllegalArgumentException(e); }
    }
    static String[] strs(JSONArray a) {
        String[] x=new String[a.length()];
        for(int i=0;i<x.length;i++) x[i]=a.optString(i);
        return x;
    }
    @Override public void onCreate(Bundle state) {
        readPalette(ThemeFlow.load(this));
        ThemeFlow.selectAndroidTheme(this,palette);
        super.onCreate(state);
        ThemeFlow.systemBars(getWindow(),palette);
        legacy=new WorldDb(this);
        story=new StoryFlow(this);
        panels=new WorldPanels(this);
        create=new CreateFlow(this);
        settings=new SettingsFlow(this);
        themeFlow=new ThemeFlow(this);
        SharedPreferences prefs=getPreferences(0);
        readSize=prefs.getInt("font",18);
        leading=prefs.getInt("leading",7);
        // Restore only local, previously validated device configuration. No request is sent.
        worker.execute(()->{
            if(!prefs.getBoolean("remember_key",true)||!prefs.getBoolean("restore_online",true))return;
            Bundle stored=DeviceKeyStore.load(getApplicationContext());if(stored==null)return;
            String secret=stored.getString("key",""),model=stored.getString("model","");
            if(secret.isEmpty()||!java.util.Arrays.asList("deepseek-flash","deepseek-v4-flash","deepseek-v4-pro","deepseek-chat").contains(model))return;
            runOnUiThread(()->{if(!isDestroyed()&&!isFinishing()){key=secret;modelId=model;useApi=true;}});
        });
        current=prefs.getString("last_world","");
        if(state!=null) {
            current=state.getString("world",current);pendingBackupWorld=state.getString("export_world","");
            restore=state.getString("page","");
            create.restore(state);
            story.restore(state);
        }
        screen("boot");
    }
    @Override public void onSaveInstanceState(Bundle state) {
        super.onSaveInstanceState(state);
        state.putString("world",current);state.putString("export_world",pendingBackupWorld);
        state.putString("page",page);
        create.save(state);
        story.save(state);
    }
    @Override protected void onPause(){if(settings!=null)settings.pauseUpdates();super.onPause();}
    @Override protected void onResume(){super.onResume();if(settings!=null)settings.resumeUpdates();}
    @Override public void onDestroy() {
        if(settings!=null)settings.pauseUpdates();
        if(activeStream!=null)activeStream.cancel();
        if(drawer!=null) drawer.dismiss();
        worker.execute(()->{legacy.close();story.log.close();});
        worker.shutdown();
        super.onDestroy();
    }
    void boot() {
        req(obj("op","catalog"),data->{
            catalog=data;
            if(!current.isEmpty()) {open(current);return;}
            req(obj("op","shelf"),s->{
                JSONArray list=s.getJSONArray("worlds");
                if(list.length()>0) open(list.getJSONObject(0).getString("id"));
                else destination("empty");
            });
        });
    }
    void destination(String fallback) {
        String requested=restore;
        restore=null;
        if("create".equals(requested)||"settings".equals(requested)||"theme".equals(requested)||"discover".equals(requested)
                ||(view!=null && ("advisor".equals(requested)||"system".equals(requested)))) screen(requested);
        else screen(fallback);
    }
    void open(String id) {
        runJob("正在载入存档…",()->{
            JSONObject result=PythonBridge.invoke(getApplicationContext(),obj("op","read","id",id));
            story.load(result);
            return result;
        },r->{
            story.switchTo(id);
            current=id;
            view=r;
            getPreferences(0).edit().putString("last_world",id).apply();
            destination("reader");
        },reason->{
            if("boot".equals(page)){
                current="";
                restore=null;
                screen("empty");
            }
            problem(reason);
        });
    }
    void req(JSONObject q,Done done) {
        String op=q.optString("op");
        String status="preview".equals(op)?"正在准备开篇…":"create".equals(op)?"正在建立世界…":
                "system".equals(op)?"正在核对任务与物资…":q.optBoolean("online")?"正在等待 DeepSeek…":"正在读取…";
        runJob(status,()->PythonBridge.invoke(getApplicationContext(),q),done,null);
    }
    void runStreamJob(String status,PythonBridge.StreamSession session,Callable<JSONObject> task,Done done,Consumer<String> fail){
        if(busy){toast("请等当前操作完成");session.close();return;}
        activeStream=session;runJob(status,task,done,fail);
    }
    void streamPhase(String text){
        if(activeStream==null||!busy||progress==null)return;
        progress.setText(activeStream.cancelled()?"已请求停止 · 等待安全结算…":text);
        progress.setVisibility(View.VISIBLE);
    }
    void refreshStreamControls(){
        if(streamControls==null)return;streamControls.removeAllViews();
        if(activeStream==null||!busy){streamControls.setVisibility(View.GONE);return;}
        streamControls.setVisibility(View.VISIBLE);
        PythonBridge.StreamSession session=activeStream;
        LinearLayout bar=row();pad(bar,12,2);
        TextView hint=text(session.cancelled()?"正在停止；已结算行动不撤回":"可停止后续生成，已提交行动保留",12,MUTED);flex(bar,hint);
        Button stop=btn(session.cancelled()?"等待安全结束":"停止生成",()->{});
        stop.setEnabled(!session.cancelled());stop.setContentDescription("停止生成");
        // Do not use the normal busy-gated click helper. This flag can be
        // changed immediately while native Python is receiving network data.
        stop.setOnClickListener(v->{if(activeStream==session){session.cancel();streamPhase("正在停止");refreshStreamControls();}});
        bar.addView(stop,-2,-2);streamControls.addView(bar,-1,-2);
    }
    void runJob(String status,Callable<JSONObject> task,Done done,Consumer<String> fail) {
        if(busy){toast("请等当前操作完成");return;}
        busy=true;
        progress.setText(status);
        progress.setVisibility(View.VISIBLE);refreshStreamControls();
        worker.execute(()->{
            try {
                JSONObject data=task.call();
                runOnUiThread(()->{
                    if(!finishJob()) return;
                    try{done.run(data);if(root!=null)ThemeFlow.styleTree(root,palette);}
                    catch(Exception e){problem("结果显示失败，请重新打开存档核对进度。");}
                });
            } catch(Exception|LinkageError e) {
                String msg=e.getMessage()==null?"读取失败，请重试。":e.getMessage();
                runOnUiThread(()->{
                    if(!finishJob()) return;
                    if(fail==null) problem(msg); else fail.accept(msg);
                });
            }
        });
    }
    boolean finishJob() {
        busy=false;
        if(activeStream!=null){activeStream.close();activeStream=null;}
        if(isFinishing()||isDestroyed()) return false;
        progress.setVisibility(View.GONE);refreshStreamControls();
        return true;
    }
    void problem(String message) {
        new AlertDialog.Builder(this).setTitle("这一步没有完成").setMessage(message)
                .setPositiveButton("知道了",null).show();
    }
    void toast(String s){ Toast.makeText(this,s,Toast.LENGTH_SHORT).show(); }
    void hideKeyboard(){
        if(root!=null) getSystemService(InputMethodManager.class).hideSoftInputFromWindow(root.getWindowToken(),0);
    }

    // Controls shared by the four surfaces. Sizes are dp, text sizes sp.
    int dp(float x){return Math.round(x*getResources().getDisplayMetrics().density);}
    void pad(View v,int h,int y){ v.setPadding(dp(h),dp(y),dp(h),dp(y)); }
    View space(int h){ View v=new View(this);v.setLayoutParams(new LinearLayout.LayoutParams(dp(h),dp(h)));return v; }
    GradientDrawable bg(int color,int radius){
        GradientDrawable d=new GradientDrawable(); d.setColor(color);d.setCornerRadius(dp(radius));return d;
    }
    Drawable ripple(int color,int radius){
        StateListDrawable states=new StateListDrawable();
        int disabled=color==Color.TRANSPARENT?Color.TRANSPARENT:color==ACCENT?CARD:BAR;
        states.addState(new int[]{-android.R.attr.state_enabled},bg(disabled,radius));
        states.addState(new int[]{},bg(color,radius));
        return new RippleDrawable(ColorStateList.valueOf(color==ACCENT?palette.primaryRipple:palette.ripple),states,bg(Color.WHITE,radius));
    }
    void click(View v,Runnable r) {
        v.setOnClickListener(t->{if(!busy)r.run();else toast("当前操作正在进行");});
    }
    LinearLayout col(){LinearLayout l=new LinearLayout(this);l.setOrientation(LinearLayout.VERTICAL);return l;}
    LinearLayout row(){LinearLayout l=new LinearLayout(this);l.setGravity(Gravity.CENTER_VERTICAL);return l;}
    void flex(LinearLayout parent,View v){parent.addView(v,new LinearLayout.LayoutParams(0,-2,1));}
    void margin(LinearLayout l,View v,int top,int bot){
        LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(-1,-2);
        p.setMargins(0,dp(top),0,dp(bot));l.addView(v,p);
    }
    void line(LinearLayout l) {View v=space(0);v.setBackgroundColor(EDGE);l.addView(v,-1,Math.max(1,dp(.65f)));}
    TextView text(String s,int size,int color){
        TextView t=new TextView(this);
        t.setText(s);t.setTextSize(size);t.setTextColor(color);
        t.setIncludeFontPadding(false);t.setLineSpacing(dp(3),1f);return t;
    }
    TextView label(String s,int size,int color){TextView t=text(s,size,color);t.setTypeface(Typeface.DEFAULT_BOLD);return t;}
    void heading(String s){margin(body,label(s,24,TEXT),12,6);}
    void caption(String s){margin(body,text(s,14,MUTED),2,10);}
    void section(String s){margin(body,label(s,17,TEXT),19,8);}
    Button btn(String s,Runnable r) {
        Button b=new Button(this);
        b.setAllCaps(false);b.setText(s);b.setTextColor(new ColorStateList(
                new int[][]{new int[]{-android.R.attr.state_enabled},new int[]{android.R.attr.state_selected},new int[]{}},
                new int[]{MUTED,ACCENT,TEXT}));b.setTextSize(15);
        b.setMinWidth(0);b.setMinimumWidth(0);b.setMinHeight(dp(48));b.setMinimumHeight(dp(48));
        b.setStateListAnimator(null);b.setElevation(0);b.setBackground(ripple(CARD,14));pad(b,12,8);
        click(b,r);return b;
    }
    Button primary(String s,Runnable r) {
        Button b=btn(s,r);b.setTextColor(new ColorStateList(
                new int[][]{new int[]{-android.R.attr.state_enabled},new int[]{}},
                new int[]{MUTED,ON_ACCENT}));b.setTypeface(Typeface.DEFAULT_BOLD);
        b.setBackground(ripple(ACCENT,15));return b;
    }
    void add(String s,Runnable r){margin(body,btn(s,r),4,4);}
    EditText input(String hint,String val,boolean multi){
        EditText e=new EditText(this);e.setText(val);e.setHint(hint);e.setHintTextColor(MUTED);
        e.setTextColor(TEXT);e.setTextSize(16);pad(e,14,13);e.setBackground(bg(CARD,13));e.setMinimumHeight(dp(50));
        if(!multi)e.setSingleLine(true);else{e.setMinLines(3);e.setGravity(Gravity.TOP);}
        styleControl(e);margin(body,e,5,8);return e;
    }
    Spinner choose(String title,String[] vals,String selected) {
        margin(body,text(title,14,MUTED),6,0);
        Spinner s=new Spinner(this,Spinner.MODE_DIALOG);s.setPrompt(title);
        ArrayAdapter<String> a=new ArrayAdapter<String>(this,android.R.layout.simple_spinner_item,vals) {
            @Override public View getView(int p,View x,ViewGroup g) {
                TextView t=(TextView)super.getView(p,x,g);t.setTextColor(TEXT);pad(t,13,12);
                t.setCompoundDrawablesWithIntrinsicBounds(null,null,new Marks("down",MUTED,dp(20)),null);
                return t;
            }
        };
        a.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
        s.setAdapter(a);s.setBackground(ripple(CARD,12));s.setMinimumHeight(dp(50));
        for(int i=0;i<vals.length;i++) if(vals[i].equals(selected))s.setSelection(i);
        margin(body,s,4,7);return s;
    }
    String value(Spinner s){return String.valueOf(s.getSelectedItem());}
    ImageButton icon(String mark,String description,int color,Runnable run){
        ImageButton b=new ImageButton(this);b.setContentDescription(description);
        b.setImageDrawable(new Marks(mark,color,dp(23)));
        b.setBackground(ripple(Color.TRANSPARENT,24));pad(b,12,12);
        b.setMinimumHeight(dp(48));b.setMinimumWidth(dp(48));click(b,run);return b;
    }
    void screen(String next){
        if(busy&&!(game(next)&&game(page)&&story.chatPending())) return;
        story.remember();
        hideKeyboard();
        if("system".equals(next)&&!systemEnabled())next="reader";
        if(game(next)&&view==null)next="empty";
        page=next;
        root=col();root.setBackgroundColor(BG);root.setFocusableInTouchMode(true);
        setContentView(root);root.requestFocus();
        if(!"boot".equals(page))toolbar();
        progress=text("",13,ACCENT);progress.setGravity(Gravity.CENTER);pad(progress,10,5);
        progress.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        progress.setVisibility(busy&&story.chatPending()?View.VISIBLE:View.GONE);if(busy&&story.chatPending())progress.setText(story.pendingStatus());root.addView(progress,-1,-2);
        scroll=new ScrollView(this);scroll.setFillViewport(true);
        scroll.setClipToPadding(false);scroll.setOverScrollMode(View.OVER_SCROLL_IF_CONTENT_SCROLLS);
        body=col();body.setPadding(dp(20),dp(6),dp(20),dp(20));scroll.addView(body,-1,-2);
        root.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));
        streamControls=col();root.addView(streamControls,-1,-2);refreshStreamControls();
        dock=col();root.addView(dock,-1,-2);
        nav=row();
        if(game(page))navigation();
        installImeInsets(root);
        try {
            switch(page) {
                case "boot":
                    body.setGravity(Gravity.CENTER);
                    heading("文字世界");caption("正在准备本机世界，首次启动需要解包。");
                    add("重新载入",this::boot);boot();break;
                case "empty":empty();break;
                case "discover":discover();break;
                case "saves":shelf();break;
                case "create":create.render();break;
                case "settings":settings.render();break;
                case "theme":themeFlow.render();break;
                case "reader":story.render();break;
                case "advisor":story.advisor();break;
                case "system":panels.render(true);break;
                case "panel":panels.render(false);break;
                case "history":panels.history(-1);break;
            }
        } catch(Exception e){caption("未能显示本页，请从侧栏重新打开。");}
        ThemeFlow.styleTree(root,palette);
    }
    boolean game(String s){return "reader".equals(s)||"system".equals(s)||"advisor".equals(s);}
    boolean systemEnabled(){return view!=null&&view.optJSONObject("panel")!=null&&view.optJSONObject("panel").optBoolean("system_enabled");}
    void toolbar(){
        boolean child="panel".equals(page)||"history".equals(page);
        LinearLayout t=row();pad(t,6,5);
        t.addView("theme".equals(page)?icon("back","返回设置",TEXT,()->screen("settings")):
                child?icon("back","返回剧情",TEXT,()->screen("reader")):icon("menu","打开侧边栏",TEXT,this::drawer));
        LinearLayout center=col();flex(t,center);
        String title;
        switch(page){
            case "create":title="新建世界";break;
            case "saves":title="书架";break;
            case "discover":title="发现题材";break;
            case "settings":title="设置";break;
            case "theme":title="外观";break;
            case "panel":title="人物与世界";break;
            case "history":title="已知事件";break;
            default:title=view==null?"文字世界":view.optString("title");
        }
        TextView name=label(title,17,TEXT);name.setSingleLine(true);name.setEllipsize(TextUtils.TruncateAt.END);
        center.addView(name);
        if(game(page)){
            TextView info=text("",12,MUTED);clock=info;updateClock();
            info.setSingleLine(true);info.setEllipsize(TextUtils.TruncateAt.END);margin(center,info,2,0);
            click(center,()->screen("panel"));
            if("reader".equals(page)){
                Button aa=btn("Aa",this::readStyle);aa.setContentDescription("字号与行距");
                aa.setTextSize(17);aa.setBackground(ripple(Color.TRANSPARENT,24));pad(aa,4,2);
                t.addView(aa,dp(48),-2);
            }
            t.addView(icon("details","状态、关系与背包",TEXT,()->screen("panel")));
        }else if(!child&&view!=null)t.addView(icon("story","返回剧情",ACCENT,()->screen("reader")));
        root.addView(t,-1,-2);line(root);
    }
    void updateClock(){
        String place=panels.location();
        clock.setText(clockTime(view.optInt("worldtime"))+(place.isEmpty()?"":"  ·  "+place)+(useApi?"  ·  在线":""));
    }
    void navigation() {
        line(root);nav.setBackgroundColor(BAR);
        tab("reader","剧情互动","story");
        if(systemEnabled())tab("system","系统","system");
        tab("advisor","世界意识","spark");
        root.addView(nav,-1,-2);applyImeVisibility(imeVisible);
    }
    private void applyImeVisibility(boolean visible){
        imeVisible=visible;
        if(nav!=null&&game(page)){
            int target=visible?View.GONE:View.VISIBLE;
            if(nav.getVisibility()!=target)nav.setVisibility(target);
        }
    }
    private void measureIme(LinearLayout layout){
        if(root!=layout||!layout.isAttachedToWindow())return;
        boolean insetIme=false;
        if(Build.VERSION.SDK_INT>=30){
            WindowInsets insets=layout.getRootWindowInsets();
            insetIme=insets!=null&&insets.isVisible(WindowInsets.Type.ime());
        }
        // On the actual Android 30 adjustResize emulator, the decor consumed
        // keyboard insets (isVisible=false) while the focused editor's content
        // shrank from the 800px window to 439px. Compare this window's real
        // decor/visible bounds as a fallback, not full-device screen metrics.
        // Requiring the EditText focus prevents ordinary multiwindow changes
        // or system bars from hiding navigation when no one is typing.
        View decor=getWindow().getDecorView();View editing=layout.findFocus();
        Rect frame=new Rect();layout.getWindowVisibleDisplayFrame(frame);
        int[] origin=new int[2];decor.getLocationOnScreen(origin);
        int height=decor.getHeight(),bottom=origin[1]+height;
        if(Build.VERSION.SDK_INT>=30){
            Rect window=getWindowManager().getCurrentWindowMetrics().getBounds();
            height=Math.max(height,window.height());bottom=Math.max(bottom,window.bottom);
        }
        int obscured=Math.max(bottom-frame.bottom,height-layout.getHeight());
        boolean resizedForIme=editing instanceof EditText&&height>0&&frame.height()>0
                &&obscured>Math.max(dp(112),(int)(height*.17f));
        applyImeVisibility(insetIme||resizedForIme);
    }
    private void installImeInsets(LinearLayout layout){
        // Inset and global-layout signals complement each other. Changing
        // only nav visibility preserves live composer text, focus and scroll.
        if(Build.VERSION.SDK_INT>=30){
            layout.setOnApplyWindowInsetsListener((v,insets)->{
                if(root==layout)layout.post(()->measureIme(layout));
                return insets;
            });
        }
        layout.getViewTreeObserver().addOnGlobalLayoutListener(()->measureIme(layout));
        layout.post(()->{if(root==layout){measureIme(layout);layout.requestApplyInsets();}});
    }
    void tab(String target,String title,String mark) {
        boolean active=page.equals(target);
        int color=active?ACCENT:MUTED;
        TextView tab=text(title,12,color);
        tab.setCompoundDrawablesWithIntrinsicBounds(null,new Marks(mark,color,dp(23)),null,null);
        tab.setCompoundDrawablePadding(dp(4));tab.setGravity(Gravity.CENTER);
        tab.setSelected(active);tab.setBackground(ripple(active?TINT:Color.TRANSPARENT,12));pad(tab,3,9);
        if(active)tab.setTypeface(Typeface.DEFAULT_BOLD);
        tab.setOnClickListener(v->{if(busy&&!story.chatPending())return;if(!active)screen(target);else if("reader".equals(page))story.latest();});
        flex(nav,tab);
    }
    void empty(){
        body.setGravity(Gravity.CENTER);
        View art=new View(this);art.setBackground(new Landscape(0,false));body.addView(art,-1,dp(164));
        TextView title=label("从哪里开始？",25,TEXT);title.setGravity(Gravity.CENTER);margin(body,title,26,9);
        TextView sub=text("选择一个世界，写下你的第一步。",15,MUTED);sub.setGravity(Gravity.CENTER);
        margin(body,sub,0,27);
        margin(body,primary("新建世界",()->screen("create")),0,10);
        margin(body,btn("发现题材",()->screen("discover")),0,20);
    }
    void discover(){
        String[][] worlds={{"东方仙侠","凡人修仙","从外门院落出发，去药田，或去坊市。"},
                {"东方仙侠","宗门收徒","山门初开，你要收下怎样的弟子？"},
                {"都市脑洞","穿书反派","你还记得书里的剧情，故事却有了变数。"},
                {"科幻","人工智能","在变化的城市里，寻找新的生活。"}};
        for(int i=0;i<worlds.length;i++){
            String[] f=worlds[i];
            FrameLayout card=new FrameLayout(this);
            card.setBackground(new Landscape(i,true));
            LinearLayout labels=col();pad(labels,18,17);
            // Artwork stays artwork; a neutral scrim makes every text role
            // readable on dark or light UI themes without recoloring the art.
            labels.setBackground(bg(ThemePalette.ART_SCRIM,18));
            labels.addView(text(f[0],12,ThemePalette.ART_MUTED));
            margin(labels,label(f[1],22,ThemePalette.ART_TEXT),6,14);labels.addView(text(f[2],14,ThemePalette.ART_TEXT));
            card.addView(labels,-1,-2);
            card.setForeground(new RippleDrawable(ColorStateList.valueOf(ThemePalette.ART_RIPPLE),
                    bg(Color.TRANSPARENT,18),bg(Color.WHITE,18)));
            click(card,()->{create.preset(f[0],f[1]);screen("create");});
            margin(body,card,9,4);
        }
        add("查看全部分类",()->screen("create"));
    }
    void drawerEntry(LinearLayout target,String mark,String text,Runnable action) {
        Button b=btn(text,()->{drawer.dismiss();action.run();});
        b.setGravity(Gravity.START|Gravity.CENTER_VERTICAL);b.setBackground(ripple(Color.TRANSPARENT,10));
        b.setCompoundDrawablesWithIntrinsicBounds(new Marks(mark,TEXT,dp(21)),null,null,null);
        b.setCompoundDrawablePadding(dp(14));margin(target,b,1,1);
    }
    void drawer(){
        hideKeyboard();
        drawer=new Dialog(this,palette.lightTheme?android.R.style.Theme_Material_Light_Dialog_NoActionBar:android.R.style.Theme_Material_Dialog_NoActionBar);
        LinearLayout panel=col();panel.setBackgroundColor(BAR);pad(panel,14,14);
        LinearLayout head=row();TextView title=label("文字世界",20,TEXT);pad(title,12,4);flex(head,title);
        head.addView(icon("close","关闭侧边栏",MUTED,()->drawer.dismiss()));panel.addView(head);
        drawerEntry(panel,"plus","新建世界",()->screen("create"));
        drawerEntry(panel,"compass","发现题材",()->screen("discover"));
        drawerEntry(panel,"book","书架",()->screen("saves"));
        if(view!=null) drawerEntry(panel,"details","状态、关系与背包",()->screen("panel"));
        panel.addView(space(10));line(panel);
        TextView recent=text("最近的世界",13,MUTED);pad(recent,12,14);panel.addView(recent);
        ScrollView list=new ScrollView(this);LinearLayout items=col();list.addView(items,-1,-2);
        panel.addView(list,new LinearLayout.LayoutParams(-1,0,1));
        line(panel);drawerEntry(panel,"settings","设置",()->screen("settings"));
        drawer.setContentView(panel);
        Window w=drawer.getWindow();w.setGravity(Gravity.START|Gravity.TOP);
        w.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
        w.setDimAmount(.54f);drawer.setCanceledOnTouchOutside(true);drawer.show();
        w.setLayout(Math.min(dp(340),Math.round(getResources().getDisplayMetrics().widthPixels*.86f)),-1);
        Dialog showing=drawer;
        TextView loading=text("正在读取…",14,MUTED);pad(loading,12,6);items.addView(loading);
        // Loading a large shelf should never block the menu.
        worker.execute(()->{
            try{
                JSONArray worlds=PythonBridge.invoke(getApplicationContext(),obj("op","shelf")).getJSONArray("worlds");
                runOnUiThread(()->{
                    if(!showing.isShowing()||isDestroyed())return;
                    if(worlds.length()==0){loading.setText("新建后，世界会出现在这里。");return;}
                    items.removeAllViews();
                    for(int i=0;i<worlds.length();i++)book(items,worlds.optJSONObject(i),showing);
                });
            }catch(Exception ex){runOnUiThread(()->loading.setText("无法读取，点书架重试。"));}
        });
    }
    void book(LinearLayout parent,JSONObject entry,Dialog sheet) {
        String id=entry.optString("id");
        LinearLayout book=col();pad(book,12,12);
        boolean active=current.equals(id);
        book.setBackground(ripple(active?TINT:sheet==null?CARD:Color.TRANSPARENT,13));
        book.addView(label(entry.optString("title"),16,active?ACCENT:TEXT));
        margin(book,text(entry.optString("genre")+"  ·  "+("ultra".equals(entry.optString("mode"))?"标准":"真实"),13,MUTED),5,0);
        click(book,()->{if(sheet!=null)sheet.dismiss();if(active&&view!=null)screen("reader");else open(id);});
        if(sheet==null){
            Button manage=btn("管理世界",()->manageWorld(entry));manage.setContentDescription("管理"+entry.optString("title"));
            margin(book,manage,9,0);
        }
        margin(parent,book,1,6);
    }
    void manageWorld(JSONObject entry){
        if(busy)return;
        final String id=entry.optString("id"),name=entry.optString("title");
        new AlertDialog.Builder(this).setTitle(name+" · 世界管理")
          .setItems(new String[]{"重命名","移入回收站"},(d,choice)->{
            if(choice==0){
                EditText editor=new EditText(this);editor.setSingleLine(true);editor.setText(name);
                editor.setSelectAllOnFocus(true);editor.setSaveEnabled(false);
                editor.setFilters(new android.text.InputFilter[]{new android.text.InputFilter.LengthFilter(160)});
                LinearLayout box=col();pad(box,18,12);box.addView(editor,-1,-2);
                AlertDialog rename=new AlertDialog.Builder(this).setTitle("重命名世界").setMessage("仅改书架书名，原世界历史不受影响。").setView(box).setNegativeButton("取消",null).setPositiveButton("保存",null).create();
                rename.setOnShowListener(event->rename.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(v->{
                  String title=editor.getText().toString().trim();
                  if(title.isEmpty()||title.codePointCount(0,title.length())>80){editor.setError("请输入1–80字");return;}
                  rename.dismiss();req(obj("op","world_rename","id",id,"title",title),r->{
                    if(current.equals(id)&&view!=null)view.put("title",r.optString("title_override"));
                    screen("saves");toast("世界已重命名");
                  });
                }));
                rename.show();
            }else{
                new AlertDialog.Builder(this).setTitle("移入回收站？").setMessage("「"+name+"」会从书架隐藏，当前世界若正在打开会退出。进度、对话、账单及存档原文件全部保留，可从回收站恢复。")
                  .setNegativeButton("取消",null).setPositiveButton("移入回收站",(dialog,w)->req(obj("op","world_archive","id",id,"confirmed",true),r->{
                    if(current.equals(id)){current="";view=null;story.switchTo("");getPreferences(0).edit().remove("last_world").apply();}
                    screen("saves");toast("已移入回收站，可恢复");
                  })).show();
            }
          }).setNegativeButton("关闭",null).show();
    }
    void recycle(JSONArray archived){
        if(archived==null||archived.length()==0)return;
        section("回收站 · "+archived.length()+" 个世界");
        caption("已隐藏的世界仍保存在本机，恢复后可以继续游戏。");
        for(int i=0;i<archived.length();i++){
            JSONObject entry=archived.optJSONObject(i);if(entry==null)continue;
            LinearLayout row=row();pad(row,12,6);row.setBackground(bg(CARD,12));flex(row,label(entry.optString("title"),15,TEXT));
            Button restore=btn("恢复",()->req(obj("op","world_restore","id",entry.optString("id")),r->{screen("saves");toast("已恢复到书架");}));
            restore.setContentDescription("恢复"+entry.optString("title"));row.addView(restore);margin(body,row,4,4);
        }
    }
    void shelf(){
        req(obj("op","shelf"),r->{
            JSONArray worlds=r.getJSONArray("worlds");
            if(worlds.length()==0)caption("书架还是空的。确认开篇后，世界会自动保存在这里。");
            for(int i=0;i<worlds.length();i++)book(body,worlds.getJSONObject(i),null);
            margin(body,primary("新建世界",()->screen("create")),8,8);
            add("从文件导入世界",this::startImport);
            recycle(r.optJSONArray("archived_worlds"));
            runJob("读取旧档…",()->obj("old",legacy.list()),oldResult->{
                JSONArray old=oldResult.getJSONArray("old");
                if(old.length()>0)section("旧存档 · 只读");
                for(int i=0;i<old.length();i++){
                    JSONObject oldw=old.getJSONObject(i);
                    add(oldw.optString("title"),()->runJob("正在读取…",()->{
                        JSONArray es=legacy.events(oldw.optString("id"));
                        StringBuilder t=new StringBuilder(oldw.optString("opening"));
                        for(int k=0;k<es.length();k++){
                            JSONObject e=es.optJSONObject(k);
                            t.append("\n\n").append(e.optString("narrative",e.optString("text")));
                        }
                        return obj("text",t.toString());
                    },result->new AlertDialog.Builder(this).setTitle(oldw.optString("title"))
                        .setMessage(result.optString("text")).setPositiveButton("返回",null).show(),null));
                }
            },null);
        });
    }
 void startImport(){
  new AlertDialog.Builder(this).setTitle("从备份新建存档？").setMessage("请选择你自己导出的文字世界 JSON。原有世界不会被覆盖，导入不调用 AI。")
   .setNegativeButton("取消",null).setPositiveButton("选择文件",(d,v)->{try{startActivityForResult(GameBackup.source(),GameBackup.OPEN);}catch(Exception e){toast("此设备没有可用的系统文件选择器。");}}).show();
 }
 void startExport(){final String id=current;if(id==null||!id.matches("[0-9a-f]{32}"))return;
  new AlertDialog.Builder(this).setTitle("导出完整世界备份？").setMessage("文件含所有人物的私密信息与隐藏剧情，请保存在你信任的位置，不要随意分享。不包含密钥、账单、偏好或助手聊天。")
   .setNegativeButton("取消",null).setPositiveButton("选择位置",(d,v)->{try{pendingBackupWorld=id;startActivityForResult(GameBackup.destination(id),GameBackup.SAVE);}catch(Exception e){pendingBackupWorld="";toast("此设备没有可用的系统文件选择器。");}}).show();
 }
 @Override protected void onActivityResult(int request,int result,android.content.Intent data){
  super.onActivityResult(request,result,data);if(request!=GameBackup.OPEN&&request!=GameBackup.SAVE)return;
  final String original=pendingBackupWorld;pendingBackupWorld="";if(result!=RESULT_OK||data==null||data.getData()==null)return;
  final android.net.Uri u=data.getData();if(request==GameBackup.SAVE&&!original.matches("[0-9a-f]{32}")){toast("导出未开始，请重新选择当前世界。");return;}
  busy=true;toast(request==GameBackup.OPEN?"正在核对并重放存档…":"正在导出世界…");
  final Context app=getApplicationContext();worker.execute(()->{try{String id="";
   if(request==GameBackup.OPEN)id=GameBackup.read(app,u);else GameBackup.write(app,u,original);
   final String fresh=id;runOnUiThread(()->{busy=false;if(isFinishing()||isDestroyed())return;
    if(request==GameBackup.OPEN){toast("已导入为独立存档。");open(fresh);}else toast("世界备份已写入所选位置。");});
  }catch(Exception|UnsatisfiedLinkError e){runOnUiThread(()->{busy=false;if(!isFinishing()&&!isDestroyed())toast(request==GameBackup.OPEN?"无法导入：请核对文件完整性、格式和 16 MiB 上限。旧世界未被覆盖。":"导出失败；所选文件可能不完整，请重新选择位置。");});}});
 }

    void readStyle() {
        LinearLayout c=col();pad(c,22,12);
        String sample=view==null?"夜色落在窗前，远处传来脚步声。\n你放下手里的书，朝门外望去。":view.optString("text");
        TextView preview=text(sample,readSize,TEXT);preview.setMaxLines(3);preview.setEllipsize(TextUtils.TruncateAt.END);
        pad(preview,14,12);preview.setBackground(bg(BG,14));margin(c,preview,2,14);
        int[] values={readSize,leading};
        for(int i=0;i<2;i++){
            int slot=i;
            LinearLayout r=row();TextView display=text("",16,TEXT);flex(r,display);
            Runnable update=()->{
                display.setText((slot==0?"字号  ":"行距  ")+values[slot]+(slot==0?" sp":" dp"));
                preview.setTextSize(values[0]);preview.setLineSpacing(dp(values[1]),1);
            };
            for(int sign:new int[]{-1,1}){
                Button b=btn(sign<0?"−":"＋",()->{
                    values[slot]=Math.max(slot==0?14:2,Math.min(slot==0?28:16,values[slot]+sign));
                    update.run();
                });
                b.setContentDescription((sign<0?"减小":"增大")+(slot==0?"字号":"行距"));
                r.addView(space(10));r.addView(b,dp(48),-2);
            }
            update.run();margin(c,r,3,3);
        }
        new AlertDialog.Builder(this).setTitle("阅读排版").setView(c)
            .setNegativeButton("取消",null).setPositiveButton("应用",(d,x)->{
                readSize=values[0];leading=values[1];
                getPreferences(0).edit().putInt("font",readSize).putInt("leading",leading).apply();
                if("reader".equals(page))story.restyle();else toast("排版已保存");
            }).show();
    }
    @Override public void onBackPressed(){
        if(busy){toast("请等当前操作完成");return;}
        if("create".equals(page)&&create.back())return;
        if("theme".equals(page)){screen("settings");return;}
        if("reader".equals(page)||"empty".equals(page)||"boot".equals(page))super.onBackPressed();
        else screen(view!=null?"reader":"empty");
    }
 boolean online(JSONObject q){if(!useApi||key.isEmpty()){toast("请先在设置验证 DeepSeek；没有发起模型请求。");return false;}try{q.put("online",true).put("key",key).put("model",modelId);return true;}catch(Exception e){return false;}}
 String previewDetails(JSONObject d){if(d==null)return "";StringBuilder sb=new StringBuilder();String[] keys={"places","people","organizations","history","rules","warnings"};String[] labels={"地点","人物","势力","历史","规则","提醒"};for(int i=0;i<keys.length;i++){JSONArray a=d.optJSONArray(keys[i]);if(a==null||a.length()==0)continue;ArrayList<String> out=new ArrayList<>();for(int k=0;k<Math.min(4,a.length());k++){JSONObject it=a.optJSONObject(k);String val=it==null?a.optString(k):it.optString("name",it.optString("label",it.optString("text","")));if(!val.isEmpty())out.add(val);}if(!out.isEmpty())sb.append(labels[i]).append("：").append(android.text.TextUtils.join("、",out)).append("\n");}return sb.toString();}
 String literaryReason(String reason){
  switch(reason){
   case "provider_auth":return "API 密钥未通过身份验证（401），请在设置核对。";
   case "provider_balance":return "DeepSeek 余额不足（402）。";
   case "provider_forbidden":return "服务拒绝访问（403），请核对模型权限。";
   case "provider_rate_limit":return "模型暂时限流（429），可稍后手动重试。";
   case "provider_model_missing":return "模型不可用（404），请核对模型 ID。";
   case "provider_unavailable":return "DeepSeek 服务暂不可用。";
   case "provider_cancelled":return "已停止后续生成，已结算行动保留；已有用量照实记录。";
   case "provider_stream_incomplete":case "provider_stream_interrupted":case "provider_stream_error":case "provider_callback_failed":return "流式连接中断，保留实际收到且可用的正文。";
   case "provider_timeout":return "模型请求超时；已发送的请求可能计费。";
   case "provider_network":return "网络连接失败。";
   case "provider_budget":return "本机日/回合预算拦截，未发送该请求。";
   case "provider_format":case "provider_format_or_empty":return "模型返回格式不可解析，未采用不可靠正文。";
   case "provider_empty":return "模型未返回正文。";
   case "provider_truncated":return "模型输出被截断，未找到完整可用段落。";
   case "provider_filtered":return "模型服务过滤了输出。";
   case "provider_bad_request":return "模型拒绝本次请求参数。";
   case "provider_http":return "模型服务返回 HTTP 错误。";
   case "provider_failure":case "provider_or_protocol_failure":return "模型返回未得到可用正文，保留事实稿，不自动重试。";
   case "interrupted_no_retry":return "上次生成已中断，可能已计费，不自动重试。";
   case "source_ref":case "unlinked_prose":case "unsupported_observation":case "review_rejected":case "missing_current_event_or_quote":return "返回正文缺少事实依据或未通过审核，保留原文。";
   case "input_budget":return "本段材料超出上下文上限，未发送。";
   case "review_budget":return "校对请求额度不足，保留原稿。";
   case "quality_regression":return "表达质量检查未通过。";
   case "observer_style_not_supported":case "viewer_required":return "小说化仅支持当前角色可知视角。";
   case "local_presentation_failure":return "本机正文处理未完成，已保留世界和原文。";
   default:return "没有足够可核对的依据，保留事实版本。";
  }
 }
 String clockTime(int m){return String.format(Locale.ROOT,"第 %d 天   %02d:%02d",1+m/1440,m%1440/60,m%60);}
 static String verifyKey(String key)throws Exception{javax.net.ssl.HttpsURLConnection c=(javax.net.ssl.HttpsURLConnection)new java.net.URL("https://api.deepseek.com/models").openConnection();c.setInstanceFollowRedirects(false);c.setConnectTimeout(10000);c.setReadTimeout(15000);c.setRequestProperty("Authorization","Bearer "+key);try{int code=c.getResponseCode();if(code!=200)throw new java.io.IOException("HTTP "+code);java.io.ByteArrayOutputStream o=new java.io.ByteArrayOutputStream();try(java.io.InputStream in=c.getInputStream()){byte[] b=new byte[4096];int n;while((n=in.read(b))!=-1){if(o.size()+n>65536)throw new java.io.IOException("异常的模型列表");o.write(b,0,n);}}JSONArray a=new JSONObject(o.toString("UTF-8")).getJSONArray("data");for(String prefer:new String[]{"deepseek-flash","deepseek-v4-flash","deepseek-v4-pro","deepseek-chat"})for(int i=0;i<a.length();i++)if(prefer.equals(a.getJSONObject(i).optString("id")))return prefer;throw new java.io.IOException("未找到支持的通用模型；没有启用付费调用");}finally{c.disconnect();}}
}
