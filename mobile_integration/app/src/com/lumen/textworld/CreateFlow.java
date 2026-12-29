package com.lumen.textworld;

import android.app.AlertDialog;
import android.graphics.Typeface;
import android.os.Bundle;
import android.text.Editable;
import android.text.InputFilter;
import android.text.InputType;
import android.text.TextUtils;
import android.text.TextWatcher;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.Switch;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.LinkedHashSet;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.function.Consumer;

import static com.lumen.textworld.MainActivity.obj;
import static com.lumen.textworld.MainActivity.strs;

/** A draft belongs to the Activity. Only a confirmed preview token may create a save. */
final class CreateFlow {
    private static final String[] STEPS = {"选择题材", "角色设定", "预览开篇"};
    private static final String[] FIELDS = {
            "gender", "age", "appearance", "personality", "background", "identity", "talents", "abilities", "extra"
    };
    private static final String[] LABELS = {
            "性别", "年龄", "外貌", "性格", "出身背景", "初始身份", "天赋", "能力", "补充设定"
    };
    private static final String[] MODES = {"标准 · 单总代理", "真实 · 独立 NPC"};

    private final MainActivity a;
    private Bundle draft = new Bundle();
    private int step;
    private JSONObject candidate;
    private boolean expanded;
    private LoadingCard loading;

    CreateFlow(MainActivity activity) {
        a = activity;
        preset("东方仙侠", "凡人修仙");
    }

    // Switching to a different recommendation keeps the player's authored text.
    void preset(String family, String subtype) {
        if (!subtype.equals(value("subgenre")) || !family.equals(value("family"))) {
            draft.putString("family", family);
            draft.putString("subgenre", subtype);
            draft.putString("entry", "穿书反派".equals(subtype) ? "穿书" : "原住民");
            draft.putBoolean("system", "宗门收徒".equals(subtype));
        }
        step = 0;
        candidate = null;
        expanded = false;
    }

    void save(Bundle state) {
        state.putBundle("create.draft", new Bundle(draft));
        // Tokens only live inside the current Python interpreter.
        state.putInt("create.step", Math.min(step, 1));
        state.putBoolean("create.expanded", expanded);
    }

    void restore(Bundle state) {
        if (state == null || state.getBundle("create.draft") == null) return;
        draft = state.getBundle("create.draft");
        step = state.getInt("create.step");
        expanded = state.getBoolean("create.expanded");
        candidate = null;
    }

    private String value(String key) {
        return draft.getString(key, "").trim();
    }

    private void go(int next) {
        step = next;
        if (next != 2) candidate = null;
        a.screen("create");
    }

    boolean back() {
        if (step == 0) return false;
        go(step - 1);
        return true;
    }

    void render() throws Exception {
        LinearLayout progress = a.row();
        progress.setContentDescription("第 " + (step + 1) + " 步，共 3 步");
        for (int i = 0; i < STEPS.length; i++) {
            View segment = new View(a);
            segment.setBackground(a.bg(i <= step ? a.ACCENT : a.CARD, 2));
            LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(0, a.dp(3), 1);
            if (i > 0) p.leftMargin = a.dp(6);
            progress.addView(segment, p);
        }
        a.margin(a.body, progress, 10, 14);
        a.heading(STEPS[step]);
        if (step == 0) world();
        else if (step == 1) player();
        else review();
    }

    private void label(LinearLayout parent, String title) {
        a.margin(parent, a.text(title, 13, a.MUTED), 9, 4);
    }

