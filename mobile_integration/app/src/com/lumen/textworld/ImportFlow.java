package com.lumen.textworld;

import android.app.Dialog;
import android.content.Intent;
import android.database.Cursor;
import android.graphics.Color;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.provider.OpenableColumns;
import android.os.SystemClock;
import android.view.Gravity;
import android.view.View;
import android.view.Window;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.TextView;
import org.json.JSONObject;
import org.json.JSONArray;
import java.io.IOException;
import java.io.InputStream;
import java.util.Locale;
import java.util.concurrent.atomic.AtomicBoolean;
import static com.lumen.textworld.MainActivity.obj;

/**
 * V029 user-driven, offline-by-default document import. All parser/migration
 * knowledge and final commit belong to the host, never the Android view.
 */
final class ImportFlow {
    static final int PICK_NATIVE=1431,PICK_JSON=1432,PICK_NATURAL=1433;
    private final MainActivity a;
    private Operation operation;
    private Dialog currentDialog;

    ImportFlow(MainActivity activity){a=activity;}

    private int request(ImportProtocol.SourceMode mode){
        return mode==ImportProtocol.SourceMode.NATIVE?PICK_NATIVE:mode==ImportProtocol.SourceMode.JSON?PICK_JSON:PICK_NATURAL;
    }

    private ImportProtocol.SourceMode mode(int request){
        switch(request){
            case PICK_NATIVE:return ImportProtocol.SourceMode.NATIVE;
            case PICK_JSON:return ImportProtocol.SourceMode.JSON;
            case PICK_NATURAL:return ImportProtocol.SourceMode.NATURAL;
            default:return null;
        }
    }

    private static final class DocumentInfo {
        final String name;final long size;
        DocumentInfo(String name,long size){this.name=name;this.size=size;}
    }

    private final class Operation {
        final ImportProtocol.SourceMode mode;
        final AtomicBoolean cancelled=new AtomicBoolean(false);
        final ImportProtocol.Stages stages=new ImportProtocol.Stages();
        volatile InputStream currentInput;
        volatile PythonBridge.StreamSession stream;
        long lastProgress=0;
        String name="已选文档";
        ProgressPanel panel;
        boolean confirming,modelAuthorized;
        Operation(ImportProtocol.SourceMode mode){this.mode=mode;}
        void cancel(){
            if(confirming)return; // A confirmed commit may already be atomic; do not promise cancellation.
            cancelled.set(true);PythonBridge.StreamSession session=stream;if(session!=null)session.cancel();
            InputStream in=currentInput;
            if(in!=null){
                Thread close=new Thread(()->{try{in.close();}catch(IOException ignored){}},"tw-import-close");
                close.setDaemon(true);close.start();
            }
        }
        boolean stopped(){return cancelled.get();}
    }

    void dispose(){
        Operation running=operation;if(running!=null)running.cancel();
        if(currentDialog!=null&&currentDialog.isShowing())currentDialog.dismiss();
        // Confirm is never automatically retried. A host commit can finish
        // after Activity destruction; its new save is discoverable on the shelf.
    }

    /** Three distinct entry choices, no file inspection until the user selects one. */
    void show(){
        if(a.busy||operation!=null){a.toast("请等当前操作完成");return;}
        Sheet sheet=new Sheet("导入与接续","选择你已有的存档或文档");
        sheet.description("先读取、解析、迁移与校验，再由你确认。不会覆盖现有世界；原生与 JSON 导入全程本机，自然语言可单独授权语义解析。");
        for(ImportProtocol.SourceMode mode:ImportProtocol.SourceMode.values()){
            LinearLayout card=a.col();a.pad(card,13,12);card.setBackground(a.ripple(a.CARD,13));
            card.addView(a.label(mode.title,16,a.TEXT));
            a.margin(card,a.text(mode.description,13,a.MUTED),4,0);
            if(mode==ImportProtocol.SourceMode.NATURAL)
                a.margin(card,a.text("缺少结构化事实时需补充资料。你也可以单独授权 DeepSeek 从原文提取事实。",12,a.MUTED),4,0);
            card.setContentDescription(mode.title+"，选择文件");
            card.setMinimumHeight(a.dp(68));a.click(card,()->{sheet.dialog.dismiss();pick(mode);});
            a.margin(sheet.body,card,3,5);
        }
        sheet.footer.addView(a.btn("取消",sheet.dialog::dismiss),-1,-2);sheet.open();
    }

