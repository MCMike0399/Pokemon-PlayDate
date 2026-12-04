# Lane H postgame

Branch `cursor/lane-h-postgame`. The walk below ran on `e7ba20a7` (main `78fc7079` already merged). At this stop, `origin/main` `ed5540560514aed7256ed3c31cae243191e9bb34` was merged with a normal merge (`d4af3579`). `git ls-remote origin refs/heads/main` returned that SHA. `MallocPoolSize` is still `16645684` in `tools/harness/run.py`. No Source edit in the clip commit. No force-push.

## Position

On `e7ba20a7`, CONTINUE from the Hall fixture placed the lead at Pallet Town (5, 6). The north edge entered Route 1. One wild battle started with Blastoise level 65, 177 HP, Surf 15, Hydro Pump 5, Skull Bash 15, Rain Dance 5. The walk entered Viridian Pokemon Center, the nurse ran, and HP was still 177. From 18:08 UTC the lead stepped between the south mats, `ViridianPokecenter` (3, 7) and (4, 7). Overworld, not a battle, no save. That session was stopped there.

After the merge, the same Continue on `ed554056` left the title in `HallOfFame` (7, 2). The harness import registers `PostgameStaticContracts` and does not call `PostgameStory.boot()`, so `installContinue` never wraps the title and the Pallet fly warp does not run. The Hall door goes back to the Champion's room. `tools/notes/lane-e-hall-continue-boot.patch` calls `boot()` on that harness branch. `test_lane_e_hall_continue_boot` fails before the note and passes after it. Source is not patched in git.

The walk was started again with that note applied only while the private bundle was staged, then `git apply -R` restored the repo before the simulator launched. CONTINUE then reached Pallet (5, 6). A Route 1 wild fled with Surf still 15. The Viridian Center exit pressed down off the mat at (3, 7) and landed Viridian (23, 26). Route 2 and Viridian Forest followed. A forest battle spent Hydro Pump from 5 to 3. Surf stayed 15, Skull Bash stayed 15. At 18:43 UTC the lead entered Pewter from the south at (18, 35).

Fly is not available. The post-HoF party is Blastoise level 65 with Surf, Hydro Pump, Skull Bash, and Rain Dance. Blastoise's machine list has HM03 and HM04, not HM02. The bag is 20 Poké Balls and ¥3000, with no HM02. The walk stays on foot.

A real save at Pallet (5, 6) is sequence 2, Surf 15. `origin/main` `352473af` was merged after that save. The resume walked Route 1 through Mt. Moon. The B1F hole at (5, 5) dropped to B1F, and the east stairs reached Cerulean. Nugget Bridge was fought with Surf left at 15. The party menu Surf on Route 24 entered Cerulean Cave 1F.

The Mew gift was tried at Cerulean Cave 1F (24, 16) facing left, the tile in front of the scientist at (23, 16). Four A presses left the root on overworld. No dialog opened. The party was still only Blastoise. The cave then had 242 encounter cells. The walk reached Cerulean Cave B1F (28, 1), 26 steps from Mewtwo, at 48 HP. A wild battle opened the move list, the lead blacked out to Cerulean, and the resume is walking back into the cave. Blastoise is level 66, 181 HP, Surf 15, Hydro Pump 5, Skull Bash 15, Rain Dance 5.

The pre-Mewtwo save is sequence 5 at Cerulean Cave B1F (26, 13) facing right. A later resume healed at the Cerulean Center, walked back, and saved again beside Mewtwo. The battle started: MEWTWO Lv70. Blastoise was at 40 HP. Four Poké Balls missed and the lead blacked out to Cerulean with full HP. Mewtwo is not in the party. A full-HP Poké Ball against catch rate 3 is about 0.39% (four shakes of `(1/255)^(1/4)`). `origin/main` `eacd2399` is merged.

The scientist menu then offered MEW and LINK CABLE. MEW level 5 joined the party. That party was only in the running session.

Cerulean thief softlock, for lane K. Continue save: `artifacts/lane-h/cerulean-thief-seq5.json`, sequence 5, checksum `9ad49dae`. The file's location is Cerulean Cave B1F (26, 13) facing right. Party is Blastoise level 66 at 20 HP. Money is ¥226. Bag is Poké Ball x20, Antidote x1, Nugget x1. `questFlags` has `TOGGLE_CERULEAN_ROCKET` true, `TOGGLE_CERULEAN_CAVE_GUY` true, `EVENT_BEAT_CERULEAN_RIVAL` true, and `EVENT_BEAT_ROUTE24_ROCKET` true. `trainerFlags` has no `pokered:CERULEAN_CITY:objects:2`. The same session later wrote sequence 6 at B1F (26, 13) facing up, HP 40, ¥113, with those same flags. Neither slot stores the lock.

