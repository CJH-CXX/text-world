package com.lumen.textworld;

import android.content.Context;
import android.text.TextUtils;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.IOException;
import java.util.concurrent.Callable;

import static com.lumen.textworld.MainActivity.obj;

/** The only affirmative tap starts a local preview, followed by a narrowly scoped rewrite. */
final class RewriteSheet extends ReaderSheet {
    interface Applied {
        void apply(JSONObject receipt,JSONObject view, JSONObject editor) throws Exception;
    }

    private final RewriteTarget target;
    private final Applied callback;
    private final LinearLayout composer, waiting;
    private final Editor instruction;
    private final TextView guide, phase, pending;
    private final Button undo;
    private JSONObject last, reusable;
    private final JSONObject requested;
    private boolean pendingExists;
    private volatile boolean sent;
    private PythonBridge.StreamSession stream;
    private boolean custom, working, ready;

    static TextView entry(MainActivity a, Runnable open) {
        TextView link=a.text("重写本段",13,a.MUTED);
        link.setContentDescription("重写当前正文");
        link.setMinHeight(a.dp(48));
        link.setGravity(Gravity.CENTER_VERTICAL | Gravity.START);
        link.setBackground(a.ripple(android.graphics.Color.TRANSPARENT,8));
        a.pad(link,5,3);
        a.click(link,open);
        return link;
    }

    static void show(MainActivity a, Applied callback) {
        show(a,"",callback);
    }

    /** Use the host's already-formatted passage for the excerpt, never its raw actor IDs. */
    static void show(MainActivity a, String displayed, Applied callback) {
        show(a,displayed,null,callback);
    }

    /** Only a freshly re-read, matching pending rewrite may reuse its proposal token. */
    static void show(MainActivity a,String displayed,JSONObject requested,Applied callback) {
        if (a.busy || a.isDestroyed() || a.isFinishing()) return;
        if (a.view==null) {a.toast("没有可重写的当前正文");return;}
        if (!RewriteTarget.canRewrite(a.view)) {
            a.toast(Boolean.TRUE.equals(a.view.opt("portable_world"))
                    ?"导入的接续节点及历史原文保持不变；请先推进当前剧情。"
                    :"当前章节尚未确认，不能重写。");
            return;
        }
        if (!new RewriteTarget(a.view).matches(a.current,a.view)) {
            a.toast("没有可重写的当前正文");
            return;
        }
        RewriteSheet sheet=new RewriteSheet(a,displayed,requested,callback);
        sheet.open();
        if (sheet.visible()) sheet.readStatus();
    }

    private RewriteSheet(MainActivity host,String displayed,JSONObject requested,Applied callback) {
        super(host,"重写本段");
        this.callback=callback;
        this.requested=requested;
        target=new RewriteTarget(a.view);
        String initial=requested==null?"":requested.optString("text","");
        custom=!initial.isEmpty() && !RewriteTarget.DEFAULT.equals(initial);
        composer=a.col();
        body.addView(composer,-1,-2);
        if (requested!=null) composer.setVisibility(View.GONE);

        if (displayed!=null && !displayed.trim().isEmpty()) {
            TextView excerpt=a.text(excerpt(displayed),14,a.MUTED);
            excerpt.setMaxLines(2);
            excerpt.setEllipsize(TextUtils.TruncateAt.END);
            excerpt.setLineSpacing(a.dp(4),1f);
            a.margin(composer,excerpt,2,14);
        }

        Group choices=new Group("改写方式",new String[]{"default","custom"},
                new String[]{"按当前文风","自定要求"},custom?"custom":"default",2,value->choose("custom".equals(value)));
        composer.addView(choices.area);
        JSONObject preferences=a.view.optJSONObject("episode_options");
        String currentStyle=preferences==null?"":preferences.optString("style","");
        String prefix=currentStyle.isEmpty()?"":"当前文风： "+currentStyle+"。";
        guide=a.text(prefix+"保留原话和已发生的事，理顺叙述和对话。",14,a.TEXT);
        a.margin(composer,guide,15,7);
        instruction=new Editor("本次重写要求","例如，精简场景描写，让对话更自然。",
                RewriteTarget.LIMIT,custom?initial:"",this::refresh);
        a.margin(composer,instruction.area,9,0);
        guide.setVisibility(custom?View.GONE:View.VISIBLE);
        instruction.area.setVisibility(custom?View.VISIBLE:View.GONE);
        pending=a.text("",13,a.WARNING);
        pending.setVisibility(View.GONE);
        a.margin(composer,pending,7,1);
        undo=quiet("撤销上次重写",this::undo);
        undo.setVisibility(View.GONE);
        undo.setGravity(Gravity.CENTER_VERTICAL | Gravity.START);
        a.margin(composer,undo,3,1);

        waiting=a.col();
        phase=a.text("",15,a.TEXT);
        phase.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        a.margin(waiting,phase,6,8);
        body.addView(waiting,-1,-2);
        waiting.setVisibility(View.GONE);
        action("正在读取…",null);
    }

