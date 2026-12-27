package com.lumen.textworld;

import android.app.AlertDialog;
import android.content.Context;
import android.content.SharedPreferences;
import android.content.res.ColorStateList;
import android.graphics.Typeface;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.text.Editable;
import android.text.InputFilter;
import android.text.InputType;
import android.text.TextWatcher;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.widget.Button;
import android.widget.CompoundButton;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.SeekBar;
import android.widget.Switch;
import android.widget.TextView;

/** A local-only appearance page. Preview is separate from the applied activity theme. */
final class ThemeFlow {
    private static final String PREFS="tw_appearance",KEY="palette";
    private static final String[] COLOR_LABELS={"背景色","正文色","强调色"};
    private final MainActivity a;
    private ThemePalette draft,lastValid;
    private LinearLayout presets,preview;
    private TextView status;
    private Button save;
    private final EditText[] fields=new EditText[3];
    private final View[] swatches=new View[3];
    private boolean updating;

    ThemeFlow(MainActivity a){this.a=a;}

    private static ThemePalette.Store store(Context c){
        final SharedPreferences p=c.getSharedPreferences(PREFS,Context.MODE_PRIVATE);
        return new ThemePalette.Store(){
            public String read(){return p.getString(KEY,null);}
            public boolean write(String encoded){return p.edit().putString(KEY,encoded).commit();}
        };
    }
    static ThemePalette load(Context c){return ThemePalette.read(store(c));}
    static boolean persist(Context c,ThemePalette palette){return ThemePalette.persist(store(c),palette);}

    // Match Android's own dialogs, cursor controls and popup choices to the
    // palette's brightness before the Activity creates any views.
    static void selectAndroidTheme(MainActivity a,ThemePalette p){
        String name;
        switch(p.id){
            case "ink":name="AppThemeInk";break;
            case "indigo":name="AppThemeIndigo";break;
            case "warm":name="AppThemeWarm";break;
            case "light":name="AppThemeLight";break;
            case "custom":name=p.lightTheme?"AppThemeLight":"AppTheme";break;
            default:name="AppTheme";break;
        }
        int theme=a.getResources().getIdentifier(name,"style",a.getPackageName());
        if(theme==0)theme=p.lightTheme?android.R.style.Theme_Material_Light_NoActionBar:android.R.style.Theme_Material_NoActionBar;
        a.setTheme(theme);
    }

    static void systemBars(Window window,ThemePalette p){
        window.setStatusBarColor(p.bg);
        window.setNavigationBarColor(p.bar);
        // Target API 34 and min API 29; keep unrelated system UI flags intact.
        window.setStatusBarContrastEnforced(false);
        window.setNavigationBarContrastEnforced(false);
        View decor=window.getDecorView();
        int flags=decor.getSystemUiVisibility()&~(View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR|View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR);
        if(p.darkStatusIcons())flags|=View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR;
        if(p.darkNavIcons())flags|=View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR;
        decor.setSystemUiVisibility(flags);
        window.setNavigationBarDividerColor(p.edge);
    }