The lead left Cerulean Trashed House and landed on Cerulean City (27, 9) at 20:15:19. The next inputs were three steps right. At 20:15:27 the root was `event` on Cerulean City (30, 9) facing right. The other trigger tile is (30, 7). The rocket object is (30, 8) and was not on screen. The box read "The event could not complete. A / B: Back". After that, the only button sent was A (`press a`, then `wait 16`, up to eight times, then the same loop). A returns to the overworld for one frame and the next explore frame dispatches the thief again. B was not pressed. Clip: `artifacts/lane-h/20261203T202100Z-cerulean-thief.mp4`.

The walk after this note does not step on (30, 7) or (30, 9). From the trashed-house landing at (27, 9) the route to Celadon Mart 4F still exists by ordinary steps around those two tiles, then Route 5. No zone warp and no Source change.

The resume from sequence 5 blacked out at 20 HP, woke at the Cerulean checkpoint, and healed to 181. Cave wilds brought Blastoise to 40 HP before the save. Sequence 6 is Cerulean Cave B1F (26, 13), facing up, Blastoise at 40 HP. The battle identified MEWTWO. Four Poké Balls missed. Blastoise fainted and woke at Cerulean (19, 18) with 181 HP. Mewtwo is not in the party. The path did not step on Cerulean (30, 7) or (30, 9).

The scientist menu gave MEW level 5 again. That join is in the running session, not in sequence 6.

`origin/main` `34d97127` is merged. That history contains `f8ff2089`. The merge brings the Cerulean thief-trigger fix. The running bundle was built before the merge, so this walk still steps around (30, 7) and (30, 9). `MallocPoolSize` is still `16645684`.

The Route 5 Saffron gate stops the Celadon trip. After the second Mew gift the lead entered Route5Gate and stood on (6, 3) facing left. The guard said "Oh wait there, the road's closed." Both walkable tiles of that row, runtime (5, 3) and (6, 3), are the guard triggers. The plan pushes the player up and the walk was stepping back onto the trigger. The bag has no Fresh Water, Soda Pop, or Lemonade, and `pokered:wStatusFlags1:BIT_GAVE_SAFFRON_GUARDS_DRINK` is not set. Those drinks are sold by the Celadon Mart roof machine. Every path from Cerulean to Celadon goes through a Saffron gate. The underground path reaches Vermilion and does not reach Celadon. The champion fixture lists badges and the parcel, and it does not set the drink flag. The guard script is the Blue text. Clip: `artifacts/lane-h/20261203T204500Z-saffron-gate.mp4`. The in-memory Mew was not saved. The resume continues from sequence 6, still avoiding Cerulean (30, 7) and (30, 9), and it does not enter the four Saffron gates.

The resume from sequence 6 healed at Cerulean, sold the Nugget at the Vermilion counter, and bought three Super Potions. The clerk stands at runtime (2, 5). The tile in front of the counter is (4, 5), facing left. The walk did not step on Cerulean (30, 7) or (30, 9), and it did not enter a Saffron gate.

Mewtwo attempt 1 started at 100 HP. Two Poké Balls missed and Blastoise blacked out. Attempt 2 started at 93 HP. Super Potions brought him from 40 to 140, and five Poké Balls missed. The recorded window still shows MEWTWO Lv70 with a full bar and RED throwing a POKE BALL. The battle then ended with `EVENT_BEAT_MEWTWO` set. Blastoise is level 67 and Mewtwo is not in the party. The clip window closed before that last moment.

The scientist gave MEW level 5. `EVENT_GOT_MEW` is set. Sequence 10 is Cerulean Cave 1F (24, 16) facing left. Party is Blastoise level 67 at 184 HP and MEW level 5 at 25 HP. Money is ¥474. Bag is Poké Ball x15, Antidote x1, Super Potion x1. A new process continued that file and returned to Cerulean Cave 1F (24, 16), not the Hall. Species, levels, and money matched.

The LINK CABLE was not bought. The Route 5 guard still requires a drink, and the only machine that sells one is on the Celadon roof. No trade-evolution species was caught.

`origin/main` `baeb2cf7` is merged. That history contains `f8ff2089`. `MallocPoolSize` is still `16645684`.

The second Mewtwo battle was a KO. Result 02381 is still `battle` on Cerulean Cave B1F (26, 13): Blastoise level 66, 93 HP, 298252 XP, Surf 15. Result 02476 is still `battle` on that tile: level 67, 23 HP, 302836 XP, Surf 7. Hydro Pump stayed 4. The 4584 XP is `Growth.battleAward(306, 70, 66, false, 1)`, a wild level 70 Mewtwo against level 66 with one conscious participant. XP is awarded only after the foe faints. Result 02485 is `overworld` on the same tile, same XP and HP. The commands after 02476 are `press a`. The clip window ends on the command menu and "RED threw a POKE BALL!", before this. The first fight left at result 01074 on Cerulean City (19, 18), and the second fight started, so that blackout did not set the flag.

