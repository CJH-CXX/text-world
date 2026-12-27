# V033 世界意识提出作者规则（独立 UI + QA）

与真实 V033 Genesis advisor_rule_preview 后端配套。基线为已冻结 V032 Java；
仅新增此增量，不覆盖/重签旧版，不消费 Codex 或真实付费模型。

## 合并范围
- 新增 AdvisorRuleProtocol.java、AdvisorRuleFlow.java。
- integration.patch 仅对 StoryFlow.java 增加世界意识轻量“按原话提出规则”入口、
  本次应用会话的 per-world 原话保留状态；RuleConfigSheet.java 复用原先同一个
  typed Preview、资金/条件/来源渲染与真实 rule_config_confirm 事务。
  既有形式的规则确认、赠礼、章节、叙事、导入、流式停止保持；直接赠礼规则
  展示使用实际领域库存选项名称而非原生物品同名推测。
- 最终 scripts/public_files.py 的 JAVA 追加两个新类，SOURCE 加本文与实际测试；
  保留 V032/V033 其他最新白名单及模块。若并行源码已变化，手工应用两个窄 hunk。
- 只在当前实际 portable 世界的 owner:a 同 revision、TW-domain-1–4 真规则领域
  显示。V5 收徒机制需由另一实际后端及 RuleConfigProtocol 支持后显式更新
  schema 门；本增量不抢先扩展未知V5，不自动开启收徒/赠礼。
- 本 ZIP 不含实际用户私档、生成后DTO、私有原文、API key、签名、SDK/APK。
  Draft 保存在当前应用会话内按世界隔离，不自动清空、转发或写入其他世界；
  未承诺强制停止/进程销毁后未提交输入自动持久化。

## 实际流程与约束
1. 自然文字/完整 JSON 的独立编辑器，默认“本机核对规则”。只读取实际
   rule_config_inspect + advisor_rule_preview {id,revision,text,allow_model:false}。
   不附在线标志/密钥；原话保留，不截断，不代填未知价格、概率、来源、人数等。
2. 真实 outer schema=textworld.advisor-rule-proposal/1；input_text 是 Python
   Unicode strip 后的原话，input_sha256 按 UTF8 核对。编辑器保留精确原输入
   （含首尾空白）。严格 world/revision/committed:false/action_executed:false。
   核对每个 evidence 的逐字引用、原文明示来源和值覆盖，与实际 inspect
   的资产/真实源字段映射；数字须对应原话，不接受模型或额外字段补写。
   对作者 JSON 以实际完整对象逐项比对；完整定义 DSL 与实际候选原规则逐项
   精确相等（来源须符合实际 author_note/source）。仅将已明确 DSL 的成对账本
   变更拆到**展示用** typed form 复用现有 Preview，不送此转换表单给后端。
   无法在既有确认界面完整呈现的 DSL 则只读，原话保留，无确认。
3. 原文明确不完整或实际有限库存缺口显示中文具体原因与所需/已有/缺少数量，
   无提交按钮；可以返回原输入继续完善。不调用模型解决未知资产、数值或JSON错误。
4. 只有本机未能分段、真实 unsupported_clause、未尝试模型且≤2000字，
   才显示独立“仅这段原话用 DeepSeek 分段”。再次明确选择后才调用既有
   a.online；仅本次 raw text + allow_model:true，模型不能接收世界档案/私档/
   普通对话（实际后端逐字切分管控）、生成/执行规则。可能计费，按实际用量。
   真正可取消的 StreamSession（繁忙时停止按钮直连）取消后即使竞态得到
   token 也丢弃，原文保留，不自动重试。model_attempted/uses_model
   不等于计费或候选通过；失败只报告实际未采用，没有伪造成功。
5. 只有 outer ready_for_confirmation:true + can_commit:true + 真实 host
   token、内层 rule_preview 与外层 candidate/digest/errors/missing/source/notes
   完整一致，且旧 RuleConfigProtocol.Preview 严格通过，才显示“核对来源与登记成本”。
   自然赠礼许可的 enable/amend 仅依据实际 inspect 版本转换为展示所需操作，
   原 draft/token 不改；不会自动发礼。
6. 第二确认页完整原话、实际原始出处、具体规则机制、未来费用/奖励、真实
   当前资金转入前后本人拥有量及有限储备均显示，明确“不自动兑换、抽取、
   接受赠礼、发奖励/创建人物”。用户第二次实际明确“确认登记规则”后使用
   原有 rule_config_confirm {id,revision,token,candidate_sha256,request,
   confirmed:true} 及既有 RuleConfigProtocol.confirmed。
   不把模型输出当执行命令；前端无法另造 token/digest，不重复发送已交手授权。
   编辑、返回、世界变化、无token、不完整回执均不执行。失败刷新真实世界再新预览；
   成功须 actual rule_config_committed:true 及真实同世界/版本/候选/资金回执，
   幂等重复响应不算新登记。原话保留。

