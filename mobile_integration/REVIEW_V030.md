# V030 阅读 / 写作 UI：来自 6.3 的择优接续审查

独立未发布增量。V029 正式发布后再合并；不覆盖 V028 / 已签名 V029。6.3 用量用完后 native 接续，本审查没有使用 Codex 或真实付费 API。

## 实际读取的六份阶段成果

从 Library 取回全部原 ZIP、逐一校验 ZIP CRC 与 SHA-256（与 materialize 返回 SHA 一致）。阶段 1–6 是同一组累计增量，不能同时覆盖。

|阶段|大小 B|SHA-256|复核|
|---|---:|---|---|
|01 Rewrite|30210|e5fa6023f1883dbffe46bffa0ca230162662c73ad6fbffc245f78033148c7d6b|底部轻面板、明确开始、审核、撤销|
|02 Interaction|2010224|d3133e0c4ac9db16e3c24399dee1709c8bbdb8a3ffcfacc8cf415417e2361bfa|旧宿主 Robolectric 交互证据，不当作 V030 真机证据|
|03 Style|1723063|7f39fe8ca3eeb3658b5eb245d89dbd90b5b9eb2ea06e7ee6c912c3b791938f6d|八文风、五篇幅及描写偏好|
|04 Fit|2115653|8ce647ebed792a953cb874239135a6657bbf6a4977c6090947d2f117d71c578c|窄屏与字号适应|
|05 Focus|2016919|0a352402902b8b525999136120b5b7ae448c6fae8056f0b0f1bb1af7875ddebe|受限窗口、CJK 行高、光标、自定义输入高度|
|06 Chapter|2283736|3c273b567c387047b22435602f8640f4b4a53e8de7abd4ee314336affe9b4aaa|最新累计版：章节范围、正确待确认编辑复用、停止/迟到回执|

**采纳**最终 06 的五个独立类：
- ReaderSheet.java：主题适配贴底轻面板、可调整高度、局部输入区域和单一操作。
- RewriteSheet.java：当前文风或本次要求、一次明确开始、真实阶段、原文保留、停止、只采纳审核回执、离线恢复当前上一版。
- RewriteTarget.java：同世界/进度/时间/章节/token/审核文字；native 接续新增 V029 的真实 source hash、import anchor 防错。
- WritingProfile.java：只提交明确改变字段，回执核验，Unicode 码点限制，内心开关保留先前程度。
- WritingStyleSheet.java：八文风、五篇幅、环境/对话/节奏/内心独立，更多设置折叠，仅影响后续表达。已有高级观察范围保留，可主动缩小而不无意扩大。

**不采纳**原 ZIP 的旧 V027 optional.patch、旧 MainActivity/StoryFlow/SettingsFlow 或截图背景。实际看了 06 的重写、风格页、窄窗 CJK 输入截图：面板本身更现代清晰；但旧宿主仍有稀有度未评定、巨型历史卡和技术状态等用户明确拒绝内容。V029 连续正文、轻选项、精确卡片、主题、导入、历史目录、NPC 私财安全、真实领域账本与进度不退回旧版。六份原 ZIP/截图/测试库不进入增量包。

## 精确集成