pokered `af519899` `scripts/CeruleanCaveB1F.asm` points script 2 at `EndTrainerBattle`. The header is `trainer EVENT_BEAT_MEWTWO`. `home/trainers.asm` `EndTrainerBattle` sets the flag and hides the object unless `wIsInBattle` is `LOST_BATTLE`. `home/overworld.asm` writes `LOST_BATTLE` only when the party has fainted, then runs the map script and `HandleBlackOut`. A win, a catch, and a flee set the flag. A blackout does not. This fight followed the win path. The port's legendary outcomes do the same: victory, caught, and run set the flag, and defeat sets nothing. No `lane-e-mewtwo-beat-flag.patch`. Mewtwo stays gone on sequence 10 because the flag is set.

The Route 8 underground does come out on Route 7, and Celadon is the west connection. This continue cannot reach Lavender to take it. The west entrance of Route 9 is one cut tree at (5, 8). The lead stood on (4, 8) facing right and stepped right twice. Both steps stayed on (4, 8). Surf cannot go around that tile. Clip: `artifacts/lane-h/20261203T220858Z-route9-tree.mp4`. HM01 is the S.S. Anne captain's reward. The dock warps are Vermilion (18, 31) and (19, 31). The only walkable approach is down from row 30. (18, 30) facing down is the sailor gate, and (19, 30) is the sailor. Sequence 10 has `EVENT_GOT_SS_TICKET` true. The bag is Poké Ball x15, Antidote x1, Super Potion x1, and the PC has a Potion. There is no `ssTicket`. The sailor said "You need a ticket to get aboard." Clip: `artifacts/lane-h/20261203T220459Z-vermilion-sailor.mp4`. The Hall fixture used to set that flag and leave the ticket out of the bag. `tools/generate_hall_continue_fixture.py` now keeps `ssTicket`, the Town Map, the Dome Fossil, HM01, and HM03 with those flags. HM01 is Cut. Blastoise cannot learn it, and the battle table has no `cut` move for the codec to store, so the move is not written onto him. The sailor checks the item. The published trade list has no Machoke, Kadabra, Graveler, or Haunter. The Route 5 underground trade is Nidoran♂ for Nidoran♀. Money is ¥474. The cable was not bought, and no trade evolution was tested.

`origin/main` `e8a84a2b` is merged (`0c415f92`). That history contains `e6c2e11c`. The walk ran on the previous merge `8764c67d` of `8ea9709a`, which already contained `e6c2e11c`. `MallocPoolSize` is still `16645684`.

Mewtwo cannot be retried on sequence 10. That continue still has no ticket and no HM01. The Hall fixture now has both. Cut the move is not on Blastoise. The cable check waits for lane J's credits save.

## Blockers

The center exit is an edge door on the bottom row. The walk takes one step. From (4, 7) that step goes left onto the other mat (3, 7), and the next step goes right back. Neither press is down into the edge, so the door never starts. The one-step hold is what lets a cave hole see `stepJustFinished`. A four-step hold walks across the Mt. Moon 1F hole at (5, 5) before that check. An earlier session on this branch reached that hole and stayed on 1F. That log was replaced when this session started.

`test_lane_e_mew_link_cable_gift` is green on this tree. Main `ebf208b4` registered `PostgameStaticContracts` for `pokered:CERULEAN_CAVE_B1F:objects:1`. `link_cable.evolves` lists Kadabra, Machoke, Graveler, and Haunter. The old `tools/notes/lane-e-mew-link-cable-gift.patch` does not apply and is removed. `test_lane_e_link_cable_evolves` and `test_lane_e_postgame_statics_harness` also pass. `test_lane_e_hall_continue_boot` is red until `tools/notes/lane-e-hall-continue-boot.patch` is applied.

The harness import calls `PostgameStory.boot()` before `HideoutTowerController` exists. `installScene` returns without wrapping `advance`, and a title Continue never reaches the Hall ceremony. The Mew gift and the Mewtwo plan are empty steps, so A pushes an event and pops it without a menu or a battle. `tools/notes/lane-e-postgame-scene-retry.patch` calls `PostgameStory.ensureRuntime()` at the end of `hideoutTowerController.lua`. `test_lane_e_postgame_scene_retry` fails before the note and passes after it. Source is not patched in git.

## Clips

Framebuffer grabs from the harness recent-frame ring (`frame-*-display.png`), encoded with `libx264rgb` and `gbrp`. Decoded luma is only 0 and 255.