    /** Optional Android file-manager share/VIEW route. Still the same
     * explicit source selection, locked verified preview and confirmation. */
    boolean showShared(Uri uri){
        if(a.busy||operation!=null||(currentDialog!=null&&currentDialog.isShowing())
            ||!SharedDocumentActivity.granted(a,uri))return false;
        Sheet sheet=new Sheet("导入已分享文档","文件应用已授予单个文档读取权限");
        sheet.description("尚未读取、上传或导入。请选择文档类型，先在本机核对；旧世界不会覆盖。自然语言的 AI 解析仍需另行授权。");
        for(ImportProtocol.SourceMode mode:ImportProtocol.SourceMode.values()){
            LinearLayout row=a.col();a.pad(row,13,11);row.setBackground(a.ripple(a.CARD,13));
            row.addView(a.label(mode.title,16,a.TEXT));
            a.margin(row,a.text(mode.description,13,a.MUTED),3,1);
            row.setContentDescription(mode.title+"，核对已分享文档");row.setMinimumHeight(a.dp(68));
            a.click(row,()->{sheet.dialog.dismiss();
                if(!SharedDocumentActivity.granted(a,uri)){a.toast("文件读取权限已失效，请重新分享。");return;}
                if(mode==ImportProtocol.SourceMode.NATURAL)naturalPermission(uri);
                else begin(mode,uri,false);
            });
            a.margin(sheet.body,row,3,5);
        }
        sheet.footer.addView(a.btn("取消",sheet.dialog::dismiss),-1,-2);sheet.open();return true;
    }

    private void pick(ImportProtocol.SourceMode mode){
        if(a.busy||operation!=null)return;
        try{
            Intent choose=new Intent(Intent.ACTION_OPEN_DOCUMENT)
                    .addCategory(Intent.CATEGORY_OPENABLE).setType("*/*")
                    .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            a.startActivityForResult(choose,request(mode));
        }catch(Exception error){a.toast("此设备没有可用的系统文件选择器。");}
    }

    /** Called before older onActivityResult branches. Handles only our request codes. */
    boolean onActivityResult(int request,int result,Intent data){
        ImportProtocol.SourceMode selected=mode(request);
        if(selected==null)return false;
        if(result!=android.app.Activity.RESULT_OK||data==null||data.getData()==null)return true;
        Uri uri=data.getData();
        if(!"content".equals(uri.getScheme())){a.toast("请通过系统文件选择器选取单个文档。");return true;}
        if(a.busy||operation!=null){a.toast("当前仍有本机操作，请稍后重试。");return true;}
        if(selected==ImportProtocol.SourceMode.NATURAL){naturalPermission(uri);return true;}
        begin(selected,uri,false);return true;
    }

    private void naturalPermission(Uri uri){
        final boolean available=a.useApi&&a.key!=null&&!a.key.isEmpty();
        Sheet sheet=new Sheet("自然语言档案","本次选择的单个文件");
        sheet.description("本机读取不会发送文档或产生模型费用。缺少可验证结构化事实时只能展示待补充项。");
        sheet.description("若授权 DeepSeek 语义解析，所选文本会分段发送给 DeepSeek，消耗你的 API 额度，可能计费。模型仅提取事实；核对预览前不会创建新世界。一次授权仅限本文件。");
        if(available){
            a.margin(sheet.footer,a.primary("允许本次 AI 解析（可能计费）",()->{
                sheet.dialog.dismiss();begin(ImportProtocol.SourceMode.NATURAL,uri,true);
            }),4,0);
        }else{
            sheet.description("当前没有已启用且可用的 DeepSeek Key。可在设置中配置后再选择文件。");
        }
        a.margin(sheet.footer,a.btn("仅本机核对",()->{sheet.dialog.dismiss();begin(ImportProtocol.SourceMode.NATURAL,uri,false);}),3,0);
        a.margin(sheet.footer,a.btn("取消",sheet.dialog::dismiss),3,0);sheet.open();
    }

