# 文字世界 TextWorld

> 你不再阅读故事，而是进入故事。

面向 Android 的 AI 开放世界文字角色扮演游戏；人物保留独立认知、记忆、关系与自主目标，世界不会只围绕玩家运行。

## V0.2.2 独立新版（versionCode 5）

- 聊天式剧情互动，当前可执行行动、自由输入与历史回看，恢复上次离开的世界；侧栏新建、切换世界。
- 有系统世界显示独立系统页面，没有系统则自动隐藏。
- 世界意识：同一个 DeepSeek Key 的只读状态询问及策略聊天，不自动执行行动或改变世界。
- 金额预算以已核实的价格和实际 Token 分类用量估算；取消默认次数硬上限，0 元表示不限额。
- DeepSeek Key 通过设备密钥库加密保存，可选择关闭并清除。
- 世界事件增量验证与内存缓存，保持原有因果、安全规则；存档备份通过系统文件选择器导入/导出，导入不覆盖已有世界。
- ANE 事实叙事/可选小说润色，丰富叙事仍在迭代。

### 安装和更新

新版 Android 包名为 `com.lumen.textworld.next`，应用名称「文字世界 · 新版」，ARM64 Android 10+。与旧版并行安装，旧版及其存档不会被删除。旧版没有导出入口，现有旧存档不能自动导入新版。

首次安装从 [GitHub Releases](https://github.com/CJH-CXX/text-world/releases) 下载 **V0.2.2 完整 APK**，新版以后使用 [独立匿名更新清单](releases-next/latest.json)。用户在 App 内发起下载并由 Android 确认安装，无需 GitHub Token。旧版 V0.2.1 的 [发行包](https://github.com/CJH-CXX/text-world/releases/tag/v0.2.1-m9) 与 [旧更新清单](releases/latest.json) 仍保留，不会给旧版推送不兼容的 APK。

[新版源代码 ZIP](releases-next/TextWorld_M9_0.2.2_src.zip) · [移动端构建说明](mobile_integration/README.md)

### 验证边界

新版 114 项源码测试、39 项 APK 嵌入代码测试，以及签名、匿名发布格式和分块校验通过。真实 DeepSeek API、V0.2.2 Android 全流程模拟器与用户手机实测仍待验收。性能数字来自云端手机 Python 宿主对比，不代表手机实测。当前仍为体验开发版，不声称全部原始 M0–M6 要求完成。

项目源码公开，项目许可证待维护者明确选择；第三方运行库遵守对应许可证。源码仓库不包含正式签名私钥、密码或任何个人存档。
