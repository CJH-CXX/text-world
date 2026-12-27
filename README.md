# 文字世界 TextWorld

**你不再阅读故事，而是进入故事。**

Android 新版 0.2.9-m9（versionCode 12，Android 10+，arm64）。在「文字世界 · 新版」设置内匿名检查更新，或在 Releases 查看首次安装包。旧 `com.lumen.textworld` 与新 `com.lumen.textworld.next` 各自独立存档；请勿为更新卸载有存档的应用。

## 本次变更
- 小说连续排版、八种独立写作风格、字数/节奏/对话等阅读设置、SSE及可停止生成；简短场景行动、合理连续推进与关键决策。仅实际需要的卡片出现在正文，去掉混杂技术字段与未知稀有度，保持玩家视角。
- 修仙等题材采用相应货币显示。真实有限库存、兑换、研读、规则账本与独立NPC自主处理。没有登记的规则不会凭文字自动发奖。
- 原生备份恢复保持完整哈希和事件链检查；独立外部世界导入与自然语言解析（明确授权方可调用 DeepSeek）。支持开放交换协议 `textworld.portable-world/1`，有证据的原文、摘要和缺失章节分别保存；未知量不虚构。
- 真实本地校验预览、确认后新建独立存档。Android 保存不再依赖系统禁止的硬链接；新版按资源指纹加载真实内核，覆盖更新不清除旧世界和加密凭据。
- 改写以当前世界、章节和修订号校验，不自动更改已结算事实。安全删除保留其他世界、设置与外部备份。

## 范围与验证
395 项源码回归及实际 APK 内嵌资产测试通过，包含 Android 硬链接拒绝时的原子保存与故障恢复。合成数据的 [Android 真实设备验收](https://github.com/CJH-CXX/text-world/actions/runs/52154596284) 全部通过：V027 同签覆盖更新保留旧账本、加密凭据和偏好，加载新版内核；系统 Downloads 选择原生及外部 JSON 后真实授权、校验预览并创建独立存档。此前核心互动、SSE/JNI、书架、读取主题等组实际通过。未使用付费 DeepSeek；在线生成质量、各厂商设备与后台限制需实际体验。仍为 M9 Lite / WGS / ANE 基础游戏，不代表无限自由机制全部实现。安全删除不意味着外部备份或物理介质彻底擦除。

构建及测试见 [mobile_integration/README.md](mobile_integration/README.md)，开放协议见 [portable_engine/README.md](portable_engine/README.md) 与 [JSON Schema](portable_engine/schema/portable-world-1.schema.json)。不分发签名私钥、模型密钥或用户私有存档。
