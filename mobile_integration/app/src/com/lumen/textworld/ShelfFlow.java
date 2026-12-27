package com.lumen.textworld;

import android.app.AlertDialog;
import android.app.Dialog;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.GradientDrawable;
import android.text.InputFilter;
import android.text.TextUtils;
import android.view.Gravity;
import android.view.View;
import android.view.Window;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.EditText;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import org.json.JSONArray;
import org.json.JSONObject;

import static com.lumen.textworld.MainActivity.obj;

/** Local world library. All destructive operations are explicit backend transactions;
 * a menu, archive, or UI row never deletes a file on its own. */
final class ShelfFlow {
    private final MainActivity a;
    private boolean expandedTrash;

    ShelfFlow(MainActivity activity){a=activity;}

    private String title(JSONObject world) {
        return world.optString("title","未命名世界");
    }
    private String mode(JSONObject world) {
        String m=world.optString("mode");
        return "ultra".equals(m)?"标准模式":"multi".equals(m)?"真实模式":"模式未知";
    }
    private boolean identifier(String id){return id!=null&&id.matches("[0-9a-f]{32}");}
    private boolean idle() {
        if(a.busy||a.story.chatPending()){a.toast("请先等待当前剧情或本机操作结束。");return false;}
        if(a.pendingBackupWorld!=null&&!a.pendingBackupWorld.isEmpty()){a.toast("请先完成或取消当前备份文件选择。");return false;}
        return true;
    }
    private boolean deleteIdle(){
        if(!idle())return false;
        if(UpdateDownloadService.status(a).active()){
            a.toast("更新正在下载或校验，请完成或取消更新后再永久删除世界。");return false;
        }
        return true;
    }
    private void closeDrawer(Dialog d){if(d!=null&&d.isShowing())d.dismiss();}

    /** Compact rows in the shelf and the existing recent-world drawer. */
    void book(LinearLayout parent,JSONObject entry,Dialog drawer) {
        if(entry==null)return;
        final String id=entry.optString("id");
        if(!identifier(id))return;
        final boolean archived=entry.optBoolean("archived",false);
        final boolean active=id.equals(a.current)&&!archived;
        LinearLayout row=a.row();row.setGravity(Gravity.CENTER_VERTICAL);
        row.setMinimumHeight(a.dp(65));a.pad(row,8,5);
        row.setBackground(a.ripple(active?a.TINT:drawer==null?a.CARD:Color.TRANSPARENT,12));

        ImageView cover=new ImageView(a);
        cover.setImageDrawable(new Marks("book",active?a.ACCENT:a.MUTED,a.dp(22)));
        cover.setScaleType(ImageView.ScaleType.CENTER);
        cover.setBackground(a.bg(active?a.BAR:a.BG,9));
        cover.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        LinearLayout.LayoutParams iconParams=new LinearLayout.LayoutParams(a.dp(38),a.dp(45));
        iconParams.rightMargin=a.dp(10);row.addView(cover,iconParams);

        LinearLayout text=a.col();
        TextView name=a.label(title(entry),16,active?a.ACCENT:a.TEXT);
        name.setMaxLines(2);name.setEllipsize(TextUtils.TruncateAt.END);text.addView(name);
        String metadata=entry.optString("genre","未知题材")+"  ·  "+mode(entry);
        if(archived)metadata+="  ·  回收站";
        else if(active)metadata+="  ·  当前";
        TextView sub=a.text(metadata,12,a.MUTED);
        sub.setMaxLines(1);sub.setEllipsize(TextUtils.TruncateAt.END);a.margin(text,sub,4,0);
        row.addView(text,new LinearLayout.LayoutParams(0,-2,1));
        Runnable manage=()->{if(!idle())return;closeDrawer(drawer);menu(entry);};
        if(drawer==null){
            android.widget.ImageButton more=a.icon("more","管理 "+title(entry),a.MUTED,manage);
            more.setBackground(a.ripple(Color.TRANSPARENT,18));
            more.setMinimumHeight(a.dp(48));more.setMinimumWidth(a.dp(48));
            row.addView(more,new LinearLayout.LayoutParams(a.dp(48),a.dp(48)));
        }
        row.setContentDescription(title(entry)+"，"+metadata+(archived?"，点按恢复或永久删除":"，点按进入，长按管理"));
        a.click(row,()->{
            closeDrawer(drawer);
            if(archived)menu(entry);
            else if(active&&a.view!=null)a.screen("reader");
            else a.open(id);
        });
        row.setOnLongClickListener(v->{manage.run();return true;});
        a.margin(parent,row,2,5);
    }

