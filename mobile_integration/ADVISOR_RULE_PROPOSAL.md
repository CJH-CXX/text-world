# V033 世界意识规则提案（独立候选）
 
V032世界意识只能提出 direction/setting/title/rewrite/act，不能直接配置领域规则。现有规则表单由真实 `rule_config_preview` 和 `rule_config_confirm` 支持。V033新增的是低成本提案入口，**不另造账本、规则执行或编辑器**，也不扩大普通世界意识的权限。

## 用户可用的明确句

在世界意识中另设「规则提案」入口（不把普通聊天自动当作配置）。示例仅合成资产，真实名称和库存必须来自当前已验证世界：

* 兑换：`设置商城规则「手册兑换」：每次消耗2贡献点，获得1份示例手册，从本人库存转入2份示例手册作为储备。`
* 赠礼许可：`设置赠礼上限；待回应上限4份；单次上限10件`
* 有限抽奖：`设置抽奖规则「有限奖池」；每次消耗1贡献点；奖项「晶石」权重2奖励1示例晶石；奖项「矿石」权重1奖励1示例矿石；从本人库存转入2示例晶石作为储备；从本人库存转入1示例矿石作为储备。`
* 沿用既有原文明示费用与奖励（不猜模糊原文）：`设置商城规则「原文兑换」；来源规则=<实际src_编号>；沿用原文明确的费用和奖励；从本人库存转入2示例手册作为储备。`
* 已明确的复杂规则：直接输入现有 rule_config 文档里的完整 JSON 草案（支持 `规则草案JSON：` 前缀或完整 JSON 代码围栏）。重复JSON键、非有限数值、未知字段、违反守恒及旧历史修改都失败关闭。

支持已知资产精确编号/唯一全名、正整数数量、明确多个不同资产、指定真正原文来源、替换未使用规则编号；附加条件、未知单位、收益倍率、人物关系等不可自动推断。复杂修习/反馈/召唤可用现有规则表单或完整结构化JSON。输入纯普通语言、数值不全、不支持的机制或模糊修正（例如“给我高级奖品”）会提示缺口，绝不随便填。普通游戏原生世界无领域账本时，拒绝，不自动赋予系统。

## 后端/API 与 Android 接线

```json
{
  "op": "advisor_rule_preview",
  "id": "<当前世界>",
  "revision": 2,
  "text": "设置商城规则「手册兑换」；每次消耗2贡献点；获得1示例手册；从本人库存转入2示例手册作为储备。",
  "allow_model": false
}
```

本机默认执行，原有世界保持offline，普通world_advisor流式输出不改，零API。可独立指定 `allow_model:true,online:true` 并由现有 Meter 使用 DeepSeek Key（仅在确实需要分段时才构造Meter）。为复杂连续句允许一次显式授权的模型分段，最多2000字输入/1200输出tokens；**仅发送本次用户原话，不发送任何世界状态、源文、人物、旧聊天、API密钥或账本**。模型只能返回 `{"segments":["原文片段1","原文片段2"]}`，必须按原文顺序逐字覆盖全部文字（仅忽略明确分隔符）。后端重新执行严格本机解析及真实内核preview。模型新增/删减任何字或值、遗漏否定/条件、未知字段、失败、中断均无token；不重试、不替作者推断。合法但缺信息的本机句、无库存、未知价格/库存、非法JSON不会触发模型。模型失败若已发出由既有 Meter 如实记账；`uses_model` 指收到替代/实际provider回执，`model_attempted` 指尝试调用，不代表网络已发出或成功计费。

响应：`textworld.advisor-rule-proposal/1`，含 `input_text,input_sha256,input_method,model_attempted,uses_model,draft,evidence,rule_preview,status,ready_for_confirmation,can_commit,candidate,source,errors,missing_fields,notes,commit_blocker,usage,token?`。原话来源有精确quote和已验证source_id；确定数值的作者来源以原话SHA绑定到自然语言draft.author_note。完整JSON保持原草案不修改。内层 `rule_preview` 仍是既有 `textworld.domain-rule-candidate/1`；UI可将外层id/revision/token附入内层DTO后，复用现有RuleConfigProtocol.Preview对实际inspect和draft进行核验。若旧客户端表单不支持复杂definition，需要新增可信确认展示或保持只读，不能跳过核对。UI应展示原话、可知原始出处、缺失字段、实际cost/奖励与资金转入、原余额与储备变化。明确区分本次配置资金转移与未来执行规则的成本。仅 `ready_for_confirmation && can_commit && token` 为真才可显示独立确认。

真实提交仍用既有 op `rule_config_confirm`、id、revision、token、candidate_sha256、唯一request、confirmed:true。模型不能接触这一入口；禁止自动提交或收到模型回复就确认。旧规则历史、实际当前revision和哈希由内核实时重验，同一确认请求精确重试幂等。配置不执行兑换/抽奖/赠礼/NPC动作或发奖励；真实操作另行结算。

## 测试及范围

2026-12-27 UTC，独立V032清洁源副本，Linux宿主真实SQLite/M9及真实mobile.handle。10项V033专项（本机提案、未知资产与不足储备、原文边界、JSON、实际奖池、赠礼许可、精确模型分段、遗漏/篡改拒绝、取消/失败/过期版本、实际token及显式确认/幂等、替代provider记账）全过；现有规则配置24项、advisor11项、mobile规则赠礼2项全过，共47项。不含私人存档、真实DeepSeek请求、设备APK/真机UI验证。实际UI尚需接入。V032冻结源未修改。没有Codex额度和真实付费模型调用。

整合时新增两个源文件 advisor_rule.py/test_v033_advisor_rule.py 及本README；对 mobile.py 应精确应用附diff，避免覆盖新分支后续改动。model provider仅为显式单次调用，测试用替代provider及实际Meter账本，不代表真实API费率/生成质量。其他诸如V033后续新机制新增类型须等其真实内核校验可用再扩展本机明确语法。
