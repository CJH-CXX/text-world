package com.lumen.textworld;

import android.app.AlertDialog;
import android.view.Gravity;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.UUID;
import java.util.Collections;

import static com.lumen.textworld.MainActivity.obj;

/** Reads the player-scoped panel DTO only. Availability and settlement belong to M9. */
final class WorldPanels {
    private final MainActivity a;

    WorldPanels(MainActivity activity) { a = activity; }

    String location() { return lookup("world", "status", "地点"); }

    private String lookup(String scope, String id, String label) {
        JSONObject panel = a.view == null ? null : a.view.optJSONObject("panel");
        JSONArray groups = panel == null ? null : panel.optJSONArray("panels");
        if (groups == null) return "";
        for (int i = 0; i < groups.length(); i++) {
            JSONObject group = groups.optJSONObject(i);
            if (group == null || !scope.equals(group.optString("scope")) || !id.equals(group.optString("id")))
                continue;
            JSONArray rows = group.optJSONArray("rows");
            if (rows == null) continue;
            for (int k = 0; k < rows.length(); k++) {
                JSONObject row = rows.optJSONObject(k);
                if (row != null && label.equals(row.optString("label"))) return row.optString("value");
            }
        }
        return "";
    }

    private String archiveWorld="";
    private ArchiveSections.Category archivePage;
    private String systemWorld="";
    private int systemOffset;
    void resetArchive(){ archiveWorld=""; archivePage=null; systemWorld=""; systemOffset=0; }

    void rememberSystemPosition(){
        if("system".equals(a.page)&&a.scroll!=null&&systemWorld.equals(a.current))
            systemOffset=Math.max(0,a.scroll.getScrollY());
    }
    private void jumpSystem(ViewAnchor anchor){
        if(anchor.view==null||!anchor.world.equals(a.current)||!"system".equals(a.page))return;
        android.widget.ScrollView scroll=a.scroll;
        if(!anchor.view.isAttachedToWindow()||scroll==null)return;
        int[] top=new int[2],base=new int[2];
        anchor.view.getLocationInWindow(top);scroll.getLocationInWindow(base);
        scroll.scrollTo(0,Math.max(0,scroll.getScrollY()+top[1]-base[1]-a.dp(8)));
    }
    private static final class ViewAnchor {
        final String world;android.view.View view;
        ViewAnchor(String world){this.world=world;}
    }
    private TextView shortcut(String label,ViewAnchor anchor){
        TextView t=a.label(label,14,a.ACCENT);t.setGravity(Gravity.CENTER);
        t.setMinHeight(a.dp(44));t.setBackground(a.ripple(android.graphics.Color.TRANSPARENT,8));
        a.click(t,()->jumpSystem(anchor));return t;
    }