    private static String excerpt(String prose) {
        // Collapse stanza breaks only in this small preview. Keep the actual text intact.
        int n=Math.min(320,prose.codePointCount(0,prose.length()));
        String sample=prose.substring(0,prose.offsetByCodePoints(0,n));
        return sample.trim().replaceAll("[\\s\\p{Z}]+"," ");
    }

    private void choose(boolean manual) {
        custom=manual;
        guide.setVisibility(manual ? View.GONE : View.VISIBLE);
        instruction.area.setVisibility(manual ? View.VISIBLE : View.GONE);
        keyboard(instruction.input,manual);
        refresh();
    }

    private void readStatus() {
        if (!current()) return;
        ready=false;
        action("正在读取…",null);
        Context context=a.getApplicationContext();
        a.runJob("正在读取编辑记录…",()->PythonBridge.invoke(context,target.statusRequest()),r->{
            if (!visible() || !current()) return;
            JSONArray drafts=r.optJSONArray("pending");
            if (drafts==null || r.optJSONArray("edits")==null) {
                unavailable();
                return;
            }
            last=target.lastUndoable(r);
            undo.setVisibility(last!=null ? View.VISIBLE : View.GONE);
            pendingExists=drafts.length()>0;
            reusable=target.resume(requested,drafts);
            if (requested!=null && reusable==null) {
                composer.setVisibility(View.GONE);
                feedback("这份重写预览已失效。没有发送模型请求。",true);
                action("关闭",this::close);
                return;
            }
            composer.setVisibility(View.VISIBLE);
            ready=true;
            refresh();
        },reason->{if(visible())unavailable();});
        quietHost();
    }

    private void unavailable() {
        feedback("编辑记录未能读取，原文未变。",true);
        action("重新读取",this::readStatus);
    }

    private String words() { return custom?instruction.value():RewriteTarget.DEFAULT; }

    private boolean canResume() {
        return reusable!=null && words().equals(reusable.opt("text"));
    }

    private boolean current() {
        if (target.matches(a.current,a.view)) return true;
        close();
        a.toast(RewriteTarget.CHANGED);
        return false;
    }

    private void refresh() {
        if (working || !ready) return;
        if (!a.useApi || a.key.isEmpty()) {
            feedback("重写需要在设置中启用 DeepSeek。",false);
            action("前往设置",()->{close();a.screen("settings");});
            return;
        }
        boolean replace=pendingExists && !canResume();
        if (replace && pending.length()==0) pending.setText("继续将替换世界意识里待确认的编辑预览。");
        pending.setVisibility(replace ? View.VISIBLE : View.GONE);
        boolean valid=!custom || instruction.valid();
        boolean overflow=custom && instruction.size()>RewriteTarget.LIMIT;
        feedback(overflow ? "请把要求缩短到 600 字以内。" :
                "生成与审核最多 2 次模型请求，可能计费；原文可恢复。",overflow);
        action(replace?"替换预览并重写":"开始重写",valid ? this::start : null);
    }

    private void quietHost() {
        // runJob normally renders global controls; this modal owns the same status and stop action.
        if (a.progress!=null) a.progress.setVisibility(View.GONE);
        if (a.streamControls!=null) a.streamControls.setVisibility(View.GONE);
    }

    private void busy(boolean rewriting) {
        working=true;
        keyboard(instruction.input,false);
        lock(true);
        composer.setVisibility(View.GONE);
        waiting.setVisibility(View.VISIBLE);
        phase.setText(rewriting?"正在准备重写，原文会保留到审核通过。":"正在恢复上一个版本…");
        if (rewriting) {
            feedback("已发送的请求可能计费。",false);
            action("停止生成",this::stop);
        } else {
            feedback("",false);
            action("正在撤销…",null);
        }
    }

