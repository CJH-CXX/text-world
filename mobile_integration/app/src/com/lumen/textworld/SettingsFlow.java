package com.lumen.textworld;

import android.app.AlertDialog;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.text.InputType;
import android.view.View;
import android.view.inputmethod.EditorInfo;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.LinearLayout;

import org.json.JSONObject;

import static com.lumen.textworld.MainActivity.obj;

/** All provider and update traffic starts with an explicit tap. */
final class SettingsFlow {
    private final MainActivity a;
    private final Context app;
    private final Class<?> vault;
    private final android.os.Handler updatesTimer=new android.os.Handler(android.os.Looper.getMainLooper());
    private LinearLayout downloadHost,downloadActions;
    private android.widget.ProgressBar downloadBar;
    private android.widget.TextView downloadCaption;
    private String lastDownloadPhase="";
    private boolean visible=true;
    private final Runnable poll=new Runnable(){public void run(){if(!visible||a.isDestroyed()||!"settings".equals(a.page)||downloadHost==null||!downloadHost.isAttachedToWindow())return;refreshDownload();updatesTimer.postDelayed(this,500);}};
    void pauseUpdates(){visible=false;updatesTimer.removeCallbacks(poll);}
    void resumeUpdates(){visible=true;updatesTimer.removeCallbacks(poll);if("settings".equals(a.page)&&downloadHost!=null)updatesTimer.post(poll);}


    SettingsFlow(MainActivity activity) {
        a = activity;
        app = a.getApplicationContext();
        // The public v0.2.1 build has no encrypted provider store.
        Class<?> found;
        try {
            found = Class.forName("com.lumen.textworld.DeviceKeyStore");
        } catch (ClassNotFoundException | LinkageError missing) {
            found = null;
        }
        vault = found;
    }

    void render() {
        LinearLayout keys = a.col();
        a.body.addView(keys);
        credentials(keys);
        LinearLayout costs = a.col();
        a.body.addView(costs);
        loadCosts(costs);

        a.section("外观");
        a.add("外观与配色 · "+a.palette.label, () -> a.screen("theme"));
        a.section("阅读");
        a.add("字号与行距", a::readStyle);
        a.add("叙事风格与篇幅", this::narrativeSettings);
        a.section("应用更新");
        LinearLayout updates = a.col();
        a.body.addView(updates);
        githubSettings(updates);
    }

