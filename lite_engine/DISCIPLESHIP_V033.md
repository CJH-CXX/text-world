# V033 isolated experimental TW-domain-5 consensual disciple ledger

No existing save is changed. V1–4 retain their previous semantics. V5 is an
explicitly confirmed portable root configuration, not an inferred setting
from a story. The root seed adds only this registered policy to V4:

```json
{
  "group":"actual_registered_m9_group_id",
  "max_pending":3,
  "max_disciples":4,
  "qualification":{"kind":"domain_attribute","key":"confirmed_numeric_field","minimum":5}
}
```

The qualification kind can instead be `knowledge` with a real registered
M9 topic and threshold 1–1000. A numeric domain attribute must be known
and confirmed; a text realm name, unknowable numerical cultivation, or
an organization mentioned in source prose is not proof. The qualified
master must be the actual group founder, both must already be actual
members of the active group, physically co-located at the group's real
location. Joining remains a separate actual autonomous M9 action.
The invitation cannot add a member, confer skill, change loyalty or
affinity, or charge money.

## Real player flow

- `domain_ledger.view(k,"a")` (also `read.domain`) adds
  `eligible_disciple_targets` (only actual eligible local actors),
  `discipleship_policy`, `disciple_offers` (all pending plus recent
  terminal), `disciple_bindings`, and `disciple_receipts`.
- `domain_disciple {id,revision,request,operation:"invite",target,confirmed:true}`
  and cancellation `{...,operation:"cancel",offer}` are owner-bound
  and forced offline at the mobile bridge. They never call a model.
  They return `disciple_receipt`, `disciple_committed`, actual owner view.
- A pending invitation is not a binding. The actual addressed independent
  NPC alone receives `disciple_inbox` in a private decision packet; the
  ordinary M9 turn may choose `domain_disciple_response {kind,offer,accept}`.
  The kernel validates actual responding actor and simultaneous world
  constraints before settling. An unauthorized or stale action is not
  accepted. The offline conservative rule declines, not fabricates consent.
- A real acceptance appends a private receipt and active binding. Negative
  answers and cancellation are real and do not produce any binding. No
  duplicate pending or accepted invitation, max three requests per target
  with 1440 world-minute cooldown after refusal/cancellation, and a
  capacity check includes pending slots. Leaving the actual organization
  or dissolution ends the direct relationship. Rejoining alone does not
  rebind it, and no automatic lifetime retry is implemented.

### Explicit finite rewards and feedback
`disciple_accepted` trigger has exact fields kind,target,group;
rule is once:true, conditions verified, effects are ordinary finite
reserve-backed reward transfers as in V2. Only an actual accepted
batch receipt ({seq,id:offer}) in current active binding is eligible.
Same target+group cannot be claimed through another rule; no automatic
reward on invitation or ordinary organization join.
V5 `direct_gift` and `cultivation_feedback` require
`direct_attribute:"registered_disciple"`, never a text attribute
declared to be a master. Actual binding must predate the relevant
accepted gift or actual domain training start and remain active.
Feedback additionally checks existing actual training unit, completion,
elapsed time, actual group, multiplier, cap, nonduplicate receipt.
The internal actor-bound timed domain-training interface was previously
implemented, but routing new domain-training actions from production
NPC models is still a future task. The tests bind that trusted internal
actor entry point explicitly. Ordinary native NPCs still autonomously
act, and real existing M9 practice remains independent. This patch
does not invent a production cultivation schedule or interpret herb
knowledge as cultivation.

### Future explicit V1–4 upgrade (not implemented here)
Do not rewrite an existing root or mutate archive fields. Use a new
audited `domain_rule_config` version-transition event, with owner-bound
one-use confirmation, base revision/hash, old/new schema and canonical
candidate digest, explicit V5 policy, preserved existing reserve asset
amounts, receipts, gift escrow/accounts, prior rules and event evidence.
V1–3 need explicit V4 gifting policy and genuinely funded existing
reserve declarations; no added rewards or quantity defaults. Validate
the new seed before commit and append-only replay, and initialize only
an empty V5 disciple-offer/binding/receipt ledger and counter. Existing
accepted historical author records remain archival facts; old V4 direct
attribute triggers cannot silently become real new accepted bindings:
new V5 rules require separately confirmed actual NPC acceptance.
An explicit migration policy must preserve prior historical rule receipts
and decide future eligibility without deleting them. Existing unknown or
text fields stay unknown until an actual confirmed numeric qualification
is supplied. Group identifiers must be actual canonical IDs. Existing
rule_config V1–4 tooling is not yet a V5 migration implementation.

Native strict replay and standard Portable runtime capsule reproduce the
same state; the V5 state and private runtime receipts are persisted only
in authorized owner backups, not passed in other NPC packets. Actual
recipient and master receive observation and factual chapter references;
third-party viewers and God presentation do not receive private invitation
facts. Runtime summary and actual acceptance remain distinct from prose.

## Verification
5 new actual synthetic tests incl mobile invite/cancel with confirmation,
real independent same-scene join/accept and refusal, no player impersonation,
qualification, explicit finite claim, no duplicate or retroactive training
feedback, autonomous departure termination, participant-only facts,
strict native + Portable capsule roundtrip, and re-sealed forged receipt
rejection. 17 earlier domain tests and 4 arrival tests passed. No private
user archive, live DeepSeek, Codex, or APK release.
