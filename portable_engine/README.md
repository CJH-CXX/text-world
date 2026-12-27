# TextWorld portable-world/1（V029，数据协议，不是可执行游戏程序）

## 识别与版本迁移

| 输入 | 识别 | 安全行为 |
| --- | --- | --- |
| TextWorld 原生事件备份 | format=textworld.world.backup | 保留原生哈希、事件链、逐事件重放校验。即使有损坏、版本不支持，也不能改走宽松外部路径。 |
| 标准可携带世界 | schema=textworld.portable-world/1 | 结构、引用、原始来源、领域初始账本严格本机核对。独立作者格式不要求手填原生 SHA；导入器生成来源收据。已提供原始来源时不得用自算哈希掩盖篡改。 |
| 外部结构化档案 | schema_version 1.0/1 或满足识别字段的无版本JSON | 向 portable-world/1 迁移。原始文本和完整JSON对象留存，未知/未建模字段保持原状。其他版本明确拒绝，不以随机开篇代替。 |
| 自然语言 TXT/MD | 明确文本文件 | 读取、原始全文保留，结构化关键事实不足则本机预览阻止确认。需补充明确结构化事实或用户选择独立的AI语义提取流程；不得默认模型调用或虚构世界。 |

严格 UTF-8、拒重复键、非法数值/控制项、超限深度/字段数与不支持格式。输入上限16MiB；单原始世界设定上限2,000,000字，超过需保存源并拆分。真实世界必须有明确标题（M9存档≤80字）、玩家姓名和当前地点。日期、章节、其他人物位置、精确数量等不确定项保留null/状态。导入是新增世界，不覆盖任何现有存档。来源SHA核验完整性，不表示签名认证或证明小说情节真实。

## 正式标准及字段释义

见 `schema/portable-world-1.schema.json`（JSON Schema Draft 2020-12），以及纯合成 `examples/synthetic_external_world.json`、`synthetic_portable_world_v1.json`、`synthetic_domain_config_world.json`。正式规范对象顶层字段固定；自由内容仅在原始资料、属性和 extensions 内，不是运行指令。

| 模块 | 内容／限制 |
| --- | --- |
| schema / metadata | 版本、世界标题、原来源格式/字节数/实际UTF-8 SHA256及规范JSON SHA256。来源完整文本与对象由extensions保留。运行后真实导出的新当前快照必须 metadata.provenance=runtime_export，原始来源仅作历史。 |
| world / timeline | 原世界设定与明确章节/标题/日期锚点；章节号不等于已提供原文数量。 |
| player / characters | 玩家固定a，具名NPC稳定ID（原唯一合法ID或确定性派生），自己的实际角色属性、位置/来源；未提供姓名不生造人物。角色属性记录不等于内核动作权限。 |
| relationships | 明确的关系方向、文本与来源；只有原档已给出的确切数值关系才映射M9数值，不把好感语言或忠诚度换算成自造数字。 |
| organizations / locations | 已声明名称、人数统计、实际具名成员、设施以及明确所在地和路线。聚合人数不能替代名单。未确认路径不存在；其他未知位置用非地理且不可达的内核隔离占位，不当真实地点。明确当前对话粒度不同但双方在场有源证据时，仅统一对话场景，原地点报告仍完整保留。 |
| rules / systems | 原文规则/叙事倾向仅资料或待实现，不自动作为可执行机制。系统所有者绑定a；领域货币独立真实账本。 |
| resources / inventory | 每项quantity + quantity_state: known/unknown/last_reported/conflict，实际有限整数才可作为消耗量；null永远不是0。预留赠礼数量与标志不被消耗，不推断物品单位、隐瞒最近报告来源。 |
| historical_archive | kind, entries[] 与覆盖；每行 chapter/title/date 可空，kind=original/summary_only/missing/unknown。原文或摘要分别保存；章节缺失明示，未确认覆盖不能算缺失数字。known_to 仅明确知情角色，不把全知原文送入NPC。 |
| current_state / pending_events | 确认截止章节、当前日期、真实地点、同场人物及续写节点。待选/开放线索必须 status=pending_not_executed，迁移不会执行选项。 |
| narrative_preferences / extensions | 叙事阅读偏好、历史、原始所有JSON字段、来源字节、未实现/缺失/冲突原因；绝不把 raw source、未授权信息、模型/源附带指令混入角色私有包。 |

### 原始可见章节证据追加

`merge_archive(portable, archive)` 接受经用户授权的 `textworld.private.original_conversation_archive/1` JSON。验证它绑定当前来源快照的真实字节SHA、原摘要完整一致、原始逐字消息哈希和字符偏移、实际章节标题编号、文本切片非重叠/顺序、阅读版只移除明确 U+E200…U+E201 内联富媒体标记、后期复写排除及明确章节缺失列表。原始完整证据和SHA保留在私有extensions；读取版独立列原文章节，原有摘要不改、不与原文混计。被省略图片/交互卡等不伪造；完整可见文本不等于完整富媒体。后期推进真实新记录与来源历史仍区分。

## 真实有限领域规则（可选）

默认 `TW-domain-1`，只有明确已知库存和余额，无自动执行规则。原文中的商城名、等级、赠礼返还、概率表或目标仅作为资料，缺真实数值、奖池、计费、证据，不猜补、不注册。