    static void styleControl(View view,ThemePalette p){
        ColorStateList checked=new ColorStateList(new int[][]{
                new int[]{-android.R.attr.state_enabled},new int[]{android.R.attr.state_checked},new int[]{}},
                new int[]{p.muted,p.accent,p.controlEdge});
        if(view instanceof Switch){
            Switch s=(Switch)view;
            s.setThumbTintList(checked);
            s.setTrackTintList(new ColorStateList(new int[][]{new int[]{android.R.attr.state_checked},new int[]{}},
                    new int[]{p.tint,p.bar}));
            s.setTextColor(p.text);
        }else if(view instanceof CompoundButton){
            CompoundButton box=(CompoundButton)view;
            box.setButtonTintList(checked);
            box.setTextColor(p.text);
        }
        if(view instanceof ProgressBar){
            ProgressBar progress=(ProgressBar)view;
            progress.setProgressTintList(ColorStateList.valueOf(p.accent));
            progress.setIndeterminateTintList(ColorStateList.valueOf(p.accent));
            progress.setProgressBackgroundTintList(ColorStateList.valueOf(p.tint));
            progress.setSecondaryProgressTintList(ColorStateList.valueOf(p.controlEdge));
            if(view instanceof SeekBar)((SeekBar)view).setThumbTintList(ColorStateList.valueOf(p.accent));
        }
        if(view instanceof EditText){
            EditText input=(EditText)view;
            Drawable cursor=input.getTextCursorDrawable();
            if(cursor!=null){cursor=cursor.mutate();cursor.setTint(p.accent);input.setTextCursorDrawable(cursor);}
            input.setHighlightColor(p.tint);
            if(input.getBackground() instanceof GradientDrawable){
                GradientDrawable border=(GradientDrawable)input.getBackground().mutate();
                border.setStroke(Math.max(1,Math.round(input.getResources().getDisplayMetrics().density)),p.controlEdge);
            }
        }
    }

    static void styleTree(View root,ThemePalette p){
        if(root==null||p==null)return;
        // Most views are app-drawn labels/cards; keep their intentional colors.
        if(root instanceof EditText||root instanceof CompoundButton||root instanceof ProgressBar)
            styleControl(root,p);
        if(root instanceof ViewGroup){
            ViewGroup g=(ViewGroup)root;
            for(int i=0;i<g.getChildCount();i++)styleTree(g.getChildAt(i),p);
        }
    }

