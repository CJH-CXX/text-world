# V027 书架与永久删除（实际原生 Android）

- 书架以紧凑列表显示准确本机世界标题、题材、运行模式、当前状态；右侧三点与长按均可管理。
- 底部操作面板沿用应用主题，不再用老式全屏卡片堆按钮。重命名、导出、移入回收站、永久删除为独立动作。
- 回收站默认收起；恢复不改变世界事实。旧档只读流程仍保留。
- 永久删除两次显式确认：第一步查看范围；第二步展示后端返回的准确世界编号、标题、有效期及不可恢复提示。单世界 48 hex token，不能乱配其他世界。
- 只有后端同 ID、状态 deleted、deleted=true 的有效回执才显示成功。pending_cleanup 代表先前已明确授权删除、世界不可再打开但仍有文件待清理；重新获取专属 token，再显式确认重试。没有任何批量删除、后台自行重试或界面假删除。
- 在行动、模型、备份文件选择和 APK 下载/校验进行时禁止发起永久删除。现有 SAF 备份只导出指定世界；不会自动清理用户导出的外部文件。
- Android native StoryFlow.LogBook 存于固定私有数据库 story-transcript.db，确认工作线程先 close SQLiteOpenHelper，然后 Python tombstone 事务严格按 world ID 清理世界 ledger、关联状态、原生剧情表（支持历史 schema v1/v2 与 v3 cards）。只清本世界、其专属数据，保留其他世界、API账单、全局偏好、密钥和已导出备份。不把逻辑删除声称为设备级法证不可恢复擦除。
- 活动界面仅在已关闭、归档或收到有效 tombstone 状态时丢弃目标阅读视图；不影响其他世界的阅读记录。

## 已执行检查

- V027 合并源码（非独立示意件），完整 Java/Android API35 ECJ 编译通过，普通警告 16，没有编译错误。
- V026 ChoiceSheet 真机失败修正精确同步；V026 当前 IME 三方法修复精确同步，等待移动负责人 KVM 验证。
- Python backend 删除回归（负责后端的独立代理实测）8 项通过：两个合成世界隔离、确认/拒绝、崩溃待清理、版本 v1/v2/v3 原生阅读记录、真实 SQLite触发器阻塞/解除等。

## Android 实际端到端 QA

`tests/v027_shelf_device_flow.py` 仅在干净、隔离、合成 AOSP Android QA emulator 上运行，必须是 QA flag 与 emulator serial + userdebug/eng + root。它在 UI 中自行创建两个 fixture 世界，验证重命名、软归档/恢复、回收站折叠、取消两级确认、真实 DB 故障导致 pending、重启后再次确认、精确目标 ledger 和 native transcript 逐行删除、未选世界每行不变。测试只修改脚本自己刚创建的两份合成世界，并拒绝在存在其它记录时注入故障。需要独立清洁 QA 安装，不在现有真实用户设备上运行；绝不因此添加生产调试接口。仍需 KVM 实际执行，不能把语法、编译或 host SQLite 测试描述为手机通过。
