# TextWorld · 创世、专属系统与动态面板（v1）

仅依赖项目已有的 M9 Lite + Python 标准库。新模块没有付费模型调用，不依赖 Codex。不是新的模拟内核，也不把 AI 输出变成可执行代码。

## 从开局到兑换
从 TextWorld 项目根启动，设 PYTHONPATH 为当前目录和 lite_engine（Windows 使用分号分隔）。
```python
from lite import LiteWorld
from genesis_system import propose,validate,initialize,panels,system_command
w = LiteWorld("my-new-world.sqlite", offline=True)
manifest = propose("林岫来到山门；未有人答应拜师。", {
    "title":"溪原学堂","family":"东方仙侠","subgenre":"宗门收徒",
    "character":{"name":"林岫","age":16,"identity":"宗主","personality":"谨慎"},
    "difficulty":"真实","entry":"原住民","system":True,"tags":["成长","群像"]
})
checks = validate(manifest)        # UI 应先展示草案、用户原始字段、补全及待实现规则
assert checks["ok"]
initialize(w,manifest,confirmed=True)  # 只能新建空存档；不能覆盖历史
rev = panels(w,"a")["revision"]
turn = w.player_turn("a",{"kind":"civ_harvest","resource":"water","amount":1},rev)
receipt = system_command(w,"a","first-local-request",turn["revision"],"claim","first_water")
purchase = system_command(w,"a","next-local-request",receipt["revision"],"buy","ration")
print(purchase["player_delta"])  # {'tw_merit': -2, 'food': 1}
print(panels(w,"a"))
w.close()
```
如已有旧 M9/Lite DB，没有 TextWorld 创世元数据，原内核可继续加载它；此模块不会擅自修改它，也不为旧档猜测“有系统”。连接层须使用会话中已授权的角色 ID，不能从请求参数信任 actor。演示中 a 只是长久绑定该世界的创建者角色，并非世界中心。

## 创世协议与题材
- 数据目录含17个一级分类、53个二级题材。可新增家庭/题材而不改控制流。每一项都能生成、校验、确认以及推进真实 M9 批次。都市/修仙/未来复用原 WGS；其他类复用经济、空间、时间、人物行为和知识规则，使用该类别不同的地点、职业及工作。绝非已实现53套玩法。
- 自然语言原文、SHA-256、初始设定来源、带出处的角色字段、四级约束、未实现规则保存在追加式根事件；原文与其他角色背景不会整体广播到 NPC 封包。角色档案只影响本人人设；天赋描述不是执行授权。离线模板须明确确认，不能假称理解了全部原文。原 M9 JSON/TXT/MD/YAML 导入接口保留（YAML 需可选依赖）。
- 魂穿继承起点人物身份；身穿保留自填身体背景，无职业输入时使用“外来者”；穿书必须提供 book_memory，这一记忆仅入玩家观察列表且标为未证实；重生需提供 rebirth_at，定为新档时间原点而不是倒改历史；原住民用档案身份/位置；随机穿越在可用条件内抽取并保存随机种子。真实/普通均无主角保护；休闲/残酷分别调整各地初始物资为 1.5/0.5 倍，结构化导入优先，不任意重写库存。姓名等可手填或有种子随机。
- 用户设定或生成的硬规则只要尚无程序执行就保留为 pending，标记为已执行但内核无对应实现会拒绝。已有小说续写须提供 M9 WGS 要求的已确认结构化历史及最新状态，不会从原文脑补。
- 开局候选修改统一在确认前完成；本接口不沿用原 WGS 生成后未经用户修改的其他候选副本，以免点击候选回退用户输入。

## 账本和权限
- 不增设平行游戏币数据库。12贡献点来自开局明确标注的地点储备；奖励把4点从库移给玩家。商城食物/水直接从同一地点真实有限库存移出，扣除的贡献点回库；供给不足、在途或不在补给站皆拒绝。食水与该处环境共享储备，不凭空生成。
- 当前委托为“本人实际完成过取水”。读取所有已提交批次中本人的 accepted 取水动作 ID，不信客户端上传证明、NPC 的动作或“计划”。一世界一人一笔奖励。菜单展示能否领取，服务器再次核验。两个请求并发不会重复发放或扣费。
- 仅通过受限适配器执行 claim/buy，参数白名单；SQLite BEGIN IMMEDIATE 内复核版本、余额、库存、身份和核验资源守恒，使用原 Kernel.append 写其已支持的 civ_upgrade 事件（含 txid、动作、证据、对等增减）。调用重复时相同请求返回原始收据、更换内容则拒绝。原 M9 replay/verify/import_save/fork 可读；每次追加均不更改旧日志。创世 root + 已验证初始队列在原 Kernel.init 的单事务内写入（根元数据不入其他 NPC 封包）。
- 无需 Key 的规则演示不会显示在线成功。单/多代理模式不复刻或替代。改模式不会改变本层的绑定、奖励或账本。API 密钥不入上述配置或存档。