| Clip | Duration | sha256 | What it shows |
| --- | --- | --- | --- |
| `artifacts/lane-h/20261203T182910Z-viridian-center.mp4` | 6.97s | `acdad5384f4984c5f0a637804117d29a9fdcfc3111b02975e69608aae78d97a9` | Viridian Pokemon Center, south exit mats. Red steps between the two door tiles and does not leave. 400x240, 209 frames, gbrp. |
| `artifacts/lane-h/20261203T184300Z-route2-pewter.mp4` | 4.90s | `d6b032bde72a9e8eb43209728e79f5f85e20223a869d7013ede2decd9c22556b` | Route 2 north of the forest, walking up toward Pewter. 400x240, 147 frames, gbrp, decoded luma 0 and 255. |
| `artifacts/lane-h/20261203T192200Z-cerulean-cave-surf.mp4` | 3.47s | `bf6a3d0c7799240671f683ce3493248be1f6e3c31b9c5d8ded37950bbfde19ff` | Party-menu Surf. The message is BLASTOISE used SURF, then the lead is inside Cerulean Cave 1F. 400x240, 104 frames, gbrp, decoded luma 0 and 255. |
| `artifacts/lane-h/20261203T192140Z-mew-gift.mp4` | 2.03s | `a0d7961202e73918af02ef34e41dbc935687c1122f90b14a01d27496269b5dee` | Cerulean Cave 1F beside the scientist. Red faces left. No dialog box appears across the four A presses. 400x240, 61 frames, gbrp. |
| `artifacts/lane-h/20261203T200439Z-mewtwo.mp4` | 17.90s | `87b7e3daae900e29a41111356ca256ce5c3b670668a4779673cfdd9b03719a8e` | MEWTWO Lv70, full HP bar, "Go! BLASTOISE!". Four Poké Balls, no capture. 400x240, 537 frames, gbrp, luma 0 and 255. |
| `artifacts/lane-h/20261203T200627Z-mew-gift.mp4` | 2.40s | `9d45cd60e63347fce9e3a3321068b5d6c9ef360cf8a241951b184294013cca35` | Scientist menu, cursor on MEW, LINK CABLE below. MEW level 5 then joined. 400x240, 72 frames, gbrp, luma 0 and 255. |
| `artifacts/lane-h/20261203T202100Z-cerulean-thief.mp4` | 0.53s | `3cafa8d3856e6de2236d2778438ae9373e6324c6294258b02723c95fd56b118a` | Cerulean (30, 9). "The event could not complete. A / B: Back". The rocket is not on screen. 400x240, 16 frames, gbrp, luma 0 and 255. |
| `artifacts/lane-h/20261203T203842Z-mewtwo.mp4` | 18.70s | `7cbcf24abd298a28f082dee99f2b0e968909b4744246db7256ed0c2959acdee9` | MEWTWO Lv70. BLASTOISE Lv66 is at 40/181 and uses HYDRO PUMP. Four Poké Balls, no capture. 400x240, 561 frames, gbrp, luma 0 and 255. |
| `artifacts/lane-h/20261203T204031Z-mew-gift.mp4` | 2.33s | `ae521f1b7a79d4fc4fb540a26e48bf5543d23019b9eb2eb730944c481b48b312` | Second Mew gift. MEW level 5 joined after the blackout. 400x240, 70 frames, gbrp, luma 0 and 255. |
| `artifacts/lane-h/20261203T204500Z-saffron-gate.mp4` | 2.67s | `0770b43b2111d814b383b1aff0c5e15813030719c086347d0a3fbe369acc0c4d` | Route 5 gate. "Oh wait there, the road's closed." 400x240, 80 frames, gbrp, luma 0 and 255. |
| `artifacts/lane-h/20261203T211355Z-mewtwo.mp4` | 29.93s | `38dd3a57df36283b8632647afaebf7753a9228bea92c95a21b2851b676342a5c` | MEWTWO Lv70. Blastoise starts at 100 HP. Two Poké Balls, then a blackout. 400x240, 898 frames, gbrp, luma 0 and 255. |
| `artifacts/lane-h/20261203T212543Z-mewtwo.mp4` | 36.27s | `7ab83552e1dfc2c6521bc2124507646be38e9f6c3cb2e163538b266e2efb3148` | MEWTWO Lv70, full bar, Blastoise at 140/181. "RED threw a POKE BALL!" Five balls and Super Potions. 400x240, 1088 frames, gbrp, luma 0 and 255. |
| `artifacts/lane-h/20261203T212914Z-mew-gift.mp4` | 2.10s | `8cb81426682a02769807f02c5872cc501aca7d976250a2c24e5bbee4b2deeb89` | Third Mew gift. MEW level 5 joined and was saved. 400x240, 63 frames, gbrp, luma 0 and 255. |
| `artifacts/lane-h/20261203T220459Z-vermilion-sailor.mp4` | 2.13s | `e788feee88625e593729c9d37b80667f5436d6921e9015db06908a7a7f211e08` | Vermilion dock. "You need a ticket to get aboard." 400x240, 64 frames, gbrp, luma 0 and 255. |
| `artifacts/lane-h/20261203T220858Z-route9-tree.mp4` | 2.13s | `16a475149945a43bf50739a2b46d58eb094c539628d81f5cd9c84189b3de5fb8` | Route 9 (4, 8) facing the cut tree. Two steps right stayed on that tile. 400x240, 64 frames, gbrp, luma 0 and 255. |
| `artifacts/lane-h/20261203T232445Z-mewtwo.mp4` | 24.37s | `587fc68e50f18e8e0fcbf2e33529da5ff9cc136aff4bd1a1001136069fd9bef6` | MEWTWO Lv70. BLASTOISE Lv65 is at 179/179 and throws a POKé BALL. Four attempts, then a blackout. 400x240, 731 frames, gbrp, luma 0 and 255. |
| `artifacts/lane-h/20261204T000456Z-mew-gift.mp4` | 2.40s | `f1f7fd3888838b147e18947b242d5fc6295558164d50f2d30c394587fef6955a` | Cerulean Cave 1F. The scientist menu has the cursor on MEW, LINK CABLE below. MEW level 5 joined. 400x240, 72 frames, gbrp, luma 0 and 255. |
| `artifacts/lane-h/20261204T000530Z-teach-cut.mp4` | 6.27s | `887c9b514b6ba1149df2b473f50d4cb7f66822b5bcf9c217ac7a00b1bfd3451a` | "Use TM on which POKéMON?" MEW is the second slot. The later save has pound and cut. 400x240, 188 frames, gbrp, luma 0 and 255. |
| `artifacts/lane-h/20261204T000400Z-surf-board.mp4` | 2.87s | `e14feb2154320654387c7893eef88c006200d4aecaa47ccd8b1d5ae0b35800a7` | Field menu, SURF highlighted, BLASTOISE at 138/181. Earlier Route 24 boardings were overwritten in this file. 400x240, 86 frames, gbrp, luma 0 and 255. |
| `artifacts/lane-h/20261204T000800Z-route9-cut.mp4` | 3.97s | `40bdbb300fd654b380a3321b7efe915a2ff51fcdc7534203d98c90412708f6fe` | First Cut. The step from Route 9 (4, 8) landed on (5, 8). 400x240, 119 frames, gbrp, luma 0 and 255. |
| `artifacts/lane-h/20261204T010226Z-route9-cut-again.mp4` | 3.97s | `cb82ae4fe1156aaba82ef4749e6b597fb704f4673f114a36a561b3355bc7ee19` | Cut again after the tree reloaded. The party cursor is on MEW, then Route 9 (5, 8) is open. 400x240, 119 frames, gbrp, luma 0 and 255. |
| `artifacts/lane-h/20261204T011743Z-celadon-drink.mp4` | 2.27s | `beb611949851c879666ce1864aca4d45562f018487214d231e0d24bb0bc9b4b8` | Celadon Mart roof. "FRESH WATER popped". 400x240, 68 frames, gbrp, luma 0 and 255. |
| `artifacts/lane-h/20261204T011800Z-link-cable.mp4` | 4.90s | `b020f0c5f4a10a272e49db523613e9117322c0157eb80c13df77204a6d85df87` | Celadon Mart 4F. LINK CABLE, ¥2100, quantity 1, YES. 400x240, 147 frames, gbrp, luma 0 and 255. |
| `artifacts/lane-h/20261204T011832Z-reload-title.mp4` | 7.17s | `f851b180b822891f6ab52745f4a65bb7647f880710a513010944e65c7e919a71` | Second process. Copyright, then CONTINUE, RED, 8 badges. 400x240, 215 frames, gbrp, luma 0 and 255. |
| `artifacts/lane-h/20261204T012100Z-reload-celadon.mp4` | 2.00s | `e32d6b5eb73af488b15f30d14f66a5891efc677062d8f9977bcfd2bcdf014c3f` | That Continue landed in Celadon Mart 4F, in front of the counter. 400x240, 60 frames, gbrp, luma 0 and 255. |

