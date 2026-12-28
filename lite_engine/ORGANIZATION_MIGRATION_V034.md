# V034 historical organization migration

Independent experimental patch. It preserves the original portable root
and source hashes, original actors, locations, assets, private states,
balances and previously committed history. It does not reconstruct an old
saved world or randomly create anonymous members.

## Existing behavior and scope
Portable normalization already retains source sect name, known location,
named members with source roles/paths and source aggregate disciple counts.
The previous compiler intentionally creates an empty native group map;
this patch introduces a distinct append-only `civ_org_migration` event
to register the previously existing source organization after owner review.
It is neither a new formation nor a new actor joining. No M9 action reward,
ordinary membership counts, history receipt, skill, contribution, trust,
affinity, intimate connection, or direct-disciple binding is fabricated.

Supported first scope is the confirmed original **structured external JSON**
sect archive with a named current player leader (same organization named
in role), known actual HQ location and named source member rows. Generic
organization summaries, model-extracted prose, unknown HQ, conflicting or
ambiguous leadership, role candidates and strangers stay archival. A
generic source role such as "长老" or "亲传弟子" may appear in the source
named candidate list, but the user must explicitly confirm its association
with this organization before registration; labels are not live authority.

## API
- `organization_import_inspect {id,revision}` always local; returns
  source organizations, actual eligible named roster (ID, visible name,
  original role and source_path, explicit association or requires user
  confirmation), source digest/portable digest, reported counts,
  location and blocked reasons. Also owner migration receipts.
- `organization_import_preview {id,revision,org_id,members:[actorID,...]}`
  requires unique named source IDs, own actual founder included. No
  unlisted actors accepted. Returns exact candidate including selected and
  excluded members and role/authority, historical counts, actual confirmed
  operational roster count, name/actual HQ, no-source-funds/treasury-lock,
  source/portable SHA-256, base revision and previous civilization digest;
  confirmation token binds exact candidate to root, world and revision,
  expires after 10 minutes.
- `organization_import_confirm {id,revision,token,request,candidate_sha256,
  source_digest,confirmed:true}`: atomic execution. Reuse of original
  identical request returns original receipt; a different request ID
  cannot migrate the same source even if the live organization later
  dissolves. Wrong source, stale revision, edited parameters, unconfirmed,
  owner missing or invented candidate fails closed.
- `read.organization_migrations` records actual completed registrations.
  The native group uses source org ID/name, actual HQ, current founder/member
  authority and exact explicitly confirmed member IDs. The technical M9
  `founder` authority here is current confirmed source leader, **not a
  statement about historical founding**; timestamp is runtime registration,
  not an unknown original formation date. Other source titles remain archival
  labels and do not grant permissions, direct-disciple binding, or new skills.
  Non-owner members see their own archived role label only, not other actors'
  private source claims. Current group member count is distinct from historical
  disciple counts. Fewer than 2 confirmed named members leaves native group
  proposed until actual independent joining; no anonymous actor is generated.

Unknown source treasury does **not** become zero in the historical/domain
archive. The separate native operational vault starts empty, no previous
assets move, and conservative treasury_lock requires existing real
governance rules to change access. Actual positions/routes are untouched.
This does not resolve unknown locations or create geographically missing
paths. Once mapped, existing organization members continue independently and
may leave; actual V5 configuration can explicitly reference the stable
group, and all future direct relationships require actual NPC consent.

Native `Kernel.state` and FastKernel verify rederive the event from the
immutable source root, exact candidate, prior real state and current log
cursor. Strict native backup and standard Portable runtime capsule replay
retain the event and audit records, including V1 snapshots. Re-sealing a
forged member list does not make it valid.

Tests are entirely synthetic, including 500 declared disciples versus only
2 selected actual members and unchanged original actor count, unknown source
leader or location, unconfirmed/forged/stale attempts, duplicate requests,
no new-join reward, lossless V1 native+Portable replay, V1→author V5 enable,
independent NPC consent and subsequent departure, and V5 Portable replay.
No actual private archive, live DeepSeek, Codex, or APK build.

## V034 follow-up: historical predecessor vs active organization

New event/candidate schema `TW-org-migration-2` recognizes only verified
explicit archive death status. Never infer death from leadership
generation, older age, missing location alone or narrative text.
An explicit current death status (e.g. 已故) or unambiguous same-month
date and death word earlier than the archive's current day, corroborated
by unknown position, not in the current scene and no current dialogue,
marks a named historical source role as non-eligible. No conversion
between calendars, same-day time guessing, cross-month/year assumption,
negation, suspected death or contradictory present-scene evidence.
Ambiguous simultaneous leadership still blocks migration. The original
actor/raw archive/source role remain intact; historical candidate detail
`historical_members` explicitly records the source role, exact status
and source path, current source date, and reason. Owner confirmation
cannot manually select such a historical actor. The original member
count remains unchanged and is distinct from runtime roster. No claim
is made about actor life-cycle simulation outside the verified organization
membership projection. Previously emitted `TW-org-migration-1` records
retain their exact old revalidation semantics, including strict Native
replay, rather than rewriting history.

Synthetic predecessor tests verify two-generation source roles with
explicit deceased status, verified same-month earlier date, versus living,
unknown, rumored, negative, future/same-day ambiguous dates, and conflicting
known present location; actual historical actor and source bytes remain
preserved; candidate selection of that historical actor is rejected.
Native and Portable restore match exact V2 state; old V1 event replay
matches original event/state.
