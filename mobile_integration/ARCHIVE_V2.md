# V2 档案分类
- 剧情右上档案图标进入分类页；仅显示本档有记录的分类：人物、关系、背包、技能、世界、组织。世界保留历史、备份、风格、模式和领域规则入口。普通地点归世界，不能凭地点虚构组织。关系必须有实际往来；不再用数值量化身体需要。
- 分类使用现有 SectionTabs；同一世界返回保留选中分类，切换世界后重新初始化；没有跨世界缓存。组织映射入口只在相应分类。原版系统页仍是实结算任务/商城，不在档案中创建新的行动。
- 现有 M9 当前玩家及结算版本 CardDTO 全部校验后再分类；卡片只先显示名称状态，点击展开六条一页的详情。点击回核当前世界和版本；展开是纯只读，没有操作绑定。去掉技术序号、重复结算标记和模型校准置信度，保留真实等级、数量、价格、已知范围、技能与任务进度，禁止 NPC 私财展示。
- Portable 属性、原档余额/物品、无系统时的可结算领域规则分别在对应分类；仍核对 owner/revision/schema，不把未知数量当零。既有确认流程保留。无内核、存档、事件链和 API 修改。

## 实测
1. Android 35 aapt2 资源、ECJ Java 8、D8 min29：通过（现有弃用警告存在）。
2. ArchiveSectionsTest：真实已存在的 25 个 M9 卡片、9类，19 条分类与严格边界断言通过；WorldDetailCardTest：4593 断言通过。
3. test_org_ui_contract / test_v4_ui_contract / test_reading_ui_contract / test_disciple_ui_contract / test_import_ui_contract：30 项通过。
4. Robolectric API35 实际 MainActivity 路径：创建临时宗门和都市世界，通过真实 Python dispatcher 调用，点击剧情右上档案，核对分类、展开/收起、管理入口、同世界保留分类、跨两个世界切换重置且无混串；退出检查两个世界账本逐条完全相同，零模型请求。通过。
   首次测试替身的 shelf 回包遗漏 data 外层导致无法进入世界，修复测试替身后通过，未修改生产传输。

复现：已安装 Android SDK35（aapt2、ECJ/D8）与 JDK21；通过编译后的类目录、JSON 运行库执行 `com.lumen.textworld.ArchiveSectionsTest tests/actual_m9_cards.json`。真实 Activity 测试在具备 Robolectric 4.14.1 离线运行时依赖与平台 JAR 的环境运行：
```sh
ANDROID_JAR=/sdk/platforms/android-35/android.jar BUILD_TOOLS=/sdk/build-tools/35.0.0 \
ROBO_DEPS=/path/robo-jars ROBO_PLATFORMS=/path/robo-platforms \
bash tests/v2_archive_ui/run.sh
```
测试替身只替换 JNI 传输边界于临时编译目录；无联网、不使用用户存档、不修改生产源码。未执行实体 Android、JNI/安装升级或付费 DeepSeek 验收；不代表完整 V2 APK 已发布。
