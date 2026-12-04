# Lane G review clips

Clips for review live in this repo, under `artifacts/`. Later review clips go in `artifacts/lane-g-<name>/` and get a line here. `Source/` is not edited for a clip commit.

Main at this note: `652f49f8e3bbbd06a4055ca924cc67ae879b8d22` (`3b22ef89` is an ancestor).

## `artifacts/lane-g-two-line/`

`two-line-boxes.mp4` is one 400×240 Simulator capture, real A presses, two seconds on each of the six frames, in this order:

- `party-prompt.png` — `Use item on which` / `#MON?`, both rows inside the box.
- `save-question.png` — `Would you like to` / `SAVE the game?`. The info box shows player ASH.
- `item-use.png` — `ASH used POTION` / `on MEWTWO!`. The name is ASH, not RED. The second row is the extra `on <MON>!`.
- `rival-defeat.png` — `ASH defeated GARY!` on row 14. Row 16 is empty. GARY is the rival, not BLUE and not the player.
- `confusion-hurt.png` — `It hurt itself in` / `its confusion!`. Both rows are drawn.
- `marsh-badge.png` — `You earned the` / `MARSHBADGE!`. Both rows are drawn.

## `artifacts/lane-g-credits-r2/`

Frames from a Continue of a champion save through the Hall of Fame and the credits. No mp4 in this set.

- `title-menu-ready-display.png`, `continue-summary-display.png` — title, then the Continue summary.
- `champion-before-save-display.png`, `champion-save-confirm-display.png`, `champion-saved-display.png`, `champion-continued-display.png` — the champion-room save, then the resumed room.
- `hall-landed-display.png`, `hall-oak-display.png` — the Hall of Fame PC.
- `hof-tentacool-display.png`, `hof-charizard-display.png`, `hof-rhydon-display.png`, `hof-red-display.png` — the four Hall of Fame cards.
- `credits-scroll-start-display.png`, `credits-scroll-mid-display.png`, `credits-page-display.png` — credits scroll and a page turn.
- `the-end-display.png`, `the-end-fade-display.png` — THE END, then the fade.
- `title-after-credits-display.png` — the title after the credits return.
- `continue-e-live.png`, `e-acute-before.png`, `e-acute-after.png`, `e-acute-before-after.png` — the Continue `é` crop beside pokered tile `$BA`.

## `artifacts/lane-g-save-yes-no/`

`save-prompt.png` is the 400×240 save prompt from `two-line-boxes.mp4` at about 0:02. The YES/NO frame covers the T of TIME, so the line reads IME. That overlap was ruled faithful. `SaveTheGame_YesOrNo` is `hlcoord 0, 7` with YES/NO `two_option_menu 4, 3`, so `textBox(0, 7, 4, 3)` is the outer box columns 0–5, rows 7–11. TIME is column 5 row 8, the right border. The layout note was dropped.

## `artifacts/lane-g-fly/`

`fly-cities.mp4` and the `land-*.png` frames are one Simulator session, real party-menu presses, no reboot. Cerulean and Celadon both land, then the flight home to Pallet. `heap.md` is the `collectgarbage("count")` table against the 9216 KiB guard. Every landing is above 9216 KiB and the trace peak stays 13456.534 KiB. The only `not enough memory` is the harness publishing its command log after that return.

## `artifacts/lane-g-learn/`

`learn-forget.mp4` holds each 400×240 frame for one second. The shots are real A and Down presses in one Simulator session. A lane fixture puts Squirtle at level 7 with Bide, Tackle, Tail Whip, and Withdraw, grants XP to level 8, and the same path puts Venusaur at level 42 with Petal Dance, Razor Leaf, Sweet Scent, and Vine Whip, then grants XP to level 43. Squirtle's third pass says NO and abandons Bubble. Compared with pret/pokered `af519899` `engine/pokemon/learn_move.asm` and `data/text/text_4.asm`.

The six TryingToLearn rows, `Which move should` / `be forgotten?`, `Abandon learning` / `<MOVE>?`, both DidNotLearn rows, `<MON> forgot` / `<OLD>!`, and `<MON> learned` / `<NEW>!` match the pokered line breaks.

