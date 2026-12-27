# V028: bounded automatic continuation

`advance(w, actor, action, expected_revision, repeat=1, max_batches=12,
max_minutes=720, cancel=None, on_commit=None, max_model_batches=4)`
is called after the mobile API binds actor to its authenticated save and
validates the chosen action. It never accepts a model-generated action queue.
The existing scheduler and commit log are authoritative.

- Move: one explicitly selected adjacent destination; natural wait batches
  follow until the existing world busy period actually ends. Does not invent
  new destinations or choose a route to an unseen location.
- Rest: one chosen rest, wait until physically rested (fatigue <= .16), then
  wake. Arrival or waking is a decision point, and further actions are not
  implied.
- A plain wait is one batch, unless already traveling or asleep. In that
  case wait resumes the mechanically determined existing process.
- Work/produce/experiment may repeat only with explicit finite user count.
  The count is a ceiling. Each action remains in the visible catalogue and
  checks actual resources and prerequisites. Experiment success or failed
  hypothesis stops; no extra unapproved research materials or claimed
  breakthrough. The current release does not yet implement cultivation
  realms or a new practice system.
- New directly observed event or nearby contact, incoming known ledger
  event, urgent needs, actual conflict, budget/provider failure, time/batch
  cap and cancellation stop. A known pending direct stimulus is delivered
  before another repeated resource-consuming action. New events observed
  after a simultaneous committed batch stop subsequent progression.
- Hard bounds: <=24 batches, <=1440 simulated minutes, <=12 explicitly
  repeated actions. Default 4 online model batches, and Meter remains the
  actual per-call cost gate. Online initial batch always uses configured
  mode; subsequent quiet batches without important awake residents use
  clearly labeled routine-rule routing. Relevant awake resident, nearby
  interaction, fresh stimulus, unfinished private goal or urgent drive
  preserves model routing. Multi mode uses each actor's own packet.
- All settled batches are real; no special rewrite of the existing log or
  state schema. Each commit checks the preceding revision. A duplicate
  request with its original revision is rejected. Reopen can explicitly
  resume still-busy travel/rest, never silently repeat an unfinished plan.
- `TW-advance-1` output contains only player actions/statuses, aggregated
  route/decision counters and true committed range [before exclusive,
  through inclusive]. No remote actor packet or hidden observation appears.
  Generate one literary episode for that range, not one per internal batch.
  Cancel stops future work; already committed data persists. Provider
  failure cannot forge a successful model action or consume unrecorded
  tokens; Meter separately settles actual reported usage.
