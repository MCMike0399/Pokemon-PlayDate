# Elite Four and Champion trainer pics

No patch. On `ed554056` these already match pret/pokered `af519899`.

`Source/data/endgame/story.json` sets `class_source` to `OPP_LORELEI`, `OPP_BRUNO`, `OPP_AGATHA`, `OPP_LANCE`, and champion `OPP_RIVAL3`. `BattleState.trainerClassFor` returns `definition.class_source`, and `BattleScene:drawTrainer` loads `images/title/trainers/` plus the class with `OPP_` removed. Those five PNGs are 112×112.

`tools/tests/test_lane_e_battle_slide_in.py` crops the settled portrait at `(284, 8, 396, 120)` and matches the doubled pokered trainer art for Lorelei, Bruno, Agatha, Lance, and the champion. `tools/tests/test_lane_e_fidelity.py` `test_elite_four_and_champion_pics` locks the class names and the load path. Moving that rest point would fight the settled crop.

Trainer sight range and facing are in the same state. `SourceActors.trySight` engages at distance 1 through `sight_range_cells` on the facing axis, and `TrainerEvents:approach` rejects an off-screen trainer and walks the tiles in front of the player. `tools/tests/test_lane_e_spinner_sight.py` locks that. The failing half of that file is the Rocket Hideout spinner, not sight.