| Frame | What is on screen | pokered | Mismatch |
| --- | --- | --- | --- |
| `sq-ask-1.png` through `sq-ask-5.png`, `vn-ask-1.png` through `vn-ask-5.png` | System-font box, black from y=180 through y=239. No ▼. | MESSAGE_BOX cols 0–19, rows 12–17 (y=156, h=78). Text at (1,14) and (1,16). Pages 1–5 are `cont` or `para`, so ▼ is at (18,16). | Box, font, and ▼. |
| `sq-ask-6.png`, `sq-ask-no.png`, `vn-ask-6.png`, `vn-ask-no.png` | Same y=180 box. YES/NO is `menu:draw(300, 184, 92, 52)`, single-spaced, hollow cursor, covering the right of the question. | Last page is `done` (no ▼). YES/NO is `hlcoord 14, 7`, inner 4×3: x=280, y=91, w=120, h=65. YES (16,8), NO (16,10), cursor column 15. | Box and YES/NO. The missing ▼ on this page is faithful. |
| `sq-moves.png`, `sq-moves-down.png`, `vn-moves.png`, `vn-moves-down.png` | List at (80, 84, 308, 88) with `NAME pp/max`. The question is the y=180 box. | List is `hlcoord 4, 7`, b=4, c=14: x=80, y=91, w=320, h=78. Names only, text column 6, rows 8–11, cursor column 5. `WhichMoveToForgetText` is `done`. | List origin, size, PP, and the question box. |
| `sq-confirm.png`, `sq-confirm-no.png`, `vn-confirm.png`, `vn-confirm-no.png` | `Forget BIDE and` / `learn BUBBLE?` and `Forget PETAL DANCE and` / `learn GROWTH?`, same YES/NO. | The list writes the move. There is no Forget-and-learn page. Next is `1, 2 and...`, then `1, 2 and... Poof!` on that line. | Extra prompt. `Forget PETAL DANCE and` is 21 characters. |
| `sq-after-1.png`, `sq-after-2.png`, `vn-after-1.png`, `vn-after-2.png` | GB message box (bbox y=158–232). `SQUIRTLE forgot` / `BIDE!`, `SQUIRTLE learned` / `BUBBLE!`, and the Venusaur Growth / Petal Dance pair. No ▼. No `1, 2 and...`, ` Poof!`, or `And...`. | `_ForgotAndText` then `_LearnedMove1Text`, with ▼ on the para and prompt pages, after the poof pauses. | Missing poof pages and ▼. The two rows that do print match. |
| `sq-abandon.png`, `sq-abandon-no.png` | `Abandon learning` / `BUBBLE?` in the y=180 box, same YES/NO. | `_AbandonLearningText` is `done` in MESSAGE_BOX, then the same YES/NO at (14,7). | Box and YES/NO. No ▼ is faithful. |
| `sq-did-not-1.png`, `sq-did-not-2.png` | GB box. `SQUIRTLE` / `did not learn`, then `did not learn` / `BUBBLE!`. No ▼. | `_DidNotLearnText` uses `cont` then `prompt`, so both pages have ▼. | ▼ only. The words and breaks match. |
| every field frame | The screen above the box is white. | `LearnMove` calls `SaveScreenTilesToBuffer1` and prints over that screen. | The field path still clears white. |

`tools/notes/lane-e-learn-forget-boxes.patch` draws MESSAGE_BOX in the GB font, ▼ at column 18 row 16 on `cont` / `para` / `prompt`, YES/NO at `hlcoord 14, 7` (YES row 8, NO row 10, solid ▶ in column 15), and a names-only list at `hlcoord 4, 7`. It does not clear the screen, so the field or battle already drawn stays behind the box. `tools/notes/lane-e-learn-forget-sequence.patch` drops the Forget-and-learn page. `1, 2 and...` and `1, 2 and... Poof!` use `text_pause`: 30 DelayFrames, which is 15 Playdate ticks, then the next page with no new A. `SFX_SWAP` plays as Poof appears, and `And...` follows the forgot page. Landing either note edits `Source/`, so E regenerates `docs/validation/coverage-current.json`. `test_live_learn_box_keeps_the_pokered_screen` and `test_live_poof_auto_advances_without_input` fail on live `Source/`. The patched-tree tests pass after `git apply --check` with no `--3way`. `MallocPoolSize` stays 16645684.