    /** Bottom-aligned themed sheet for short actions and safe confirmations. */
    private final class Sheet {
        final Dialog dialog;
        final LinearLayout box;
        final ScrollView scroll;
        Sheet(String heading,String subtitle){
            dialog=new Dialog(a);dialog.requestWindowFeature(Window.FEATURE_NO_TITLE);
            dialog.setCancelable(true);dialog.setCanceledOnTouchOutside(true);
            box=a.col();box.setPadding(a.dp(18),a.dp(10),a.dp(18),a.dp(16));
            GradientDrawable background=new GradientDrawable();background.setColor(a.BAR);
            float r=a.dp(24);
            background.setCornerRadii(new float[]{r,r,r,r,0,0,0,0});box.setBackground(background);
            LinearLayout drag=a.row();drag.setGravity(Gravity.CENTER);
            View grip=new View(a);grip.setBackground(a.bg(a.EDGE,3));drag.addView(grip,a.dp(34),a.dp(4));box.addView(drag,-1,a.dp(18));
            LinearLayout header=a.row();
            LinearLayout words=a.col();TextView title=a.label(heading,20,a.TEXT);title.setMaxLines(2);
            title.setEllipsize(TextUtils.TruncateAt.END);words.addView(title);
            if(subtitle!=null&&!subtitle.isEmpty())a.margin(words,a.text(subtitle,13,a.MUTED),5,0);
            header.addView(words,new LinearLayout.LayoutParams(0,-2,1));
            Button cancel=a.btn("关闭",dialog::cancel);cancel.setTextColor(a.MUTED);
            cancel.setBackground(a.ripple(a.BAR,12));header.addView(cancel,a.dp(64),a.dp(48));
            box.addView(header,-1,-2);
            scroll=new ScrollView(a);
            scroll.setFillViewport(false);scroll.setVerticalScrollBarEnabled(false);scroll.setClipToPadding(false);
            scroll.addView(box,new ScrollView.LayoutParams(-1,-2));
            dialog.setContentView(scroll);
        }
        void info(String value,boolean warning){
            TextView info=a.text(value,14,warning?a.WARNING:a.TEXT);a.margin(box,info,8,6);
        }
        void action(String label,String detail,boolean danger,Runnable run){
            LinearLayout row=a.row();LinearLayout words=a.col();row.setMinimumHeight(a.dp(59));
            row.setBackground(a.ripple(a.CARD,13));a.pad(row,13,9);
            words.addView(a.label(label,15,danger?a.WARNING:a.TEXT));
            if(detail!=null&&!detail.isEmpty())a.margin(words,a.text(detail,12,a.MUTED),4,0);
            row.addView(words,new LinearLayout.LayoutParams(0,-2,1));
            TextView arrow=a.text("›",20,danger?a.WARNING:a.MUTED);
            arrow.setPadding(a.dp(8),0,0,0);row.addView(arrow);
            row.setContentDescription(label+"，"+detail);
            a.click(row,()->{dialog.dismiss();run.run();});a.margin(box,row,4,3);
        }
        void confirm(String label,boolean danger,Runnable run) {
            LinearLayout controls=a.row();
            controls.addView(a.btn("取消",dialog::cancel),new LinearLayout.LayoutParams(0,a.dp(50),1));
            Button ok=danger?a.btn(label,run):a.primary(label,run);
            if(danger){
                ok.setTextColor(a.WARNING);ok.setTypeface(Typeface.DEFAULT_BOLD);
                ok.setBackground(a.ripple(a.CARD,13));
            }
            LinearLayout.LayoutParams op=new LinearLayout.LayoutParams(0,a.dp(50),1);
            op.leftMargin=a.dp(10);controls.addView(ok,op);a.margin(box,controls,12,3);
        }
        void show(){
            if(a.isFinishing()||a.isDestroyed())return;
            dialog.show();Window w=dialog.getWindow();if(w==null)return;
            w.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
            w.addFlags(WindowManager.LayoutParams.FLAG_DIM_BEHIND);w.setDimAmount(.56f);
            w.setGravity(Gravity.BOTTOM);w.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);
            int width=Math.min(a.dp(620),a.getResources().getDisplayMetrics().widthPixels);
            box.measure(View.MeasureSpec.makeMeasureSpec(width,View.MeasureSpec.EXACTLY),View.MeasureSpec.makeMeasureSpec(0,View.MeasureSpec.UNSPECIFIED));
            int maximum=Math.round(a.getResources().getDisplayMetrics().heightPixels*.80f);
            w.setLayout(width,Math.min(Math.max(a.dp(160),box.getMeasuredHeight()),maximum));
        }
    }

    /** SAF document selection remains the only transfer boundary. These
     * confirmation sheets do not write, read, upload or delete any file. */
    void confirmImport(Runnable choose){
        if(!idle())return;
        Sheet sheet=new Sheet("导入世界备份","从已导出的 TextWorld 存档创建独立世界");
        sheet.info("选择你的文字世界 .twbackup.json（最大 16 MiB）。系统会校验内容并重放真实世界记录，校验通过才新建存档。",false);
        sheet.info("不会覆盖现有世界，不会调用 AI。不要导入来历不明或他人私密备份。",false);
        sheet.confirm("选择文件",false,()->{
            if(!idle())return;sheet.dialog.dismiss();choose.run();
        });
        sheet.show();
    }
    void confirmExport(String id,String name,Runnable choose){
        if(!idle()||!identifier(id))return;
        String target=name==null||name.trim().isEmpty()?"指定世界":name.trim();
        Sheet sheet=new Sheet("导出完整世界备份",target);
        sheet.info("世界编号： "+id,false);
        sheet.info("文件包含该世界的人物私密信息、隐藏剧情和已存档事实。请保存到你信任的位置，不要随意分享。",true);
        sheet.info("不包含 API 密钥、计费记录、全局偏好或世界意识问答。只导出副本，不删除、不覆盖游戏中当前存档。",false);
        sheet.confirm("选择位置",false,()->{
            if(!idle())return;sheet.dialog.dismiss();choose.run();
        });
        sheet.show();
    }

    void menu(JSONObject entry){
        if(!idle()||entry==null)return;
        final String id=entry.optString("id");if(!identifier(id))return;
        boolean archived=entry.optBoolean("archived",false);
        Sheet sheet=new Sheet(title(entry),archived?"回收站 · 已隐藏":"世界管理 · "+entry.optString("genre")+" · "+mode(entry));
        if(archived) {
            sheet.action("恢复到书架","恢复后可继续游戏，也可导出备份",false,()->restore(entry));
            sheet.action("永久删除","不可恢复 · 需要二次确认",true,()->beginDelete(entry));
        }else{
            sheet.action("重命名","只改变书名显示，不改世界事实",false,()->rename(entry));
            sheet.action("导出世界备份","保存到你指定的文件 · 可稍后重新导入",false,()->a.startExportFor(id,title(entry)));
            sheet.action("移入回收站","隐藏这个世界，存档仍完整保留",false,()->archive(entry));
            sheet.action("永久删除","不可恢复 · 需要二次确认",true,()->beginDelete(entry));
        }
        sheet.show();
    }

    private void rename(JSONObject entry){
        if(!idle())return;final String id=entry.optString("id");
        Sheet sheet=new Sheet("重命名世界","仅修改书架书名，保留原世界历史。");
        EditText editor=new EditText(a);editor.setSingleLine(true);editor.setText(title(entry));
        editor.setSelectAllOnFocus(true);editor.setSaveEnabled(false);
        editor.setFilters(new InputFilter[]{new InputFilter.LengthFilter(160)});
        editor.setTextColor(a.TEXT);editor.setHintTextColor(a.MUTED);editor.setTextSize(16);
        editor.setBackground(a.bg(a.CARD,12));a.pad(editor,12,12);a.styleControl(editor);
        a.margin(sheet.box,editor,8,3);
        sheet.confirm("保存",false,()->{
            String name=editor.getText().toString().trim();
            if(name.isEmpty()||name.codePointCount(0,name.length())>80){editor.setError("请输入1–80字");return;}
            if(!idle())return;
            sheet.dialog.dismiss();
            a.req(obj("op","world_rename","id",id,"title",name),r->{
                if(!id.equals(r.optString("id"))||!name.equals(r.optString("title_override"))){
                    a.problem("重命名回执不一致，请刷新书架核对。");return;
                }
                if(a.current.equals(id)&&a.view!=null)a.view.put("title",r.optString("title_override"));
                a.screen("saves");a.toast("世界已重命名");
            });
        });
        sheet.show();
    }

    private void clearOpen(String id){
        if(a.current.equals(id)){
            a.current="";a.view=null;a.story.forgetWorldView(id);
        }
        if(id.equals(a.getPreferences(0).getString("last_world","")))
            a.getPreferences(0).edit().remove("last_world").apply();
    }
    private void forgetDeleted(String id){
        // Invalidate targeted in-memory reader content only; the transaction
        // owns durable SQLite deletion and the other worlds are unaffected.
        a.story.forgetWorldView(id);clearOpen(id);
    }
    private void archive(JSONObject entry){
        if(!idle())return;final String id=entry.optString("id");
        Sheet sheet=new Sheet("移入回收站",title(entry));
        sheet.info("从书架隐藏，当前打开的世界将关闭。进度、对话、账单和存档仍保留；可在回收站恢复。",false);
        sheet.confirm("移入回收站",false,()->{
            if(!idle())return;sheet.dialog.dismiss();
            a.req(obj("op","world_archive","id",id,"confirmed",true),r->{
                if(!id.equals(r.optString("id"))||!r.has("archived")||!r.optBoolean("archived")){
                    a.problem("未获得移入回收站的有效回执，请刷新核对。");return;
                }
                clearOpen(id);a.screen("saves");a.toast("已移入回收站，可恢复");
            });
        });
        sheet.show();
    }
    private void restore(JSONObject entry){
        if(!idle())return;final String id=entry.optString("id");
        a.req(obj("op","world_restore","id",id),r->{
            if(!id.equals(r.optString("id"))||!r.has("archived")||r.optBoolean("archived")){
                a.problem("未获得恢复成功的有效回执，请刷新核对。");return;
            }
            a.screen("saves");a.toast("已恢复到书架");
        });
    }

    /** First explicit confirmation before requesting the backend's authoritative deletion preview. */
    private void beginDelete(JSONObject entry){
        if(!deleteIdle())return;final String id=entry.optString("id");if(!identifier(id))return;
        boolean retry="pending_cleanup".equals(entry.optString("status"));
        Sheet first=new Sheet(retry?"继续清理已确认删除的世界？":"永久删除世界？",title(entry));
        first.info(retry?"该世界先前已明确确认永久删除，当前仅继续清理尚未完成的记录。":"这不是移入回收站。永久删除不可恢复，将清理该世界的本机存档与关联记录。",true);
        first.info("可以先取消并导出备份。接下来会核对准确范围，再请你最终确认。",false);
        first.confirm("核对删除范围",true,()->{
            if(!deleteIdle())return;first.dialog.dismiss();
            requestDeletePreview(id);
        });
        first.show();
    }

    private void requestDeletePreview(String id){
        if(!identifier(id)||!deleteIdle())return;
        a.req(obj("op","world_delete_preview","id",id),r->{
            if(!id.equals(r.optString("id"))){a.problem("删除预览编号不一致。请刷新书架核对。");return;}
            String status=r.optString("status");
            if("deleted".equals(status)&&r.optBoolean("deleted",false)){
                forgetDeleted(id);a.screen("saves");a.toast("本机已无此世界，无需重复删除。");return;
            }
            String token=r.optString("token","");String display=r.optString("title","");
            if(!("preview".equals(status)||"pending_cleanup".equals(status))||!token.matches("[0-9a-f]{48}")||display.isEmpty()||r.optInt("revision",-1)<0){
                a.problem("删除预览无效，未发送永久删除请求。");return;
            }
            confirmDelete(r);
        });
    }

    /** Final confirmation binds the exact server-authoritative id, revision and short-lived token. */
    private void confirmDelete(JSONObject preview){
        final String id=preview.optString("id"), token=preview.optString("token");
        if(!identifier(id)||token.isEmpty()||!deleteIdle())return;
        boolean retry="pending_cleanup".equals(preview.optString("status"));
        Sheet finalSheet=new Sheet(retry?"确认继续清理":"最终确认 · 不可恢复",preview.optString("title"));
        finalSheet.info("世界编号："+id,false);
        finalSheet.info(preview.optString("confirmation_text","永久删除这个世界的本机相关记录，无法从回收站恢复。"),true);
        finalSheet.info("外部已导出的备份不会被删除；其他世界及全局设置不应受影响。",false);
        int seconds=preview.optInt("expires_in_s",0);
        if(seconds>0)finalSheet.info("此确认有效期约 "+seconds+" 秒，过期需重新核对。",false);
        finalSheet.confirm(retry?"继续清理":"永久删除",true,()->{
            if(!deleteIdle())return;finalSheet.dialog.dismiss();sendDelete(preview);
        });
        finalSheet.show();
    }
    private void sendDelete(JSONObject preview){
        if(!deleteIdle())return;
        final String id=preview.optString("id"),token=preview.optString("token");
        if(!identifier(id)||token.isEmpty()){a.problem("删除确认已无效，请重新核对。");return;}
        a.runJob("正在清理该世界的本机文件…",
                ()->{
                    // Same serialized engine worker. Release the SQLiteOpenHelper
                    // connection so the backend can clear only this world's native
                    // transcript in the durable tombstoned transaction.
                    a.story.log.close();
                    return PythonBridge.invoke(a.getApplicationContext(),obj("op","world_delete_confirm","id",id,"token",token,"confirmed",true));
                },
                result->{
                    if(!id.equals(result.optString("id"))){a.problem("删除回执编号不一致，请重新读取书架核对。");return;}
                    String status=result.optString("status");
                    if("deleted".equals(status)&&result.optBoolean("deleted",false)){
                        forgetDeleted(id);a.screen("saves");
                        a.toast("已永久删除本机世界"+(result.optBoolean("external_backups_preserved",false)?"；外部备份未删除。":"。"));
                    }else if("pending_cleanup".equals(status)&&!result.optBoolean("deleted",true)){
                        // Backend has entered durable tombstone: not an openable world, not a finished deletion.
                        forgetDeleted(id);a.screen("saves");
                        Sheet pending=new Sheet("删除尚未完成",preview.optString("title"));
                        pending.info(result.optString("message","该世界已停止开放，仍有文件尚未清理。"),true);
                        pending.info("可以再试一次清理；不会把尚未完成显示为删除成功。",false);
                        pending.confirm("重试清理",true,()->{
                            if(!deleteIdle())return;pending.dialog.dismiss();requestDeletePreview(id);
                        });
                        pending.show();
                    }else{
                        a.problem("尚未确认永久删除结果，未显示为成功。请刷新书架核对。");
                    }
                },reason->{
                    // The durable operation may have started before a transport failure.
                    // Close only the potentially stale local view; this is not a deletion or success claim.
                    clearOpen(id);a.screen("saves");
                    a.problem("永久删除未获成功回执，已请求刷新书架核对。"+(reason==null?"":"\n"+reason));
                });
    }

    void recycle(JSONArray archived){
        int count=archived==null?0:archived.length();
        LinearLayout section=a.col();
        LinearLayout header=a.row();a.pad(header,9,7);
        header.setBackground(a.ripple(a.BAR,12));
        LinearLayout labels=a.col();labels.addView(a.label("回收站 · "+count,15,a.TEXT));
        a.margin(labels,a.text("隐藏世界仍保存在本机",12,a.MUTED),4,0);
        header.addView(labels,new LinearLayout.LayoutParams(0,-2,1));
        android.widget.ImageButton toggle=new android.widget.ImageButton(a);
        toggle.setImageDrawable(new Marks("down",a.MUTED,a.dp(19)));
        toggle.setBackground(a.ripple(Color.TRANSPARENT,16));
        header.addView(toggle,a.dp(46),a.dp(46));section.addView(header);
        LinearLayout items=a.col();
        if(count==0)a.margin(items,a.text("回收站为空。",13,a.MUTED),7,8);
        else for(int i=0;i<count;i++){JSONObject entry=archived.optJSONObject(i);book(items,entry,null);}
        section.addView(items);
        Runnable update=()->{
            items.setVisibility(expandedTrash?View.VISIBLE:View.GONE);
            toggle.setRotation(expandedTrash?180f:0f);
            toggle.setContentDescription(expandedTrash?"收起回收站":"展开回收站");
            header.setContentDescription((expandedTrash?"收起":"展开")+"回收站，共"+count+"个");
        };
        Runnable flip=()->{expandedTrash=!expandedTrash;update.run();};
        a.click(header,flip);a.click(toggle,flip);update.run();a.margin(a.body,section,14,5);
    }

    /** A tombstoned world's files have not yet been fully removed; never treat it as active. */
    private void pendingCleanup(JSONArray items){
        if(items==null||items.length()==0)return;
        a.section("仍待清理");
        for(int i=0;i<items.length();i++){
            JSONObject entry=items.optJSONObject(i);if(entry==null||!identifier(entry.optString("id")))continue;
            LinearLayout row=a.col();row.setBackground(a.bg(a.CARD,12));a.pad(row,12,8);
            row.addView(a.label(title(entry),15,a.TEXT));
            a.margin(row,a.text("删除已开始 · 尚未完成",13,a.WARNING),4,2);
            a.margin(row,a.btn("核对并重试清理",()->beginDelete(entry)),4,0);
            a.margin(a.body,row,3,4);
        }
    }

    void render(){
        a.req(obj("op","shelf"),r->{
            if(!"saves".equals(a.page))return;
            JSONArray worlds=r.getJSONArray("worlds");
            a.margin(a.body,a.label("本机世界 · "+worlds.length(),16,a.TEXT),4,5);
            if(worlds.length()==0)a.caption("书架还是空的。确认开篇后，世界会自动出现在这里。");
            for(int i=0;i<worlds.length();i++)book(a.body,worlds.getJSONObject(i),null);
            LinearLayout actions=a.row();
            actions.addView(a.primary("新建世界",()->a.screen("create")),new LinearLayout.LayoutParams(0,a.dp(48),1));
            LinearLayout.LayoutParams second=new LinearLayout.LayoutParams(0,a.dp(48),1);second.leftMargin=a.dp(8);
            actions.addView(a.btn("从文件导入",a::startImport),second);
            a.margin(a.body,actions,10,5);
            recycle(r.optJSONArray("archived_worlds"));
            pendingCleanup(r.optJSONArray("pending_cleanup_worlds"));
            JSONArray recoveries=r.optJSONArray("publication_recovery");
            if(recoveries!=null)for(int i=0;i<recoveries.length();i++){
                JSONObject entry=recoveries.optJSONObject(i);
                if(entry!=null&&entry.optString("status").startsWith("unresolved"))
                    a.margin(a.body,a.text("一份未完成发布的本机存档保留在恢复区。未覆盖已有世界；请勿重复导入。",13,a.WARNING),8,5);
            }
            // Preserve earlier legacy-reader records; they remain read-only, not treated as deletable M9 worlds.
            a.runJob("读取旧档…",()->obj("old",a.legacy.list()),oldResult->{
                if(!"saves".equals(a.page))return;
                JSONArray old=oldResult.getJSONArray("old");
                if(old.length()>0)a.section("旧存档 · 只读");
                for(int i=0;i<old.length();i++){
                    JSONObject world=old.getJSONObject(i);
                    a.add(world.optString("title"),()->a.runJob("正在读取…",()->{
                        JSONArray es=a.legacy.events(world.optString("id"));
                        StringBuilder t=new StringBuilder(world.optString("opening"));
                        for(int k=0;k<es.length();k++){
                            JSONObject e=es.optJSONObject(k);
                            t.append("\n\n").append(e.optString("narrative",e.optString("text")));
                        }
                        return obj("text",t.toString());
                    },result->new AlertDialog.Builder(a).setTitle(world.optString("title"))
                            .setMessage(result.optString("text")).setPositiveButton("返回",null).show(),null));
                }
            },null);
        });
    }
}
