# Line 2 of a text box

BlueBot's 2026-12-03 Sabrina clip (`20261203T144324Z-sabrina.mp4`) shows a
second row that stays blank, then the box advances:

- `It hurt itself in` without `its confusion!` (`data/text/text_2.asm:1036`)
- `You earned the` without `MARSHBADGE!` (`text/SaffronGym.asm`)
- `Would you like to` without `SAVE the game?` (`data/text/text_3.asm:6`)

The 2026-11-27 rival clip (`20261127T140726Z-rival.mp4`, 14:07:26Z) still
drew both rows. Main at that instant was `066d668a` (12:53:39Z). Lane J at
that instant was `be1f896b` (14:06:15Z). Current `origin/main` is `fafc40fd`
(14:52:30Z the same day). There are no commits on `origin/main` after that.

## Bisect

No commit between `066d668a` and `fafc40fd` changes line-2 draw or scroll.

`git diff be1f896b origin/main` is empty for `Source/ui/dialog.lua`,
`Source/game/gbFont.lua`, `Source/game/eventText.lua`, `Source/game/saveScreen.lua`,
`Source/game/titleIdle.lua`, `Source/battle/battleScene.lua`,
`Source/game/sourceText.lua`, and `Source/game/sourceTextFont.lua`.
`git log 066d668a..origin/main --` those files is empty. The only Source
commits in that range are `55a7da75` (lazy map load), `fa67ddb2` (Hall of
Fame cells), and `2e93fa5a` (credits grid). None of them draw a message box.

The last edit to `dialog.lua` is `f3deb72e` (12:47:47Z, "Play receipt
jingles where pokered's text commands wait"). That is before the rival
clip, so both clips already contain it. It starts the receipt only after
`charIndex == #line` (the whole page, both rows) and does not drop row 16.

`Dialog.paginate` still puts each of the three strings on one page,
`row1\nrow2`. `Dialog:draw` still calls `GbFont.drawString` at GB row 14
and GB row 16 (`Source/ui/dialog.lua`). The save question is the same two
rows in `Source/game/saveScreen.lua`. A host reveal of the current
`Dialog:draw` paints `its confusion!`, `MARSHBADGE!`, and `SAVE the game?`
on row 16 before `currentLine` advances. That check is
`tools/tests/test_lane_e_two_line_box.py` and it is green on this tree.

Culprit commit: none. The drawer that painted two lines in the Nov 27 clip
is the drawer on `fafc40fd`.