## Squirtle Hall fixture, 2026-12-04

This walk booted `tools/tests/fixtures/lane-h-hall-continue-8e72131f.json` (sequence 1, checksum `6aa7ad78`) on the merge `199ee760` of `origin/main` `7644f3b2`. That history contains `3b22ef89`. `MallocPoolSize` is still `16645684`. The hall-continue note and the scene-retry note were staged only in the private bundle. Source in git is unchanged. No new lane-e note: the gift, Cut, the cable, and the reload all completed, and the thief guard stayed landed.

| Check | Result |
| --- | --- |
| Hall Continue | PASS. Overworld Pallet Town (5, 6). Not the Hall. |
| Fly | Not available. No HM02. |
| Route to Cerulean Cave | PASS. Pallet, Route 1, Viridian, Route 2, the forest, Pewter, Route 3, Route 4, Mt. Moon, Cerulean, Route 24, Surf into Cerulean Cave 1F. One Route 24 blackout woke at Cerulean (19, 18). |
| Mewtwo | FAIL. Pre-fight save sequence 2, checksum `f4721a30`, Cerulean Cave B1F (26, 13), ¥1003, 20 Poké Balls, `EVENT_BEAT_MEWTWO` absent. The log counted four throw attempts. HP stayed 179 through three and was 40 after the fourth. The next turn blacked out to Cerulean (19, 18). The flag stayed unset. The bag's next save has 18 Poké Balls. Later approaches chipped HP and left the cave without a flee. |
| Mew gift | PASS. Scientist at Cerulean Cave 1F (24, 16). `EVENT_GOT_MEW` is set. Party is Blastoise level 66 and MEW level 5. |
| Cut | PASS. HM01 taught to MEW (pound, cut). The item stayed in the bag. The step from Route 9 (4, 8) landed on (5, 8). |
| Cerulean thief | (30, 9) was stepped and the walk continued to (31, 9). (30, 7) was not stepped. `TOGGLE_CERULEAN_ROCKET` is set. No "event could not complete" box. The guard on main is in effect. |
| LINK CABLE | PASS. Route 9, Route 10, Rock Tunnel, Lavender, Route 8, the underground, Route 7, Celadon. Roof Fresh Water, then 4F LINK CABLE at ¥2100. Before-shop sequence 5, checksum `65a40ea5`, ¥6640. After-cable sequence 6, checksum `e9d6b637`, ¥4340. The ¥2300 difference is the drink plus the cable. Both items are in the bag. The Nugget was not sold. |
| Trade evolution | Not reached. No Kadabra, Machoke, Graveler, or Haunter was caught. A Rock Tunnel Graveler was a trainer. The published Route 5 trade is still Nidoran♂ for Nidoran♀. |
| Save and reload | PASS. Sequence 7, checksum `56122bcc`, Celadon Mart 4F (5, 5) facing down, ¥4340, Blastoise level 66 and MEW level 5. A new process offered CONTINUE and landed on that tile. Not the Hall. |