## 安全组件与示例边界
- panels() 只输出白名单组件 ID 与 JSON，宿主应使用 textContent/原生文本，不执行标签或拼接 HTML。包括时间地点、身份、档案、资产、需要进度、背包、已实际交往、在场或入会组织、当地岗位；角色只见自己与观测范围内的信息，不显示 NPC 好感数值、心理或隐性目的。
- **凡人修仙（无系统）**：有药材、知识、工作和真实需要；不显示虚构灵力/境界数值。修为、灵窍、功法、灵石货币和神识范围等专属规则未接，不伪称可运行。
- **宗门收徒（有系统）**：开局是只有创立者的候选组织；人物自己经真实 civ_join/civ_leave 决定加入/退出。系统菜单只有绑定者可见，不改变 NPC 的内心或决策。气运、设施等级、召唤、抽卡、长老任命或自动拜师未实现；不能通过商店购买别人的意志。
- **都市穿书（无系统）**：校园/职场身份、有限资产、实际交往/工作、时间地点；穿书记忆与其他人的主观认知隔离。不显示无依据的喜欢程度。学业分数、完整职业阶梯未实现。
- 静态基础角色字段展示创世定义，不表示剧情推进时已自动生成新能力。单位、事件证据和真实内核功能优先，复杂内容留作待扩展。不能从这些测试推断在线文学质量、APK 真机安装或付费接入成功。

发布版只附合成回归。演示日志和开发过程中的历史私有数据不分发。

发布版只附合成回归。演示日志和开发过程中的历史私有数据不分发。

发布版只附合成回归。演示日志和开发过程中的历史私有数据不分发。

## V0.2.3 纯本地随机配置和玩家可知开篇事实
此功能不请求模型、不创建数据库、不推进世界，只生成可编辑候选。题材 17 类、53 子题材均支持；也支持已扩展分类的泛用候选。手填输入默认保留，单项按钮明确指定目标，全部填充与重新抽取区分。选中的题材不因“全随机角色”而被悄悄替换；显式重抽分类时，若旧子题材不兼容才补抽子题材，并在 changed 中列出。

    from genesis_system import randomize,propose,validate
    editable = {"family":"科幻","subgenre":"科技发展","character":{"age":24,"name":"叶舟","gender":"男"}}
    result = randomize(editable, ["appearance"], overwrite=True, seed=8)
    filled = randomize(result["config"], ["all"], source="雨港初冬。", overwrite=False)
    draft = propose(filled["source"],filled["config"])
    assert validate(draft)["ok"]

可随机字段：family/subgenre/title、name/gender/age/appearance/personality/background/identity/talents/abilities/extra、entry/book_memory/rebirth_at、difficulty/tags/system/source。返回 config、source、changed、warnings、seed；config.randomized_values 是仅供来源识别的字典，用户编辑后的不同值自动标为 user。未修改的随机角色值保留 system_assumption 来源。年龄和身份配合常识范围，手填特殊年龄或身份不被系统改写且给出警告，随机能力描述不能获得内核实际技能/权限；外貌与性格亦为候选，只有后续结构化编译与已实现规则才会影响实际状态。
 
穿书/重生入口支持配套记忆或时间单项随机，选到该入口且配套空白时补足候选，优先保留作者手填；不可把候选记忆当成已经验证的现实知识。难度仍按初始资源规则变化。标签是多选字符串数组（随机2–4个典型标签，有系统可额外选系统），手动列表据实保存。除显式系统开关外，标签只进入创作倾向，不向人物施加强制剧情、关系或结局。
 
初始叙事新接口 initial_facts(manifest, actor=None) 是编译前的视角筛选候选；initial_facts_from_runtime(root, actor=None, initial_observations=()) 只读取已经确认的根记录及可信宿主提供的该角色真实初始观察。返回 tw.opening.facts/1 的 I 系列事实与来源摘要，不读取他人的背景、秘密、私有信念或未来事件；初始历史和矛盾只按 known_to（知情范围）过滤。开篇事实是生成文学开头的素材输入，本模块不声称自动文学质量或执行未实现世界规则。禁止向角色端提供作者完整 review_summary。
 
新增随机和开篇事实回归7项，合计30项：53题材/6入口、性别年龄身份约束、单项与全随机、用户修改后的 provenance、多标签真内核保存及化为非强制创作倾向、能力非法动作拒绝、历史隐私/未来观察过滤；全部为本地真实校验和内核运行，没有付费接口。

