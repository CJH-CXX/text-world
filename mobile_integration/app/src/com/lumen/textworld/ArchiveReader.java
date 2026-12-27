package com.lumen.textworld;

import android.app.Dialog;
import android.graphics.Color;
import android.graphics.drawable.ColorDrawable;
import android.text.Layout;
import android.view.Gravity;
import android.view.View;
import android.view.Window;
import android.view.WindowManager;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.TextView;
import org.json.JSONObject;
import java.util.ArrayList;
import java.util.List;
import static com.lumen.textworld.MainActivity.obj;

/** Independent read-only archive reader. Original text, summaries and gaps are never merged or regenerated. */
final class ArchiveReader {
    private static final int PAGE=8;
    private final MainActivity a;
    private final String world;
    private final Dialog dialog;
    private final LinearLayout root,body,footer;
    private final ScrollView scroll;
    private final TextView mode,status,previous,next;
    private ImportProtocol.ArchivePage page;
    private boolean directory=false,loading=false;
    private int directoryPosition,readerPosition;
    private final List<View> anchors=new ArrayList<>();

    static void open(MainActivity a){open(a,a.current);}
    static void open(MainActivity a,String world){
        if(a.busy)return;
        if(world==null||!world.matches("[a-f0-9]{32}")){a.toast("请先打开一个世界。");return;}
        ArchiveReader r=new ArchiveReader(a,world);r.show();r.load(0,-1);
    }