    void render(boolean system) throws Exception {
        if (a.view == null || (system && !a.systemEnabled())) return;
        JSONObject panel = a.view.getJSONObject("panel");
        JSONArray groups = panel.getJSONArray("panels");
        ArchiveSections.Category category=null;
        java.util.List<WorldDetailCard> cards=java.util.Collections.emptyList();
        boolean organizationMigration=false;
        boolean badCards=false;
        ViewAnchor taskAnchor=new ViewAnchor(a.current),shopAnchor=new ViewAnchor(a.current);
        if(system){
            if(!systemWorld.equals(a.current)){systemWorld=a.current;systemOffset=0;}
            boolean tasks=false,shop=false;
            for(int i=0;i<groups.length();i++){
                JSONObject group=groups.optJSONObject(i);
                if(group==null||!"system".equals(group.optString("scope")))continue;
                if("system.tasks".equals(group.optString("id")))tasks=true;
                if("system.shop".equals(group.optString("id")))shop=true;
            }
            if(tasks&&shop){
                LinearLayout shortcuts=a.row();
                a.flex(shortcuts,shortcut("任务",taskAnchor));
                a.flex(shortcuts,shortcut("商城",shopAnchor));
                a.margin(a.body,shortcuts,1,3);a.line(a.body);
            }
        }
        if (!system) {
            try {
                cards=CardGallery.parsed(a.view.optJSONObject("display_cards"),a.view.optLong("revision"));
            } catch(RuntimeException invalid){badCards=true;}
            organizationMigration=OrganizationMigrationFlow.supported(a.view);
            java.util.List<ArchiveSections.Category> available=ArchiveSections.available(a.view,groups,cards,organizationMigration);
            if(!archiveWorld.equals(a.current)){resetArchive();archiveWorld=a.current;}
            if(archivePage==null||!available.contains(archivePage))
                archivePage=available.contains(ArchiveSections.Category.PEOPLE)?ArchiveSections.Category.PEOPLE:available.get(0);
            category=archivePage;
            String[] titles=new String[available.size()];
            for(int i=0;i<titles.length;i++)titles[i]=available.get(i).title;
            final String selectedWorld=a.current;
            SectionTabs.show(a,titles,available.indexOf(category),i->{
                if(a.busy||!"panel".equals(a.page)||!selectedWorld.equals(a.current))return;
                archivePage=available.get(i);a.screen("panel");
            });
        }
        int count = 0;
        for (int i = 0; i < groups.length(); i++) {
            JSONObject group = groups.getJSONObject(i);
            if (!(system ? "system" : "world").equals(group.optString("scope"))) continue;
            String id = group.optString("id");
            if("needs".equals(id))continue;
            if(!system&&(!ArchiveSections.populated(group)||ArchiveSections.panelCategory(id)!=category))continue;
            count++;
            String title = group.optString("title");
            if ("inventory".equals(id)) title = a.view.optBoolean("portable_world")?"当前模拟物资":"随身物品";
            if ("relations".equals(id)) title = "来往记录";
            if ("system.shop".equals(id)) title = "系统商城";
            a.section(title);
            if(system&&"system.tasks".equals(id))taskAnchor.view=a.body.getChildAt(a.body.getChildCount()-1);
            if(system&&"system.shop".equals(id))shopAnchor.view=a.body.getChildAt(a.body.getChildCount()-1);
            JSONArray rows = group.getJSONArray("rows");
            if (rows.length() == 0) {
                a.caption("暂无记录");
                continue;
            }
            if ("system.shop".equals(id)) {
                shopRows(rows);
                continue;
            }
            // Keep the system page's existing ledger/action presentation.
            // The archive is a light list rather than a stack of oversized cards.
            LinearLayout card = system?a.col():a.body;
            if(system){
                a.pad(card, 15, 3);
                card.setBackground(a.bg("system.account".equals(id) ? a.TINT : a.CARD, 16));
                a.body.addView(card);
            }
            for (int j = 0; j < rows.length(); j++) {
                JSONObject row = rows.getJSONObject(j);
                if (j > 0) a.line(card);
                if (system && row.has("action")) systemRow(card, row);
                else detail(card, row);
            }
        }
        boolean hasDomain=domainPanels(system,category);
        if (!system) {
            java.util.List<WorldDetailCard> scoped=new java.util.ArrayList<>();
            for(WorldDetailCard card:cards)if(ArchiveSections.cardCategory(card.kind)==category)scoped.add(card);
            if(!scoped.isEmpty())CardGallery.addArchive(a,a.body,scoped);
            if(badCards&&category==ArchiveSections.Category.WORLD)a.caption("详情数据核对失败，未显示。");
            if(category==ArchiveSections.Category.MANAGEMENT&&organizationMigration)
                a.margin(a.body,a.btn("原档组织映射",()->OrganizationMigrationFlow.open(a,result->apply(result,"panel"))),5,1);
            if(category==ArchiveSections.Category.WORLD){
                a.section("阅读与管理");
                archiveLink("回顾已知事件",()->a.screen("history"));
                archiveLink("叙事风格与篇幅",this::preferences);
                JSONArray pending = panel.optJSONArray("pending_rules");
                if (pending != null && pending.length() != 0) {
                    a.section("待确认的规则");
                    for (int i = 0; i < pending.length(); i++) a.caption(pending.optString(i));
                }
                tools();
            }else if(count==0&&!hasDomain&&scoped.isEmpty()&&!(category==ArchiveSections.Category.MANAGEMENT&&organizationMigration))
                a.caption("暂时没有可显示的记录。");
        }else {
            if(count==0&&!hasDomain)a.caption("暂时没有可显示的记录。");
            final android.widget.ScrollView viewport=a.scroll;final String shownWorld=a.current;
            final int position=systemOffset;
            viewport.post(()->{if(viewport==a.scroll&&"system".equals(a.page)&&shownWorld.equals(a.current))
                viewport.scrollTo(0,position);});
        }
    }