发布版只附合成回归。演示日志和开发过程中的历史私有数据不分发。

发布版只附合成回归。演示日志和开发过程中的历史私有数据不分发。

## V0.2.5 系统绑定、一次性礼包与真实分阶段主线
 
宗门收徒 + 已确认身份为宗主/掌门/创立者时，离线新世界不再让宗主从通用杂役场景开局。实际空间根包含“宗门议事厅”、新山门及与药田/坊市的可达路径；真实 M9 groups 注册初建宗门，玩家拥有 founder 角色，只有该角色为初始创立成员，不凭叙事添加弟子。用户明确选择普通弟子、商贩等非创立身份时保留，不自动晋升。采用模型构建时，已经选择宗主身份的开局候选必须真正定义位于起点、玩家为 founder 的唯一 religious 组织，否则不初始化，不凭空承诺。已有作者世界/旧存档不重写。

系统开关开启才有专属卡片。新档在原 textworld.system 三字段 enabled/owner/station 外有 generation=2、quest_profile（common/sect_founder）、quest_group（common=null；sect_founder 为开局真实宗门 ID）。固定贡献总储备仍是12点，旧档只有原三字段则保留旧版取水委托，不升级、不补发礼包。事件继续兼容原 M9 civ_upgrade、tw.receipt/1，不更改单据结构。

- 新手礼包 starter：一次性2点贡献；通用世界从创世的真实补给站根库存预定最多食物1、清水1，宗门最多食物2、清水2、药草2。宗门新离线草案明确分配开局有限药草储备4作为初始物资（不改导入世界）；已领才真正增加玩家库存并扣减储备。若领取时储备已被正常环境补给耗尽，显示不足且不生成资源。礼物不是预设功法、修为、法宝。
- 宗门主线 sect_supply → sect_recruit → sect_reserve：先以实际 M9 civ_deposit 存普通资源入本人宗门；第二阶段仅初始非成员 NPC 实际提交 accepted civ_join 且当前仍是成员后计完成；第三阶段至少两笔真实入库且当前宗门普通物资至少三单位。三阶段分别2点，后置领取须前置领取成功。已经发生的事实可作为进度，系统不能强制 NPC 接受问候、邀请或拜师。“取水”仅是可选备用委托，4点不变，非宗主主线。全部奖项合计不超过12点。
- 通用世界 common_work、common_contact：可执行的真实岗位劳动与实际交往，依顺序分别3点；新手2点、可选取水4点，合计12。交谈本身不代表别人喜欢、答应或完成任务。
- 领取、兑换继续原 system_command(w, actor, request_id, expected_revision, operation, item, quantity=1)。重复 request_id 同命令返回旧回执，另 request_id 重复领取拒绝；仅绑定角色可领，须实际到起始站；校验 revision、资源余额、因果与守恒，SQLite 即时事务内追加原回执并验证账本。不新增“假结算”事件，也未实现抽卡、功法、神识或修炼数值。

聊天/系统页接口：
 
    from genesis_system import system_cards
    state = system_cards(w, "a", after=0)
    # state: {"schema":"tw.system.cards/1","revision":n,"cards":[...],"events":[...]}
    # card: id/kind/title/text/status/available/item/operation/rewards/progress/seq/claimed/reward_text
    # events: 真实绑定、当前已解锁任务/进度、已提交 receipt；after 是日志 revision。
    # read 只派生界面数据，绝不分配奖励；available 为真时按钮仍须重核 revision。
 
卡片同时出现在动态 panels 的 system.tasks 中。文学叙事只负责可知的开篇事实，不能将待领取礼包写成已领，也不能把普通交谈解释为纳新成功。

验证：原30 + 新6 项真实测试全部通过，包含实际宗主地点和组织、真实领取/库存转移、重复和越权拒绝、有限储备耗尽后失败、NPC 独立的合法加入响应与三段真实因果结算、旧档行为、模型创世宗主候选一致性、开篇知情范围。测试中的 NPC 加入是显式本地协议测试响应，非生产中的强制人物控制；未调用实际付费模型。

发布版只附合成回归。演示日志和开发过程中的历史私有数据不分发。

发布版只附合成回归。演示日志和开发过程中的历史私有数据不分发。

发布版只附合成回归。演示日志和开发过程中的历史私有数据不分发。

发布版只附合成回归。演示日志和开发过程中的历史私有数据不分发。

发布版只附合成回归。演示日志和开发过程中的历史私有数据不分发。

发布版只附合成回归。演示日志和开发过程中的历史私有数据不分发。

发布版只附合成回归。演示日志和开发过程中的历史私有数据不分发。

发布版只附合成回归。演示日志和开发过程中的历史私有数据不分发。
