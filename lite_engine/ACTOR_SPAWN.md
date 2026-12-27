# Independent V030 / TW-domain-3 real actor arrival

Only a new confirmed root with explicitly authored TW-domain-3 configuration
may use this event. Old V029/V028 roots, V1/V2 rule semantics and all historic
hashes remain unchanged. This is virtual game state, no actual money or API.

V3 seed fields match V2 with finite typed domain reserves. A confirmed
one-use summon rule has the normal domain rule envelope, trigger:
{kind:summon,profile,place,initial_inventory}, and closed virtual balance
cost + matching reserve credit. Profile fields are exactly name, occupation,
nonempty aspirations, personality (bounded trust/assertiveness/cooperation/
resilience), values, fears, curiosity, prudence and preferences. These are
original explicit independent traits, not pre-decided obedience, group
membership, knowledge, actor controller commands or hidden global facts.
The M9 ordinary initial inventory must be funded by the real existing
civilization.reserves[place] (never legacy merit); initial cash is zero.
A V3 portable external source must additionally declare exact
domain_config.m9_reserves, mapping known place IDs to nonnegative ordinary
stock; no invented supply and no auto-configuration from prose.

Player API remains domain_ledger.view(kernel,'a') and
apply(kernel,'a',request_id,expected_revision,rule,evidence=None).
The preview checks actual availability without executing. Stable actor ID
comes from immutable seed and rule ID (not request ID). A single atomic
actor_spawn event contains both cost receipt and deterministic actor
registration. All prior event hashes are retained. Idempotent request replay
never charges twice. Insufficient funds/location/finite stock/new actor limit
stops without state changes.

Actual M9 state reducer creates actor, cognition at current world time,
private memory/inbox, empty beliefs/history and social ties, physical
position/account, private civilization identity/inventory/knowledge and
optional practice state. Supplies transfer from material reserves with
conservation; no currency minted, no forced alliance or group membership.
The owner and the actual arriving resident receive one scoped arrival
observation. Other residents' private inventory/profile are not revealed.
The next normal autonomous batch includes the new person and uses the
configured rule/ultra/multi decision routing. Only the rule's name/place/ID
are public owner receipt fields, not the NPC template or inventory.

Original Kernel and FastKernel reconstruct the same state; domain replay
rederives the entire spawn spec and validates domain before/after digest,
transaction result and actual material reserve. world_backup strict
re-execution includes actor_spawn and calls the same replay_command.
A resealed corrupted event cannot bypass causal replay. V030 backups with
new spawn events must be opened using a compatible V030-or-newer engine.
The native envelope remains backwards compatible with older no-spawn
streams; the old engine correctly rejects unknown new events.

Narrative actor_spawn facts derive only from actual event references.
A separate owner-only E fact states genuine settled owner currency cost,
not the NPC's finances or private reserve. Past-window FastKernel retains
earlier spawn identities for later facts. No forced allegiance, private
profile or finances in player prose. Future Android integration should use
verified current actor table rather than only root actors and select actual
known nearby people. This is an independent backend/source increment,
not a published Android APK.

Synthetic tests test_actor_spawn.py use author-confirmed fictional fixture,
actual portable initialization, finite stock/cost, actual autonomous
decisions (including private model fixture for new NPC), strict native
export/import, exact hash/state replay and tamper rejection.
No real private source/saves, no actual provider/model use.
