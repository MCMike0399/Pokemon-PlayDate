# SPECIAL THANKS clips TATSUYA HISHIDA

pret/pokered `af519899` `engine/movie/credits.asm` `Credits` starts
`PlaceString` at `hlcoord 9, 6`. The first byte of each string is a signed
indent (`ld c, a` / `ld b, -1` / `add hl, bc`). The next string is
`SCREEN_WIDTH * 2` lower.

`data/credits/credits_text.asm` `CredHishida` is `db -7, "TATSUYA HISHIDA@"`.
Column 9 + (-7) is column 2. The name is 15 glyphs, columns 2 through 16,
inside the 20-column screen. `CredSpecial` is `db -6, "SPECIAL THANKS@"`,
column 3. `data/credits/credits_order.asm` is
`CRED_SPECIAL, CRED_HISHIDA, CRED_SAKAI, CRED_TEXT_FADE`.

`Source/game/creditsDraw.lua` `CREDIT_COLUMN` has `SPECIAL THANKS` at 3 and
`YASUHIRO SAKAI` at 3. It has no `TATSUYA HISHIDA` entry.
`EndgameStory.creditsLine` uses `CREDIT_COLUMN[text] or 9`, so the name
starts at column 9 and occupies columns 9 through 23. Columns 20 through 23
are `HIDA`, past the screen.

`tools/tests/test_lane_e_credits_hishida.py` loads those three lines through
`EndgameStory.creditsCells` and requires every glyph of `TATSUYA HISHIDA` on
columns 0 through 19, starting at column 2. It is red on `b456876f`.

`tools/notes/lane-e-credits-hishida.patch` adds `["TATSUYA HISHIDA"] = 2`.
