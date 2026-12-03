"""Facility spinner tiles, spinner timing, and trainer sight.

pret/pokered af519899 engine/overworld/spinners.asm flips Facility
tiles $20, $21, $30, $31 with bit 0 of the remaining simulated steps,
and the next facing is down to left, left to up, up to right, right to
down. The Rocket Hideout spinner still turns every second update tick
and never swaps those tiles.

engine/overworld/trainer_sight.asm CheckSpriteCanSeePlayer engages when
the distance is within wTrainerEngageDistance and the player is on the
facing axis, in front of the sprite. That part already matches.
"""

import os
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def pokered():
    reference = os.environ.get("POKERED_REFERENCE_DIR")
    if not reference:
        raise RuntimeError("explicit pinned POKERED_REFERENCE_DIR required; no skipped checks")
    return Path(reference)


class SpinnerSightTests(unittest.TestCase):
    def test_pokered_facility_tiles_and_facing_order(self):
        tiles = (pokered() / "data/tilesets/spinner_tiles.asm").read_text().splitlines()
        self.assertEqual(tiles[11], "\tspinner SpinnerArrowAnimTiles, 0,   $20")
        self.assertEqual(tiles[12], "\tspinner SpinnerArrowAnimTiles, 1,   $21")
        self.assertEqual(tiles[13], "\tspinner SpinnerArrowAnimTiles, 2,   $30")
        self.assertEqual(tiles[14], "\tspinner SpinnerArrowAnimTiles, 3,   $31")
        spin = (pokered() / "engine/overworld/spinners.asm").read_text().splitlines()
        self.assertEqual(spin[17], "\tbit 0, a ; even or odd?")
        self.assertEqual(spin[57], "\tdb SPRITE_FACING_LEFT  ; down -> left")
        self.assertEqual(spin[58], "\tdb SPRITE_FACING_RIGHT ; up -> right")
        self.assertEqual(spin[59], "\tdb SPRITE_FACING_UP    ; left -> up")
        self.assertEqual(spin[60], "\tdb SPRITE_FACING_DOWN  ; right -> down")

    def test_hideout_spinner_flips_facility_tiles_once_per_step(self):
        text = (ROOT / "Source/game/rocketHideoutStoryController.lua").read_text()
        update = text.split("function RocketHideoutStoryController.update", 1)[1]
        update = update.split("function RocketHideoutStoryController.", 1)[0]
        self.assertIn("remaining % 2 == 1", update)
        self.assertNotIn("ticks % 2", update)
        self.assertIn("pokered:FACILITY:cell:20-30-20-30", text)
        self.assertIn("pokered:FACILITY:cell:21-31-21-31", text)
        self.assertIn("pokered:FACILITY:cell:21-21-20-20", text)
        self.assertIn("pokered:FACILITY:cell:31-31-30-30", text)
        self.assertIn('"1222...."', text)
        self.assertIn("down = \"left\", left = \"up\", up = \"right\", right = \"down\"", text)
        note = (ROOT / "tools/notes/lane-e-facility-spinner.patch").read_text()
        self.assertNotIn("MallocPoolSize", note)

    def test_sight_range_and_facing_already_match(self):
        sight = (pokered() / "engine/overworld/trainer_sight.asm").read_text().splitlines()
        self.assertEqual(sight[256], "CheckSpriteCanSeePlayer:")
        self.assertIn("wTrainerEngageDistance", sight[258])
        actors = (ROOT / "Source/world/sourceActors.lua").read_text()
        body = actors.split("function SourceActors.trySight", 1)[1].split("function SourceActors.", 1)[0]
        self.assertIn("distance >= 1 and distance <= trainer.sight_range_cells", body)
        self.assertIn("dx == direction[1] * distance and dy == direction[2] * distance", body)
        self.assertIn("up = {0, -1}, down = {0, 1}, left = {-1, 0}, right = {1, 0}", actors)
        events = (ROOT / "Source/game/trainerEvents.lua").read_text()
        approach = events.split("function TrainerEvents:approach", 1)[1].split("function TrainerEvents:", 1)[0]
        self.assertIn("distance>d.sight_range_cells", approach)
        self.assertIn('"trainer-offscreen"', approach)
        self.assertIn("for i=1,distance-1 do", approach)


if __name__ == "__main__":
    unittest.main()
