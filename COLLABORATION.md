# TextWorld V2.0 — 协作开发交接（进行中）
基线：V0.3.4-m9 已通过 Android CI（dev/v0.3.4，e22890b5aea03c0d7df90475e6a696e2ec786f2b），源码 SHA256 4febb7a0f759915bb025166e3493eb8cbe6998ebf4aece48938d5d2a2d483b18。
6.3 第一轮本地提交 225c2b5：纯图标底栏、大点击区、无系统世界双入口、读屏标签、原有切换/IME/返回逻辑保留。
此包为第二轮工作树快照（含第一轮，未宣称正式发行）。第二轮：
- 剧情“读小说”布局，减少卡片与重复入口、默认高价值选项，日常活动收起；保留真实原始行动编号、冲突校验、自由输入与停止。
- 世界意识：自由讨论、世界设定、变更记录三页；独立草稿、提案修改/采纳/替换/回退/放弃；已结算历史保护。
- 普通故事模式托管日常生理需求，生存模式主动启用；已有存档维持旧计算语义，支持离线重放。
- 档案分类开始整理；P1/P2 仍需完整验收，暂无正式签名 APK。
## 实际验证
6.3 本地日志：Android SDK35 ECJ 55 个 Java 源、D8、资源链接 PASS；Robolectric 实际 Activity 模拟（暖色三图标、浅色双图标，临时 SQLite + actual Python dispatcher），作者设定生命周期及草稿隔离通过；mobile 201/201、Lite 131/131。第一次测试发现的失败已修复并复跑通过。打包时另行复跑 test_v2_coauthor + test_v2_daily，7/7。
限制：模拟界面不等于用户实际手机、JNI/付费 DeepSeek 在线质量或全量新版本 Android KVM；尚未全量测试新包，也未签名或发布。不要直接覆盖正式更新通道。
## 如何协作
从本分支拉取源码、各自新建分支提交 PR；先运行 mobile_integration/tests 和 lite_engine/tests；根据 mobile_integration/README.md 配置 Android SDK/编译依赖。正式发布前完成真实 Android 设备测试、原生/Portable 跨版本重放、实际签名/版本及全 APK hash 核对。仓库不含签名私钥、API Key、真实用户存档或本机临时数据。
