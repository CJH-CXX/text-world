# ANE v4 — 有现场感的写作，保留真实游戏
## 公开资料和许可核验

本项目在 V029 仅阅读以下公开文档（GitHub main，2026-12-27 UTC）。没有运行上游代码、脚本、安装器，没有抓取小说或复制其范文。更新的七份 Skill、三份检索样例、程序与测试均重新原创；上游仅作为写作/编辑思路参考，非插件移植，不宣称效果等同上游。

| 资料 | 已核验许可 | 本项目的自主实现 |
| --- | --- | --- |
| [MAXCUK/renwei](https://github.com/MAXCUK/renwei) 的 [renwei-deai](https://github.com/MAXCUK/renwei/blob/main/skills/renwei-deai/SKILL.md)、[renwei-style](https://github.com/MAXCUK/renwei/blob/main/skills/renwei-style/SKILL.md)、[renwei-review](https://github.com/MAXCUK/renwei/blob/main/skills/renwei-review/SKILL.md) | [MIT, Copyright (c) 2026 mol](https://github.com/MAXCUK/renwei/blob/main/LICENSE) | 语境化频率提醒、原话隔离、最少编辑、可复现的统计。没有照搬对照范文、规则表、检测脚本或全局禁词，也不根据指标判断作者身份。 |
| [chanceline-max/novelist-skill](https://github.com/chanceline-max/novelist-skill) 的 [SKILL](https://github.com/chanceline-max/novelist-skill/blob/main/SKILL.md) | [MIT, Copyright (c) 2026 chanceline-max](https://github.com/chanceline-max/novelist-skill/blob/main/LICENSE) | 以真实现状、问题、选择和结果组织片段。TextWorld 的世界账本才是权威，不套写作计划，不预设主角获胜或每场强制障碍。 |
| [AlexBybye/novel_skill-CN](https://github.com/AlexBybye/novel_skill-CN) 的仓库介绍与索引 | [根 LICENSE 显示 MIT, Copyright (c) 2026 novel-coauthor-zh contributors](https://github.com/AlexBybye/novel_skill-CN/blob/main/LICENSE) | 仅参考区分候选/已接受稿与角色日常处境的通用方法；未核实其全部范例和上游衍生授权，不复用任何文本/资产。 |

## 实际运行入口

v4 在 ANE 的 SQLite 记录新版本、SHA256 指纹、安装/启用审计与旧选择。原有显式自定义或回滚不被替换；全局版本回退 `rollback_bundled_style_v4` 禁用本次三个全局原创检索例并恢复先前已验证规则，不损坏用户存档或个人反馈。应用重启不会悄悄重新启用已回退版本。

同一 `render_episode` 的真实生成请求，在当前已启用 v4 narrative_style 时增加一个有界 `editorial_brief`：
- 仅输入已许可的事实 ID，分组表达对话、已结算结果、行为过程、消息、过渡；不含 NPC 私密资料，也不是后续剧情规划。
- 最多八个参考分组、明确省略组数；完整事实原输入不减少。开场从真实可知处境进入；没有真实冲突则不给模型要求虚构危机。
- 重点是问题、人物已经说出的话和实际有无结果。试验失败不是升级，承诺不等于兑现，出现在同一个时刻不等于因果。真实原话以及系统结算仍不可更改。
- 已有核心视角、因果、篇幅、对白、隐私、SSE预检和最终引用校验不变；动态加载七项规范按当前场景选择，v4全部 Skill 合计不足2000个字符，额外编辑索引有预算剪裁。不是一次长提示模拟世界。
- 原有单次默认生成、按需显式审核设置、费用限制不变。没有新付费请求或后台自动润色。
- 可见正文旁白统计记录段数、句长中位数/离散度和可见对白占比。这些是描述性数字，不是AI检测分数。位置化质量建议仅对明显反复起句、释义连堆、空泛章尾或过齐句长提供编辑提醒，尊重正式语境及真实引语。不会因此改写已结算事实或原话。

## 验收与限制

三个实际构建的合成世界（都市拒绝、修炼研究中断、宗门入门邀约）中各结算三个批次，随后由原生替代作者根据已捕获的真实事实写出三段短场景，真实调用 `render_episode`，逐条检验：
- 请求确实含 v4 Skill 与编辑索引，所有索引引用在可见事实内；无私有测试标记。
- 每次恰一次注入 provider 调用，使用原有权限/原话/因果校验；正文明示非 canonical，世界账本完全相同。
- 原文87/90/98中文字，素材较少，因此没有强填篇幅，长度不足明确标注；这不是长篇文学质量对照或真实 DeepSeek 表现证明。
- 回滚后真实生成请求恢复 v3 且不再携带编辑索引，既有世界状态/阅读偏好保持。
- 现有 v028 分支另有独立长篇三个题材多批验收；本模块不重复声称对真实 DeepSeek 做了评测。

运行 `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=.:lite_engine:genesis_system python -m unittest discover -s ane_engine/tests -v`。

本轮独立 ANE 全回归实际 78/78 PASS，见 v029_full_regression.txt；验证时临时将已完成 V028 Lite 的目录附到 PYTHONPATH 末尾以补尚未并入隔离 V029 树的 presentation_units，待 Lite 完整合并后再执行纯 V029 整体验证。

V029 Lite 合并完成并加入迁移接续后，纯当前版本AN E全回归85/85通过，见 v029_portable_full_regression.txt 与 PORTABLE_CONTINUATION.md。
