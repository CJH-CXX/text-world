# V030 领域规则配置预览层

只读候选协议 `textworld.domain-rule-candidate/1`。独立作者配置≠人物决策或实际结算。不会自动根据过去小说叙述生造能力、币种、库存、概率、单位、人物、组织关系；**本模块没有运行时升级提交入口，所有预览都返回 `can_commit:false`**。成形的 `ready_for_confirmation:true` 仅表示结构、引用、有限来源等已通过实际领域DSL验证，可以供作者审阅。未来正式事务仍需要版本化事件与严格原生重演。

## 调用接口

```python
from rule_config import inspect_sources, preview_rule, verify_candidate
rev = len(world.kernel.records())
fields = inspect_sources(world.kernel, 'a', rev)
preview = preview_rule(world.kernel, 'a', rev, draft)
# 注意：这一调用只验证当前真实状态下精确候选是否仍相同，不能提交。
verify_candidate(world.kernel, 'a', rev, draft, preview['candidate'])
```

使用真实 kernel.verify 和事件尾序号/哈希读取。非系统所有者、没有领域账本、损坏的原始来源、过期 revision 均拒绝。`inspect_sources`提供原档规范化规则 `id/source_path/description/execution_status`，以及仅供选择的 `kind_hints`。关键词匹配**不是证据**；只在整句吻合“每次消耗2贡献点，获得1份示例手册”等格式、以及当前确知资产标签唯一匹配时，提供 `determinate_fields`，每条有原始 `source_span` 和 `explicit_source_needs_confirmation` 状态。复杂描述、概率“高级/稀有”、不明倍率、多个条件一律不推断。原叙事偏好无条件保持资料，不变成机器行为。

返回真实账本中已确认的余额、库存、可转入余额、已有有限储备及明确空缺；未知/最后报告仍为null。标明原档赠礼预留（布尔未知份额时全额保留）。所有者可看自己的属性；独立角色只返回原状态已经明确public的数值/关系字段，不读取、暴露或从私有字段推断真实心理或知识。地点/持有物品/组织使用实际 M9 状态。

## 普通作者表单

- `operation` = `add`（默认）或 `replace_unexecuted`。已经发生领取/抽取/修习/结算的旧规则拒绝替换，历史凭证永不抹去。未执行旧规则的替换也只是候选。
- `source_id` 可选择已有原描述，或输入 `author_note` 明确作者新设定及来源；不靠编造证据。
- `title`, `kind`（见下表）。`id`可填现有/新编号；新增时允许由标题和来源稳定派生编号。这仅是技术标识，不是剧情事实。
- `fields` 仅允许该规则具备的约定参数，未知字段拒绝。可选 `conditions:[{asset:"balances:…"或"attributes:…",op:"eq"或"gte",value:明确类型值}]`；没有明确的附加条件时可为空。即使已有原文，附加未知条件也必须作者明示确认，不能宣称全自动理解。
- `funding:[{asset:"inventory:…",quantity:正整数,source:"owner"}]` 明确从此时此刻的已知自有、未被赠礼预留的真实资产转入储备。现有已知储备可直接使用；新建空收款账户不产生货币。当前运行世界不允许输入“来源：外部赠予/凭空发放”。如确有其他来源，须先通过独立已实现的真实获得/转移事件结算，再预览。
- 支持作者已经知道准确规则结构时直接 `definition:{id,title,source,once,trigger,conditions,effects}`，由实际 `domain_ledger.validate_seed` 逐项严格验证；不得混用冲突的表单字段。不允许将源码、自由表达式或模型文本作为可执行效果。

| kind | 必填的具体字段 | 核心限制 |
|---|---|---|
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

V1→V2/V3 验证只在内存深拷贝中的候选状态模拟确知资金转入，实际调用同版本领域验证器；不动任何已存原root/旧hash/账本。升级/替换/移除需未来独立append-only事件，真实事务中重新读取revision及candidate、核对来源、守恒资金转移、全量历史索引与回滚、严格重演验证。

## 合成验证

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=lite_engine:. python -B -m unittest discover -s rule_config/tests -v
```

使用V030实际M9 Kernel/SQLite及领域校验、纯合成导入原档；没有付费模型，没有用户真实私档，没有改写V029。测试全部为真正内核创建后的候选预览；另测试旧规则实际结算之后拒绝替换。真实用户原档独立私有环境仅汇计数。

发布版只附合成回归。演示日志和开发过程中的历史私有数据不分发。

发布版只附合成回归。演示日志和开发过程中的历史私有数据不分发。
