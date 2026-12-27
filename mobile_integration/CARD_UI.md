# V027 · 固定世界信息卡（Android 原生视图）

面向九类详情：人物、技能、物品、装备、组织、设施、任务、交易、奖励。由同一个 CardRenderer 生成原生 LinearLayout，不开启网页、Android 旧式对话框、HTML/JS、网络或模型代码。视觉结构采用紧凑的网页信息卡：类别及明确状态、彩色名称和等级、说明、已记录属性、分组的材料/库存/价格/奖励、可选进度条、独立模型解说。内边距、圆角、轻边框、行间分隔和字体层级一致，保留浅色/深色/自定义主题。

## 与后端的合同

`card_protocol.py` 提供当前玩家和结算版本的 `TW-cards-1` 目录，每张为 `TW-card-1`。本组件对齐其 9 类、23 种固定状态和状态文字、≤96卡/≤22行、真实 24 位散列引用、等级来源及 typed rows、model_text/model_basis/model_text_status 编码。UI 不能从文本推导新事实，也不会凭名称、修为设定、技能理解度或模型形容词分级。模型只提供分离的解释文本及本卡 facts 引用，任何新增字段、非法状态、类型、超长列表、无等级依据、跨卡引用或未标注的模型解释均拒绝。网络或模型失败时宿主继续使用已经验证的事实目录，而非假卡。

稀有度只来自真实 `rarity_tier` 枚举。在保留各色相的前提下根据当前主题把名称、文本徽章调至对比度≥4.5:1：普通灰白、优良绿、稀有蓝、史诗紫、传说金。值为 null 显示「稀有度未评定」和中性色，不等于普通。已知公开/世界规则等级但没有对应稀有度时，仅显示真实等级文字及来源，保持中性色。等级信息无来源则拒绝；纯设定永远不标实际稀有度/等级。文本徽章本身提供等级信息，不依赖颜色区分。

任务只有真实整数 `current` 和 `target` 同在且目标>0时显示进度条；文字保留原值，视觉条最多100%，不代表自动完成或可领取。登记数量/价格、当前位置可见的库存、本人所属组织可见库房、配方材料、规则奖励和实际结算 `delta:` 分栏。规则奖励是承诺/规则，不声称已经到账；有真实回执才展示已结算资产变化。模型解说区域明确「模型解说 · 未核验」，显示声明参考的本卡字段，而不是认证其解释；不把其中任何文字用作实际数值、等级或动作。
 
## 给移动端宿主的集成入口

把两个 Java 文件复制到 `app/src/com/lumen/textworld/`，依赖 V026 的 ThemePalette.java。不要替换 MainActivity、WorldPanels、StoryFlow、书架、JNI 或现有世界结算接口。加入公共源码白名单和本页/测试/fixture，宿主在合适页面将目录转成固定原生卡：

```java
// dto 取自当前世界已校验的本地 view；宿主也必须绑定当前 world/session。
List<WorldDetailCard> cards = WorldDetailCard.parseCatalogue(
    dto, "a", view.optLong("revision"));
CardRenderer renderer = new CardRenderer(activity, activity.palette);
for (WorldDetailCard card : cards) {
    // 可按 kind/status 过滤和分页，保持当前玩家的可见范围。
    activity.margin(parent, renderer.render(card), 5, 6);
}
```

`parseCatalogue` 拒绝错误玩家、旧修订、重复 ref 或不匹配的模板；失败显示「未能验证卡片信息」，保留原本安全的状态页。宿主不应渲染任意网络模型原始 JSON。卡片引用是不可推演的后端标识，不能由标题或颜色猜测结算对象。默认卡都是只读。

若宿主已从真实 M9 操作面板绑定当前 world/revision/合法 action，可另传 `renderer.render(card, new CardRenderer.ActionBinding("领取", enabled, verifiedCallback))`。按钮使用宿主提供的常量文案和核验过的回调，不从 CardDTO、状态文字、解释或稀有度推断任何操作许可。回调仍应按照既有接口重新检查版本、余额和权限，必要时显示自绘确认区域；保留实际结算和返回结果。不允许让模型指定按钮回调、任意 URL、HTML、JS 或命令。

## 测试/限制

`tests/actual_m9_cards.json` 是运行真实 M9 测试世界、材料/技能/配方/组织/报价/系统结算建立的 25 张卡片（9 类）及用合成文本通过后端校验生成的增强副本；与后端代理实际 fixture 完全相同，无用户世界/私密NPC内容。并非真实 DeepSeek 请求，也非实机截图。

WorldDetailCardTest 使用标准 Java org.json 测试运行库、真实 Android SDK 编译器和 V026 ThemePalette。测试目录和增强前后逐项对照、状态/来源、模型恶意字段拒绝、进度/规则承诺/实际结算、5预设与82种自定义主题下每级名称和徽章对比度。Android 35 SDK 全 Java 源码及该独立组件已编译；JVM 真实 DTO / 纯策略回归已运行。缺少真实 Android 设备和仿真 GUI，不能声称视觉像素/具体设备滚动布局已实际验证。 
