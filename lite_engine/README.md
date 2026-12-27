# TextWorld M9 Lite · 双模式世界内核
从指定原始 M9 实际抽取九个核心模块（不是新造一个文字聊天机器人）：WGS、ACWK、文明/资源/知识/组织/交易/创新、空间、认知、社交、私有记忆、事实叙事，并保留原 runtime 规则代理。移除研究型 Web Studio、服务器依赖、实验台、图片和不需要的旧执行层；Python 3.10+ 标准库即可运行，YAML 导入为可选 PyYAML 依赖。原项目不变。没有默认调用付费模型。

## 两个运行模式
- **超简 ultra**：同一时点所有到期 NPC 私有封包一次提交给同一 DeepSeek 总控制器（含明确角色分区、每人独立行动和本地权限校验），不创建 NPC 子代理；非人物事件批次可以零调用。一次调用返回多个独立意图，不在模型输出中直接改事实。标准协议错误则中止本批，不静默补剧情。离线模式是真实规则运行，0 API 请求。
- **较简 multi**：每个重要/唤醒 NPC 使用同一个 API key 的独立无状态请求、只收自身私有封包，并发最多四个。唤醒依据自身新记忆、内部驱动力及周期性独立目标反思，不依赖主角距离；睡眠/移动/其余后台行为由原生规则代理执行。角色自行决定，内核同一快照统一结算。
- 两模式共享原 M9 SQLite 事件账本、因果检查、校验哈希及资源守恒，安全回合间切换无需重新开世界。不围绕玩家运行：即使玩家只等待，非玩家也会生产、交易、进食、获取资源、社交并发展自己的目标。没有人类参与时调用 step 即可推进。
- 超简模式的一次模型调用无法提供多代理级的上下文安全：模型看见该批每个人的隔离封包，程序能拒绝非法证据、目标和动作，却无法自动证明模型没有用另一封包内语义信息影响自己的合法决策。需要强信息隔离时选择 multi；超简不宣传等价真实模式。

## 命令行入口
从本目录执行：
```sh
python . --db world.db --init urban --confirm-template --mode ultra --steps 8
python . --db world.db --mode multi --steps 8
python . --db world.db --actor a --steps 2
python . --db copy.db --import-save old-m9.db --steps 0
```
默认离线真实规则，三个 WGS 候选题材 urban/cultivation/future；初始化须明确确认候选（非原文理解）。使用 DeepSeek 的时候通过环境变量 DEEPSEEK_API_KEY 输入唯一密钥，启动命令加 `--online`；默认模型 deepseek-flash，固定官方 endpoint；Key 仅在进程内存，不进入存档或日志。API 成功必须实际收到合法响应，当前未用真实付费 key 联调。没有 key 时 online 模式报错。
PowerShell: `$env:DEEPSEEK_API_KEY = '你的密钥'`（建议通过安全输入方式设置环境变量，不写入代码或历史）；之后 `python . --db world.db --online --mode multi --steps 1`。不同模式同一 key。

## 移动端后续适配接口
本模块是可独立启动的 Python 内核/adapter，**未嵌入现有 APK**。UI 或服务层应持有一个 LiteWorld，串行提交写操作，维护 revision；权限由服务端绑定登录玩家与 actor ID，禁止前端任意改 actor。不要直接向玩家公开 step 的全局观测报告。
```python
from lite import LiteWorld, DeepSeek, genesis
import os
# 只选择一种：明确离线，或实际在线
w = LiteWorld("world.db", offline=True, mode="ultra")
# w = LiteWorld("world.db", DeepSeek(os.environ["DEEPSEEK_API_KEY"]), mode="ultra")
# 新存档才 initialize；现有存档直接继续
manifest = genesis.build("都市创业故事", genre="urban")
w.initialize(manifest, confirmed=True)  # 可先编辑 manifest、genesis.validate
rev = len(w.kernel.records())
# 玩家自由操作以结构化合法意图表达，不强制预设剧情或 NPC 服从。
turn = w.player_turn("a", {"kind":"say","targets":["b"],"text":"今早需要帮忙吗？"}, rev)
# 玩家接收私有 packet、自己的结果、按权限过滤的章正文，不含全局结果。
rev = turn["revision"]
turn = w.player_turn("a", {"kind":"wait"}, rev)
w.set_mode("multi")
w.step()  # 无人干预推进全世界，观察者后台报告，所有人物自主决策
print(w.story(actor="a")["text"])
w.close()
```
- `w.view(actor)`：私有人物上下文；`w.player_turn(actor, action, expected_revision)`：玩家动作+NPC 同批冻结结算，拒绝过时 revision；`w.step()`：无人干预推进（含原玩家角色）；`w.story(actor=...)`：限知事实叙事；`w.story()`：仅管理员/观察者使用；`w.set_mode()`：仅回合完成后切换。
- 自然语言动作到结构化意图的解析及独立文学润色仍属下一层，当前不宣称任何任意文字动作均可执行；支持 say 的自由文本和 M9 完整确定性行为契约。
- `game_system.enabled: bool` 建议作为 WGS 独立兼容扩展元数据，由创世时用户选择；前端只在 true 时展示系统面板。该元数据不允许成为玩家自带剧本或 NPC 中央控制逻辑。系统商店/任务/奖励须后续增加明确的受限动作、真实资源扣费、事务结算与验证；未实现的商城不展示。普通世界默认 false。
- M9 `*.db` 可通过 `w.import_save(path)` 复制现有记录及哈希和验证，源数据库只读，不覆盖原档。原独立作者清单/章节 JSON 档案需另存，不随 DB 自动迁移。新增模式存于 lite_settings 表，不进入原日志或私有封包。
- 叙事是内核提交事件产生的规则事实文本（含合法视角与事件引用），不声称成熟文学。若用户要求更漂亮正文，可后续从已结算事件另行润色，不允许叙事修改真实世界。超简严格保证一次调用，不在同回合额外请求文学模型。
- 多人大型批次可能超过模型输出预算；返回不完整会明确失败且世界不写入，后续可通过配置和事件分流扩展。当前未部署网络服务，尚未做移动安全存储、按模型价格/预算限制及自然语言行为解析。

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
