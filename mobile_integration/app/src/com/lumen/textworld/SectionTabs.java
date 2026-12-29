package com.lumen.textworld;

import android.graphics.Color;
import android.text.TextUtils;
import android.view.Gravity;
import android.view.View;
import android.widget.HorizontalScrollView;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.util.function.IntConsumer;

/** Small secondary navigation, independent of the two/three primary destinations. */
final class SectionTabs {
    static void show(MainActivity a,String[] labels,int active,IntConsumer choose){
        LinearLayout host=a.sections;
        host.removeAllViews();
        if(labels.length<2)return;
        HorizontalScrollView strip=new HorizontalScrollView(a);
        strip.setHorizontalScrollBarEnabled(false);
        strip.setOverScrollMode(View.OVER_SCROLL_IF_CONTENT_SCROLLS);
        strip.setFillViewport(true);
        LinearLayout row=a.row();strip.addView(row,-2,-2);
        int widest=0;
        for(int i=0;i<labels.length;i++){
            int pos=i;boolean selected=active==i;
            TextView item=selected?a.label(labels[i],14,a.ACCENT):a.text(labels[i],14,a.MUTED);
            item.setGravity(Gravity.CENTER);item.setSingleLine(true);
            item.setEllipsize(TextUtils.TruncateAt.END);item.setMinHeight(a.dp(46));
            item.setSelected(selected);item.setBackground(a.ripple(Color.TRANSPARENT,5));
            item.setOnClickListener(v->{if(!selected)choose.accept(pos);});
            LinearLayout cell=a.col();
            cell.addView(item,-1,-2);
            View underline=new View(a);
            underline.setBackgroundColor(selected?a.ACCENT:Color.TRANSPARENT);
            LinearLayout.LayoutParams line=new LinearLayout.LayoutParams(a.dp(26),a.dp(2));
            line.gravity=Gravity.CENTER_HORIZONTAL;cell.addView(underline,line);
            row.addView(cell);
            widest=Math.max(widest,(int)Math.ceil(item.getPaint().measureText(labels[i]))+a.dp(20));
        }
        int width=Math.max(widest,a.getResources().getDisplayMetrics().widthPixels/labels.length);
        for(int i=0;i<labels.length;i++)row.getChildAt(i).setLayoutParams(new LinearLayout.LayoutParams(width,-2,1));
        host.addView(strip,-1,-2);a.line(host);
        strip.post(()->{
            if(host==a.sections&&strip.isAttachedToWindow()){
                View focus=row.getChildAt(active);
                strip.scrollTo(Math.max(0,focus.getLeft()-(strip.getWidth()-focus.getWidth())/2),0);
            }
        });
    }
}
