package com.lumen.textworld;

import android.app.AlertDialog;
import android.view.Gravity;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.UUID;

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

    void render(boolean system) throws Exception {
        if (a.view == null || (system && !a.systemEnabled())) return;
        JSONObject panel = a.view.getJSONObject("panel");
        JSONArray groups = panel.getJSONArray("panels");
        if (!system) {
            LinearLayout links = a.row();
            a.flex(links, a.btn("已知事件", () -> a.screen("history")));
            links.addView(a.space(10));
            a.flex(links, a.btn("叙事偏好", this::preferences));
            a.margin(a.body, links, 8, 0);
        }
        int count = 0;
        for (int i = 0; i < groups.length(); i++) {
            JSONObject group = groups.getJSONObject(i);
            if (!(system ? "system" : "world").equals(group.optString("scope"))) continue;
            count++;
            String id = group.optString("id");
            String title = group.optString("title");
            if ("inventory".equals(id)) title = "背包";
            if ("relations".equals(id)) title = "人物关系";
            if ("system.shop".equals(id)) title = "补给商城";
            a.section(title);
            JSONArray rows = group.getJSONArray("rows");
            if (rows.length() == 0) {
                a.caption("暂无记录");
                continue;
            }
            LinearLayout card = a.col();
            a.pad(card, 15, 3);
            card.setBackground(a.bg("system.account".equals(id) ? a.TINT : a.CARD, 16));
            a.body.addView(card);
            for (int j = 0; j < rows.length(); j++) {
                JSONObject row = rows.getJSONObject(j);
                if (j > 0) a.line(card);
                if (system && row.has("action")) systemRow(card, row);
                else detail(card, row);
            }
        }
        if (count == 0) a.caption("暂时没有可显示的记录。");
        if (!system) {
            JSONArray pending = panel.optJSONArray("pending_rules");
            if (pending != null && pending.length() != 0) {
                a.section("待确认的规则");
                for (int i = 0; i < pending.length(); i++) a.caption(pending.optString(i));
            }
            tools();
        }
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
            case "informal": return "同伴互助";
            case "active": return "已成立";
            case "proposed": return "筹备中";
            case "founder": return "创立者";
            case "member": return "成员";
            default: return code;
        }
    }

    private void detail(LinearLayout card, JSONObject row) {
        String label = name(row.optString("label"));
        String value = row.optString("value");
        if (row.has("max")) value += " / " + row.optString("max");
        if (row.has("interactions")) value = "往来 " + row.optInt("interactions") + " 次";
        if (row.has("wage")) {
            value = "报酬 " + row.optInt("wage") + "   ·   剩余 " + row.optInt("remaining");
            if (!row.isNull("requires_knowledge")) value += "\n需要" + name(row.optString("requires_knowledge"));
        }
        if (row.has("known_members")) {
            value = name(row.optString("status")) + "   ·   已知 " + row.optInt("known_members") + " 人";
            if (!row.isNull("own_role")) value += "   ·   " + name(row.optString("own_role"));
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

    private void systemRow(LinearLayout card, JSONObject row) {
        String op = row.optString("action");
        boolean claim = "claim".equals(op);
        boolean buy = "buy".equals(op);
        boolean available = row.optBoolean("available") && (claim || buy) && !row.optString("item").isEmpty();
        String label = row.optString("label");
        String currency = row.optString("currency", "贡献点");
        String price = row.optString("price") + " " + currency;
        String desc = row.optString("status");
        if (claim) {
            if (!available && "可领取".equals(desc)) desc = "暂不可领取";
            desc += "  ·  奖励 " + row.optString("reward") + " 贡献点";
        }
        if (buy) {
            desc = price + "  ·  库存 " + row.optString("stock");
            if (!available) {
                String station = lookup("system", "system.account", "补给站");
                desc += row.optInt("stock") == 0 ? "  ·  售罄"
                        : !station.isEmpty() && !station.equals(location()) ? "  ·  请返回补给站" : "  ·  暂不可兑换";
            }
        }
        LinearLayout line = a.row(), copy = a.col();
        a.flex(line, copy);
        copy.addView(a.label(label, 16, a.TEXT));
        a.margin(copy, a.text(desc, 13, a.MUTED), 5, 0);
        if (available) {
            String world = a.current;
            int revision = a.view.optInt("revision");
            Runnable submit = () -> {
                if (!a.systemEnabled() || !world.equals(a.current) || revision != a.view.optInt("revision")) {
                    a.toast("场景已变化，请重新选择");
                    return;
                }
                JSONObject q = obj("op", "system", "id", world, "revision", revision,
                        "request", UUID.randomUUID().toString(), "operation", op, "item", row.optString("item"));
                a.req(q, result -> {
                    apply(result, "system");
                    a.toast(claim ? "已领取奖励" : "已兑换" + label + "，可在背包查看");
                });
            };
            Button action = a.primary(claim ? "领取奖励" : "兑换一份", () -> {
                if (claim) submit.run();
                else new AlertDialog.Builder(a).setTitle("兑换" + label + "？")
                        .setMessage("将消耗 " + price + "，获得 " + label + " × 1。")
                        .setNegativeButton("取消", null)
                        .setPositiveButton("确认兑换", (d, i) -> submit.run()).show();
            });
            line.addView(a.space(8));
            line.addView(action);
        }
        a.margin(card, line, 14, 14);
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
        a.add("导出本世界备份",a::startExport);
        a.section("当前段落");
        a.add("AI 重新小说化本段  ·  最多 2 次请求", this::literary);
        a.add("叙事篇幅与节奏", a.settings::narrativeSettings);
        String passage = a.view.optString("passage");
        if (!passage.isEmpty()) a.add("反馈这段叙事", () -> {
            String[] labels = {"喜欢这段文风","人机感严重","人物表现不合理","剧情推进过慢","剧情推进过快"};
            new AlertDialog.Builder(a).setTitle("这段读起来怎么样？")
                    .setItems(labels, (d, i) -> a.req(obj("op", "feedback", "id", a.current,
                            "label", labels[i], "passage", passage), r -> a.toast("反馈已保存")))
                    .setNegativeButton("取消", null).show();
        });
    }

    private void preferences() {
        String[] names = {"我 · 第一人称","你 · 第二人称","他 / 她 · 第三人称限知",
                "关闭心理描写","适量心理描写","慢节奏","均衡节奏","快节奏"};
        String[] keys = {"perspective","perspective","perspective","psychology","psychology","pace","pace","pace"};
        String[] values = {"第一人称","第二人称","第三人称限知","关闭","适中","慢节奏","均衡","快节奏"};
        new AlertDialog.Builder(a).setTitle("叙事偏好 · 应用于所有世界")
                .setItems(names, (d, i) -> a.req(obj("op", "pref", "id", a.current,
                        "settings", obj(keys[i], values[i])), r -> {
                    apply(r, "reader");
                    a.toast("已应用" + names[i]);
                })).setNegativeButton("取消", null).show();
    }

    private void literary() {
        JSONObject request = obj("op", "literary", "id", a.current, "revision", a.view.optInt("revision"));
        if (!a.online(request)) return;
        new AlertDialog.Builder(a).setTitle("请 DeepSeek 重新小说化本段？")
                .setMessage("最多发起两次计费请求，生成与审核。只更新正文缓存，已结算的行为与世界时间不会改变；失败保留原稿。")
                .setNegativeButton("取消", null)
                .setPositiveButton("润色", (d, i) -> a.req(request, r -> {
                    boolean ok = "verified".equals(r.optString("literary_status"))||"reviewed".equals(r.optString("literary_status"));
                    a.view=r;
                    if(ok){a.story.rewrite(r);a.screen("reader");a.toast("小说正文已保存，世界没有推进。");}
                    else new AlertDialog.Builder(a).setTitle("保留原正文").setMessage(a.literaryReason(r.optString("literary_reason"))).setPositiveButton("关闭",null).show();
                })).show();
    }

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
