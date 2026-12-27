package com.lumen.textworld;

import android.app.Dialog;
import android.graphics.Color;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.GradientDrawable;
import android.text.InputType;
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
import org.json.JSONArray;
import org.json.JSONObject;
import java.util.*;
import java.util.function.Consumer;
import java.util.function.Supplier;

import static com.lumen.textworld.MainActivity.obj;
import static com.lumen.textworld.RuleConfigProtocol.*;

/** Owner-driven rule drafting. Nothing in an original description or the world
 * awareness prose is executed. All choices come from a fresh actual inspect. */
final class RuleConfigSheet {
    private final MainActivity a;
    private final String world;
    private final long revision;
    private Panel showing;
    private Inspect inspect;
    private DraftForm form;
    private boolean busy=false;
    private boolean policyOnly=false,discipleOnly=false;

    static void openPolicy(MainActivity a){
        if(a.busy||a.isDestroyed()||a.isFinishing()||a.view==null||!world(a.current))return;
        RuleConfigSheet sheet=new RuleConfigSheet(a);sheet.policyOnly=true;sheet.read();
    }
    static void openDisciplePolicy(MainActivity a){
        if(a.busy||a.isDestroyed()||a.isFinishing()||a.view==null||!world(a.current))return;
        RuleConfigSheet sheet=new RuleConfigSheet(a);sheet.discipleOnly=true;sheet.read();
    }
    static void open(MainActivity a){
        if(a.busy||a.isDestroyed()||a.isFinishing()||a.view==null||!world(a.current))return;
        new RuleConfigSheet(a).read();
    }
    private RuleConfigSheet(MainActivity host){a=host;world=a.current;revision=a.view.optLong("revision",-1);}
    private boolean current(){return a.view!=null&&world.equals(a.current)&&revision==a.view.optLong("revision",-2)&&!a.isFinishing()&&!a.isDestroyed();}
    private void read(){
        if(!current())return;
        Panel panel=new Panel("规则设置","读取原文明示规则与实际物资");
        panel.note("只核对这个世界的已确认资料，不调用模型、不自动注册规则。");
        panel.button("正在读取…",null);
        panel.open();
        a.runJob("正在核对真实规则资料…",()->PythonBridge.invoke(a.getApplicationContext(),
                obj("op","rule_config_inspect","id",world,"revision",revision)),r->{
            if(!panel.visible()||!current())return;
            try{
                inspect=new Inspect(r,world,revision);panel.close();
                if(discipleOnly){
                    if(inspect.discipleship!=null&&inspect.discipleship.canPropose&&inspect.kinds.contains("discipleship_policy")){
                        form=new DraftForm(null,null,"discipleship_policy");form.open();
                    }else discipleBlocked();
                }else if(policyOnly&&inspect.kinds.contains("gift_policy")){form=new DraftForm(null,null,"gift_policy");form.open();}
                else sources();
            }
            catch(RuntimeException bad){showFailure(panel,bad.getMessage(),false);}
        },reason->{if(panel.visible())showFailure(panel,reason,false);});
    }
    private void discipleBlocked(){
        Panel p=new Panel("尚不能开启真实收徒","当前实际组织、资格或旧规则需要核对");
        if(inspect.discipleship==null)p.warn("尚未提供实际收徒资格资料；不会推断境界、组织或亲传人数。");
        else if(inspect.discipleship.current!=null)p.note("真实收徒许可已启用；不会重新设置来清空既有绑定或邀约。");
        else for(String problem:inspect.discipleship.problems())p.warn(problem);
        p.note("旧存档、旧原文和已结算记录保持。");p.secondary("关闭",p::close);p.open();
    }
    private String safe(String s){
        if(s==null||s.trim().isEmpty()||s.length()>1000||s.contains("Traceback")||s.contains("/workspace/")||s.contains("Bearer "))
            return "未得到完整规则回执。请重新读取当前世界。";
        return s;
    }
    private void showFailure(Panel panel,String why,boolean uncertain){
        panel.body.removeAllViews();panel.footer.removeAllViews();
        panel.note(safe(why));
        panel.note(uncertain?"规则确认可能已写入，请先重新读取世界核对。不自动重试。":"没有执行规则、扣费或创建人物。");
        panel.button(uncertain?"重新读取世界":"重新读取规则",()->{panel.close();if(uncertain){a.open(world);}else read();});
        panel.secondary("关闭",panel::close);
    }
    private void sources(){
        if(!current())return;
        Panel p=new Panel("规则设置","原文规则与真实可配置机制");
        p.note("保存的文字不等于已生效的规则。只有明确成本、现有奖励或单位和有限来源，才可以登记。");
        p.button("新增作者规则",()->{p.close();kindPicker(null,null);});
        if(inspect.sources.isEmpty())p.note("此世界暂无可读取的原始规则描述。可以明确新增作者规则，但不能凭空创造货币、物品或角色关系。");
        else{
            p.heading("原文规则");
            LinearLayout list=a.col();p.body.addView(list);
            drawSources(p,list,0);
        }
        if(!inspect.registered.isEmpty()){
            p.heading("已登记规则");
            int n=0;for(Option option:inspect.registered){
                if(n++>=16){p.note("其他登记规则可在当前系统面板查看。");break;}
                boolean unused=Boolean.FALSE.equals(option.raw.opt("used"));
                p.row(option.label,unused?"尚未使用 · 可明确重配":"已有使用或状态未确认 · 不可替换",
                    unused?()->{p.close();kindPicker(null,option);}:null);
            }
        }
        p.secondary("关闭",p::close);p.open();
    }
    private void drawSources(Panel p,LinearLayout list,int start){
        List<Source> all=new ArrayList<>(inspect.sources.values());int end=Math.min(all.size(),start+12);
        for(int i=start;i<end;i++){
            Source source=all.get(i);TextView row=a.text(source.description,15,a.TEXT);row.setMaxLines(3);row.setEllipsize(android.text.TextUtils.TruncateAt.END);
            LinearLayout item=a.col();a.pad(item,10,8);item.setBackground(a.ripple(a.CARD,11));item.addView(row);
            String subtitle=source.narrativeOnly()?"叙事偏好 · 不转成机器规则":source.facts.isEmpty()?"文字记录 · 待核对具体参数":"有原文明示数值 · 仍待确认";
            a.margin(item,a.text(subtitle,12,a.MUTED),4,0);
            a.click(item,()->{p.close();sourceSheet(source);});a.margin(list,item,3,5);
        }
        if(end<all.size()){
            Button more=a.btn("继续查看原文规则（还有 "+(all.size()-end)+" 条）",()->{});
            more.setOnClickListener(v->{list.removeView(more);drawSources(p,list,end);});
            a.margin(list,more,3,4);
        }
    }
    private void sourceSheet(Source source){
        Panel p=new Panel("核对原始规则",source.narrativeOnly()?"仅保存作者叙事偏好":"来源文字 · 尚未自动启用");
        p.heading("原文");TextView text=a.text(source.description,15,a.TEXT);text.setTextIsSelectable(true);text.setLineSpacing(a.dp(3),1.3f);p.body.addView(text);
        if(!source.facts.isEmpty()){
            p.heading("可从整句确认的字段");
            for(Hint h:source.facts)p.note(("costs".equals(h.field)?"每次消耗":"登记奖励")+"："+inspect.assetLabel(h.asset)+" × "+h.quantity);
            p.note("这些字段只是原文明示的候选，仍须你确认来源、储备和完整机制。");
        }else p.note("原文不足以确定具体价格、奖池权重、修为单位或真实来源；不能凭描述自行补造。");
        if(!source.narrativeOnly())p.button("选择机制并完善",()->{p.close();kindPicker(source,null);});
        p.secondary("返回原文列表",()->{p.close();sources();});p.open();
    }
    private void kindPicker(Source source,Option replacement){
        if(!current())return;
        Panel p=new Panel("选择实际规则机制","只支持已验证的有限机制");
        if(source!=null)p.note(source.description);
        if(replacement!=null)p.note("替换未曾结算的规则："+replacement.label+"。历史已使用规则不会被覆盖。");
        for(String kind:inspect.kinds){
            if("discipleship_policy".equals(kind)&&replacement!=null)continue;
            String hint=kind.equals("discipleship_policy")?"仅明确实际组织、最低数值资格与两项上限，不招募或发奖励。":
                kind.equals("disciple_accepted")?"仅独立人物真实接受且绑定有效后，按有限储备领取一次奖励。":
                kind.equals("gift_policy")?"明确开启或调整邀请上限；不扣库存、不替独立人物接受。":
                kind.equals("summon")?"明确一次到达、费用及真实供给；来者自主选择。":
                kind.equals("draw")?"设置确定整数权重及有限已有奖池。":
                kind.equals("training")?"明确独立人物、数值单位、时间与上限。":
                kind.equals("cultivation_feedback")?"只按已完成的真实修习凭证返还。":
                kind.equals("direct_gift")?"只在真实赠礼且已被接受后按明示规则返还。":"明确货币、兑换物资与真实储备。";
            if(source!=null&&source.hints.contains(kind))hint+="（原文可能涉及此机制，仍需你选择）";
            p.row(kindLabel(kind),hint,()->{p.close();
                if("discipleship_policy".equals(kind)&&(inspect.discipleship==null||!inspect.discipleship.canPropose)){discipleBlocked();return;}
                form=new DraftForm(source,replacement,kind);form.open();
            });
        }
        p.secondary("返回",()->{p.close();sources();});p.open();
    }
    private void preview(DraftForm f){
        if(busy||!current())return;
        final JSONObject draft;
        try{draft=f.collect();}catch(Exception e){f.panel.feedback(safe(e.getMessage()));return;}
        busy=true;f.panel.feedback("正在核对真实规则与有限物资…");
        f.panel.setActionEnabled(false);
        a.runJob("正在验证候选规则…",()->PythonBridge.invoke(a.getApplicationContext(),
                obj("op","rule_config_preview","id",world,"revision",revision,"draft",draft)),r->{
            busy=false;if(!f.panel.visible()||!current())return;
            try{
                Preview pv=new Preview(r,inspect,draft);
                f.panel.close();previewSheet(f,pv);
            }catch(RuntimeException bad){f.panel.feedback(safe(bad.getMessage()));f.panel.setActionEnabled(true);}
        },reason->{busy=false;if(f.panel.visible()){f.panel.feedback(safe(reason));f.panel.setActionEnabled(true);}});
    }
    private void previewSheet(DraftForm f,Preview pv){
        Panel p=new Panel(pv.ready?"核对规则候选":"仍需完善规则","未实际执行任何规则");
        if(!pv.ready){
            p.note("此候选尚未满足明确规则或有限来源。已有资料及输入不会被覆盖。");
            for(String t:pv.problems)p.warn(t);
            if(pv.problems.isEmpty())p.warn("还没有完整、可验证的候选。");
        }else describeCandidate(p,pv,f.authorNote==null?null:f.authorNote.value());
        for(String note:pv.notes)p.note(note);
        if(pv.ready&&pv.canCommit){
            p.button(pv.disciplePolicy!=null?"确认收徒许可":pv.giftPolicy!=null?"确认赠礼许可":"确认登记规则",()->{p.close();commit(pv);});
            p.secondary("继续编辑",()->{p.close();f.reopen();});
        }else p.button("返回完善",()->{p.close();f.reopen();});
        p.secondary("关闭",p::close);p.open();
    }
    private void describeCandidate(Panel p,Preview pv,String authorNote){
            p.heading(pv.title);p.note(kindLabel(pv.kind));
            Source source=inspect.sources.get(pv.sourceId);
            if(source!=null){p.heading("原始出处");p.note(source.description);}
            else if(authorNote!=null&&!authorNote.isEmpty())p.note("作者明确补充："+authorNote);
            if(pv.disciplePolicy!=null){
                DiscipleProtocol.Policy d=pv.disciplePolicy;DiscipleProtocol.Options o=inspect.discipleship;
                DiscipleProtocol.Qualification q=o.qualifications.get(d.qualificationId());
                p.heading("真实收徒许可");p.note("实际组织："+o.groupLabel(d.group));
                p.note("待回应最多 "+d.maxPending+" 份；最大真实绑定 "+d.maxDisciples+" 人。");
                p.note("最低明确资格："+q.label+" ≥ "+d.minimum+"；当前 "+q.current.toPlainString()+"。");
                if(!q.meets(d.minimum))p.warn("当前实际资格尚未达标，登记后仍不能发邀约。");
                p.note((o.requiresGift?"本次明确赠礼许可":"原有赠礼许可保持")+"：待回应 "+pv.giftPolicy.maxPending+" 份，单次 "+pv.giftPolicy.maxQuantity+" 件。");
                p.note("旧原文亲传称谓与历史统计原样保留，不迁为新绑定。只登记许可，不扣资产、不自动邀请/接受、招募或领赏。");
            }else if(pv.giftPolicy!=null){
                p.heading("赠礼许可上限");
                p.note("同时待回应："+pv.giftPolicy.maxPending+" 份；单次赠礼："+pv.giftPolicy.maxQuantity+" 份。");
                if(inspect.pendingGiftCount!=null)p.note("目前有 "+inspect.pendingGiftCount+" 份实际待回应邀约。");
                p.note("此次只登记许可，库存、对方决定、赠礼和返还均不自动发生。");
            }else showRule(p,pv);
            JSONArray funds=pv.candidate.optJSONArray("funding_transfers");
            if(funds!=null&&funds.length()>0){
                p.heading("此次登记将转入有限储备");
                for(int i=0;i<funds.length();i++){
                    JSONObject item=funds.optJSONObject(i);if(item==null)continue;
                    p.note(inspect.assetLabel(item.optString("asset"))+"："+item.optLong("quantity")+"（持有 "+item.optLong("owner_before")+" → "+item.optLong("owner_after")+"；储备 "+item.optLong("reserve_before")+" → "+item.optLong("reserve_after")+"）");
                }
            }else p.note("本次登记没有额外储备转入；规则触发时仍单独结算。");
            p.note("登记本身不意味着奖励已发放、人物已到达、修为已增长或任何人已经同意。");
            if(!pv.canCommit)p.warn(pv.blocker==null?"当前版本只支持规则校验预览，不能正式登记。":pv.blocker);
    }
    /** The proposal token already binds the exact original draft on the
     * backend. Never submit the translated display-only form. */
    static void openProposal(MainActivity a,AdvisorRuleProtocol.Proposal proposal,java.util.function.Supplier<String> currentRaw,Runnable back){
        if(a.busy||a.isFinishing()||a.isDestroyed()||a.view==null||proposal==null||!"advisor".equals(a.page))return;
        RuleConfigSheet sheet=new RuleConfigSheet(a);
        try{
            Preview pv=proposal.handoff(sheet.world,sheet.revision,currentRaw.get());
            sheet.inspect=proposal.inspect;
            sheet.proposalSheet(proposal,pv,currentRaw,back);
        }catch(RuntimeException invalid){a.toast("原话或当前世界已变化，未提交规则。");back.run();}
    }
    private void proposalSheet(AdvisorRuleProtocol.Proposal proposal,Preview pv,java.util.function.Supplier<String> currentRaw,Runnable back){
        Panel p=new Panel("确认登记作者规则","核对实际出处、有限成本及规则参数");
        p.note("此次只登记你明确提出的规则。不会立即兑换、抽取、接受赠礼、发放奖励或创建人物。");
        p.heading("完整作者原话");
        TextView original=a.text(proposal.raw,14,a.TEXT);original.setTextIsSelectable(true);a.margin(p.body,original,4,8);
        p.note(proposal.methodLabel());
        describeCandidate(p,pv,null);
        for(String n:pv.notes)p.note(n);
        p.button("确认登记规则",()->{
            if(!current()||!proposal.current(world,revision,currentRaw.get())||!pv.ready||!pv.canCommit){
                p.close();a.toast("原话、世界或实际候选已变化，请重新核对。");back.run();return;
            }
            p.close();commit(pv);
        });
        p.secondary("返回原话（保留全部输入）",()->{p.close();back.run();});
        p.secondary("关闭",p::close);p.open();
    }
    private void showRule(Panel p,Preview pv){
        JSONObject trigger=pv.rule.optJSONObject("trigger");
        JSONArray effects=pv.rule.optJSONArray("effects");showEffects(p,effects,"登记成本与奖励");
        if("draw".equals(pv.kind)){
            JSONArray prizes=trigger.optJSONArray("prizes");if(prizes!=null){
                p.heading("当前登记奖池");
                for(int i=0;i<prizes.length();i++){JSONObject item=prizes.optJSONObject(i);if(item==null)continue;
                    p.note(item.optString("title")+" · 权重 "+item.optLong("weight"));showEffects(p,item.optJSONArray("effects"),null);
                }
            }
        }else if("summon".equals(pv.kind)){
            JSONObject profile=trigger.optJSONObject("profile");
            if(profile!=null){
                p.note("预定人物："+profile.optString("name")+" · "+profile.optString("occupation"));
                for(String field:new String[]{"aspirations","values","fears"}){
                    JSONArray words=profile.optJSONArray(field);
                    String label="aspirations".equals(field)?"作者明确独立目标":"values".equals(field)?"作者明确价值观":"作者明确担忧";
                    if(words!=null&&words.length()>0){List<String> lines=new ArrayList<>();for(int i=0;i<words.length();i++)lines.add(words.optString(i));p.note(label+"："+android.text.TextUtils.join("；",lines));}
                    else if(words!=null)p.note(label+"：明确无额外设定");
                }
                p.note("作者选择数值：好奇心 "+profile.optDouble("curiosity")+" · 谨慎 "+profile.optDouble("prudence"));
                LinearLayout details=a.col();details.setVisibility(View.GONE);p.body.addView(details);
                for(String field:new String[]{"personality","preferences"}){
                    JSONObject v=profile.optJSONObject(field);if(v==null||v.length()==0)continue;
                    Map<String,String> labels=new LinkedHashMap<>();
                    labels.put("trust","信任倾向");labels.put("assertiveness","主见");labels.put("cooperation","合作倾向");labels.put("resilience","韧性");
                    labels.put("security","安全");labels.put("care","关怀");labels.put("curiosity","探索");labels.put("wealth","物质");labels.put("purpose","目标");
                    Iterator<String> keys=v.keys();while(keys.hasNext()){String k=keys.next();if(labels.containsKey(k))a.margin(details,a.text(labels.get(k)+"："+textValue(v.opt(k)),13,a.MUTED),2,2);}
                }
                if(details.getChildCount()>0)a.margin(p.body,a.btn("查看其余作者填写的性格与偏好",()->details.setVisibility(details.isShown()?View.GONE:View.VISIBLE)),2,2);
            }
            p.note("预定到达地点："+valueOrUnknown(inspect.currentPlaceLabel)+"；尚未到达，身份与未来选择独立。");
            JSONObject initial=trigger.optJSONObject("initial_inventory");
            if(initial!=null&&initial.length()>0){p.heading("从实际地点储备取得的初始物资");
                Iterator<String> keys=initial.keys();while(keys.hasNext()){String key=keys.next();p.note(optionLabel(inspect.arrival,key)+" × "+initial.optLong(key));}
            }else p.note("明确不携带新增物资。");
        }else if("training".equals(pv.kind)){
            p.note(optionLabel(inspect.entities,trigger.optString("actor"))+" · "+entityAttrLabel(trigger.optString("actor"),trigger.optString("attribute"))+" · 每次 "+trigger.optLong("minutes")+" 分钟 · 增长 "+trigger.optLong("gain")+" "+trigger.optString("unit")+" · 上限 "+trigger.optLong("cap"));
        }else if("cultivation_feedback".equals(pv.kind)){
            p.note(optionLabel(inspect.entities,trigger.optString("actor"))+" · "+optionLabel(inspect.registered,trigger.optString("training_rule"))+" · "+optionLabel(inspect.groups,trigger.optString("group")));
            p.note("返还至 "+attrLabel(inspect.ownerAttrs,trigger.optString("owner_attribute"))+" · 按已结算同单位修习记录 × "+trigger.optLong("multiplier")+" · 上限 "+trigger.optLong("cap")+" "+trigger.optString("unit"));
        }else if("disciple_accepted".equals(pv.kind)){
            String target=trigger.optString("target"),name=optionLabel(inspect.entities,target);
            try{name=new DiscipleProtocol.View(a.view,world).person(target);}catch(RuntimeException ignored){}
            p.note("独立人物："+name+"；实际组织："+inspect.discipleship.groupLabel(trigger.optString("group"))+"。");
            p.note("只在本人实际接受且真实绑定仍有效后另行结算一次；待回应、拒绝或历史称谓不产生奖励。");
        }else if("direct_gift".equals(pv.kind)){
            p.note("实际持有物品："+optionLabel(inspect.giftItemOptions(),trigger.optString("item"))+"；目标："+optionLabel(inspect.entities,trigger.optString("target"))+"。仅受赠者真实接受后核对凭证。");
        }
        JSONArray conditions=pv.rule.optJSONArray("conditions");
        if(conditions!=null&&conditions.length()>0){
            p.heading("明确条件");
            for(int i=0;i<conditions.length();i++){
                JSONObject c=conditions.optJSONObject(i);if(c==null)continue;
                String key=c.optString("key"),target=c.optString("target");
                String name="attributes".equals(target)?attrLabel(inspect.ownerAttrs,key):inspect.assetLabel(target+":"+key);
                p.note(name+("eq".equals(c.optString("op"))?" 等于 ":" 至少 ")+textValue(c.opt("value")));
            }
        }
    }
    private String entityAttrLabel(String entity,String key){for(Option o:inspect.entities)if(o.id.equals(entity))return attrLabel(o.raw.optJSONObject("attributes"),key);return "公开属性";}
    private static String attrLabel(JSONObject attributes,String key){JSONObject row=attributes==null?null:attributes.optJSONObject(key);return row==null?"已确认属性":row.optString("label","已确认属性");}
    private static String valueOrUnknown(String s){return s==null?"档案未提供":s;}
    private static String optionLabel(List<Option> options,String key){for(Option o:options)if(o.id.equals(key))return o.label;return "已确认对象";}
    private void showEffects(Panel p,JSONArray effects,String title){
        if(effects==null)return;boolean heading=false;
        for(int i=0;i<effects.length();i++){
            JSONObject item=effects.optJSONObject(i);if(item==null)continue;
            String target=item.optString("target");if(!"balances".equals(target)&&!"inventory".equals(target))continue;
            if(!heading&&title!=null){p.heading(title);heading=true;}
            long n=item.optLong("amount");p.note((n<0?"消耗 ":"发放 ")+inspect.assetLabel(target+":"+item.optString("key"))+" × "+Math.abs(n));
        }
    }
    private void commit(Preview pv){
        if(busy||!current()||!pv.ready||!pv.canCommit||!token(pv.token)||!hash(pv.digest))return;
        final String request=UUID.randomUUID().toString().replace("-","");
        final JSONObject prior=copy(a.view);
        Panel p=new Panel("正在登记","按已核验候选写入真实记录");
        p.note("不自动执行这条规则，不提前发放奖励，不自动创建人物。");
        p.dialog.setCancelable(false);p.dialog.setCanceledOnTouchOutside(false);p.button("正在核对回执…",null);p.open();
        busy=true;
        a.runJob("正在登记规则与有限来源…",()->PythonBridge.invoke(a.getApplicationContext(),
                obj("op","rule_config_confirm","id",world,"revision",revision,"token",pv.token,"candidate_sha256",pv.digest,"confirmed",true,"request",request)),r->{
            busy=false;if(!p.visible())return;
            try{
                confirmed(r,inspect,pv,request);
                if(pv.disciplePolicy!=null)DiscipleProtocol.migration(prior,r,pv);
                else if(DiscipleProtocol.enabled(pv.fromSchema))
                    DiscipleProtocol.unchangedDisciple(prior.optJSONObject("domain"),r.optJSONObject("domain"));
                p.close();a.toast(pv.disciplePolicy!=null?"真实收徒许可已登记，尚未邀请或建立亲传关系。":
                    pv.giftPolicy==null?"规则已登记，尚未触发。":"赠礼许可已登记，尚未发出任何新的邀约。");
                a.open(world);
            }catch(RuntimeException invalid){p.dialog.setCancelable(true);showFailure(p,invalid.getMessage(),true);}
        },reason->{busy=false;if(p.visible()){p.dialog.setCancelable(true);showFailure(p,reason,true);}});
    }

