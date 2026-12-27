package com.lumen.textworld;

import android.content.Context;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.Switch;
import android.widget.TextView;

import org.json.JSONException;
import org.json.JSONObject;

import java.util.function.Consumer;

import static com.lumen.textworld.MainActivity.obj;

/** A single local preferences sheet, usable from either Settings or the reader. */
final class WritingStyleSheet extends ReaderSheet {
    private WritingProfile profile;
    private Editor custom;
    private LinearLayout extras, depth;
    private Button disclosure;
    private TextView styleNote, lengthNote;
    private boolean saving;

    static void show(MainActivity a) {
        if (a.busy || a.isDestroyed() || a.isFinishing()) return;
        WritingStyleSheet sheet=new WritingStyleSheet(a);
        sheet.open();
        if (sheet.visible()) sheet.load();
    }

    private WritingStyleSheet(MainActivity host) {
        super(host,"写作风格与篇幅");
    }

    private void load() {
        if (a.busy || saving || !visible()) return;
        action("正在读取…",null);
        feedback("",false);
        Context context=a.getApplicationContext();
        a.runJob("正在读取写作偏好…",()->PythonBridge.invoke(context,obj("op","episode_settings")),r->{
            if (!visible()) return;
            try {
                profile=new WritingProfile(r);
            } catch (IllegalArgumentException ex) {
                unavailable();
                return;
            }
            body.removeAllViews();
            custom=null;
            extras=null;
            depth=null;
            render();
            scroll.scrollTo(0,0);
            refresh();
        },reason->{if(visible())unavailable();});
        if (a.progress!=null) a.progress.setVisibility(View.GONE);
    }

    private void unavailable() {
        feedback("未能读取完整偏好，原设置未改动。",true);
        action("重新读取",this::load);
    }

    private void render() {
        if (profile.styles) {
            Group style=new Group("正文文风",WritingProfile.STYLES,WritingProfile.STYLES,
                    profile.get("style"),4,this::changeStyle);
            body.addView(style.area);
            styleNote=note(body,styleDescription(profile.get("style")));
            custom=new Editor("自定义文风","例如，用短句写动作，少些旁白。",
                    WritingProfile.CUSTOM_LIMIT,profile.get("custom_style"),this::refresh);
            a.margin(body,custom.area,4,0);
            custom.area.setVisibility(profile.custom()?View.VISIBLE:View.GONE);
        } else {
            note(body,"当前版本支持篇幅和节奏。更多文风需要新版叙事引擎。");
        }

        title(body,"正文篇幅",10);
        Group length=new Group("正文篇幅",WritingProfile.LENGTHS,WritingProfile.LENGTHS,
                profile.get("length"),5,true,value->{
            profile.select("length",value);
            lengthNote.setText(lengthDescription(value));
            refresh();
        });
        body.addView(length.area);
        lengthNote=note(body,lengthDescription(profile.get("length")));

        if (profile.styles) {
            choices(body,"环境描写","detail",WritingProfile.DETAIL);
            choices(body,"对话比例","dialogue",WritingProfile.DIALOGUE);
        }
        choices(body,"剧情节奏","pace",WritingProfile.PACE);
        if (profile.styles) {
            toggle(body,"内心描写",profile.inner(),enabled->{
                profile.inner(enabled);
                if (depth!=null) depth.setVisibility(enabled?View.VISIBLE:View.GONE);
                refresh();
            });
        }

        a.line(body);
        disclosure=quiet("更多设置",this::toggleExtras);
        disclosure.setGravity(Gravity.START|Gravity.CENTER_VERTICAL);
        disclosure.setContentDescription("展开更多设置");
        a.margin(body,disclosure,3,2);
    }

    private void changeStyle(String value) {
        profile.select("style",value);
        styleNote.setText(styleDescription(value));
        custom.area.setVisibility(profile.custom()?View.VISIBLE:View.GONE);
        keyboard(custom.input,profile.custom());
        refresh();
    }

    private String styleDescription(String name) {
        switch(name) {
            case "现代白话": return "自然、好读。修仙世界也用白话，保留题材称谓。";
            case "轻松日常": return "用轻快的口吻，写出日常往来里的趣味。";
            case "细腻情感": return "细写语气与感受，给没说出口的话留一点空白。";
            case "热血爽文": return "短句有力，突出关键抉择、成果与代价。";
            case "写实沉浸": return "贴近眼前的人、物和动作，交代清楚身处的环境。";
            case "悬疑压抑": return "让已知线索和未解之处带出紧张感。";
            case "古典仙侠": return "文白相间，讲究称谓和韵味。题材保持不变。";
            case "自定义": return "写下喜欢的语气和句式，已发生的事不会改变。";
            default: throw new IllegalArgumentException("未知文风");
        }
    }

    private String lengthDescription(String value) {
        if (!profile.styles) return "篇幅是写作目标，素材少时会更短。";
        switch(value) {
            case "自动": return "普通约 400–800 字，重要约 800–1500 字。过渡从简，高潮可加长。";
            case "短": return "约 160–320 字，简要交代经过。";
            case "中": return "普通约 400–800 字，重要约 650–1000 字。";
            case "长": return "普通约 800–1500 字，重要约 1000–1800 字。";
            case "超长": return "普通约 1000–2000 字，重要约 1500–2400 字。";
            default: throw new IllegalArgumentException("未知篇幅");
        }
    }

