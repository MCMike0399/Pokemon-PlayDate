# Lane B progress

## Pod reset

The previous `cursor/lane-b-south-loop` history was only on the old pod.
It was never pushed. This checkout came back detached at
`7a31867a52d8d1da06dd361187a29b3a93e66274`, which is `origin/main`.
The seq 62 Seafoam B2F save (`51e1eba9…`) was under `/tmp` and did not
survive. The seq 61 pair did not survive either.

What did survive is `/opt/cursor/artifacts/lane-b/`: the earlier clips
and the Fuchsia packet-1 saves. Slot A is sequence 59, sha256
`daa9a81c7b1ca2dc6273acc0f409cd119d8235999796299d11c4b54cf3286c07`,
at Fuchsia Poké Center `(3,3)` facing up. That save already has
`EVENT_BEAT_KOGA`, `BADGE_SOUL`, both Snorlax flags, the Gold Teeth
handoff, HM03, and HM04. Safari is not in progress. Those steps are
not replayed.

## Lane A 68ff3b1f

`uploads/lane-a-68ff3b1f.tar_ab45.gz` (sha256
`c1779ca1c4db82093f92e821579be043017598d9e75b9d83f90c28b58531f397`)
holds two bundles. Both `git bundle verify` clean and both require
`7a31867a`, which is in this clone.

- `lane-a-5404c2ca.bundle` sha256
  `74fdb957d0b56ad8ed6ee2d4131027970f11664c8e3c0ce05ccab40529571b99`,
  HEAD `5404c2caacaad0f6c8e21f1902b91c68267425e5`.
- `lane-a-68ff3b1f.bundle` sha256
  `99024a86e889e7defa9441a084c306fcd3076ac550517993394abb07981a9214`,
  HEAD `68ff3b1ff57a74bb7bad2e356332a036fde9ecf1`. It contains
  `5404c2ca`. The manifest has 222 maps.

`cursor/lane-b-south-loop` was created at `68ff3b1f`. That restores
Lane A's coast maps, the water-tile warp fix, the endgame, and the
legendaries. Lane A's own files were not edited except `Source/main.lua`,
which now imports and installs the coast hook beside Copycat.

`git log` and a tree search showed the missing lane B pieces: there
was no `coastStory.lua`, and the Safari runtime on this commit is
Lane A's. The Fuchsia save already records the Safari, Koga, and
Warden results, so those runtime changes were not rebuilt.

## Coast scripts

`Source/game/coastStory.lua` is the af519899 rules for Seafoam holes
and currents, Mansion switch doors, the Secret Key ball, the locked
gym door, and Blaine's six quiz gates. `CoastStoryWorld` runs the
currents, the hole falls, the door, and the default door collision.
The quiz yes/no menu is not attached, so a wrong or right answer is
not taken from the pad yet. The gym gates therefore stay closed.
Articuno's object is described here and in Lane A's late Kanto
scenes. Starting that battle still depends on a source encounter
hook, which this file does not invent.

`tools/tests/test_lane_b_coast_scripts.py` checks the button order,
landings, quiz answers, and door blocks.

## Replay from the Fuchsia save

`docs/validation/coverage-current.md` says actual earned saves stay
outside Git. The new slots are only under `/opt/cursor/artifacts/lane-b/`,
with `SHA256SUMS`.

Real button input from sequence 59 left the center, crossed Fuchsia,
and reached Route 19 `(12,9)`. Pause SAVE wrote sequence 60, sha256
`a5d19db08f2ba3133b72719d70fdff9e770d470cf30c3acb95b03f8f693f452d`
(`route19-seq60-adventure.b.json`). Continue from that file used Surf
on Poliwag and reached the west water at `(0,40)` facing left, still
surfing. Pause SAVE wrote sequence 61, sha256
`681ac2c3d3053f2bc012ea3a39b46a28c994c180f3c9e0bb773394fb6f2cc678`
(`seq61-adventure.a.json`). The frames of that crossing were 1350,
under 60 seconds, so the clip was not kept.

One more left did not enter Route 20. The block was
`connection/blocked-origin`: the bank is foot tile `$14` with collision
1, and both connection checks reject that origin. `CoastStory.surfEdge`
allows a surfing step only when both banks are that water tile.
`CoastStoryWorld` consults it before the original connection function.
Walking onto the same cell is unchanged. No badge or flag was written
by the driver. Safari, Koga, and the Warden were already in the
sequence 59 save and were not replayed.

The branch was pushed to `origin/cursor/lane-b-south-loop`. `main` was
not pushed. No pull request was opened.

## Water edge and Seafoam door

The seam commit is `e8fd776878bcb5c8b6e38d9dd28a01cfbcc5f648`, pushed
to `origin/cursor/lane-b-south-loop`. Bundle
`/opt/cursor/artifacts/lane-b/lane-b-e8fd7768.bundle`, range
`7a31867a..HEAD`, sha256
`7a980f288ffa66bd9a3d82f2cc3e7459615733e10e6f437bbaf6102bd828903a`.

Continue from sequence 61, still surfing, stepped left and arrived on
Route 20 `(99,4)` facing left. Pause SAVE wrote sequence 62, sha256
`1a15d73dbd03db283d03409a4a37e40f2fea1d33808b56d981bf7661ae1a8c12`.

The next continue surfed west along the south water. Column x=62 is
foot `$32`, which the surf rules already allow, and the step onto the
island dismounted. A wild battle on the way was run from. The player
reached the west Seafoam door, entered `SEAFOAM_ISLANDS_1F` at
`(4,17)` facing up, and the same stretch of inputs then stepped back
out. Pause SAVE wrote sequence 63, sha256
`55d1658d62b8f55ea4e99fdd9150f0fe8a38ea274ab878d3a495cc50d64d8063`,
at Route 20 `(48,6)` facing down, walking. One more up from that tile
entered the cave again. Pause SAVE wrote sequence 64, sha256
`f4cfcca443ed266d0d105891d3f9f6761d29a1965b812c9ad654278ea5a44bf1`,
at Seafoam Islands 1F `(4,17)` facing up.

The LCD clip is
`/opt/cursor/artifacts/lane-b/20261112T035203Z-route20-seafoam.mp4`,
400×240, 68.32 seconds, 2048 frames. It is the Route 20 surf and the
first entrance. No second clip of that entrance was kept.

Safari, Koga, and the Warden were already true in sequence 59 and
were not replayed. `BADGE_VOLCANO` is still unset.

The ledger commit `fc87b010df9dbce78333925c7769542a91864760` was
bundled after that push. `/opt/cursor/artifacts/lane-b/lane-b-fc87b010.bundle`,
range `7a31867a..HEAD`, sha256
`36aa696ac483d68f929d39c076f6564bd54b8557978745fe9e94fe5781f7964e`.

## Seafoam 1F Strength

Continue from sequence 64 stepped off the door and turned Strength on
with Sandshrew. A wild battle on the way was run from. Pause SAVE
wrote sequence 65, sha256
`d0bf0c504264fd782d83b8b355bc673331c571da1384f35608bcdb9b2c511ffd`
(`seq65-adventure.a.json`), at Seafoam Islands 1F `(24,8)` facing
right, walking, with Strength still on. The boulder at `(26,7)` had
not moved. The frames of that walk were under 60 seconds, so the clip
was not kept.

The next continue stood on `(26,8)` and pressed into that boulder.
The first press armed the push. The second press started it, and the
simulator then stopped:

`game/fieldTravelState.lua:185: attempt to perform arithmetic on a nil value (field 'gridX')`

`self.boulder` is the script token from `NPCMotion:claimScript`, an
empty table. The landing cell is the npc passed to `openPush`. That
file is shared, so it is not edited here. The failing test is
`tools/tests/test_lane_a_boulder_push_grid.py` and the fix is
`tools/notes/lane-a-boulder-push.patch`. `git apply --check` accepts
the patch. No boulder flag was set.

The same handoff covers the water edge. `e8fd7768` answers it from
the coast hook, and Lane A has been asked to adopt it in
`KantoWorld.connection`. The failing test is
`tools/tests/test_lane_a_surf_edge_connection.py` and the fix is
`tools/notes/lane-a-surf-edge.patch`. Both shared files are unchanged.

Blaine's quiz is the coast script. `CoastStory.quizLines` is the
af519899 question text. Pressing A on a question, facing up, opens
that text and then a YES/NO menu owned by this lane. The menu widget
is the existing `BattleMenu`; `menu.lua` is not edited. YES is the
first item. A right answer sets that gate's flag and rewrites the
gate collision. A wrong answer says "Sorry! Bad call!" and starts
`pokered:CINNABAR_GYM:objects:` plus the opponent index only when that
source event is already registered. The gym, the Mansion, and the
Volcano Badge are still ahead, because the cave push cannot finish
until the shared grid fix lands. No clip of the crash was kept.

That handoff is `6b1d3445f6b6251a4aeb4aa4224233b28bc7937b`, pushed to
`origin/cursor/lane-b-south-loop`. Bundle
`/opt/cursor/artifacts/lane-b/lane-b-6b1d3445.bundle`, range
`7a31867a..HEAD`, sha256
`47234e13798ccd23b406c8f8886a675d8b92eeff796c3d1316ae91de5a94df51`.
The ledger commit after it is `7039a6a691b3f812ba7de058c39c50306d79b8a7`.
Its bundle is `/opt/cursor/artifacts/lane-b/lane-b-7039a6a6.bundle`,
sha256 `f673abd6f7aacdf6ee54b2bf765abae27fbd00d2e6151d53a177195474116cd4`.
`main` was not pushed.

## Hourly clip

No clip. The newest earned save is sequence 65 at Seafoam Islands 1F
`(24,8)`, not the lost B2F pair. `FieldTravelState:update` still reads
`self.boulder` as the npc, so the next Strength press crashes before
a boulder moves. The B2F stair assert is a different, older block, and
those saves are not on this pod. A new recording would be the entrance
walk again or a crash under 60 seconds. `4faac7cf` is already an
ancestor. Nothing was rebased.

## Strength crash, reproduced

Continue from sequence 65 lands at `(24,8)`. `FieldTravel.enter`
clears Strength on a real map entry, including Continue, so the menu
has to turn it on again. Sandshrew did. Two steps right reached
`(26,8)`. The first press up armed the boulder (`occupied-next-cell`).
The second press stopped the simulator:

`game/fieldTravelState.lua:185: attempt to perform arithmetic on a nil value (field 'gridX')`

pret/pokered `TryPushingBoulder` moves the sprite in front of the
player, and `SeafoamIslands1F_Script` then runs `CheckBoulderCoords`
on that sprite. `NPCMotion:claimScript` returns an empty token.
`_pose` writes the landing cell onto the npc, and
`updateBoulderPush` releases the token before it returns true.
`FieldTravelState:update` stores the token in `self.boulder` and
subtracts `entry.padding` from `token.gridX`.

The shared file is unchanged. `tools/tests/test_lane_a_boulder_push_grid.py`
fails on that assignment. `tools/notes/lane-a-boulder-push.patch`
remembers `options.npc` and still evaluates `npc.gridX - entry.padding`.
It does not skip the call when the grid is missing. `git apply --check`
accepts it. No new save and no clip: the boulder does not move until
that patch is in the shared file. Sequence 65 was the newest earned
save when that note was written.

The commit that records the reproduction is
`43bd57edf7a9a70a852a3b4d9b2d45709604e5d0`. Its bundle is
`/opt/cursor/artifacts/lane-b/lane-b-43bd57ed.bundle`, range
`7a31867a..HEAD`, sha256
`d89689a586a56c09e83494ce4cada4483f0c6953d287d62ae3e2e4cda0e27c88`.

## East to Route 14 while the boulder waits

Lane A has the boulder handoff. `fieldTravelState.lua` was not edited
and the boulder was not pushed. There is no Fly user, so Pallet is a
walk. Continue from sequence 65, real button input only.

The south mouth at `(4,17)` is an edge door. Standing on it and
walking down left the cave onto Route 20 `(48,6)` facing down. Pause
SAVE wrote sequence 66, sha256
`d316cf43c42a2b7c2b15ef56eacc643892ad569b73be8842add9b68042ff44c9`
(`seq66-adventure.b.json`). Surf from `(61,5)` onto `(62,5)`, east
along the water, and one step right entered Route 19 `(0,40)` still
surfing. Sequence 67, sha256
`95b0e1a20af2a8f0f6a298873f6e321d00adbbf8817ceec5bc255707fd97859d`
(`seq67-adventure.a.json`). North onto the shore and up into Fuchsia
`(23,35)`. Sequence 68, sha256
`5cd0e00b0b72dc5b759ea25dbe54b802ea66f76b98865cd58d86035c2e9f5306`
(`seq68-adventure.b.json`). East through the city onto Route 15
`(0,8)`. Sequence 69, sha256
`95e6fb3adab522476bfa1306524d75a608137abde985c8703801cfe760c23a0b`
(`seq69-adventure.a.json`).

The west gate is a step door at `(7,8)`. Walking through
`Route15Gate1F` and out the east door returned to Route 15 `(14,8)`.
The clip starts at `(15,8)`, on the road east of that gate. It follows
the road to `(59,8)`, steps onto Route 14 `(0,44)`, and the road turns
north. Pause SAVE wrote sequence 70 at Route 14 `(16,38)` facing up,
sha256
`b418bd7ced77237885c85e559a977b7e45338516d86fcd80b9ffe012ed0c2b90`
(`seq70-adventure.b.json`). Wild battles fled. No flag or badge was
set.

The clip is
`/opt/cursor/artifacts/lane-b/20261112T044323Z-route15-route14.mp4`,
400×240 h264, 74.56 seconds, 2236 frames. Sequence 70 is the continue
point. Route 14's east edge is the way on to Route 13. Seafoam stays
where it is until the shared boulder fix is in the tree.

Pallet Town `(5,17)` down and Route 21 `(3,89)` down are the same
foot-`$14` water edge as Route 19. `KantoWorld.connection` still
returns blocked-origin there. The failing test names those two steps,
and `tools/notes/lane-a-surf-edge.patch` is unchanged. `git apply
--check` accepts it. `kantoWorld.lua` was not edited. The coast wrap
already accepts a surfing step on that pair.

The walk is `51fe47c869bd71c43c200f57e694581eb50b42a8`, pushed to
`origin/cursor/lane-b-south-loop`. Bundle
`/opt/cursor/artifacts/lane-b/lane-b-51fe47c8.bundle`, range
`7a31867a..HEAD`, sha256
`ff46c7aca9216178c55092b415f6b5f1e06aee2452dab356619ed09745d3f3e7`.

Continue from sequence 70 walked north on Route 14 to `(19,10)` and
stepped east. That cell and Route 13 `(0,10)` are both open land, so
the ordinary connection accepted the step. `(19,12)` is also open on
Route 14, and Route 13 `(0,12)` is solid, so that row was not used.
Pause SAVE wrote sequence 71 at Route 13 `(0,10)` facing right, sha256
`7e75bc65dd9f078dea2c605212d3b4228f0f3f15630bab6339ee8181fc3bc852`
(`seq71-adventure.a.json`). No second clip: the Route 15 recording
already covers this run. Sequence 71 is the continue point.

## Lane A's surf connection

`origin/cursor/linux-runtime-seams-fcc0` at `89905295` (newer than
`cfb61ea3`, and it contains `28ede555`) is merged. Shared files are
theirs. `fieldTravelState.lua` still reads `self.boulder`, so the
Seafoam return stays on sequence 65 until that fix lands.

`28ede555` skips `blocked-origin` while surfing off a surf surface, and
`PewterWorld.connection` returns the door when the arrival is surf
water. Pallet Town `(5,17)` down arrives on Route 21 `(5,0)`. Both
cells are foot `$14`, collision 1, OVERWORLD, and Pallet's connections
do not target Pallet, so that step reaches the surf arrival. The
previous patch asked for a function named `surfingWaterDoor`. This
branch does not use that name, and the patch no longer applies on top
of `28ede555`.

Route 21 `(3,89)` down is the same pair onto Cinnabar `(3,0)`. It still
fails. Any downward step on a map that has a Pallet connection returns
`nil, false` before the surf arrival. Route 21's north link is Pallet
and its south link is Cinnabar, so `(3,89)` down is dropped, and
`KantoWorld` has no Route 21 adapter after that. The test fails on that
line. `tools/notes/lane-a-surf-edge.patch` only requires
`c.direction == "south"`, so Route 1 south into Pallet still uses the
KantoSlice adapter. `git apply --check` accepts it. `pewterWorld.lua`
was not edited.

Sequence 71 has the Thunder Badge and no HM02. No party member knows
Fly, so the walk to Pallet stays on foot.

The merge and the narrowed patch are
`d6181f5d3a394f447b0d6edb66955d336f0274bf`, pushed to
`origin/cursor/lane-b-south-loop`. Bundle
`/opt/cursor/artifacts/lane-b/lane-b-d6181f5d.bundle`, range
`7a31867a..HEAD`, sha256
`35c1418b750c5863f43f459797b8fe459351bcca31a68bf00ea143d49cc5c23f`.

