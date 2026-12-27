# V031 独立赠礼许可与真实邀约 UI（增量）

只用于已合并 V031 的移动树。以 V030 最终阅读/规则预览前端为基线；
不得覆盖 V028/029/030 的已签名发布或 V031 的其他新后端。没有 APK、SDK、
用户档案、真实 API Key、付费模型响应或生成后的 DTO 附在本 ZIP。

## 合并
* 替换 3 个类：`RuleConfigProtocol.java`、`RuleConfigSheet.java`、
  `SummonRuleProtocol.java`。保留既有 `SummonRuleUi.java`。
* 新增 2 个类：`GiftProtocol.java`、`GiftFlow.java`。
* `integration.patch` 仅列出 V030 基线 `WorldPanels.java`、`StoryFlow.java`、
  `scripts/public_files.py` 精确 hunk。若更新后不适用，手工同等合并，保留已有
  章节、导入、阅读、撤销、主题、端侧事件更新逻辑。白名单只新增两个 Java
  类及本文/测试；不可恢复旧 GAME/SOURCE/EXTRA 元组覆盖 V031 新后端。
* `GiftFlow.open(a, result -> apply(result, system?"system":"panel"))` 用于账本/系统页面，
  `GiftFlow.open(a)` 用于世界助手；V1–3 进入 `RuleConfigSheet.openPolicy(a)`
  显式配置，不自动执行。V030 仍仅预览，旧接口回传 can_commit:false 时无提交。

## 实际移动桥
* `rule_config_inspect {id,revision}`、`rule_config_preview {id,revision,draft}` 均为本地
  规则校验，无模型。每次只允许同世界、同实际 revision 的
  ready_for_confirmation:true、can_commit:true、合法 opaque token 和候选 SHA256。
  `gift_policy` 新启用/修订需要作者明确填写 max_pending(1..32)、
  max_quantity(1..1000)及来源说明。候选 rule:null、无奖励、无资金转移，
  目标 TW-domain-4，现有规则、库存与余额保留。
* `rule_config_confirm {id,revision,token,candidate_sha256,request,confirmed:true}`：
  实际 rule_config_committed:true，精确 request/revision/digest/actor/source/operation/
  schema 和真实已记录规则/政策/资产变化全部相符才提示成功。重复请求 false 不报
  新结算，失败刷新实际世界不自动重试。
* `domain_gift {id,revision,request,confirmed:true,operation:"invite"|"cancel",
  target,item,quantity|offer}`。玩家只能邀约或取消；无接受/拒绝按钮。实际库存/
  人物选项来自同 revision 的本人领域视图和当前可见人物，不明确同名待区分。
  选择并核对确切数量后明确确认，成功须 gift_committed:true、真实回执及账本
  变化；邀约 pending 仅锁定，取消恢复，只有实际 NPC 自主回应为 accepted/rejected。
* 完整 pending 投影：`domain.outgoing_gifts` = 全部 pending + 最近50终态；
  `pending_gift_count` 和 `gift_locked_inventory` 为真实聚合，只含本人正锁定数量，
  缺省键为0；缺失整个字段时不猜测、不虚构总额。完整清单与聚合不符时拒绝
  当前 DTO；历史不自动铺满正文，近期终态压缩显示，全部真实待回应可取消。
* 登记的 direct_gift 返还另行 `domain_apply`（真实可用规则、实际 accepted
  evidence、显式确认）。只有 domain_committed:true、same-world、exact request/revision/
  rule/evidence、有限奖励真实账本变化及已记录 receipt 才报返还成功；
  pending/rejected/cancelled 和重复结算不能当奖励或已付款。已有真实召唤预览
  仍须实际 actor_spawn 及费用回执；V4 不会预生成 actor 或要求其服从。
* 不读取 NPC 私有 gift_accounts 或 NPC 资产；不加模型/网络请求，不改 M9。
  所有面板主题适配，普通世界原有行为不变。

## 复现测试
从 TextWorld/mobile_integration/v031_gift_ui（本增量解包后）执行：

```sh
python tests/test_v4_ui_contract.py
python tests/make_v4_fixtures.py ../v031_merged_core /tmp/v031-gift-dtos.json
mkdir -p /tmp/v031-gift-jvm
java -jar ../../toolchain/ecj.jar -17 -proc:none -nowarn \
  -cp ../../toolchain/json.jar -d /tmp/v031-gift-jvm \
  app/src/com/lumen/textworld/{RuleConfigProtocol,GiftProtocol,SummonRuleProtocol}.java \
  tests/GiftProtocolTest.java
java -cp /tmp/v031-gift-jvm:../../toolchain/json.jar \
  com.lumen.textworld.GiftProtocolTest /tmp/v031-gift-dtos.json
```

fixture 由真实 V031 mobile.handle 导入和运行合成世界、使用真实 opaque token、
确认回执和读投影；NPC接受/拒绝仅独立真实 M9 batch 的确定性本地测试回调，
不代表线上 DeepSeek 行为。测试重复请求、真正一次性返还、不可代答、审批和
来源校验、库存/锁定守恒、真实原档前缀不变；另外 52 个终态与早期待回应经过
真实 native 备份重演，旧 pending 仍可取消。

实际独立集成 42 Java 源通过 Android SDK35 ECJ Java8、aapt2 link
(min29/target34)、D8 min29。真实手机/KVM 或正式发布仍由移动集成代理验收；
本模块不签名、不发布、不自动安装。旧 V030 preview-only 与早期 V031 三版本
规则/召唤协议兼容回归75断言通过（旧 core-only 测试 DTO 仅补当前实际桥的
世界、版本及新提交标志，真实候选与实际回执不修改）。

最终验证：真实V031移动桥的79项Java断言通过（含超过50终态、原生恢复、旧pending取消和缺失锁定清单拒绝）；静态6项通过；42类SDK+D8通过，最终DEX SHA256 1643ebaa95cd24aa10329544c315db9d239d3678040dc73d9d0dc4683efd8d3c。