    private void toggleExtras() {
        if (custom!=null && custom.input.hasFocus()) keyboard(custom.input,false);
        if (extras==null) {
            extras=a.col();
            extras.setVisibility(View.GONE);
            body.addView(extras,-1,-2);
            toggle(extras,"联网时自动生成正文",profile.enabled(),on->{
                profile.enabled(on);
                refresh();
            });
            if (profile.styles) {
                depth=a.col();
                inline(depth,"内心描写程度",WritingProfile.DEPTH,WritingProfile.DEPTH,
                        profile.depth(),value->{profile.select("psychology",value);refresh();});
                extras.addView(depth,-1,-2);
                depth.setVisibility(profile.inner()?View.VISIBLE:View.GONE);
                if (profile.get("perspective")!=null)
                    choices(extras,"叙事人称","perspective",profile.perspectives());
            }
            choices(extras,"行动建议","suggestions",WritingProfile.SUGGESTIONS);
            choices(extras,"小说校对","review_mode",WritingProfile.REVIEW);
            note(extras,"联网生成可能计费。严格校对时，生成和审核合计最多 2 次请求。");
        }
        boolean open=extras.getVisibility()!=View.VISIBLE;
        extras.setVisibility(open?View.VISIBLE:View.GONE);
        disclosure.setText(open?"收起更多设置":"更多设置");
        disclosure.setContentDescription(open?"收起更多设置":"展开更多设置");
        if (open) scroll.post(()->{
            if (visible() && extras.isShown()) scroll.smoothScrollTo(0,disclosure.getTop());
        });
    }

    private void title(LinearLayout host,String text,int top) {
        TextView label=a.label(text,15,a.TEXT);
        label.setAccessibilityHeading(true);
        a.margin(host,label,top,6);
    }
    private TextView note(LinearLayout host,String text) {
        TextView label=a.text(text,13,a.MUTED);
        a.margin(host,label,6,2);
        return label;
    }
    private void choices(LinearLayout host,String title,String key,String[] values) {
        String[] labels=values;
        inline(host,title,values,labels,profile.get(key),value->{
            profile.select(key,value);
            refresh();
        });
    }

    private void inline(LinearLayout host,String title,String[] values,String[] labels,
                        String current,Consumer<String> change) {
        TextView label=a.label(title,15,a.TEXT);
        label.setAccessibilityHeading(true);
        Group group=new Group(title,values,labels,current,labels.length,true,change);
        int name=(int)Math.ceil(label.getPaint().measureText(title))+a.dp(12);
        if (name+choiceWidth(labels,labels.length,true)<=innerWidth()) {
            LinearLayout row=a.row();
            row.addView(label,name,-2);
            a.flex(row,group.area);
            a.margin(host,row,4,0);
        } else {
            a.margin(host,label,12,4);
            host.addView(group.area);
        }
    }
    private void toggle(LinearLayout host,String label,boolean checked,Consumer<Boolean> listener) {
        Switch sw=new Switch(a);
        sw.setText(label);
        sw.setTextSize(15);
        sw.setGravity(Gravity.CENTER_VERTICAL|Gravity.START);
        sw.setMinHeight(a.dp(48));
        sw.setChecked(checked);
        sw.setShowText(false);
        sw.setSwitchPadding(a.dp(8));
        a.styleControl(sw);
        sw.setOnCheckedChangeListener((button,state)->listener.accept(state));
        a.margin(host,sw,4,4);
    }

    private String draft() { return profile.custom() ? custom.value() : ""; }

    private void refresh() {
        if (saving || profile==null) return;
        if (profile.custom() && !custom.valid()) {
            String message=custom.size()==0?"请填写自定义文风。":
                    custom.size()>WritingProfile.CUSTOM_LIMIT?"请把文风说明缩短到 240 字以内。":"请移除无效字符。";
            feedback(message,true);
            action("保存偏好",null);
            return;
        }
        boolean changed=profile.edited(draft());
        feedback("所有世界共用，只影响新正文，不推进时间。",false);
        if (changed) action("保存偏好",this::save);
        else action("完成",this::close);
    }

    private void inputs(View v,boolean enabled) {
        v.setEnabled(enabled);
        if (v instanceof ViewGroup) {
            ViewGroup group=(ViewGroup)v;
            for (int i=0;i<group.getChildCount();i++) inputs(group.getChildAt(i),enabled);
        }
    }

    private void save() {
        if (a.busy || saving || !visible() || (profile.custom() && !custom.valid())) return;
        final JSONObject delta;
        try {
            delta=profile.changes(draft());
        } catch (JSONException|IllegalArgumentException ex) {
            feedback("请检查写作偏好后再保存。",true);
            return;
        }
        if (delta.length()==0) { close(); return; }
        if (custom!=null) keyboard(custom.input,false);
        saving=true;
        lock(true);
        inputs(body,false);
        action("正在保存…",null);
        Context context=a.getApplicationContext();
        JSONObject request=obj("op","set_episode_settings","settings",delta);
        a.runJob("正在保存写作偏好…",()->PythonBridge.invoke(context,request),result->{
            if (!visible()) return;
            if (!profile.accepted(result,delta)) {
                saving=false;
                lock(false);
                feedback("保存结果与选择不一致，请重新读取核对。",true);
                action("重新读取",this::load);
                return;
            }
            if (a.view!=null) a.view.put("episode_options",result);
            close();
            if (delta.has("suggestions") && "reader".equals(a.page)) a.screen("reader");
            a.toast("已保存写作偏好");
        },reason->{
            if (!visible()) return;
            saving=false;
            lock(false);
            inputs(body,true);
            feedback("保存未获确认，选择已保留，可重试。",true);
            action("重试保存",this::save);
        });
        if (a.progress!=null) a.progress.setVisibility(View.GONE);
    }

    @Override void back() { if (!saving) close(); }
}