    private DocumentInfo info(Uri uri){
        String name="已选文档";long size=-1;
        try(Cursor row=a.getContentResolver().query(uri,new String[]{OpenableColumns.DISPLAY_NAME,OpenableColumns.SIZE},null,null,null)){
            if(row!=null&&row.moveToFirst()){
                int n=row.getColumnIndex(OpenableColumns.DISPLAY_NAME),s=row.getColumnIndex(OpenableColumns.SIZE);
                if(n>=0&&!row.isNull(n)){
                    String label=row.getString(n);
                    if(label!=null&&!label.isEmpty())name=label.substring(0,Math.min(120,label.length()));
                }
                if(s>=0&&!row.isNull(s)&&row.getLong(s)>=0)size=row.getLong(s);
            }
        }catch(RuntimeException ignored){} // unknown size is measured from the real stream
        return new DocumentInfo(name,size);
    }

    private String formatHint(Operation op){
        if(op.mode!=ImportProtocol.SourceMode.NATURAL)return "json";
        return op.name.toLowerCase(Locale.ROOT).endsWith(".md")?"markdown":"text";
    }

    private void begin(ImportProtocol.SourceMode mode,Uri uri,boolean authorized){
        if(a.busy||operation!=null)return;
        if(authorized&&(mode!=ImportProtocol.SourceMode.NATURAL||!a.useApi||a.key.isEmpty())){
            a.toast("未启用 DeepSeek；没有发起模型请求。");return;
        }
        Operation work=new Operation(mode);work.modelAuthorized=authorized;operation=work;
        work.panel=new ProgressPanel(work);work.panel.open();
        final android.content.Context app=a.getApplicationContext();
        // Capture only the authorized current provider configuration; do not
        // put it into the preview DTO, archive, saved file, or later confirm.
        final String authKey=authorized?a.key:null,authModel=authorized?a.modelId:null;
        a.runJob("正在核对导入文件…",()->{
            DocumentInfo doc=info(uri);work.name=doc.name;
            try(InputStream stream=app.getContentResolver().openInputStream(uri)){
                work.currentInput=stream;
                ImportProtocol.ReadData raw=ImportProtocol.read(stream,doc.size,ImportProtocol.MAX_BYTES,
                    work::stopped,(done,total,finished)->{
                        long time=SystemClock.elapsedRealtime();
                        if(done==0||finished||time-work.lastProgress>=160){
                            work.lastProgress=time;
                            a.runOnUiThread(()->{if(active(work)){work.stages.measuredRead(finished);work.panel.read(done,total,finished);}});
                        }
                    });
                work.currentInput=null;
                if(work.stopped())throw new ImportProtocol.Cancelled();
                // Original/JSON/ordinary natural preview never calls a provider.
                // Only an explicitly approved single natural file can carry a key.
                work.stream=new PythonBridge.StreamSession(e->phase(work,e));
                a.runOnUiThread(()->{if(active(work)){work.stages.measuredRead(true);work.panel.backend();}});
                try{
                    JSONObject request=obj("op","portable_preview","kind",mode.wire,
                            "format",formatHint(work),"content",raw.content,"source_digest",raw.digest,"online",authorized);
                    if(authorized)request.put("key",authKey).put("model",authModel);
                    JSONObject reply=PythonBridge.invoke(app,request,work.stream);
                    if(work.stopped())throw new ImportProtocol.Cancelled();
                    // Validate the host's actual result before any UI indicates a usable preview.
                    ImportProtocol.preview(reply,mode,raw.digest,authorized);
                    // Keep only preview plus digest; do not retain the actual uploaded file text.
                    return obj("host_preview",reply,"local_digest",raw.digest);
                }finally{
                    PythonBridge.StreamSession session=work.stream;if(session!=null)session.close();work.stream=null;
                }
            }finally{work.currentInput=null;}
        },result->{
            if(operation!=work)return;
            work.panel.dismiss();operation=null;
            if(work.stopped()){a.toast("已取消预览，没有导入世界。");return;}
            ImportProtocol.Preview preview=ImportProtocol.preview(result.getJSONObject("host_preview"),mode,result.getString("local_digest"),authorized);
            showPreview(preview,mode,work.name);
        },reason->{
            if(operation!=work)return;
            work.panel.dismiss();operation=null;
            if(work.stopped()){a.toast("已取消预览，没有导入世界。");return;}
            failure("未完成导入预览",reason,false,mode);
        });
    }

