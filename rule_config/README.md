# V031 领域规则配置与真实赠礼联合内核

V031联合内核基于V030只读候选协议 `textworld.domain-rule-candidate/1`，增加实际版本化确认事务。独立作者配置≠人物决策或实际结算。不会自动根据过去小说叙述生造能力、币种、库存、概率、单位、人物、组织关系。**预览绝不是提交**；通过校验且具有已支持Portable根时 `ready_for_confirmation:true,can_commit:true,committed:false` 只意味着可交给作者明确确认。真正启用使用独立 `commit_rule`，由可信本地UI/服务绑定作者身份和确认后调用；不能把它放入模型工具列表或任意行动接口。

## 调用接口

```python
from rule_config import inspect_sources, preview_rule, verify_candidate, commit_rule
rev = len(world.kernel.records())
fields = inspect_sources(world.kernel, 'a', rev)
preview = preview_rule(world.kernel, 'a', rev, draft)
# 注意：这一调用只验证当前真实状态下精确候选是否仍相同，不能提交。
verify_candidate(world.kernel, 'a', rev, draft, preview['candidate'])
# 只有可信应用取得当前作者明确确认后，使用会话保存的原样draft/candidate。
receipt = commit_rule(world.kernel, 'a', request_id, rev, draft, preview['candidate'], confirmed=True)
```

使用真实 kernel.verify 和事件尾序号/哈希读取。非系统所有者、没有领域账本、损坏的原始来源、过期 revision 均拒绝。`inspect_sources`提供原档规范化规则 `id/source_path/description/execution_status`，以及仅供选择的 `kind_hints`。关键词匹配**不是证据**；只在整句吻合“每次消耗2贡献点，获得1份示例手册”等格式、以及当前确知资产标签唯一匹配时，提供 `determinate_fields`，每条有原始 `source_span` 和 `explicit_source_needs_confirmation` 状态。复杂描述、概率“高级/稀有”、不明倍率、多个条件一律不推断。原叙事偏好无条件保持资料，不变成机器行为。

返回真实账本中已确认的余额、库存、可转入余额、已有有限储备及明确空缺；未知/最后报告仍为null。标明原档赠礼预留（布尔未知份额时全额保留）。所有者可看自己的属性；独立角色只返回原状态已经明确public的数值/关系字段，不读取、暴露或从私有字段推断真实心理或知识。地点/持有物品/组织使用实际 M9 状态。

## 普通作者表单

- `operation` = `add`（默认）或 `replace_unexecuted`；赠礼许可另用 `enable_gifts` 或 `amend_gift_policy`。已经发生领取/抽取/修习/结算的旧规则拒绝替换，历史凭证永不抹去。未执行旧规则的替换也必须单独明确确认提交。
- `source_id` 可选择已有原描述，或输入 `author_note` 明确作者新设定及来源；不靠编造证据。
- `title`, `kind`（见下表）。`id`可填现有/新编号；新增时允许由标题和来源稳定派生编号。这仅是技术标识，不是剧情事实。
- `fields` 仅允许该规则具备的约定参数，未知字段拒绝。可选 `conditions:[{asset:"balances:…"或"attributes:…",op:"eq"或"gte",value:明确类型值}]`；没有明确的附加条件时可为空。即使已有原文，附加未知条件也必须作者明示确认，不能宣称全自动理解。
- `funding:[{asset:"inventory:…",quantity:正整数,source:"owner"}]` 明确从此时此刻的已知自有、未被赠礼预留的真实资产转入储备。现有已知储备可直接使用；新建空收款账户不产生货币。当前运行世界不允许输入“来源：外部赠予/凭空发放”。如确有其他来源，须先通过独立已实现的真实获得/转移事件结算，再预览。
- 支持作者已经知道准确规则结构时直接 `definition:{id,title,source,once,trigger,conditions,effects}`，由实际 `domain_ledger.validate_seed` 逐项严格验证；不得混用冲突的表单字段。不允许将源码、自由表达式或模型文本作为可执行效果。

