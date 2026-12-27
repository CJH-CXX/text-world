# 文字世界 TextWorld

> 你不再阅读故事，而是进入故事。

面向 Android 的 AI 开放世界文字角色扮演游戏。基于精简 M9 世界内核，人物具备独立记忆、认知、关系和自主目标。

## 0.2.0 体验版（versionCode 3）

- 手机内嵌 Python 世界内核及 SQLite，无须电脑后台服务。
- 17 大题材、53 子题材，超简总代理与多人物运行模式。
- 可选系统面板、真实资源账本、基础 ANE 叙事与个人反馈、游戏存档。
- 离线规则模式明确标识；真实 DeepSeek 在线需要玩家自己的 API Key。
- 匿名 GitHub 检查更新，应用自动下载并逐块校验；Android 仍要求用户确认覆盖安装。

当前发布为 ARM64 Android 10+（v0.2.0 体验版），保留旧版签名。首次安装请直接下载 [完整 ARM64 APK](https://github.com/CJH-CXX/text-world/releases/download/v0.2.0-m9/TextWorld_M9_0.2.0_arm64.apk)（已匿名下载校验 SHA-256）；之后在设置中检查更新。由于上传接口单请求大小有限，仓库保存 18 个有序 APK 分块和 [更新清单](releases/latest.json)，应用可自动拼接并验证最终 SHA-256、版本、包名和签名。源码可直接 git clone 或下载 [源码 ZIP](releases/TextWorld_M9_0.2.0_src.zip)。

## 构建和测试

见 [移动端构建说明](mobile_integration/README.md)。公开构建要求自行设置签名密钥，不能使用维护者的私钥。源包解压后 38 项核心回归通过；APK 内层依赖和 5 项回归通过；替代模型决策/叙事回放通过。**真实 DeepSeek API、用户手机上的完整 UI 需要联调。** 尚不宣称完整实现原始 M0–M6 全部需求。

项目源码公开，项目许可证待维护者明确选择；第三方运行库保留对应归属声明和许可证（见 mobile_integration/notices）。仓库不包含维护者签名私钥、私人存档、实验会话记录或 API 密钥。