    void narrativeSettings() {
        a.req(obj("op","episode_settings"), r -> {
            android.app.Dialog dialog=new android.app.Dialog(a);
            dialog.requestWindowFeature(android.view.Window.FEATURE_NO_TITLE);
            dialog.setCancelable(true);dialog.setCanceledOnTouchOutside(true);
            LinearLayout panel=a.col();a.pad(panel,18,13);panel.setBackground(a.bg(a.BAR,22));
            LinearLayout head=a.row();a.flex(head,a.label("叙事个性化",21,a.TEXT));
            head.addView(a.btn("取消",dialog::cancel),a.dp(62),a.dp(48));panel.addView(head);
            android.widget.ScrollView scroll=new android.widget.ScrollView(a);
            scroll.setFillViewport(false);LinearLayout box=a.col();scroll.addView(box,-1,-2);
            panel.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));
            hint(box,"偏好只影响后续小说表达，不会修改任何已结算事件。已保存的正文仍然保留。");
            CheckBox enabled=option(box,"联网时自动小说化",r.optBoolean("enabled",true));
            String[] styles={"现代白话","轻松日常","细腻情感","热血爽文","写实沉浸","悬疑压抑","古典仙侠","自定义"};
            String[] lengths={"自动","短","中","长","超长"},paces={"慢节奏","均衡","快节奏"};
            String[] details={"极简","简洁","适中","丰富"},psych={"关闭","少量","适中","丰富"};
            String[] dialogues={"少量","均衡","丰富"},suggestions={"按需","展开"};
            JSONObject draft=new JSONObject(r.toString());
            preferenceRow(box,draft,"style","小说文风",styles,"现代白话");
            EditText custom=field(box,"自定义文风（可选，至多240字）",draft.optString("custom_style",""),InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_FLAG_MULTI_LINE);
            custom.setSingleLine(false);custom.setMinLines(2);custom.setMaxLines(4);
            custom.setFilters(new android.text.InputFilter[]{new android.text.InputFilter.LengthFilter(240)});
            hint(box,"选择自定义时需要填写。例：平实、少铺陈、台词简短，保留人物差异。");
            preferenceRow(box,draft,"length","正文篇幅",lengths,"自动");
            hint(box,"自动篇幅：普通有意义场景约 400–800 字，重要场景约 800–1500 字；素材少时不强行注水。");
            preferenceRow(box,draft,"dialogue","人物对话比例",dialogues,"均衡");
            preferenceRow(box,draft,"detail","环境与描写密度",details,"适中");
            preferenceRow(box,draft,"psychology","内心描写",psych,"适中");
            preferenceRow(box,draft,"pace","叙事节奏",paces,"均衡");
            // Only the bound player-visible perspectives are offered here; a
            // previously saved advanced setting is retained, not silently escalated.
            String lens=draft.optString("perspective","第三人称限知");
            String[] views=("多人物视角".equals(lens)||"上帝视角".equals(lens))
                ?new String[]{"第一人称","第二人称","第三人称限知",lens}
                :new String[]{"第一人称","第二人称","第三人称限知"};
            preferenceRow(box,draft,"perspective","叙事人称",views,"第三人称限知");
            preferenceRow(box,draft,"suggestions","行动建议",suggestions,"按需");
            preferenceRow(box,draft,"review_mode","小说校对",new String[]{"按需","严格","关闭"},"按需");
            hint(box,"按需通常仅一个正文请求；严格校对最多两个。行动自动推进到合理停点，文字设置本身不会额外推进世界。");
            Button save=a.primary("保存叙事偏好",()->{
                try{
                    String customStyle=custom.getText().toString().trim();
                    if("自定义".equals(draft.optString("style"))&&customStyle.isEmpty()){a.toast("请填写自定义文风");return;}
                    JSONObject data=obj("enabled",enabled.isChecked(),"length",draft.optString("length"),"pace",draft.optString("pace"),
                      "suggestions",draft.optString("suggestions"),"review_mode",draft.optString("review_mode"),"style",draft.optString("style"),
                      "detail",draft.optString("detail"),"dialogue",draft.optString("dialogue"),"psychology",draft.optString("psychology"),
                      "perspective",draft.optString("perspective"),"custom_style",customStyle);
                    a.req(obj("op","set_episode_settings","settings",data),saved->{
                        if(a.view!=null)a.view.put("episode_options",saved);
                        dialog.dismiss();a.toast("后续叙事偏好已保存");
                    });
                }catch(Exception e){a.toast("未能保存叙事偏好，请检查输入。");}
            });
            LinearLayout.LayoutParams footer=new LinearLayout.LayoutParams(-1,a.dp(52));footer.topMargin=a.dp(10);panel.addView(save,footer);
            dialog.setContentView(panel,new android.view.ViewGroup.LayoutParams(-1,-1));
            android.view.Window window=dialog.getWindow();
            if(window!=null){window.setBackgroundDrawable(new android.graphics.drawable.ColorDrawable(android.graphics.Color.TRANSPARENT));window.setSoftInputMode(android.view.WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);}
            dialog.show();if(window!=null){
                int height=Math.min(a.getResources().getDisplayMetrics().heightPixels-a.dp(36),a.dp(760));
                window.setGravity(android.view.Gravity.BOTTOM);window.setLayout(-1,height);
            }
            ThemeFlow.styleTree(panel,a.palette);
        });
    }
    private void preferenceRow(LinearLayout host,JSONObject draft,String key,String title,String[] options,String fallback){
        String current=draft.optString(key,fallback);
        try {draft.put(key,current);} catch(Exception impossible){return;}
        LinearLayout row=a.row();a.pad(row,13,5);row.setMinimumHeight(a.dp(53));
        row.setBackground(a.ripple(a.CARD,12));a.flex(row,a.text(title,14,a.TEXT));
        android.widget.TextView choice=a.text(current+"  ›",14,a.ACCENT);row.addView(choice,-2,-2);
        a.click(row,()->ChoiceSheet.show(a,title,options,draft.optString(key,fallback),value->{
            try{draft.put(key,value);choice.setText(value+"  ›");}catch(Exception ignored){}
        }));
        row.setContentDescription(title+"选择");a.margin(host,row,4,5);
    }
    private static final class ScrollViewForDialog extends android.widget.ScrollView {
        ScrollViewForDialog(Context c,android.view.View content){super(c);addView(content);}
    }
    private android.widget.Spinner select(LinearLayout host,String title,String[] values,String initial){
        hint(host,title);
        android.widget.Spinner s=new android.widget.Spinner(a);
        android.widget.ArrayAdapter<String> ad=new android.widget.ArrayAdapter<>(a,android.R.layout.simple_spinner_item,values);
        ad.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);s.setAdapter(ad);
        for(int i=0;i<values.length;i++)if(values[i].equals(initial))s.setSelection(i);
        s.setContentDescription(title);host.addView(s,-1,a.dp(52));return s;
    }
    private void hint(LinearLayout host, String text) {
        a.margin(host, a.text(text, 13, a.MUTED), 3, 6);
    }

    private void button(LinearLayout host, String text, Runnable action) {
        a.margin(host, a.btn(text, action), 3, 3);
    }

    private EditText field(LinearLayout host, String title, String value, int type) {
        EditText e = new EditText(a);
        e.setSingleLine(true);
        e.setInputType(type);
        e.setSaveEnabled(false);
        e.setHintTextColor(a.MUTED);
        e.setHint(title);
        e.setTextSize(16);
        e.setTextColor(a.TEXT);
        e.setBackground(a.bg(a.CARD, 12));
        a.pad(e, 14, 10);
        e.setMinHeight(a.dp(48));
        e.setText(value);
        a.styleControl(e);
        a.margin(host, e, 3, 5);
        return e;
    }

    private CheckBox option(LinearLayout host, String title, boolean on) {
        CheckBox box = new CheckBox(a);
        box.setText(title);
        box.setChecked(on);
        box.setTextColor(a.TEXT);
        box.setTextSize(14);
        box.setMinHeight(a.dp(48));
        a.styleControl(box);
        host.addView(box, new LinearLayout.LayoutParams(-1, -2));
        return box;
    }

    private void credentials(LinearLayout host) {
        host.removeAllViews();
        boolean saved = vault != null && a.getPreferences(0).getBoolean("remember_key", false);
        LinearLayout heading = a.row();
        a.flex(heading, a.label("DeepSeek", 20, a.TEXT));
        heading.addView(a.text(a.useApi ? "已启用" : "离线", 14, a.useApi ? a.ACCENT : a.MUTED));
        a.margin(host, heading, 12, 4);
        if (a.useApi) {
            hint(host, a.modelId + "  ·  剧情与世界意识共用此 Key");
            button(host, "切换到离线模式", () -> {
                a.useApi = false;
                a.key = "";
                a.getPreferences(0).edit().putBoolean("restore_online",false).apply();
                credentials(host);
                a.toast("已停止在线调用");
            });
        } else {
            hint(host, "启用后，剧情与世界意识共用此 Key。一次行动可能产生多次请求。");
            if (saved) button(host, "验证并启用已保存的 Key", () -> verify(host, null, false));
        }
        LinearLayout editor = a.col();
        if (a.useApi || saved) {
            editor.setVisibility(View.GONE);
            button(host, "使用其他 Key", () -> toggle(editor));
        }
        host.addView(editor);
        EditText key = field(editor, "DeepSeek API Key", "",
                InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD
                        | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        key.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
        if (android.os.Build.VERSION.SDK_INT >= 30) {
            key.setImportantForContentCapture(View.IMPORTANT_FOR_CONTENT_CAPTURE_NO);
        }
        key.setImeOptions(EditorInfo.IME_ACTION_DONE | EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING);
        CheckBox remember = vault == null ? null : option(editor,
                saved ? "验证后替换本机加密保存的 Key" : "本机加密保存，重启后直接使用", true);
        if (vault == null) hint(editor, "当前版本仅在本次会话使用 Key。");
        a.margin(editor, a.primary("验证并启用 DeepSeek",
                () -> verify(host, key, remember != null && remember.isChecked())), 3, 4);
        if (saved) button(host, "移除本机保存的 Key", () -> new AlertDialog.Builder(a)
                .setTitle("移除本机密钥？").setMessage("将切回离线模式。世界存档会保留。")
                .setNegativeButton("取消", null)
                .setPositiveButton("移除", (d, i) -> forget(host)).show());
    }

    private void forget(LinearLayout host) {
        a.useApi = false;
        a.key = "";
        a.getPreferences(0).edit().putBoolean("restore_online",false).apply();
        a.runJob("正在移除密钥", () -> {
            boolean erased = Boolean.TRUE.equals(vault.getMethod("clear", Context.class).invoke(null, app));
            if (erased) a.getPreferences(0).edit().putBoolean("remember_key", false).apply();
            return obj("cleared", erased);
        }, result -> {
            credentials(host);
            a.toast(result.optBoolean("cleared") ? "已移除，当前离线" : "已离线，未能确认清除，请重试");
        }, error -> {
            credentials(host);
            a.toast("已离线，未能确认清除，请重试");
        });
    }

    private void verify(LinearLayout host, EditText editor, boolean persist) {
        String typed = editor == null ? "" : value(editor);
        if (editor != null && !typed.matches("[!-~]{1,4096}")) {
            editor.setError("请输入有效的 API Key");
            return;
        }
        // Do not put the key into a saved state bundle, a view after verification, or an error.
        final String[] verified = new String[1];
        a.runJob("正在验证 DeepSeek", () -> {
            String candidate = typed;
            if (editor == null) {
                Bundle cfg = (Bundle) vault.getMethod("load", Context.class).invoke(null, app);
                if (cfg == null) return obj("missing", true);
                candidate = cfg.getString("key", "");
                if (candidate.isEmpty()) return obj("missing", true);
            }
            String model = MainActivity.verifyKey(candidate);
            verified[0] = candidate;
            boolean kept = false;
            if (persist) {
                try {
                    kept = Boolean.TRUE.equals(vault.getMethod("save", Context.class, String.class, String.class)
                            .invoke(null, app, candidate, model));
                    if (kept) a.getPreferences(0).edit().putBoolean("remember_key", true).apply();
                } catch (ReflectiveOperationException unavailable) {
                    // Never fall back to storing the credential as a preference.
                }
            }
            if(!persist && editor!=null){
                // The user chose a session-only replacement. Never resurrect a different saved key.
                boolean cleared=DeviceKeyStore.clear(app);
                a.getPreferences(0).edit().putBoolean("remember_key",!cleared).putBoolean("restore_online",false).apply();
                if(!cleared) return obj("model",model,"kept",false,"clear_failed",true);
            } else a.getPreferences(0).edit().putBoolean("restore_online",editor==null || kept).apply();
            return obj("model", model, "kept", kept);
        }, data -> {
            if (data.optBoolean("missing")) {
                a.toast("无法读取已保存的 Key，请重新输入");
                return;
            }
            a.key = verified[0];
            a.modelId = data.getString("model");
            a.useApi = true;
            if (editor != null) editor.setText("");
            credentials(host);
            if(data.optBoolean("clear_failed")){a.toast("仅本次使用；旧凭据清除失败，请重试移除。");return;}
            a.toast(data.optBoolean("kept") ? "已启用并加密保存" : persist
                    ? "已启用，未能确认保存" : editor == null ? "已启用本机密钥" : "已启用，仅本次会话有效");
        }, ignored -> a.toast("验证失败，原配置未更改。请检查网络与 Key。"));
    }

    private static void toggle(View view) {
        view.setVisibility(view.getVisibility() == View.VISIBLE ? View.GONE : View.VISIBLE);
    }

    private static String value(EditText e) {
        return e.getText().toString().trim();
    }

    private static String stat(JSONObject report, String key) {
        return report.isNull(key) ? "待确认" : report.optString(key);
    }

    private void loadCosts(LinearLayout host) {
        host.removeAllViews();
        a.margin(host, a.label("预算与用量", 18, a.TEXT), 22, 5);
        a.runJob("正在读取本机用量", () -> {
            JSONObject usage = PythonBridge.invoke(app, obj("op", "usage"));
            // v0.2.1 supplies only calls, input, output and unconfirmed.
            boolean priced = usage.has("held_yuan") || usage.has("estimated_yuan") || usage.has("hit");
            JSONObject settings = usage.optJSONObject("budget");
            if (settings == null && priced) settings = PythonBridge.invoke(app, obj("op", "budget_settings"));
            return obj("usage", usage, "budget", settings);
        }, data -> {
            JSONObject u = data.getJSONObject("usage");
            JSONObject budget = data.optJSONObject("budget");
            if (budget == null) hint(host,"未能读取人民币预算，请重新打开设置。");
            else yuanBudget(host, budget);
            String summary = "今日用量   ·   " + stat(u, "calls") + " 次请求";
            if (budget != null && !u.isNull("estimated_yuan") && u.optInt("unconfirmed") == 0)
                summary += "   ·   估算 " + estimate(u);
            button(host, summary, () -> usage(u, budget != null));
            if (u.optInt("unconfirmed") > 0)
                hint(host, "有 " + u.optInt("unconfirmed") + " 笔待确认，实际费用以供应商账单为准。");
        }, error -> {
            hint(host, "无法读取本机预算和用量。");
            button(host, "重新读取", () -> loadCosts(host));
        });
    }

    private EditText amount(LinearLayout host, String title, String initial) {
        hint(host, title);
        EditText e = field(host, title, initial, InputType.TYPE_CLASS_NUMBER | InputType.TYPE_NUMBER_FLAG_DECIMAL);
        e.setContentDescription(title);
        return e;
    }

    private void yuanBudget(LinearLayout host, JSONObject config) {
        hint(host, "填 0 表示不限额。多名角色共用单回合预算。有限预算按模型输入上限和最大输出保守预留，因此很小的预算可能不足以发起一次请求。");
        LinearLayout line = a.row();
        LinearLayout day = a.col(), turn = a.col();
        a.flex(line, day);
        line.addView(new View(a), new LinearLayout.LayoutParams(a.dp(12), 1));
        a.flex(line, turn);
        host.addView(line);
        EditText daily = amount(day, "每日预算（元）", config.optString("daily_yuan"));
        EditText perTurn = amount(turn, "单回合预算（元）", config.optString("turn_yuan"));
        hint(host, "请求前会保守预留费用。额度过低时，请求可能无法发出。");
        LinearLayout advanced = a.col(), prices = a.col();
        boolean customized = "custom".equals(config.optString("tariff"));
        Button more = a.btn("", () -> toggle(advanced));
        a.margin(host, more, 3, 3);
        host.addView(advanced);
        advanced.setVisibility(View.GONE);
        CheckBox custom = option(advanced, "使用自定义价格", customized);
        advanced.addView(prices);
        Runnable update = () -> {
            prices.setVisibility(custom.isChecked() ? View.VISIBLE : View.GONE);
            more.setText("高级计价   ·   " + (custom.isChecked() ? "自定义价格" : "官方价目"));
        };
        custom.setOnCheckedChangeListener((v, on) -> update.run());
        update.run();
        hint(advanced, "预估仅覆盖本机调用。实际费用以 DeepSeek 账单为准。");
        button(advanced, "查看官方价目", () -> browse("https://api-docs.deepseek.com/zh-cn/quick_start/pricing/"));
        hint(prices, "价格单位为元 / 百万 tokens");
        String modelId = config.optString("custom_model");
        EditText model = field(prices, "适用模型 ID", modelId.isEmpty() ? a.modelId : modelId,
                InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        EditText hit = amount(prices, "缓存命中输入", config.optString("hit_per_m"));
        EditText miss = amount(prices, "缓存未命中输入", config.optString("miss_per_m"));
        EditText out = amount(prices, "输出", config.optString("out_per_m"));
        button(host, "保存预算", () -> {
            JSONObject settings = custom.isChecked()
                    ? obj("tariff", "custom", "custom_model", value(model),
                            "hit_per_m", value(hit), "miss_per_m", value(miss), "out_per_m", value(out))
                    : obj("tariff", "official");
            if (value(daily).isEmpty() || value(perTurn).isEmpty()) {
                a.toast("请填写两项预算，不限额请填 0");
                return;
            }
            try {
                settings.put("daily_yuan", value(daily)).put("turn_yuan", value(perTurn));
            } catch (org.json.JSONException invalid) {
                a.toast("请检查金额");
                return;
            }
            a.req(obj("op", "set_budget", "settings", settings), r -> a.toast("预算与计价方式已保存"));
        });
    }

    private String estimate(JSONObject u) {
        String low = u.optString("estimated_low_yuan");
        String high = u.optString("estimated_high_yuan");
        if (!u.isNull("estimated_low_yuan") && !u.isNull("estimated_high_yuan") && !low.equals(high))
            return "¥" + low + "–" + high;
        return u.isNull("estimated_yuan") ? "待确认" : "¥" + u.optString("estimated_yuan");
    }

    private void usage(JSONObject u, boolean priced) {
        String text = "请求次数    " + stat(u, "calls") + "\n待确认回执    " + stat(u, "unconfirmed")
                + "\n\n已报告输入    " + stat(u, "input") + " tokens"
                + "\n已报告输出    " + stat(u, "output") + " tokens";
        if (priced) {
            text += "\n缓存命中    " + stat(u, "hit") + " tokens"
                    + "\n缓存未命中    " + stat(u, "miss") + " tokens"
                    + "\n\n已核算估值    " + estimate(u)
                    + "\n未结算预留    " + (u.isNull("held_yuan") ? "待确认" : ("¥" + u.optString("held_yuan")));
            JSONObject last = u.optJSONObject("last_turn");
            if (last != null) text += "\n最近一组    " + stat(last, "calls") + " 次请求，估算 "
                    + estimate(last);
            text += "\n\n按北京时间统计本机用量。实际费用以供应商账单为准。";
        }
        new AlertDialog.Builder(a).setTitle("今日用量").setMessage(text).setPositiveButton("关闭", null).show();
    }

    private void githubSettings(LinearLayout host) {
        updatesTimer.removeCallbacks(poll);
        host.removeAllViews();
        hint(host,"匿名检查 GitHub 公开版本，无需令牌。安装包可在后台下载并验证，不会上传存档或模型密钥。");
        button(host,"检查更新",()->a.runJob("正在检查公开版本",GithubUpdate::check,r->{a.availableRelease=r;githubSettings(host);},null));
        JSONObject release=a.availableRelease;
        if(release!=null){
            boolean newer=release.optInt("versionCode")>GithubUpdate.installedVersion(a);
            hint(host,(newer?"发现新版本 ":"没有更高公开版本 ")+release.optString("versionName")+"\n"+release.optString("notes"));
            if(newer)button(host,"下载并验证新版 APK",()->{
                try{
                    if(UpdateDownloadService.start(a,release)){
                        if(android.os.Build.VERSION.SDK_INT>=33&&a.checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS)!=android.content.pm.PackageManager.PERMISSION_GRANTED&&!a.getPreferences(0).getBoolean("asked_update_notifications",false)){
                            a.getPreferences(0).edit().putBoolean("asked_update_notifications",true).apply();
                            a.requestPermissions(new String[]{android.Manifest.permission.POST_NOTIFICATIONS},609);
                        }
                        a.toast("已启动下载，可切换到后台");refreshDownload();
                    }
                }catch(Exception e){a.toast("更新任务无法启动："+e.getMessage());}
            });
        }
        downloadHost=a.col();host.addView(downloadHost);downloadCaption=a.text("",14,a.TEXT);downloadHost.addView(downloadCaption);
        downloadBar=new android.widget.ProgressBar(a,null,android.R.attr.progressBarStyleHorizontal);downloadBar.setMax(100);a.styleControl(downloadBar);a.margin(downloadHost,downloadBar,6,3);
        downloadActions=a.col();downloadHost.addView(downloadActions);lastDownloadPhase="";refreshDownload();
        button(host,"打开开源项目",()->browse(GithubUpdate.WEB));
        updatesTimer.post(poll);
    }
    private void refreshDownload(){
        if(downloadHost==null)return;UpdateDownloadService.Status s=UpdateDownloadService.status(a);
        if(UpdateDownloadService.IDLE.equals(s.phase)){downloadHost.setVisibility(View.GONE);lastDownloadPhase="";return;}
        downloadHost.setVisibility(View.VISIBLE);
        downloadCaption.setText(s.message+"\n"+s.percent()+"% · "+String.format(java.util.Locale.ROOT,"%.2f / %.2f MiB",s.downloaded/1048576.0,s.total/1048576.0));
        downloadBar.setIndeterminate("queued".equals(s.phase)||"verifying".equals(s.phase));downloadBar.setProgress(s.percent());
        if(lastDownloadPhase.equals(s.phase))return;lastDownloadPhase=s.phase;downloadActions.removeAllViews();
        if(s.active())button(downloadActions,"取消下载（保留已校验分块）",()->{UpdateDownloadService.cancel(a);refreshDownload();});
        else if("complete".equals(s.phase))button(downloadActions,"打开安装器",()->{
            final Intent[] install=new Intent[1];a.runJob("重新核对已下载 APK…",()->{install[0]=GithubUpdate.installer(a);return obj();},result->{try{a.startActivity(install[0]);}catch(Exception error){a.toast("无法打开安装器，请检查系统安装权限");}},null);
        });
        else if(java.util.Arrays.asList("failed","cancelled","interrupted").contains(s.phase))button(downloadActions,"继续下载 / 重试",()->{
            try{UpdateDownloadService.retry(a);refreshDownload();}catch(Exception e){a.toast("暂时无法续传："+e.getMessage());}
        });
    }
    private void browse(String url) {
        try { a.startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url))); }
        catch (Exception error) { a.toast("无法打开浏览器"); }
    }
}
