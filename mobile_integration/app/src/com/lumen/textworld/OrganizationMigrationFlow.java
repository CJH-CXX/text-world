package com.lumen.textworld;

import android.app.Dialog;
import android.graphics.Color;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.GradientDrawable;
import android.text.Editable;
import android.text.TextWatcher;
import android.view.Gravity;
import android.view.View;
import android.view.Window;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import org.json.JSONObject;
import java.util.*;
import static com.lumen.textworld.MainActivity.obj;

/** Owner-reviewed mapping of an original existing organization. Every
 * non-owner named member is initially unchecked; historical rows are never
 * checkbox controls. No model/paid request or new-join reward. */
final class OrganizationMigrationFlow {
    private final MainActivity a;private final MainActivity.Done applied;
    private OrganizationMigrationProtocol.Catalogue catalogue;
    private OrganizationMigrationFlow(MainActivity host,MainActivity.Done applied){a=host;this.applied=applied;}
    static boolean supported(JSONObject view){return view!=null&&view.optBoolean("portable_world")&&view.optJSONArray("organization_migrations")!=null;}
    static void open(MainActivity a){
        String dest=a.page;
        open(a,result->{a.view=result;a.story.updated(result);a.screen(dest);});
    }
    static void open(MainActivity a,MainActivity.Done applied){
        if(a.busy||a.isDestroyed()||a.isFinishing()||!supported(a.view))return;
        new OrganizationMigrationFlow(a,applied).inspect();
    }
    private boolean current(){
        return !a.busy&&!a.isDestroyed()&&!a.isFinishing()&&supported(a.view)&&catalogue!=null&&
            catalogue.world.equals(a.current)&&catalogue.revision==a.view.optLong("revision",-1);
    }
    private void inspect(){
        String world=a.current;long revision=a.view.optLong("revision",-1);
        Panel p=new Panel("正在核对原档组织","只读原始具名角色和实际出处");
        p.note("本机核对，不调用模型，不创建人物或登记成员。");p.button("等待真实原档核对…",null);
        p.dialog.setCancelable(false);p.dialog.setCanceledOnTouchOutside(false);p.open();
        a.runJob("正在读取真实原档组织…",()->PythonBridge.invoke(a.getApplicationContext(),obj("op","organization_import_inspect","id",world,"revision",revision)),r->{
            p.close();if(!world.equals(a.current)||a.view==null||a.view.optLong("revision")!=revision)return;
            try{catalogue=new OrganizationMigrationProtocol.Catalogue(r,a.view,world);directory();}
            catch(RuntimeException invalid){failure("未能完整核对当前结构化原档和具名名单。不会生成猜测的组织或人物。");}
        },reason->{p.close();failure(precise(reason,"当前来源未能完整核对。没有登记组织，请先核对原档。"));});
    }
    private String precise(String reason,String fallback){
        if(reason==null)return fallback;
        if(reason.contains("only verified original structured archive"))return "仅支持已核验的原始结构化外部JSON；自然语言推断或未知来源仍只保留档案，不映射。";
        if(reason.contains("stale migration revision")||reason.contains("世界已变化"))return "世界已经变化，请刷新后重选原档名单。";
        if(reason.contains("selected actor is not a verified named source member"))return "所选人物不在真实可选具名名单中；历史人物和未知角色不能加入。";
        if(reason.contains("source or candidate confirmation mismatch"))return "原档来源或已核对名单已变化，请重新预览。";
        if(reason.contains("来源组织所在地尚未确认"))return "原档组织所在地尚未确认，不能伪造地理位置。";
        return fallback;
    }
    private void failure(String message){
        if(a.isDestroyed()||a.isFinishing())return;
        Panel p=new Panel("尚未完成原档核对","原档保持");
        p.warn(message);p.secondary("关闭",p::close);p.open();
    }
    private void directory(){
        if(!current())return;
        Panel p=new Panel("原档组织映射","登记已有来源，而不是新成立或新入宗");
        p.note("原档人数可能只是统计。只允许你逐名确认已有角色；历史人物、未选成员和未知金库保持原样。");
        if(catalogue.organizations.isEmpty())p.note("当前结构化原档没有可核对的组织。不会凭描述创建宗门。");
        for(OrganizationMigrationProtocol.Organization o:catalogue.organizations.values()){
            LinearLayout box=p.card(o.name,o.locationText()+"\n"+o.declaredText()+"\n具名候选 "+o.members.size()+" 人；历史仅存 "+o.historical.size()+" 人。");
            if(o.available)a.margin(box,a.btn("逐人核对具名名单",()->{
                if(!current())return;p.close();pick(catalogue.selection(o));
            }),5,2);
            else{
                a.margin(box,a.text(o.reason,13,a.WARNING),3,3);
                a.margin(box,a.btn("查看来源名单（只读）",()->{p.close();readOnly(o);}),4,1);
            }
        }
        if(!catalogue.previous.isEmpty()){
            p.heading("已实际登记的原档组织");
            for(OrganizationMigrationProtocol.Receipt r:catalogue.previous.values()){
                LinearLayout box=p.card(r.candidate.name,r.timeLabel()+"。");
                a.margin(box,a.btn("查看已登记回执与原档名单",()->{p.close();history(r);}),4,1);
            }
        }
        p.secondary("关闭",p::close);p.open();
    }
    private void stats(Panel p,OrganizationMigrationProtocol.Organization o){
        p.note(o.locationText());p.note(o.declaredText()+"；具名候选 "+o.members.size()+" 人，历史仅存 "+o.historical.size()+" 人。");
        if(!o.reported.keys().hasNext())p.note("其他原档人数统计未确认。");
        else{
            LinearLayout detail=a.col();detail.setVisibility(View.GONE);
            for(String line:o.countLines())a.margin(detail,a.text(line,13,a.MUTED),2,2);
            Button more=a.btn("展开原档统计与出处",()->{boolean hidden=detail.getVisibility()!=View.VISIBLE;detail.setVisibility(hidden?View.VISIBLE:View.GONE);});
            a.margin(p.body,more,1,3);a.margin(detail,a.text("原档出处："+o.sourcePath,12,a.MUTED),2,2);p.body.addView(detail);
        }
    }
    private void member(Panel p,OrganizationMigrationProtocol.Member m,boolean selected){
        LinearLayout box=p.card(m.name,m.sourceText()+"\n"+(selected?m.mappedRole():m.relationText()));
        if(selected&&!"a".equals(m.actor))a.margin(box,a.text("原称谓只保留档案，不登记V5亲传关系。",12,a.MUTED),2,2);
    }
    private void historical(Panel p,Map<String,OrganizationMigrationProtocol.Member> rows){
        if(rows.isEmpty())return;
        p.heading("原档已故 · 仅历史人物（不可选择）");
        for(OrganizationMigrationProtocol.Member m:rows.values()){
            LinearLayout box=p.card(m.name,m.sourceText()+"\n原档状态："+m.statusEvidence+
                (m.currentSourceDate==null?"":"\n原档当前日期："+m.currentSourceDate)+"\n只保留历史，未列入运行成员。");
            // Exact source evidence when desired; no checkbox, no invite.
            LinearLayout detail=a.col();detail.setVisibility(View.GONE);
            detail.addView(a.text("原档角色出处："+m.sourcePath+"\n原档状态出处："+m.statusSourcePath,12,a.MUTED));
            a.margin(box,a.btn("查看原档依据",()->detail.setVisibility(detail.getVisibility()==View.VISIBLE?View.GONE:View.VISIBLE)),3,2);box.addView(detail);
        }
    }
    private void readOnly(OrganizationMigrationProtocol.Organization o){
        if(!current())return;Panel p=new Panel(o.name,"原档只读，不会登记运行成员");
        stats(p,o);if(!o.available)p.warn(o.reason);
        p.heading("原档具名候选（当前不可映射）");for(OrganizationMigrationProtocol.Member m:o.members.values())member(p,m,false);
        historical(p,o.historical);p.secondary("返回组织列表",()->{p.close();directory();});p.open();
    }
    private void pick(OrganizationMigrationProtocol.Selection s){
        if(!current())return;OrganizationMigrationProtocol.Organization o=s.organization;
        Panel p=new Panel(o.name+" · 具名核对","逐一确认实际属于本组织的具名人物");
        stats(p,o);p.note("本人为所选原档当前管理者，属于必要项。其余角色全部默认未勾选：即使原档称谓明确，仍要由你逐人确认。泛称角色不能按统计批量加入。");
        TextView count=a.text("已明确选入 "+s.size()+" 名（含本人）",14,a.TEXT);a.margin(p.footer,count,3,3);
        LinearLayout choices=a.col();
        final String[] filter={""};
        Map<String,Integer> sameNames=new HashMap<>();for(OrganizationMigrationProtocol.Member m:o.members.values())sameNames.put(m.name,sameNames.getOrDefault(m.name,0)+1);
        Runnable refresh=()->{
            choices.removeAllViews();int visible=0;
            for(OrganizationMigrationProtocol.Member m:o.members.values()){
                boolean owner="a".equals(m.actor);String query=filter[0].toLowerCase(Locale.ROOT);
                if(!owner&&!query.isEmpty()&&!m.name.toLowerCase(Locale.ROOT).contains(query)&&!m.sourceRole.toLowerCase(Locale.ROOT).contains(query))continue;
                visible++;
                LinearLayout box=a.col();a.pad(box,10,7);box.setBackground(a.bg(a.CARD,9));
                CheckBox check=new CheckBox(a);check.setText(owner?"本人："+m.name:m.name);check.setTextColor(a.TEXT);check.setTextSize(15);check.setSaveEnabled(false);
                check.setChecked(s.contains(m.actor));check.setEnabled(!owner);a.styleControl(check);box.addView(check);
                a.margin(box,a.text(m.sourceText()+"\n"+(owner?"必须核对本人现任管理权限":m.relationText()),13,a.MUTED),3,2);
                if(sameNames.get(m.name)>1)a.margin(box,a.text("同名人物的原档出处："+m.sourcePath,12,a.MUTED),2,2);
                final boolean[] resetting={false};
                if(!owner)check.setOnCheckedChangeListener((button,on)->{
                    if(resetting[0])return;
                    try{s.choose(m.actor,on);count.setText("已明确选入 "+s.size()+" 名（含本人）");}
                    catch(RuntimeException invalid){resetting[0]=true;check.setChecked(s.contains(m.actor));resetting[0]=false;a.toast(invalid.getMessage());}
                });
                a.margin(choices,box,3,5);
            }
            if(visible==0)a.margin(choices,a.text("未找到匹配具名人物。",13,a.MUTED),2,2);
        };
        p.heading("可核对的具名候选");
        if(o.members.size()>12){
            EditText search=new EditText(a);search.setSingleLine(true);search.setSaveEnabled(false);search.setHint("按原名或原档角色查找");search.setTextColor(a.TEXT);search.setHintTextColor(a.MUTED);
            search.setBackground(a.bg(a.CARD,8));a.pad(search,9,6);a.styleControl(search);a.margin(p.body,search,2,4);
            search.addTextChangedListener(new TextWatcher(){public void beforeTextChanged(CharSequence v,int st,int n,int af){}public void onTextChanged(CharSequence v,int st,int b,int n){filter[0]=v.toString().trim();refresh.run();}public void afterTextChanged(Editable e){}});
        }
        p.body.addView(choices);refresh.run();
        historical(p,o.historical);
        p.button("核对明确具名名单",()->{
            if(!current())return;a.hideKeyboard();p.close();preview(s);
        });
        p.secondary("返回组织列表",()->{p.close();directory();});p.open();
    }
    private void preview(OrganizationMigrationProtocol.Selection s){
        if(!current())return;
        final JSONObject q=s.previewRequest();Panel p=new Panel("正在核对明确名单","核对来源与实际运行条件");
        p.note("仅本机预览，尚未登记。");p.button("等待实际名单…",null);p.dialog.setCancelable(false);p.dialog.setCanceledOnTouchOutside(false);p.open();
        a.runJob("正在核对实际组织预览…",()->PythonBridge.invoke(a.getApplicationContext(),q),r->{
            p.close();if(!current())return;
            try{review(new OrganizationMigrationProtocol.Preview(r,s));}
            catch(RuntimeException invalid){a.toast("实际原档来源或具名名单已变化，未登记组织。");pick(s);}
        },reason->{p.close();if(current()){a.toast(precise(reason,"未获得完整实际预览；已明确选择保留。"));pick(s);}});
    }
    private void review(OrganizationMigrationProtocol.Preview pv){
        if(!current()||!pv.matches(a.view,a.current))return;OrganizationMigrationProtocol.Candidate c=pv.candidate;
        Panel p=new Panel("确认映射原有组织","只登记你明确选中的具名角色");
        p.heading(c.name);p.note("真实原档所在地："+c.placeLabel);
        p.note(pv.selection.organization.declaredText()+"；登记运行名单 "+c.count+" 人（含本人）。");
        p.note("本次未选 "+c.excluded.size()+" 人；历史仅存 "+c.historical.size()+" 人，原档全部保留。");
        if("proposed".equals(c.status))p.warn("仅本人：运行组织暂未形成，需未来真实独立成员加入；不会补齐原档人数。");
        else p.note("运行条件：明确所选的具名名单。");
        p.heading("本次实际登记名单");
        for(OrganizationMigrationProtocol.Member m:c.selected.values())member(p,m,true);
        if(!c.excluded.isEmpty()){
            p.heading("未选入（原档保留）");for(OrganizationMigrationProtocol.Member m:c.excluded.values())member(p,m,false);
        }
        historical(p,c.historical);
        p.heading("实际资产与权力边界");
        p.note("原档金库未知（不等于零）；不迁入未确认资产。独立运行金库初始为空，保持锁定治理。");
        p.note("只映射已有组织；不是历史创立或新入宗，不重新定位人物、不扩大人数、不形成亲传绑定、不发放奖励。");
        p.button("确认登记原有组织",()->send(p,pv));
        p.secondary("返回修改明确名单",()->{p.close();pick(pv.selection);});p.secondary("关闭（未登记）",p::close);p.open();
    }
    private void send(Panel p,OrganizationMigrationProtocol.Preview pv){
        if(!current())return;
        String request=UUID.randomUUID().toString().replace("-","");final JSONObject q;
        try{q=pv.authorize(a.view,a.current,request);}
        catch(RuntimeException invalid){a.toast("来源、名单或当前世界已变化，请重新预览。");return;}
        p.close();Panel wait=new Panel("正在登记原有组织","按实际确认的具名名单写入");
        wait.note("此操作不新建人物、不发历史收益，不会自动重试。");wait.button("等待真实登记回执…",null);wait.dialog.setCancelable(false);wait.dialog.setCanceledOnTouchOutside(false);wait.open();
        a.runJob("正在实际登记原有组织…",()->PythonBridge.invoke(a.getApplicationContext(),q),r->{
            wait.close();
            try{
                OrganizationMigrationProtocol.Receipt verified=OrganizationMigrationProtocol.confirmed(r,pv,request);
                applied.run(r);success(verified);
            }catch(Exception invalid){a.toast("未获得完整实际登记回执；请读取真实世界核对，不自动重试。");a.open(pv.selection.catalogue.world);}
        },reason->{wait.close();a.toast("登记回执未核对，可能已完成；重新读取世界，不自动重试。");a.open(pv.selection.catalogue.world);});
    }
    private void success(OrganizationMigrationProtocol.Receipt r){
        if(a.isDestroyed()||a.isFinishing())return;
        Panel p=new Panel("原有组织已实际登记",r.candidate.name);
        p.note(r.timeLabel()+"。");p.note("未产生新入宗、亲传接受、历史奖励或未确认金库资产。");
        if("proposed".equals(r.candidate.status))p.note("仅本人已登记；组织尚待真实独立加入。");
        else p.secondary("核对真实收徒许可（另行确认）",()->{p.close();DiscipleFlow.open(a);});
        p.button("关闭",p::close);p.open();
    }
    private void history(OrganizationMigrationProtocol.Receipt r){
        if(!current())return;Panel p=new Panel(r.candidate.name+" · 原档登记回执","实际登记时名单，不代表当前实时人数");
        p.note(r.timeLabel()+"。原档人数："+(r.candidate.declared==null?"未知":r.candidate.declared)+"。");
        p.heading("登记时具名人物");for(OrganizationMigrationProtocol.Member m:r.candidate.selected.values())member(p,m,true);
        if(!r.candidate.excluded.isEmpty()){p.heading("当时未选入（保留原档）");for(OrganizationMigrationProtocol.Member m:r.candidate.excluded.values())member(p,m,false);}
        historical(p,r.candidate.historical);
        p.note("运行登记不等于历史创立、入宗、亲传接受或奖励。当前真实成员状态见世界详情。");
        p.secondary("返回组织列表",()->{p.close();directory();});p.open();
    }
    private final class Panel {
        final Dialog dialog;final LinearLayout root,body,footer;
        Panel(String title,String sub){
            dialog=new Dialog(a);dialog.requestWindowFeature(Window.FEATURE_NO_TITLE);root=a.col();a.pad(root,16,12);
            GradientDrawable bg=new GradientDrawable();bg.setColor(a.BAR);float r=a.dp(22);bg.setCornerRadii(new float[]{r,r,r,r,0,0,0,0});root.setBackground(bg);
            root.addView(a.label(title,20,a.TEXT));a.margin(root,a.text(sub,12,a.MUTED),4,8);
            ScrollView scroll=new ScrollView(a);body=a.col();scroll.addView(body,-1,-2);root.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));
            footer=a.col();root.addView(footer,-1,-2);dialog.setContentView(root,new android.view.ViewGroup.LayoutParams(-1,-1));
        }
        void open(){if(a.isDestroyed()||a.isFinishing())return;dialog.show();Window w=dialog.getWindow();if(w==null)return;
            w.setGravity(Gravity.BOTTOM|Gravity.CENTER_HORIZONTAL);w.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));w.addFlags(WindowManager.LayoutParams.FLAG_DIM_BEHIND);
            w.setDimAmount(a.palette.lightTheme?.28f:.46f);w.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);
            w.setLayout(Math.min(a.getResources().getDisplayMetrics().widthPixels,a.dp(610)),Math.min(a.dp(760),(int)(a.getResources().getDisplayMetrics().heightPixels*.84f)));
        }
        void close(){dialog.dismiss();}
        void heading(String s){a.margin(body,a.label(s,15,a.TEXT),10,4);}
        void note(String s){a.margin(body,a.text(s,13,a.MUTED),3,4);}
        void warn(String s){a.margin(body,a.text(s,14,a.WARNING),3,5);}
        void button(String s,Runnable run){Button b=a.primary(s,run==null?()->{}:run);b.setEnabled(run!=null);a.margin(footer,b,4,0);}
        void secondary(String s,Runnable run){a.margin(footer,a.btn(s,run),3,0);}
        LinearLayout card(String t,String note){
            LinearLayout box=a.col();a.pad(box,12,9);box.setBackground(a.bg(a.CARD,10));box.addView(a.label(t,15,a.TEXT));
            a.margin(box,a.text(note,13,a.MUTED),3,2);a.margin(body,box,3,5);return box;
        }
    }
}