    void render(){
        draft=a.palette;lastValid=draft;
        a.heading("外观与配色");
        a.caption("选择阅读环境，或自行调整三种基础颜色。仅保存到本机，不改变任何世界、剧情或模型设置。");
        presets=a.col();a.margin(a.body,presets,2,8);
        a.section("实时预览");
        preview=a.col();a.margin(a.body,preview,3,8);
        status=a.text("",13,a.MUTED);a.margin(a.body,status,3,8);
        a.section("自定义颜色");
        a.caption("输入六位十六进制颜色，或点「选色」调整 RGB。文字和强调色对背景及卡片的对比度须至少 4.5:1。");
        for(int i=0;i<3;i++){
            final int slot=i;
            LinearLayout row=a.row();
            swatches[i]=new View(a);swatches[i].setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
            row.addView(swatches[i],a.dp(34),a.dp(34));
            row.addView(a.space(8));
            LinearLayout inputArea=a.col();
            TextView label=a.text(COLOR_LABELS[i],13,a.MUTED);inputArea.addView(label);
            EditText input=new EditText(a);
            input.setSingleLine(true);input.setTextColor(a.TEXT);input.setHintTextColor(a.MUTED);
            input.setTextSize(16);input.setTypeface(Typeface.MONOSPACE);input.setBackground(a.bg(a.CARD,9));
            input.setInputType(InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_FLAG_CAP_CHARACTERS|InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
            input.setFilters(new InputFilter[]{new InputFilter.LengthFilter(7)});
            input.setContentDescription(COLOR_LABELS[i]+"十六进制颜色");input.setSaveEnabled(false);
            input.setId(View.generateViewId()); label.setLabelFor(input.getId());
            a.pad(input,10,8);input.setMinHeight(a.dp(48));
            inputArea.addView(input,-1,-2);
            row.addView(inputArea,new LinearLayout.LayoutParams(0,-2,1));
            row.addView(a.space(6));
            Button choose=a.btn("选色",()->pick(slot));
            choose.setContentDescription("选择"+COLOR_LABELS[i]);
            row.addView(choose,a.dp(68),a.dp(48));
            fields[i]=input;
            input.addTextChangedListener(new TextWatcher(){
                public void beforeTextChanged(CharSequence s,int start,int count,int after){}
                public void onTextChanged(CharSequence s,int start,int before,int count){}
                public void afterTextChanged(Editable value){if(!updating)custom();}
            });
            a.margin(a.body,row,6,6);
        }
        save=a.primary("保存并应用配色",()->{if(draft!=null)a.applyPalette(draft);});
        a.margin(a.body,save,13,4);
        a.margin(a.body,a.btn("恢复原青默认",()->{choose(ThemePalette.defaultPalette());a.applyPalette(ThemePalette.defaultPalette());}),4,5);
        a.caption("预览不会改动已应用的主题。无效配色不会保存。");
        a.add("返回设置",()->a.screen("settings"));
        choose(draft);
    }

    private void choose(ThemePalette selected){
        draft=selected;lastValid=selected;
        updating=true;
        fields[0].setText(ThemePalette.hex(selected.bg));
        fields[1].setText(ThemePalette.hex(selected.text));
        fields[2].setText(ThemePalette.hex(selected.accent));
        updating=false;
        refresh(null);
    }

    private void custom(){
        try{
            draft=ThemePalette.custom(fields[0].getText().toString(),fields[1].getText().toString(),fields[2].getText().toString());
            lastValid=draft;refresh(null);
        }catch(IllegalArgumentException error){
            draft=null;refresh(error.getMessage());
        }
    }

    private void refresh(String error){
        presets.removeAllViews();
        for(ThemePalette p:ThemePalette.presets()){
            boolean active=draft!=null&&p.id.equals(draft.id);
            LinearLayout item=a.row();a.pad(item,12,10);
            item.setMinimumHeight(a.dp(54));item.setBackground(a.ripple(active?a.TINT:a.CARD,12));
            TextView name=a.label(p.label,16,active?a.ACCENT:a.TEXT);a.flex(item,name);
            for(int color:new int[]{p.bg,p.card,p.text,p.accent}){
                View sample=new View(a);sample.setBackground(swatch(color,a.CONTROL_EDGE,3));
                LinearLayout.LayoutParams params=new LinearLayout.LayoutParams(a.dp(19),a.dp(19));
                params.setMargins(a.dp(3),0,0,0);item.addView(sample,params);
                sample.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
            }
            TextView mark=a.text(active?"已选":"",12,active?a.ACCENT:a.MUTED);
            mark.setGravity(Gravity.END);item.addView(mark,a.dp(44),-2);
            item.setSelected(active);
            item.setContentDescription(p.label+(active?"，已选择预览":"，选择此预设"));
            a.click(item,()->choose(p));a.margin(presets,item,2,3);
        }
        for(int i=0;i<3;i++){
            try{
                int color=ThemePalette.parse(fields[i].getText().toString());
                swatches[i].setBackground(swatch(color,a.CONTROL_EDGE,6));
            }catch(IllegalArgumentException ignored){
                swatches[i].setBackground(swatch(a.BAR,a.WARNING,6));
            }
        }
        renderPreview(lastValid);
        if(error==null){
            status.setTextColor(a.MUTED);
            status.setText((draft.id.equals("custom")?"自定义":"预设 · "+draft.label)+"  |  "+draft.report());
            save.setEnabled(true);
        }else{
            status.setTextColor(a.WARNING);status.setText("暂不可应用："+error+"（预览保留最近有效配色）");
            save.setEnabled(false);
        }
    }

    private GradientDrawable swatch(int color,int outline,int radius){
        GradientDrawable d=a.bg(color,radius);d.setStroke(Math.max(1,a.dp(1)),outline);return d;
    }

    private TextView demo(String words,int color,int surface,boolean bold){
        TextView view=a.text(words,14,color);a.pad(view,11,10);
        if(bold)view.setTypeface(Typeface.DEFAULT_BOLD);
        view.setBackground(a.bg(surface,9));
        view.setClickable(false);view.setFocusable(false);
        return view;
    }

    private void renderPreview(ThemePalette p){
        preview.removeAllViews();
        preview.setBackground(swatch(p.bg,p.edge,16));a.pad(preview,12,12);
        TextView bar=a.label("09:41    文字世界",12,p.statusIconColor());
        bar.setBackground(a.bg(p.bg,7));a.pad(bar,8,8);preview.addView(bar,-1,-2);
        TextView title=a.label("一段静谧的日常",19,p.text);a.margin(preview,title,8,3);
        a.margin(preview,a.text("外门院落 · 第一天",12,p.muted),0,6);
        a.margin(preview,demo("风从长廊经过，灯火映在案边。你翻开手里的册页。",p.text,p.bg,false),0,3);
        a.margin(preview,demo("你：走到窗边。",p.text,p.tint,false),3,3);
        a.margin(preview,demo("世界：院中的人仍在忙着自己的事。",p.text,p.card,false),3,3);
        a.margin(preview,a.text("提示 · 当前仍可自由行动",12,p.warning),5,4);
        LinearLayout buttons=a.row();
        TextView primary=demo("继续阅读",p.onAccent,p.accent,true);primary.setGravity(Gravity.CENTER);
        TextView secondary=demo("暂不可用",p.muted,p.bar,false);secondary.setGravity(Gravity.CENTER);
        buttons.addView(primary,new LinearLayout.LayoutParams(0,-2,1));
        buttons.addView(a.space(8));
        buttons.addView(secondary,new LinearLayout.LayoutParams(0,-2,1));
        a.margin(preview,buttons,4,8);
        TextView footer=demo("剧情互动       系统       世界意识",p.accent,p.bar,false);
        footer.setGravity(Gravity.CENTER);preview.addView(footer,-1,-2);
    }

    private void pick(int slot){
        final int fallback=slot==0?lastValid.bg:slot==1?lastValid.text:lastValid.accent;
        int initial;
        try{initial=ThemePalette.parse(fields[slot].getText().toString());}
        catch(IllegalArgumentException error){initial=fallback;}
        final int[] channels={(initial>>>16)&255,(initial>>>8)&255,initial&255};
        LinearLayout box=a.col();a.pad(box,16,12);
        TextView sample=a.label("",16,a.palette.text);sample.setGravity(Gravity.CENTER);
        a.margin(box,sample,4,10);
        final TextView[] labels=new TextView[3];
        Runnable update=()->{
            int rgb=0xff000000|(channels[0]<<16)|(channels[1]<<8)|channels[2];
            int fg=ThemePalette.contrast(0xff000000,rgb)>=ThemePalette.contrast(0xffffffff,rgb)?0xff000000:0xffffffff;
            sample.setText(ThemePalette.hex(rgb));sample.setTextColor(fg);sample.setBackground(a.bg(rgb,10));a.pad(sample,12,15);
            for(int i=0;i<3;i++)if(labels[i]!=null)labels[i].setText(new String[]{"红 R","绿 G","蓝 B"}[i]+"  "+channels[i]);
        };
        for(int i=0;i<3;i++){
            final int channel=i;
            labels[i]=a.text("",14,a.TEXT);box.addView(labels[i]);
            SeekBar slider=new SeekBar(a);slider.setMax(255);slider.setProgress(channels[i]);slider.setContentDescription(COLOR_LABELS[slot]+"的"+new String[]{"红","绿","蓝"}[i]+"值");
            styleControl(slider,a.palette);box.addView(slider,-1,a.dp(48));
            slider.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener(){
                public void onProgressChanged(SeekBar bar,int value,boolean fromUser){channels[channel]=value;update.run();}
                public void onStartTrackingTouch(SeekBar bar){}
                public void onStopTrackingTouch(SeekBar bar){}
            });
        }
        update.run();
        new AlertDialog.Builder(a).setTitle("选择"+COLOR_LABELS[slot]).setView(box)
          .setNegativeButton("取消",null).setPositiveButton("使用此色",(dialog,which)->
                fields[slot].setText(ThemePalette.hex(0xff000000|(channels[0]<<16)|(channels[1]<<8)|channels[2]))).show();
    }
}
