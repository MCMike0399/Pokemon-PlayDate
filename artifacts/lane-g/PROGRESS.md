# Lane G review clips

Clips for review live in this repo, under `artifacts/`. Later review clips go in `artifacts/lane-g-<name>/` and get a line here. `Source/` is not edited for a clip commit.

Main at this note: `352473af4fd2fdf2c490f2298c41761875873003`.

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

`save-prompt.png` is the 400×240 save prompt from `two-line-boxes.mp4` at about 0:02. The YES/NO frame covers the T of TIME, so the line reads IME. `tools/notes/lane-e-save-yes-no-layout.patch` is unapplied. Lane K's `tools/notes/lane-e-yes-no-box.patch` does not draw this prompt.

## Open notes

- `tools/notes/lane-e-the-end-hold.patch` — THE END holds 300 Playdate ticks before the title. `THE_END_HOLD` is already in `Source/game/creditsPlayer.lua` on this main.
- `tools/notes/lane-e-battle-item-use-text.patch` — unapplied. In-battle item text is still `<PLAYER> used <ITEM> on <MON>!`.
- `tools/notes/lane-e-trainer-defeated-text.patch` — unapplied. The defeat line is one row, so row 16 is empty for `ASH defeated GARY!`.
- `tools/notes/lane-e-save-yes-no-layout.patch` — unapplied. The save YES/NO frame still covers TIME. It applies after `tools/notes/lane-e-yes-no-box.patch`. Landing it edits Source/, so E regenerates `docs/validation/coverage-current.json`.
