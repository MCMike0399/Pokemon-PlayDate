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

The Route 8 underground does come out on Route 7, and Celadon is the west connection. This continue cannot reach Lavender to take it. The west entrance of Route 9 is one cut tree at (5, 8). The lead stood on (4, 8) facing right and stepped right twice. Both steps stayed on (4, 8). Surf cannot go around that tile. Clip: `artifacts/lane-h/20261203T220858Z-route9-tree.mp4`. HM01 is the S.S. Anne captain's reward. The dock warps are Vermilion (18, 31) and (19, 31). The only walkable approach is down from row 30. (18, 30) facing down is the sailor gate, and (19, 30) is the sailor. Sequence 10 has `EVENT_GOT_SS_TICKET` true. The bag is Poké Ball x15, Antidote x1, Super Potion x1, and the PC has a Potion. There is no `ssTicket`. The sailor said "You need a ticket to get aboard." Clip: `artifacts/lane-h/20261203T220459Z-vermilion-sailor.mp4`. The Hall fixture sets that flag and does not put the ticket in the bag. The sailor checks the item. The published trade list has no Machoke, Kadabra, Graveler, or Haunter. The Route 5 underground trade is Nidoran♂ for Nidoran♀. Money is ¥474. The cable was not bought, and no trade evolution was tested.

`origin/main` `e8a84a2b` is merged (`0c415f92`). That history contains `e6c2e11c`. The walk ran on the previous merge `8764c67d` of `8ea9709a`, which already contained `e6c2e11c`. `MallocPoolSize` is still `16645684`.

Mewtwo cannot be retried on this save. The cable still needs Cut, and Cut needs the S.S. Ticket item this continue does not have.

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