Continue from sequence 71 walked Route 13 to `(51,0)` and stepped
north. Route 12 `(11,107)` is open land, and the ordinary connection
accepted the step. Pause SAVE wrote sequence 72 at Route 12 `(11,107)`
facing up, sha256
`368d8198e941a95f1f4dd13a5059236a250ca3489eb82ef0ace27df7e5036c93`
(`seq72-adventure.b.json`). The clip is
`/opt/cursor/artifacts/lane-b/20261112T045913Z-route13-route12.mp4`,
400×240 h264, 75.76 seconds, 2272 frames. Sequence 72 is the continue
point. The road north is Lavender.

## Route 12 to Lavender

The hourly continue is sequence 72, not 71. The beaten Route 12 Snorlax
is already hidden, so the road at `(10,62)` is open. Real steps went
north. A fisherman at `(12,40)` facing left started a fight; the first
pass stopped in his dialog, and that walk is the clip
`/opt/cursor/artifacts/lane-b/20261112T050701Z-route12-north.mp4`,
400×240 h264, 89.64 seconds, 2688 frames. The second pass, with no
second clip, won that fight, entered Route 12 Gate 1F at `(5,7)`, left
by the north door onto Route 12 `(10,15)`, and stepped into Lavender
`(9,17)`. Pause SAVE wrote sequence 73, sha256
`a8bb26dc44c5a3726f9b520a611628569eaff4f55b12340659a79e2b9a8d36de`
(`seq73-adventure.a.json`). Sequence 73 is the continue point. The
boulder line is still `self.boulder`. Nobody knows Fly.

## Lavender to the Route 8 gate, then the drink detour

Continue from sequence 73 walked west on the only open row, y=8, onto
Route 8 `(59,8)`, through Route 8 to the east gate, and into Route 8
Gate at `(8,4)`. The guard at live `(5,3)` and `(5,4)` says he is
thirsty and pushes the player back. Pause SAVE wrote sequence 74 at
Route 8 Gate `(6,3)` facing up, sha256
`29c49596b7dafe460ece6e46142dbd27f400307bbc7f0ba0133bace32060a134`
(`seq74-adventure.b.json`). The clip is
`/opt/cursor/artifacts/lane-b/20261112T060500Z-lavender-route8.mp4`,
400×240 h264, 89.56 seconds. No Fly user, and HM02 is still absent.

The same run then left the gate east, crossed the underground path,
and bought Fresh Water on the Celadon Mart roof. Those saves are real
and stay in the artifacts. Sequence 75 is the west-east path `(47,2)`,
sha256 `c00fcc37878a4903d407f4e3d67131b31bc53f82eaf0674fc65abc35ec4a0b55`.
Sequence 76 is Route 7 `(5,14)`, sha256
`c26f0fd210a4461e621126daeb8891a840f8cc23928dbb62189d9f30d9e444ca`.
Sequence 77 is Celadon `(49,10)`, sha256
`66dcb3239396af45336dbe85eff5091121d61570c47ce1f56db0bbd6a0520dbb`.
Sequence 78 is the roof `(10,2)` facing up with one Fresh Water, sha256
`d614b643ea9d21bfa34cec0b950da510dae8de9ed2c3396fa179993b823bc460`.
The detour stops there. It is not the continue point.

## Lane A's boulder sprite, then Seafoam again

`origin/cursor/linux-runtime-seams-fcc0` at `4b26ae4a` (newer than
`8b9da209`, and it contains `2fdd0a72`) is merged. `2fdd0a72` stores
`options.npc` in `self.pushNpc` and `CheckBoulderCoords` reads that
sprite. `fieldTravelState.lua` was not edited on this side of the
merge. The journey harness continued sequence 65 without raising
`MallocPoolSize`. Lane A's note on `4b26ae4a` still says a full boot
stops in content registration with `error: not enough memory`.

The first Strength push from `(26,8)` into the boulder at `(26,7)`
moved that sprite to `(26,6)` and did not crash. Pause SAVE wrote
sequence 66 at Seafoam 1F `(24,5)`, sha256
`40247c426f268f1692b7497f3f180b04523b9ddf9c41879daaca9a677f335b11`
(`seq66-seafoam1f-adventure.b.json`). Publishing it under the old
`seq66-adventure.b.json` name replaced the Route 20 sequence 66 file.
That Route 20 file is not on disk anymore. Its sha256 was
`d316cf43c42a2b7c2b15ef56eacc643892ad569b73be8842add9b68042ff44c9`.
The checksum list no longer points that hash at a missing path. The
later Seafoam save uses a `seafoam` filename so sequence 67's Route 19
file stays `95b0e1a2…`.

The next continue pushed the same boulder left onto the hole `(24,6)`.
`EVENT_SEAFOAM1_BOULDER2_DOWN_HOLE` is set. The sprite is still saved
on that cell; `CoastStoryWorld.fall` only sets the flag, and the B1F
landing `(23,7)` does not gain a boulder. Pause SAVE wrote sequence 67
at `(26,6)` facing left, sha256
`c548107cc01ecf4dd1cada4483ea700599afa2f3eae2cbd2041d8817cefe5f03`
(`seq67-seafoam-adventure.a.json`). The Route 19 sequence 67 file was
not touched. Its sha256 is still
`95b0e1a20af2a8f0f6a298873f6e321d00adbbf8817ceec5bc255707fd97859d`.

## Save numbers and the lost Route 20 file

`tools/lane_b_publish.py` refuses to write a save onto a file that
already exists. `tools/tests/test_lane_b_save_publish.py` covers that
refusal. Sequence numbers now continue upward from the Celadon roof
save, sequence 78. The Seafoam hole envelope was rewritten to sequence
79 without changing its payload. The new file is
`seq79-adventure.a.json`, sha256
`4023f4e80cb8e753666484d40f73517cc1d398d5bd031682e6a2d0c498a579a0`.
The old envelope hash was
`c548107cc01ecf4dd1cada4483ea700599afa2f3eae2cbd2041d8817cefe5f03`.

The lost Route 20 sequence 66 file is still gone. Its sha256 was
`d316cf43c42a2b7c2b15ef56eacc643892ad569b73be8842add9b68042ff44c9`.
Replaying from sequence 65, west to the south edge at `(5,17)` and
then down, lands on Route 20 `(48,6)` facing down. The saved bytes
were `e4d91547889ba2781322bc3f90ae8be285abc055f0420424e8baf9ed747b9a9c`,
not the lost hash, so they were not restored and were not labeled
sequence 66. That replay is sequence 81, sha256
`3c07155ed988be4ef1d1169ad9be31e5412c25a32f5977dc69751e98a7e2bb65`
(`seq81-adventure.b.json`). An earlier stop on the door tile itself
is sequence 80, sha256
`71590ede33ceda1f6fa05c39ea99764483443ae2858f3622be94fbf8f93033eb`.
The two cave fights on the way to the door are the likely reason the
bytes differ. Neither clip reached 60 seconds, so both were discarded.

## The 1F hole now hides one boulder and shows the other

`CoastStory.boulderVisibility` follows af519899. The down-hole flag
hides that 1F boulder and shows the matching B1F boulder. The same
pairs continue from B1F through B4F, including the B3F toggle ids that
are not the object order. Continue from sequence 79 shows only the
1F boulder at `(18,10)`. The boulder that had been on `(24,6)` is gone.
Falling through to B1F shows `objects:2` at `(22,6)` and does not show
`objects:1`. Pause SAVE is sequence 82 at B1F `(17,7)` facing left,
sha256 `43b90d6d0ddd173ba473ef0973f5456445f436516b9085b8dc8da0459abf47c1`
(`seq82-adventure.b.json`). The clip is
`/opt/cursor/artifacts/lane-b/20261112T070033Z-route19-replay.mp4`,
400×240 h264, 68.36 seconds, 2050 frames. Sequence 82 is the continue
point. The other 1F boulder was pushed once, to `(18,9)`, and that
pose was not the saved map. Articuno, the west exit, Cinnabar, the
Mansion, the Secret Key, and Blaine are still ahead. The boulder patch
stays until those pass.

## Both 1F boulders are down

Continue from sequence 82 turned Strength back on, took the west
stairs to 1F, and pushed the remaining boulder from `(18,10)` up to
`(18,6)` and left into the hole at `(17,6)`.
`EVENT_SEAFOAM1_BOULDER1_DOWN_HOLE` is set and the 1F sprite is gone.
The fall lands on B1F `(18,7)` facing down. Both B1F boulders are
visible: `objects:1` at `(17,6)` and `objects:2` at `(22,6)`. Pause
SAVE is sequence 83, sha256
`c5a36737fecd6a7f6ce3e6b1a0b2ca5ecc14d717146c239dd4248efd67b4438c`
(`seq83-adventure.a.json`). The clip file is
`20261112T071018Z-route19-replay.mp4`, 400×240 h264, 89.96 seconds,
2698 frames. The `route19-replay` suffix is the encoder's old name.
It shows the 1F push and the B1F landing. The file was not renamed.

## Both B1F boulders are down

Continue from sequence 83 pushed the west B1F boulder right into
`(18,6)`, then the east boulder, reached by the 1F stairs, right into
`(23,6)`. The fall lands on B2F `(22,7)` facing down. Both
`EVENT_SEAFOAM2_BOULDER1_DOWN_HOLE` and
`EVENT_SEAFOAM2_BOULDER2_DOWN_HOLE` are set. Both B2F boulders are
visible: `objects:1` at `(18,6)` and `objects:2` at `(23,6)`. Sequence
84, sha256
`0ba4b33e2a6ed2d54c3c87d716ae39c9489486ea7f58ecc3699be0713382322b`
(`seq84-adventure.b.json`). The clip file is
`20261112T071603Z-route19-replay.mp4`, 89.64 seconds, 2688 frames.
Same mislabel: it shows the B1F holes and the B2F landing. The earlier
`20261112T070033Z-route19-replay.mp4` is the first B1F arrival, 68.36
seconds, 2050 frames. None of the three files were renamed. Clips from
here on use the floor in the name, such as
`<UTC>-seafoam-b2f.mp4`.

The south stairs of the east B2F room sit behind a tile pair the
walker cannot cross (`source-pair-collision`). The north stairs at
`(25,3)` are the open exit. Sequence 84 is the continue point.

## Lane A's title boot

`origin/cursor/linux-runtime-seams-fcc0` is `d87c387c`, the Hall of
Fame tip, so that tip was merged. The hourly bundle
`20261112T070934Z-lane-b-rebase.bundle` was not on this disk. The
merge is `e3d96cb7`. It brings the 16 MiB boot fix `58287e35` and
`4454003f`. The `Source/main.lua` conflict keeps the existing coast
imports and Lane A's `BootTrace.mark("import.regionStories.end")`.
No other shared file was edited. `MallocPoolSize` stays `16645684`.
`test_lane_b_save_publish`, `test_lane_b_coast_scripts`, and
`test_lane_b_searoutes` pass. The sea-routes test read pokered from
`POKERED_REFERENCE_DIR=/tmp/pokered-tip` because the default checkout
is absent. This merge is local only.

## The east B2F boulder drops, and the south row does not

Continue from sequence 84. Strength, then the east boulder at `(23,6)`
pushed left into the hole at `(22,6)`. `EVENT_SEAFOAM3_BOULDER2_DOWN_HOLE`
is set and that sprite is gone. The north stairs reach B3F `(25,3)`.
B3F shows `objects:6` at `(19,6)` and still hides `objects:5`. The east
stair from there is B4F `(26,4)`. Walking B4F did not call a field
move, so the "Seafoam field current controller is not installed" error
did not fire. The west stair returns to B2F `(4,13)`. The row above
that landing refuses the step with `source-pair-collision`, so the
west boulder at `(18,6)` stays put. Pause SAVE is sequence 85 at B2F
`(3,8)` facing up, sha256
`bbb2d5f17f4f1a0bb40dd2fe329f904e34d6abed8ff872196240b8de08697edc`
(`seq85-adventure.a.json`). The clip is
`20261112T073038Z-seafoam-b2f-b4f.mp4`, 400×240 h264, 89.96 seconds,
2698 frames. It shows the B2F push, B3F, and the B4F crossing.

## The west B2F boulder follows the B1F stairs

Sequence 85 can reach the B1F stair at `(13,7)`. That landing is B1F
`(13,6)`. The west stair `(4,2)` returns to B2F `(5,2)`, on the north
side of the pair row. Strength, then the boulder at `(18,6)` pushed
right into `(19,6)`. `EVENT_SEAFOAM3_BOULDER1_DOWN_HOLE` is set. No
B2F boulder sprite remains. Sequence 86 is B2F `(17,6)` facing right,
sha256
`a86290a9c315019013baec71d67dd1993091f7a5bb5bcf139691cf41067d25a0`
(`seq86-adventure.b.json`). The clip is
`20261112T073643Z-seafoam-b2f-b1f.mp4`, 83.44 seconds, 2502 frames.
Both `EVENT_SEAFOAM3` flags are now set. The next step is the hole at
`(19,6)`, which lands on B3F. Articuno, the west exit, Cinnabar, the
Mansion, the Secret Key, and Blaine are still ahead. The boulder patch
stays until those pass. Sequence 86 is the continue point.

## The south-row refusal is the cavern land pair

The B2F steps that stopped on `source-pair-collision` are the land
table, not a port-only wall. `data/tilesets/pair_collision_tile_ids.asm`
line 7 is `db CAVERN, $20, $05`. `home/overworld.asm` checks that table
while walking (`CheckForTilePairCollisions`, the land path near line
1239) and the water table while surfing (line 23 is
`db CAVERN, $14, $05`). The refused B2F steps were foot `$20` into foot
`$05`. Routing around them matches pokered. The port also applies the
water pair while walking; none of these refusals needed that row.

## The B2F hole drops into the left current

Continue from sequence 86. The hole at `(19,6)` is the left boulder.
The landing is B3F `(18,7)`, which is water, so the arrival is surfing.
The scripted current then runs
`scripts/SeafoamIslandsB3F.asm` lines 131–135
(`PAD_DOWN 6`, `PAD_RIGHT 2`, `PAD_DOWN 4`). The observed path is
`(18,8)`, `(18,10)`, `(19,11)`, `(20,12)`, `(20,14)`, `(20,16)`, and it
stops on `(20,17)` facing down, still surfing. Both current rocks are
visible: `objects:5` at `(18,6)` and `objects:6` at `(19,6)`. The four
pushable boulders are still there. Pause SAVE is sequence 87, sha256
`3d1c4a831854663c2f258b16e606ca33a4194262918df406875d281ba733bca4`
(`seq87-adventure.a.json`). The recording was 330 frames and was
discarded. It is not an evidence clip.

## The water stair does not fire while surfing

`(20,17)` is `SeafoamIslandsB3F` warps:6, to B4F `(20,17)`. Sequence 88
stepped off that tile to `(20,15)` and back. The warp did not fire.
`Source/game/overworldState.lua` lines 77–90 return while
`player.fieldStep` is set, and the `getDoorAt` check is at line 96.
Surf steps set `fieldStep`, so a surf landing never takes a door.
Walking cannot enter the water stair. This is the same file for every
map, so it is not patched here. The failing test is
`tools/tests/test_lane_a_surf_door.py` and the fix is
`tools/notes/lane-a-surf-door.patch`. Sequence 88 is the same pose,
sha256
`05f666d4a19955fba2944eeed8108f4c8ee40f3fc6bb6c54c04bd8c16321be12`
(`seq88-adventure.b.json`). Its recording was 342 frames and was
discarded. Sequence 88 is the continue point. The land stair at
`(8,6)` is reachable from this water without the water pair on line 23.
The step onto it stands on `(15,8)` first. That tile is the stairs
current, `scripts/SeafoamIslandsB3F.asm` lines 61–85
(`RLEList_ForcedSurfingStrongCurrentNearSteps`: down 6, right 5, down 3).
It is not a pair collision. The current ends on the same water warp.
Starting Surf while the zone is B4F still raises "Seafoam field current
controller is not installed" in `Source/game/context.lua`. That file
stays as it is. Articuno at `(6,1)` is not on the foot component of the
`(11,7)` landing.

## The stairs current was dropping its warp

Continue from sequence 88. Surfing toward `(8,7)` stalls at `(16,8)`
because the only west step is `(15,8)`, and landing there starts the
stairs current. Pause SAVE is sequence 89, still surfing, sha256
`5c35ab2ed3f81f5e13bbe31840dd7418221815bc1ac417c70871c3c29a856293`
(`seq89-adventure.a.json`). The clip is
`20261112T080139Z-seafoam-b3f.mp4`, 400×240 h264, 89.64 seconds.
`sha256sum -c` from the artifact directory is clean.

The current row already says `forced_warp`. `CoastStoryWorld` was
queueing the buttons and then forgetting the flag, so the ride stopped
on the warp the way sequence 87 did. A surf step still cannot take a
door on its own. The last button of a forced current now puts that
landing door on `pendingEdgeDoor`, which the explore loop already
handles before the field-step return. The manual surf onto the warp is
still the shared gap in `tools/notes/lane-a-surf-door.patch`. Sequence
89 is the continue point. The next step is one tile left, onto the
current.

