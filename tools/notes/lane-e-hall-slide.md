# Hall of Fame front scroll draws a partial slice

pret/pokered `af519899` `engine/movie/hall_of_fame.asm` `HoFShowMonOrPlayer`:

- `HoFLoadMonPlayerPicTileIDs` places `TILEMAP_MON_PIC` (`data/tilemaps.asm`
  `MonTiles`, 7 by 7) at `hlcoord 12, 5`. That is map pixel (96, 40), 56px.
- `.ScrollPic` calls `DelayFrame`, then adds `e` to `hSCX`, and returns when
  the add lands on `d`. The target is the hold, not a scroll frame.
- Back: `hSCX` `$c0`, step `+4`, until `$a0`, `hSCY` stays `$d0`. The comment
  is "scroll back pic left". The pic enters from the right. Its first visible
  frame is the left 4px at screen x 156.
- Front: `hSCY` is cleared, `hSCX` is already `$a0`, step `-4`, until 0. The
  comment is "scroll front pic right". Frame 1 (`hSCX` `$a0`) is off the right.

`EndgameStory.hallPicOrigin` maps that tile through `(origin - scroll) % 256`
and, when the result is past the 160px LCD but a 56px span would still peek
in, subtracts 256. On the front scroll, `hSCX` `$94` is the first frame after
three fully off-screen frames (`$a0`, `$9c`, `$98`). The wrap puts the origin
at -52, so the LCD shows pic pixels 52..56 on the left edge. The same trailing
edge grows at `$90`, `$8c`, and so on down through `$64` (origin -4, pixels
4..56). The previous frame was empty. That is a partial slice, not the left
edge entering from the right the way the back pic does.

`tools/tests/test_lane_e_hall_slide.py` walks `EndgameStory.hallScrollFrame`
for both scrolls. The back pic's first visible frame must be source pixels
0..4 at x 156. A frame whose on-screen piece excludes pixel 0, after an
off-screen frame or another such piece, is a partial slice. The front scroll
fails that check on `b456876f`.

`tools/notes/lane-e-hall-slide.patch` keeps a front-scroll origin that is
still at or past x 160 at the unwrapped map position. The 56px pic is not
drawn as a left-edge sliver. The back scroll is unchanged, so it still
enters from the right 4px at a time. Once the front origin is inside the
LCD the full pic moves right to the hold at (96, 40).
