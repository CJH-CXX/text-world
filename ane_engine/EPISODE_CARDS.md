# V0.2.7 同一叙事回合的卡片解说

`render_episode` 和 `render_opening` 新增可选 keyword `card_catalogue`。调用方必须是可信服务端的同世界玩家绑定，并在段落 `through` 对应的已结算版本建立全新的确定性卡片目录：`card_protocol.build_card_catalogue(...)`。目录的 `actor` 必须等于叙事 viewer，`revision` 必须等于段落真实 `through`。不能传用户自行填写的目录、过期内容、其它人物视角或之前已加模型解说的目录。错误的可选目录不影响正常小说。

- 正常输入中由 `card_wire.attach_card_request` 添加 `card_context` 和 `card_output_contract`，最多把十二张已有可见卡提供给模型，最多许可三条文本解说。仍然只进行原本这一回合的小说模型请求；已有严格复核选项照旧，但不会为了卡片另外请求模型。
- 模型返回 JSON 根对象，先写完 `paragraphs` 数组，可选在后面放 `cards` 数组；保持原文篇幅、真实引用、原话和已结算事实的覆盖。纯正文或没有完整合法的卡片内容都可以保留小说。
- 实际网络内容为 SSE 时，只预检和显示完整小说段落，卡片 JSON/HTML、原始字段、思考内容均不会出现在临时发送事件。只有正常完成并经过小说检查后，`accept_card_response` 才单独验证 JSON 字段、可见实体 ref、同一卡片的事实键、文本槽、长度、控制字符及明确状态断言。已确认身份、数量、能力、等级、颜色、奖励以及其他事实行绝不由模型改变。看到模型解说时须标为非权威文字。
- 如果 SSE 中断/取消/截断、正文被部分剔除、输入预算不够、卡片无合法文本、卡片试图引用作者未确认设定，保留可信原始卡片。没有重新请求，没有伪造用量，不影响小说的保留/事实补全。卡片解释不是世界事件，不能修改账本或人物说过的话。

结果字段：`display_cards` 为完整受验证的统一目录（包括确定性回退），`cards_status` 可能是 `factual`、`enriched`、`no_valid_model_card`、`partial_no_enrichment`、`omitted_budget`、`stale_catalogue`、`invalid_catalogue`、`generation_failed`；无卡请求时不新增字段。`stale_catalogue`/不合法输入时可无 `display_cards`，由可信客户端显示自己构建的新目录。严禁把原始模型响应传给卡片 UI。移动桥缓存按世界、演员、revision 和已验证的源版本绑定，显示时重新从当前真实世界生成基础卡片，再调用 `card_wire.safe_display_cards(base,cached)`；旧版或不同世界的解说不能套用新状态。

## 当前集成验证

V0.2.7 独立源中的完整 ANE 回归 **65/65** 通过，包含原 58 项（写作规范迁移/复现与 1266 字实际本机 SSE 开篇）和七项同一回合卡片测试。实际本机 HTTP SSE 试验要求服务端必须等客户端的首段小说回调，才能继续发送下一段与完整卡片字段，验证非缓冲假打字以及结束后才出现模型卡片。同回合只有一个实际 HTTP 请求和一个用量回执（均为合成测试服务，不占用生产 DeepSeek 额度）。恶意数值、等级、跨卡引用、陌生实体、截断/取消、旧 revision、其它演员目录、作者未确认设定的回显及输入预算不足等全部回退确定性卡片，小说照样可读。所有测试保持真实世界账本不变。
