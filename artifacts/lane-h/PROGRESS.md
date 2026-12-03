# Lane H postgame

Branch `cursor/lane-h-postgame`. The walk below ran on `e7ba20a7` (main `78fc7079` already merged). At this stop, `origin/main` `ed5540560514aed7256ed3c31cae243191e9bb34` was merged with a normal merge (`d4af3579`). `git ls-remote origin refs/heads/main` returned that SHA. `MallocPoolSize` is still `16645684` in `tools/harness/run.py`. No Source edit in the clip commit. No force-push.

## Position

CONTINUE from the Hall fixture placed the lead at Pallet Town (5, 6). The north edge entered Route 1. One wild battle started with Blastoise level 65, 177 HP, Surf 15, Hydro Pump 5, Skull Bash 15, Rain Dance 5. The walk entered Viridian Pokemon Center, the nurse ran, and HP was still 177. Since 18:08 UTC the lead has been on the south mats, `ViridianPokecenter` (3, 7) and (4, 7), stepping left and right. Overworld, not a battle, no save this session.

Route 24 Surf, Cerulean Cave, Mewtwo, the Mew gift, the Celadon 4F LINK CABLE, the trade evolution, and save/reload have not run on `ed554056`.

## Blockers

The center exit is an edge door on the bottom row. The walk takes one step. From (4, 7) that step goes left onto the other mat (3, 7), and the next step goes right back. Neither press is down into the edge, so the door never starts. The one-step hold is what lets a cave hole see `stepJustFinished`. A four-step hold walks across the Mt. Moon 1F hole at (5, 5) before that check. An earlier session on this branch reached that hole and stayed on 1F. That log was replaced when this session started.

`test_lane_e_mew_link_cable_gift` is green on this tree. Main `ebf208b4` registered `PostgameStaticContracts` for `pokered:CERULEAN_CAVE_B1F:objects:1`. `link_cable.evolves` lists Kadabra, Machoke, Graveler, and Haunter. The old `tools/notes/lane-e-mew-link-cable-gift.patch` does not apply and is removed. `test_lane_e_link_cable_evolves` and `test_lane_e_postgame_statics_harness` also pass.

## Clips

Framebuffer grabs from the harness recent-frame ring (`frame-*-display.png`), encoded with `libx264rgb` and `gbrp`. Decoded luma is only 0 and 255.

| Clip | Duration | sha256 | What it shows |
| --- | --- | --- | --- |
| `artifacts/lane-h/20261203T182910Z-viridian-center.mp4` | 6.97s | `acdad5384f4984c5f0a637804117d29a9fdcfc3111b02975e69608aae78d97a9` | Viridian Pokemon Center, south exit mats. Red steps between the two door tiles and does not leave. 400x240, 209 frames, gbrp. |
