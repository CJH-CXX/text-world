# V033：真实收徒、本人到账及师徒关系消失

V032 场景阅读、单换行容错、引用检查、真实组织登记和阶段目标回归全部保留。V033新增的 ANE 投影只读取经过真实内核校验的事件和明确的阅读视角，不负责收徒决策或发放资源。

## 事实与权限

| 真正已提交的记录 | 允许的呈现 | 不允许的推论 |
| --- | --- | --- |
| 收徒邀请 pending | 本人或当事人能看见待回应邀请 | 不能写已经拜师、已经亲传、已领奖 |
| NPC 自主 accepted | 实际直接师徒登记，允许表达亲传绑定 | 不等于组织晋升、首席弟子、无条件忠诚、好感 |
| rejected / cancelled | 拒绝或撤回；未发生登记 | 不得冒充接受、让玩家代替NPC回答 |
| ended | 因实际组织关系终止，直接师徒登记失效 | 不得把结束后的旧关系当作当前有效绑定 |
| 独立 disciple_reward | 本人真实账本接受的有限实际奖励 | 不按邀请/接受自动发放，不重复使用已结算凭证或展示私有储备 |
| 独立 disciple_feedback | 本人真正取得的实际增长、本人结算前后值 | 不写子代理未经许可的修习前后、未到账部分、其他人物资产，不把增长等同境界突破 |
| domain_training | 仅实际修习者本人知悉的开始、完成、中断与真实增长 | 未开始或未结束不写成长；师父不因此自动知道他人修习详情 |
| enable_discipleship 行政设置 | 已确认资格、许可和上限 | 设置本身不等于发出邀请、真实绑定或奖励结算 |

- `disciple_facts.py` 逐行匹配当事人可见收徒/回应事实与实际 receipt schema、revision、方向和顺序。参与者名字才按事件当时真实可见权限解析；不公开 raw offer/request/evidence ID、候选规则、他人资产、私有未来角色、修习私密进度。回应后若离开所属组织，真实 ended 单独记录。多个同类回执按真实读者可见顺序匹配并逐个消耗原回执序号，不能换人。
- 真实奖励/反馈改用结构化本人实际数值，不复述规则标题、其他人的成长或储备字段。已确认的配置未触发任何结果；纯行政段落0次文学模型请求。
- `disciple_guard.py` 加入有限的状态、方向、人物、具体等级、金额和实际单位核对，SSE逐段预览与最后完整正文同一规则。原话通过原机制保存（人物说出的话不自动等于已发生事实）。这是一组明确主张的程序守卫，不宣称任意自然语言语义都可证明。
- 收徒与赠礼回执不共用接受证据；本人组织成员变化也不推出直接师徒关系。已验证的直接师徒登记不替代任何其他人物决定，不授权首席或境界晋升。旧 V1–V4 导入的文本师徒描述没有自动获得 V5 的已生效绑定。
- 与 V4 相同，事实投影不执行命令，不能触发配置、发送优惠、分配奖励或调度其他演员。测试中的真实领域修习由内核实际绑定演员接收并结算、实际时间推进完成，不冒称生产后台已能自动调度每位NPC的领域修炼。

## 阅读回执接口

保持 `settlement_notices` 的 ref/revision/kind/status/title/text/reward 字段和同 revision、同 E 引用幂等行为。

- `kind=disciple`: pending / accepted / rejected / cancelled / ended，reward=false；仅允许的 counterparty、group、side(master/disciple)。
- `kind=disciple_reward,status=rewarded` 及 `kind=disciple_feedback,status=credited`：只有另一个真实已提交事件才 reward=true。
- `kind=domain_training`: training_started / training_completed / training_interrupted，仅本人，reward=false。
- `kind=configuration,status=configured`: enable_discipleship 同样是行政通知，不发奖。

运行包装须同时纳入新的 `disciple_facts.py`、`disciple_guard.py`。既有 V032 流式与章节接口不变。

## 真实本地合成验收

真实 M9、SQLite、原生事件链、独立 NPC 回复、真实本地 SSE 解码器；供应商回应是原创合成测试数据，没有真实 DeepSeek、Codex或付费调用。

- 四项 V5 叙事专项：待回应、实际接受、独立真实收徒奖励贡献10→12；拒绝或取消；实际领域修习的私人本人增长7、另行师父实际到账50（不是原始总额150、理论值70），随后实际独立离宗关系失效；原生严格备份重放中同一真实引用、source_hash、状态一致。另验证普通入宗/赠礼接受本身不能授权新的直接师徒绑定。
- 七类真实SSE状态局部段落里共29个伪造段落拒绝，正确段保留，包括凭空拜师、错误人物/反方向接受、首席弟子、自动奖励、旧余额冒充新奖励、错货币单位、没有实际证据的筑基、离宗后重获亲传等。第三方和未绑定的上帝默认概览不展示参与者私有邀请/关系或本人修习。
- 两项实际合并 V5 配置叙事专项：V1、V2、V3、V4真实追加升级事件都只作行政通知、0 provider，保持原历史；配置单独真实奖励规则、有限储备变化、后来NPC实际接受、最后另行领取，四类事实互不代替。
- 完整同树 V033 已合并实际规则配置和真实领域收徒核心；**112/112 项 ANE 测试通过，0 跳过，9.434秒**。日志 v033_merged_full.txt、v033_merged_specialized.txt。其余 v033_disciple_specialized.txt 为合并前 V5真实核心局部结果。

复验命令（实际已合并 V033 根目录）：

`PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=.:lite_engine:genesis_system:mobile_integration/assets python -m unittest discover -s ane_engine/tests -v`

全部新增例子独立原创、合成数据；未读用户实际游戏世界、未做在线模型质量或 Android 真机验收声明。