    private void archiveLink(String name,Runnable run){
        TextView t=a.text(name,14,a.ACCENT);t.setMinHeight(a.dp(46));t.setGravity(Gravity.CENTER_VERTICAL);
        a.pad(t,2,4);t.setBackground(a.ripple(android.graphics.Color.TRANSPARENT,5));a.click(t,run);a.body.addView(t);
    }

    // The imported domain is not the empty generic M9 runtime economy.
    // Only authoritative owner-visible DTO fields, no inferred conversions
    // or model-declared rewards. Ordinary legacy system remains independent.
    private String domainValue(Object raw) {
        if(raw==null||raw==JSONObject.NULL)return "未知（不按零计算）";
        if(raw instanceof Boolean)return (Boolean)raw?"是":"否";
        String value=String.valueOf(raw);
        return value.length()>380?value.substring(0,380)+"…（原档详见历史档案）":value;
    }
    private void domainRows(JSONObject rows,String field,String title,boolean systemOnly,java.util.Set<String> currencies){
        if(rows==null||rows.length()==0)return;
        LinearLayout block=a.col();boolean shown=false;
        java.util.Iterator<String> names=rows.keys();
        while(names.hasNext()){
            String key=names.next();JSONObject row=rows.optJSONObject(key);if(row==null)continue;
            if("value".equals(field)&&key.startsWith("system_")!=systemOnly)continue;
            if(systemOnly&&"amount".equals(field)&&currencies!=null&&!currencies.contains(key))continue;
            if(!shown){a.section(title);a.pad(block,13,5);block.setBackground(a.bg(a.CARD,14));a.body.addView(block);shown=true;}
            else a.line(block);
            LinearLayout r=a.row();a.flex(r,a.text(row.optString("label",key),14,a.MUTED));
            TextView value=a.text(domainValue(row.opt(field)),14,a.TEXT);value.setGravity(Gravity.END);
            value.setMaxWidth(a.dp(205));r.addView(value,-2,-2);a.margin(block,r,8,8);
        }
    }
    private boolean domainPanels(boolean system,ArchiveSections.Category category){
        if(a.view==null||!a.view.optBoolean("portable_world"))return false;
        JSONObject d=a.view.optJSONObject("domain");
        if(d==null){if(system)a.caption("原档系统存在，但当前领域账本尚未验证，不能结算。");return system;}
        if(!ArchiveSections.validDomain(a.view)){
            if(system||category==ArchiveSections.Category.WORLD)
                a.caption("领域账本与当前角色或版本不一致，未显示。");
            return system||category==ArchiveSections.Category.WORLD;
        }
        if(!system&&category!=ArchiveSections.Category.PEOPLE&&category!=ArchiveSections.Category.BAG
                &&category!=ArchiveSections.Category.WORLD)return false;
        java.util.LinkedHashSet<String> currencies=new java.util.LinkedHashSet<>();
        JSONArray systems=a.view.optJSONArray("portable_systems");
        if(system&&systems!=null)for(int i=0;i<systems.length();i++){
            JSONObject item=systems.optJSONObject(i);if(item==null)continue;
            String title=item.optString("label","已绑定原档系统");if(!title.isEmpty())a.section(title);
            if(!item.optString("currency_id").isEmpty())currencies.add(item.optString("currency_id"));
        }
        boolean showAttributes=system||(category==ArchiveSections.Category.PEOPLE&&ArchiveSections.hasRows(d.optJSONObject("attributes"),true));
        boolean showBag=system||(category==ArchiveSections.Category.BAG&&
                (ArchiveSections.hasRows(d.optJSONObject("balances"),false)||ArchiveSections.hasRows(d.optJSONObject("inventory"),false)));
        boolean showRules=system||(category==ArchiveSections.Category.WORLD&&!a.view.optBoolean("portable_system_enabled"));
        if(showAttributes||showBag||showRules)a.caption("原档记录 · 未知数量不按零计算。");
        if(showAttributes)domainRows(d.optJSONObject("attributes"),"value",system?"系统属性":"原档本人属性",system,null);
        if(showBag){
            domainRows(d.optJSONObject("balances"),"amount",system?"系统绑定余额":"领域余额",system,system?currencies:null);
            if(!system)domainRows(d.optJSONObject("inventory"),"amount","原档随身物品",false,null);
        }
        JSONArray rules=d.optJSONArray("rules");
        if(showRules){
            a.section("可结算规则");
            a.add("核对与配置领域规则",()->RuleConfigSheet.open(a));
            a.add(DiscipleProtocol.giftEnabled(d.optString("schema"))?"赠礼邀约":"开启独立赠礼许可",
                    ()->GiftFlow.open(a,result->apply(result,system?"system":"panel")));
            if(a.view.optBoolean("portable_world"))a.add(DiscipleProtocol.enabled(d.optString("schema"))?"自主收徒与真实关系":"核对真实收徒许可",
                    ()->DiscipleFlow.open(a,result->apply(result,system?"system":"panel")));
            if(rules==null||rules.length()==0)a.caption("尚未配置可结算规则。原档描述已保存，不会虚构商城、奖励、招募或突破。");
            else for(int i=0;i<rules.length();i++){
                JSONObject rule=rules.optJSONObject(i);if(rule!=null)domainRule(rule,system);
            }
            JSONArray receipts=d.optJSONArray("receipts");
            if(receipts!=null&&receipts.length()>0){
                a.section("已结算领域记录");
                for(int i=receipts.length()-1;i>=Math.max(0,receipts.length()-8);i--){
                    JSONObject rec=receipts.optJSONObject(i);if(rec==null)continue;
                    a.caption(rec.optString("title","已结算规则")+" · "+domainChanges(rec.optJSONArray("changes")));
                }
            }
        }
        return showAttributes||showBag||showRules;
    }
    private String domainChanges(JSONArray changes){
        java.util.ArrayList<String> lines=new java.util.ArrayList<>();
        if(changes!=null)for(int i=0;i<Math.min(10,changes.length());i++){
            JSONObject v=changes.optJSONObject(i);if(v==null)continue;String label=v.optString("label",v.optString("key","变动"));
            Object delta=v.opt("delta");lines.add(label+" "+(delta instanceof Number&&((Number)delta).doubleValue()>0?"+":"")+domainValue(delta));
        }
        return lines.isEmpty()?"以实际账本为准":android.text.TextUtils.join(" · ",lines);
    }
    private String amounts(JSONArray rows,boolean owned){
        java.util.ArrayList<String> result=new java.util.ArrayList<>();
        if(rows!=null)for(int i=0;i<Math.min(20,rows.length());i++){
            JSONObject item=rows.optJSONObject(i);if(item==null)continue;
            result.add(item.optString("label",item.optString("key"))+" × "+domainValue(item.opt("amount"))
                +(owned&&item.has("owned")?"（持有 "+domainValue(item.opt("owned"))+"）":""));
        }
        return android.text.TextUtils.join("、",result);
    }
    private void domainRule(JSONObject rule,boolean system){
        String title=rule.optString("title","已登记规则"),trigger=rule.optString("trigger");
        if("summon".equals(trigger)){
            SummonRuleUi.render(a,a.body,rule,result->apply(result,system?"system":"panel"));return;
        }

        LinearLayout block=a.col();a.pad(block,13,10);block.setBackground(a.bg(a.CARD,14));a.margin(a.body,block,6,6);
        block.addView(a.label(title,16,a.TEXT));
        JSONArray conditions=rule.optJSONArray("conditions");if(conditions!=null)for(int i=0;i<Math.min(12,conditions.length());i++){
            JSONObject c=conditions.optJSONObject(i);if(c==null)continue;
            String op="eq".equals(c.optString("op"))?" = ":" ≥ ";
            a.margin(block,a.text(c.optString("label")+op+domainValue(c.opt("expected"))+"（当前 "+domainValue(c.opt("current"))+"）",13,c.optBoolean("met")?a.MUTED:a.WARNING),3,1);
        }
        String costs=amounts(rule.optJSONArray("costs"),true),rewards=amounts(rule.optJSONArray("rewards"),false);
        if(!costs.isEmpty())a.margin(block,a.text("实际消耗："+costs,13,a.MUTED),4,2);
        if(!rewards.isEmpty())a.margin(block,a.text("登记奖励："+rewards,13,a.MUTED),4,2);
        if(rule.has("stock"))a.margin(block,a.text("当前库存："+domainValue(rule.opt("stock")),13,a.MUTED),3,2);
        JSONArray eligible=rule.optJSONArray("eligible");if(eligible!=null)for(int i=0;i<Math.min(12,eligible.length());i++){
            JSONObject e=eligible.optJSONObject(i);if(e!=null)a.margin(block,a.text("当前可抽："+e.optString("title",e.optString("id"))+" · 权重 "+domainValue(e.opt("weight"))+" · 库存 "+domainValue(e.opt("stock")),13,a.MUTED),2,2);
        }
        if(!rule.optBoolean("available")||"training".equals(trigger)){
            String reason=rule.optString("reason","等待真实条件或已结算证据");
            a.margin(block,a.text(reason,13,a.WARNING),4,1);return;
        }
        if("exchange".equals(trigger)||"draw".equals(trigger)){
            String verb="draw".equals(trigger)?"确认抽取":"确认兑换";
            a.margin(block,a.primary(verb,()->domainConfirm(rule,JSONObject.NULL,system,verb,costs,rewards)),7,2);return;
        }
        JSONArray evidences=rule.optJSONArray("eligible_evidence");
        if(evidences!=null)for(int i=0;i<Math.min(8,evidences.length());i++){
            JSONObject value=evidences.optJSONObject(i);if(value==null)continue;
            Object evidence=value.opt("evidence");if(evidence!=JSONObject.NULL&&!(evidence instanceof JSONObject))continue;
            JSONObject pointer=evidence instanceof JSONObject?(JSONObject)evidence:null;
            if("disciple_accepted".equals(trigger)&&!DiscipleProtocol.eligibleReward(a.view,rule,pointer))continue;
            String detail=domainChanges(value.optJSONArray("changes"));
            String label=pointer==null?"领取已登记规则":
                "direct_gift".equals(trigger)&&GiftProtocol.offerId(pointer.optString("id"))?"凭对方实际接受记录核对返还":
                "disciple_accepted".equals(trigger)&&DiscipleProtocol.offerId(pointer.optString("id"))?"凭真实自主接受记录核对奖励":"凭已确认记录领取";
            final Object exact=evidence;
            a.margin(block,a.btn(label+" · "+detail,()->domainConfirm(rule,exact,system,"确认结算","",detail)),4,2);
        }
    }
    private void domainConfirm(JSONObject rule,Object evidence,boolean system,String verb,String costs,String rewards){
        String world=a.current;int rev=a.view.optInt("revision");
        java.util.ArrayList<String> lines=new java.util.ArrayList<>();
        lines.add(rule.optString("title"));if(!costs.isEmpty())lines.add("实际消耗："+costs);
        if(!rewards.isEmpty())lines.add("按已登记规则："+rewards);
        final boolean giftReturn="direct_gift".equals(rule.optString("trigger"))&&evidence instanceof JSONObject&&GiftProtocol.offerId(((JSONObject)evidence).optString("id"));
        final boolean discipleReward="disciple_accepted".equals(rule.optString("trigger"))&&evidence instanceof JSONObject&&DiscipleProtocol.offerId(((JSONObject)evidence).optString("id"));
        if("disciple_accepted".equals(rule.optString("trigger"))&&(!discipleReward||!DiscipleProtocol.eligibleReward(a.view,rule,(JSONObject)evidence))){
            a.toast("尚无实际自主接受且有效的绑定凭证，不能领取奖励。");return;
        }
        if(evidence instanceof JSONObject)lines.add(discipleReward?"证据：真实自主接受且目前仍有效的师徒绑定":
            giftReturn?"证据：已核验对方的实际接受记录":"证据：已确认世界记录");
        if("draw".equals(rule.optString("trigger")))lines.add("真实有限库存抽取，不保证指定奖品。");
        ReadingActionSheet.confirm(a,verb,lines,"确认后写入真实领域账本；条件或库存变化时不会强行结算。",verb,()->{
            if(a.busy||a.view==null||!world.equals(a.current)||rev!=a.view.optInt("revision")){a.toast("世界已变化，请重新核对规则。");return;}
            final String request=UUID.randomUUID().toString();
            final JSONObject before=a.view;
            JSONObject q=obj("op","domain_apply","id",world,"revision",rev,"rule",rule.optString("id"),"request",request,"confirmed",true,"evidence",evidence==null?JSONObject.NULL:evidence);
            a.req(q,result->{
                if(giftReturn||discipleReward)try{
                    if(giftReturn)GiftProtocol.confirmedReturn(before,result,rule,(JSONObject)evidence,request);
                    else DiscipleProtocol.confirmedReward(before,result,rule,(JSONObject)evidence,request);
                }catch(RuntimeException uncertain){a.toast("尚未获得可核对的实际奖励凭证；请刷新世界，勿自动重试。");a.open(world);return;}
                apply(result,system?"system":"panel");
                a.toast(discipleReward?"实际自主接受后有限奖励已结算。":giftReturn?"真实赠礼返还已结算。":result.optString("outcome","已按真实领域规则结算"));
            });
        });
    }
    private String name(String code) {
        switch (code) {
            case "herbal_knowledge": return "药草知识";
            case "repair_knowledge": return "修理知识";
            case "service_knowledge": return "服务知识";
            case "herbal_knowledge_refined": return "改进药草处理法";
            case "repair_knowledge_refined": return "改进修理法";
            case "service_knowledge_refined": return "改进加工法";
            case "herbal_bundle": return "药草束";
            case "repair_kit": return "修理工具";
            case "prepared_goods": return "加工品";
            case "wood": return "木材";
            case "opening_sect": return "开局宗门";
            case "religious": return "宗门组织";
            case "tw_merit": return "贡献点";
            case "organization": return "组织";
            case "dissolved": return "已解散";
            case "informal": return "同伴互助";
            case "active": return "已成立";
            case "proposed": return "筹备中";
            case "founder": return "创立者";
            case "member": return "成员";
            default: return code;
        }
    }