## 已实际验证
- 真实 V033 Genesis mobile.handle 14 类合成回执，包括本地兑换、抽奖、赠礼，
  完整作者表单 JSON、完整精确 DSL、明确原文来源；缺失奖励、库存缺口、未知
  物资、无条件强制、错误JSON；用户独立授权的本机替代分段与模型数值篡改拒绝。
  预览前后真实领域/版本不变；错误 world/revision/hash/未确认拒绝，实际注册
  后有效 receipt、重复不新增、贡献点不扣、限量储备真实转移。合成 provider
  通过真实 Meter 测试回执，仅本机测试替代：2次 synthetic meter，不是真实消费；
  本地全流程 calls=0。
- Java AdvisorRuleProtocolTest **108 actual DTO assertions PASS**，
  7项静态窄接线/授权边界 PASS。
- 47个 Java 源通过真实 Android SDK35 ECJ Java8、aapt2、D8 min29
  (classes.dex 696304B SHA256:
  29dbdbbbbf40dbf630a1663811f2a7d06ac8ecfd299f6a53bbe5ff9d9f04fc3f).
- Android Instrumentation SDK35编译、D8 20972B、aapt2 合成资产测试APK通过；
  本地真实 mobile.handle 测试设备资产严格导入，真实兑换3→1/贡献点10保持、
  赠礼许可无扣费、完整章源/世界时间不变、calls=0。
  **尚未运行真正 Android emulator**，需要移动集成代理实际 GitHub KVM 回报。
  不将SDK编译或host事件验证当作真机已通过，不声称线上 DeepSeek 分段效果。

## 复现
解包在 TextWorld/mobile_integration/v033_advisor_rule_ui（实际其他路径适配即可）：
```sh
python -B tests/make_advisor_rule_fixtures.py ../v033_advisor_rules /tmp/author-rules.json
python tests/test_advisor_rule_ui_contract.py
mkdir -p /tmp/tw-advisor-rules-jvm
java -jar ../../toolchain/ecj.jar -17 -proc:none -nowarn -cp ../../toolchain/json.jar \
  -d /tmp/tw-advisor-rules-jvm ../v032_integrated/mobile_integration/app/src/com/lumen/textworld/RuleConfigProtocol.java \
  app/src/com/lumen/textworld/AdvisorRuleProtocol.java tests/AdvisorRuleProtocolTest.java
java -cp /tmp/tw-advisor-rules-jvm:../../toolchain/json.jar com.lumen.textworld.AdvisorRuleProtocolTest /tmp/author-rules.json
```
所有实际 Python fixture 必须使用 V033 Genesis 后端已合并树，不运行真实服务请求。

## 真实设备 JNI QA（不入生产 APK）
tests/keystore/V033AdvisorRuleInstrumentation.java、tests/make_v033_advisor_device_asset.py
及 V033AdvisorRuleManifest.xml 为独立真实 Android synthetic QA。沿现有 CI
把 Java 加 instrumentation J 列表、manifest 加（独立QA包可直接用所附Manifest）：
```xml
<instrumentation android:name="com.lumen.textworld.V033AdvisorRuleInstrumentation"
    android:targetPackage="com.lumen.textworld.next" android:functionalTest="true"/>
```
在 QA aapt2 链接前生成纯合成外部源和文字资产：
```sh
python -B tests/make_v033_advisor_device_asset.py .. "$D/instrument-assets"
```
只在实际 V033 APK，同临时 QA 签名、无线上API key、disposable emulator：
```sh
"${A[@]}" shell am force-stop com.lumen.textworld.next
"${A[@]}" shell am instrument -w -r -e disposable_emulator true \
  com.lumen.textworld.next.keystoretest/com.lumen.textworld.V033AdvisorRuleInstrumentation | tee "$D/author-rule-v033.txt"
grep -q 'INSTRUMENTATION_CODE: -1' "$D/author-rule-v033.txt"
for flag in incomplete_no_commit_original_preserved separate_segmentation_consent_no_send \
    two_reviews_no_debit actual_rule_registered_without_execution actual_literal_gift_policy_no_auto_gift; do
  grep -q "$flag=true" "$D/author-rule-v033.txt" || exit 1
done
```
实际 Accessibility 输入/按钮/原话保留、缺值/取消模型明确授权、两层真实核对前
不落账、注册有限费用和许可，实际 PythonBridge JNI 核实。设备不发送真实模型
请求；授权本机确定性模型分段及拒绝由实际 host bridge fixture 覆盖。保存实际
CI phase/失败 visible_synthetic_controls 证据，不能跳过失败阶段。