    private final class Panel {
        final Dialog dialog;final LinearLayout body,footer,root;final TextView feedback;Button action;
        Panel(String title,String sub){
            dialog=new Dialog(a);dialog.requestWindowFeature(Window.FEATURE_NO_TITLE);
            root=a.col();a.pad(root,17,12);
            GradientDrawable bg=new GradientDrawable();bg.setColor(a.BAR);float r=a.dp(22);bg.setCornerRadii(new float[]{r,r,r,r,0,0,0,0});root.setBackground(bg);
            root.addView(a.label(title,20,a.TEXT));a.margin(root,a.text(sub,12,a.MUTED),4,9);
            ScrollView scroll=new ScrollView(a);scroll.setFillViewport(false);body=a.col();scroll.addView(body,-1,-2);
            root.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));
            footer=a.col();feedback=a.text("",13,a.WARNING);feedback.setVisibility(View.GONE);footer.addView(feedback);
            root.addView(footer,-1,-2);dialog.setContentView(root,new android.view.ViewGroup.LayoutParams(-1,-1));
        }
        void open(){if(a.isFinishing()||a.isDestroyed())return;showing=this;dialog.show();Window w=dialog.getWindow();if(w==null)return;
            w.setGravity(Gravity.BOTTOM|Gravity.CENTER_HORIZONTAL);w.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
            w.addFlags(WindowManager.LayoutParams.FLAG_DIM_BEHIND);w.setDimAmount(a.palette.lightTheme?.28f:.46f);
            w.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);
            w.setLayout(Math.min(a.getResources().getDisplayMetrics().widthPixels,a.dp(610)),Math.min(a.dp(760),(int)(a.getResources().getDisplayMetrics().heightPixels*.84f)));
        }
        boolean visible(){return dialog.isShowing()&&!a.isDestroyed()&&!a.isFinishing();}
        void close(){dialog.dismiss();}
        void heading(String s){a.margin(body,a.label(s,15,a.TEXT),10,4);}
        void note(String s){a.margin(body,a.text(s,13,a.MUTED),3,5);}
        void warn(String s){a.margin(body,a.text(s,14,a.WARNING),4,6);}
        void feedback(String s){feedback.setText(s);feedback.setVisibility(s.isEmpty()?View.GONE:View.VISIBLE);}
        void setActionEnabled(boolean on){if(action!=null)action.setEnabled(on);}
        void button(String label,Runnable on){action=a.primary(label,on==null?()->{}:on);action.setEnabled(on!=null);a.margin(footer,action,5,0);}
        void secondary(String label,Runnable click){a.margin(footer,a.btn(label,click),3,0);}
        void row(String title,String hint,Runnable tap){LinearLayout row=a.col();a.pad(row,12,8);row.setBackground(a.ripple(a.CARD,10));
            row.addView(a.label(title,15,a.TEXT));if(hint!=null&&!hint.isEmpty())a.margin(row,a.text(hint,13,a.MUTED),3,0);
            if(tap!=null)a.click(row,tap);a.margin(body,row,3,5);}
    }

    private final class TextField {
        final EditText input;final String label;final int cap;
        TextField(LinearLayout parent,String label,String hint,int cap,boolean numeric,boolean multiline){
            this.label=label;this.cap=cap;
            a.margin(parent,a.text(label,13,a.MUTED),6,2);
            input=new EditText(a);input.setSaveEnabled(false);input.setTextColor(a.TEXT);input.setHintTextColor(a.MUTED);
            input.setTextSize(15);input.setHint(hint);input.setBackground(a.bg(a.CARD,10));a.pad(input,9,7);
            input.setInputType(numeric?InputType.TYPE_CLASS_NUMBER|InputType.TYPE_NUMBER_FLAG_DECIMAL:
                    InputType.TYPE_CLASS_TEXT|(multiline?InputType.TYPE_TEXT_FLAG_MULTI_LINE:0));
            input.setSingleLine(!multiline);input.setMinLines(multiline?2:1);input.setMaxLines(multiline?4:1);a.styleControl(input);
            a.margin(parent,input,0,4);
        }
        String value(){
            String v=input.getText().toString().trim();
            if(v.isEmpty())return null;
            return required(v,cap,label);
        }
        Long number(long max){return positive(value(),max,label);}
        Double fraction(){return scalar01(value(),label);}
        void set(String text){input.setText(text==null?"":text);}
    }
    private final class SelectField {
        final Button button;final String label;final Supplier<List<Option>> source;
        Option selected;Runnable changed;
        SelectField(LinearLayout parent,String label,Supplier<List<Option>> supply){
            this.label=label;source=supply;
            a.margin(parent,a.text(label,13,a.MUTED),6,2);
            button=a.btn("请选择",()->pick(label,source.get(),choice->{selected=choice;refresh();if(changed!=null)changed.run();}));
            button.setContentDescription(label+"选择");a.margin(parent,button,0,3);
        }
        Option choice(){
            if(selected==null)return null;
            for(Option row:source.get())if(row.id.equals(selected.id))return row;
            selected=null;refresh();return null;
        }
        String value(){Option x=choice();return x==null?null:x.id;}
        void refresh(){button.setText(selected==null?"请选择":selected.label);}
        void set(String id){for(Option o:source.get())if(o.id.equals(id)){selected=o;refresh();return;}selected=null;refresh();}
        void clear(){selected=null;refresh();}
    }
    private void pick(String label,List<Option> options,Consumer<Option> choose){
        if(options==null||options.isEmpty()){a.toast("暂无满足实际资料的可选项，请先补充已确认事实。");return;}
        Panel panel=new Panel(label,"只选择当前已确认记录");
        TextField search=new TextField(panel.body,"查找","输入可见名称（可不填）",160,false,false);
        LinearLayout results=a.col();panel.body.addView(results);
        Runnable update=()->{
            results.removeAllViews();String query=search.input.getText().toString().trim().toLowerCase(Locale.ROOT);int n=0,all=0;
            for(Option item:options)if(item.label.toLowerCase(Locale.ROOT).contains(query)){
                all++;if(n++>=60)continue;
                TextView row=a.text(item.label,15,a.TEXT);a.pad(row,10,9);row.setMinHeight(a.dp(44));row.setBackground(a.ripple(a.CARD,10));
                a.click(row,()->{panel.close();choose.accept(item);});a.margin(results,row,2,3);
            }
            if(all==0)a.margin(results,a.text("未找到匹配事实。",13,a.MUTED),4,2);
            if(all>60)a.margin(results,a.text("还有 "+(all-60)+" 项，请进一步输入名称筛选。",13,a.MUTED),4,2);
        };
        search.input.addTextChangedListener(new android.text.TextWatcher(){
            public void beforeTextChanged(CharSequence s,int start,int count,int after){}
            public void onTextChanged(CharSequence s,int start,int before,int count){update.run();}
            public void afterTextChanged(android.text.Editable e){}
        });update.run();panel.secondary("取消",panel::close);panel.open();
    }
    private List<Option> literals(String... values){
        List<Option> options=new ArrayList<>();for(int i=0;i<values.length;i+=2)options.add(new Option(values[i],values[i+1],null,null));return options;
    }
    private CheckBox check(LinearLayout parent,String text){
        CheckBox c=new CheckBox(a);c.setText(text);c.setTextSize(14);c.setTextColor(a.TEXT);c.setChecked(false);a.styleControl(c);
        a.margin(parent,c,3,4);return c;
    }
    private final class AmountRows {
        final LinearLayout list;final String heading;final int max;final boolean funding,arrival;
        final Supplier<List<Option>> choices;final List<AmountRow> rows=new ArrayList<>();
        AmountRows(LinearLayout parent,String title,int max,Supplier<List<Option>> source,boolean funding,boolean arrival){
            heading=title;this.max=max;choices=source;this.funding=funding;this.arrival=arrival;
            a.margin(parent,a.label(title,15,a.TEXT),11,3);
            list=a.col();parent.addView(list);
            a.margin(parent,a.btn("添加"+title+"项",()->add(null,null)),4,1);
        }
        void add(String asset,Long quantity){
            if(rows.size()>=max){a.toast("每组最多 "+max+" 项。");return;}
            AmountRow row=new AmountRow();rows.add(row);list.addView(row.box);
            if(asset!=null)row.asset.set(asset);
            if(quantity!=null)row.qty.set(String.valueOf(quantity));
        }
        boolean empty(){return rows.isEmpty();}
        JSONArray collect(){
            JSONArray result=new JSONArray();Set<String> used=new HashSet<>();
            for(AmountRow row:rows){
                Option o=row.asset.choice();Long qty=row.qty.number(arrival?1000:LIMIT);
                if(o==null&&qty==null)continue;
                if(o==null||qty==null)throw invalid(heading+"：每一项都需要确切物资和数量。");
                if(!used.add(o.id))throw invalid(heading+"：同一物资不可重复填写。");
                if(funding){Asset a=inspect.assets.get(o.id);if(a==null||a.fundable==null||qty>a.fundable)
                    throw invalid("转入数量超过已知可用余量；赠礼预留和未知资产不能转入。");}
                if(arrival){Long have=nullableAmount(o.current);if(have==null||qty>have)throw invalid("到达物资必须从当前已知有限储备领取。");}
                JSONObject item=obj("asset",o.id,"quantity",qty);if(funding)set(item,"source","owner");result.put(item);
            }return result;
        }
        private final class AmountRow {
            final LinearLayout box;final SelectField asset;final TextField qty;
            AmountRow(){
                box=a.col();a.pad(box,8,5);box.setBackground(a.bg(a.CARD,8));
                asset=new SelectField(box,"物资",choices);qty=new TextField(box,"数量","明确正整数",13,true,false);
                TextView remove=a.text("移除此项",12,a.ACCENT);a.click(remove,()->{rows.remove(this);list.removeView(box);});
                a.margin(box,remove,2,4);
            }
        }
    }
    private final class PrizeRows {
        final LinearLayout group;final List<Prize> prizes=new ArrayList<>();int counter;
        PrizeRows(LinearLayout parent){
            a.margin(parent,a.label("奖池条目",15,a.TEXT),11,3);
            a.margin(parent,a.text("奖项权重必须明确填写；库存不足后实际可抽奖项会变化。",13,a.MUTED),3,3);
            group=a.col();parent.addView(group);
            a.margin(parent,a.btn("添加奖项",()->{
                if(prizes.size()>=24){a.toast("本面板一次最多添加 24 项，请分开配置。");return;}
                Prize p=new Prize(++counter);prizes.add(p);group.addView(p.box);
            }),4,2);
        }
        JSONArray collect(){
            JSONArray arr=new JSONArray();
            for(Prize p:prizes){
                String title=p.title.value();Long weight=p.weight.number(1_000_000_000L);JSONArray rewards=p.rewards.collect();
                if(title==null&&weight==null&&rewards.length()==0)continue;
                if(title==null||weight==null||rewards.length()==0)throw invalid("奖项必须包含名称、明确整数权重和真实物资数量。");
                arr.put(obj("id","prize_"+p.number,"title",title,"weight",weight,"rewards",rewards));
            }return arr;
        }
        final class Prize {
            final int number;final LinearLayout box;final TextField title,weight;final AmountRows rewards;
            Prize(int n){number=n;box=a.col();a.pad(box,8,6);box.setBackground(a.bg(a.CARD,12));
                title=new TextField(box,"奖项名称","请输入名称",160,false,false);
                weight=new TextField(box,"整数权重","不按等级猜概率",10,true,false);
                rewards=new AmountRows(box,"此奖项奖励",12,()->inspect.assetOptions(false,false),false,false);
                TextView remove=a.text("移除奖项",13,a.ACCENT);a.click(remove,()->{prizes.remove(this);group.removeView(box);});a.margin(box,remove,3,6);
            }
        }
    }
    private final class Conditions {
        final List<Condition> rows=new ArrayList<>();final LinearLayout list;
        Conditions(LinearLayout parent){
            a.margin(parent,a.text("额外条件（可明确不添加）",14,a.MUTED),12,2);
            list=a.col();parent.addView(list);
            a.margin(parent,a.btn("添加明确条件",()->{
                if(rows.size()>=16){a.toast("最多 16 项明确条件");return;}
                Condition c=new Condition();rows.add(c);list.addView(c.box);
            }),3,0);
        }
        List<Option> options(){
            List<Option> values=new ArrayList<>();
            for(Asset asset:inspect.assets.values())if(asset.known)values.add(new Option(asset.id,asset.label+" · 当前 "+amount(asset.owned),asset.owned,null));
            for(Option x:inspect.attributes(inspect.ownerAttrs,null,false,false))values.add(new Option("attributes:"+x.id,x.label,x.current,x.raw));
            return values;
        }
        JSONArray collect(){
            JSONArray a0=new JSONArray();
            for(Condition c:rows){
                Option x=c.field.choice();String op=c.op.value(),raw=c.val.value();
                if(x==null&&op==null&&raw==null)continue;
                if(x==null||op==null||raw==null)throw invalid("请完整选择已知属性、比较方式与对应值。");
                Object value;
                if(x.current instanceof Integer||x.current instanceof Long){
                    try{value=Long.parseLong(raw);}catch(NumberFormatException e){throw invalid("比较值需要整数。");}
                }else if(x.current instanceof Number){
                    try{double n=Double.parseDouble(raw);if(!Double.isFinite(n))throw invalid("比较值需要有限数字。");value=n;}
                    catch(NumberFormatException e){throw invalid("比较值需要有限数字。");}
                }else if(x.current instanceof Boolean){
                    if("是".equals(raw))value=true;else if("否".equals(raw))value=false;else throw invalid("布尔值请填“是”或“否”。");
                    if(!"eq".equals(op))throw invalid("布尔条件只支持等于。");
                }else if(x.current instanceof String){
                    if(!"eq".equals(op))throw invalid("文字条件只支持等于。");value=raw;
                }else throw invalid("条件值尚未明确。");
                a0.put(obj("asset",x.id,"op",op,"value",value));
            }return a0;
        }
        final class Condition {
            final LinearLayout box;final SelectField field,op;final TextField val;
            Condition(){
                box=a.col();a.pad(box,8,5);field=new SelectField(box,"当前已确认字段",Conditions.this::options);
                op=new SelectField(box,"比较方式",()->literals("eq","等于","gte","至少"));
                val=new TextField(box,"明确比较值","文字/同类型数字/是或否",240,false,false);
                TextView remove=a.text("移除条件",12,a.ACCENT);a.click(remove,()->{rows.remove(this);list.removeView(box);});a.margin(box,remove,2,4);
            }
        }
    }
    private final class DraftForm {
        final Source source;final Option replacement;final String kind;
        final Panel panel;
        final TextField title,authorNote;
        final LinkedHashMap<String,Supplier<Object>> fields=new LinkedHashMap<>();
        AmountRows costs,rewards,funding,arrivalInventory;
        PrizeRows prizes;Conditions conditions;
        DraftForm(Source source,Option replacement,String kind){
            this.source=source;this.replacement=replacement;this.kind=kind;
            panel=new Panel("完善"+kindLabel(kind),source!=null?"根据原文明示字段核对":"明确作者规则与实际有限来源");
            if(source!=null)panel.note(source.description);
            if(replacement!=null)panel.warn("仅替换尚未使用的规则；已发生结算不能删除。");
            if("discipleship_policy".equals(kind)){
                title=null;
                authorNote=new TextField(panel.body,source==null?"作者明确许可（必填）":"作者补充说明（可选）","明确实际收徒许可及授权来源",240,false,false);
                DiscipleProtocol.Options o=inspect.discipleship;
                panel.note("只开启真实自主收徒许可。旧原文称谓、历史人数及真实礼物回执不会改写或成为新绑定。");
                for(String why:o.problems())panel.warn(why);
                choice("group","实际已成立的本人创立组织",()->o.groupOptions(false));
                num("max_pending","同时待回应收徒上限（1–32）",32);
                num("max_disciples","最大实际亲传人数（1–64）",64);
                SelectField qualification=new SelectField(panel.body,"已知本人数字资格或实际课程",o::qualificationOptions);
                TextField minimum=new TextField(panel.body,"明确最低资格（正整数）","不要把文字境界换成数字",13,true,false);
                fields.put("qualification",()->{
                    Option chosen=qualification.choice();if(chosen==null)return null;
                    DiscipleProtocol.Qualification q=o.qualifications.get(chosen.id);if(q==null)return null;
                    Long n=minimum.number("knowledge".equals(q.kind)?1000:LIMIT);
                    return n==null?null:obj("kind",q.kind,"key",q.key,"minimum",n);
                });
                if(o.requiresGift){
                    panel.note("旧领域版本须由你另行明确赠礼两项上限；不采用默认值。");
                    TextField pending=new TextField(panel.body,"同时待回应赠礼上限（1–32）","请输入明确整数",2,true,false);
                    TextField qty=new TextField(panel.body,"单次赠礼数量上限（1–1000）","请输入明确整数",4,true,false);
                    fields.put("gift_policy",()->{
                        Long a=pending.number(32),b=qty.number(1000);return a==null||b==null?null:obj("max_pending",a,"max_quantity",b);
                    });
                }else panel.note("已有真实赠礼设置和锁定库存全部保持，不在收徒许可中改动。");
                panel.note("实际最低资格可高于当前数值，但未达标时不能向独立人物发邀请。所有人物保留自主决定。");
                panel.button("校验收徒许可预览",()->preview(this));panel.secondary("取消配置",()->{panel.close();sources();});return;
            }
            if("gift_policy".equals(kind)){
                title=null;
                authorNote=new TextField(panel.body,source==null?"作者明确许可（必填）":"作者补充说明（可选）","明确本次允许的赠礼范围",240,false,false);
                panel.note(inspect.policy==null?"尚未开启独立赠礼许可；需你明确上限，后续每份礼物另行确认。":
                    "当前上限：同时待回应 "+inspect.policy.maxPending+" 份；单次 "+inspect.policy.maxQuantity+" 份。");
                if(inspect.pendingGiftCount!=null)panel.note("当前实际待回应 "+inspect.pendingGiftCount+" 份；不能低于当前已锁定邀约。");
                TextField pending=new TextField(panel.body,"同时待回应上限（1–32）","请输入明确整数",2,true,false);
                TextField quantity=new TextField(panel.body,"单次赠礼数量上限（1–1000）","请输入明确整数",4,true,false);
                if(inspect.policy!=null){pending.set(String.valueOf(inspect.policy.maxPending));quantity.set(String.valueOf(inspect.policy.maxQuantity));}
                fields.put("max_pending",()->pending.number(32));fields.put("max_quantity",()->quantity.number(1000));
                panel.note("只开启或调整授权，不扣钱、不锁定物品，不保证对方会接受。每份邀约仍是独立明确操作。");
                panel.button("校验赠礼许可预览",()->preview(this));
                panel.secondary("取消配置",()->{panel.close();sources();});return;
            }
            title=new TextField(panel.body,"规则名称","你希望如何称呼这条规则",160,false,false);
            if(replacement!=null)title.set(replacement.label);
            authorNote=new TextField(panel.body,source==null?"作者明确设定（必填）":"作者补充说明（可选）","明确来源和所希望的规则，不执行自由文字",240,false,false);
            if(Arrays.asList("exchange","draw","summon").contains(kind)){
                costs=new AmountRows(panel.body,"每次费用",12,()->inspect.assetOptions(true,false),false,false);
                fields.put("costs",()->nonempty(costs.collect()));
            }
            if(Arrays.asList("exchange","direct_gift","disciple_accepted").contains(kind)){
                rewards=new AmountRows(panel.body,"登记奖励",12,()->inspect.assetOptions(false,false),false,false);
                fields.put("rewards",()->nonempty(rewards.collect()));
            }
            if(source!=null&&"exchange".equals(kind)&&!source.facts.isEmpty()){
                a.margin(panel.body,a.btn("采用原文明示的费用与奖励",()->{
                    if(!costs.empty()||!rewards.empty()){a.toast("已有填写项，请手工核对后修改，避免覆盖。");return;}
                    for(Hint f:source.facts){
                        Asset asset=inspect.assets.get(f.asset);
                        if(asset==null||!asset.known){panel.feedback("原文数值存在，但 "+inspect.assetLabel(f.asset)+" 的当前数量未确认；不能转入或扣发。");return;}
                    }
                    for(Hint f:source.facts){
                        if("costs".equals(f.field))costs.add(f.asset,f.quantity);
                        else rewards.add(f.asset,f.quantity);
                    }
                    panel.feedback("已填入原文明确字段，仍需实际储备与规则校验。");
                }),4,2);
            }
            if("draw".equals(kind)){
                prizes=new PrizeRows(panel.body);fields.put("prizes",()->nonempty(prizes.collect()));
            }else if("direct_gift".equals(kind))gift();
            else if("disciple_accepted".equals(kind)){
                choice("target","实际可知同门或已绑定人物",()->discipleRewardTargets());
                choice("group","已开启收徒许可的实际组织",()->inspect.discipleship.groupOptions(true));
                panel.note("规则仅登记：须该独立人物实际接受且仍有有效绑定，凭证产生后才能另行领取一次。");
            }
            else if("training".equals(kind))training();
            else if("cultivation_feedback".equals(kind))feedback();
            else if("summon".equals(kind))summon();
            panel.note("只有玩家本人已知、未预留的物资可转入有限储备。未填写转入项表示不做额外转入，不自动创造奖品。");
            funding=new AmountRows(panel.body,"本人储备转入",24,()->inspect.assetOptions(false,true),true,false);
            conditions=new Conditions(panel.body);
            panel.button("校验规则预览",()->preview(this));panel.secondary("取消配置",()->{panel.close();sources();});
        }
        void open(){panel.open();}
        void reopen(){panel.feedback("");panel.setActionEnabled(true);panel.open();}
        Object nonempty(JSONArray rows){return rows.length()==0?null:rows;}
        void choice(String key,String label,Supplier<List<Option>> options){SelectField select=new SelectField(panel.body,label,options);fields.put(key,select::value);}
        void num(String key,String label,long max){TextField t=new TextField(panel.body,label,"请输入明确正整数",13,true,false);fields.put(key,()->t.number(max));}
        void word(String key,String label,int limit){TextField t=new TextField(panel.body,label,"已确认的确切名称或单位",limit,false,false);fields.put(key,t::value);}
        List<Option> attrs(SelectField actor,String type,boolean direct){
            Option current=actor.choice();
            return current==null?Collections.emptyList():direct?inspect.relationOptions(current):inspect.attributes(current.raw.optJSONObject("attributes"),type,true,false);
        }
        List<Option> discipleRewardTargets(){
            try{
                DiscipleProtocol.View v=new DiscipleProtocol.View(a.view,world);
                LinkedHashMap<String,String> names=new LinkedHashMap<>(v.targets);
                for(DiscipleProtocol.Binding b:v.bindings.values())if("active".equals(b.state)&&v.names.containsKey(b.target))names.put(b.target,v.names.get(b.target));
                Map<String,Integer> counts=new HashMap<>();for(String n:names.values())counts.put(n,counts.getOrDefault(n,0)+1);
                List<Option> result=new ArrayList<>();
                for(Map.Entry<String,String> e:names.entrySet())if(counts.get(e.getValue())==1)result.add(new Option(e.getKey(),e.getValue(),null,null));
                return result;
            }catch(RuntimeException invalid){return Collections.emptyList();}
        }
        void gift(){
            choice("item",inspect.policy==null?"玩家实际持有的世界物品":"真实领域物资或玩家实际持有的世界物品",inspect::giftItemOptions);
            if(inspect.policy==null)panel.note("领域物资赠礼需要先明确开启独立赠礼许可；没有已开启许可时不借同名物资编造凭证。");
            SelectField target=new SelectField(panel.body,"真实收礼人物",inspect::actorOptions);fields.put("target",target::value);
            SelectField relation=new SelectField(panel.body,DiscipleProtocol.enabled(inspect.domainSchema)?"未来只凭实际接受的有效师徒关系":"已公开确认的直属关系",()->attrs(target,"text",true));
            target.changed=relation::clear;fields.put("direct_attribute",relation::value);
            panel.note("只有真实受赠者自主接受的赠礼凭证才会触发。不给玩家代替其他人物同意的按钮。");
        }
        void training(){
            SelectField actor=new SelectField(panel.body,"已有独立人物",inspect::actorOptions);fields.put("actor",actor::value);
            SelectField attribute=new SelectField(panel.body,"已公开数值修习属性",()->attrs(actor,"integer",false));
            SelectField unitAttribute=new SelectField(panel.body,"实际公开单位字段",()->attrs(actor,"text",false));
            actor.changed=()->{attribute.clear();unitAttribute.clear();};
            fields.put("attribute",attribute::value);fields.put("unit_attribute",unitAttribute::value);
            word("unit","明确相同单位",80);num("minutes","修习时间（分钟，15–1440）",1440);num("gain","完成一次真实修习的增长",LIMIT);num("cap","该数值绝对上限",LIMIT);
            panel.note("不能把文字境界换算成臆造数值。独立人物必须自行开始并经过真实时间，才可能结算。");
        }
        void feedback(){
            SelectField actor=new SelectField(panel.body,"实际独立人物",inspect::actorOptions);fields.put("actor",actor::value);
            SelectField training=new SelectField(panel.body,"已登记修习规则",()->{
                ArrayList<Option> list=new ArrayList<>();for(Option o:inspect.registered)if("training".equals(o.raw.optString("kind")))list.add(o);return list;
            });fields.put("training_rule",training::value);
            choice("owner_attribute","玩家已知数值属性",()->inspect.attributes(inspect.ownerAttrs,"integer",false,false));
            choice("owner_unit_attribute","玩家属性已确认单位字段",()->inspect.attributes(inspect.ownerAttrs,"text",false,false));
            word("unit","相同确认单位",80);
            SelectField relation=new SelectField(panel.body,"公开确认的直属关系",()->attrs(actor,"text",true));
            actor.changed=relation::clear;fields.put("direct_attribute",relation::value);
            choice("group","实际共同组织",()->DiscipleProtocol.enabled(inspect.domainSchema)?inspect.discipleship.groupOptions(true):inspect.groups);
            num("multiplier","明确整数返还倍率（1–100）",100);num("cap","返还上限",LIMIT);
            panel.note("需要真实同单位修习、共同组织身份以及已结算凭证；不会从人数或称谓推断。");
        }
        void summon(){
            panel.heading("独立人物资料（作者手工明确）");
            TextField name=new TextField(panel.body,"姓名","独立人物的确切姓名",60,false,false);
            TextField role=new TextField(panel.body,"身份或职业","不等于自动加入玩家组织",80,false,false);
            TextField goal=new TextField(panel.body,"独立人生目标（每行一项）","至少一个明确独立目标",2400,false,true);
            TextField values=new TextField(panel.body,"价值观（每行一项）","明确填写或选择无额外设定",2400,false,true);
            CheckBox noValues=check(panel.body,"明确无额外价值观设定");
            TextField fears=new TextField(panel.body,"担忧（每行一项）","明确填写或选择无额外设定",2400,false,true);
            CheckBox noFears=check(panel.body,"明确无额外担忧设定");
            TextField curiosity=new TextField(panel.body,"好奇心（0–1）","作者确认数值",12,true,false);
            TextField prudence=new TextField(panel.body,"谨慎程度（0–1）","作者确认数值",12,true,false);
            Traits personality=new Traits(panel.body,"性格补充",new String[]{"trust","信任倾向","assertiveness","主见","cooperation","合作倾向","resilience","韧性"});
            Traits preferences=new Traits(panel.body,"生活偏好补充",new String[]{"security","安全","care","关怀","curiosity","探索","wealth","物质","purpose","目标"});
            fields.put("profile",()->{
                JSONObject p=new JSONObject();
                put(p,"name",name.value());put(p,"occupation",role.value());
                put(p,"aspirations",lines(goal.value(),false));put(p,"values",explicitList(values,noValues));put(p,"fears",explicitList(fears,noFears));
                put(p,"curiosity",curiosity.fraction());put(p,"prudence",prudence.fraction());
                put(p,"personality",personality.collect());put(p,"preferences",preferences.collect());
                return p;
            });
            CheckBox actualPlace=check(panel.body,"绑定当前已到达地点："+valueOrUnknown(inspect.currentPlaceLabel));
            actualPlace.setEnabled(inspect.currentPlace!=null);
            fields.put("place",()->actualPlace.isChecked()?inspect.currentPlace:null);
            arrivalInventory=new AmountRows(panel.body,"实际地点储备物资",24,()->{
                ArrayList<Option> result=new ArrayList<>();for(Option o:inspect.arrival){
                    Long available=nullableAmount(o.current);if(available!=null&&available>0)result.add(new Option(o.id,o.label+" · 可用 "+available,available,o.raw));
                }return result;
            },false,true);
            CheckBox noInventory=check(panel.body,"明确没有初始随身新增物资");
            fields.put("initial_inventory",()->{
                JSONArray rows=arrivalInventory.collect();if(rows.length()==0)return noInventory.isChecked()?new JSONObject():null;
                if(noInventory.isChecked())throw invalid("不能同时声明无初始物资和实际领用物资。");
                JSONObject inv=new JSONObject();for(int i=0;i<rows.length();i++){JSONObject row=rows.optJSONObject(i);set(inv,row.optString("asset"),row.optLong("quantity"));}
                return inv;
            });
            panel.note("这里只完善一次性到达规则。登记、确认、未来实际到达是不同事件；不会自动招募、服从、配发凭空物资或接受玩家指令。");
        }
        private void put(JSONObject target,String key,Object v){set(target,key,v);}
        JSONArray lines(String value,boolean explicitEmpty){
            if(value==null)return explicitEmpty?new JSONArray():null;JSONArray out=new JSONArray();
            for(String x:value.split("\\R")){
                String line=x.trim();if(line.isEmpty())continue;
                if(line.codePointCount(0,line.length())>200||out.length()>=12)throw invalid("每份人物资料最多 12 项，每项 200 字。");
                out.put(line);
            }
            return out.length()==0&&!explicitEmpty?null:out;
        }
        JSONArray explicitList(TextField field,CheckBox empty){
            String v=field.value();if(v!=null&&empty.isChecked())throw invalid("不能同时填写内容和声明无额外设定。");
            return lines(v,empty.isChecked());
        }
        JSONObject collect(){
            boolean disciples="discipleship_policy".equals(kind),policy=disciples||"gift_policy".equals(kind);
            JSONObject draft=obj("operation",disciples?"enable_discipleship":policy?(inspect.policy==null?"enable_gifts":"amend_gift_policy"):(replacement==null?"add":"replace_unexecuted"),"kind",kind);
            if(replacement!=null&&!policy)set(draft,"id",replacement.id);
            if(source!=null)set(draft,"source_id",source.id);
            String name=title==null?null:title.value(),note=authorNote.value();
            put(draft,"title",name);put(draft,"author_note",note);
            JSONObject result=new JSONObject();
            for(Map.Entry<String,Supplier<Object>> row:fields.entrySet())put(result,row.getKey(),row.getValue().get());
            if(!policy){
                JSONArray extra=conditions.collect();if(extra.length()>0)set(result,"conditions",extra);
                set(draft,"funding",funding.collect());
            }
            set(draft,"fields",result);return draft;
        }
        private final class Traits {
            final Map<String,TextField> fields=new LinkedHashMap<>();final CheckBox empty;
            Traits(LinearLayout parent,String title,String[] choices){
                a.margin(parent,a.label(title,15,a.TEXT),10,4);
                empty=check(parent,"明确无额外"+title+"设定");
                LinearLayout detail=a.col();detail.setVisibility(View.GONE);parent.addView(detail);
                for(int i=0;i<choices.length;i+=2)fields.put(choices[i],new TextField(detail,choices[i+1]+"（0–1）","手工明确数值",12,true,false));
                a.margin(parent,a.btn("填写 "+title,()->detail.setVisibility(detail.getVisibility()==View.VISIBLE?View.GONE:View.VISIBLE)),2,4);
            }
            JSONObject collect(){JSONObject p=new JSONObject();for(Map.Entry<String,TextField> f:fields.entrySet())put(p,f.getKey(),f.getValue().fraction());
                if(empty.isChecked()&&p.length()>0)throw invalid("不能同时填写系数和声明无额外设定。");
                return p.length()==0&&!empty.isChecked()?null:p;
            }
        }
    }
}