    private void start() {
        if (working || !ready || a.busy || !current() || (custom && !instruction.valid())) return;
        String words=words();
        JSONObject existing=canResume()?reusable:null;
        JSONObject auth=obj();
        if (!a.online(auth)) { refresh(); return; }
        Context context=a.getApplicationContext();
        sent=false;
        reusable=null;
        pendingExists=false;
        busy(true);
        PythonBridge.StreamSession session=new PythonBridge.StreamSession(this::onEvent);
        stream=session;
        Callable<JSONObject> task=()->{
            try {
                if(session.cancelled())throw new IOException("已停止，原文已保留。");
                JSONObject preview=existing!=null?existing:PythonBridge.invoke(context,target.preview(words));
                JSONObject confirmation=target.confirmation(preview,words);
                if(session.cancelled())throw new IOException("已停止，原文已保留。");
                confirmation.put("online",true).put("key",auth.getString("key")).put("model",auth.getString("model"));
                try {
                    sent=true;
                    JSONObject response=PythonBridge.invoke(context,confirmation,session);
                    return target.checked(response,preview,false);
                } finally {
                    confirmation.remove("key");
                }
            } finally {
                auth.remove("key");
            }
        };
        a.runStreamJob("正在重写…",session,task,result->finish(result,false),this::failure);
        quietHost();
    }

    private void undo() {
        if (working || !ready || a.busy || last==null || !current()) return;
        JSONObject edit=last;
        Context context=a.getApplicationContext();
        busy(false);
        a.runJob("正在撤销…",()->target.checked(PythonBridge.invoke(context,target.undo(edit)),edit,true),
                r->finish(r,true),this::failure);
        quietHost();
    }

    private void finish(JSONObject result, boolean undone) throws Exception {
        boolean late=stream!=null && stream.cancelled();
        stream=null;
        working=false;
        if (!current())return;
        close();
        callback.apply(result,result.getJSONObject("view"),result.optJSONObject("editor"));
        a.toast(undone?"已恢复上一版正文":late?"停止前已完成重写，可在重写面板撤销":"正文已重写，可在重写面板撤销");
    }

    private void failure(String reason) {
        boolean rewriting=stream!=null;
        stream=null;
        working=false;
        if (!visible())return;
        lock(false);
        waiting.setVisibility(View.GONE);
        composer.setVisibility(View.VISIBLE);
        refresh();
        // A failed or ambiguous receipt is never replayed on rotation or dismissal.
        String message=reason==null?"":reason.trim().replace('；','，');
        if (message.isEmpty() || message.length()>150 || message.contains("\n")
                || !message.matches(".*[\\u3400-\\u9fff].*")
                || message.matches(".*[A-Za-z0-9_./=-]{18,}.*"))
            message="没有收到完整回执，请重开存档核对。";
        if (rewriting && !message.contains("未发送") && !message.contains("计费"))
            message+=(message.endsWith("。")?"":"。")+(sent?"已发送的请求可能计费。":"未发送模型请求。");
        feedback(message,true);
        if(message.contains("核对") || message.contains("重新打开") || message.contains("重新预览")
                || message.contains("预览已失效") || message.contains("剧情已有变化")) {
            ready=false;
            undo.setVisibility(View.GONE);
            action("重新读取存档",()->{close();a.open(target.world);});
        } else if (rewriting && !sent) {
            ready=false;
            action("重新读取",this::readStatus);
        }
    }

    private void onEvent(JSONObject event) {
        if (!visible() || stream==null || stream.cancelled())return;
        String type=event.optString("type");
        // Tentative model text and technical diagnostics never replace the passage.
        String label="start".equals(type)?"正在重写正文…":
                "paragraph".equals(type)?"正在整理段落…":
                ("end".equals(type)||"final".equals(type))?"正在核对结果…":
                ("phase".equals(type)&&"settling".equals(event.optString("stage")))?"正在核对已确认章节…":null;
        if (label!=null && !TextUtils.equals(phase.getText(),label)) phase.setText(label);
    }

    private void stop() {
        if (stream==null || stream.cancelled())return;
        stream.cancel();
        phase.setText("已请求停止，正在核对本次结果…");
        action("等待停止…",null);
    }

    @Override void back() { if (working)stop(); else close(); }
    @Override void dismissed() { if (working && stream!=null)stream.cancel(); }
}
