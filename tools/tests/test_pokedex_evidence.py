"""English Blue obtainability for all 151 species, checked against pokered."""
import hashlib
import json
import unittest

from tools.tests.test_pokedex_evidence_sources import (
    EVIDENCE_DIR,
    FRAGMENT_NAME,
    ROOT,
    apply_fragment,
    closure_report,
    compare,
)

LINK_CABLE = ["alakazam", "gengar", "golem", "machamp"]

UNPROVIDED = [
    "ekans",
    "arbok",
    "oddish",
    "gloom",
    "vileplume",
    "mankey",
    "primeape",
    "growlithe",
    "arcanine",
    "scyther",
    "electabuzz",
]

PINS = {
    "bulbasaur": ["gift:starter:OAKS_LAB:5"],
    "charmander": ["gift:starter:OAKS_LAB:5"],
    "squirtle": ["gift:starter:OAKS_LAB:5"],
    "ivysaur": ["evolution:level:bulbasaur:16"],
    "eevee": ["gift:npc:CELADON_MANSION_ROOF_HOUSE:25"],
    "lapras": ["gift:npc:SILPH_CO_7F:15"],
    "hitmonlee": ["gift:npc:FIGHTING_DOJO:30"],
    "hitmonchan": ["gift:npc:FIGHTING_DOJO:30"],
    "kabuto": ["gift:fossil:DOME_FOSSIL:30"],
    "omanyte": ["gift:fossil:HELIX_FOSSIL:30"],
    "aerodactyl": ["gift:fossil:OLD_AMBER:30"],
    "mr": ["in_game_trade:MARCEL:abra"],
    "farfetchd": ["in_game_trade:DUX:spearow"],
    "alakazam": ["evolution:trade:kadabra"],
    "magikarp": [
        "gift:npc:MT_MOON_POKECENTER:5",
        "wild:old_rod:5",
        "wild:super_rod:FUCHSIA_CITY:15",
        "wild:super_rod:ROUTE_12:15",
        "wild:super_rod:ROUTE_13:15",
        "wild:super_rod:ROUTE_17:15",
        "wild:super_rod:ROUTE_18:15",
    ],
    "pinsir": [
        "gift:prize:GAME_CORNER:20",
        "wild:grass:SAFARI_ZONE_CENTER:23",
        "wild:grass:SAFARI_ZONE_EAST:28",
    ],
    "mewtwo": ["wild:static:CERULEAN_CAVE_B1F:70"],
    "articuno": ["wild:static:SEAFOAM_ISLANDS_B4F:50"],
    "ekans": ["trade:link"],
    "scyther": ["trade:link"],
    "electabuzz": ["trade:link"],
}


class SpeciesAvailabilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = compare()
        cls.by_species = {row["species"]: row for row in cls.report["species"]}

    def test_all_151_species_have_blue_method_lists(self):
        rows = self.report["species"]
        self.assertEqual(151, len(rows))
        self.assertEqual(list(range(1, 152)), [row["dex"] for row in rows])
        self.assertEqual(150, sum(1 for row in rows if row["method_match"]))
        self.assertEqual(UNPROVIDED, [row["species"] for row in rows if not row["game_playthrough"]])
        self.assertNotIn("wild:static:POKEMON_TOWER_6F:30", self.by_species["marowak"]["pokered"])
        mew = self.by_species["mew"]
        self.assertEqual(["event:unreleased"], mew["pokered"])
        self.assertEqual(["gift:event:CERULEAN_CAVE_1F:5"], mew["game"])
        self.assertTrue(mew["game_playthrough"])
        for row in rows:
            with self.subTest(species=row["species"]):
                self.assertTrue(row["pokered"])
                if row["species"] == "mew":
                    continue
                self.assertEqual(row["pokered"], row["game"])
                if row["species"] in LINK_CABLE:
                    self.assertFalse(row["pokered_playthrough"])
                    self.assertTrue(row["game_playthrough"])
                    self.assertEqual("link_cable", row["defect"]["kind"])
                else:
                    self.assertEqual(row["pokered_playthrough"], row["game_playthrough"])

    def test_pinned_sources_match_both_sides(self):
        for species, methods in PINS.items():
            with self.subTest(species=species):
                row = self.by_species[species]
                self.assertEqual(methods, row["pokered"])
                self.assertEqual(methods, row["game"])
                self.assertTrue(row["method_match"])

    def test_committed_fragments_match_the_parser(self):
        fragment = json.loads((EVIDENCE_DIR / FRAGMENT_NAME).read_text(encoding="utf-8"))
        self.assertTrue(all(item["path"].startswith("docs/validation/pokedex-evidence/") for item in fragment["evidence"].values()))
        self.assertEqual(152, len(fragment["evidence"]))
        facets = {update["facet"] for update in fragment["row_updates"]}
        self.assertEqual({"campaign_path"}, facets)
        self.assertEqual(151, len(fragment["row_updates"]))
        self.assertEqual(["m1-dex-pokedex-availability"], fragment["system_update"]["evidence_add"])
        self.assertFalse(fragment["system_update"]["promote"])
        self.assertNotIn("verification", fragment["system_update"])
        self.assertEqual(302, len(fragment["pending_species_proofs"]))
        self.assertTrue(all(item["promote"] is False for item in fragment["pending_species_proofs"]))
        self.assertEqual(
            {"regional_fidelity", "full_mechanics"},
            {item["facet"] for item in fragment["pending_species_proofs"]},
        )
        for row in self.report["species"]:
            with self.subTest(species=row["species"]):
                path = EVIDENCE_DIR / ("%s.json" % row["species"])
                committed = json.loads(path.read_text(encoding="utf-8"))
                self.assertEqual(row["pokered"], committed["pokered"])
                self.assertEqual(row["game"], committed["game"])
                self.assertEqual(row["game_playthrough"], committed["game_playthrough"])
                proof = fragment["evidence"]["m1-dex-%s" % row["species"]]
                self.assertEqual("host", proof["kind"])
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                self.assertEqual(digest, proof["sha256"])

    def test_fragment_does_not_promote_acceptance(self):
        report = closure_report()
        self.assertEqual(0, report["closed"])
        self.assertEqual(0, report["opened"])
        self.assertEqual(report["m1_pc_dex_before"], report["m1_pc_dex_after"])
        self.assertEqual([], report["closed_subjects"])
        current = json.loads((ROOT / "docs/validation/coverage-current.json").read_text(encoding="utf-8"))
        fragment = json.loads((EVIDENCE_DIR / FRAGMENT_NAME).read_text(encoding="utf-8"))
        applied = apply_fragment(current, fragment)
        original = next(row for row in current["rows"] if row["id"] == "system:pokedex-availability")
        system = next(row for row in applied["rows"] if row["id"] == "system:pokedex-availability")
        self.assertEqual(original["regional_fidelity"], system["regional_fidelity"])
        self.assertEqual(original["full_mechanics"], system["full_mechanics"])
        self.assertEqual(original["campaign_path"]["verification"], system["campaign_path"]["verification"])
        self.assertEqual([], applied["accepted_milestone_rows"])


if __name__ == "__main__":
    unittest.main()
