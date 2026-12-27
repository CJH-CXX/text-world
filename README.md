# 文字世界 TextWorld

**你不再阅读故事，而是进入故事。**

Android 新版 0.3.0-m9（versionCode 13，Android 10+，arm64）。在「文字世界 · 新版」设置内匿名检查更新，或在 Releases 查看首次安装包。旧 `com.lumen.textworld` 与新 `com.lumen.textworld.next` 各自独立存档；请勿为更新卸载有存档的应用。

## 本次变更
- 现代阅读/改写界面与紧凑写作风格设置，保持真实已结算事实；新增明确规则的有限人物召唤，真实扣除、独立角色进入世界并继续自主活动。
- 跨应用“分享/打开方式”支持单一授权 content URI，保持预览、显式确认和新档隔离；规则配置预览尚不能直接登记规则。
- 小说连续排版、八种独立写作风格、字数/节奏/对话等阅读设置、SSE及可停止生成；简短场景行动、合理连续推进与关键决策。仅实际需要的卡片出现在正文，去掉混杂技术字段与未知稀有度，保持玩家视角。
- 修仙等题材采用相应货币显示。真实有限库存、兑换、研读、规则账本与独立NPC自主处理。没有登记的规则不会凭文字自动发奖。
- 原生备份恢复保持完整哈希和事件链检查；独立外部世界导入与自然语言解析（明确授权方可调用 DeepSeek）。支持开放交换协议 `textworld.portable-world/1`，有证据的原文、摘要和缺失章节分别保存；未知量不虚构。
- 真实本地校验预览、确认后新建独立存档。Android 保存不再依赖系统禁止的硬链接；新版按资源指纹加载真实内核，覆盖更新不清除旧世界和加密凭据。
- 改写以当前世界、章节和修订号校验，不自动更改已结算事实。安全删除保留其他世界、设置与外部备份。

## 范围与验证
418 项源码回归及实际 APK 内嵌资产测试通过。合成 [Android 真实完整验收](https://github.com/CJH-CXX/text-world/actions/runs/52158124008) 全部通过，包括旧 V027 同签升级、保留旧档、加密 Key 与偏好、真实文件导入、SEND/VIEW 分享、实际召唤、真实阅读/商城/IME/多选/文风/编辑/重启、永久删除与原始历史。未使用付费 DeepSeek；在线生成质量、各厂商设备与后台限制需实际体验。仍为 M9 Lite / WGS / ANE 基础游戏，不代表无限自由机制全部实现。安全删除不意味着外部备份或物理介质彻底擦除。

构建及测试见 [mobile_integration/README.md](mobile_integration/README.md)，开放协议见 [portable_engine/README.md](portable_engine/README.md) 与 [JSON Schema](portable_engine/schema/portable-world-1.schema.json)。不分发签名私钥、模型密钥或用户私有存档。
