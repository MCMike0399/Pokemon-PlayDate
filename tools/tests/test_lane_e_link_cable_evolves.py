"""LINK CABLE names the four pokered trade evolutions.

pokered af519899 data/pokemon/evos_moves.asm trades:
KADABRA, MACHOKE, GRAVELER, and HAUNTER.
Miguel approved a Linking Cord-style stone for those four.
The Gen 5 trade rules stay. link_cable.evolves was empty.
"""

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STORY = ROOT / "Source/data/postgame/story.json"
EDGES = (
    ("kadabra", "alakazam"),
    ("machoke", "machamp"),
    ("graveler", "golem"),
    ("haunter", "gengar"),
)


class LinkCableEvolvesTests(unittest.TestCase):
    def test_link_cable_evolves_the_four_trade_species(self):
        cable = json.loads(STORY.read_text(encoding="utf-8"))["deviations"]["link_cable"]
        self.assertEqual(
            [(row.get("from"), row.get("to"), row.get("target_dex")) for row in cable.get("evolves") or []],
            [("kadabra", "alakazam", 65), ("machoke", "machamp", 68),
             ("graveler", "golem", 76), ("haunter", "gengar", 94)])
        data = (ROOT / "Source/data/evolutionData.lua").read_text(encoding="utf-8")
        for species, target in EDGES:
            self.assertIn(
                '{to = "%s"' % target,
                data[data.index(species + " = "):data.index(species + " = ") + 220],
            )
            self.assertIn('item = "linkCable"', data[data.index(species + " = "):data.index(species + " = ") + 220])


if __name__ == "__main__":
    unittest.main()