## The stairs current reaches B4F

Sequence 90 stepped onto `(15,8)`. The ride matches the reversed RLE
and stops on `(20,17)`. `getDoorAt` misses that tile: a last-row
interior warp is stored with `edge = "down"` in `sourceBindings.lua`,
and `getDoorAt` skips edge doors. The forced warp now reads the door
list, including that edge. Sequence 90, sha256
`c9f40e86b3f514f14ee55a6a2483926b3e2f72afcbd61512cd8a165e66739a34`
(`seq90-adventure.b.json`), is still that B3F tile. Its recording was
374 frames and was discarded.

The next ride warped. B4F's exit current, which is not a forced warp,
carried the landing from `(20,17)` to `(20,15)`, still surfing. The
path toward Articuno then stepped onto land and dismounted at `(23,5)`.
Every surf step from water `$14` onto land `$05` is
`pair_collision_tile_ids.asm` line 23, `db CAVERN, $14, $05`. The
southeast pool has no other shore onto Articuno's floor. The step that
is not that pair is `(7,4)` `$14` onto `(7,3)` `$15`, and `(7,4)` is in
the pool under the B3F holes, not this one. Sequence 91 is B4F `(23,5)`
facing up, on foot, sha256
`569b3482e709568acae73e5b981410b818d6b1e8f4a10352f3216c7ecacc5062`
(`seq91-adventure.a.json`). Its recording was 1258 frames and was
discarded. Sequence 91 is the continue point. The next step is the B3F
boulder into the hole at `(3,16)`, then that hole, then the `(7,3)`
shore.

## One B3F boulder has moved

Continue from sequence 91, on foot, through the land stair `(11,7)` to
B3F `(8,6)`. Strength, then the boulder at `(5,14)` pushed left to
`(4,14)`. The next stand was still listed as blocked, so the other
pushes waited. Sequence 92 is B3F `(6,14)` facing left, sha256
`7d1acaca99faadff12628d1b59d351b946e3d3d9b8ebb6bef82a837ef568548d`
(`seq92-adventure.b.json`). The clip is
`20261112T082220Z-seafoam-b4f-seafoam-b3f.mp4`, 400×240 h264, 86.36
seconds. It shows the B4F stair and the B3F push. Sequence 92 is the
continue point.

## Articuno is one tile south, facing up

Sequence 93 finished the left hole. From `(3,14)` the boulder at
`(3,15)` pushed down into `(3,16)`. That sets
`EVENT_SEAFOAM4_BOULDER1_DOWN_HOLE` only, so the B4F hole current does
not run. Sequence 93, sha256
`146006eb98526a39af4f338a44b5ecd03a725fe2dabfc9fedcce87da00c6086c`
(`seq93-adventure.a.json`), is B3F `(3,14)` facing down. Its recording
was 746 frames and was discarded.

The next step down lands on the hole and falls to B4F `(4,14)`,
surfing, in the pool that reaches `(7,4)`. The step from `(7,4)` `$14`
onto `(7,3)` `$15` is not line 23. From `(7,3)` the walk is up, then
left, to `(6,2)`. One press up turns to face Articuno at `(6,1)`.
Sequence 94 is that pose, sha256
`c97b4c0e58ae581b3f402e960a1086ce719f48a7555a4208476e2b290831d6e9`
(`seq94-adventure.b.json`). The clip is
`20261112T082801Z-seafoam-b3f-seafoam-b4f-articuno.mp4`, 400×240 h264,
70.64 seconds. `sha256sum -c` is clean. Sequence 94 is the continue
point. The west exit, Cinnabar, the Mansion, the Secret Key, and
Blaine are still ahead. The boulder patch stays.

## Surf on B4F raises the current-controller error

Articuno's floor is 19 land tiles and has no stair. The only step off
it is south from `(7,3)` onto water. Continue from sequence 94, walk
the floor, stand on `(7,3)` facing down, and choose Surf on Poliwag.
The confirm raises exactly:

`Seafoam field current controller is not installed`

That is `Source/game/context.lua` line 218. `context.lua` was not
patched. The simulator stopped on that error, so no new save was
written. One step left from `(8,2)` failed once, both feet `$05`,
which is not a row in `pair_collision_tile_ids.asm`. The next walk
crossed that tile, so it was a stall after a flee. The clip is
`20261112T083315Z-seafoam-b4f-surf-attempt.mp4`, 400×240 h264, 73.40
seconds. Sequence 94 remains the continue point. The west exit needs
a way off this floor that does not board Surf here.

## The B4F deny is one stair, and the port never asks

`engine/overworld/field_move_messages.asm` `IsSurfingAllowed` (lines
21–50) refuses Surf on B4F only at `(7, 11)`, and only while
`EVENT_SEAFOAM4_BOULDER1_DOWN_HOLE` and
`EVENT_SEAFOAM4_BOULDER2_DOWN_HOLE` are not both set.
`CheckBothEventsSet` sets Z when both are set, and that path returns
with Surf still allowed. B3F is not in that function. Its forced Surf
is `CheckForceBikeOrSurf` at `(18, 7)` and `(19, 7)`, already handled
by `CoastStory.current`. `CoastStory.currentTooFast` is that B4F
predicate. `GameContext:fieldTravelRestrictions` still errors for
every B4F coordinate, so it cannot call the predicate. That file is
shared. The failing test is `tools/tests/test_lane_a_seafoam_current.py`
and the wiring is `tools/notes/lane-a-seafoam-current.patch`.

## Articuno was fought and the party blacked out

Sequence 94 stands on B4F `(6, 2)` facing object 3. Pressing A shows
`Gyaoo!` and starts the static encounter: Articuno, level 50, 150 HP,
no trainer name. `SourceEncounters` treats it like Moltres. A win,
catch, or run sets `EVENT_BEAT_ARTICUNO` and the sprite hides. A loss
does not. Venusaur's Double-Edge brought it to 53 HP. Reflect was up,
Petal Dance locked Venusaur, and Ice Beam knocked it out. The other
five fainted in turn. The battle ended `defeat` with Articuno at 49
HP. Money fell from 7808 to 3904. The party was healed at the Fuchsia
checkpoint `(19, 28)`. `EVENT_BEAT_ARTICUNO` is still clear, and the
bird is not on that map. Sequence 95 is that checkpoint, sha256
`23cfd552d5ea417bed486d8865028321b44b5cf6dd29fd99329b6b6f52f380a6`
(`seq95-adventure.a.json`). The clip is
`20261112T085538Z-seafoam-b4f-articuno-battle.mp4`, 400×240 h264,
89.92 seconds. `origin/cursor/linux-runtime-seams-fcc0` at `0c6ecb0a`
still errors in `fieldTravelRestrictions` for all of B4F, so the
current patch is not merged and the west exit was not attempted.
Sequence 95 is the continue point.

## Articuno is beaten and the party is outside Seafoam

`origin/main` `93d58071` is merged. `GameContext:fieldTravelRestrictions`
calls `CoastStory.currentTooFast`. The full coast module was kept.
The two unapplied Lane A patches are still the surf-door handoff and
the Route 21 surf edge. This VM's suite is not the 1291 result: the
ability oracle is absent, and those two patch tests still fail.

From the Fuchsia blackout the mart sold 2 Ultra Balls, 1 Full Heal,
and 1 Super Potion. Money left was 204. The return fell the open holes.
B4F `(7, 11)` is land, so a surf step onto it dismounts, and Surf
cannot be boarded there while one B4F boulder is still up. The south
pool does not join Articuno's pool. The open B3F hole `(6, 16)` lands
surfing at `(5, 14)`.

The second fight blacked out. Sequence 106 is Fuchsia `(19, 28)`,
sha256 `9c9474431bde8e80d225a0e89a6709c6faabea4f596e10a5341174e66456b26f`
(`seq106-adventure.b.json`). Money is 102. Both Ultra Balls were used.
That loss stays.

The next fight used Razor Leaf and Super Potions and did not lock
Petal Dance. Articuno reached 0 HP. `EVENT_BEAT_ARTICUNO` is set.
Sequence 111 is B4F `(6, 2)` facing up, sha256
`e4c875f2ecdb43ea26c8ba7f6198018c2f4d30a0236f3c0cb498abdbae3896b3`
(`seq111-adventure.a.json`). The clip is
`20261112T100754Z-seafoam-b4f-articuno-seafoam-islands-b4f.mp4`,
400×240 h264, 89.92 seconds.

From that save the party surfed off `(7, 3)`, landed on the stair
`(7, 11)`, and climbed B3F `(5, 12)`, B2F `(13, 7)`, B1F `(7, 5)`, and
the 1F south door. Sequence 112 is Route 20 `(48, 6)` facing down,
sha256 `7d2e1a21777db6d733a2b4f260480ed03fb4073a29c4b332da690c85af1aca51`
(`seq112-adventure.b.json`). The clip is
`20261112T101508Z-seafoam-b4f-articuno-seafoam-islands-b4f-seafoam-islands-b3f-seafoam-i.mp4`,
400×240 h264, 89.44 seconds. It shows the climb. Sequence 112 is the
continue point.

Route 20's west channel, the water that reaches x=0 and Cinnabar, does
not touch the Seafoam shore. Column x=43 is rock (`$3A`) from y=2
through y=13, and the island land has no shore onto the water west of
that column. The east channel, minimum x=62, is the Route 19 side.
Cinnabar, the Mansion, the Secret Key, and Blaine are still ahead.

## The east Seafoam door opens the Cinnabar channel

The `(48, 5)` pocket is the wrong exit. `SeafoamIslands1F.asm` sends
`(4, 17)` and `(5, 17)` to Route 20 warp 1, and `(26, 17)` and
`(27, 17)` to warp 2 at `(58, 9)`. Decoding `maps/Route20.blk` with
`gfx/blocksets/overworld.bst` matches the port: land at `(56–61, 10–11)`,
water `$14` from `(56–61, 12)`, and rows y=14–16 open west to x=0.
Column 62, y=2–9, is foot `$32`. `FieldTravel.surfSurface` already
treats `$32` and `$48` as surf on every tileset except `SHIP_PORT`.
No overworld water pair mentions `$32`. That column is the Fuchsia
side of the route, not the Cinnabar channel, and the port's collision
there matches pokered. No lane A patch.

`CheckBothEventsSet` sets Z when both flags are set, and the B3F and
B4F scripts return before they queue buttons. The coast module had
that test backwards, so `(15, 8)` still swept the party after both
SEAFOAM3 boulders were down. The current now runs only while the pair
is open. With both down, `(15, 8)` is ordinary water. The one legal
west shore is `(15, 7)` foot `$15`; the east dismount is `(23, 9)`.

From sequence 112 the party stepped back into the west door, climbed
B1F `(13, 7)`, B2F `(5, 13)`, and B3F `(15, 7)`, surfed to `(23, 10)`,
and stepped onto `(23, 9)`. B2F `(25, 14)`, B1F `(25, 11)`, and 1F
`(23, 15)` lead to the east door. Sequence 113 is Route 20 `(58, 10)`
facing down, sha256
`9a470a6468ee3172169f2549b44349a1c246eab2a42b37b651eda8089b480b98`
(`seq113-adventure.b.json`). Surf from `(58, 11)` onto `(58, 12)`,
then west along y=16, avoiding the swimmer sight on that channel.
Stepping off x=0 landed on Cinnabar `(19, 16)` still surfing. Three
steps north dismounted on `(19, 13)`. Sequence 114 is that tile,
facing up, on foot, sha256
`fbe14d4fb095617a32dcfe250b575e23f394d5fc22a1e8c3427139879af8c7fc`
(`seq114-adventure.a.json`). The clip is
`20261112T104902Z-route20-east-door-cinnabar-channel.mp4`, 400×240
h264, 89.96 seconds, 2698 frames, the LCD working image. The recorder
filled on B3F `(20, 10)`, so the file shows the surf across B3F and
not the outdoor channel. Sequence 114 is the continue point. The
Mansion, the Secret Key, and Blaine are next.

## The Secret Key, then the gym quiz

Sequence 115 is Mansion 1F `(5, 27)` facing up, sha256
`54161af74d513bad957bdc89fd9fbfba91077dd953132be369867bd87f5ffb98`
(`seq115-adventure.b.json`). The facility gates are half-blocks:
`$2d` walls its south row, `$5f` its east column, `$54` its north
row. With the switch off, 1F reaches the 2F stair and 2F reaches
`(6, 1)`. 3F does not reach a hole until the switch is on. The hole
at `(16, 14)` lands on 1F `(16, 14)`, and that tile reaches the B1F
stair only while the switch is on. B1F then needs the south statue
off and the north statue on before `(5, 12)` can face the key at
`(5, 13)`.

That walk is what the pad did. Wild battles on 2F, 3F, and B1F were
fled. The 3F statue went on, the B1F south statue went off, and the
north statue went on. A on `(5, 13)` granted `secretKey` quantity 1
and `PICKUP:pokered:POKEMON_MANSION_B1F:objects:8`. Sequence 116 is
B1F `(5, 12)` facing down, sha256
`4f6fd08ff627fab3a0f42cecbad28ec64d8d9c21c0433ef39a4a4c7b4304dc59`
(`seq116-adventure.b.json`). The clip is
`20261112T115154Z-mansion-basement-secret-key.mp4`, 400×240 h264,
89.36 seconds, 2680 LCD frames. Recording started at the north
statue, so the file includes the walk to the key. The budget filled
on the way back, at B1F `(22, 6)`.

The southeast exits `(26, 27)` and `(27, 27)` are bottom-row warps,
so they are edge doors: standing on the tile does not leave, and a
down press does. Sequence 117 is that press not yet taken, 1F
`(26, 27)` facing down, sha256
`5a8a9ee629f2b0c7249a33b2ce6c0906ffa815c4c5c55d56450f0ebe8eca796e`
(`seq117-adventure.a.json`). The down press from 117 resolved
`LAST_MAP` warp 1 and advanced through the door to Cinnabar
`(6, 4)` facing down. `CoastStory.scriptFlags` clears
`EVENT_MANSION_SWITCH_ON` on that arrival. Sequence 118 is that
tile, key still held, sha256
`011dfd4d702cb2b785ca9babb6eb5d242bb95251658131d8cd0ea94c5d4248af`
(`seq118-adventure.b.json`).

The gym door at `(18, 3)` opened with the key and landed on
`(16, 17)`. The six questions were answered YES, NO, NO, NO, YES, NO.
All six `EVENT_CINNABAR_GYM_GATE*_UNLOCKED` flags are set. The clip
is `20261112T120040Z-cinnabar-gym-quiz.mp4`, 400×240 h264, 89.76
seconds, 2692 LCD frames. It starts outside the gym and the budget
fills at `(10, 7)`, so questions 3 through 6 are after the file.
Sequence 119 is the gym at `(3, 4)` facing up, sha256
`0863638d7d6fbebb904ae7e93a7f23efc3fcc9e3ec59e91b5f238dbacab234b3`
(`seq119-adventure.a.json`). Venusaur is still level 47 with 93 HP,
and the other five are unstatused.

A on Blaine sets `lastTraversalBlock` to
`unimplemented-source-event` /
`pokered:CINNABAR_GYM:objects:1`. `scripts.json` already lists that
object as `CinnabarGymBlaineText`, "scripted trainer/reward; story
worker". No battle started, and `BADGE_VOLCANO` is unset. The badge
was not written by hand. Sequence 119 is the continue point.

## Sequence 119's delay is a STAY actor marked random

Sequence 119 does not load once the gym objects are registered.
`WorldMotionData.normalize` rejects phase `delay` unless `spec.random`
is set, and a trainer is not random. All nine saved actors are still
on the `object_event` tiles from `data/maps/objects/CinnabarGym.asm`,
facing down. Blaine is `(3, 3)`. None of them left the tile.

`SourceActors.describeSource` sets `random` for every object that is
not a boulder, trainer, or item. The gym was saved before those
trainers were registered, so the STAY objects were random.
`NPCMotion:tick` writes a wander delay for a random actor that is not
taking a WALK step. STAY is that branch. pokered `CanWalkOntoTile`
rejects STAY (`$FF`) before a step, so the sprite never updates
`MAPX`/`MAPY`. `EVENT_2A7` is set in `home/overworld.asm` after a
Cinnabar Gym battle and cleared at the start of
`CinnabarGymSetMapAndTiles`. Nothing in af519899 reads it, and this
save was taken before any gym battle.

Lane A rejected the first
`tools/notes/lane-a-cinnabar-trainer-delay.patch`, which rewrote a
saved delay to static inside `normalize` and kept the saved cell.
That would leave a STAY object off its tile if it had wandered.
The replacement patch changes only the random bit: WALK is the only
random mover. `normalize` still rejects a stationary delay. The
loadable continue was sequence 118.

## The Volcano Badge

