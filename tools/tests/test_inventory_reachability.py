"""Reachability, held rows, and copy-map classification come from the sources."""
import json
import unittest
from pathlib import Path

import tools.inventory.world_inventory as world_inventory
import world_extract
from tools.inventory.mechanics_exposure import _items
from tools.inventory.mechanics_inventory import build

ROOT = Path(__file__).resolve().parents[2]
NATIVE = ROOT / "docs/validation/coverage-evidence/held-native-index.json"
CACHE = Path("/tmp/w0-3b/showdown")


class InventorySourceTests(unittest.TestCase):
    def test_copy_suffix_does_not_mark_the_copycat_houses(self):
        maps, _cities = world_extract.map_index(world_inventory.pokered_root(None))
        role = {item["constant"]: item["role"] for item in maps}
        self.assertEqual(role["COPYCATS_HOUSE_1F"], "playable")
        self.assertEqual(role["COPYCATS_HOUSE_2F"], "playable")
        self.assertEqual(role["CERULEAN_TRASHED_HOUSE_COPY"], "copy")
        self.assertTrue(all(role[name] == "copy" for name in role if name.endswith("_COPY")))

    def test_item_definitions_are_item_records(self):
        definitions, marts, _pickup = _items(ROOT)
        self.assertIn("viridianMartClerkText", marts)
        self.assertNotIn("viridianMartClerkText", definitions)
        for key, fields in definitions.items():
            self.assertEqual(fields.get("id"), key)


class InventoryBuildTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.document = build(ROOT, CACHE, True)

    def test_held_rows_match_the_native_index(self):
        native = {row["canonicalId"] for row in json.loads(NATIVE.read_text())["items"]}
        held = {row["key"] for row in self.document["entries"] if row["kind"] == "held_item"}
        self.assertEqual(held, native)
        self.assertEqual(len(native), 38)

    def test_pokered_gifts_and_struggle_are_reachable(self):
        by_id = {(row["kind"], row["key"]): row for row in self.document["entries"]}
        self.assertTrue(by_id[("item", "tm31")]["reachable"])
        self.assertIn("pokered:COPYCATS_HOUSE_2F:objects:1", by_id[("item", "tm31")]["exposure"]["gifts"]["ids"])
        self.assertTrue(by_id[("move", "mimic")]["reachable"])
        self.assertTrue(by_id[("item", "masterBall")]["reachable"])
        self.assertIn("pokered:SILPH_CO_11F:objects:1", by_id[("item", "masterBall")]["exposure"]["gifts"]["ids"])
        self.assertTrue(by_id[("item", "pokeFlute")]["reachable"])
        self.assertIn("pokered:MR_FUJIS_HOUSE:objects:5", by_id[("item", "pokeFlute")]["exposure"]["gifts"]["ids"])
        struggle = by_id[("move", "struggle")]
        self.assertTrue(struggle["reachable"])
        self.assertIn("engine", struggle["channels"])
        self.assertEqual(struggle["exposure"]["indirect"]["count"], 0)
        self.assertTrue(any(row.endswith(":2717") for row in struggle["exposure"]["engine"]["ids"]))
        nugget = by_id[("item", "nugget")]
        self.assertNotIn("pokered:SAFARI_ZONE_GATE:hidden:1", nugget["exposure"]["gifts"]["ids"])
        self.assertTrue(nugget["reachable"])

    def test_vicegrip_matches_the_showdown_id(self):
        row = next(item for item in self.document["entries"] if item["kind"] == "move" and item["key"] == "viceGrip")
        self.assertEqual(row["name"], "VICE GRIP")
        self.assertEqual(row["status"]["verdict"], "aligned")
        self.assertEqual(row["status"]["diffs"], [])
        self.assertEqual(row["status"]["uncovered_callbacks"], [])


if __name__ == "__main__":
    unittest.main()