    private void detail(LinearLayout card, JSONObject row) {
        OrganizationMigrationProtocol.Receipt mapped=row.has("known_members")?OrganizationMigrationProtocol.receiptFor(a.view,row.optString("id")):null;
        String label = mapped==null?name(row.optString("label")):mapped.candidate.name;
        String value = name(row.optString("value"));
        if(row.opt("value") instanceof Number && !row.optString("currency").isEmpty())value+=" "+row.optString("currency");
        if (row.has("max")) value += " / " + row.optString("max");
        if (row.has("interactions")) value = "往来 " + row.optInt("interactions") + " 次";
        if (row.has("wage")) {
            value = "报酬 " + row.optInt("wage") + (row.optString("currency").isEmpty()?"":" "+row.optString("currency")) + "   ·   剩余 " + row.optInt("remaining");
            if (!row.isNull("requires_knowledge")) value += "\n需要" + name(row.optString("requires_knowledge"));
        }
        if (row.has("known_members")) {
            value = name(row.optString("status")) + "   ·   已知 " + row.optInt("known_members") + " 人";
            if (!row.isNull("own_role")) value += "   ·   " +
                (mapped!=null&&"founder".equals(row.optString("own_role"))?row.optString("own_role_text","现任运行管理者"):name(row.optString("own_role")));
            if (!row.optString("goal").isEmpty()) value += "\n" + name(row.optString("goal"));
        }
        boolean balance = "贡献点".equals(label);
        boolean wide = value.length() > 13 || value.contains("\n") || label.length() > 7;
        LinearLayout box = wide ? a.col() : a.row();
        TextView left = a.text(label, 14, balance ? a.ACCENT : a.MUTED);
        TextView right = a.text(value, balance ? 22 : 15, balance ? a.ACCENT : a.TEXT);
        if (wide) {
            box.addView(left);
            a.margin(box, right, 5, 0);
        } else {
            box.addView(left);
            right.setGravity(Gravity.END);
            a.flex(box, right);
        }
        a.margin(card, box, 10, 10);
    }