Sequence 118 was reloaded. The Max Potion on Mansion 3F and the Full
Restore on B1F were both picked up. The quiz was answered YES, NO,
NO, NO, YES, NO. The center healed Venusaur from 93 to 147. Pause
SAVE on the island door `(11, 12)` facing down wrote sequence 120,
sha256
`96e37257cb6d39b2ed7279484358e8d81c1bcaa0b0cad148630e90b5faf25c1d`
(`seq120-adventure.b.json`). Both potions were still in the bag, and
the six gate flags were set.

Blaine's party is Growlithe 42, Ponyta 40, Rapidash 42, Arcanine 47.
Double Edge was the only attack. Growlithe was in range of one more
hit, so no potion was spent on it. Max Potion was used before
Ponyta, Full Restore before Rapidash, and one Revive after Venusaur
fainted to Arcanine. Petal Dance and Razor Leaf were not selected.
The shift prompt was declined. The result is `BADGE_VOLCANO`,
`EVENT_BEAT_BLAINE`, `EVENT_GOT_TM38`, and `tm38` quantity 1. Money
went from 102 to 4755, which is the class base 99 times Arcanine's
level. Venusaur is level 48. Sequence 124 is the gym at `(3, 4)`
facing up, sha256
`4723cff52b015a27c4bc03d1010e3602d427508db56a6f2a1a8569c6e4d08813`
(`seq124-adventure.b.json`). It loaded. The eight trainers are
`static` on their `object_event` tiles. The guide is object 9,
`(16, 13)`, STAY, and it is the one actor in `delay`. That is the
same `SourceActors` bit: a STAY object that is not a trainer is
still marked random, so `NPCMotion` stores a wander delay. The
patch covers the guide too. Applying it will reject sequence 124.

The approach clip is
`20261112T141018Z-cinnabar-gym-blaine.mp4`, 400×240 h264, 89.64
seconds, 2688 LCD frames. Recording started at the island door and
the budget filled at gym `(5, 11)`, before A on Blaine.

Sequence 122 is the pre-fight island payload republished as the
other slot of that victory write. It has no badge. It is not the
continue.

## After the badge

Sequence 124 was continued by real input. Down from `(16, 17)`
returned to the island, and the center healed the party. Venusaur
is 150/150. Sequence 125 is the center at `(3, 3)` facing up,
sha256
`9b45b239b77e95954895bd6a309973ff9bfc2fcd0de222a29b0e56af3490d0cf`
(`seq125-adventure.b.json`). The badge, the beat flag, and TM38
are still set. The exit clip is
`20261112T141909Z-cinnabar-after-blaine.mp4`, 400×240 h264, 89.56
seconds, 2686 frames. It starts in front of Blaine and the budget
fills on the island at `(18, 9)`.

`data/maps/objects/CinnabarPokecenter.asm` gives the nurse, the
gentleman, and the link receptionist STAY. Those three are in
`delay` on sequence 125. The cooltrainer is WALK and is `ready`.
Sequence 125 loads on the current code. The same patch will reject
the three STAY delays. `normalize` was not relaxed, and the save
was not rewritten.

## Main's rejection

`origin/main` at `bf92c4fc` is merged. Its ledger row rejects the
`normalize` rewrite, which keeps a saved cell and clears the timer.
That file is no longer the patch on this branch. The patch now
changes only the random bit in `SourceActors`. The lane B tests
pass, with the STAY-random case still an expected failure.

## Toward Viridian Gym

`EndgameStory.badgeValue` is 95. The set bits are Boulder, Cascade,
Thunder, Rainbow, Soul, and Volcano. `BADGE_MARSH` is unset, and
`EVENT_VIRIDIAN_GYM_OPEN` is unset. `viridian_gym.required_mask` is
127, so `EndgameStory.gymDoor` stays locked until the Marsh Badge
is on the save. Cinnabar's north connection is Route 21, then
Pallet and Route 1. Giovanni's battle is not started.

## Back through Seafoam to Fuchsia

Sequence 125 left the Cinnabar Center by real input, boarded at
`(19, 13)`, and stepped east onto Route 20 `(0, 16)` still surfing.
Pause SAVE wrote sequence 126 there, sha256
`99953f44b97952f22505555acb8e0a1e985bf054ddd9beb068f6e794470135b8`
(`seq126-adventure.b.json`). The west Seafoam door is not on that
channel. The open water reaches the east beach at `(61, 12)`.

From that beach the east door `(58, 9)` returns to Seafoam 1F
`(26, 17)`. The same boulder path that opened the door, run
backwards, comes out the west door at Route 20 `(48, 6)`. The
island land there reaches `(61, 4)`, and surfing east stops on
the map edge `(99, 4)`. Sequence 127 is that edge, sha256
`275c66d659b01cf8ab6e9e1b290262fe79413c912d64f47269ee05601fc36a53`
(`seq127-adventure.b.json`). The clip is
`20261112T144033Z-seafoam-return-to-fuchsia.mp4`, 400×240 h264,
89.64 seconds, 2688 frames. It starts on the Cinnabar channel and
the budget fills on Seafoam B3F.

One more step east is Route 19 `(0, 40)`. Surfing north, landing
at `(4, 9)`, and walking the shore column reaches Fuchsia
`(23, 35)` facing up. Sequence 128 is that city tile, sha256
`3596d9104a49252c66b51f3753496aaa99e871046db27f7a9e8e01fc14cc7b8e`
(`seq128-adventure.b.json`). The bag still has no Fresh Water,
Soda Pop, or Lemonade. `BADGE_MARSH` is still unset. The continue
was sequence 128.

## The circle at the end of the Seafoam clip

`20261112T144033Z-seafoam-return-to-fuchsia.mp4` is fully lit through
the ladders. The black circle is the last few seconds, on B3F at
the wild battle the log records at `(23, 8)`. That drawing is
`IrisOutSubstate` in `overworldState.lua`, the same circle the
battle transition has always used. `fieldMoves.json` `dark_maps`
lists only Rock Tunnel 1F and B1F. `zCoast` and `coastStory*` set
no Seafoam darkness flag, so there is nothing for this lane to
clear. Seafoam stays fully lit once the iris finishes and the
battle starts.

Clips from here start when the pictured event starts. The name is
the event, not the walk that preceded it. Sabrina, Giovanni, each
Elite Four member, the Champion, and the Hall of Fame have to be
inside the recorded minute. The Cinnabar Gym collision grid keeps
its interior `#` walls. The open cells are the quiz corridors.
Nothing in that grid is a hole through a wall, and the review
frames did not show one, so no collision test was added.

## The Route 18 gate

Sequence 129 is the east door of Route 18 Gate, runtime `(9, 4)`
facing left, sha256
`ff09532cc7ade206b53255da25c6cc5c21fd2c000c23f5ea856a95174a3318d8`
(`seq129-adventure.b.json`). The gate JSON is unpadded. Runtime x
is source x plus 2, so `(9, 4)` is source `(7, 4)`. Stepping left
through the open row leaves on Route 18 `(32, 8)`, the cycling-road
side of the building. Sequence 130 is that tile, sha256
`c2962321266d0abc320677f66a2367641ac04acd7f8abc7a0437133cf28df8ff`
(`seq130-adventure.b.json`).

Sequence 131 walked the west side of the building to the north edge,
Route 18 `(10, 0)` facing down, sha256
`69eec4962c1899f78aea90551cfbde7710ce36abb4691ce07666bf57e38db3d3`
(`seq131-adventure.b.json`). The north connection does enter Route 17.
The bicycle is forced (`pokered:status6:BIT_ALWAYS_ON_BIKE`), and
Route 17 coasts south whenever no direction and neither A nor B is
held. A single press releases during its wait, so the arrival slid
back onto Route 18 before the command returned. Sequence 132 is that
same edge again, sha256
`f78b733c4268b86027a11d728679d6a1ca8782aaa1b3107599cee9104e81adda`
(`seq132-adventure.b.json`).

Holding B is the brake. The connection pause resets the field gesture
to consumed, and a held B keeps it consumed, so the next Up was ignored
until B was released while Up stayed held. That climb reached Route 16,
the gate, and Celadon. `EVENT_BEAT_ROUTE16_SNORLAX` is set and the
sprite was not standing, so the east road was open. The gate cleared
the forced-bicycle bit. Sequence 133 is Celadon `(0, 18)` facing
right, walking, sha256
`cec36007801d19a604b5516f6ebc663e4a27173a8f1fdbd060b4ad0a43f7efda`
(`seq133-adventure.b.json`). Money is still 4755. The bag still has
no Fresh Water. The continue was sequence 133.

## Fresh Water

Sequence 133 took the mart's west door, the elevator to 5F, and the
stairs to the roof. The left vending machine lists Fresh Water first,
at 200. Sequence 134 is the roof at `(10, 2)` facing up, sha256
`55a61f85378da191d7b551b800500a4626ba79ce966c5d577826fdb8bcb27a7b`
(`seq134-adventure.b.json`). Money is 4555. `freshWater` quantity is
1. The Saffron guard flag was still unset. The continue was sequence 134.

## Into Saffron

The roof stairs, the elevator back to 1F, and a down step off the
ground-floor mat returned to Celadon `(8, 14)`. Sequence 135 is the
mat before that step, sha256
`436a207025b0b57c297f06d2668df2e779dc28d431f71cb790205df27c21adcc`.
The east road is Route 7. The gate's west door tile `(11, 9)` is the
solid door graphic; the step-on warp is `(11, 10)`. Sequence 136 is
Route 7 `(10, 9)` facing right, sha256
`6765524ac2c3ec543308f079b3332739dce1683a2b10dfaef4b989fd04eff6d9`.

Stepping through the gate stood on the guard's trigger. He took the
Fresh Water. `pokered:wStatusFlags1:BIT_GAVE_SAFFRON_GUARDS_DRINK` is
set and the drink quantity is 0. The east door, then one step off
Route 7, is Saffron `(0, 18)` facing right. Sequence 137, sha256
`9516c33d6d2914138064493c471a2ac66fab6399b9eea71125fb8201d259bfe6`
(`seq137-adventure.b.json`). Money is 4555. `BADGE_MARSH` is unset.
The gym door is `(34, 3)`, the mart is `(25, 11)`, and the Pokémon
Center is `(9, 29)`.

## Silph Co. before the gym

Sabrina herself has no badge gate. The gym warp is `(34, 3)`, and the
only walkable neighbor is `(34, 4)`, where a Rocket stands until
`EVENT_BEAT_SILPH_CO_GIOVANNI`. This chain has to beat Silph Giovanni
before it can enter the gym. The Silph door is already open:
`EVENT_RESCUED_MR_FUJI` is set.

The Saffron mart purchase is a normal in-game save. Sequence 138 is
Silph Co. 3F `(4, 3)` facing right, sha256
`04ef0161e054108325e4347ddb57432a6e4555bc632244547db19eaf7fc61eff`
(`seq138-adventure.b.json`). `hyperPotion` is 2, `revive` is 1, and
money is 55. The walker stepped on the 5F warp `(11, 5)` before the
Card Key.

Sequence 139 stepped back through that warp, then fought the Rocket at
`(28, 4)`. It is Silph Co. 5F `(28, 2)` facing down, sha256
`b8289bfdadf58591eca4c505110ef5aa3519c77c925b98a2a8b29348f37d31b5`.
Venusaur is 85/150. Money is 1045. The two potions and the revive are
still in the bag. Sequence 140 is the same bag and HP, at 5F `(14, 3)`
facing left, sha256
`6810579230d81078ee0e767375079ab61c9433e96487516c61bf8e9ca151ecf2`.
Both north entrances to the Card Key corridor are Rockets.

Sequence 141 used the 9F warp `(9, 15)` to land on 5F `(9, 15)`, fought
the Rocket who sees `(9, 16)`, and stood at `(20, 16)` facing the Card
Key. sha256
`f2005922c4da4a0717d2ddaf57251634f0df8427eb05477f7cbb00541c8cc4d5`
(`seq141-adventure.b.json`). Venusaur is 121/150. Money is 2035.
`hyperPotion` is 1 and `revive` is 1, so the mart purchase is still in
the save. The bag already holds 20 stacks, and the Card Key quantity
is 0. The bag is full, which is why the ball stayed on the floor.

Tossing the antidote stack freed that slot. The same interaction then
took the Card Key. Sequence 142 is still 5F `(20, 16)` facing right,
sha256
`eaf44e60c46cabae4a4e8fe22dae205cae05b73f4c3a32da38c72dd598f15896`
(`seq142-adventure.b.json`). `cardKey` is 1, `hyperPotion` is 1,
`revive` is 1, and money is 2035. The two defeated Rockets block both
ways out of that corridor, so the walker stopped at `(25, 16)`.
Sequence 143, sha256
`e9bde95b40778004ece191de023ae7f95c527189e281a4d750d38b31828f8843`
(`seq143-adventure.a.json`), has the same bag. The continue is
sequence 143. The open route is the 9F warp `(9, 15)` and that floor's
elevator to 3F.

## Silph clip review

`20261112T163555Z-silph-co-scientist.mp4` and
`20261112T163724Z-silph-co-rocket.mp4` were read frame by frame.

SECRET KEY does not revive. The rocket bag cursor sits on SECRET KEY
while the list is scrolling, and the confirmed line is `RED used REVIVE`.
Revive is numeric id 53 and restores half of Venusaur's 150, which is 75.
SECRET KEY is numeric id 43, effect `unsupported`. `Battle:useItem` and
`Items.planUse` both return `unsupported-item-use` before the revive
branch, and the battle bag only opens a party target for heal, full
restore, cure, revive, and PP. `test_no_key_item_is_usable_in_battle`
covers every key item. It passes. There is no patch.

Mirror Shot is the move on screen. Magneton's B2W2 learnset has
`mirrorShot|25|-|429`, the Move literal is steel, and a level 28
Magneton still has it in the four-move window. pokered af519899 has no
`MIRROR_SHOT`; Magneton there learns SonicBoom at 21 and Thundershock
at 25. The steel row has no grass or poison entry, so
`TypeChart.getMatchup("steel", "grass", "poison")` is 1. The
`It's not very effective...` line is the next message, after
`VENUSAUR used DOUBLE EDGE!`. Double-Edge is normal, and normal against
electric/steel is 0.5. The chart stays as it is.

The item line and the recoil line are typed and then replaced. The
scientist clip reaches `RED used HYPER POTION on VENUSAUR` and the next
sample is already `MAGNETON used`. The rocket clip reaches
`VENUSAUR is dam` and the next sample is `RATICATE fainted`. Dialog
counts a held A while the typewriter is running, and one mashed A both
finishes the line and, on the next frame, confirms it. The finished
sentence is up for one frame. Lane E owns `Source/ui/dialog.lua`. The
failing test is `tools/tests/test_lane_e_battle_review.py`
(`test_mashed_a_holds_the_finished_battle_line`, expected failure) and
the patch is `tools/notes/lane-e-battle-message.patch`. It is not
applied. A mashed A has to leave the finished line up for 10 frames
before the next press turns the page. `advance()` still presents a
page for the learning contract, which acknowledges that page on the
following A.

The same two fights were played again from sequence 143. The new
game-screen clips are `20261112T171755Z-silph-co-scientist.mp4`
(400×240, 39.72s) and `20261112T171900Z-silph-co-rocket.mp4` (400×240,
35.52s). Each clip is the fight itself. The message patch is still
unapplied, so those clips still show the short page. The 7F rival
blacked out to Saffron `(9, 30)` while the white-out dialog was up.
That run ended before an overworld save, so sequence 143 stayed the
continue until the next overworld Pause-Save.

Magneton's Mirror Shot stays. The learnset source is Gen V / B2W2, not
pokered. `docs/plans/full-game-goal.md` section "1. What we are building"
puts battle rules, base stats, the physical/special split, learnsets,
and the 17-type chart on **Gen V / B2W2**, and the next sentence says
not to revert combat to Gen I for fidelity. The Combat row of
`docs/validation/fidelity-ledger.md` records the same enhancement.
`Source/data/pokemon.lua` loads the B2W2 level-up lists, including
Magneton's `mirrorShot` at level 25. None of those files were edited.

## Silph Giovanni

Sequence 144 is the 1F door mat, `(10, 17)` facing down, sha256
`4aa0fa84ce70945ea5f789c0954eae3a28cea6ed17a2b1411887fa23c9be2c6f`
(`seq144-adventure.b.json`). 9F door 2 and door 3 are open. The bag is
still the sequence 143 bag. Stepping south off that mat leaves the
building. Sequence 145 is outside the Saffron Center, `(9, 30)` facing
down, sha256
`57fe445510afce08cda0a4e87a4b30d0fffd078291f8130b4045423c4be072c5`.
Four Great Balls and four Poké Balls were sold, then one Hyper Potion
and one Revive were bought. Venusaur is 150/150. Money is 635.
`hyperPotion` is 2 and `revive` is 2.

