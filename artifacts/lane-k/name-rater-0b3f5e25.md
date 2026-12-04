# Name Rater fix 0b3f5e25 against main b456876f

`0b3f5e2571f8a7e401bf282d7989a3128b80b074` is not an ancestor of main.
`git merge-base --is-ancestor 0b3f5e25 b456876fe9072c62ffa2ff7d71d03d6419543067`
exits 1. The commit's parent is `b456876f`. It is the tip of
`cursor/lane-e-name-rater-bounds-f857`. Its only Source change is the
facing-tile guard in `Story.tryNameRater`.

Pool `MallocPoolSize=16645684`. SDK 3.1.2. Real input is the harness
`press` / `dismiss` path. Build `83a07419` is the lane-k merge of
`b456876f`; `git diff b456876f 83a07419 -- Source/game/story.lua` is empty.

## Celadon Mart elevator, off-map tile

Red stands at `(5, 3)` facing down in `kanto_celadon_mart_elevator`.
That tile is the padded warp (`source (1, 3)` plus padding 4) on the
bottom row of a height-4 map. Pressing A faces `(5, 4)`.

On `b456876f` the press dies:

`runtime error: world/zone.lua:125: zone coordinate outside bounds`

`Zone:sourceEventsAt` asserts before the overworld's inside-map check.
Player at the crash: `x=5 y=3 facing=down`, zone
`kanto_celadon_mart_elevator`, root `overworld`. Session
`2dcadbae22af49998af5c0d1d5a9b9e4`. Outcome `ok: false`.

Frames: `elevator-b456-before-display.png` (standing on the mat) and
`elevator-b456-failure-display.png` (the same frame; the assert stopped
the runtime).

With the `0b3f5e25` guard applied on that same Source, the same fixture
and the same A press stay in the overworld at `(5, 3)` facing down.
Session `0ce93da86ff3457a96b86d2aa488297e`. Outcome `ok: true`.
`elevator-fix-after-display.png` is the frame after the press. Two
earlier boots of that tree died in `dev/catalog.lua:177` (`not enough
memory`) before `initialize.ready`. The third boot is the one above.

Elevator result: fail on `b456876f`, pass with `0b3f5e25`.

## Name Rater rename, real input

House `kanto_name_raters_house`. The rater object is runtime `(7, 3)`.
The tile to his left is blocked, so Red stands at `(7, 4)` facing up
and presses A.

The script reached the real screens:

- `rater-yes-display.png` — "Want me to rate the nicknames of your POKEMON?" with YES selected. A accepts.
- `rater-keyboard-display.png` — `SQUIRTLE NICKNAME?`, cursor on A.
- `rater-ace-display.png` — the name field is `ACE`. A, right, right, A, right, right, A.
- Then down to the bottom row, right onto `ED`, A to submit.

`rater-come-display.png` is the next screen: "Fine! Come any time you like!"
There is no "has been renamed ACE!" page. `pokemon` still reports
`squirtle lv12`.

`NameRater.present` sets the phase to `decent` in `NameRater.inspect`.
The "How about it?" yes path opens the keyboard and never calls
`NameRater.answer(state, true)`, which is what moves the phase to `what`.
`NameRater.rename` returns the current phase unless it is `what`, so a
submitted string takes the come branch. `0b3f5e25` does not change
`NameRater.present` or `NameRater.rename`.

Rename result: fail on `b456876f`. The bounds commit does not cover it.