Route 9 after the Rock Tunnel blackout, for lane K. Save `artifacts/lane-h/route9-tree-closed-seq4-f68ae2ef.json`, sequence 4, checksum `f68ae2ef`. Location is Route 9 (4, 8). A step right was blocked. Cut terrain is removed when the map reloads, which is the pokered `LoadTileBlockMap` rule, and the blackout had left the map. Cut opened (5, 8) again. This is not a new defect and there is no lane-e note. The file copied during the earlier party-menu stall is the same sequence 3, checksum `24c3d6f6`, as the before-cut save. That copy is not a new slot.

After the walk, `origin/main` `6751d432` was merged. That history contains `7644f3b2` and `3b22ef89`. `MallocPoolSize` is still `16645684`.

## Sequence 7 continuation, 2026-12-04

This walk continued from sequence 7, checksum `56122bcc`, Celadon Mart 4F (5, 5), ¥4340. The save is `artifacts/lane-h/post-hof-seq7-56122bcc.json`. `origin/main` was fetched again and is still `6751d432`, so there was nothing new to merge. `MallocPoolSize` is still `16645684`. No Source edit. The name-rater note already on this branch is `ce809bb2`. No new lane-e note: the evolution and the reload completed, and the Route 8 stop is recorded below with its save.

| Check | Result |
| --- | --- |
| Trade evolution | PASS. Game Corner prize ABRA level 6 from the counter at Game Corner Prize Room (3, 3). Sequence 10, checksum `7a18707c`, ¥3340. TM01 taught: teleport, mega punch. Day Care deposit, then 2361 steps on Route 5. Withdrawal sequence 25, checksum `995e9a39`, ¥2240, ABRA level 16, xp 2736. Day Care does not play the evolution. Route 24 grass raised xp to 3228 and the level-up scene showed KADABRA level 17. LINK CABLE then showed ALAKAZAM level 17. Before-cable sequence 27, checksum `b5a8e0ce`. After-cable sequence 28, checksum `58cdc935`, Route 24 (4, 30), ¥2240. |
| Save and reload | PASS. A new process continued sequence 28 and landed on Route 24 (4, 30). The party was ALAKAZAM level 17, MEW level 5, BLASTOISE level 66. Not the Hall. |
| Super Potion | PASS. Celadon Mart 2F, one SUPER POTION, ¥700. Sequence 29, checksum `6c0474c9`, ¥1540. The 2F list does not stock ULTRA BALL. |
| Ultra Ball | Not bought. The nearest mart that stocks them is Fuchsia. The walk from Celadon stopped on Route 8 (27, 6). |
| Status | Not applied. No Sleep Powder or Thunder Wave user in the party can move before MEWTWO. ALAKAZAM knows teleport and mega punch. TM45 is a Route 24 item ball and was not picked up. |
| Mewtwo | FAIL. Not reached. `EVENT_BEAT_MEWTWO` is still unset. The resume save is sequence 29, checksum `6c0474c9`, Celadon Mart 2F (5, 5), one SUPER POTION, 18 POKé BALLs, ¥1540. |

Route 8, for the next resume. Standing on (27, 6) opened a party screen. The prompt was "Choose a POKEMON!". BLASTOISE was 184/184 and the rejection line was "BLASTOISE is already out!". The cursor sat on MEW. B did not leave the screen. The same screen opened again on a later pass at (23, 5). Both tries were stopped there. Mewtwo was not fought, so the flag was not set and he was not caught.