    private void shopRows(JSONArray rows) throws Exception {
        // Items in the bag are usable independently of which tab was open.
        // Group the list by actual product category, no per-item giant cards.
        java.util.LinkedHashMap<String,java.util.ArrayList<JSONObject>> groups=new java.util.LinkedHashMap<>();
        groups.put("随身可用",new java.util.ArrayList<>());
        for(int i=0;i<rows.length();i++){
            JSONObject item=rows.getJSONObject(i);
            String category=item.optString("category","日常补给");
            groups.computeIfAbsent(category,k->new java.util.ArrayList<>()).add(item);
        }
        for(java.util.Map.Entry<String,java.util.ArrayList<JSONObject>> group:groups.entrySet()){
            if(group.getValue().isEmpty())continue;
            a.margin(a.body,a.label(group.getKey(),14,a.MUTED),12,6);
            LinearLayout card=a.col();a.pad(card,12,3);card.setBackground(a.bg(a.CARD,14));
            a.body.addView(card,-1,-2);
            boolean first=true;
            for(JSONObject item:group.getValue()){
                if(!first)a.line(card);first=false;systemRow(card,item);
            }
        }
    }

    private int gradeColor(String tier) {
        if(tier.isEmpty())return a.TEXT;
        WorldDetailCard.Tier grade=tier.contains("上品")?WorldDetailCard.Tier.RARE:
                tier.contains("中品")?WorldDetailCard.Tier.UNCOMMON:WorldDetailCard.Tier.COMMON;
        return CardRenderer.rarityColor(a.palette,grade);
    }