Sequence 146 is the Pause-Save on 3F `(10, 8)` facing right, before the
warp that lands on the 7F rival. sha256
`b2bf2026420669bdc782c1b734f7ce294b6b9956da570fa9ac63945ee0f03d99`
(`seq146-adventure.a.json`). The 3F Hyper Potion ball is taken.
Venusaur is 72/150 after that floor's Rocket. Money is 1475.
`hyperPotion` is 3 and `revive` is 2. The rival was then beaten
(`EVENT_BEAT_SILPH_CO_RIVAL`, `SILPH_STORY_V1_RIVAL_LEFT`). The 11F
Rocket blacked the party out. Sequence 147 is that white-out, Saffron
`(9, 30)` facing down, sha256
`45592f483756e01d85c2c35852073f25431a20081039f4251d644111165de6bf`.
Venusaur is 153/153. Money is 2037. The potions and the Revive are
gone. The rival flag is set, so the 7F landing no longer starts a fight.

Sequence 148 bought one Hyper Potion and stood on 3F `(10, 8)` again,
sha256
`50b2d7d9418ea696981739dbd2b21b256cfce50b39c883cd867390687b81128c`.
Venusaur is 153/153. Money is 537. Sequence 149 is the Pause-Save on
11F `(6, 14)` facing up, with the card door already open, sha256
`02da82ccac5655645f19cc1b80d8925c3d3a4d3afdc21dee678c88160e198468`.
Venusaur is 49/153 after the 11F Rocket. Money is 1497. `hyperPotion`
is 1. The first Giovanni attempt spent that potion and whiteed out
before a save, so 149 stayed the continue. The winning fight is
sequence 151, 11F `(6, 13)` facing up, sha256
`591e872ecbfabf6d9d01d477e9ac95822b0f0c15024f7541e873a2bb7936c171`.
`EVENT_BEAT_SILPH_CO_GIOVANNI` is set. Venusaur is 86/156. Money is
5556. Sequence 152 is the same spot, sha256
`af199881ab1ab1d375f44da8188d21785ad743a4161d7b80c5845f292c027266`.
The fight clip is `20261112T181512Z-silph-co-giovanni.mp4`, 400×240
h264, 61.12 seconds, 1832 game-screen frames. Razor Leaf was the move
into Nidorino, Rhyhorn, and Nidoqueen.

The 11F elevator is not connected to Giovanni's room on the base
collision. The way out is the 7F warp `(3, 2)`, then 7F `(5, 3)` back
to 3F, then the 3F elevator. Sequence 154 is outside the Center after
that walk, a heal, and a Hyper Potion plus a Revive, sha256
`9b552fd86793866ae3e58a909831dd37735f8c3dfa5f2ed6c89d67189731dcc1`.
Venusaur is 156/156. Money is 2556. Sequence 155 is the Pause-Save in
the gym at `(10, 9)` facing left, one step from Sabrina, sha256
`3f0029f4000d706e1e2c8de179422a8f6d7b18372293560d60ab457c46f1bb95`.
Sabrina's record is `talk_only` with sight 0, so the step onto `(9, 9)`
does not start the fight. Sequence 156 is that tile facing up, sha256
`958908d9e6e830778d1effacfa78eddc0ad559301cd183bdb68935df1be64537`.
Pressing A there starts the battle. Sequence 158 is the same tile after
the win, sha256
`2ec276afc813f212a319e1afbbb0d633bc52664be7254da7b34516f3f2da2be5`
(`seq158-adventure.a.json`). `BADGE_MARSH`, `EVENT_BEAT_SABRINA`, and
`EVENT_GOT_TM46` are set. Venusaur is level 51, 81/159. Money is 6813.
`revive` is 1. The clip is `20261112T182228Z-saffron-gym-sabrina.mp4`,
400×240 h264, 53.36 seconds, 1600 frames, the whole fight.

The gym door mat does not leave until the step south off it. Sequence
166 is outside the Saffron Center, `(9, 30)` facing down, sha256
`7481c4c07dfa38cebe60ca3e8d638abd64985bbc255c9b013f0914484b3c8dd4`
(`seq166-adventure.a.json`). Venusaur is 159/159. Money is 813.
`hyperPotion` is 3 and `revive` is 2. `BADGE_MARSH` and
`EVENT_BEAT_SILPH_CO_GIOVANNI` are set. The continue is sequence 166.
Viridian Gym is the next door.

## Viridian Giovanni

The walk from Saffron to Viridian was real input: Route 5, Cerulean,
Route 24 on Surf, Mt. Moon, Route 3, Pewter, Viridian Forest. Sequence
172 is the Pause-Save inside Viridian Gym at `(3, 3)` facing up, before
Giovanni, sha256
`6726faf5f3a4a5f36cfb89a5a210c6a938837f46febede42df47f8a4cb49ef70`
(`seq172-adventure.b.json`). Venusaur is 159/159. Money is 813.
`hyperPotion` is 3 and `revive` is 2. The Earth Badge is not set.

The first win set `BADGE_EARTH` in memory and then crashed before a
save. Playdate's `json.decode` stores a `\u00XX` escape as one Latin-1
byte, and `SourceText.expand` rejects that byte. The prize line in
`Source/data/endgame/play.json` was `<PLAYER> got \u00a5@`, and
`POKÉMANIAC` in `story.json` was the same kind of escape. The generator
now writes raw UTF-8, matching the other dialogue banks, and
`test_playdate_json_keeps_latin1_letters_as_utf8` pins it. The gender
signs were already valid UTF-8 after decode. The in-memory win was not
copied into a save.

The refight from sequence 172 won again. Sequence 174 is the gym at
`(2, 2)` facing up, sha256
`0c171791e8af487b41cd00de9904682d951a8eef29c29c72bfd3c49114420585`
(`seq174-adventure.a.json`). `BADGE_EARTH`,
`EVENT_BEAT_VIRIDIAN_GYM_GIOVANNI`, and `EVENT_GOT_TM27` are set.
Venusaur is level 51, 106/160. Money is 5763. The three Hyper Potions
and both Revives were spent. `fullHeal` is 1 and `tm27` is 1. Pidgey
evolved to Pidgeotto. The fight clip is
`20261112T192809Z-viridian-gym-giovanni.mp4`, 400×240 h264, 89.92
seconds, 2696 game-screen frames. It is the first attempt and ends on
Rhydon. The winning fight was not filmed again.

Sequence 176 is outside the Viridian Center, `(23, 26)` facing down,
after the heal, sha256
`f31d3aa7542ba231f86a5064f93471dfdc692eb2004a5f94b826a94631466953`
(`seq176-adventure.a.json`). Venusaur is 160/160. Money is 5763.
`fullHeal` is 1, `hyperPotion` is 0, and `revive` is 0. Sequence 176
was the continue. Route 22 is the next door. Supplies for that rival
still had to be bought; Viridian Mart does not sell them.

The prize-text edit stayed on this branch. `story.json` and
`tools/tests/test_endgame_story.py` are the generated story and its
pin. `play.json` is the extra endgame text. None of those is lane E's
dialog decoder, so there is no `tools/notes/lane-e-json-latin1.patch`.
A scan of the dialogue and data JSON found no other `\u00XX` escapes.
Six older files under `docs/validation/` still contain `\u00e9` in
saved evidence. They are not loaded by the game.

## Supplies and the Route 22 tile

Sequence 178 was Pallet Town `(5, 16)`. The walk north was real input:
Route 1, Viridian, the forest, Pewter Center (sequence 179), Route 3,
Mt. Moon, Cerulean Center (sequence 180), the Cerulean house, Route 5,
and the Saffron Mart. Eight Poké Balls were sold. Three Hyper Potions
and one Revive were bought. Sequence 181 is outside the Saffron Center
at `(9, 30)` facing down, sha256
`9dca729c73bb3ef3cfea1106b02e2566d4de5ec00c9c98aa0d4c899ee6522c22`
(`seq181-adventure.b.json`). Venusaur is 160/160. Money is 1033.
`hyperPotion` is 3, `revive` is 1, and `fullHeal` is 1.

The return through Mt. Moon left Venusaur at 54/161. Sequence 182 is
the Pause-Save on Route 22 `(30, 5)` facing up, one step east of the
rival tiles, sha256
`713476df9ee306329a8b780402bf92e94fcf64f3aba2fd2b009d0cdf26ab9143`
(`seq182-adventure.a.json`). The same bag is intact. Stepping west
onto `(29, 5)` did not start the second rival.

`CeruleanRoutes.check` belongs to the route scripts lane D extended
for this fight. With the first rival skipped, `EVENT_1ST` is clear and
`pokered:ROUTE_22:objects:1` is not defeated, while Giovanni has set
`EVENT_2ND_ROUTE22_RIVAL_BATTLE` and `EVENT_ROUTE22_RIVAL_WANTS_BATTLE`.
The first branch claims the tile and `CeruleanRoutes.plan` returns
`unavailable-rival`. pret/pokered `Route22DefaultScript` checks
`EVENT_1ST` first and otherwise starts the second fight from
`EVENT_2ND`, with no defeated-trainer requirement. The check is applied on this branch as
`tools/notes/lane-d-route22-second-rival.patch`, with
`tools/tests/test_lane_d_route22_second_rival.py`. Lane E can take that
same patch for main.

The tile then started `pokered:ROUTE_22:objects:2`. The rival walked
the four steps and the event died with `source-actor-already-claimed`:
the walk still held the NPCMotion lease, and `TrainerEvents:prepare`
rejects a second owner. `EventState:startTrainer` now releases that
lease first, matching the other story controllers. The notes patch is
`tools/notes/lane-e-trainer-lease.patch` and the test is
`tools/tests/test_lane_e_trainer_lease.py`. Lane E can take that for
main as well.

Sequence 184 is the healed Pause-Save on Route 22 `(30, 5)` facing up,
sha256 `c31c967cbe3addb6f847b43befb7702155a370a13730302f43befc9eef4d59bd`.
Venusaur is 161/161. Money is still 1033. The filmed attempt spent two
Hyper Potions and the Revive, beat the first five Pokémon, and blacked
out as Alakazam fell to 3 HP. Sequence 186 is outside the Viridian
Center after that blackout, sha256
`0a4f0c51878780a6469d480883f4b7640418c5a5e98b9fd6607f58b0e88c1a3f`.
Money is 516. `hyperPotion` is 1 and `revive` is 0. A later attempt
that reached Alakazam again spent the last Hyper Potion and leveled
Venusaur to 53. The level-up Solar Beam prompt was refused.

Sequence 192 left the player on Route 22 `(30, 5)` facing up, with the
blackout checkpoint at Viridian `(23, 26)`. sha256
`5d503bdaef87398e9bd90d1cae555715c2b9e3d3f706201d798bc09f34c8f5e3`
(`seq192-adventure.a.json`). Venusaur was level 53, 162/167. Money was
64. `fullHeal` was 1. `hyperPotion` was 0 and `revive` was 0. That
wallet is not a blocker: wild battles and Pokémon Centers are free.

The two Rare Candies are not key items and their effect is unsupported,
so they were sold at the Saffron Mart for 2400 each. Three Hyper
Potions were bought. A fisherman on Route 12 paid out on the walk
south. Sequence 195 is outside the Fuchsia Center at `(19, 28)` facing
down, sha256
`a7703f103591326fc0de2a10e2fda4d4bca8b7b1411dd085b8b6cb2e5598d3f3`
(`seq195-adventure.b.json`). Venusaur is 167/167. Money is 1309.
`hyperPotion` is 3. `fullHeal` is 1. `revive` is 0.

`Zone:checkEncounter` is grass-only and is not the walk. The step uses
`FieldEncounters`, and `encounterPolicyAt` already follows pokered
`TryDoWildEncounter`: on a cave, dungeon, or indoor map at or after
`FIRST_INDOOR_MAP` whose tileset is not `FOREST`, the grass rate
applies to any walkable land tile. Mansion, the Power Plant, Seafoam,
Rock Tunnel, Victory Road, and Cerulean Cave all have `grass_tile`
-1, a nonzero rate, and walkable land. Mt. Moon already spawned wild
Pokémon on that path. The named floors are locked in
`Source/dev/caveEncounterContracts.lua`. No engine patch: the earlier
"never rolls" line was the grass helper, not the map.

Route 22 `(29, 4)` and `(29, 5)` are the only walk to the Route 22
gate, so Victory Road stays behind the rival. Mansion and Seafoam do
not connect from here. The Power Plant does, through Rock Tunnel, and
its table (rate 10, up to the mid-30s) is the best floor the walk can
reach before that fight. Sequence 201 is outside the Fuchsia Center
at `(19, 28)` facing down, sha256
`c3fda9c6d0f670ad877e686d0e12e840c5fb1eaa684b66682a768ae8082c3b8b`
(`seq201-adventure.b.json`). Venusaur is still 53 and 167/167.
Pidgeotto is 28 and 78/78. Money is 1309. `hyperPotion` is 3. The grind
moves to the Power Plant and heals at the Rock Tunnel Center. Full
Restores and Revives stay an Indigo lobby purchase.

Sequence 218 is the healed continue on Route 10 `(11, 20)` facing
down, sha256
`7240a3b471499ef445de042d511ca28be13dd27192b649352051e508866022fe`
(`seq218-adventure.b.json`). Venusaur is 55 and 173/173. Pidgeotto is
31 and 86/86. Money is 1404. `hyperPotion` is 3. One blackout on an
earlier plant exit halved the wallet from 2809 to 1404. Venusaur leads
the Power Plant and uses Razor Leaf there. The grind leaves for the
Rock Tunnel Center while Venusaur is still above the faint line, and
that walk runs from wild battles. The Route 22 rival waits until
Venusaur is about 58.

`20261112T232531Z-power-plant.mp4` at 0:05–0:16 is the forced-switch
menu. The prompt is "Choose a POKEMON!" and the cursor alternates
between fainted Pidgeotto and healthy Bellsprout. No rejection line is
drawn. The harness had aimed that menu at slot 1 whenever Venusaur
still had HP, so it stepped off the fainted lead and then stepped
back, and never pressed A. pokered `ChooseNextMon` rejects only a
fainted row and leaves the menu open. A live faint of Poliwag, Down
onto Venusaur, and A was accepted on the list phase. Venusaur entered
and finished that Magnemite. No engine patch.

Clip `20261112T214238Z-route22-rival.mp4` around 0:17 shows "VENUSAUR
is" / "trying to learn" with YES/NO already open. The harness did not
skip the later pages. `decline_learn` presses Down and A only after
the snapshot phase is already `ask`, and `LearningState:showAsk`
opens that menu while `battleText` draws only the first two-line page
of the whole `_TryingToLearnText`. pokered `PrintText` pages that
script (`<LINE>`, `<CONT>`, `<PARA>`) and `TryingToLearn` opens YES/NO
only after `PrintText` returns on the last page. The ask path does
not use `Dialog`, so `tools/notes/lane-e-battle-message.patch` does
not cover it. The handoff is
`tools/notes/lane-e-learn-pages.patch` with
`tools/tests/test_lane_e_learn_pages.py`. It is not applied on this
branch. Solar Beam at level 53 is the B2W2 learnset. The é in the
party name is left for the queued font work.

Clips, lane I's gray encode (`lutrgb` threshold, `format=gray`,
libx264 crf 0, `-pix_fmt gray`, full range), 400×240, decoded pixels
only 0 and 255: `20261112T213834Z-route22-rival.mp4` and
`20261112T214238Z-route22-rival.mp4` (2692 frames, 89.8 seconds, the
attempt that reached Alakazam). This ffmpeg's libx264 stores that
encode as `yuvj420p`; the decoded frame is still the 1-bit panel.

## Potion menu and clip encode

A Hyper Potion chosen after FIGHT was already inside the move list, so
the command loop selected Razor Leaf or Double Edge and never opened
the bag. `leave_move_menu_for_item` presses B first and returns to
FIGHT/BAG/POKEMON/RUN. The item is used on the next command.
`tools/tests/test_lane_b_harness.py` covers that check.

ffmpeg exit 243 used to raise `CalledProcessError` from the clip
encode, and the fight returned before the post-battle Pause-Save.
`battle_continues_after_clip` is true for every status, including 0
and 243. The failure is logged and the battle save still runs.

Sequence 344 is the Pause-Save on Route 2 `(3, 11)` facing up,
sha256
`6009671d35813566cff45df574ad867322f686318f84293ac2bb5ac25c0423c2`
(`seq344-adventure.a.json`). Venusaur is 58, 182/182, xp 190041,
Razor Leaf 23. Money is 1404. `hyperPotion` is 3. `fullHeal` is 1.
`revive` is 0. The blackout checkpoint is Viridian City `(23, 26)`
facing down. Bellsprout's moves are Cut, Growth, Wrap, and Sleep
Powder. `EVENT_BEAT_ROUTE22_RIVAL_2ND_BATTLE` is unset. The walk
that wrote it passed the Viridian Forest north gate at sequence 341,
sha256
`ad9bafbbde3b1873aaaa2d2c9b5587eeb987e8a07e68e242e9c11b935462090e`.

The Route 22 losses are the pokered `Rival2Data` party for a
Bulbasaur starter: Pidgeot 47, Rhyhorn 45, Exeggcute 45, Gyarados 47,
Alakazam 50, Charizard 53. Charizard's Flamethrower is the knockout.
That party is not an engine bug.

## Cerulean Center continue