| Clip | Duration | sha256 | What it shows |
| --- | --- | --- | --- |
| `artifacts/lane-h/20261204T015424Z-sell-nugget.mp4` | 10.60s | `b3861b1433846d0680261684076205f5a748ca40a35e70b60da7eda7dc6ebe98` | Celadon Mart 2F. The NUGGET is sold. 400x240, 318 frames, gbrp, luma 0 and 255. |
| `artifacts/lane-h/20261204T015432Z-buy-tm01.mp4` | 5.50s | `475e72383903acbcdf24489cf28baeba4ed78b36f7bd4c6e320c5887410ac084` | The other 2F counter. TM01. 400x240, 165 frames, gbrp, luma 0 and 255. |
| `artifacts/lane-h/20261204T015504Z-coin-case.mp4` | 6.10s | `2e8ff1efe202f5c21825ce919c66ab548ffc231c01b4e2f23a6e1ed982b55053` | Celadon Diner. The COIN CASE gift. 400x240, 183 frames, gbrp, luma 0 and 255. |
| `artifacts/lane-h/20261204T023336Z-buy-coins.mp4` | 14.13s | `48c5146dfd046f51e726f0e51f1977734e60f2f0a532495564d7d1cbbda42f09` | Game Corner. Three coin purchases. Sequence 9, checksum `82408992`, 150 coins, ¥3340. 400x240, 424 frames, gbrp, luma 0 and 255. |
| `artifacts/lane-h/20261204T023410Z-prize-abra.mp4` | 16.77s | `ab75d5fb951a954e354786e65d4d61712e45c8b27a5d07b9b46cd6ea85e2ab97` | Prize Room. ABRA level 6 joins. 400x240, 503 frames, gbrp, luma 0 and 255. |
| `artifacts/lane-h/20261204T023423Z-teach-mega-punch.mp4` | 7.57s | `60e71fd777ce198857f6238727e45c7fa65b012a6a3b882557d8018826ac1a41` | TM01 taught to ABRA. Moves are teleport and mega punch. 400x240, 227 frames, gbrp, luma 0 and 255. |
| `artifacts/lane-h/20261204T021150Z-daycare-deposit.mp4` | 7.43s | `7b30693a07f67bc189ae67c905b844602efe2c2e1cd5f995ac1aba9622037873` | Day Care. ABRA is left with the gentleman. 400x240, 223 frames, gbrp, luma 0 and 255. |
| `artifacts/lane-h/20261204T024530Z-daycare-withdraw.mp4` | 4.80s | `adca69c243fb88055da6658bf8e3135689b41dc8d031dbaa1b6bfd46e45f9b09` | Withdrawal. ABRA is level 16. 400x240, 144 frames, gbrp, luma 0 and 255. |
| `artifacts/lane-h/20261204T031252Z-abra-level.mp4` | 29.00s | `4b0a40d61d99ca6e2d530bcf82d1c75aa9531eee6b3e0ac9f7ab0e7186e66430` | Route 24. ABRA level 16 uses MEGA PUNCH. 400x240, 870 frames, gbrp, luma 0 and 255. |
| `artifacts/lane-h/20261204T031310Z-level-evolution.mp4` | 6.20s | `1772001d2b427fd1c88e7fe0b07a064440e2f85348cef1bd49fbb790735a6909` | "What? ABRA is evolving!" The result is KADABRA level 17. 400x240, 186 frames, gbrp, luma 0 and 255. |
| `artifacts/lane-h/20261204T031310Z-link-cable-evolve.mp4` | 10.57s | `b681d6f9fea730deef3dfb45744c54cdfed063e768c4883d99ab3c4eb9e9c68a` | LINK CABLE used on KADABRA. The result is ALAKAZAM. 400x240, 317 frames, gbrp, luma 0 and 255. |
| `artifacts/lane-h/20261204T031337Z-reload-alakazam.mp4` | 0.87s | `9766a92f5d651868f550c8087d6cedfae39fe56769dc3ea7be69f734509ab410` | The reloaded process on Route 24. ALAKAZAM is in the party. 400x240, 26 frames, gbrp, luma 0 and 255. |
| `artifacts/lane-h/20261204T032136Z-buy-super-potions.mp4` | 9.27s | `e979b396d3ad92b24ad3bf2471fc0a9cfb58c40abf17c807973dae3ee54ae0e7` | Celadon Mart 2F. One SUPER POTION. 400x240, 278 frames, gbrp, luma 0 and 255. |

## Route 8 shift party, 2026-12-04

The Route 8 stop was reproduced from sequence 29 by real input. The approach save is sequence 30, checksum `e4874bbf`, Route 8 (29, 6) facing up, ¥1540, BLASTOISE level 66 at 184/184. One step left onto (28, 6) engages the lass `pokered:ROUTE_8:objects:7` (26, 6), sight 2 to the right, party of five level 19. Standing on (29, 6) is outside that sight. This is the shift party, not a forced switch and not a flag left set.

BLASTOISE was sent. SURF knocked out PIDGEY. Battle style is SHIFT on a fresh harness directory, so the question "Will RED change POKéMON?" appeared. A on YES opened the party. The prompt was "Choose a POKEMON!". The cursor was on BLASTOISE, 184/184. A on that row printed "BLASTOISE is already out!". B cleared the notice and the same list returned. The next B closed the party and showed the YES/NO question again. The next A opened the same party. That loop is what looked like B never leaving.