    private void systemRow(LinearLayout card, JSONObject row) {
        String op = row.optString("action");
        boolean claim = "claim".equals(op), buy = "buy".equals(op), use="use".equals(op);
        boolean available = row.optBoolean("available") && (claim || buy || use) && !row.optString("item").isEmpty();
        String label=row.optString("label"),tier=row.optString("rarity","");
        String currency=row.optString("currency","贡献点"),price=row.optString("price")+" "+currency;
        String desc=row.optString("status");
        boolean service="service".equals(row.optString("delivery"));
        String verb=use?row.optString("verb","使用"):"兑换";
        if(claim){desc+=" · 奖励 "+row.optString("reward")+" 贡献点";}
        else if(buy||use){
            desc=service?"一次性传授":buy?"库存 "+row.optString("stock")+(row.optInt("owned")>0?" · 已有 "+row.optInt("owned"):""):"背包 "+row.optString("owned");
            if(!available){String reason=row.optString("reason","");if(!reason.isEmpty())desc+=" · "+reason;}
        }
        LinearLayout line=a.row(),copy=a.col();line.setGravity(Gravity.CENTER_VERTICAL);a.flex(line,copy);
        copy.addView(a.label(label,16,gradeColor(tier)));
        if(!tier.isEmpty())a.margin(copy,a.text(tier,12,gradeColor(tier)),3,0);
        String explanation=row.optString("description","");
        if(!explanation.isEmpty())a.margin(copy,a.text(explanation,13,a.MUTED),4,0);
        if(!desc.isEmpty())a.margin(copy,a.text(desc,12,a.MUTED),4,0);
        LinearLayout right=a.col();right.setGravity(Gravity.END);
        if(buy){TextView cost=a.text(price,14,a.ACCENT);cost.setGravity(Gravity.CENTER);right.addView(cost,-1,-2);}
        if(available){
            String world=a.current;int revision=a.view.optInt("revision");
            Runnable submit=()->{
                if(a.busy||!a.systemEnabled()||!world.equals(a.current)||revision!=a.view.optInt("revision")){
                    a.toast("场景已变化，请重新选择");return;}
                JSONObject q=obj("op","system","id",world,"revision",revision,"request",UUID.randomUUID().toString(),"operation",op,"item",row.optString("item"));
                a.req(q,result->{apply(result,"system");a.toast(claim?"已领取奖励":buy?"已兑换 "+label:"已"+verb+" "+label);});
            };
            Button action=a.primary(claim?"领取奖励":buy?"兑换一份":verb,()->{
                if(claim)submit.run();
                else ReadingActionSheet.confirm(a,(buy?"兑换":"确认"+verb)+" "+label,
                    java.util.Arrays.asList(buy?"消耗 "+price+(service?"，获得此次指导":"，获得 "+label+" ×1"):explanation,
                        buy?explanation:"将实际消耗背包中的该物品一份。"),
                    buy?(service?"直接结算本次指导，不生成物品。":"兑换后物品进入背包，不会直接使用。"):"仅影响已经登记的物品效果。",
                    buy?"确认兑换":"确认"+verb,submit);
            });
            // Announce the exact product when a screen reader focuses an action.
            if(buy||use)action.setContentDescription(action.getText()+"，"+label);
            // Fixed usable width prevents the vertical/wrapped 兑/换 button.
            action.setSingleLine(true);action.setTextSize(13);a.pad(action,6,4);
            LinearLayout.LayoutParams button=new LinearLayout.LayoutParams(a.dp(100),a.dp(44));
            button.topMargin=a.dp(buy?6:0);right.addView(action,button);
        }
        if(buy||available){line.addView(a.space(8));line.addView(right,a.dp(100),-2);}
        a.margin(card,line,9,9);
    }