Play stopped inside a Pokémon Center. The Route 22 rival fight was
not underway. Sequence 422 is the Pause-Save in Cerulean Poké Center
`(3, 3)` facing up, sha256
`060aed802805448affeb9f79f18e99224542c01d8c5a66560e698739a50ce36c`
(`seq422-adventure.a.json`). `SHA256SUMS` lists that file.

Venusaur is 58, 182 HP, xp 190279. The Center restored Razor Leaf to
25. Moves are Petal Dance, Take Down, Razor Leaf, and Double Edge.
Bellsprout is 24 with Cut, Growth, Wrap, and Sleep Powder. Pidgeotto
is 31 with Tackle, Sand Attack, Gust, and Quick Attack. Drowzee is 24,
Sandshrew is 14, and Poliwag is 10. Money is 1404. `hyperPotion` is 3.
`fullHeal` is 1. `revive` is 0. `BADGE_EARTH` is set.
`EVENT_BEAT_ROUTE22_RIVAL_2ND_BATTLE` is unset. The blackout
checkpoint is Cerulean City `(19, 18)` facing down. Level 59 needs
xp 199999, so this continue is still level 58.

Sleep Powder is only on Bellsprout. Charizard moves first and knocks
that Bellsprout out before the powder. No party or boxed Pokémon
knows Leech Seed, and there is no move relearner. X Accuracy, X
Attack, X Defend, X Speed, and X Special are `effect = "unsupported"`.
`Battle:useItem` accepts heal, full restore, cure, revive, and PP, so
a bought X Speed does not raise Speed. One stage is 3/2. The handoff
is `tools/notes/lane-e-x-items.patch` with
`tools/tests/test_lane_e_x_items.py`. It is not applied. Guard Spec.
and Dire Hit are not a single stage and stay unsupported.

## Faint line before the slide

`20261119T144452Z-route22-rival.mp4` at about 8 seconds shows
`DROWZEE fainted!` while the bar reads 60/69 and the sprite is
standing. Near 15 seconds `SANDSHREW fainted!` is up at 5/41 with
Sandshrew still on its feet. The `144824Z` retake shows
`POLIWAG fainted!` at 12/28 with the sprite still on the platform.
Later frames of the same line reach 0 HP and start the slide, so the
text is queued with the drain instead of after it.

`Battle:_registerFaints` calls `say` and then `present("faint")`.
`say` parks the script on the message while `updateVitals` is still
stepping the bar, and the slide does not start until that message is
dismissed. The handoff is `tools/notes/lane-e-faint-order.patch`
with `tools/tests/test_lane_e_faint_order.py`. It presents the slide
first, which waits for the drain and `SlideDownFaintedMonPic`, then
prints the line. It is not applied.

The later Route 22 clips are the same bug on a long tween.
`20261119T145127Z` prints `DROWZEE fainted!` with the confirm arrow
at 46/69 and at 26/69. `145428Z` prints it at 53/69 and prints
`POLIWAG fainted!` at 20/28. `153952Z` prints `SANDSHREW fainted!`
at 32/41 and `POLIWAG fainted!` at 24/28. The sprites are standing.
`updateVitals` steps `maxHP/30`, so 180 of a 200 HP bar is still
about 47 after the 20-frame slide. The line has to wait until that
bar is 0. Bellsprout's faint line in `153952Z` comes after 0/58
only because `It's super effective!` occupied the box for the whole
drain. The partial strings in those clips (`VENUSAUR is damaged by
rec`, `CHARIZARD used`, `PIDGEOTTO used QUICK`, `It's s`, `BEL`) are
the typewriter. The next frames finish `recoil!`, `WING ATTACK!`,
`FLAME BURST!`, `SLASH!`, `It's super effective!`, and
`BELLSPROUT fainted!`, and the arrow is up before the next page.

## Route 22 rival 2

The fight was real input from the Viridian Center, Razor Leaf restored
to 25, two Hyper Potions in the bag. Sequence 426 is the win on
Route 22 `(29, 5)` facing down, sha256
`718866c42a3de3c67e2f1d93f1bf73aed0362df107b5fcdbecb42cb084a2b9cc`
(`seq426-adventure.a.json`). `EVENT_BEAT_ROUTE22_RIVAL_2ND_BATTLE` is
set. Prize money took the bag from 1337 to 4782. The clip is
`/opt/cursor/artifacts/lane-b/20261119T162301Z-route22-rival.mp4`.
It shows `CHARIZARD fainted!`, Pidgeotto gaining 5968 EXP and growing
to 35, then BLUE's overworld `What!?`.

Venusaur level 60 used Double-Edge. Rhyhorn took Razor Leaf.
Bellsprout was sent in on the Gyarados prompt and fainted before
Sleep Powder (that PP is still 15). The Charizard prompt confirmed
Venusaur, who was already out, so the powder never reached Charizard
either. One Hyper Potion brought Venusaur back to 188. Two
Double-Edges left Charizard at 81, Venusaur fainted, and Pidgeotto
finished it. The healed continue is sequence 429 outside Viridian
Poké Center `(23, 26)`, sha256
`4cfb6d1a355ae022a58ae22f76504bb2646ed603c23f3a3d1d70b284abb81c1c`.
Venusaur is 60 with 188 HP. Bellsprout is 24. Pidgeotto is 35.
Drowzee is 24, Sandshrew is 14, and Poliwag is 10. Hyper Potions are
spent. The Center heal walked onto Route 23 and into Victory Road.

Sequence 440 is inside Victory Road 1F `(2, 10)` facing up, sha256
`b675427c30db9f05e4d2dda6c6a61d0f531662526d4fa8279ac6ef48ae7e3cf2`.
Strength is on. The boulder that started at `(2, 10)` now sits at
`(2, 9)`, and a further push north does not move it. `(2, 8)` is a
wall, and the player cannot stand west or north of that boulder.
Pokered's only 1F boulder script is `CheckBoulderCoords` for
`(17, 13)`, which sets `EVENT_VICTORY_ROAD_1_BOULDER_ON_SWITCH` and
opens block `(4, 6)`. That 2x2 is the way around the stuck boulder
to the `(1, 1)` stairs. Boulder 1 at `(5, 15)` can be pushed there.
The stand for the push off the bottom row is the exit mat `(9, 17)`,
which is an edge door and only leaves when you walk down.

## Recoil KO still runs the next move

`20261119T162301Z-route22-rival.mp4` at 0:15-0:19 shows Venusaur
moving first, using Double-Edge, and fainting from recoil. Charizard's
queued Wing Attack still runs, and the hit plays on the empty player
platform. `Battle:resolveRound` treats `handleFaint`'s `"replacement"`
as permission to run the next queued action. The foe is still alive,
so the attacker check does not skip it, and `performMove` announces
and presents the move before `moveHasTarget`. Gen V does not run a
queued move whose target has already fainted. Residuals still resolve,
then the forced switch. The handoff is
`tools/notes/lane-e-recoil-ko.patch` with
`tools/tests/test_lane_e_recoil_ko.py` and
`tools/tests/recoil_ko_host.lua`. It is not applied. The live host
still prints `CHARIZARD used WING ATTACK!`. The patched host skips
that line, stays on `forcedSwitch`, and does not spend Wing Attack PP.

## Victory Road stops on a hidden boulder

The 1F switch at `(17, 13)` was set with Strength. Entering 2F clears
`EVENT_VICTORY_ROAD_1_BOULDER_ON_SWITCH`, which matches `applyRoom`.
The 2F west switch was set the same way: the boulder from `(4, 14)`
now sits on `(1, 16)`, and `EVENT_VICTORY_ROAD_2_BOULDER_ON_SWITCH1`
is true. A blackout on 3F sent the party to the Viridian checkpoint
and cut the money from 4782 to 2391. The walk back set the 1F switch
again and the 2F west switch again.

The east 2F switch at `(9, 16)` needs the boulder that pokered places
at `(23, 16)` (`TEXT_VICTORYROAD2F_BOULDER3`, objects:13). That object
is always in the pokered object table. This port hides it while
`TOGGLE_VICTORY_ROAD_2F_BOULDER` is true, and entering Route 23 sets
that toggle. The boulder never spawned. The other two 2F boulders
cannot reach `(9, 16)`.

With that gate closed, the lobby route walks through the 3F boulder
homes, including `(13, 12)` and `(24, 10)`. The player is standing at
3F `(13, 11)` facing down, with the `(13, 12)` boulder in the
corridor. That boulder can be pushed one tile south, onto the same
corridor, and no farther. Opening both 2F gates leaves a lobby route
that goes around those boulders. The handoff is
`tools/notes/lane-e-victory-boulder.patch` with
`tools/tests/test_lane_e_victory_boulder.py`. It is not applied.
`Source/` is unchanged.

Continue from sequence 577, Victory Road 3F `(13, 11)` facing down,
sha256
`bb29844f2c9395d8a0e5464f3fe9b8b72fe9ece8264111920e68400b271b06e1`.
Venusaur is 61 with 180 HP. Bellsprout is 24, Pidgeotto is 35,
Drowzee is 24, Sandshrew is 14, and Poliwag is 15. Money is 2391.

## Pallet fly id blocks the same save

Lane E's tip `310e0d36` is merged. `pokered:VICTORY_ROAD_2F:objects:13`
is no longer in `VISIBILITY`, so the Route 23 toggle does not hide the
puzzle boulder. The title menu still will not continue sequence 577.
`fieldTravel.visited` contains `pallet_town`, and the fly table now
allows only `pokered:PALLET_TOWN`. `FieldTravel.normalize` reports
`unknown or duplicate Fly city`, both slots are corrupt, and the menu
is NEW GAME / OPTION. The save was not rewritten. The alias is
`tools/notes/lane-e-pallet-fly-alias.patch` with
`tools/tests/test_lane_e_pallet_fly_alias.py`. It is not applied.

## Lorelei faints the full-HP lead

Lane E's alias is merged at `61d7a0f5` (`2e808332` inside `42b12431`).
CONTINUE on sequence 577 opened Victory Road 3F `(13, 11)` facing
down. No save was rewritten. The 2F boulder at `(23, 16)` was pushed
onto `(9, 16)`, the 1F switch was set again on the return, and the
walk reached the Indigo lobby and Lorelei's room.

The lobby nurse is behind the counter at `(7, 6)`, which is already
`terrain.counter`. Standing on `(7, 7)` and facing up is the talk.
The earlier walk tried to stand on the counter tile, so the heal never
started. Money is 597. The bag has one Full Heal and no potion that
restores HP, and the Indigo clerk's Revive is 1500.

Lorelei was fought from that room at Venusaur 61, 191/191, Razor Leaf
25. Dewgong and Cloyster faint to Razor Leaf. Slowbro then knocks
Venusaur out. The unsaved battle had him at level 62, 0/194, Razor
Leaf 20, after five Razor Leaves. The published save is still the
pre-fight room. Another loss would black out to Viridian and cut 597
in half, so the attempt was stopped there.

Lance's scripted walk is the next engine block once this fight can be
won. `WalkToLance_RLEList` is simulated joypad and its second step,
`(24, 14)`, is solid. The entrance plan does not set `plan.simulated`,
so `EventState:startMove` fails with `blocked-scripted-move`. The
handoff is `tools/notes/lane-e-lance-walk.patch` with
`tools/tests/test_lane_e_lance_walk.py`. It is not applied.

Continue from sequence 637, Lorelei's room `(5, 5)` facing up, sha256
`7904c5407cfa0f64810cc6c70befcfed8fbba535905eeef7d63b9c42c99bfc48`.
Venusaur is 61 at 191/191. Bellsprout is 24, Pidgeotto is 35, Drowzee
is 24, Sandshrew is 14, and Poliwag is 24. Money is 597. The fight
clips are `20261119T203842Z-elite-lorelei.mp4` and
`20261119T204111Z-elite-lorelei.mp4` under `/opt/cursor/artifacts/lane-b/`.

## Lorelei retry is not a real win

Sequence 637 stays the continue point. Plan (a) does not win under
Gen V damage and Lorelei's move scores (`trainerLayers.LORELEI` is
`{1, 2, 3}`). The blackout is the next real-input step: let the loss
save, then train on wild encounters around Victory Road, Route 23,
and Viridian, earn money, and buy Revives plus Hyper Potions or Full
Restores at the Indigo lobby before entering again. No save edits,
no teleports, no gifted items.

Venusaur is Sassy, 191 HP, Attack 123, Speed 133. His moves are
Petal Dance, Take Down, Razor Leaf, and Double-Edge. Leech Seed and
Sleep Powder are not in those four, and there is no move relearner.
Razor Leaf into the Blue trainer IVs (16/18/16) is 92–110 versus
Dewgong's 169, 48–56 versus Cloyster's 124, and 68–84 versus
Slowbro's 175. He outspeeds all three (89, 87, and 46).

Dewgong's last four moves are Sheer Cold, Take Down, Dive, and Aqua
Tail. Sheer Cold is ice, so the super-effective layer prefers it, and
it is a 30% OHKO. Cloyster's last four are Aurora Beam, Spike Cannon,
Spikes, and Icicle Crash. Aurora Beam is 54–66 and Icicle Crash is
90–108, both ice, so they tie for the preferred score. Venusaur needs
three Razor Leaves, so Cloyster lands two hits. Two Icicle Crashes
are 180–216 into 191 HP. The logged fight spent the HP bar before
Slowbro. Slowbro's last four are Slack Off, Withdraw, Amnesia, and
Psychic. Psychic is 43–52 into Venusaur. On turn 0 the setup layer
prefers Withdraw or Amnesia. After that, Slack Off heals half.

Bellsprout is level 24, 58 HP, Speed 25, with Sleep Powder at 75%.
Slowbro's Psychic is 252 into that 58, and Slowbro is faster, so the
powder only exists on a turn Slowbro does not attack. Drowzee is
level 24, Speed 24, and his moves are Flash, Disable, Confusion, and
Headbutt. He has no Hypnosis. Pidgeotto is level 35, Speed 62, so he
does move before Slowbro, but Gust is 10–13 into 175 HP and Psychic
is 115 into his 96. Poliwag knows Hypnosis and is Speed 52, and
Psychic is 240 into his 53. The bag has one Full Heal and no HP
item. Money is 597. Revive is 1500 and Full Restore is 3000.

Lane E's Lance walk is on `cursor/lane-e-integration` at `ff780744`.
Merge that tip before entering Lance's room. It is not needed for
Lorelei, Bruno, or Agatha.

`20261119T204111Z-elite-lorelei.mp4` is 400×240 at 25 fps. Frames
through the iris show the GB text page and an empty enemy platform.
About one second in, the same "LORELEI wants to battle!" line is
still up and the box has switched to the system font: one
proportional line, ink about 14px tall, while the GB page uses 20px
tiles on two rows. That hold lasts through the trainer exit. It is
the `_wrapped` fallback in `BattleScene:drawBattleField`. Enter also
sets the line before `syncMessage`, so the first paint can take the
same path. The handoff is `tools/notes/lane-e-battle-font.patch`
with `tools/tests/test_lane_e_battle_font.py`. It is not applied.

The empty platform is the missing class, not a missing sheet.
`images/title/trainers/` already has LORELEI, BRUNO, AGATHA, LANCE,
and RIVAL3. `trainerRow` does not copy `class_source`, and the
champion row is built without `champ.class_source`, so
`BattleState.trainerClassFor` returns nil and `drawTrainer` returns.
The Route 22 rival row drops `rival.class_source` the same way. The
handoff is `tools/notes/lane-e-trainer-pic.patch` with
`tools/tests/test_lane_e_trainer_pic.py`. It is not applied.

## Lorelei blackout saved

The intentional loss wrote sequence 638 at Viridian City `(23, 26)`
facing down, sha256
`07ae3618c40e71afe8548c423148945a9e2c883c025be62f3473caca03d1b536`.
Money is 298. Venusaur is 62 at 194/194. The checkpoint is still that
Viridian tile. Plan (a) was not retried.

The next boots walked back into Victory Road before the stocked check,
and Strength looked at party slot 5 after Sandshrew had been moved to
the front, so the boulder menu never opened. Sequence 646 is that cave
tile, Victory Road 1F `(2, 11)` facing up, sha256
`017983a6a21c9ad2ac105c71b358cec8c266f6470bfbc82dd903eb64d1ad7100`.
Sandshrew is 0/41. Bellsprout is 24, Pidgeotto is 35, Drowzee is 24,
and Poliwag is 24. The driver now leaves for the Viridian Center
before any Elite Four door, then trains Pidgeotto on Route 23
Sandshrew and Spearow. Lorelei stays closed until a Revive, a Hyper
Potion or Full Restore, and two backups at level 40 are in hand.

The cave exit saved as sequence 648, Route 23 `(4, 32)` facing down,
sha256
`215d13c0f0c87b2b9ccbf75fe906aa7871e947114e367a72fdd2427925c5b1ed`.
Venusaur is in front at 194/194. Sandshrew is still fainted. That is
the continue point. The live session is surfing south to the Viridian
Center, then to the grass.