只有作者提供了明确机器配置才支持如下导入：
- 外部原档 `domain_config={schema:"TW-domain-2",rules:[<exact definition>],reserves:{...}}`
- 标准 `resources.domain_version="TW-domain-2"`、`resources.domain_reserves`，`rules` 中 `{kind:"domain_rule",text:definition.title,execution:"author_configured",source_path,definition}`
- 储备键为 balances:<既有余额ID> 或 inventory:<既有物品ID>；值严格 {label,amount:已知有限非负整型}。明确 author-supplied balance/item id 保留；无ID由导入器派生，不能凭空引用。未提供原物资的储备不会产生。
- 规则 definition 必须有 id,title,source,once,trigger,conditions,effects；详细 trigger/conditions/effects 由同版本 domain_ledger 的独立严格验证实现。V2从库存/储备进行守恒交换和有限虚拟点数抽取，奖励有限且真实扣成本；不存在重复请求免费收益。直接弟子赠礼、定时修习与反馈还需要真实角色、明确关系/单位、实际M9接受行动或领域时间证据。未证实的关系/组/修为单位不映射。合成V2示例只实施实际验证过的兑换和抽取。

本标准 Schema 对外部数据作结构描述；真正运行规则须经 domain_ledger.initialize/validate_seed 的严格程序验证，JSON Schema 本身不执行规则也不提供权限。自然语言语义抽取不得自动附加作者机器配置。

## 本机调用契约

```python
from portable_engine import (inspect_source, parse_portable, preview_portable,
    merge_archive, compile, initialize, history_page, validate_portable_root)

info = inspect_source(source_bytes)
portable = parse_portable(source_bytes, archive=optional_verified_archive)
dto = preview_portable(portable)          # 不写文件，不推进世界
plan = compile(portable)                  # 严格生成一次新M9合法候选
# 用户明确确认；应用用不透明token绑定exact plan hash/当前输入，分配新临时库
initialize(new_world, plan, confirmed=True)
validate_portable_root(new_world.kernel.records()[0])
page = history_page(portable, offset=0, limit=20)
```

preview DTO包含 source_type/format/digest,title,player_name,major_people(≤8),current,actor_count,named_npc_count,declared_member_count,history_count/history_kind/history_counts,known/unknown_inventory_count,unresolved_count,pending_choice_count,requires_confirmation,can_confirm,requires_input,uses_model,stages。仅作者预览可显示具名角色列表，不把作者预览交给NPC。异常以 PortableError.code/message 明确上报。

根扩展 `root.textworld_genesis.portable_world` 固定五键 schema,portable,portable_sha256,source_digest,domain_seed。schema=textworld.portable-root/1。M9真实 Kernel.init 验证且同一事务建立根与必要初始观察。旧 legacy system.enabled=false，不创建tw_merit的12点储备，不把领域货币复制为普通现金。M9根普通库存确实为空（非剧情数量0的断言），未知人物定位分别隔离直至用户确认；原始全文仅私有归档。独立 domain_seed 由 domain_ledger 再校验并挂同根；原生重放严格验证实际根、规范来源和领域 seed，旧无扩展备份保持旧路径。不准重放历史为新世界事件。

`initial_revision(portable)` 按与初始M9队列相同规则计算边界：根+最多每角色2条明确可知的短历史摘要及实际当前原话；不累计后续调度，不把50章全文安排成初始观察。未来章节有明确编号则过滤，不当已知事实。

## 可复现验证

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=lite_engine:. python -B -m unittest discover -s portable_engine/tests -p 'test_portable.py' -v
```

公开测试仅合成数据，包括真实内存M9根与领域V1/V2执行、未知/重复字段/原文切片篡改、外部原始数据保持/标准往返、缺章声明、源哈希与重封篡改、独立NPC空间封闭、现有交易及奖励库存守恒。可选 host JSON Schema validator 验证正式Schema与合成例。实际用户档案的验证必须在私有文件环境完成，仅汇报数量/布尔结果，不纳入公开代码仓库或示例。

## V031先进运行态的可携带事件链

标准 Portable-world/1 继续保持原始来源与当前可读结构。V4显式 `gift_policy:{max_pending,max_quantity}` 仅作为作者确认的结构化机器配置；旧描述不形成礼包、概率或升迁。运行中新增/调整规则或启用赠礼须另外append-only配置事件。

若已有实际领域运行记录或先进V2–V4世界发生后续事件，导出 `extensions.runtime_replay`（schema `textworld.runtime-replay/1`，详细见正式JSON Schema）：分片的完整原生备份UTF-8文本、字节数和SHA256、原生末哈希、外层去除capsule前规范快照SHA、完整重演状态SHA、revision。文本有界、无压缩/代码；总文件遵循16MiB及原生512事件限制，超限明确改用原生备份。导出先真正在临时SQLite逐事件重演与当前实际状态核对，预览导入再验证所有哈希和原生链并重新投影**精确相同**外层快照，明确确认后新库存储完全相同的事件。旧历史原文仍仅归档，不作为新事件重演。

这样可携带已配置规则和真实历史收据、已接受/拒绝/取消礼物、待回应邀请及锁定余额、recipient accounts、证据使用索引和后续NPC状态。未回应赠礼不会因此接受、再次扣库存或返还；确认配置也不是奖励事件。缺失、损坏或压缩伪造、内外快照不一致、旧已结算快照没有完整因果链时明确拒绝并要求原生备份，不重新创建根绕过校验。未发生先进领域运行的旧V1/V2作者快照兼容。真实原始外部文本或50章原著并不是事件链。SHA为完整性与因果验证，不声称数字签名作者身份。

发布版只附合成回归。演示日志和开发过程中的历史私有数据不分发。

发布版只附合成回归。演示日志和开发过程中的历史私有数据不分发。

发布版只附合成回归。演示日志和开发过程中的历史私有数据不分发。

发布版只附合成回归。演示日志和开发过程中的历史私有数据不分发。

发布版只附合成回归。演示日志和开发过程中的历史私有数据不分发。