    private void write(LinearLayout parent, String key, String title, String hint,
                           boolean multi, int limit) {
        LinearLayout top=a.row();TextView captionView=a.text(title,13,a.MUTED);a.flex(top,captionView);
        Button dice=a.btn("随机",()->randomize(key));dice.setContentDescription("随机"+title);
        top.addView(dice,a.dp(65),a.dp(44));a.margin(parent,top,7,2);
        EditText editor = new EditText(a);
        editor.setHint(hint);
        editor.setHintTextColor(a.MUTED);
        editor.setTextColor(a.TEXT);
        editor.setTextSize(16);
        editor.setBackground(a.bg(a.CARD, 12));
        a.pad(editor, 14, 12);
        editor.setMinHeight(a.dp(48));
        if ("age".equals(key)) editor.setInputType(InputType.TYPE_CLASS_NUMBER);
        else if (multi) {
            editor.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_MULTI_LINE);
            editor.setMinLines("source".equals(key) ? 3 : 2);
            editor.setGravity(Gravity.TOP | Gravity.START);
        } else editor.setSingleLine(true);
        // The bridge measures codepoints. Allow for UTF-16 surrogate pairs here.
        editor.setFilters(new InputFilter[]{new InputFilter.LengthFilter(limit * 2)});
        editor.setText(draft.getString(key, ""));
        editor.setId(View.generateViewId());
        editor.setSaveEnabled(false);
        captionView.setLabelFor(editor.getId());
        editor.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) {}
            @Override public void onTextChanged(CharSequence s, int start, int before, int count) {}
            @Override public void afterTextChanged(Editable s) {
                draft.putString(key, s.toString());
            }
        });
        a.margin(parent, editor, 0, 4);
    }

    private void select(LinearLayout parent, String title, String[] options, String selected,
                          Consumer<String> onChoice) {
        final Button button = a.btn("", () -> {});
        Consumer<String> show = name -> {
            button.setText(title + "     " + name);
            button.setContentDescription(title + "，" + name + "，点按更改");
            button.setTag(name);
        };
        show.accept(selected);
        button.setCompoundDrawablesWithIntrinsicBounds(null, null, new Marks("down", a.MUTED, a.dp(18)), null);
        button.setGravity(Gravity.CENTER_VERTICAL | Gravity.START);
        a.pad(button, 14, 10);
        button.setOnClickListener(v -> {
            if (a.busy) return;
            final String before=String.valueOf(button.getTag());
            ChoiceSheet.show(a,title,options,before,name->{
                if (name.equals(before)) return;
                show.accept(name);
                onChoice.accept(name);
            });
        });
        a.margin(parent, button, 5, 4);
    }

    private void world() throws Exception {
        JSONObject families = a.catalog.getJSONObject("families");
        String family=value("family");
        a.margin(a.body,a.primary("全部随机",this::randomAll),3,10);
        LinearLayout genreHub=a.col();
        TextView categoryLabel=a.text("世界题材",12,a.MUTED);
        a.margin(genreHub,categoryLabel,2,3);
        Button pick=a.btn(family+"  /  "+value("subgenre"),()->ChoiceSheet.genres(a,families,
                value("family"),value("subgenre"),(name,genre)->{
                    if(name.equals(value("family"))&&genre.equals(value("subgenre")))return;
                    preset(name,genre);go(0);
                }));
        pick.setGravity(Gravity.CENTER_VERTICAL|Gravity.START);
        a.pad(pick,15,12);
        pick.setTextSize(17);
        pick.setTypeface(Typeface.DEFAULT_BOLD);
        pick.setCompoundDrawablesWithIntrinsicBounds(null,null,new Marks("down",a.MUTED,a.dp(18)),null);
        pick.setContentDescription("选择世界题材，当前"+family+"，"+value("subgenre"));
        a.margin(genreHub,pick,2,5);
        a.margin(genreHub,a.text("从一级分类选择子题材，再确认进入；角色和手填设定仍可修改。",12,a.MUTED),2,5);
        LinearLayout randomRow=a.row();
        randomRow.addView(a.btn("随机分类",()->randomize("family")),new LinearLayout.LayoutParams(0,-2,1));
        LinearLayout.LayoutParams rr=new LinearLayout.LayoutParams(0,-2,1);rr.leftMargin=a.dp(8);
        randomRow.addView(a.btn("随机子题材",()->randomize("subgenre")),rr);
        a.margin(genreHub,randomRow,5,5);
        a.margin(a.body,genreHub,2,9);
        write(a.body, "title", "书名", "选填，默认「" + value("subgenre") + "世界」", false, 80);
        write(a.body, "source", "故事起点", "选填，写下故事发生的地方、时间和眼前的事…", true, 4000);
        a.margin(a.body, a.primary("下一步 · 角色设定", () -> {
            if (valid("title", "书名", 80) && valid("source", "故事起点", 4000)) go(1);
        }), 18, 10);
    }

    private void player() throws Exception {
        a.caption(value("family") + "   /   " + value("subgenre"));
        a.margin(a.body,a.primary("全部随机",this::randomAll),3,7);
        a.margin(a.body,a.btn("随机角色全部字段",()->randomize("name","gender","age","appearance","personality","background","identity","talents","abilities","extra")),2,3);
        write(a.body, "name", "角色姓名", "留空随机生成", false, 600);
        select(a.body, "进入方式", strs(a.catalog.getJSONArray("entry")), value("entry"), entry -> {
            draft.putString("entry", entry);
            go(1);
        });
        a.margin(a.body,a.btn("随机进入方式",()->randomize("entry")),2,3);
        if ("穿书".equals(value("entry"))) {
            write(a.body, "book_memory", "原著记忆 · 必填", "你记得原著里发生过什么？", true, 800);
        } else if ("重生".equals(value("entry"))) {
            write(a.body, "rebirth_at", "重生时间 · 必填", "例如，离开家乡前一天", false, 80);
        }

        Switch system = new Switch(a);
        system.setText("开启系统");
        system.setTextSize(16);
        system.setTextColor(a.TEXT);
        system.setMinHeight(a.dp(48));
        system.setChecked(draft.getBoolean("system"));
        system.setOnCheckedChangeListener((button, checked) -> draft.putBoolean("system", checked));
        a.margin(a.body, system, 4, 0);
        a.caption("开启后可接任务、赚贡献点并兑换物资。");
        a.margin(a.body,a.btn("随机是否开启系统",()->randomize("system")),2,4);

        LinearLayout extra = a.col();
        Button more = a.btn("", () -> {});
        Runnable refresh = () -> {
            more.setText(expanded ? "收起更多设定  −" : "角色细节、剧情标签与运行设置  ＋");
            extra.setVisibility(expanded ? View.VISIBLE : View.GONE);
        };
        more.setOnClickListener(v -> {
            if (a.busy) return;
            expanded = !expanded;
            refresh.run();
        });
        refresh.run();
        a.margin(a.body, more, 4, 4);
        a.margin(a.body, extra, 0, 4);
        advanced(extra);
        actions("上一步", "预览开篇", () -> preview(false));
        a.margin(a.body, a.btn("用 AI 预览 · 1 次请求", () -> preview(true)), 3, 6);
        a.caption("默认使用本机规则。确认进入后才会创建存档。");
    }

    private void advanced(LinearLayout extra) throws Exception {
        Switch survival=new Switch(a);
        survival.setText("生存规则");survival.setTextColor(a.TEXT);survival.setTextSize(16);
        survival.setMinHeight(a.dp(48));survival.setChecked(draft.getBoolean("survival",false));
        survival.setOnCheckedChangeListener((button,enabled)->draft.putBoolean("survival",enabled));
        a.margin(extra,survival,4,0);
        a.margin(extra,a.text("默认托管日常起居。开启后，饮食和休息会随时间影响角色。创建后沿用该规则。",13,a.MUTED),1,8);
        select(extra, "难度", strs(a.catalog.getJSONArray("difficulty")), draft.getString("difficulty", "普通"),
                difficulty -> draft.putString("difficulty", difficulty));
        a.margin(extra,a.btn("随机难度",()->randomize("difficulty")),2,4);
        select(extra, "运行模式", MODES, MODES[draft.getInt("mode")],
                mode -> draft.putInt("mode", mode.equals(MODES[1]) ? 1 : 0));
        a.margin(extra, a.text("联网使用真实模式时，每名被唤醒的角色可能单独计费。", 13, a.MUTED), 0, 6);

        JSONArray tags = a.catalog.optJSONArray("tags");
        if (tags != null) {
            ArrayList<String> choices = new ArrayList<>(Arrays.asList(strs(tags)));
            choices.remove("系统");
            Button pick = a.btn("", () -> {});
            Runnable update = () -> pick.setText("剧情标签   " +
                    (creativeTags().isEmpty() ? "选填，可多选" : TextUtils.join("、", creativeTags())) + "   ›");
            update.run();
            pick.setOnClickListener(v -> {
                if (a.busy) return;
                ChoiceSheet.multi(a,"剧情标签",choices,creativeTags(),selected->{
                    if(draft.getBoolean("system")&&tags().contains("系统")) selected.add("系统");
                    draft.putStringArrayList("tags",selected);
                    update.run();
                });
            });
            a.margin(extra, pick, 3, 6);
            a.margin(extra,a.btn("随机多个剧情标签",()->randomize("tags")),2,4);
        }
        for (int i = 0; i < FIELDS.length; i++) {
            write(extra, FIELDS[i], LABELS[i], i == 1 ? "选填，0–2000 岁" : "选填", i >= 2, 500);
        }
    }

    private ArrayList<String> tags() {
        ArrayList<String> selected = draft.getStringArrayList("tags");
        ArrayList<String> safe=selected==null ? new ArrayList<>() : new ArrayList<>(selected);
        // System uses its own switch; disabling it must not retain a conflicting random tag.
        if(!draft.getBoolean("system"))safe.remove("系统");
        return safe;
    }

    private ArrayList<String> creativeTags() {
        ArrayList<String> labels=tags();labels.remove("系统");return labels;
    }

    private void actions(String backLabel, String nextLabel, Runnable next) {
        LinearLayout row = a.row();
        row.addView(a.btn(backLabel, this::back), new LinearLayout.LayoutParams(0, -2, 1));
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(0, -2, 2);
        p.leftMargin = a.dp(8);
        row.addView(a.primary(nextLabel, next), p);
        if (step == 2) {
            a.pad(a.dock, 20, 10);
            a.dock.setBackgroundColor(a.BAR);
            a.margin(a.dock, row, 0, 0);
        } else a.margin(a.body, row, 14, 6);
    }

    private boolean valid(String key, String label, int max) {
        String s = value(key);
        if (s.codePointCount(0, s.length()) <= max) return true;
        a.toast(label + "请控制在 " + max + " 字以内");
        return false;
    }

    private boolean validPlayer() {
        if (!valid("name", "姓名", 600)) return false;
        boolean book = "穿书".equals(value("entry"));
        if (book || "重生".equals(value("entry"))) {
            String key = book ? "book_memory" : "rebirth_at";
            String label = book ? "原著记忆" : "重生时间";
            if (value(key).isEmpty()) {
                a.toast("请先填写" + label);
                return false;
            }
            if (!valid(key, label, book ? 800 : 80)) return false;
        }
        for (int i = 0; i < FIELDS.length; i++) if (!valid(FIELDS[i], LABELS[i], 500)) return false;
        if (!value("age").isEmpty()) {
            try {
                int age = Integer.parseInt(value("age"));
                if (age < 0 || age > 2000) throw new NumberFormatException();
            } catch (NumberFormatException e) {
                a.toast("年龄请输入 0 到 2000 之间的整数");
                return false;
            }
        }
        return true;
    }

    private JSONObject request(boolean ai) throws Exception {
        JSONObject config=config();
        String source=value("source");if(source.isEmpty())source="我想进入一个"+value("subgenre")+"世界。";
        return obj("op","preview","source",source,"config",config,"engine",ai?"model":"rules",
                "daily_life",draft.getBoolean("survival",false)?"survival-v1":"story-v1");
    }

    private JSONObject config() throws Exception {
        JSONObject character = obj();
        String name = value("name");
        if (!name.isEmpty()) character.put("name", name);
        for (String key : FIELDS) {
            String raw = value(key);
            if (raw.isEmpty()) continue;
            if (key.equals("age")) character.put(key, Integer.parseInt(raw));
            else character.put(key, raw);
        }
        String entry = value("entry");
        JSONObject config = obj("family", value("family"), "subgenre", value("subgenre"),
                "system", draft.getBoolean("system"), "difficulty", draft.getString("difficulty", "普通"),
                "entry", entry, "random_profile", name.isEmpty(), "character", character,
                "tags", new JSONArray(tags()));
        if (!value("title").isEmpty()) config.put("title", value("title"));
        if ("穿书".equals(entry)) config.put("book_memory", value("book_memory"));
        if ("重生".equals(entry)) config.put("rebirth_at", value("rebirth_at"));
        if(!value("randomized_values").isEmpty())config.put("randomized_values",new JSONObject(value("randomized_values")));
        return config;
    }
    private void randomAll(){
        new AlertDialog.Builder(a).setTitle("重新随机整个世界和角色？").setMessage("将替换当前草稿中的题材、剧情标签和角色设定，不创建存档、不调用模型。可继续编辑。")
          .setNegativeButton("取消",null).setPositiveButton("全部随机",(d,i)->randomize("all","family","subgenre")).show();
    }
    private void randomize(String... fields){
        try{
            JSONObject cfg=config();String before=cfg.toString(),source=value("source");
            a.req(obj("op","randomize","source",source,"config",cfg,"fields",new JSONArray(Arrays.asList(fields))),r->{
                if(!before.equals(config().toString())||!source.equals(value("source"))){a.toast("草稿已修改，请重新随机");return;}
                JSONObject c=r.getJSONObject("config");JSONObject person=c.optJSONObject("character");
                for(String k:new String[]{"family","subgenre","entry","difficulty","title","book_memory","rebirth_at"}){
                    draft.putString(k,c.optString(k,""));
                }
                for(String k:FIELDS)draft.putString(k,person==null?"":person.optString(k,""));
                draft.putString("name",person==null?"":person.optString("name",""));
                draft.putString("source",r.optString("source",source));draft.putBoolean("system",c.optBoolean("system"));
                ArrayList<String> t=new ArrayList<>();JSONArray labels=c.optJSONArray("tags");if(labels!=null)t.addAll(Arrays.asList(strs(labels)));draft.putStringArrayList("tags",t);
                JSONObject provenance=c.optJSONObject("randomized_values"); draft.putString("randomized_values",provenance==null?"":provenance.toString());
                candidate=null;if(step==1)expanded=true;a.screen("create");a.toast("随机候选已填入，可继续修改");
            });
        }catch(Exception ex){a.toast("请先核对年龄或当前草稿格式");}
    }

    /** Native, indeterminate progress strip. It reflects request/engine
     * phases only. No fabricated percentages, timers, token counts or ETA. */
    private final class LoadingCard {
        final LinearLayout strip;
        final TextView heading,detail;
        final ProgressBar spinner;
        final LinkedHashMap<View,Boolean> locked=new LinkedHashMap<>();
        boolean closed;
        LoadingCard(String stage,String context){
            a.hideKeyboard();
            // Existing draft views stay mounted and visible, but cannot be
            // modified or re-submitted while their request is in flight.
            lock(a.body);lock(a.dock);
            strip=a.col();a.pad(strip,14,11);strip.setBackground(a.bg(a.BAR,13));
            LinearLayout row=a.row();row.setGravity(Gravity.CENTER_VERTICAL);
            spinner=new ProgressBar(a,null,android.R.attr.progressBarStyleSmall);
            spinner.setIndeterminate(true);a.styleControl(spinner);
            spinner.setContentDescription("正在进行，进度不确定");
            LinearLayout.LayoutParams spin=new LinearLayout.LayoutParams(a.dp(26),a.dp(26));
            spin.rightMargin=a.dp(12);row.addView(spinner,spin);
            LinearLayout words=a.col();heading=a.label(stage,15,a.TEXT);
            heading.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
            words.addView(heading);detail=a.text(context,12,a.MUTED);a.margin(words,detail,4,0);
            row.addView(words,new LinearLayout.LayoutParams(0,-2,1));strip.addView(row,-1,-2);
            LinearLayout.LayoutParams params=new LinearLayout.LayoutParams(-1,-2);
            params.setMargins(a.dp(14),a.dp(6),a.dp(14),a.dp(8));
            a.dock.addView(strip,0,params);
        }
        private void lock(View view){
            if(view==null)return;
            if(view instanceof EditText||view instanceof Button||view instanceof android.widget.CompoundButton||view.isClickable()){
                locked.put(view,view.isEnabled());view.setEnabled(false);
            }
            if(view instanceof ViewGroup){
                ViewGroup group=(ViewGroup)view;
                for(int i=0;i<group.getChildCount();i++)lock(group.getChildAt(i));
            }
        }
        void phase(String stage,String context){
            if(closed||!strip.isAttachedToWindow())return;
            heading.setText(stage);detail.setText(context);
        }
        void finish(){
            if(closed)return;closed=true;
            spinner.setVisibility(View.GONE);
            if(strip.getParent() instanceof ViewGroup)((ViewGroup)strip.getParent()).removeView(strip);
            for(Map.Entry<View,Boolean> row:locked.entrySet())row.getKey().setEnabled(row.getValue());
            locked.clear();if(loading==this)loading=null;
        }
    }
    private LoadingCard beginLoading(String phase,String context){
        if(a.busy||loading!=null){a.toast("当前世界正在处理，请稍候。");return null;}
        loading=new LoadingCard(phase,context);return loading;
    }

    private void preview(boolean ai) {
        if (a.busy||loading!=null||!validPlayer()) return;
        if (!ai) {
            submit(false);
            return;
        }
        if (!a.useApi) {
            new AlertDialog.Builder(a).setTitle("先验证 DeepSeek")
                    .setMessage("设置完成后可回到这里继续，已填写的内容会保留。")
                    .setNegativeButton("取消", null)
                    .setPositiveButton("去设置", (d, v) -> a.screen("settings")).show();
            return;
        }
        new AlertDialog.Builder(a).setTitle("使用一次 DeepSeek 请求？")
                .setMessage("将本次填写的世界和角色设定发送给 DeepSeek 生成开篇，可能产生费用。失败后不会自动重试或改用本机规则。")
                .setNegativeButton("取消", null)
                .setPositiveButton("生成预览", (d, v) -> submit(true)).show();
    }

    private void submit(boolean ai) {
        if(a.busy||loading!=null)return;
        LoadingCard pending=null;
        try {
            JSONObject query=request(ai);String snapshot=query.toString();
            if(ai&&!a.online(query))return;
            pending=beginLoading("正在准备开篇",ai?
                    "等待 DeepSeek 返回结构化世界设定；此时尚未创建存档。":
                    "本机正在核对设定与世界规则；此时尚未创建存档。");
            if(pending==null)return;
            final LoadingCard wait=pending;
            a.runJob("正在准备开篇…",()->PythonBridge.invoke(a.getApplicationContext(),query),result->{
                wait.finish();
                // Never attach a stale candidate to a different draft.
                if(!validPlayer()||!snapshot.equals(request(ai).toString())){
                    a.toast("设定已变动，请重新预览");return;
                }
                if(result.optString("token").isEmpty()||result.optString("opening").isEmpty()){
                    a.problem("没有收到完整开篇；原草稿仍保留，请重新预览。");return;
                }
                candidate=result;go(2);
            },reason->{
                wait.finish();
                a.problem("开篇未生成，原草稿仍保留。"+(reason==null?"":"\n"+reason));
            });
        }catch(Exception|LinkageError e){
            if(pending!=null)pending.finish();a.toast("请检查输入的设定");
        }
    }

    private void review() throws Exception {
        a.caption(candidate.optString("generator"));
        TextView title = a.text(candidate.optString("title"), 21, a.TEXT);
        title.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        a.margin(a.body, title, 10, 6);
        TextView opening = a.text(candidate.optString("opening"), 18, a.TEXT);
        opening.setLineSpacing(a.dp(6), 1.12f);
        opening.setTextIsSelectable(true);
        a.margin(a.body, opening, 6, 16);
        JSONObject facts = candidate.optJSONObject("details");
        // The bridge includes the same notices both in details and at the top level.
        LinkedHashSet<String> warnings = new LinkedHashSet<>();
        if (facts != null) {
            String[] fields = {"places", "people", "organizations", "history", "rules"};
            String details = a.previewDetails(new JSONObject(facts, fields)).trim();
            if (!details.isEmpty()) a.margin(a.body, a.text(details, 15, a.MUTED), 0, 14);
        }
        for (JSONObject group : new JSONObject[]{candidate, facts}) {
            if (group == null || group.optJSONArray("warnings") == null) continue;
            warnings.addAll(Arrays.asList(strs(group.optJSONArray("warnings"))));
        }
        warnings.remove("");
        if (!warnings.isEmpty()) {
            a.caption("部分题材设定只影响叙事，具体限制请查看规则提醒。");
            a.margin(a.body, a.btn("查看规则提醒（" + warnings.size() + "）", () ->
                    new AlertDialog.Builder(a).setTitle("规则提醒")
                            .setMessage(TextUtils.join("\n\n", warnings))
                            .setPositiveButton("知道了", null).show()), 0, 14);
        }
        a.caption(MODES[draft.getInt("mode")] + "   ·   " + draft.getString("difficulty", "普通")
                + (draft.getBoolean("system") ? "   ·   已开启系统" : ""));
        a.caption("确认进入后，这个世界会保存在本机书架。");
        android.widget.CheckBox openNarrative=new android.widget.CheckBox(a);
        openNarrative.setText("联网小说化开篇（最多 2 次请求）");openNarrative.setTextColor(a.TEXT);
        openNarrative.setChecked(a.useApi);openNarrative.setVisibility(a.useApi?View.VISIBLE:View.GONE);a.margin(a.body,openNarrative,2,4);
        actions("修改","确认进入",()->createWorld(openNarrative.isChecked()));
    }

    private void createWorld(boolean narrative){
        if(a.busy||loading!=null||candidate==null||candidate.optString("token").isEmpty())return;
        String mode=draft.getInt("mode")==0?"ultra":"multi";
        JSONObject createRequest=obj("op","create","token",candidate.optString("token"),"mode",mode,"write_opening",narrative);
        if(narrative&&!a.online(createRequest))return;
        LoadingCard wait=beginLoading("正在建立世界","正在保存经过确认的世界、人物和初始资源。请勿重复提交。");
        if(wait==null)return;
        // Only the actual world-created event or create receipt can provide
        // an ID. Keep that binding even if literary rendering later fails.
        final String[] createdId={""};
        MainActivity.Done created=result->{
            String id=result.optString("id");
            if(!id.matches("[0-9a-f]{32}")){
                wait.finish();candidate=null;go(1);
                a.problem("未收到有效创建回执。请先查看本机书架是否已存在存档，再重新预览。");return;
            }
            createdId[0]=id;
            JSONArray publicationWarnings=result.optJSONArray("publication_warnings");
            if(publicationWarnings!=null&&publicationWarnings.length()>0)a.toast("世界已保存；"+publicationWarnings.optString(0));
            wait.phase("世界已建立","正在打开已保存的真实世界。");
            wait.finish();
            draft=new Bundle();preset("东方仙侠","凡人修仙");
            // A failed first read must not re-submit the creation token.
            retryOpen(id);
            a.open(id);
        };
        Consumer<String> failed=reason->{
            wait.finish();candidate=null;
            if(!createdId[0].isEmpty()){
                // Save exists. Keep draft fields but disable old confirmation.
                // Opening is safe to retry; world creation is not repeated.
                retryOpen(createdId[0]);
                a.problem("世界已真实建立，但开篇响应未完整结束。可直接打开已创建的世界。"+(reason==null?"":"\n"+reason));
            }else{
                go(1);
                a.problem("未取得完整创建回执，已保留原草稿。请先核对书架，再决定是否重新预览。"+(reason==null?"":"\n"+reason));
            }
        };
        if(!createRequest.optBoolean("online")){
            a.runJob("正在建立世界…",()->PythonBridge.invoke(a.getApplicationContext(),createRequest),created,failed);
            return;
        }
        LinearLayout card=a.col();a.pad(card,12,10);card.setBackground(a.bg(a.CARD,15));
        TextView stage=a.label("等待真实开篇…",14,a.ACCENT);card.addView(stage);
        TextView prose=a.text("",a.readSize,a.TEXT);prose.setTextIsSelectable(true);prose.setLineSpacing(a.dp(a.leading),1);
        a.margin(card,prose,7,5);a.margin(a.body,card,15,8);
        final int[] seen={0};
        PythonBridge.StreamSession stream=new PythonBridge.StreamSession(e->{
            if(a.isDestroyed()||a.isFinishing()||wait.closed)return;
            String kind=e.optString("type"),phase=e.optString("stage");
            if("phase".equals(kind)&&"creating".equals(phase)){
                wait.phase("正在建立世界","正在初始化经确认的世界与人物。");
            }else if("phase".equals(kind)&&"world_created".equals(phase)){
                String id=e.optString("world");
                if(id.matches("[0-9a-f]{32}")){
                    createdId[0]=id;a.getPreferences(0).edit().putString("last_world",id).apply();
                    wait.phase("世界已建立","存档已保存，正在准备联网小说开篇。");
                    stage.setText("世界已真实建立 · 正在准备开篇");a.streamPhase("世界已保存 · 准备开篇");
                }
            }else if("start".equals(kind)){
                wait.phase("正在生成开篇","接收真实模型段落，完成后将核对最终正文。");
                stage.setText("小说开篇 · 接收真实模型段落（暂稿）");prose.setText("");seen[0]=0;
                a.streamPhase("正在生成小说开篇…");
            }else if("paragraph".equals(kind)&&e.optInt("index",-1)>=seen[0]){
                boolean follow=a.scroll.getChildCount()>0&&a.scroll.getChildAt(0).getHeight()-a.scroll.getScrollY()-a.scroll.getHeight()<a.dp(100);
                if(prose.length()>0)prose.append("\n\n");prose.append(e.optString("text"));seen[0]=e.optInt("index")+1;
                if(follow)a.scroll.post(()->a.scroll.fullScroll(View.FOCUS_DOWN));
            }else if("final".equals(kind)){
                wait.phase("正在核对最终正文","只在实际请求完成后使用保存的正式开篇。");
                stage.setText("正在核对开篇 · 将用最终正文替换暂稿");a.streamPhase("正在保存最终开篇…");
            }
        });
        a.runStreamJob("正在建立世界…",stream,()->PythonBridge.invoke(a.getApplicationContext(),createRequest,stream),created,failed);
        a.scroll.post(()->a.scroll.fullScroll(View.FOCUS_DOWN));
    }
    private void retryOpen(String id){
        a.dock.removeAllViews();
        a.margin(a.dock,a.primary("打开已创建的世界",()->a.open(id)),0,0);
        a.margin(a.dock,a.btn("去书架核对",()->a.screen("saves")),4,4);
    }
}
