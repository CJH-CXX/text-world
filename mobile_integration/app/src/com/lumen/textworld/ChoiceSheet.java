package com.lumen.textworld;

import android.app.Dialog;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.GradientDrawable;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.Window;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Iterator;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.function.BiConsumer;
import java.util.function.Consumer;

/** A compact, cancellable bottom sheet. Its tentative state never writes the creation draft. */
final class ChoiceSheet {
    private final MainActivity a;
    private final Dialog dialog;
    private final LinearLayout panel, area, head, footer;
    private final TextView detail;
    private final Button confirm;

    private ChoiceSheet(MainActivity a, String title, String subtitle) {
        this.a = a;
        dialog = new Dialog(a);
        dialog.requestWindowFeature(Window.FEATURE_NO_TITLE);
        dialog.setCancelable(true);
        dialog.setCanceledOnTouchOutside(true);

        panel = a.col();
        GradientDrawable rounded = new GradientDrawable();
        rounded.setColor(a.BAR);
        float radius = a.dp(26);
        rounded.setCornerRadii(new float[]{radius,radius,radius,radius,0,0,0,0});
        panel.setBackground(rounded);
        panel.setPadding(a.dp(18),a.dp(8),a.dp(18),a.dp(12));

        // A real, generous touch target for swipe-down dismiss; scrolling lists stay independent.
        LinearLayout drag = a.col();
        drag.setGravity(Gravity.CENTER);
        drag.setContentDescription("下滑关闭选择面板");
        View handle = new View(a);
        handle.setBackground(a.bg(a.EDGE,3));
        drag.addView(handle,a.dp(36),a.dp(4));
        panel.addView(drag,new LinearLayout.LayoutParams(-1,a.dp(30)));
        final float[] down={0f};
        drag.setOnTouchListener((v,event)->{
            if(event.getActionMasked()==MotionEvent.ACTION_DOWN){down[0]=event.getRawY();return true;}
            if(event.getActionMasked()==MotionEvent.ACTION_UP){
                if(event.getRawY()-down[0]>a.dp(56))dialog.cancel();
                else v.performClick();
                return true;
            }
            return true;
        });
        drag.setOnClickListener(v->{});

        head=a.row();
        LinearLayout words=a.col();
        words.addView(a.label(title,21,a.TEXT));
        detail=a.text(subtitle,12,a.MUTED);
        detail.setPadding(0,a.dp(5),0,0);
        words.addView(detail);
        head.addView(words,new LinearLayout.LayoutParams(0,-2,1));
        Button close=a.btn("取消",dialog::cancel);
        close.setTextColor(a.MUTED);close.setTextSize(13);
        close.setBackground(a.ripple(a.BAR,12));
        close.setContentDescription("取消选择并关闭");
        head.addView(close,new LinearLayout.LayoutParams(a.dp(60),a.dp(48)));
        panel.addView(head,new LinearLayout.LayoutParams(-1,-2));
        // A bare View with WRAP_CONTENT resolves AT_MOST to all remaining height.
        // The old shared margin helper reset our spacer's fixed size, starving
        // the weighted list and even the footer on the actual Android launcher.
        panel.addView(new View(a),new LinearLayout.LayoutParams(-1,a.dp(13)));

        area=a.col();
        LinearLayout.LayoutParams areaParams=new LinearLayout.LayoutParams(-1,0,1f);
        panel.addView(area,areaParams);

        footer=a.row();
        confirm=a.primary("确定",()->{});
        confirm.setTypeface(Typeface.DEFAULT_BOLD);
        footer.addView(confirm,new LinearLayout.LayoutParams(-1,a.dp(50)));
        LinearLayout.LayoutParams footerParams=new LinearLayout.LayoutParams(-1,a.dp(50));
        footerParams.topMargin=a.dp(9);
        panel.addView(footer,footerParams);
        dialog.setContentView(panel,new android.view.ViewGroup.LayoutParams(-1,-1));
    }

    private void open() {
        if(a.isFinishing() || a.isDestroyed()) return;
        dialog.show();
        Window w=dialog.getWindow();
        if(w==null)return;
        w.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
        w.setGravity(Gravity.BOTTOM);
        w.addFlags(WindowManager.LayoutParams.FLAG_DIM_BEHIND);
        WindowManager.LayoutParams lp=w.getAttributes();
        lp.dimAmount=0.55f;
        w.setAttributes(lp);
        int width=Math.min(a.getResources().getDisplayMetrics().widthPixels,a.dp(620));
        int height=Math.min(a.dp(640),Math.round(a.getResources().getDisplayMetrics().heightPixels*.77f));
        // Cap relative to display: short screens still show a sheet rather than full-screen content.
        w.setLayout(width,height);
    }

