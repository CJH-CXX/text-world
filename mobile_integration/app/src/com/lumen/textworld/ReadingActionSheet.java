package com.lumen.textworld;

import android.app.Dialog;
import android.graphics.Color;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.GradientDrawable;
import android.view.Gravity;
import android.view.Window;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import java.util.List;
import java.util.function.IntConsumer;

/** A small modern bottom sheet for actual risk/plan confirmation or explicit action selection. */
final class ReadingActionSheet {
    private final MainActivity a;
    private final Dialog dialog;
    private final LinearLayout box,body,footer;
    private int entries;

    private ReadingActionSheet(MainActivity a,String title,String description){
        this.a=a;dialog=new Dialog(a);dialog.requestWindowFeature(Window.FEATURE_NO_TITLE);
        dialog.setCancelable(true);dialog.setCanceledOnTouchOutside(true);
        box=a.col();a.pad(box,18,12);
        GradientDrawable rounded=new GradientDrawable();rounded.setColor(a.BAR);float r=a.dp(24);
        rounded.setCornerRadii(new float[]{r,r,r,r,0,0,0,0});box.setBackground(rounded);
        LinearLayout head=a.row();a.flex(head,a.label(title,19,a.TEXT));
        TextView close=link("取消",a.MUTED,dialog::dismiss);head.addView(close,a.dp(56),a.dp(44));box.addView(head);
        if(description!=null&&!description.isEmpty())a.margin(box,a.text(description,13,a.MUTED),2,8);
        ScrollView scroll=new ScrollView(a);scroll.setFillViewport(false);body=a.col();scroll.addView(body,-1,-2);
        LinearLayout.LayoutParams area=new LinearLayout.LayoutParams(-1,0,1f);
        box.addView(scroll,area);footer=a.col();box.addView(footer,-1,-2);
        dialog.setContentView(box,new android.view.ViewGroup.LayoutParams(-1,-1));
    }
    private TextView link(String words,int color,Runnable click){
        TextView t=a.text(words,14,color);t.setGravity(Gravity.CENTER);
        t.setMinHeight(a.dp(44));t.setBackground(a.ripple(Color.TRANSPARENT,9));
        t.setOnClickListener(v->click.run());return t;
    }
    private void show(){
        if(a.isFinishing()||a.isDestroyed())return;
        dialog.show();Window w=dialog.getWindow();if(w==null)return;
        w.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));w.setGravity(Gravity.BOTTOM);
        w.addFlags(WindowManager.LayoutParams.FLAG_DIM_BEHIND);WindowManager.LayoutParams attr=w.getAttributes();attr.dimAmount=.40f;w.setAttributes(attr);
        int width=Math.min(a.getResources().getDisplayMetrics().widthPixels,a.dp(620));
        int cap=Math.round(a.getResources().getDisplayMetrics().heightPixels*.74f);
        w.setLayout(width,Math.min(cap,a.dp(Math.min(600,198+58*Math.max(1,entries)))));

    }
    static void confirm(MainActivity a,String title,List<String> entries,String note,String button,Runnable commit){
        if(a.busy)return;
        ReadingActionSheet s=new ReadingActionSheet(a,title,note);
        s.entries=entries.size();
        for(String line:entries){
            if(line==null||line.isEmpty())continue;
            TextView t=a.text(line,15,a.TEXT);a.pad(t,1,7);s.body.addView(t,-1,-2);
            a.line(s.body);
        }
        Button go=a.primary(button,()->{if(!s.dialog.isShowing())return;s.dialog.dismiss();commit.run();});
        a.margin(s.footer,go,10,0);s.show();
    }
    static void pick(MainActivity a,String title,List<String> entries,String note,IntConsumer choose){
        if(a.busy||entries==null||entries.isEmpty())return;
        ReadingActionSheet s=new ReadingActionSheet(a,title,note);
        s.entries=entries.size();
        for(int i=0;i<entries.size();i++){
            final int index=i;
            TextView item=a.text(entries.get(i),15,a.TEXT);a.pad(item,5,11);item.setMinHeight(a.dp(44));
            item.setBackground(a.ripple(Color.TRANSPARENT,9));
            item.setOnClickListener(v->{if(a.busy||!s.dialog.isShowing())return;s.dialog.dismiss();choose.accept(index);});
            s.body.addView(item,-1,-2);a.line(s.body);
        }
        s.show();
    }
}