    private boolean active(Operation work){return operation==work&&!a.isFinishing()&&!a.isDestroyed();}

    private void phase(Operation work,JSONObject event){
        if(!active(work)||!"phase".equals(event.optString("type")))return;
        String stage=event.optString("stage");
        if(stage.startsWith("import_"))stage=stage.substring(7);
        if("importing".equals(stage)||"save".equals(stage)||"commit".equals(stage)||"world_created".equals(stage)){
            if(work.confirming)work.panel.confirming();return;
        }
        try{
            work.stages.phase(stage,event.optString("status","active"),work.mode);work.panel.backend();
            // In the semantic extraction path the index denotes the segment
            // being processed, not a completed segment or a total percentage.
            if(work.modelAuthorized&&"parsing".equals(stage)){
                int part=event.optInt("completed",-1),total=event.optInt("total",-1);
                if(part>=1&&total>=part)work.panel.status.setText("正在解析第 "+part+" / "+total+" 段原文（可能计费）");
            }
        }catch(IllegalArgumentException ignored){/* invalid progress event is not a migration receipt */}
    }

    private void showPreview(ImportProtocol.Preview preview,ImportProtocol.SourceMode mode,String filename){
        if(a.isDestroyed()||a.isFinishing())return;
        Sheet sheet=new Sheet(preview.canConfirm?"核对即将导入的世界":"档案已读取，仍需补充事实",
                filename+" · "+(mode==ImportProtocol.SourceMode.JSON&&"portable".equals(preview.sourceType)?"可移植存档":mode.title));
        sheet.description(preview.canConfirm?(preview.usesModel?"已做 AI 事实提取并通过程序校验；请核对真实字段，尚未导入。":"这是已校验的本机预览，尚未导入。"):"未建立任何世界；不能将缺失的身份、资源或当前状态当作事实。");
        LinearLayout card=a.col();a.pad(card,13,11);card.setBackground(a.bg(a.CARD,12));
        a.margin(card,a.label(ImportProtocol.valueOrUnknown(preview.title),20,a.TEXT),0,4);
        pair(card,"主角",ImportProtocol.valueOrUnknown(preview.playerName));
        pair(card,"当前节点",preview.chapterLabel());
        if(preview.date!=null)pair(card,"时间",preview.date);
        if(preview.location!=null)pair(card,"地点",preview.location);
        if(preview.mode!=null)pair(card,"运行模式","ultra".equals(preview.mode)?"标准世界":"multi".equals(preview.mode)?"真实世界":preview.mode);
        if(preview.chapterCount!=null)pair(card,"已提供原文章节数",ImportProtocol.countOrUnknown(preview.chapterCount));
        pair(card,"历史档案条目",ImportProtocol.countOrUnknown(preview.historyCount));
        pair(card,"原文 / 摘要",ImportProtocol.countOrUnknown(preview.original)+" / "+ImportProtocol.countOrUnknown(preview.summaryOnly));
        pair(card,"缺失 / 未分类",ImportProtocol.countOrUnknown(preview.missing)+" / "+ImportProtocol.countOrUnknown(preview.unknown));
        if(preview.actorCount!=null||preview.namedNpcCount!=null)
            pair(card,"人物记录",ImportProtocol.countOrUnknown(preview.actorCount)+"（具名其他人物 "+ImportProtocol.countOrUnknown(preview.namedNpcCount)+"）");
        if(preview.declaredMemberCount!=null)pair(card,"档案声明成员数",ImportProtocol.countOrUnknown(preview.declaredMemberCount));
        a.margin(sheet.body,card,2,8);
        a.margin(sheet.body,a.label("主要人物",15,a.TEXT),3,4);
        if(preview.people.isEmpty())sheet.description("档案未提供主要人物列表。");
        for(ImportProtocol.Person person:preview.people)
            a.margin(sheet.body,a.text(person.name+(person.role==null?"":"  ·  "+person.role),14,a.TEXT),2,2);

        StringBuilder actual=new StringBuilder();
        for(ImportProtocol.Stage stage:ImportProtocol.Stage.values()){
            if(actual.length()>0)actual.append("  ·  ");
            actual.append(stage.label).append("：").append(stageLabel(preview.stages.get(stage)));
        }
        sheet.description(actual.toString());
        if(!preview.warnings.isEmpty()){
            a.margin(sheet.body,a.label("需留意",15,a.WARNING),6,3);
            for(String warning:preview.warnings)
                a.margin(sheet.body,a.text("• "+warning,13,a.TEXT),1,3);
        }
        if(!preview.missingFields.isEmpty()){
            a.margin(sheet.body,a.label("需要补充",15,a.WARNING),6,3);
            for(String field:preview.missingFields)
                a.margin(sheet.body,a.text("• "+field,13,a.TEXT),1,3);
        }
        if(preview.canConfirm){
            sheet.description("将创建新的独立存档；现有世界保留。接续档案中已确认的当前节点，不重新生成开篇。");
            Button go=a.primary("确认导入并继续",()->{sheet.dialog.dismiss();confirm(preview,mode);});
            a.margin(sheet.footer,go,4,0);
        }else{
            sheet.description(preview.usesModel?"目前不能确认迁移。请补齐原始资料；已授权的解析可能产生费用，但不会创建世界。":"目前不能确认迁移。可改用含明确人物、当前节点及世界状态的结构化 JSON，或关闭并补齐原始资料。");
            Button alternate=a.btn("选择结构化 JSON",()->{sheet.dialog.dismiss();pick(ImportProtocol.SourceMode.JSON);});
            a.margin(sheet.footer,alternate,4,0);
            if(mode==ImportProtocol.SourceMode.NATURAL)
                a.margin(sheet.footer,a.btn("重新选择自然语言文档",()->{sheet.dialog.dismiss();pick(mode);}),3,0);
        }
        a.margin(sheet.footer,a.btn("取消",sheet.dialog::dismiss),3,0);sheet.open();
    }