## `artifacts/lane-g-landed/`

Real A, Down, and B presses in the Simulator, compared with pret/pokered `af519899`. `MallocPoolSize` stays 16645684.

| Item | Verdict | Frames |
|---|---|---|
| YES/NO at `hlcoord 14, 7` | Not faithful. The nurse menu box is columns 14–19, rows 7–11, and the cursor is the solid ▶. YES is row 8. NO and its cursor are row 9. `PlaceString` `<NEXT>` is two rows unless `BIT_SINGLE_SPACED_LINES`, and `YesNoChoice` does not set that bit, so NO is row 10. The learn prompt's own YES/NO already uses row 10. | `yes-no.png`, `yes-no-no.png`. The learn box is `learn-ask-6.png`. |
| Learn / forget, Poof, `SFX_SWAP` | Faithful. MESSAGE_BOX over the bedroom. Ask pages, names-only list, then `1, 2 and...` advances to `1, 2 and... Poof!` with no new A. The forgot page has ▼, then `And...`. The installed cue is `SFX_SWAP` (`SFX_Swap_1`), played as Poof appears. | `learn-ask-1.png`, `learn-ask-6.png`, `learn-moves.png`, `learn-poof-1.png`, `learn-poof-3.png`, `learn-poof-5.png`, `learn-and.png` |
| Hall card type names | Faithful. Oddish shows `TYPE1/` `GRASS` and `TYPE2/` `POISON`. Abra shows `TYPE1/` `PSYCHIC` and no `TYPE2/`. | `hall-oddish.png`, `hall-abra.png` |
| Battle type name | Faithful. The move box reads `TYPE/` `PSYCHIC` `10/10` for Psychic. The word is `names.asm`, not `PSYCHIC_TYPE`. | `battle-type.png` |
| Bag ¥ tile | Faithful. The balance is the charmap ¥ tile and `3000`, not a system-font dollar. | `bag-yen.png` |

`tools/notes/lane-e-yes-no-rows.patch` moves that shared NO row to 10. At that capture, `test_live_yes_no_puts_no_on_row_10` failed on live `Source/`. `test_note_applies_cleanly_and_puts_no_on_row_10` passed after `git apply --check` with no `--3way`. Landing it edits `Source/game/gbFont.lua`, so E regenerates `docs/validation/coverage-current.json`.

`yes-no.png` and `yes-no-no.png` are that earlier capture. Main `6751d432` includes `7e5d494e`. A later Simulator pass, real A then Down, opens the Viridian Center nurse and the Pewter Mart quantity confirm. Both use the shared box. YES is row 8, row 9 is blank, NO is row 10, and the solid ▶ sits in column 15 on the selected row. The nurse box and the mart box are the same pixels, and those rows match the learn prompt in `learn-ask-6.png` and pokered `YesNoChoice`. Faithful. Frames: `yes-no-nurse-yes.png`, `yes-no-nurse-no.png`, `yes-no-mart-yes.png`, `yes-no-mart-no.png`.

## Open notes

- `tools/notes/lane-e-yes-no-rows.patch` — landed on this main. The nurse and the mart confirm put NO on row 10.
- `tools/notes/lane-e-learn-forget-boxes.patch` — landed on this main. The new capture matches the box, the list, the arrow, and the saved field.
- `tools/notes/lane-e-learn-forget-sequence.patch` — landed on this main. Poof auto-advances and `SFX_SWAP` is the installed cue.
- `tools/notes/lane-e-the-end-hold.patch` — THE END holds 300 Playdate ticks before the title. `THE_END_HOLD` is already in `Source/game/creditsPlayer.lua` on this main.
- `tools/notes/lane-e-battle-item-use-text.patch` — unapplied. In-battle item text is still `<PLAYER> used <ITEM> on <MON>!`.
- `tools/notes/lane-e-trainer-defeated-text.patch` — unapplied. The defeat line is one row, so row 16 is empty for `ASH defeated GARY!`.
