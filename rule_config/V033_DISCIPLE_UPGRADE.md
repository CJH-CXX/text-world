# V033 显式运行中师徒许可升级（独立合并测试）
 
基于已验证 V033 Lite TW-domain-5，复用作者规则预览/确认，不修改既有root/hash，不重开世界，不把原文中“亲传”、统计人数、旧master标签或历史章节当成新接受凭证。用户明确确认后才追加 domain_rule_config 事务，原已结算事件完全保留。本文仅合成案例。

## 真实前置与DTO

rule_config_inspect 返回的旧 kinds 列表保持原7项；另有 new_kinds（旧V1–4为discipleship_policy，V5为disciple_accepted），及 discipleship_options：

- groups:[{id,label,member_count}] 仅实际活跃组织、玩家真实founder且仍为成员。单人 proposed 组织不算active；须已有独立成员实际加入。原档宗门描述、总弟子数不能替代。
- qualifications:[{kind:'domain_attribute'|'knowledge',key,label,current}] 只显示owner实际已知数值和M9已有课程理解值；文字境界、未知数值或不存在的知识无候选。真实历史知识来源仍由内核验证。允许作者设置高于当前数值的最低资格（提示当前未达标，不能发邀请）。
- legacy_rule_blockers, current_policy, requires_gift_policy, can_propose。最后一项只是当前有基本组织/资格且无拦截旧规则，不代替真实preview。所有具体条件再次实时校验。
- 若实际导入档仍没有M9真实组织/数字资格，**不能直接启用**。采用实际成立、NPC独立加入，以及明确存在的真实资格；不能补造原文缺失值。若存在旧版直接返还/培养返还规则的明文master关系触发，必须保留它们及真实旧凭证；由于V5要求独立接受凭证，本版明确阻断升级（即使旧规则未用也不静默删/停/换），后续正式规则退役/迁移机制尚未实现。

实际草案：

    {
      "kind":"discipleship_policy",
      "operation":"enable_discipleship",
      "author_note":"合成作者明确授权使用当前组织的真实收徒许可",
      "fields":{
        "group":"school",
        "max_pending":2,
        "max_disciples":4,
        "qualification":{"kind":"domain_attribute","key":"level_count","minimum":5},
        "gift_policy":{"max_pending":4,"max_quantity":8}
      }
    }

这里group/level_count必须对应实际已知数据，不是推荐默认。V1–3必须明确提供gift_policy两项，V4已有gift_policy原样保留、不得重复传/调整。资格也可为 {"kind":"knowledge","key":"<实际M9课程>","minimum":300}。收徒待回应上限1–32，最大亲传1–64，最低资格正整数（knowledge限1–1000）。所有上限、来源、数值必须玩家明确决定；无真实资源扣发、不能配置同时直接领取奖励。V5已启用则拒绝重新启用，不清空历史。仍可通过既有赠礼许可amend调整V5赠礼上限，保留师徒许可及所有绑定/邀约。

preview_rule 或同一路 advisor_rule_preview（完整JSON，零模型）返回原候选协议 textworld.domain-rule-candidate/1，operation:enable_discipleship, target_schema:TW-domain-5, rule:null, gift_policy, discipleship_policy, funding_transfers:[], reserves:[]。真实编译候选有source/base_tip/state_digest/draft_sha/candidate_sha。既有 rule_config_confirm 需要用户独立核对并确认服务器token，不接受客户端自行提交模型结果。receipt.operation=enable_discipleship，rule_id=discipleship_policy，from_schema=TW-domain-1..4，to_schema=TW-domain-5，changes=[]，无任何奖励或收徒行为。new_rule_sha256=digest(discipleship_policy)，命令/candidate SHA覆盖两项policy和全部确认字段。旧1–3引入空gift字段及显式policy，旧V4完整保留gift_policy/库存锁定/收礼账户/历史/计数；V5只新增空disciple_offers/bindings/receipts、counter=0和明确policy。

V5允许新增 disciple_accepted 规则（fields.target:实际人物ID,group:实际许可组织ID,rewards:[{asset,quantity}],funding:已知真实自有资产转入有限储备），一次性且仍需实际独立接受原始凭证，同一人物+组只领一次。不自动招募。已有V5 direct_gift / cultivation_feedback 新规则必须用 direct_attribute:'registered_disciple' 和实际共同组织。原文字段、提前赠礼或之前修习不能事后借新的师徒身份领返还。仍要求实际独立NPC接受、原真实增长/赠礼证据、上限和有限储备。规则配置不等于结算。具体演员域训练仍需独立真实执行接口，未伪装成自然语言自动成长。

非portable原生根可验证候选，但仍不能通过本写入器正式配置，因为现有备份格式只对经过验证的portable根保持候选hash一致。本机实际M9教学测试证明 knowledge 取已结算真实理解，不把未知当0，且非portable不commit。

## 兼容安全

旧规则配置候选/事件协议不改、原候选source digest/哈希不变。只在新操作追加额外字段；在V5新增普通规则、调整赠礼许可均保持V5及已settle数据。旧V1–V4原生回读继续原样。全局唯一request_id覆盖领域结算、配置、赠礼、真实收徒，精确同请求幂等。实际SQLite事务重验候选；native与Portable runtime capsule必须严格逐事件重放，重新封存但修改真实回执的攻击拒绝。原生/Portable导入新世界保留所有实际历史，未重复锁定/奖发，原档不变。原文历史人数与实际V5新登记数是两套明确事实，不清空或重新执行历史。

## 实测

2026-12-27 UTC：9个V5升级专项、24个旧配置专项，共33/33；完整Lite 124/124、Portable 15/15、advisor 21/21、mobile规则赠礼2/2，全部195/195。专项含4个真实旧版本迁移，每次检查原逐条SQLite哈希/记录不变、数据/receipt保全、Native+Portable新库逐事件一致；V4真已结算礼物加待回应锁定，升级后保持并取消真实锁定；旧明文返还已实际结算历史阻断升级；实际独立邀请/接受、确认后才有限奖励、跨request id；V5明文旧关系和接受前旧礼物拒绝返还，接受后真实礼物领取；实际M9教学数值、模糊/缺失资格与真实创立组织拒绝；真实mobile+advisor JSON token/不可冒认确认/篡改重封拒绝。使用纯合成数据和替代独立NPC决策，无用户档案、无真实API、无Codex。
 
合并树：在V033 Lite core基础上另接已测试的advisor补丁。Android尚需完整V5表单和确认（旧Java仅支持TW-domain-[1234]，不绕过验证）；世界意识新结构化JSON可实际后端预览，界面需显式核对确认。本模块不改ANE，新增行政通知由ANE对应代理负责。构建和设备测试由根/移动整合，不宣称APK已经发布。