    private ScrollView scroll(LinearLayout content) {
        ScrollView scroll=new ScrollView(a);
        scroll.setFillViewport(false);
        scroll.setClipToPadding(false);
        scroll.setVerticalScrollBarEnabled(false);
        scroll.addView(content,new ScrollView.LayoutParams(-1,-2));
        return scroll;
    }

    private Button option(String title,String small,boolean picked,Runnable callback) {
        Button row=a.btn(small==null||small.isEmpty()?title:title+"  ·  "+small,callback);
        row.setAllCaps(false);
        row.setGravity(Gravity.CENTER_VERTICAL|Gravity.START);
        row.setTextSize(15);
        row.setMinHeight(a.dp(50));
        row.setMinimumHeight(a.dp(50));
        row.setTextColor(picked?a.ACCENT:a.TEXT);
        row.setBackground(a.ripple(picked?a.TINT:a.CARD,13));
        row.setSelected(picked);
        if(picked)row.setCompoundDrawablesWithIntrinsicBounds(null,null,new Marks("check",a.ACCENT,a.dp(19)),null);
        row.setContentDescription(title+(small==null||small.isEmpty()?"":"，"+small)+(picked?"，已选择":"，未选择"));
        return row;
    }

    private void finish(String label,Runnable write) {
        confirm.setText(label);
        confirm.setOnClickListener(v->{
            if(a.busy||!dialog.isShowing())return;
            dialog.dismiss();
            write.run();
        });
    }

    /** Compact one-choice list, shared by entry, difficulty and mode. */
    static void show(MainActivity a,String title,String[] options,String selected,Consumer<String> change) {
        if(a.busy||options==null||options.length==0)return;
        ChoiceSheet sheet=new ChoiceSheet(a,title,"单选 · 确定后应用");
        final String[] chosen={Arrays.asList(options).contains(selected)?selected:options[0]};
        LinearLayout items=a.col();
        ScrollView scroll=sheet.scroll(items);
        sheet.area.addView(scroll,new LinearLayout.LayoutParams(-1,-1));
        final Runnable[] render={null};
        render[0]=()->{
            items.removeAllViews();
            for(String option:options){
                boolean active=option.equals(chosen[0]);
                Button row=sheet.option(option,"",active,()->{chosen[0]=option;render[0].run();});
                a.margin(items,row,3,5);
            }
            sheet.finish("确定 · "+chosen[0],()->change.accept(chosen[0]));
        };
        render[0].run();
        sheet.open();
        scroll.post(()->{
            int index=Arrays.asList(options).indexOf(chosen[0]);
            if(index>=0&&index<items.getChildCount())scroll.scrollTo(0,items.getChildAt(index).getTop());
        });
    }