    private void confirm(ImportProtocol.Preview preview,ImportProtocol.SourceMode mode){
        if(a.busy||operation!=null||!preview.canConfirm||preview.token==null)return;
        final String oldWorld=a.current;
        Operation work=new Operation(mode);work.confirming=true;operation=work;work.stages.finalStates(preview.stages);
        work.panel=new ProgressPanel(work);work.panel.open();work.panel.confirming();
        a.runJob("正在保存独立世界…",()->{
            work.stream=new PythonBridge.StreamSession(e->phase(work,e));
            try{
                String runtimeMode="multi".equals(preview.mode)?"multi":"ultra";
                JSONObject result=PythonBridge.invoke(a.getApplicationContext(),obj("op","portable_confirm",
                        "token",preview.token,"source_digest",preview.sourceDigest,"confirmed",true,"mode",runtimeMode),work.stream);
                String id=ImportProtocol.confirmedId(result);
                if(id.equals(oldWorld))throw new IOException("新世界编号与原存档相同，未确认导入回执。");
                return obj("id",id,"publication_warnings",result.optJSONArray("publication_warnings"));
            }finally{PythonBridge.StreamSession s=work.stream;if(s!=null)s.close();work.stream=null;}
        },result->{
            if(operation!=work)return;
            work.panel.dismiss();operation=null;
            String id=result.getString("id");
            // Open the confirmed new save. Never invoke create/preview/article
            // generation from the import UI or replace the original world.
            JSONArray warning=result.optJSONArray("publication_warnings");
            a.toast(warning!=null&&warning.length()>0?"世界已保存；"+warning.optString(0):"已创建独立世界，接续当前节点。");a.open(id);
        },reason->{
            if(operation!=work)return;
            work.panel.dismiss();operation=null;
            failure("没有取得导入完成回执",reason,true,mode);
        });
    }

