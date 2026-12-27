# 文字世界 TextWorld

> 你不再阅读故事，而是进入故事。

面向 Android 的 AI 开放世界文字角色扮演游戏。基于精简 M9 世界内核，人物具备独立记忆、认知、关系和自主目标。

## V0.2.1 体验版（versionCode 4）

- 手机内嵌 Python 世界内核与 SQLite，无须电脑后台服务。
- 17 大题材、53 子题材；超简总代理与按需唤醒的多人物模式。
- AI 结构化世界提案：预览并确认后才创建存档，地理、人物、组织、资源及历史锚点经过校验。
- 自由行动解析：提议可合法执行的当下行动，玩家选定后才真实结算，不提前执行后续计划。
- 可选系统面板、真实资源账本，系统贡献点仅在奖励和商城交易中结算。
- ANE 小说润色：基于已结算事实，可选调用模型；未经核验的内容回退事实稿。
- 离线规则模式明确标识；真实 DeepSeek 在线需要玩家自己的 API Key。
- 匿名 GitHub 应用内更新，自动下载、组装、校验；Android 仍要求用户确认覆盖安装。

当前发行版适配 ARM64 Android 10+，使用原有签名。首次安装可从 [GitHub Releases](https://github.com/CJH-CXX/text-world/releases) 下载完整 APK；已安装 V0.2.0 的玩家直接进入设置检查更新，无需私人令牌。公开仓库保留 [旧版本](https://github.com/CJH-CXX/text-world/releases/tag/v0.2.0-m9)，新版本 [更新清单](releases/latest.json) 和 [公开源码 ZIP](releases/TextWorld_M9_0.2.1_src.zip) 支持重复下载。

## 构建和测试

见 [移动端构建说明](mobile_integration/README.md)。公开构建自行设置签名密钥，不能使用维护者的私钥。V0.2.1 公开源码 ZIP 解压后 78 项回归通过；APK 内层回归、实际替代模型创世/行动/文学改写与 Android 原生运行时闭环验证通过。真实 DeepSeek API、完整 Android Activity 与用户手机联调仍需验收；不宣称完整实现原始 M0–M6 全部需求。

项目源码公开，项目许可证待维护者明确选择；第三方运行库保留对应归属声明和许可证（见 mobile_integration/notices）。仓库不包含维护者签名私钥、私人存档、实验会话记录或 API 密钥。