Lane E's portraits, battle font, and Lance hallway walk are merged
from `cursor/lane-e-integration` at `40f6464d` (source `fc390b9f`).
Live rows keep `OPP_LORELEI`, `OPP_BRUNO`, `OPP_AGATHA`, `OPP_LANCE`,
`OPP_RIVAL3`, and `OPP_RIVAL2`. The battle intro stays on the GB font
through the last page. Lance's walk is in this branch already and is
still unused until after Agatha.

## Viridian nurse audio crash

The Center walk saved sequence 656 at Viridian Pokémon Center `(3, 7)`
facing up, sha256
`52695f845e2f528058c2a48ff83499b0b4efcb05a731c606a89dc5ba410b45d6`.
Sandshrew is still fainted. Talking to the nurse crashes three times
at `kantoAudio.lua:179`: `attempt to index a function value (field
'dialog')`. `EventState:dialog` is the method that opens the welcome
text. After A, that event is the top state for a frame before YES, and
`textAdvance` reads `top.dialog.isActive`. The party is not healed.
The handoff is `tools/notes/lane-e-nurse-audio.patch` with
`tools/tests/test_lane_e_nurse_audio.py`. It is not applied. Training
and the Elite Four stay stopped on this crash.

## HP bar and the command list

`20261119T212421Z-elite-lorelei.mp4` shows Aurora Beam's bar at 153/191
on the sixth drain frame and at 119/191 while "It's super effective!"
is still up. FIGHT is drawn after that line. `drawBattleField` still
paints the command list whenever the phase is already command.
`updateVitals` has already run on the resume that applies a neutral
hit and returns command, so that list can cover the pre-damage HP.
The handoff is `tools/notes/lane-e-hp-drain-menu.patch` with
`tools/tests/test_lane_e_hp_drain_menu.py`. It is not applied. The
nurse crash is still the stop.

## Viridian nurse healed

Lane E's guard is merged from `6b47f549` (`28c679c2`). Continue from
sequence 656 reached the nurse, chose YES, and saved sequence 657 at
Viridian City `(23, 26)` facing down, sha256
`e0c723649a1a22258508b14fe752a64a54e667241f0bc1e663784ac40f9921b5`.
The party is full: Venusaur L62 194/194, Bellsprout L24 58/58,
Pidgeotto L35 96/96, Drowzee L24 69/69, Sandshrew L14 41/41, Poliwag
L24 53/53. Money is still 298. Training walks Pidgeotto to Route 23
grass. The HP-drain patch stays unapplied for lane E.

## Pidgeot is level 36

Route 23 Ditto XP evolved Pidgeotto. It fainted afterward and the nurse
healed it again. Sequence 703 is Viridian City `(23, 26)` facing down,
sha256 `83af5269cb16e2253b809ec096767bb3c57ee9c17e1e3c4b445ed50cc13d84da`.
Pidgeot is L36 at 113/113 with 40513 XP. Venusaur is 194/194. Money is
still 298. The walk back to the Route 23 grass is underway. Two backups
are not yet level 40, and Lorelei has not been fought again.

## Victory Road toward L52

Continue is sequence 1885, Indigo Plateau lobby `(7, 7)`, sha256
`e9c812c1e507d4ef7f0c677eb546f7479106eec3cacfaf6be48c41b912536db1`.
Branch `1f0b2bee`. The party-import fix is local and uncommitted.
Main stays unmerged until that fix lands.

Pidgeot L47 147/147 XP 97261, Poliwhirl L47 119/119 XP 97209, Hypno
L47 152/152 XP 105729, Venusaur L72 223/223. Money is ¥3424. The bag
is the rods, the bicycle, HM01, HM03, HM04, HM05, the keys, one Full
Heal, and one Revive. No Nugget. Item storage holds one Potion
(sell ¥150), TM21 Mega Drain (sell ¥2500), a Moon Stone (sell ¥0),
the Dome Fossil, and the S.S. Ticket. Venusaur already has Solar Beam
and Razor Leaf, so TM21 is spare. Withdrawing it is a PC trip the
current walk is not taking. ¥3424 buys one Full Restore. Four Full
Restores and four Revives are ¥18000, and wild fights pay nothing, so
the door is L52.

The same run healed Poliwhirl, put Pidgeot in front, and is back in
the Victory Road grass. The 12:34 clip is
`20261127T123435Z-victory-road.mp4`.

## Main 6cc6dfea merged

Local edits to `partyState.lua` and `pauseState.lua` were dropped.
Merge `68ea804a` takes main `6cc6dfea` (party-import fix `371bf703`).
`git ls-remote` matches that SHA. Sequence 1886 reloaded on Victory
Road 3F `(25, 9)` with the same six Pokémon, the same HP and XP, the
same fourteen bag slots, and ¥3424. The party list opened during an
Onix fight and closed back to the battle. No import crash. Training
to L52 continues. No further merge until asked. The progress note
after that reload is `f6d154b2`.

Sequence 1888 is Victory Road 3F `(25, 11)`, sha256
`51678ce701f9a5137e5a41ae2ba84270a55ad2b0bad5a1292a8d01669c80ccbd`.
Pidgeot L47 XP 98807, Poliwhirl L47 74/119 XP 98859, Hypno L47 36/152
XP 106285, Venusaur L72. Money is still ¥3424. The same run is in
the grass.

Sequence 1937 is Victory Road 3F `(25, 9)`, sha256
`2a16e1c19d1e98a2c0a61cd583af49dbeabb06f9b52a916cb5fdb6525dd56f10`.
Pidgeot L49 92/153 XP 112102, Poliwhirl L49 45/124 XP 112150, Hypno
L49 128/158 XP 118423, Venusaur L72 55/223. Money is still ¥3424.
The 14:36 clip is `20261127T143616Z-victory-road.mp4`. Training continues.

## Clip review, 13:35 and 14:36

`20261127T133535Z-victory-road.mp4` at 0:05 is Forewarn, not a move.
The box holds two rows. Page one is "HYPNO's Forewarn / alerted it to".
Page two is "GEODUDE's SELF / DESTRUCT!". That is the rest of
"HYPNO's Forewarn alerted it to GEODUDE's SELF DESTRUCT!". The move
name is on the second page. The next frame is the command menu, then
"Got away safely!". Geodude is in the driver's run list, so Self-Destruct
was never selected. A host battle of a wild level-26 Geodude whose only
move is Self-Destruct faints Geodude on a hit and on an accuracy of 0,
and Hypno takes the damage. No lane E handoff.

`20261127T143616Z-victory-road.mp4` paces up and down beside the boulder
in the Victory Road grass. The boulder's screen position follows the
camera and returns with it. It does not change tiles, and there is no
map reload. That is the grass pace, not a boulder reset. No lane E
patch for either finding. The host repro was not kept; it is not a
failing test.

## Stopped at sequence 1941

The driver is stopped. Sequence 1941 is Victory Road 3F `(25, 11)`
facing down, sha256
`c1dcb228f7324232848b3bfb137ff6acf8af0024daacfbf791f9b447585ef0cf`.
The same file is in `/opt/cursor/artifacts/lane-b/` and
`/cursor/stores/self/saves/`. Hourly clips through
`20261127T143616Z-victory-road.mp4` are in both clip directories.

Pidgeot L49 153/153 XP 113532, Weepinbell L26 70/70, Poliwhirl L49
57/124 XP 114040, Hypno L49 130/158 XP 119583, Venusaur L72 223/223
XP 386535, Sandshrew L19 52/52. Money is ¥3424. The bag is the rods,
the bicycle, HM01, HM03, HM04, HM05, the keys, and one Revive. No
Full Restore and no Full Heal.

Still open: Pidgeot, Poliwhirl, and Hypno are short of L52. The Indigo
mart purchase, the Elite Four, the Champion, and the credits were not
reached. Main was not merged again.

## Dec 3 resume

Merged `origin/main` `fafc40fd` into `cursor/lane-b-south-loop` with a
normal merge. The run continues from sequence 1941, Victory Road 3F
`(25, 11)`, sha256
`c1dcb228f7324232848b3bfb137ff6acf8af0024daacfbf791f9b447585ef0cf`.

Venusaur L72 is the carry. The Indigo Plateau clerk stocks Full
Restore (¥3000), Max Potion (¥2500), Full Heal, and Revive (¥1500).
That list has no Hyper Potion. ¥3424 buys one Full Restore and leaves
¥424, so the bag stays at one Revive until a trainer prize. Wild
battles pay ¥0. Leaving the lobby after the Elite Four has started
clears the room wins, so the purchases happen before the door and
again only after a blackout.

Matchups: Venusaur for Lorelei and Bruno, including Onix. Hypno's
Psychic for Agatha. Venusaur for Lance's Gyarados and Aerodactyl,
Hypno when a Dragon resists Grass. Poliwhirl's Surf for the rival's
Charizard and for Rhydon.

## Dec 3 league loop stopped

The retry loop is stopped. Sequence 1985 is Bruno's room `(5, 2)`
facing right, sha256
`1b0a3edd3c9013b1477386f2440d094d20a34b1fd0ec41619e6adbfcd142db27`.
Lorelei and Bruno are beaten. Agatha is not. Money is ¥11578. The bag
has no Full Restore, no Max Potion, and no Revive. Venusaur is L77 at
142 HP. Poliwhirl is L53 and fainted. Hypno is L53 at 171 with
Psychic. Pidgeot is L52 at 60. Weepinbell is L34. Sandshrew is L19.

The three clips from this block are
`artifacts/lane-b/20261203T173355Z-elite-loreleis.mp4`,
`artifacts/lane-b/20261203T173748Z-elite-brunos.mp4`, and
`artifacts/lane-b/20261203T172637Z-elite-agathas.mp4`.

The south door of a beaten room stays shut, so the walk out is the
Indigo lobby only if the side warp at `(6, 11)` still opens. A blackout
is the other real exit. It heals, halves the money, and the lobby
clears the room wins. The next door waits until the stock and the
levels below are true. Wild fights still pay ¥0. Unbeaten Victory Road
trainers are the prize money: 2F objects 1, 2, 3, and 5, and 3F objects
1 through 4.

### Lorelei

Lead Poliwhirl. He may faint. Do not spend a Full Restore on him.
Venusaur finishes Slowbro and a weakened ice Pokémon. A Full Restore
is only for Venusaur if he is frozen. Hypno and Pidgeot do not enter.

### Bruno

Venusaur leads. Grass is 4x into Onix, and Fighting is resisted by
Poison. Pidgeot's Wing Attack finishes a Fighting type if Venusaur
drops under half. Hypno does not enter. A Revive is for Venusaur only.

### Agatha

Hypno leads and uses Psychic. Gengar and Haunter are Ghost/Poison, and
Psychic is super effective through Poison. Golbat and Arbok are Poison,
also super effective. Earthquake is not the substitute: this engine
gives Gengar Levitate, so Ground misses, and TM26 is still the Silph
Co. 10F pickup. Weepinbell's Acid is resisted by Poison. Revives bring
Hypno back. Venusaur does not stay in on Gengar.

### Lance

Pokered's party, WriteMonMoves at those levels, Barrier written into
Dragonite's third slot. The chart is Gen V.

Gyarados 58 knows Dragon Rage, Leer, Hydro Pump, and Hyper Beam. He is
Water/Flying. Intimidate drops Attack on the switch, so the hit is
Surf, which is special. Grass is neutral here, not 4x: Water and Flying
cancel. Hydro Pump into Poliwhirl is resisted.

Dragonair 56, twice, knows Agility, Slam, Dragon Rage, and Hyper Beam.
Dragon resists Water, and this party has no Ice move. Surf is still the
hit. Shed Skin can clear a status, so Hypnosis is not the plan.

Aerodactyl 60 knows Supersonic, Bite, Take Down, and Hyper Beam.
Poliwhirl leads with Surf. Water is 4x into Rock/Flying. Bite is Dark
on this chart, so it is super effective on Hypno. Rock Head does not
change Hyper Beam.

Dragonite 62 knows Agility, Slam, Barrier, and Hyper Beam. Barrier
raises Defense, and Surf is special, so it still lands. Inner Focus
stops a flinch. Water is resisted. Surf is the hit anyway.

Hypno stays out only while he is not paralyzed. A Full Restore cures
him when he is the one who should be in, which is Agatha, not Lance.
Under about half HP, with the foe still up, the bottle is a Max Potion,
then a Hyper Potion, then a Full Restore. A fainted Poliwhirl, Venusaur,
Hypno, or Pidgeot is revived before the next attack. The revive is not
cancelled because the Pokemon on the field has a higher score.

Hyper Beam is on all five. On the turn it is live and the lead is under
about half HP, switch to a healthier teammate. The recharge turn is the
turn to attack, and the driver stays in.

### Champion

The rival's team for this Bulbasaur file is Pidgeot 61, Alakazam 59,
Rhydon 61, Exeggutor 61, Gyarados 63, and Charizard 65. Poliwhirl's
Surf is 4x into Charizard. Venusaur or Poliwhirl is 4x into Rhydon and
Venusaur is 4x into Gyarados. Pidgeot's Wing Attack is 2x into
Exeggutor. Hypno does not fight Alakazam.

The door opens again only when Hypno, Poliwhirl, Pidgeot, Weepinbell,
and Sandshrew are all at least 55, and the bag holds at least one Full
Restore and three Revives. The Indigo clerk does not stock Hyper
Potion. The same shelf's Max Potion is the full heal, at ¥2500. Hyper
Potion is the Saffron and Cinnabar clerk. Buy Revives first, then a
Full Restore, then a Max Potion.

## Dec 3 Gengar picker

`20261203T181140Z-elite-agathas.mp4` is the stall. The cursor moved from
SOLAR BEAM to DOUBLE EDGE and confirmed it twice. Normal does not
affect a Ghost, so Gengar never took damage. That was the driver. The
scorer used `effectiveness or 1`, and a reported 0 became neutral, so
Double-Edge's 120 outranked Razor Leaf.

The picker now keeps a reported 0 and chooses the highest expected
damage. Normal and Fighting into a Ghost score 0. Levitate is ability
26, so damaging Ground scores 0 against Gastly, Haunter, Gengar,
Koffing, and Weezing even when the snapshot still reports Ground's
Poison multiplier. An Iron Ball is the engine's exception and stays a
hit. Hypno's Psychic is the choice for Gengar, Golbat, and Arbok.
Grass is the resisted fallback: it still hits a Ghost/Poison and is
scored at Poison's 0.5, behind Psychic and ahead of Solar Beam's
charge penalty. A host dry run selects Razor Leaf over Earthquake and
Double-Edge for that fallback, and selects Psychic for all three of
those foes. Against Golbat, Double-Edge is still the right Venusaur
move, because Grass is quartered by Poison/Flying.

The fidelity ledger row "Abilities, held items, natures" is the
approval: Gen V abilities for the original 151, chosen on 2026-10-20.
No lane E patch. The Agatha plan stays Psychic.

The blackout is sequence 1994, Indigo Plateau lobby `(7, 7)` facing
up, sha256
`274f3a96bd89772a0f4194f4b51e5eaf1ed21b9f9f672379b293bc2e54231e39`.
Money is ¥1289. The bag has three Revives. The party is healed:
Venusaur L77, Poliwhirl L54, Hypno L53, Pidgeot L52, Weepinbell L34,
Sandshrew L20. Every Elite Four flag is clear. Two Victory Road wins
that were still unsaved when the old process was stuck on the 3F warp
are not in this file, so those trainers are fought again. The door
stays shut until the level and stock line above is true.

## Dec 3 Victory Road prizes

Sequence 2003 is Victory Road 3F `(9, 12)` facing left, sha256
`13fb7ef302406e1df4d1b68aa3261fdf78e4890da537763884050a3d7dff2268`.
Money is ¥8749. The bag has four Revives. Venusaur is L78 and fainted,
and Weepinbell and Poliwhirl are fainted with him. Hypno is L53 and
Pidgeot is L52, both healthy. Sandshrew is L20 at 10 HP.

Every Victory Road 2F trainer is beaten. On 3F, objects 1 and 2 are
beaten. Objects 3 and 4 are still unpaid. The walk back is
`artifacts/lane-b/20261203T194446Z-train-victory-road.mp4`, the game
screen only. The lobby is next: heal, then Full Restores at ¥3000.
Two fit in this purse. The bench is still short of 55, so the door
stays shut.

Sequence 2004 is the Indigo lobby `(7, 7)` facing up, sha256
`d52e46ba574bec500710c0625c44bd9df14542c615b62a8ef9b2200d977754f4`.
The clerk sold two Full Restores and one Max Potion. Money left is
¥249. Revives are still four. The party is healed: Venusaur L78 at
241, Weepinbell L34, Poliwhirl L54, Hypno L53, Pidgeot L52, Sandshrew
L20. 3F objects 3 and 4 are the remaining prizes, then the bench.

Sequence 2008 is Victory Road 3F `(25, 12)` facing down, sha256
`eac24b595cd4ae6e18f2da793060a98c1e298fbb8e2c4db863465bb797368e38`.
Objects 3 and 4 paid ¥1505 each. A second Max Potion came out of that,
so the bag is two Full Restores, two Max Potions, and four Revives.
Money left is ¥759. The party is healed at the same levels. The grass
step is `artifacts/lane-b/20261203T200356Z-train-victory-road.mp4`.
Sandshrew takes a wild near his own level. Venusaur only chips an
Onix or Graveler, and Sandslash counts as the same bench slot after
the level-22 evolution. The door stays shut until the bench is 55.