pret/pokered `af519899` `engine/battle/core.asm` `HandleEnemyMonFainted` asks YES/NO, and YES calls `DisplayPartyMenu`. Carry from that party jumps `.next9` to `.next7` and the foe is sent with the lead still out. `ChooseNextMon` and `wForcePlayerToChooseMon` disable B only when the battle mon has 0 HP. `SwitchPlayerMon` is the voluntary withdraw. The port sets `forcedSwitch` only from `finishRound` when the player mon is not alive, and that B block ("Choose a POKEMON to continue.") was seen later, when BLASTOISE had actually fainted. The live lead here was alive, so cancel was allowed. `BattleScene:completeSelection` still calls `updateShiftMenu` on a cancelled shift party, which shows YES/NO again instead of `declineShift`.

`tools/notes/lane-e-route8-forced-switch.patch` calls `declineShift` before any fallback that reopens the question. `tools/tests/test_lane_e_route8_forced_switch.py` fails on the clean tree (`declineShift` index -1) and passes with the patch applied. The patch is not applied. Source is unchanged. The walk past this lass pressed B on the question, which already calls `declineShift`.

The way around the five-PIDGEY lass is east through Lavender, Route 12, Route 13, Route 14, and Route 15. Snorlax was not woken. One blackout on Route 15 woke at the Lavender Center door. The second pass did not refight beaten trainers and reached the Fuchsia Mart.

| Check | Result |
| --- | --- |
| Route 8 party | Product difference confirmed. Shift-party B returns to YES/NO. The foe is not sent. Patch and failing test are in `tools/notes` and `tools/tests`. Not applied. |
| Ultra Ball | PASS. Fuchsia Mart (4, 5). Three ULTRA BALLs, ¥1200 each. Before-shop sequence 36, checksum `3c3e3a7c`, ¥4545. After-shop sequence 37, checksum `25554fe5`, ¥945. One SUPER POTION was already owned and was not bought again. |
| Status | Not applied. No Sleep Powder or Thunder Wave user was reachable. TM45 on Route 24 was not picked up. |
| Mewtwo | In progress from sequence 37. `EVENT_BEAT_MEWTWO` is still unset. |

| Clip | Duration | sha256 | What it shows |
| --- | --- | --- | --- |
| `artifacts/lane-h/20261204T052800Z-route8-party.mp4` | 7.23s | `647225777ed724797e97f7af555b73ff3e365447733aea7ddb83ddb9f68c91b8` | Route 8 lass. The shift party, A on BLASTOISE, "BLASTOISE is already out!", then B back to the same list. 400x240, 217 frames, gbrp, luma 0 and 255. |
| `artifacts/lane-h/20261204T061503Z-buy-ultra-balls.mp4` | 4.13s | `eccceb523ed1cc2562b8a68a824a827b39fe9d286b57c86e401e86ca6340f1b1` | Fuchsia Mart. Three ULTRA BALLs. 400x240, 124 frames, gbrp, luma 0 and 255. |

The Route 8 repro save for lane K is `artifacts/lane-h/route8-approach-seq30-e4874bbf.json`, sequence 30, checksum `e4874bbf`. Stills of the open list and the already-out notice are `route8-party-open.png` and `route8-already-out.png`.

## Mewtwo retry, 2026-12-04

`origin/main` `6abf7676` was merged at the Cerulean Cave save and fast-forwarded as `b2a8dac4`. `MallocPoolSize` is still `16645684`. The Route 8 patch stays unapplied. No Source edit.

Running from the cave wilds, instead of fighting them, reached the tile beside MEWTWO. Fighting those wilds had blacked out to the Cerulean Center. The pre-fight save is sequence 40, checksum `579a06da`, Cerulean Cave B1F (26, 13), ¥1025, BLASTOISE level 70 at 154/196, ULTRA BALL x3, SUPER POTION x1. `EVENT_BEAT_MEWTWO` is absent. Sequence 41, checksum `69118eff`, is the same tile and bag.

| Check | Result |
| --- | --- |
| Ultra Ball | PASS, already recorded above. Three remained at the cave. |
| Status | Not applied. No Sleep Powder or Thunder Wave user. TM45 was not picked up. |
| Mewtwo | FAIL. Not caught. Three ULTRA BALLs were thrown. The text was "Oh no! The POKEMON broke free." MEWTWO is level 70 and his HP bar stayed full. BLASTOISE then fainted. MEW was sent and fainted. The fight was stopped before ALAKAZAM could use TELEPORT, so the flee did not run and the flag was not written. A later open of the same bag showed ULTRA BALL x3 still, then stopped on a key item. He is not in the party. |

Stills, each 400x240, luma 0 and 255: `mewtwo-command.png` (MEWTWO level 70, BLASTOISE 154/196), `mewtwo-broke-free.png`, `mewtwo-ultra-ball-x3.png`.
