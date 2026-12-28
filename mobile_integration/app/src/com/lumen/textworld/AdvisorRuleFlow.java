package com.lumen.textworld;

import android.app.Dialog;
import android.graphics.Color;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.GradientDrawable;
import android.text.Editable;
import android.text.InputType;
import android.text.TextWatcher;
import android.view.Gravity;
import android.view.View;
import android.view.Window;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import org.json.JSONObject;
import java.util.*;
import static com.lumen.textworld.MainActivity.obj;

/** World-awareness entry for literal author rules, NOT ordinary advisor chat.
 * Keeps the exact per-world draft in the current app session, including after
 * failure, back, model cancellation or successful registration. */
final class AdvisorRuleFlow {
    private final MainActivity a;
    private final Map<String,Draft> drafts=new LinkedHashMap<>();
    private static final class Draft {String raw="";AdvisorRuleProtocol.Proposal last;}
    AdvisorRuleFlow(MainActivity host){a=host;}
    static boolean supported(JSONObject v){
        JSONObject d=v==null?null:v.optJSONObject("domain");
        return v!=null&&v.optBoolean("portable_world")&&d!=null&&"a".equals(d.optString("owner"))&&
            d.optLong("revision",-1)==v.optLong("revision",-2)&&d.optString("schema").matches("TW-domain-[12345]");
    }
    private boolean current(String world,long revision){
        return !a.isDestroyed()&&!a.isFinishing()&&"advisor".equals(a.page)&&world.equals(a.current)&&supported(a.view)&&a.view.optLong("revision",-1)==revision;
    }
    void open(){
        if(a.busy||!supported(a.view)||!"advisor".equals(a.page))return;
        String world=a.current;Draft draft=drafts.computeIfAbsent(world,x->new Draft());
        edit(world,a.view.optLong("revision"),draft);
    }
    private void edit(String world,long revision,Draft draft){
        if(a.busy||!current(world,revision))return;
        Panel p=new Panel("按原话提出规则","本机核对，不会自动写入世界");
        p.note("请明确规则名称、具体数值、材料来源与限制。可用逐项文字或完整 JSON；不确定的内容保持待完善。");
        TextView example=a.text("写法示例（不是当前世界的实际物资）：设置商城规则「名称」；每次消耗2贡献点；获得1手册；从本人库存转入2手册作为储备。",12,a.MUTED);
        a.margin(p.body,example,3,8);
        EditText raw=new EditText(a);raw.setSaveEnabled(false);raw.setTextSize(16);raw.setTextColor(a.TEXT);raw.setHintTextColor(a.MUTED);
        raw.setHint("输入你的原话或完整规则 JSON…");raw.setGravity(Gravity.TOP);raw.setMinLines(5);raw.setMaxLines(10);
        raw.setInputType(InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_FLAG_MULTI_LINE);raw.setBackground(a.bg(a.CARD,10));a.pad(raw,12,9);a.styleControl(raw);
        raw.setText(draft.raw);raw.setSelection(raw.length());a.margin(p.body,raw,2,8);
        raw.addTextChangedListener(new TextWatcher(){
            public void beforeTextChanged(CharSequence s,int st,int count,int after){}
            public void onTextChanged(CharSequence s,int st,int before,int count){
                String updated=s.toString();if(!draft.raw.equals(updated)){draft.raw=updated;draft.last=null;}
            }
            public void afterTextChanged(Editable e){}
        });
        p.note("原话在本次应用会话内保留，不会转发到普通世界意识问答。");
        p.button("本机核对规则",()->{
            try{AdvisorRuleProtocol.normalized(draft.raw);}
            catch(RuntimeException invalid){p.warn(invalid.getMessage());return;}
            a.hideKeyboard();p.close();send(world,revision,draft,false);
        });
        p.secondary("关闭（保留原话）",p::close);p.open();
    }
    private void send(String world,long revision,Draft draft,boolean allowModel){
        if(a.busy||!current(world,revision)){a.toast("世界已变化，原话保留；请重新打开规则提案。");return;}
        final String original=draft.raw;final JSONObject query;
        try{query=AdvisorRuleProtocol.request(world,revision,original,allowModel);}
        catch(RuntimeException invalid){a.toast(invalid.getMessage());edit(world,revision,draft);return;}
        // The only online branch follows an explicit, separate one-shot
        // confirmation. Local proposal never calls online() or includes a key.
        if(allowModel&&!a.online(query)){edit(world,revision,draft);return;}
        Panel progress=new Panel(allowModel?"正在核对逐字分段":"正在本机核对","尚未登记或执行规则");
        progress.note(allowModel?"只对本次明确授权的原话分段；已发出的请求可能计费。不会自动重试。":"正在读取当前真实规则和有限物资。无需模型请求。");
        progress.dialog.setCancelable(false);progress.dialog.setCanceledOnTouchOutside(false);
        final PythonBridge.StreamSession session=allowModel?new PythonBridge.StreamSession(event->{}):null;
        if(session!=null){
            progress.button("停止本次解析",()->{});
            // Override the ordinary busy-gated app button: this action must
            // immediately reach the active serialized native cancel probe.
            progress.primary.setOnClickListener(v->{if(!session.cancelled()){session.cancel();progress.disable();progress.warn("已请求停止；原话保留，等待实际回执。");}});
        }else progress.button("等待本机核对…",null);
        progress.open();
        java.util.concurrent.Callable<JSONObject> task=()->{
            JSONObject ins=PythonBridge.invoke(a.getApplicationContext(),obj("op","rule_config_inspect","id",world,"revision",revision));
            JSONObject response=session==null?PythonBridge.invoke(a.getApplicationContext(),query):PythonBridge.invoke(a.getApplicationContext(),query,session);
            return obj("inspect",ins,"preview",response);
        };
        MainActivity.Done done=result->{
            progress.close();
            if(!current(world,revision)||!original.equals(draft.raw)){a.toast("场景或原话已变化，未提交任何规则。");return;}
            try{
                AdvisorRuleProtocol.Proposal verified=new AdvisorRuleProtocol.Proposal(result.getJSONObject("preview"),result.getJSONObject("inspect"),world,revision,original,allowModel);
                // A user stop invalidates even a token returned in the race.
                if(session!=null&&session.cancelled()){draft.last=null;edit(world,revision,draft);a.toast("已停止分段，原话保留；不会登记规则。");return;}
                draft.last=verified;review(world,revision,draft,verified);
            }catch(RuntimeException invalid){
                draft.last=null;edit(world,revision,draft);a.toast("未获得可核对的原话与规则凭证，原话已保留。");
            }
        };
        java.util.function.Consumer<String> fail=reason->{
            progress.close();draft.last=null;
            if(current(world,revision)&&original.equals(draft.raw)){
                edit(world,revision,draft);
                a.toast(allowModel?"本次分段未获得有效回执；原话保留，已发出的请求可能计费。":"本机核对未完成；原话保留，没有登记规则。");
            }
        };
        if(session!=null)a.runStreamJob("正在核对明确授权的原话…",session,task,done,fail);
        else a.runJob("正在本机核对真实规则…",task,done,fail);
    }
    private void review(String world,long revision,Draft draft,AdvisorRuleProtocol.Proposal proposal){
        if(a.busy||!current(world,revision)||!proposal.current(world,revision,draft.raw))return;
        Panel p=new Panel(proposal.ready?"规则候选已核对":"仍需完善规则","尚未实际登记、扣费或发放奖励");
        p.note(proposal.methodLabel());
        if(proposal.attempted)p.note(proposal.usedModel&&"model_segmented_exact_text".equals(proposal.method)
            ?"已收到并核对授权逐字分段；模型没有设置任何规则。用量按实际账单记录。":
            proposal.usedModel?"已收到模型回执，但未形成可采用的逐字分段；没有登记规则。以实际用量为准。":"本次尝试分段未得到有效回执；若请求已发送，按实际用量计费。");
        p.heading("你的原话");TextView original=a.text(proposal.raw,14,a.TEXT);original.setTextIsSelectable(true);a.margin(p.body,original,3,8);
        if(!proposal.raw.equals(proposal.canonical))p.note("本机核对仅忽略首尾空白；编辑器仍保留你输入的原话。");
        if(proposal.sourceDescription!=null){p.heading("已核对的原始规则出处");p.note(proposal.sourceDescription);}
        if(!proposal.evidence.isEmpty()&&!"author_json".equals(proposal.method)){
            p.heading("已经明确的原话字段");
            Set<String> seen=new LinkedHashSet<>();
            for(AdvisorRuleProtocol.Evidence e:proposal.evidence){
                String line=e.label()+"："+e.quote;
                if(seen.add(line))p.note(line);
            }
        }
        if(!proposal.problems.isEmpty()){p.heading("还缺什么");for(String issue:proposal.problems)p.warn(issue);}
        if(proposal.blocker!=null)p.warn(proposal.blocker);
        if(proposal.canReview()){
            p.note("当前候选只通过了规则校验。还需逐项核对实际费用、有限物资来源、条件和奖励后明确登记。");
            p.button("核对来源与登记成本",()->{
                if(!current(world,revision)||!proposal.current(world,revision,draft.raw)||draft.last!=proposal){a.toast("原话或场景已变化，请重新核对。");return;}
                p.close();
                RuleConfigSheet.openProposal(a,proposal,()->draft.raw,()->{
                    draft.last=null;
                    if(current(world,revision))edit(world,revision,draft);
                });
            });
        }else p.button("继续完善原话",()->{p.close();edit(world,revision,draft);});
        if(proposal.modelEligible){
            p.secondary("仅这段原话用 DeepSeek 分段",()->{
                if(a.busy||!current(world,revision)||draft.last!=proposal||!proposal.current(world,revision,draft.raw))return;
                final String snapshot=draft.raw;
                ReadingActionSheet.confirm(a,"确认仅发送这段原话",Collections.singletonList(snapshot),
                    "这一次可能计费。只发送原话供逐字分段；不发送世界档案、人物私档或普通对话，不补数值、不执行、不自动重试。",
                    "确认使用模型分段",()->{
                        if(!snapshot.equals(draft.raw)||draft.last!=proposal||!current(world,revision)){a.toast("原话已变化，请先重新本机核对。");return;}
                        p.close();send(world,revision,draft,true);
                    });
            });
        }
        if(proposal.ready&&!proposal.canReview())p.secondary("打开已有规则表单（原话保留）",()->{p.close();RuleConfigSheet.open(a);});
        p.secondary("返回原话",()->{p.close();edit(world,revision,draft);});p.secondary("关闭（保留原话）",p::close);p.open();
    }
    private final class Panel {
        final Dialog dialog;final LinearLayout body,footer,root;Button primary;
        Panel(String title,String sub){
            dialog=new Dialog(a);dialog.requestWindowFeature(Window.FEATURE_NO_TITLE);root=a.col();a.pad(root,17,12);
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
        void disable(){if(primary!=null)primary.setEnabled(false);}
        void heading(String t){a.margin(body,a.label(t,15,a.TEXT),9,4);}
        void note(String t){a.margin(body,a.text(t,13,a.MUTED),3,5);}
        void warn(String t){a.margin(body,a.text(t,14,a.WARNING),3,5);}
        void button(String label,Runnable action){
            primary=a.primary(label,action==null?()->{}:action);primary.setEnabled(action!=null);a.margin(footer,primary,4,0);}
        void secondary(String label,Runnable action){a.margin(footer,a.btn(label,action),3,0);}
    }
}