Sequence 2015 is Victory Road 3F `(25, 11)` facing down, sha256
`91ec8d5e5c5d6c250219b08b82e5af646afadf581d947e265d3798a6314b9770`.
Sandshrew is L21. Venusaur is L78. The bag is still two Full Restores,
two Max Potions, and four Revives, and money is ¥759. The grass clip
is `artifacts/lane-b/20261203T203851Z-train-victory-road.mp4`. A
Geodude stays with Venusaur, because Sandshrew's moves do not hurt it.
Machop and Zubat are Sandshrew's fights. Full Restores are not spent
on the bench.

Sequence 2021 is the Indigo lobby `(7, 7)` facing up, sha256
`b124efff437f2bc4012241f7f0b5ad741f14904f8d6c31c360206fa60371edd3`.
The party is healed. Sandshrew is still L21, with 10168 experience.
Venusaur weakens the wild Pokémon and Sandshrew takes the last hit.
The walk back is `artifacts/lane-b/20261203T211000Z-train-victory-road.mp4`.

Sequence 2042 is Victory Road 3F `(25, 10)` facing up, sha256
`51e3d8a4e616b32b36bec2802ba9ea061585e717172d68fff19571799911540b`.
Sandshrew evolved. Sandslash is L24 at full HP. Venusaur is L79.
The bag is unchanged: two Full Restores, two Max Potions, four
Revives, ¥759. Venusaur weakens the wild Pokémon and Sandslash takes
the knockout. The hour clip is
`artifacts/lane-b/20261203T220830Z-hour-2208.mp4`.

Main `7644f3b2` is merged as `a390e722` on the lobby save. Sequence
2052 is Indigo Plateau lobby `(7, 7)` facing up, sha256
`f78a3ebebdac12173b4820ef07fc7ac8634cd0b35d290294ac14a16e757415ae`.
The party was healed there: Venusaur L79, Sandslash L26, Weepinbell
L35, Poliwhirl L54, Hypno L53, Pidgeot L52. After the merged build
booted, the moves were the same. Venusaur still has Solar Beam, Take
Down, Razor Leaf, and Double-Edge. He is past level 43, so Growth
forgetting Petal Dance does not rewrite this set. Hypno still has
Psychic. Sandslash still has Strength, Slash, Swift, and Fury Cutter.
The picker is unchanged: Psychic first against Gengar, and Normal and
Ground stay immune. The grass step after the merge is
`artifacts/lane-b/20261203T223945Z-train-victory-road.mp4`.

Main `ab90089d` merged clean as `59a7f22b` from the Indigo lobby.
Sequence 2066 was that lobby, healed, with two Full Restores, two Max
Potions, four Revives, and ¥759. Sandslash is L27 and replaced Fury
Cutter with Poison Sting. Hypno still has Psychic. The restock was
already finished, so the north door opened. Cut is a Normal move on
this build. Weepinbell still knows it, and the picker already refuses
Normal into a Ghost.

Sequence 2068 is Lorelei's room `(5, 2)` facing right, sha256
`098941cb43f1c71bea10c34ebad28dfe7c38224514cb8368396177860a0b0dc9`.
Lorelei is beaten. Money is ¥6303. Poliwhirl is fainted. Venusaur is
L80 at 155 HP. The save still holds one Full Restore, two Max Potions,
and four Revives. The fight is
`artifacts/lane-b/20261203T232148Z-elite-loreleis.mp4`. Bruno is the
next door, and that opening is
`artifacts/lane-b/20261203T232644Z-elite-brunos.mp4`. Agatha stays
Psychic first. Levitate still counts as a Ground miss.

Sequence 2069 is Bruno's room `(5, 2)` facing right, sha256
`d4486ec966fcdc8306f7cedb50e1aef6eef33b339af8ef24f69ca934f80e7581`.
Bruno is beaten. Money is ¥12045. Poliwhirl and Pidgeot are fainted.
Venusaur is L80 at 178. Hypno is L53 and full. The bag is two Max
Potions and four Revives. Both Full Restores were spent in the rooms.

The first Agatha fight stalled in the bag. The cursor confirmed a Max
Potion on full-HP Venusaur, the game answered "It won't have any
effect.", and the bag opened again. That was the driver. Confirming
the item cleared its id, and the party chooser then substituted the
healthy lead. The reload from 2069 put Hypno in front and the potion
landed on him. He used Psychic.

Sequence 2071 is Agatha's room `(5, 2)` facing right, sha256
`27ab1b0dc0700bac218b7a98e82bfc634c9beeaf9cdbdbea6b931df238a6f60f`.
Agatha is beaten. Money is ¥17985. Hypno is L55, paralyzed, at 102.
Venusaur is L80 at 178. Weepinbell is at 77. Sandslash is full.
Poliwhirl and Pidgeot are fainted. Revives are still four, and both
medicine bottles are empty. The fight is
`artifacts/lane-b/20261203T233741Z-elite-agathas.mp4`.

Lance blacked the party out on Aerodactyl. Hyper Beam fainted
Venusaur, Hypno was still paralyzed, and the Revives were not used
before the last Pokémon fell. The blackout healed the party, halved
the purse, and cleared every Elite Four flag. Sequence 2072 is the
Indigo lobby `(0, 7)` facing up, sha256
`0d8ab3322feb8ffcfbc55ec2877b4cd3055c83a8b03988303b0f10011bdccf4c`.
Money is ¥492. The clerk sold two Full Restores and one Max Potion.
Revives are four. The party is healed: Hypno L55, Venusaur L80,
Poliwhirl L54, Pidgeot L53, Weepinbell L35, Sandslash L27. The loss is
`artifacts/lane-b/20261203T234103Z-elite-lances.mp4`. The walk back
into Bruno before that Agatha fight is
`artifacts/lane-b/20261203T233634Z-elite-brunos.mp4`. The attempt
stops here. Another door would start Lorelei over.

The Revive stayed in the bag because a fainted key Pokemon lost a
score check against whoever was still standing. The battle choice now
revives Poliwhirl, Venusaur, Hypno, or Pidgeot while the foe is still
up, spends a Full Restore on Hypno's paralysis when he should be in,
and uses a Max Potion or a Hyper Potion under about half HP. A live
Hyper Beam switches to a healthier teammate. The recharge turn stays
in and attacks. The cases are in `tools/tests/test_lane_b_harness.py`.

Every Victory Road trainer is already paid, and Route 23 has no
battles. Wild fights pay ¥0. ¥492 cannot buy a Revive at ¥1500, and
the Indigo clerk does not stock Hyper Potion. The Max Revive at Victory Road 3F `(26, 5)` is in the bag. Sequence
2074 is the Indigo lobby `(7, 7)` facing up, after the nurse, with that
Max Revive, four Revives, two Full Restores, and one Max Potion. Money
is still ¥492. No Victory Road trainer and no Route 23 trainer had a
prize left, and the Indigo clerk does not stock Hyper Potion.

A full teammate earlier in the key list was hiding the Pokémon who was
actually out. The potion now goes to him, and a Max Revive is used once
the Revives are gone.

Sequence 2076 is Lorelei's room `(5, 2)` facing right. Lorelei is
beaten. Money is ¥6036. The fight is
`artifacts/lane-b/20261204T000446Z-elite-loreleis.mp4`. Sequence 2077
is Bruno's room `(5, 2)` facing right. Bruno is beaten. Money is
¥11778. The fight is
`artifacts/lane-b/20261204T001353Z-elite-brunos.mp4`. The bottles were
gone before Agatha. Haunter put the party to sleep, Hypno and Venusaur
fainted, and Sandslash could not hurt a Ghost. The blackout healed the
party, halved the purse, and cleared every Elite Four flag. Sequence
2078 is the Indigo lobby `(0, 7)` facing up, sha256
`d098b6f95429749b669e042a7df3c9dd6bd9dd31e8edf0fe3ebb44e4271ae9ee`.
Money is ¥1389. The clerk sold three Revives. Venusaur is L81. The
loss is `artifacts/lane-b/20261204T001706Z-elite-agathas.mp4`. The
attempt stops here.

Main `652f49f8` is merged. `Source/data/endgame/story.json`,
`Source/dev/caveEncounterContracts.lua`, and
`Source/game/ceruleanRoutes.lua` are back to main's bytes. The Route 22
second-rival change remains in `tools/notes/lane-d-route22-second-rival.patch`.
The trainer names were the same glyphs either way, and the indoor
encounter contract is not a runtime fix.

The next parties are pokered `data/trainers/parties.asm`. The Bulbasaur
line is the third `Rival3Data` row. The chart is Gen V.

Lorelei: Dewgong 54, Cloyster 53, Slowbro 54, Jynx 56, Lapras 56.
Poliwhirl leads. Water resists Water and Ice, and Surf is special.
Venusaur comes in for Slowbro once the ice move is spent. A fresh
Blizzard is not his fight.

Bruno: Onix 53, Hitmonchan 55, Hitmonlee 55, Onix 56, Machamp 58.
Venusaur leads. Grass is 4x on Onix and Fighting is resisted by Poison.
Poliwhirl's Surf is the other Onix hit. Pidgeot's Wing Attack and
Hypno's Psychic take the fighting trio.

Agatha: Gengar 56, Golbat 56, Haunter 55, Arbok 58, Gengar 60. Ghost
and Poison. Normal does not hit the ghosts, and Ground misses Levitate.
Hypno leads with Psychic. Venomoth's Psybeam is the second Psychic hit.
Golbat's Flying moves are neutral on a Ghost, which is a hit Sandslash
does not have. No Normal attacker stays in this room. Sleep is a Full
Heal. Awakening is ¥200, and the Indigo clerk does not stock it.

Lance: Gyarados 58, Dragonair 56, Dragonair 56, Aerodactyl 60,
Dragonite 62. Poliwhirl's Surf leads Aerodactyl, where Water is 4x,
and it is the Water hit on the dragons. This party has no Ice move.
Hypno stays out only while he is not paralyzed. A live Hyper Beam
switches to a healthier teammate. The recharge turn stays in.

Champion, Bulbasaur starter: Pidgeot 61, Alakazam 59, Rhydon 61,
Exeggutor 61, Gyarados 63, Charizard 65. Venomoth's Signal Beam is 2x
on Alakazam and 4x on Exeggutor. Poliwhirl's Surf is 4x on Rhydon and
2x on Charizard. Venusaur's Grass is 4x on Rhydon and neutral on
Gyarados. Hypno does not stay in on Alakazam.

The bag is rationed across all five fights. One Revive for the answer
who is down, not for the whole bench. Sleep spends an Awakening, then
a Full Heal, then a Full Restore. The last Full Restore is not a
potion. Every trainer except the Elite Four is already paid, and wild
fights pay ¥0. TM21 is in the PC and sells for ¥2500. With ¥1389 that
buys four Great Balls and two Full Heals, and the three Revives stay.
Sandslash and Weepinbell leave for the PC. Venomoth and Golbat are the
Victory Road catches. Hypno, Poliwhirl, and Pidgeot take a short set of
wild fights, and then the door opens.

Victory Road 3F produced the two catches. Golbat is L41 with Bite,
Supersonic, Confuse Ray, and Wing Attack. Venomoth is L40 with Poison
Powder, Leech Life, Stun Spore, and Psybeam. Those are the moves the
wild battle gave them. Psybeam is the Ghost hit. Signal Beam is not
on this Venomoth. The short set moved Pidgeot from L53 to L54. The
clip is `artifacts/lane-b/20261204T020258Z-train-victory-road.mp4`.
¥289 still could not buy a Full Restore, a Max Potion, or another
Revive, so the door opened on three Revives, two Full Heals, and one
Potion.

Sequence 2099 is Lorelei's room `(5, 2)` facing right. Lorelei is
beaten. Money is ¥5833. Poliwhirl is fainted and the Revives are gone.
The fight is `artifacts/lane-b/20261204T021709Z-elite-loreleis.mp4`.
Sequence 2100 is Bruno's room `(5, 2)` facing right. Bruno is beaten.
Money is ¥11575. Venusaur is L82 at 34 HP, Pidgeot and Poliwhirl are
fainted, and one Full Heal is left. The fight is
`artifacts/lane-b/20261204T022959Z-elite-brunos.mp4`.

Agatha sent Gengar while Hypno was already down. The blackout healed
the party at Indigo Plateau `(9, 6)`, halved the purse to ¥5787, and
cleared every Elite Four flag. The loss is
`artifacts/lane-b/20261204T023205Z-elite-agathas.mp4`. The clerk then
sold three Revives. Sequence 2101 is the Indigo lobby `(0, 7)` facing
up, sha256
`fdd1326d7e07334c70083cb92f78fc871597ed3c0fbead9f85ec0bb2698104b9`.
Money is ¥1287. The party is Poliwhirl L55, Hypno L56, Venusaur L82,
Pidgeot L54, Golbat L41, and Venomoth L40, with three Revives and one
Potion. The attempt stops here. Branch `9a0723bc`.

Item budget before the door

The door stays shut until every party member is at least L58, Hypno and
Poliwhirl are at least L62, and the bag holds at least four Full
Restores, four Revives, and four Full Heals. Venusaur is already L82.
Hypno's Psychic leads Agatha, and Venomoth's Psybeam is the second
Ghost hit. Poliwhirl's Surf leads Lance, where Water is 4x on
Aerodactyl. Golbat stays a Golbat. The PC holds Spearow 17, Meowth 10,
Rattata 15, Metapod 12, Sandslash 27, and Weepinbell 35. None of them
takes a league place.

Indigo stocks Full Restore at ¥3000, Revive at ¥1500, and Full Heal at
¥600. It does not stock Hyper Potion or Awakening. Still on the ground:
TM43 (sell ¥2500), a Rare Candy (¥2400), TM17 (¥1500), TM05 (¥1500),
TM47 (¥1500), a Guard Spec (¥350), a Full Heal, a hidden Full Restore
on Victory Road 2F, a hidden Ultra Ball (¥600), and a hidden Full
Restore on Route 23. The Full Heals and Full Restores stay. The spare
TMs, the candy, the Guard Spec, the Ultra Ball, and the Potion are the
sale. With ¥1287 that purse buys two more Revives, four Full Heals, and
the Full Restores it still covers.

One Revive and one Full Heal per room, and one Full Restore, except
Agatha, who may spend two Full Restores and two Full Heals. A room does
not borrow the next room's bottle.

Lorelei: Poliwhirl leads. Venusaur comes in for Slowbro once the ice
move is spent. Bruno: Venusaur leads. Grass is 4x on Onix. Poliwhirl's
Surf is the other Onix hit. Pidgeot's Wing Attack and Hypno's Psychic
take the fighting trio. Agatha: Hypno leads with Psychic. Venomoth's
Psybeam is next. No Normal or Fighting move into a Ghost, and Ground
misses Levitate. Lance: Poliwhirl leads Aerodactyl. Surf is the Water
hit on the dragons. This party has no Ice move. Champion: Venomoth
leads Alakazam and Exeggutor, Poliwhirl leads Rhydon and Charizard, and
Venusaur leads Rhydon when the Water answer is down.

## The shift prompt was the driver pressing NO

The cursor sits on YES because that is the default. The harness request
that answered it was `wait 14`, `press down`, `press a`. Down moves to
NO and A confirms it. The party never opened, and the next line is the
foe sending out its Pokémon. A was not pressed on YES. The same YES
press does open the party: session `3fe0bdef01af` snapshot 01958 is
`root=party` after `wait 14`, `press a` on Hitmonlee's prompt.

- `20261204T001353Z-elite-brunos.mp4` at about 0:42. Session
  `3fe0bdef01af`, snapshot 01821, Onix fainted, prompt up. Request
  01822 is `press down` then `press a`. The next snapshot is Hitmonchan
  sent, with Venusaur still out.
- `20261204T022959Z-elite-brunos.mp4` at about 0:37. Session
  `674b1d762d88`, snapshot 01193, same prompt. Request 01194 is the
  same NO. Hitmonchan is sent with Venusaur out.
- `20261204T023205Z-elite-agathas.mp4` at about 0:50. Same session,
  snapshot 01555, Gengar fainted. Request 01556 is the same NO. Golbat
  is sent with Hypno still out.

The driver scored the fainted Pokémon still in the snapshot. Venusaur
is first for every Bruno species, so Onix's answer was the Venusaur
already out, and the prompt became NO as Hitmonchan was coming. Both
Bruno clips then opened the party from the fight menu and switched,
and Hitmonchan got that free hit. Golbat's answer was already Hypno,
so that NO was the stay, reached by scoring the fainted Gengar.

The prompt now remembers `about to use HITMONCHAN`. YES is A, and the
party menu selects the planned switch before the foe is sent. Down
then A stays only when that Pokémon is already out. Hitmonchan,
Hitmonlee, and Machamp plan Hypno, then Pidgeot. Onix still plans
Venusaur. Golbat still plans Hypno.

