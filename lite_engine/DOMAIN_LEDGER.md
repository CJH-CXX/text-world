# TW-domain-1, imported domain extension (V029 independent candidate)

A confirmed, normalized portable-world seed lives once at
`root.textworld_genesis.portable_world.domain_seed` (standalone bare kernel
fixtures may use `root.domain_seed`; dual copies are rejected). It is never
added to an existing root. The ordinary M9 currency/resources and optional
domain contribution ledger are different accounts; a domain contribution
seed cannot also contain a legacy `tw_merit` pool. Source unknowns are null,
not zero. Root's complete portable source is not sent to actor models by
this module. The imported historical summary is not replayed as new events.

## Confirmed seed schema

Exactly `schema,owner,attributes,balances,inventory,entities,rules`.
Attributes map stable ASCII keys to label/type/value/scope
(type integer/number/text/boolean/json, nullable for unknown). Balances and
inventory contain label + nonnegative int amount or null. Entities contain
label, kind and typed attributes; only public fields enter the owner-facing
domain read. Neither unknown balances nor unknown attributes may be spent.

Rules are only explicitly confirmed structured definitions, never parsed
from prose. Each rule has id,title,source,once,trigger,conditions,effects.
Supported triggers:

- `{"kind":"claim"}` (must be once, conditions rechecked)
- `{"kind":"accepted_action","action":"civ_join","group":"..."}`
  proves independent resident actually joined the bound owner's group,
  not a player command. Rejoin cannot pay twice.
- `{"kind":"accepted_action","action":"give","item":"...","target":"..."}`
  requires actual ownership transfer by owner. Older worlds with no applicable
  action cannot claim based on speech. Each item/receiver can only qualify once.
- `{"kind":"practice_result","topic":"...","group":"..."}` proves actual
  positive V029 timed nonplayer practice gain and actual owner/resident
  group membership, not a claimed level or invented practice.

Conditions are `{target,key,op,value}` (balances/inventory/attributes,
eq or gte with literal scalar). Effects `{target,key,amount,cap}`
(nonzero signed literal integer; numeric attribute requires finite cap).
Unknowns, insufficient funds and out-of-bounds rejected. No dynamic code
or arbitrary model state writes. A source narrative saying "gift return" or
"cultivation feedback" without exact confirmed effect remains pending;
do not add fictional effect quantities from text.

## Adapter and replay

`attach_root(root,seed)` before root append; `view(kernel,actor)` is
owner-bound, read-only and returns current revision, typed state, rule summaries,
recent actual receipts. `apply(kernel, actor, request_id, expected_revision,
rule, evidence=None)` writes one real SQLite transaction to existing log as
`domain_tx`; evidence for action is exact M9 row seq + result id; practice
uses exact row seq + civilization event seq. Same ID and command replays
prior receipt; different or stale requests cannot double execute. No invisible
reward is minted from an ordinary M9 action; caller must execute an explicitly
authorized registered rule with checked evidence. Kernel/FastKernel verify
the chain and recompute every domain receipt and state digest from actual
previous committed rows, even after reopen. The domain state is a projection,
not a second mutable ledger. Legacy worlds never gain this state.

Actual private import validation is separate from public synthetic tests.
No paid model/API, user source, or private names in this patch.

## Explicit TW-domain-2 economy and domain cultivation

A v2 seed consists of every v1 field plus `reserves`, a map of typed
`balances:<id>` or `inventory:<id>` to {label,amount: exact finite int}.
A reserve must reference a declared owner asset and never be unknown.
No default catalog, prizes, stock, cultivation unit or direct relationship
is inferred from prose or a user snapshot. V1 snapshots remain unchanged.

The existing rule envelope remains exact. V2 new triggers are repeatable
(`once:false`); ordinary V1 source rules retain their literal definition.

- exchange {kind:'exchange'}: effects contain positive reward paired with
  reserve debit, and balance debit paired with reserve credit. Every asset
  amount conserved exactly, no capped/duplicate asset legs.
- draw {kind:'draw',prizes:[{id,title,weight,effects}]}: base effects contain
  only virtual cost paired with reserve credit. Each prize has a positive
  reward against a declared finite reserve. A simulated cost + eligible prize
  determines viability; unavailable pool or cost means no debit/record.
  Outcome uses SHA-256 rejection sampling over immutable seed digest,
  rule id, successful draw index and actual eligible pool weights, not
  request IDs or failed attempts. The reproducible seed is not a promise of
  cryptographic secrecy from a reader of the source. Receipt records index,
  proof, eligible weights and selected prize. No real money or payment.
- direct_gift {kind:'direct_gift',item,target,direct_attribute}: actual M9
  accepted ownership transfer, specifically confirmed direct relationship
  attribute equals owner, finite escrow reward. Same item/recipient cannot
  trigger twice. M9 modes without actual give action cannot claim gift return.
- training {kind:'training',actor,attribute,unit_attribute,unit,minutes,gain,cap}:
  actual named non-owner resident, explicitly confirmed domain numerical
  attribute and same confirmed text unit; training start creates real
  private session and completion requires actual elapsed M9 time. If the
  resident moved or performed another accepted non-wait action, completion
  is interrupted, no growth. Time-only training is the supported minimal
  rule, not a magic claim or reinterpretation of herb knowledge. Internal
  actor-bound API only; player cannot impersonate resident. Production NPC
  autonomous scheduler still needs separate integration before declaring
  live training actions available.
- cultivation_feedback {kind:'cultivation_feedback',actor,training_rule,
  owner_attribute,owner_unit_attribute,unit,direct_attribute,group,multiplier,cap}:
  real completed domain training receipt (not M9 herb practice, not a spoken
  claim), independently confirmed direct disciple relationship and actual
  group membership at training completion AND claim. Positive realized growth
  times explicit multiplier, limited by confirmed owner cap. Receipt records
  gross/credited/capped and evidence; repeated feedback rejected.

Unconfigured summon remains unimplemented: a future version must create
and schedule a real M9 actor in the core event ledger; no static portrait/name
or prose claims count as a summon.

### Mobile contracts

`domain_ledger.view(kernel,actor)` returns own typed fields, only public
other-entity facts and own recent genuine receipts. Rule DTO has
id/title/trigger/claimed/source/conditions (label/op/expected/current/met),
available/reason. Exchange adds costs(label/key/amount/owned), rewards
(label/key/amount), stock. Draw adds costs, prizes(id/title/weight/stock),
eligible(id/weight/stock). Claim/join/direct_gift/feedback expose a bounded
`eligible_evidence` list with literal evidence and projected owner changes
validated by the pure reducer. No action or payment is performed by preview.
Training rule is explicitly unavailable in player UI.

Player owner action: `apply(kernel,'a',request_id,expected_revision,rule,evidence)`
(exchange/draw evidence null, other rules only verified evidence or claim null).
Internal actor-bound entry only: `apply_actor_training(kernel,actor,request_id,
expected_revision,rule,evidence=None)` starts when null, completes with
{seq:start_revision,id:start_request}; optional cancel:true terminates without
gain. Strict backup reexecution: `replay_command(kernel,cmd,expected_revision)`.
Never expose this internal authority to an arbitrary frontend actor id.