    /** Two-column family/subgenre browser: browse categories without committing; choose one and apply. */
    static void genres(MainActivity a,JSONObject catalog,String family,String subtype,BiConsumer<String,String> change) {
        if(a.busy||catalog==null||catalog.length()==0)return;
        ArrayList<String> families=new ArrayList<>();
        Iterator<String> it=catalog.keys();
        int count=0;
        while(it.hasNext()){
            String key=it.next();
            JSONObject desc=catalog.optJSONObject(key);
            JSONArray sub=desc==null?null:desc.optJSONArray("subgenres");
            if(sub!=null&&sub.length()>0){families.add(key);count+=sub.length();}
        }
        if(families.isEmpty()){a.toast("暂无可用题材");return;}
        final String[] selected={families.contains(family)?family:families.get(0),subtype};
        final ChoiceSheet sheet=new ChoiceSheet(a,"选择题材",families.size()+" 类 · "+count+" 种原型 · 可继续编辑设定");
        LinearLayout columns=a.row();
        columns.setGravity(Gravity.TOP);
        LinearLayout left=a.col();left.setPadding(0,0,a.dp(8),0);
        LinearLayout right=a.col();right.setPadding(a.dp(5),0,0,0);
        ScrollView familyScroll=sheet.scroll(left),genreScroll=sheet.scroll(right);
        int screenDp=(int)(a.getResources().getDisplayMetrics().widthPixels/a.getResources().getDisplayMetrics().density);
        int leftWidth=Math.max(96,Math.min(128,screenDp/3));
        columns.addView(familyScroll,new LinearLayout.LayoutParams(a.dp(leftWidth),-1));
        View divider=new View(a);divider.setBackgroundColor(a.EDGE);
        columns.addView(divider,new LinearLayout.LayoutParams(a.dp(1),-1));
        columns.addView(genreScroll,new LinearLayout.LayoutParams(0,-1,1f));
        sheet.area.addView(columns,new LinearLayout.LayoutParams(-1,-1));

        final Runnable[] render={null};
        render[0]=()->{
            JSONObject group=catalog.optJSONObject(selected[0]);
            JSONArray list=group.optJSONArray("subgenres");
            ArrayList<String> options=new ArrayList<>();
            for(int j=0;j<list.length();j++)options.add(list.optString(j));
            if(!options.contains(selected[1]))selected[1]=options.get(0);

            // Rebuild only lightweight views; preserve the scroll position on category browse.
            int oldLeft=familyScroll.getScrollY();
            left.removeAllViews();
            for(String name:families){
                boolean active=name.equals(selected[0]);
                JSONObject d=catalog.optJSONObject(name);
                int n=d.optJSONArray("subgenres").length();
                Button item=sheet.option(name,"",active,()->{
                    if(!name.equals(selected[0])){selected[0]=name;selected[1]="";genreScroll.scrollTo(0,0);render[0].run();}
                });
                item.setTextSize(13);
                item.setPadding(a.dp(7),a.dp(7),a.dp(7),a.dp(7));
                item.setContentDescription(name+"，"+n+"个子题材"+(active?"，当前分类":""));
                // Avoid squeezing the rail with a wide drawable: the jade tint is the primary cue.
                item.setCompoundDrawablesWithIntrinsicBounds(null,null,null,null);
                a.margin(left,item,2,4);
            }
            familyScroll.post(()->familyScroll.scrollTo(0,oldLeft));
            int oldRight=genreScroll.getScrollY();
            right.removeAllViews();
            TextView eyebrow=a.label(selected[0],17,a.TEXT);
            a.margin(right,eyebrow,5,2);
            a.margin(right,a.text("选择一个子题材",12,a.MUTED),2,6);
            for(String option:options){
                boolean active=option.equals(selected[1]);
                Button item=sheet.option(option,"",active,()->{selected[1]=option;render[0].run();});
                a.margin(right,item,2,5);
            }
            a.margin(right,a.text("题材用于创世与叙事偏好；最终人物与剧情仍由世界规则及自主行动决定。",12,a.MUTED),9,4);
            genreScroll.post(()->genreScroll.scrollTo(0,oldRight));
            sheet.detail.setText(families.size()+" 类 · "+countLabel(catalog)+" 种原型 · "+selected[0]+" / "+selected[1]);
            sheet.finish("确定 · "+selected[1],()->change.accept(selected[0],selected[1]));
        };
        render[0].run();
        sheet.open();
        familyScroll.post(()->{
            int i=families.indexOf(selected[0]);
            if(i>=0&&i<left.getChildCount())familyScroll.scrollTo(0,left.getChildAt(i).getTop());
        });
    }

    private static int countLabel(JSONObject catalog) {
        int result=0;
        Iterator<String> it=catalog.keys();
        while(it.hasNext()){
            JSONObject f=catalog.optJSONObject(it.next());
            JSONArray list=f==null?null:f.optJSONArray("subgenres");
            if(list!=null)result+=list.length();
        }
        return result;
    }

    /** Multiple tags, updated only by a deliberate confirmation. */
    static void multi(MainActivity a,String title,List<String> choices,List<String> existing,Consumer<ArrayList<String>> change) {
        if(a.busy||choices==null||choices.isEmpty())return;
        LinkedHashSet<String> all=new LinkedHashSet<>(choices);
        if(existing!=null)all.addAll(existing);
        final LinkedHashSet<String> checked=new LinkedHashSet<>();
        if(existing!=null)checked.addAll(existing);
        final ChoiceSheet sheet=new ChoiceSheet(a,title,"多选 · 仅影响创世倾向");
        LinearLayout content=a.col();ScrollView scroll=sheet.scroll(content);
        sheet.area.addView(scroll,new LinearLayout.LayoutParams(-1,-1));
        final Runnable[] render={null};
        render[0]=()->{
            int pos=scroll.getScrollY();content.removeAllViews();
            LinearLayout row=null;int i=0;
            for(String tag:all){
                if(i%2==0){row=a.row();a.margin(content,row,2,4);}
                boolean selected=checked.contains(tag);
                Button chip=sheet.option(tag,"",selected,()->{
                    if(!checked.add(tag))checked.remove(tag);
                    render[0].run();
                });
                LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(0,-2,1);
                if(i%2!=0)p.leftMargin=a.dp(8);
                row.addView(chip,p);i++;
            }
            if(i%2!=0&&row!=null)row.addView(new View(a),new LinearLayout.LayoutParams(0,1,1));
            sheet.detail.setText("可多选 · 已选择 "+checked.size()+" 个 · 不预设人物命运");
            sheet.finish("完成 · "+checked.size()+" 个标签",()->{
                ArrayList<String> result=new ArrayList<>();
                for(String name:all)if(checked.contains(name))result.add(name);
                change.accept(result);
            });
            scroll.post(()->scroll.scrollTo(0,pos));
        };
        render[0].run();
        sheet.open();
    }
}
