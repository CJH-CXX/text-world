# V2 真实 Android 设备验收（离线）
现有 `mobile_integration/ci/android-smoke.sh` 原生 JNI、临时签名升级、SAF、礼物、长期目标、召唤、规则审核与收徒／组织映射全部保留；未跳过任何原断言。V028/V029 UI 脚本按 V2 实际控件重定位：
- 底部验证 ImageButton、无文字、三个（无系统时两个）等价可点击区域的读屏标签以及选中状态。保留 Android 实际 IME 验收。
- 新手礼包折叠行展开后真实领取：校验贡献点、四项库存增量回执、系统已领取状态，再实际兑换/研读并在技能页核对。
- 行动从已验证的剧情图标返回末尾；识别“下一步”及“更多行动”。普通操作不经通用确认、真实世界时间推进、明确多选预核与结算气泡等仍须通过。
- 档案按人物/背包/技能/组织/世界入口切换，不混入其他类别；正文不默认堆满卡片。
- 世界意识三个子页、原话规则入口进入世界设定；实际设定待确认，跨页核对不走角色回合、修改采纳、记录撤销；旧设定与世界时钟不变。
- V034 原档组织映射仪器测试改走“人物与世界档案→组织”；实际具名核对、历史人物不可选与账本凭证断言保持原样。
- V029 导入外部JSON/原生备份保留真实系统文档选择器、确认、恢复与原始档案断言。相应背包按新分类定位。
- 新增 SceneMenuTest、ArchiveSectionsTest、阅读 UI 合同与 V2 设备 locator 契约到 CI。
- 新增 v2-*.png/xml 设备证据收集。整个流程只允许一次性 KVM 测试模拟器，禁止在实体手机或原存档执行 pm clear。

## 已完成的本机静态/离线核对
`bash -n ci/android-smoke.sh` 通过；`python -B tests/test_v2_device_contract.py` 四项（IconButton XML locator、动作风险和身份、真实合成内核礼包和档案、CI 接线）通过；3份变更的 Android instrumentation 使用 SDK35/ECJ Java 8 对 V2 编译的真实 class 验证通过。
本机没有 /dev/kvm，未运行真实 Android 仪器和 UIAutomator，不可宣称设备验收通过。必须在 GitHub Actions 的隔离 KVM 上运行后以实际日志、屏幕证据判断。没有在线 DeepSeek 调用，没有私人存档或密钥。