    private ArchiveReader(MainActivity activity,String world){
        a=activity;this.world=world;
        dialog=new Dialog(a);dialog.requestWindowFeature(Window.FEATURE_NO_TITLE);dialog.setCancelable(true);
        root=a.col();root.setBackgroundColor(a.BG);
        LinearLayout toolbar=a.row();a.pad(toolbar,10,4);
        TextView back=link("返回场景",a.MUTED,()->dialog.dismiss());toolbar.addView(back,a.dp(74),a.dp(44));
        TextView title=a.label("导入历史档案",17,a.TEXT);title.setGravity(Gravity.CENTER);
        toolbar.addView(title,new LinearLayout.LayoutParams(0,-2,1));
        mode=link("目录",a.ACCENT,this::toggleDirectory);toolbar.addView(mode,a.dp(58),a.dp(44));
        root.addView(toolbar,-1,-2);a.line(root);
        status=a.text("仅阅读实际档案，不重新生成缺失剧情。",12,a.MUTED);
        a.pad(status,17,5);root.addView(status,-1,-2);
        scroll=new ScrollView(a);scroll.setFillViewport(false);scroll.setClipToPadding(false);
        body=a.col();body.setPadding(a.dp(18),a.dp(7),a.dp(18),a.dp(15));scroll.addView(body,-1,-2);
        root.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));
        footer=a.row();a.pad(footer,14,3);footer.setBackgroundColor(a.BAR);
        previous=link("上一页",a.MUTED,()->{if(page!=null&&!loading)load(Math.max(0,page.offset-PAGE),-1);});
        next=link("下一页",a.ACCENT,()->{if(page!=null&&page.next!=null&&!loading)load(page.next,-1);});
        footer.addView(previous,new LinearLayout.LayoutParams(0,a.dp(44),1));
        TextView info=a.text("只读档案",12,a.MUTED);info.setGravity(Gravity.CENTER);
        footer.addView(info,new LinearLayout.LayoutParams(0,a.dp(44),1));
        footer.addView(next,new LinearLayout.LayoutParams(0,a.dp(44),1));
        root.addView(footer,-1,-2);
        dialog.setContentView(root,new android.view.ViewGroup.LayoutParams(-1,-1));
    }

    private TextView link(String label,int color,Runnable action){
        TextView t=a.text(label,14,color);t.setGravity(Gravity.CENTER);t.setMinHeight(a.dp(42));
        t.setBackground(a.ripple(Color.TRANSPARENT,8));t.setOnClickListener(v->action.run());return t;
    }

    private void show(){
        if(a.isDestroyed()||a.isFinishing())return;
        dialog.show();Window w=dialog.getWindow();if(w==null)return;
        w.setBackgroundDrawable(new ColorDrawable(a.BG));w.setLayout(-1,-1);
        w.addFlags(WindowManager.LayoutParams.FLAG_DRAWS_SYSTEM_BAR_BACKGROUNDS);
        ThemeFlow.systemBars(w,a.palette);
    }

    private void busy(boolean value){
        loading=value;mode.setEnabled(!value);previous.setEnabled(!value&&page!=null&&page.offset>0);
        next.setEnabled(!value&&page!=null&&page.next!=null);
        previous.setTextColor(previous.isEnabled()?a.MUTED:a.CONTROL_EDGE);
        next.setTextColor(next.isEnabled()?a.ACCENT:a.CONTROL_EDGE);
    }

    private void load(int offset,int target){
        if(loading||a.busy||!dialog.isShowing())return;
        busy(true);body.removeAllViews();anchors.clear();
        status.setText("正在读取实际历史档案…");
        ProgressBar wait=new ProgressBar(a);a.styleControl(wait);
        LinearLayout.LayoutParams spinner=new LinearLayout.LayoutParams(a.dp(32),a.dp(32));
        spinner.gravity=Gravity.CENTER_HORIZONTAL;spinner.topMargin=a.dp(20);body.addView(wait,spinner);
        a.runJob("正在读取档案…",()->PythonBridge.invoke(a.getApplicationContext(),obj("op","portable_history","id",world,"offset",offset,"limit",PAGE)),r->{
            if(!dialog.isShowing())return;
            try{
                if(r.has("id")&&!world.equals(r.optString("id")))throw new IllegalArgumentException("档案世界与请求不一致。");
                page=new ImportProtocol.ArchivePage(r,offset,PAGE);
                directoryPosition=readerPosition=0;busy(false);render(target);
            }catch(RuntimeException bad){error(bad.getMessage(),offset);}
        },reason->{if(dialog.isShowing())error(reason,offset);});
    }

    private void error(String reason,int offset){
        busy(false);body.removeAllViews();
        status.setText("档案读取未完成");
        a.margin(body,a.label("没有可显示的档案页",17,a.TEXT),13,5);
        a.margin(body,a.text(ImportProtocol.safeError(reason),14,a.WARNING),3,9);
        a.margin(body,a.text("当前场景和已有档案不会因此改变。",13,a.MUTED),2,4);
        a.margin(body,a.btn("重新读取这一页",()->load(offset,-1)),6,2);
    }

    private void toggleDirectory(){
        if(loading||page==null)return;
        if(directory){directoryPosition=scroll.getScrollY();directory=false;}
        else{readerPosition=scroll.getScrollY();directory=true;}
        render(-1);
    }

    private void render(int target){
        if(page==null||!dialog.isShowing())return;
        body.removeAllViews();anchors.clear();
        mode.setText(directory?"正文":"目录");
        status.setText(page.total==0?"此世界未提供历史档案":"档案条目 "+(page.offset+1)+"–"+(page.offset+page.items.size())+" / "+page.total+" · 仅历史资料");
        busy(false);
        if(page.items.isEmpty()){
            a.margin(body,a.text("没有导入的历史档案。不会凭空补写章节。",14,a.MUTED),9,0);
            return;
        }
        for(int i=0;i<page.items.size();i++){
            final int index=i;ImportProtocol.ArchiveItem item=page.items.get(i);
            if(directory){
                LinearLayout choice=a.col();a.pad(choice,8,10);
                choice.setMinimumHeight(a.dp(54));choice.setBackground(a.ripple(Color.TRANSPARENT,10));
                choice.addView(a.label(item.heading(),15,a.TEXT));
                a.margin(choice,a.text(item.kind.label+(item.date==null?"":" · "+item.date),12,kindColor(item.kind)),3,0);
                choice.setContentDescription(item.heading()+"，"+item.kind.label+"，打开阅读");
                a.click(choice,()->{directoryPosition=scroll.getScrollY();directory=false;render(index);});
                a.margin(body,choice,2,2);a.line(body);
            }else{
                LinearLayout entry=a.col();anchors.add(entry);
                a.margin(entry,a.label(item.heading(),19,a.TEXT),12,4);
                a.margin(entry,a.text(item.kind.label+(item.date==null?"":" · "+item.date),12,kindColor(item.kind)),0,9);
                if(item.kind==ImportProtocol.HistoryKind.SUMMARY)
                    a.margin(entry,a.text("以下仅是导入档案中的摘要，原章节正文未在此条提供。",12,a.MUTED),0,5);
                else if(item.kind==ImportProtocol.HistoryKind.MISSING)
                    a.margin(entry,a.text("该档案条目没有原文，不生成、不补齐。",14,a.WARNING),0,8);
                else if(item.kind==ImportProtocol.HistoryKind.UNKNOWN)
                    a.margin(entry,a.text("导入材料的原文/摘要性质未确认。",12,a.WARNING),0,5);
                if(item.text!=null){
                    // Exact archived characters, including paragraph breaks.
                    // Do not run narrative/ANE/markup routines on historical sources.
                    TextView prose=a.text(item.text,a.readSize,a.TEXT);
                    prose.setAutoLinkMask(0);prose.setLinksClickable(false);
                    prose.setTextIsSelectable(true);prose.setBreakStrategy(Layout.BREAK_STRATEGY_SIMPLE);
                    prose.setLineSpacing(0,readingScale());
                    a.margin(entry,prose,0,9);
                }else if(item.kind!=ImportProtocol.HistoryKind.MISSING)
                    a.margin(entry,a.text("档案未提供正文内容。",14,a.MUTED),2,8);
                a.margin(body,entry,0,10);
                if(i<page.items.size()-1)a.line(body);
            }
        }
        if(!directory&&page.next!=null)
            a.margin(body,link("继续阅读下一页",a.ACCENT,()->load(page.next,-1)),7,4);
        final int jump=target;
        scroll.post(()->{
            if(!dialog.isShowing())return;
            if(!directory&&jump>=0&&jump<anchors.size())scroll.scrollTo(0,anchors.get(jump).getTop());
            else scroll.scrollTo(0,directory?directoryPosition:readerPosition);
        });
    }

    private float readingScale(){return Math.max(1.7f,Math.min(1.9f,a.readingScale()));}

    private int kindColor(ImportProtocol.HistoryKind kind){
        if(kind==ImportProtocol.HistoryKind.ORIGINAL)return a.ACCENT;
        if(kind==ImportProtocol.HistoryKind.MISSING||kind==ImportProtocol.HistoryKind.UNKNOWN)return a.WARNING;
        return a.MUTED;
    }
}