    private void failure(String title,String reason,boolean confirm,ImportProtocol.SourceMode mode){
        if(a.isDestroyed()||a.isFinishing())return;
        Sheet sheet=new Sheet(title,"本机导入");
        sheet.description(ImportProtocol.safeError(reason));
        sheet.description(confirm?"不得自动重复确认。请先返回书架检查是否已经出现新的独立存档；旧世界不会被本次导入覆盖。":"未执行保存确认。已有世界未被本次预览覆盖。");
        a.margin(sheet.footer,a.primary(confirm?"返回书架核对":"重新选择文件",()->{
            sheet.dialog.dismiss();if(confirm)a.screen("saves");else pick(mode);
        }),5,0);
        a.margin(sheet.footer,a.btn("关闭",sheet.dialog::dismiss),3,0);sheet.open();
    }

    private void pair(LinearLayout box,String name,String value){
        a.margin(box,a.text(name,12,a.MUTED),3,1);a.margin(box,a.text(value,14,a.TEXT),0,4);
    }

    private static String stageLabel(ImportProtocol.StageStatus status){
        if(status==null)return "待处理";
        switch(status){
            case DONE:return "完成";
            case ACTIVE:return "处理中";
            case BLOCKED:return "待补充";
            case SKIPPED:return "不适用";
            default:return "待处理";
        }
    }