| kind | 必填的具体字段 | 核心限制 |
|---|---|---|
| gift_policy | max_pending, max_quantity | 明确开启V4（或者在V4调整上限），不会自动转移礼物；存在待回应时不能降低到其数量以下 |
| exchange | costs, rewards | 每项 `{asset,quantity}`；有限货币扣减，资产与储备守恒 |
| draw | costs, prizes | prize `{id,title,weight,rewards}`；每个权重明确整数，不假称百分比；每项奖品须有首次足够有限真实储备 |
| direct_gift | item,target,direct_attribute,rewards | 真实世界持有物，预先确知且public的直属角色关系；实际被接受赠礼凭证才可能返还 |
| training | actor,attribute,unit_attribute,unit,minutes,gain,cap | 公开确认数字修为单位、15—1440分钟、有上限；人物自己决定，不代NPC发执行指令 |
| cultivation_feedback | actor,training_rule,owner_attribute,owner_unit_attribute,unit,direct_attribute,group,multiplier,cap | 已注册同单位定时修习、实际共同组织身份和真实成长凭证、明确倍率与上限 |
| summon | profile,place,initial_inventory,costs | V3、一次性；真实当前地点、完整独立目标资料、有限当前实际M9储备；明确空库存允许，不猜装备；不自动入组织或忠诚 |

`profile`须按实际V3提供 name,occupation,aspirations,personality,values,fears,curiosity,prudence,preferences。没有指定的价值观/偏好可以由作者明确给空集合，但不会替作者猜数值。NPC私有资料不从已有角色复制；不自动绑定训练或者忠诚。费用及来源仍需作者提供。

旧的V1领取、未实现的绑定返还、仅描述的等级/能力及复杂奖池不迁移为无资金来源的规则；明确未支持，而非借旧的可直接增发效果绕过V2。抽奖的确定权重是配置，不是长期固定概率：库存耗尽后，实际只在有储备的奖项中抽取。

## 候选与错误

返回 `status=needs_input` 或 `awaiting_author_confirmation`, `missing_fields` 和明确中文 `errors[{code,field,message}]`（不足奖池含asset/required/available/shortfall/prize）。`candidate` 只有完整候选时才出现，包含 operation/base_schema/target_schema/base_revision/base_tip/state_digest/owner/source_id/source_digest/rule/funding_transfers/reserves/draft_sha256/candidate_sha256/requires_author_confirmation。不会返回包含其他NPC私有状态的新 seed。

V1→V2/V3常规规则预览只在内存深拷贝中模拟确知资金转入；确认后才由独立append-only事件升级/增加规则/替换未执行规则，真实事务重新读取revision及candidate、核对来源、守恒资金转移、全量历史索引与回滚、严格重演验证。不动任何已存原root/旧hash，删除规则、修改已执行规则、跨版本更低迁移均不支持。

