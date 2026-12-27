# V032 阶段目标阅读入口（独立前端+QA增量）

仅在已经合入实际 V032 Lite 目标推进机制后合并。基线为真实 V031 最终 Java；
不修改任何已冻结/签名版本、世界档案、真实付款、模型 API 或 APK 发布。
本 ZIP 无生产密钥、实际用户档、生成后DTO、模型调用数据、SDK/APK。

## 生产增量
新增 PracticeGoalProtocol.java、PracticeGoalFlow.java 两类。
integration.patch 仅包含 StoryFlow、ReadingPolicy、MainActivity 精确 hunk：
1. 真正 read.practice_goals 非空时，在现有连续阅读选项区呈现一条低权重入口，
   已支付课程显示可继续，普通世界/旧档缺少此字段不展示。
2. 独立选择阶段，不混合多选、已选计划、未发送文字、普通行为。preview 只向实际
   PythonBridge 发送 practice_goal_preview {id,revision,topic}，不会请求模型。
3. 校验与当前真实 read 全字段一致的 TW-stage-preview-1 候选、world/revision、
   真实 opaque 一次性 token、显式 requires_confirmation、实际有限三项上限。
   只通过用户实际确认调用既有 StoryFlow.stream act，发送 fragment
   {practice_goal_token,confirmed:true}，由原提交器加 op/id/revision/online/display_words。
   不提交模型提供的 action，不添加 repeat/plan/say/intent/choice，不自动选择剧情重大决策。
4. 明示实际掌握进度（不是修为/境界），已付会话剩余课时、新增修习次数、各真实材料
   最大消耗，已付不重复扣除。当前预览课时与世界经过时间明确区分：
   合成新课两次课时上限120分钟，但独立NPC调度使实际世界经过300分钟；
   本轮世界时间上限720、实际结算批次12、模型批次4（每批可能多个请求，正文
   另按原有设置，可能另行计费），仅显示实际后端返回的有限上限，不承诺成功。
   标准材料从现有M9确定词汇映射；如果后端提供 material_labels 则必须与
   max_materials 完全同键、名称可区分。未知无法核对名称则不展示可提交目标，
   不显示英文内部标识、不凭空造材料标签。
5. 原有 StreamSession/cancel 使用同一真实内核停止通道，阶段运行显示“停止修习”、
   已有结算不自动撤销。新的可见事件、预算/资源/身体限制、取消按实际 receipt
   简短显示，不替玩家决定；未收到回执时只刷新重预览，严禁重发同一 token。
   进程重启读到真实 active 才可新授权恢复；无常驻后台任务。
6. 实际响应须 world/revision/before/through/chapter_through/committed、
   target/current/initial/topic、原授权、实耗次数和真实停止原因一致且不超上限。
   保留原有文章全文、改写保护、章档 schema。仅在该真实已结算章节的 outcome
   保存低权重阶段提示（不是全量卡片、不是预览结果），重新打开可恢复实际进度，
   不存 token、不虚构突破。

白名单处理：在最终 V032 scripts/public_files.py 的 JAVA 只追加
PracticeGoalProtocol、PracticeGoalFlow；SOURCE 追加本文及相应测试。
保留 V031/V032 已有 Java、GAME、EXTRA/SOURCE 内容；不要将整个旧源覆盖新树。
若最新 StoryFlow/MainActivity 有并行变更，手工应用这三个小 hunk 并复编。

## 已实际通过
* 真实 V032 mobile.handle 七个合成场景：新课、已付恢复、科幻修理、外部事件先于
  扣材料、零新增材料的已付恢复、真实 Stream RequestEvents 首批提交后停止并新
  preview继续、普通都市无目标。实际 native replay 保持账本/资源守恒；
  未确认、错误/失效/重复 token、错误 revision、混合 say 全拒绝，usage calls=0。
* JVM PracticeGoalProtocolTest **179 assertions PASS**（真实七场景+恢复结果；
  包括不支持题材、实际费用/课时、错误回执、恢复章边界）。
* 7 静态接线检查，全通过。
* 45个实际 Java 源 + 新UI SDK35 Java8 ECJ、aapt2 min29/target34、
  D8 min29 通过；生产编译测试 DEX 661,832B，SHA256
  1cde6654c90350b9b94da5d77e269e24e8be1973f21b57ac126c94fff1c00289。
* 真实四个设备 synthetic native 资产已生成并用 V032 mobile.handle 实际导入，
  已付与外部事件场景实际执行，通过。真实 Instrumentation SDK+D8(15,784B)
  + aapt2 测试资产APK构建通过。**当前没有在设备执行**，无本机KVM；
  需等移动集成代理实际 GitHub emulator instrumentation，不能冒称真机通过。

复现 host/JVM（增量解包目录）：
```sh
python -B tests/make_goal_fixtures.py ../v032_goal_advance /tmp/stage.json
python tests/test_practice_goal_ui_contract.py
mkdir -p /tmp/tw-stage-jvm
java -jar ../../toolchain/ecj.jar -17 -proc:none -nowarn -cp ../../toolchain/json.jar \
  -d /tmp/tw-stage-jvm app/src/com/lumen/textworld/PracticeGoalProtocol.java tests/PracticeGoalProtocolTest.java
java -cp /tmp/tw-stage-jvm:../../toolchain/json.jar com.lumen.textworld.PracticeGoalProtocolTest /tmp/stage.json
```
测试 fixture 需要完整真实 Python V032 目标推进合并树。只运行临时合成库、无
收费请求；绝非真实线上模型质量认证。若最新集成树位置不同替换路径即可。

## 实际 Android JNI QA 接入（不进生产APK）
tests/keystore/V032PracticeGoalInstrumentation.java 使用真实 Accessibility
点击页面/确认、实际 PythonBridge.invoke 只读或导入测试资产和核验真实状态。
tests/make_v032_goal_device_assets.py 生成四个 genuine M9 native 合成备份，
不伪造回执。V032PracticeGoalManifest.xml可独立QA包使用；如沿用既有CI，
将 Java 加J、既有 tests/keystore/AndroidManifest.xml 增加
```xml
<instrumentation android:name="com.lumen.textworld.V032PracticeGoalInstrumentation"
    android:targetPackage="com.lumen.textworld.next" android:functionalTest="true"/>
```
在CI仪器测试APK aapt2链接前：
```sh
python -B tests/make_v032_goal_device_assets.py .. "$D/instrument-assets"
```
只在已安装同临时QA签名的真V032 app、无API key、一次性 emulator 上运行：
```sh
"${A[@]}" shell am force-stop com.lumen.textworld.next
"${A[@]}" shell am instrument -w -r -e disposable_emulator true \
  com.lumen.textworld.next.keystoretest/com.lumen.textworld.V032PracticeGoalInstrumentation | tee "$D/goal-v032.txt"
grep -q 'INSTRUMENTATION_CODE: -1' "$D/goal-v032.txt"
for flag in preview_no_debit paid_resume_without_repeat science_actual_skill new_event_before_spend ordinary_no_fabricated_goal; do
  grep -q "$flag=true" "$D/goal-v032.txt" || exit 1
done
```
保存实际报告/失败 phase 与可见 synthetic 控件至 CI artifact。
实际安全停止首 batch 及恢复由已真实运行的 host RequestEvents 试验覆盖；
快速离线设备QA不以未捕捉到的瞬时取消按钮冒称设备取消通过。