    /** Live stage panel: no timer changes completion state. */
    private final class ProgressPanel {
        final Operation work;final Sheet sheet;
        final TextView bytes,status;final ProgressBar progress;
        final TextView[] labels=new TextView[4];final Button close;
        ProgressPanel(Operation work){
            this.work=work;
            sheet=new Sheet(work.confirming?"正在创建独立存档":"正在读取并校验档案","不会覆盖现有世界");
            for(ImportProtocol.Stage stage:ImportProtocol.Stage.values()){
                TextView t=a.text(stage.label+" · 待处理",15,a.MUTED);labels[stage.ordinal()]=t;a.margin(sheet.body,t,3,3);
            }
            progress=new ProgressBar(a,null,android.R.attr.progressBarStyleHorizontal);a.styleControl(progress);progress.setMax(100);
            progress.setIndeterminate(true);a.margin(sheet.body,progress,10,4);
            bytes=a.text("",13,a.MUTED);a.margin(sheet.body,bytes,2,4);
            status=a.text("正在准备文件读取…",14,a.TEXT);a.margin(sheet.body,status,3,4);
            close=a.btn("取消预览",()->{});
            close.setEnabled(!work.confirming);
            close.setOnClickListener(v->{if(!work.confirming&&active(work)){work.cancel();status.setText("正在取消，等待本机操作安全结束…");close.setEnabled(false);}});
            if(!work.confirming)sheet.footer.addView(close,-1,-2);
            sheet.dialog.setCancelable(false);sheet.dialog.setCanceledOnTouchOutside(false);
        }
        void open(){sheet.open();}
        void dismiss(){sheet.dialog.dismiss();}
        void update(){
            for(ImportProtocol.Stage stage:ImportProtocol.Stage.values()){
                ImportProtocol.StageStatus p=work.stages.states.get(stage);
                TextView row=labels[stage.ordinal()];row.setText(stage.label+" · "+stageLabel(p));
                row.setTextColor(p==ImportProtocol.StageStatus.DONE?a.ACCENT:p==ImportProtocol.StageStatus.ACTIVE?a.TEXT:p==ImportProtocol.StageStatus.BLOCKED?a.WARNING:a.MUTED);
            }
        }
        void read(long done,long total,boolean finished){
            update();
            progress.setIndeterminate(total<=0);
            if(total>0)progress.setProgress((int)Math.min(100L,done*100L/total));
            bytes.setText(byteLabel(done)+(total>0?" / "+byteLabel(total)+" · "+Math.min(100L,done*100L/total)+"%":" 已读取"));
            status.setText(finished?"文件已读取，准备本机解析。":"正在实际读取文档…");
        }
        void backend(){
            if(work.stopped())return;
            update();progress.setIndeterminate(true);
            bytes.setText("");
            status.setText(work.modelAuthorized?"正在处理你明确授权的本次档案解析；可能计费，未创建存档。":"正在本机解析、迁移或校验。仅在实际阶段回执到达后更新进度，不会自动创建世界。");
        }
        void confirming(){
            update();progress.setIndeterminate(true);bytes.setText("");status.setText("正在保存已经确认的新世界。请等待实际完成回执，不自动重试。");
        }
    }

    private static String byteLabel(long bytes){
        return bytes<1024?bytes+" B":bytes<1024*1024?String.format(Locale.ROOT,"%.1f KiB",bytes/1024.0):String.format(Locale.ROOT,"%.2f MiB",bytes/1048576.0);
    }

    /** Native, theme-aware bottom sheet with a bounded scroll area and fixed action footer. */
    private final class Sheet {
        final Dialog dialog;final LinearLayout root,body,footer;
        Sheet(String title,String sub){
            dialog=new Dialog(a);dialog.requestWindowFeature(Window.FEATURE_NO_TITLE);
            dialog.setCancelable(true);dialog.setCanceledOnTouchOutside(true);
            root=a.col();a.pad(root,18,13);
            GradientDrawable d=new GradientDrawable();d.setColor(a.BAR);float r=a.dp(24);
            d.setCornerRadii(new float[]{r,r,r,r,0,0,0,0});root.setBackground(d);
            root.addView(a.label(title,20,a.TEXT));
            a.margin(root,a.text(sub,12,a.MUTED),4,10);
            ScrollView scroll=new ScrollView(a);body=a.col();scroll.addView(body,-1,-2);
            root.addView(scroll,new LinearLayout.LayoutParams(-1,0,1f));
            footer=a.col();root.addView(footer,-1,-2);
            dialog.setContentView(root,new android.view.ViewGroup.LayoutParams(-1,-1));
        }
        void description(String words){a.margin(body,a.text(words,13,a.MUTED),3,5);}
        void open(){
            if(a.isDestroyed()||a.isFinishing())return;
            currentDialog=dialog;
            dialog.show();Window w=dialog.getWindow();if(w==null)return;
            w.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));w.setGravity(Gravity.BOTTOM);
            w.addFlags(WindowManager.LayoutParams.FLAG_DIM_BEHIND);
            WindowManager.LayoutParams attr=w.getAttributes();attr.dimAmount=.42f;w.setAttributes(attr);
            int width=Math.min(a.getResources().getDisplayMetrics().widthPixels,a.dp(620));
            int height=Math.min(a.dp(640),Math.round(a.getResources().getDisplayMetrics().heightPixels*.78f));
            w.setLayout(width,height);
        }
    }
}
