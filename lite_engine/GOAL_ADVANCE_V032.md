# V032: Explicit, resumable practice-stage goals
Independent development delta based on V031 integrated source. No APK
or real DeepSeek requests performed.

## Player contract
- `read.practice_goals`: zero or more actual registered, player's own
  visible practice courses. Absent/unconfigured skills are not shown.
- `practice_goal_preview {id,revision,topic}`: always local, read-only.
  Returns a single-use, world/root/revision-bound 10-minute token and
  goal (`current,target,already_paid_session,active_remaining_minutes,
  max_new_sessions,max_materials,max_training_minutes,
  can_reach_with_initial_budget`). Topic may be omitted only if an existing
  active practice session supplies it. The completion prediction is about
  current resources, not a guarantee.
- `act {id,revision,practice_goal_token,confirmed:true}`: only the exact
  previewed goal; mutually exclusive with free speech, a scene plan,
  ordinary action or proposal. The backend, not the caller, reconstructs
  the action. Explicit confirmation covers only the displayed amount of
  additional materials. A stale, expired, modified or reused token cannot
  trigger a second start. Preview never calls a provider.
- `advance.practice_goal`: actual current/target understanding, count of
  newly started sessions, authorized maximum, active session flag,
  and whether a previous session was already paid. `practice_completed`
  includes a completed previously paid session when resumed.

## Safety
No persistent automatic jobs. The user must explicitly start/resume.
A running session waits mechanically; if interrupted, already consumed
material is not returned by inventing a cancellation. Additional sessions
revalidate actual visibility, prerequisites, target, needs, materials and
the original explicit ceiling. By default, <=12 real batches, <=720
simulated minutes, <=4 actual online model batches (meter also gates
actual monetary budget). No stage continuation beyond the chosen target.
A directly due player stimulus is delivered before even the first new
paid session in stage-goal mode. New interaction, time/batch/model,
resource, actual conflict, growth bottleneck or cancellation stops
future work. Every committed batch remains in the original M9 log;
NPCs continue on their independent natural scheduler, no skipped time.

Known limits: actual registered knowledge/skill understanding, not
cultivation realm or breakthrough beyond implemented rule thresholds.
Worlds imported without a curriculum do not acquire one automatically.
Urban work/research/travel retain their existing bounded behavior.
Android UI must display the preview, real material units and time/model
limits before confirming; no UI integration performed in this delta.

Verification: existing practice tests 6/6; new tests 4/4 cover cultivation
and sci-fi actual mobile resume + original native replay, direct event
pre-spend, paid-session material exhaustion and true urban paid work.
