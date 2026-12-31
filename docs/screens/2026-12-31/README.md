# Journey screens, 2026-12-31

Simulator frames from the low-memory journey runs on Source `7f8c1154ae395ef0f36088f0c320c462a072dba88a1fc1c3949c2ff9b18fcfee`, SDK 3.1.2. Each numbered PNG is the 400×240 capture scaled 2× with nearest-neighbor to 800×480. `contact-sheet.png` is the same fourteen frames at native size, with a caption under each one.

The raw frame and its `-display.png` pair were identical on the frames below, so these are the presented pixels. No new Simulator run was started for this gallery.

The saved `brock-badge-tm34` frame does not show the Boulder Badge or TM text. It shows the Pewter Gym, so it is `12-pewter-gym.png`. No captured frame in these runs shows a move menu.

| File | What it shows | Session | Source frame |
| --- | --- | --- | --- |
| `01-continue.png` | Title Continue menu, cursor on CONTINUE. | `ec58281469214541854a14bda2949fd5` | `/var/tmp/m1-brock-seg-lowmem2/processes/0002/frames/brock-title-continue-selected.png` |
| `02-players-room.png` | Player's room, "Hello there!" | `ec58281469214541854a14bda2949fd5` | `/var/tmp/m1-brock-seg-lowmem2/processes/0001/frames/opening.png` |
| `03-oaks-lab.png` | Oak's Lab, Blue talking to Oak. | `ec58281469214541854a14bda2949fd5` | `/var/tmp/m1-brock-seg-lowmem2/processes/0001/frames/lab-greeting.png` |
| `04-rival-battle.png` | Lab rival payout. Squirtle L6, 14/22. "RED defeated BLUE!" | `ec58281469214541854a14bda2949fd5` | `/var/tmp/m1-brock-seg-lowmem2/processes/0001/frames/rival-terminal.png` |
| `05-prize-money.png` | "RED got $175 for winning!" in the lab. | `ec58281469214541854a14bda2949fd5` | `/var/tmp/m1-brock-seg-lowmem2/processes/0001/frames/lab-prize-dialog.png` |
| `06-route-1.png` | Route 1, player on the path by the ledge and sign. | `ec58281469214541854a14bda2949fd5` | `/var/tmp/m1-brock-seg-lowmem2/processes/0001/frames/route1-original-potion-sample.png` |
| `07-wild-battle.png` | Wild Pidgey L4 and Squirtle L7, 17/24. Both HP bars. The line is still printing "RED used". | `ec58281469214541854a14bda2949fd5` | `/var/tmp/m1-brock-seg-lowmem2/processes/0003/frames/brock-battle-medicine-3.png` |
| `08-viridian-mart.png` | Mart menu, money 2975, "Here you are! Thank you!" | `ec58281469214541854a14bda2949fd5` | `/var/tmp/m1-brock-seg-lowmem2/processes/0002/frames/shop-purchase.png` |
| `09-viridian-forest.png` | Viridian Forest after a trainer fight. Process receipt zone `pokered:VIRIDIAN_FOREST`. | `ec58281469214541854a14bda2949fd5` | `/var/tmp/m1-brock-seg-lowmem2/processes/0006/frames/forest-defeated-2.png` |
| `10-forest-trainer.png` | Forest trainer payout. Squirtle L9, 8/28. "RED got $60 for winning!" | `ec58281469214541854a14bda2949fd5` | `/var/tmp/m1-brock-seg-lowmem2/processes/0006/frames/source-trainer-0-terminal.png` |
| `11-pewter-center.png` | Pewter Pokémon Center. Process receipt zone `pokered:PEWTER_POKECENTER`. | `439dd2e57e56412f919bfbd14e248d69` | `/var/tmp/m1-brock-seg-resume40c/processes/0001/frames/segment-save.png` |
| `12-pewter-gym.png` | Pewter Gym interior. Checkpoint name `brock-badge-tm34`. No badge or TM sentence is on the frame. | `098ac09db5a64b59bc523a595ce59e47` | `/var/tmp/m1-brock-seg-resume40d/processes/0001/frames/brock-badge-tm34.png` |
| `13-brock-battle.png` | Brock payout. The HUD reads SQUIRTLE L1, 44/44. "RED got $1386 for winning!" | `098ac09db5a64b59bc523a595ce59e47` | `/var/tmp/m1-brock-seg-resume40d/processes/0001/frames/source-trainer-0-terminal.png` |
| `14-route-3.png` | Route 3 overworld. Process receipt zone `pokered:ROUTE_3`. | `59a5645b1dcc4e93ae4619a2c2a22421` | `/var/tmp/m1-cerulean-seg-33e0b579/processes/0001/frames/brock-game-saved.png` |

## What looks wrong on these frames

- `01-continue.png` is the menu box on a plain white field. There is no title logo.
- `04-rival-battle.png`, `10-forest-trainer.png`, and `13-brock-battle.png` are the payout screen. The opposing Pokémon is not drawn. No saved frame from these fights shows both sprites or a move menu.
- `07-wild-battle.png` does show both sprites and both HP bars. The message stops at "RED used".
- On the battle frames, the player line shows "H" and then the bar. The wild Pidgey's line shows "HP".
- `12-pewter-gym.png` has solid black columns 0–31 and 352–399. The playfield is 320 pixels wide. The other frames use the full 400-pixel width.
- `13-brock-battle.png` prints the level as "L1" next to 44/44. A level-15 battle frame from session `6dc94963158e4ca7a7bacde7227764f3`, process `0003`, `brock-learning-002-message.png`, also prints "L1" next to 42/42. Single-digit levels on `04` and `10` print in full.
