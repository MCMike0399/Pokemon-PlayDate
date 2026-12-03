# Lane K progress, Cerulean thief trigger

`git ls-remote origin refs/heads/main` at the handoff was `1284a8d232324bf6065f01e378e2ed288f2e76a5`. `543f7b00` is an ancestor. A later fetch is `f8ff20897b2b801d6f062772f1249e2a091ec986` (Cerulean owner pin). Both were merged normally. The repro is still red after the second merge: `lane-h hidden retriggered pokered:CERULEAN_CITY:objects:2 at 30,7`. Pool stayed `16645684`. No `Source/` edits on this branch. PR #9 was not touched.

## Handoff

`tools/notes/lane-e-cerulean-thief-trigger.patch`

`tools/tests/test_lane_e_cerulean_thief_trigger.py`

- `test_pokered_skips_coords_after_the_beat_event` passes. pret/pokered `af519899` `scripts/CeruleanCity.asm` checks `EVENT_BEAT_CERULEAN_ROCKET_THIEF` before `CeruleanCityCoords1` (`30, 7` and `30, 9`). `scripts/CeruleanCity_2.asm` `CeruleanHideRocket` hides the object with `TOGGLE_CERULEAN_ROCKET`.
- `test_beaten_or_hidden_rocket_does_not_retrigger` is red on this tree. Lua reports `lane-h hidden retriggered pokered:CERULEAN_CITY:objects:2 at 30,7`. The same call fires at `(30, 9)`, and it also fires when only the beat event is set. `CeruleanRoutes.check` still asks `trainerDefeated` alone.

Lane H's continue save is `artifacts/lane-h/cerulean-thief-seq5.json` on `cursor/lane-h-postgame` `49d167bd` (sequence 5, checksum `9ad49dae`). The file is still in Cerulean Cave. Its quest flags set `TOGGLE_CERULEAN_ROCKET` and do not set `EVENT_BEAT_CERULEAN_ROCKET_THIEF`. `trainerFlags` has no `pokered:CERULEAN_CITY:objects:2`. The probe builds that flag state. An unbeaten, visible rocket still starts, and the rival tiles still start while the rocket is hidden.

`git apply --check` passes with no `--3way`. Both tests pass after `git apply` in a temp tree. The missing actor is why the live event fails (`absent-source-trainer`, box "The event could not complete. A / B: Back") and the next explore frame starts it again.

Lane E: regenerate `docs/validation/coverage-current.json` when landing the patch. `fingerprint()` hashes every Source file, so the matrix goes stale until that snapshot is reviewed.

## Clip

`artifacts/lane-k/cerulean-thief.mp4` is the framebuffer clip from that H commit (`3cafa8d3856e6de2236d2778438ae9373e6324c6294258b02723c95fd56b118a`). 0.53s, 400x240, gbrp. Cerulean `(30, 9)`, the failed-event box, rocket not on screen.
