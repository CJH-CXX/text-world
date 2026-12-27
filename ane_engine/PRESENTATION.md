# V0.2.5 容错文学呈现

DeepSeek.presentation / Meter.presentation 单独服务文本阅读，不放宽人物行为和 WGS 的严格 JSON 协议。旧 __call__ 会在非 JSON 或截断时丢掉完整的可用内容；新入口保存真实完成状态、正文及服务商返回的计费数值。原账号、Key、用量预留与硬预算不变。

默认一次模型请求（EpisodeConfig.max_calls=1, review_mode='按需'）；第二次独立校对仅在阅读设置显式选“严格”、且 max_calls=2 时调用。不对自动请求静默重试。默认开篇目标1000–2000汉字，普通600–1000、重大1000–2000，短/中档仍可缩减。字符上限不是Token保障，缺乏世界素材不为长度虚构剧情。

接受 JSON 对象/数组、常见 result/output/content/choices 封套、Markdown 代码围栏或正文、纯文本引用。截断只考虑完整的已生成段，JSON 截断前缀仅用完整对象。对一个不合规段落单独丢弃；真实遗漏事件和原话以有来源的事实句补回。引用、原话、资源数字、未支持的常见环境观察、未结算状态转换以及明显NPC私有心思均有限地检查。纯文本无引用时只能从可知源事实的字面锚点寻候选引用，不是语义证明。输出不影响世界事实、账本、关系、角色决策；不将文学描写写回人物记忆。失败保留既有有效版本或事实稿。

状态：
- editorial: 一次生成、程序来源/表面筛选，文学表现未获独立语义证明。
- partial: 仅保留可被筛选/校对的段落，缺失的真实事件由程序补回。
- reviewed: 已明确配置并完成独立模型校对，非确定性证据证明。
- verified: 旧有限事实文法核验成功。
- fallback/insufficient: 实际失败或缺少可见素材，不伪造在线结果。

provider_auth/balance/forbidden/rate_limit/model_missing/unavailable/network/timeout/budget/format/empty/truncated/filtered等稳定原因不发送异常内容、请求、凭据、隐藏推理；即使失败仍使用真实服务回执计费用量。用户需要网络服务时应核对实际返回状态，不应把本地替代测试视为DeepSeek实测。

长篇开篇和剧情来自已确认的初始玩家可知事实与结算视角；系统奖励以真实独立卡片/状态展示，文学不创建奖励。默认不追加世界批次来凑字数；多批结算与行动时机由独立内核协调。

测试只运行真实 M9 SQLite 世界 + 合成传输协议，非DeepSeek 官方模型测试。

## 已运行的原生代理替代试看
使用真实 WGS 宗主初态、议事厅可见场景、宗门只有创始人、库房实际为空、玩家确认且亲耳获知的旧谈话（历史原话精确引用）和已知未决条件，构建初始记录，不执行开局后任何人物行为。单次原生代理实际生成的纯文本被新 parser 接收：第一稿因无可查锚点的段落被丢，仍显示1194汉字，不整轮失败；显式手动修订稿为1316汉字，目标1000–2000，状态 editorial。实际事实初稿883汉字。两个结果均无世界推进、无资源变化，未调用DeepSeek、未产生外部模型费用。这不是原生代理模型躲过语义验证的证明：状态明确是文学表达经表面筛选，而非世界事实。

## 当前世界作者偏好
render_episode / render_opening 支持 author_context={'direction':[...], 'setting':[...]}（每类最多8条、每条600字），由世界编辑器保存用户确认内容后传入本世界的生成数据包。明确未确认的设定不作已结算事实，指令不进入人物决策、全局Skills或独立校对提示。rewrite_instruction 最多600字，必须 force=True 明确手动重写；不会自动在其他世界或回合重复执行。对作者备注的显著逐字回显、未知来源和未结算状态主张有筛选；开放语言的改写仍不构成完备语义证明。后续回合使用该存档被确认的偏好，历史正文不被自动重写。

## V0.2.6 real streaming presentation

`render_episode(...)` and `render_opening(...)` accept `on_stream` and `cancel`.
A capable provider must implement
`presentation_stream(instruction, packet, max_tokens, on_delta=..., cancel=...)`.
The built-in DeepSeek transport consumes real SSE content; its separate
reasoning/control chunks never become presentation tokens. The strict decision
transport and optional strict review remain non-streaming.

The ANE collector accepts completed JSON paragraph objects (`paragraphs` array
as the first root field, or a bare array), or plaintext paragraphs ending in a
blank line. It runs the normal player-visible source, quote, order, number,
private-note and unsupported-transition screening before a provisional paragraph
can reach the client. Nonstandard envelopes still work through final V0.2.5
normalization but may not preview before completion. A final response may include
its last complete plaintext paragraph even without a trailing blank line; an
interrupted stream conservatively omits that unclosed tail. Model-written
explicit reasoning-tag blocks are stripped or rejected. Source links and these
checks are not semantic proof.

Events are schema `tw.ane.stream/1`:

- `start`: `source_hash`, `target_chars`, `opening`, `provisional=true`.
- `paragraph`: contiguous zero-based `index`, `text`, `refs`, `provisional=true`,
  `mode=live_content`. No raw-token display or artificial typing. At most one
  event per accepted completed paragraph, with a bounded 40-row/40,000-character
  source buffer.
- `final`: `status`, `reason`, `paragraph_count`, `elapsed_ms`, `cancelled`,
  `replace=true`, `partial`, `streamed_paragraph_count`. The final function DTO
  is authoritative and must replace provisional text. Final review can remove a
  paragraph; the factual result can still be shorter than the requested target.

The final result adds `stream_status`, `stream_delta_count`,
`streamed_paragraph_count`, `stream_cancelled`, and `stream_error`. Stream states
are `live`, `not_used`, `unavailable`, `cancelled`, or `interrupted`. A provider
without the streaming method keeps the non-streaming behavior and emits no
fake paragraph events. The final result is written once; deltas never write the
world or SQLite. A disconnected UI callback cannot abort billing or world save.

Cancellation is checked before a request and passed through to the real
transport. A canceled or broken transport can preserve complete paragraphs
actually received before interruption, mark them as partial and add any missing
settled facts/quotes. Unclosed tails, provider error text and filtered responses
are not accepted. No automatic retry or extra review follows cancellation or
stream interruption. Known usage is preserved; absent usage is not estimated
as real usage. Network billing remains provider-controlled. A user may explicitly
request a new rewrite later; the previous world turn is never repeated.

Verification uses original synthetic WGS text and a loopback SSE server with
the real DeepSeek transport, not a DeepSeek production account or external paid
API. The server sends an initial content prefix and waits for the first screened
paragraph event before sending the rest; this test would fail for buffered or
fake streaming. An original 1266-Han-character substitute-model opening produced
10 provisional paragraphs from 105 content deltas, retained exact historical
quotes, had zero rejected paragraphs and left the world ledger unchanged. The
wire usage in that test is fixture data (not money spent or measured provider
usage). No production quality or provider availability claim follows from the
fixture.
