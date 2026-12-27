# V029: genuine timed skill practice (standalone incremental patch)

No new cultivation realm, magic or combat power is claimed. New WGS draft
worlds register `TW-practice-1` only for existing skill→job/recipe/experiment
chains. Ordinary cultivation's novice candidate receives introductory herb
knowledge (180/1000) explicitly at confirmed world creation. Other inhabitants
have existing independent skills and motives. Other templates retain existing
knowledge; a learner must actually receive a known skill before practicing.
Imported/old worlds lacking the optional registry remain unchanged.

- `civ_practice(topic)` starts a local, known, available course and consumes
  exact ordinary materials. Start does not increment understanding. Old
  immutable records and ordinary currency/merit rules are untouched.
- The private `practice_session` has a real start/end simulation time. The
  scheduler includes its due time. While practicing, actors can wait or
  explicitly cancel; the original materials are not refunded. NPCs wait under
  deterministic rules without extra provider calls. Private sessions and
  completion records never enter another actor's packet or reader history.
- The real completion transaction records understanding, status, sources and
  attempted material expenditure; the next milestone clamps growth. Body
  needs can prevent all growth. Actual simultaneous teaching is credited as
  teaching; if it already met the stage, practice adds no points and reports
  stage_met_elsewhere. Practice doesn't set any long-term goal done.
- Knowledge thresholds directly unlock existing work, recipe and experiment
  requirements. The example ordinary cultivation course raises 180→290→400
  over two independently settled sixty-minute sessions using two herb units.
  At 400 existing herb care labor becomes available.
- `practice_preview(packet,topic)` returns the player's visible maximum training
  sessions, maximum materials, target and minimum funds needed. It does not
  call a model or spend resources. Only after a human explicitly selects
  "until stage" pass `advance(...,until_stage=True)`; each batch rechecks and
  stops on stage, lack of funds/body, new visible events, bounds, or cancel.
  A normal practice selection completes a single session; waiting an existing
  session resumes without automatic extra repetition. A scene plan treats
  practice or cancel as a terminal boundary and counts materials.
- Fixed skill cards include actual duration/target/progress and last result;
  narration states recorded start vs completion separately. No fake ranks.
- This patch includes source and tests, not Android/APK integration. UI must
  display the preview cost ceiling and obtain explicit stage authorization
  before invoking until_stage. No real paid model/network was used.