## 合成验证

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=lite_engine:. python -B -m unittest discover -s rule_config/tests -v
```

使用V030实际M9 Kernel/SQLite及领域校验、纯合成导入原档；没有付费模型，没有用户真实私档，没有改写V029。候选测试和真实配置事件测试全部用实际内核。测试旧规则实际结算之后拒绝替换，V1旧凭证保留，有限2次兑换和3次抽奖，V2→V3新规则实际一次人物到达，后续独立回合，普通/FastKernel重开与原生备份逐事件重演、重封伪造拒绝。真实用户原档独立私有环境仅汇计数。

## V031版本化确认事件（独立试验分支）

`commit_rule(kernel,actor,request_id,expected_revision,draft,candidate,confirmed=True)` 严格 actor=实际系统所有者，要求精确revision、实际事件尾hash、域状态digest、来源digest、原始草稿digest及完整候选digest。`confirmed=True` 由可信作者UI绑定一次明确确认，客户端不能把任意模型返回当确认。实际`BEGIN IMMEDIATE`事务重新由已验证旧记录和确定性投影推导完全相同candidate，检查旧rule使用过则拒绝。同一request ID的精确重试幂等返回真实旧receipt，复用ID改变draft/候选或跨普通领域结算请求号均拒绝。

新事件 `domain_rule_config`：`{kind,version:'textworld.domain-rule-config-event/1',time,command:{actor,request_id,expected_revision,draft,candidate,confirmed:true},previous,next,receipt}`。`previous`/`next`均为实际领域状态SHA256。receipt独立含 revision/request_id/actor/operation/rule_id/candidate_sha256/command_sha256/source_id/source_digest/from_schema/to_schema/previous_rule_sha256/new_rule_sha256/changes。旧root和所有历史body/hash不变。首次V1→V2/V3/V4实际事件加入 reserves/draw_counts/active_training；显式启用V4另加入空 gifts/gift_accounts/gift_receipts 与 gift_counter=0，明确填写 gift_policy，保留全部旧 claims/evidence_used/receipts、draw_counts与训练状态。V4普通规则新增时原样保留 gift_policy、全部待回应和已结算赠礼、recipient accounts及gift receipts。资产转入源只限主人已知未预留库存或余额，并严格守恒。没有直接创建奖励、自动领取、NPC行为、人物新增。新规则只在之后的实际domain_tx/actor_spawn事件结算时发挥定义能力。

`configuration_history` 为owner设置侧仅最近20条精简审计。`current_place_label`及`arrival_supply_options`仅当前真实地点普通有限储备，排除legacy贡献点和其他人物库存，旅行中为空，不给模型。Narrative collector只向owner输出固定`domain_rule_configured`事实和`config_operation`，不传草稿、rule profile、NPC隐私，也不叙述成奖励或角色行动。

原生备份的`_replay`使用同一实际commit路径，逐事件验证command、receipt、prev/next与事件顺序/哈希。兼容本代真实Portable根；主动拒绝可能经备份清理模型usage元数据导致根hash变化的非Portable根。原生链内的任一无因果新配置均拒绝；备份不是跨系统作者身份签名，不能证明别人重新构造的一整段合法作者动作真的经真人点击。

### 集成边界

此为独立 `v031_merged_core` 同代联合内核，不覆盖V029/V030、原Lite赠礼树或原配置测试树。正式安卓仍需把源与UI/ANE按同代编译和设备检验。`integration_hooks.patch` 为相对Lite已完成V031的精确共享文件hunks；`portable_runtime.patch` 相对V030已有的Runtime实现；`portable_runtime_replay.py` 为新增独立模块。避免整文件覆盖其它agent的代码。

### V4赠礼与当前状态

用户作者明确启用赠礼时输入 `kind:'gift_policy',operation:'enable_gifts',fields:{max_pending:1..32,max_quantity:1..1000},author_note`（或已验证来源ID）。候选包含 `rule:null,gift_policy:{...}`, 无资金转移。确认后只追加V4政策配置事件，不发礼物或奖励。原V4用 `amend_gift_policy` 允许改未来上限，不可低于实际待回应礼物数量/份数；取消由owner专属赠礼协议，接受/拒绝仅由真实独立NPC。

V4 `direct_gift` 可绑定已确认来源数量的领域物资ID或确实持有的真实普通M9物品；不能根据同名描述猜测赠送证据。直属关系只有公开确认或原档作者给出明确字段（例如 master='a'）且当前实际状态一致才可注册。作者页面仅显示确切绑定字段，不公开其它私有属性。奖励必须有限储备。config、domain_tx、domain_gift共享唯一请求ID域；精确同类重复请求幂等，不可跨类型复用。

### 先进Portable交换

实际已结算或启用运行配置后，Portable标准JSON `extensions.runtime_replay` 携带有界完整原生事件链，并通过外层快照SHA、内链字节SHA/现有事件哈希链、逐事件真实重演和完整状态SHA一致性验证。原生导入/导出仍按原协议。所有待定礼物、主人已锁定余额、收礼者实际账户、gift counters、已使用返还凭证、配置历史和独立人物决策均由已有事件重建；还原后的继续游玩不重复扣除/奖励。正常未运行的V1/V2原标准快照仍可正常导入，不重放它们的旧小说章节。旧的已结算运行快照缺真实因果链时必须选原生备份，不能假装还原收据。这里的SHA是完整性/因果校验，不是作者数字签名。

发布版只附合成回归。演示日志和开发过程中的历史私有数据不分发。

发布版只附合成回归。演示日志和开发过程中的历史私有数据不分发。

发布版只附合成回归。演示日志和开发过程中的历史私有数据不分发。

发布版只附合成回归。演示日志和开发过程中的历史私有数据不分发。

发布版只附合成回归。演示日志和开发过程中的历史私有数据不分发。