    private void apply(JSONObject result, String page) throws Exception {
        a.view = result;
        a.story.updated(result);
        a.screen(page);
    }

    private void tools() {
        boolean standard = "ultra".equals(a.view.optString("mode"));
        a.section("世界运行");
        a.caption((standard ? "标准世界" : "真实世界") + "  ·  " + (a.useApi ? "DeepSeek 已启用" : "离线规则"));
        String target = standard ? "真实 · 独立 NPC" : "标准 · 单总代理";
        a.add("切换到" + target, () -> new AlertDialog.Builder(a).setTitle("切换到" + target + "？")
                .setMessage(standard ? "不同人物独立决策。在线时，每名被唤醒的人物都可能发起请求。"
                        : "由同一代理处理本回合的人物决策。")
                .setNegativeButton("取消", null)
                .setPositiveButton("确认切换", (d, i) -> a.req(obj("op", "mode", "id", a.current,
                        "mode", standard ? "multi" : "ultra"), r -> {
                    apply(r, "reader");
                    a.toast(standard ? "已切换到真实世界" : "已切换到标准世界");
                })).show());
        boolean nativeMode="native".equals(a.view.optString("narrative_mode","legacy"));
        a.caption(nativeMode?"AI 原生叙事 · 实验模式":"经典叙事 · 对照模式");
        archiveLink(nativeMode?"切回经典叙事":"启用 AI 原生叙事（实验）",()->{
            if(!nativeMode&&!a.useApi){a.problem("请先在设置中启用并验证 DeepSeek。实验模式不会用离线模板冒充 AI。");return;}
            final String id=a.current;final int rev=a.view.optInt("revision");
            ReadingActionSheet.confirm(a,nativeMode?"切回经典叙事":"启用 AI 原生叙事",
                Collections.singletonList(nativeMode?"已写入的剧情和世界状态不会被删除。":"先生成剧情与角色反应，再校验并一同保存。当前实验版支持单次合法行动；连续修习、重复执行请切回经典模式。"),
                "可随时切换，不会重建世界。","确认切换",()->{
                    if(!id.equals(a.current)||a.view.optInt("revision")!=rev){a.toast("场景已变化，请刷新。");return;}
                    a.req(obj("op","narrative_mode","id",id,"revision",rev,"mode",nativeMode?"legacy":"native"),r->{apply(r,"reader");a.toast(nativeMode?"已切回经典叙事":"已开启 AI 原生叙事实验");});
                });
        });
        archiveLink("导出本世界备份",a::startExport);
        a.section("当前段落");
        archiveLink("重新整理本段正文", this::literary);
        String passage = a.view.optString("passage");
        if (!passage.isEmpty()) a.add("反馈这段叙事", () -> {
            String[] labels = {"喜欢这段文风","人机感严重","人物表现不合理","剧情推进过慢","剧情推进过快"};
            new AlertDialog.Builder(a).setTitle("这段读起来怎么样？")
                    .setItems(labels, (d, i) -> a.req(obj("op", "feedback", "id", a.current,
                            "label", labels[i], "passage", passage), r -> a.toast("反馈已保存")))
                    .setNegativeButton("取消", null).show();
        });
    }

    private void preferences() { a.settings.narrativeSettings(); }

    void literary() {a.story.editText("rewrite","重写当前正文");}

    void history(int end) {
        JSONObject request = end < 0 ? obj("op", "history", "id", a.current)
                : obj("op", "history", "id", a.current, "end", end);
        a.req(request, r -> {
            JSONArray lines = r.getJSONArray("lines");
            int before = r.optInt("before");
            a.body.removeAllViews();
            a.caption("只回顾你当时已知的事件。");
            if (lines.length() == 0) a.caption("这一页没有新的记录。");
            for (int i = 0; i < lines.length(); i++) {
                TextView paragraph = a.text(lines.optString(i).trim(), a.readSize, a.TEXT);
                paragraph.setLineSpacing(a.dp(a.leading), 1);
                paragraph.setTextIsSelectable(true);
                a.margin(a.body, paragraph, 8, 14);
            }
            if (before > 0) a.add("更早的记录", () -> history(before));
            if (end >= 0) a.add("回到最近记录", () -> history(-1));
            a.add("返回剧情", () -> a.screen("reader"));
            a.scroll.post(() -> a.scroll.scrollTo(0, 0));
        });
    }
}
