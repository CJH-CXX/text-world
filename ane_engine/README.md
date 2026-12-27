# TextWorld ANE · 自适应叙事 0.1

这个包只读取已经结算的世界事件，把它们变成玩家可以阅读的段落。叙述人称、编排、模型、个人偏好和世界规则相互独立。不会代 NPC 作决定、改账本、捏造一句对白，或者把玩家对文风的反馈训练进 DeepSeek 模型。

## 立即运行
Python 3.10+，标准库，无第三方依赖。从 **TextWorld** 目录执行：
```sh
PYTHONPATH=.:lite_engine python -m ane_engine --benchmark
PYTHONPATH=.:lite_engine python -m unittest discover -s ane_engine/tests -v
python lite_engine --init urban --confirm-template --db world.db --steps 8
PYTHONPATH=.:lite_engine python -m ane_engine --world world.db --viewer a --sidecar reading.db
```
Windows PowerShell 用 `$env:PYTHONPATH=".;lite_engine"` 设置搜索路径；若包作为移动服务直接导入，所在宿主应已装配 M9/Lite。CLI 用 SQLite `mode=ro` 打开世界文件，写入的是独立的叙事库，不创建存档或启动后台进程。`lite_demo.json` 是真实 WGS 都市开局运行 8 批后，按角色 a 的读取范围产生的原始 JSON 输出，不是预置在程序里的故事。

## 供手机或服务端接入
```python
from ane_engine import Studio, Settings, ProviderError
s = Studio("reading.db")                 # 每线程各用一个连接
s.set_settings("u1", perspective="第二人称", psychology="关闭", pace="均衡")
r = s.render(w.kernel, world_id="save-uuid", player_id="u1", viewer="a",
             after=0, scene={"genre":"都市日常","scene":"初次交谈","relation":"同学"})
if r["status"]=="ok":
    print(r["text"], r["through"])      # reader 存放下一次起点；只有新事件才推进
    s.feedback("u1",r["passage_id"],"喜欢这段文风")              # 好评不等于同意收录
    s.feedback("u1",r["passage_id"],"手动改写",revision="…",approve_example=True)
print(s.preferences("u1"))              # 个人偏好/信号/待人工审核的 Skill 建议
s.close()
```
- 真实 `engine.narrative.collect` 给出经视角过滤的 M9 事件引用 E序号.序号。私密信念只取本人已结算且有证据的 `result.beliefs`（B行.结果.信念），以“判断”标明主观性，不当作世界真相。关闭心理描写会去掉信念叙述，不关闭内核的认知。少量、适中、丰富分别最多取 1、2、4 条。M9 记录不足时绝不补写内心戏。
- 默认最多取 12 件相关事实；详略、节奏改变所选事实数量和段落，不改变核内时间。低信息量的重复劳动、社交和休息优先折叠，保留被选中时点的事实，不捏造新后果。原话逐字保留，单次交往不等于爱慕。来源见每段 refs 及同一 section 的 source_index，不可跨 scope 混用 E 引用。
- 三种角色视角只读一个 actor；多视角/全局须由**可信宿主**额外授权 observer=True。多视角每人单独投递、显式分段；观察者的全局阅读权限绝不进入任何人物决策。不要把 HTTP 客户端传来的 observer、viewer 或 player_id 原样当授权。
- 两种适配方式：默认 `provider=None` 即零调用的规则事实稿；显式传 `provider(payload)->{"paragraphs":[[{"ref":"E2.1","variant":0}]]}` 是受限的 AI 编排。输入限当前视角、表达候选、所需 Skill 和非私密已审范例；只能选择来源支持的句子与断段，不能注入新文字。输出非法或服务失败显式抛 ProviderError，不伪装成联网成功。每个有效阅读视角至多请求一次，不自动重试，不在游戏回合里默认添加第二笔调用。API Key、用量和外部调度由宿主管理，不要传给本包的数据库。没有实际付费 API 测试。这个版本优先保证事实，不把有限句式宣称为自由文学润色。
- `quality` 是有依据的提示，不是文学质量打分。非报告场景多次说理、重复开头/段落、关系跳跃和篇幅等信号按上下文处理，角色原话不因禁词被改写。语义、讽刺和文学质量仍需人工审读。节奏反馈只调叙述；手动选档优先。
- `s.feedback(..., label=...,note=...,revision=...)`：喜欢/人机感/不合理/过快过慢/自定义/改写。保留原文、问题标签和改写版本。只有明确 `approve_example=True` 才进个人范例，不修改原世界。个人原文限制到同一玩家、同一存档分支、同一视角、同一事实前缀；不会发进外部编排器。跨存档仅继承风格设置、节奏信号和检索偏好，不转移任何人物知识。
- 持久化：schema.sql 为兼容 SQLite 的独立侧库初始化脚本。启用 FTS5 时中文二元切分、FTS + 标签匹配；缺少 FTS5 时退回标签。默认 4 条（预算允许时 3–5），极小字符预算可返回更少。初始 12 条项目原创、编写阶段校阅的素材涵盖 9 类，**不是 1100 条，不是玩家评级或外部专家审核**。素材结构与来源在 seeds.json 和 `ane_example`。新增素材 `s.import_example(e,owner=...)` 默认 pending；可信编辑台经 `s.review(id,True,reviewer="…")` 才能批准。不会扫描用户小说、私有聊天或其他历史数据。
- 7 个 markdown Skill 动态装配；`propose_skill(name,body,author=...,reason=...)` 只建提案；`activate_skill(name,version,reviewer=...)` 默认在临时 M9 库运行固定回归；仅通过且有明确人工编辑操作才激活。可注入团队自己的验证函数；部署请将导入、审核、激活、回滚仅授予可信编辑，禁止为玩家提供通用 SQL 或这些写管理接口。失败、激活、回滚与版本均有审计记录。旧版可 `rollback_skill(name,version,reviewer=...,reason=...)`。审核者需审读正文；自动基准只验证格式、事实及视角契约，并不证明新文风“更好”。
- 不维护重复的世界副本；M9 的 collect 需要读取事件日志。超长存档的分页索引和端到端移动性能仍需在真实设备上另测。侧库存有私人阅读与反馈，应置于私有应用目录。跨设备同步、用户身份认证、密钥保管、全局后台任务均不属于 ANE。

发布版只附合成回归。演示日志和开发过程中的历史私有数据不分发。

发布版只附合成回归。演示日志和开发过程中的历史私有数据不分发。

发布版只附合成回归。演示日志和开发过程中的历史私有数据不分发。

发布版只附合成回归。演示日志和开发过程中的历史私有数据不分发。

发布版只附合成回归。演示日志和开发过程中的历史私有数据不分发。

发布版只附合成回归。演示日志和开发过程中的历史私有数据不分发。

发布版只附合成回归。演示日志和开发过程中的历史私有数据不分发。

发布版只附合成回归。演示日志和开发过程中的历史私有数据不分发。

发布版只附合成回归。演示日志和开发过程中的历史私有数据不分发。

发布版只附合成回归。演示日志和开发过程中的历史私有数据不分发。

发布版只附合成回归。演示日志和开发过程中的历史私有数据不分发。

发布版只附合成回归。演示日志和开发过程中的历史私有数据不分发。

发布版只附合成回归。演示日志和开发过程中的历史私有数据不分发。