根目录是待发 V030 的 mobile_integration。
1. 拷贝 src/*.java 五新增类至 app/src/com/lumen/textworld/。
2. 先 dry-run 检查 v030_integration.patch（patch -p1），再应用。仅修改 StoryFlow 重写/待确认/当前改写恢复入口，SettingsFlow.narrativeSettings 入口，scripts/public_files.py 增五类白名单。若 V029 后续修改同区，手工按 hunk 重基，不可覆盖完整文件。
3. 保留 V029 的 RewriteReceipt.java、StoryFlow.rewrite(receipt,view)、editor.undo 当前章硬门及 chapter_source/target_source 后端约定。新 sheet 将 actual receipt 和 view 分开传入 canonical guard，不把旧卡片 target 塞入当前 view。真正双重核验才更新当前 LogBook；没有当前条目则重新打开核对，旧历史不覆盖。
4. 正式 V029 发布后再实际 Android CI 核验。相关定位标签：写作面板“写作风格与篇幅”、八风格直接选、保存“保存偏好”，无变更“完成”；读页重写入口仍轻链接，面板“重写本段”→“开始重写”/“替换预览并重写”。真实操作/账本断言保留，不用旧截图或模拟坐标代替真机验收。

### 安全合同

- read 的 world+revision+worldtime+chapter_after/through+chapter_source（64 hex）绑定。原导入 portable_anchor 是来源前缀，只有实际后续章 through>anchor、after>=anchor 才可改写。
- advisor_preview/confirm/status 的 rewrite DTO target_revision/target_source 与当前章完全一致。待确认编辑仅复用准确编号/指令/源/revision，失配明确提示重读，不自动发起付费请求。原导入节点 backend 本身也拒绝 advisor_preview，不写 pending、不调用模型。
- advisor_confirm 真实回执 kind/status/id/token/target_source/target_revision/action_executed=false/revision、view range/source/time、审核文本和 passage 完全匹配才应用。通过 RewriteReceipt.canApply 后传实际 receipt 独立于 view。停止后若真实完成提示可恢复、不宣称退费；失败不自动重试。
- advisor_undo 仅真实当前章 source 的当前已确认改写，离线。旧章记录保留，不拿当前 read 正文覆盖历史；同章早版本逐次恢复。不存在创建/迁移/行动调用。
- 设置 partial delta 本地写入（无 online/key），回执所有明确改动及未改字段均相符才宣称成功。原观察范围不无意扩大。自定义 240 Unicode 码点，改写说明 600；拒绝空白/非法字符。

## 本次 native 独立实测

1. 以 V029 **最终 history-receipt 安全修复**后的 app 与 whitelist 为基，在独立拷贝加精准 hunk，Android SDK 35 + ECJ Java 8 编译 **35 Java 文件**通过。真实 aapt2 资源编译/链接 min29,target34；D8 min29 合格 dex header，最终 DEX 482656 B，SHA256 fe2a98b34a6d21778f6fc20730b247030bd4a494aa185fe182e9c5b6635d4a13。无签名/发布，临时 base/dex 不入包。
2. 实际 V029 backend、临时 SQLite、已有 loopback-only 合成 SSE fixture：真实普通改写+离线撤销、导入后已实际推进章的改写，合计 4 条测试环回模型请求（不是付费 API）。审核改写前后 kernel records 完全相等；导入历史逐字保留；初始导入节点拒绝生成 pending；两键偏好 partial update 保存回读。
3. JVM 80 断言通过：真实 source/target/revision/time/world/range、token、审核正文、undo 当前/旧章 gate、后续实际章与不可改 import anchor、Unicode 240/600、空白、未改字段与观察权限保护。实际 editor unittest 6/6。
4. 5 条静态契约通过；V029 MainActivity、RewriteReceipt、ArchiveReader、ImportFlow、ImportProtocol、ImportedSceneUi、ReadingPolicy、CardGallery、CardRenderer、WorldPanels、ThemeFlow、PythonBridge **12 类逐字节一致**。本任务未写 V028/V029 生产树。
5. 6.3 ZIP 截图/日志只属于前序独立 Robolectric evidence。本轮未运行真机/第三方键盘/JNI/实际在线生成质量或真实账单，不将编译/loopback/JVM 当成真机验收。

## 复现

从 TextWorld 根，REVIEW 设为该增量目录。正式 V029 已含 RewriteReceipt 源码。所有命令仅对临时目录及合成数据：

    PYTHONDONTWRITEBYTECODE=1 python "$REVIEW/tests/make_runtime_receipts.py" mobile_integration/v029 /tmp/v030_actual_receipts.json
    java -jar toolchain/ecj.jar -nowarn -1.8 -encoding UTF-8 -cp toolchain/json.jar -d /tmp/v030_contract_jvm "$REVIEW/tests/stub/MainActivity.java" "$REVIEW/src/RewriteTarget.java" "$REVIEW/src/WritingProfile.java" mobile_integration/v029/mobile_integration/app/src/com/lumen/textworld/RewriteReceipt.java "$REVIEW/tests/ReaderContractsTest.java"
    java -cp /tmp/v030_contract_jvm:toolchain/json.jar com.lumen.textworld.ReaderContractsTest /tmp/v030_actual_receipts.json
    python "$REVIEW/tests/test_ui_scope.py"
    PYTHONDONTWRITEBYTECODE=1 python mobile_integration/v029/mobile_integration/tests/test_world_editor.py -q

测试 DTO 只留临时目录；用户私有世界、原文章节、API Key、账单、旧 ZIP、APK、签名资料均不含本包。
