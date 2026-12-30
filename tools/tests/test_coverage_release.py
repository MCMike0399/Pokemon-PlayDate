"""Release findings appear and disappear with the proof that closes them."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CHECKER = ROOT / "tools/check_coverage_matrix.py"
MATRIX = ROOT / "docs/validation/coverage-current.json"
MECHANICS = ROOT / "docs/validation/inventory-mechanics.json"
_REPO = ROOT.resolve()
_WRITE_BYTES = Path.write_bytes
_WRITE_TEXT = Path.write_text
_MKDIR = Path.mkdir
_UNLINK = Path.unlink


def _reject_repo_write(path):
    try:
        resolved = Path(path).resolve()
    except OSError:
        return
    if "__pycache__" in resolved.parts:
        return
    if resolved == _REPO or _REPO in resolved.parents:
        raise AssertionError("coverage release test wrote outside its tempdir: " + str(resolved))


def _guarded_write_bytes(self, data):
    _reject_repo_write(self)
    return _WRITE_BYTES(self, data)


def _guarded_write_text(self, data, *args, **kwargs):
    _reject_repo_write(self)
    return _WRITE_TEXT(self, data, *args, **kwargs)


def _guarded_mkdir(self, *args, **kwargs):
    _reject_repo_write(self)
    return _MKDIR(self, *args, **kwargs)


def _guarded_unlink(self, *args, **kwargs):
    _reject_repo_write(self)
    return _UNLINK(self, *args, **kwargs)


Path.write_bytes = _guarded_write_bytes
Path.write_text = _guarded_write_text
Path.mkdir = _guarded_mkdir
Path.unlink = _guarded_unlink


def evidence_tree_hash(root=ROOT):
    base = Path(root) / "docs/validation/pokedex-evidence"
    if not base.exists():
        return "ABSENT"
    rows = []
    for path in sorted(item for item in base.rglob("*") if item.is_file()):
        rel = path.relative_to(base).as_posix()
        rows.append(rel + "\0" + hashlib.sha256(path.read_bytes()).hexdigest())
    return hashlib.sha256("\n".join(rows).encode()).hexdigest()


class ReleaseCoverageTests(unittest.TestCase):
    def test_release_fails_on_injected_reachable_unimplemented_move(self):
        document = json.loads(MECHANICS.read_text())
        document["entries"].append({
            "key": "injectedUnimplemented",
            "kind": "move",
            "name": "Injected",
            "reachable": True,
            "channels": ["test"],
            "status": {"verdict": "unimplemented", "diffs": [], "uncovered_callbacks": ["onHit"]},
        })
        with tempfile.TemporaryDirectory() as folder:
            injected = Path(folder) / "mechanics.json"
            injected.write_text(json.dumps(document))
            failed = self.run_release(injected)
            baseline = self.run_release(MECHANICS)
        self.assertNotEqual(failed.returncode, 0)
        self.assertTrue(any(
            "reachable_unimplemented" in line and "injectedUnimplemented" in line
            for line in failed.stdout.splitlines()
        ))
        self.assertFalse(any("injectedUnimplemented" in line for line in baseline.stdout.splitlines()))

    def test_world_finding_closes_and_reopens_with_the_inventory_id(self):
        entry_id = "pokered:PALLET_TOWN:warps:1"
        world = {
            "entries": [{
                "id": entry_id,
                "category": "exit",
                "kind": "warp",
                "map": "PALLET_TOWN",
            }],
            "unmatched_bindings": [],
        }
        def slot(ids):
            row = self.row("map:PALLET_TOWN", "map_slot")
            row["source"] = {"constant": "PALLET_TOWN"}
            row["inventory_ids"] = ids
            return row
        opened = self.run_release_files(world=world, matrix_rows=[slot([])])
        closed = self.run_release_files(world=world, matrix_rows=[slot([entry_id])])
        reopened = self.run_release_files(world=world, matrix_rows=[slot([])])
        self.assertTrue(any(entry_id in line and "missing_inventory" in line for line in opened.stdout.splitlines()))
        self.assertFalse(any(entry_id in line and "missing_inventory" in line for line in closed.stdout.splitlines()))
        self.assertTrue(any(entry_id in line and "missing_acceptance" in line for line in closed.stdout.splitlines()))
        self.assertTrue(any(entry_id in line and "missing_inventory" in line for line in reopened.stdout.splitlines()))

    def test_installed_map_names_its_entries_and_an_uninstalled_map_names_only_itself(self):
        from tools.coverage_inventory_ids import ids_for_map
        entries = [
            {"id": "pokered:PALLET_TOWN", "category": "map", "kind": "playable", "map": "PALLET_TOWN"},
            {"id": "pokered:PALLET_TOWN:warps:1", "category": "exit", "kind": "warp", "map": "PALLET_TOWN"},
            {"id": "pokered:PALLET_TOWN:objects:1", "category": "trainer", "kind": "map_trainer", "map": "PALLET_TOWN"},
            {"id": "pokered:ROUTE_X", "category": "map", "kind": "playable", "map": "ROUTE_X"},
            {"id": "pokered:ROUTE_X:warps:1", "category": "exit", "kind": "warp", "map": "ROUTE_X"},
        ]
        installed = {"pokered:PALLET_TOWN"}
        self.assertEqual(
            ids_for_map("PALLET_TOWN", entries, installed),
            ["pokered:PALLET_TOWN", "pokered:PALLET_TOWN:objects:1", "pokered:PALLET_TOWN:warps:1"],
        )
        self.assertEqual(ids_for_map("ROUTE_X", entries, installed), ["pokered:ROUTE_X"])

    def test_move_id_join_matches_vicegrip_spellings_and_rejects_an_unknown_move(self):
        from tools.inventory.mechanics_showdown import showdown_move_id
        self.assertEqual(showdown_move_id("viceGrip"), "visegrip")
        self.assertEqual(showdown_move_id("VICE GRIP"), "visegrip")
        self.assertEqual(showdown_move_id("visegrip"), "visegrip")
        self.assertEqual(showdown_move_id("Solar Beam"), "solarbeam")
        mechanics = {"entries": [
            {
                "key": "VICE GRIP",
                "kind": "move",
                "name": "VICE GRIP",
                "reachable": True,
                "status": {"verdict": "aligned"},
            },
            {
                "key": "notAMove",
                "kind": "move",
                "name": "NOT A MOVE",
                "reachable": False,
                "status": {"verdict": "no_showdown"},
            },
        ]}
        report = self.run_release_files(
            mechanics=mechanics,
            matrix_rows=[self.move_row("viceGrip", "host")],
        )
        missing = self.finding_subjects(report.stdout, "missing_inventory")
        self.assertNotIn("move:VICE GRIP", missing)
        self.assertNotIn("move:viceGrip", missing)
        self.assertIn("move:notAMove", missing)

    def test_reachable_mechanic_without_behavioral_evidence_is_a_finding(self):
        mechanics = {"entries": [{
            "key": "absorb",
            "kind": "move",
            "name": "Absorb",
            "reachable": True,
            "channels": ["pokered_learnset"],
            "status": {"verdict": "aligned"},
        }]}
        opened = self.run_release_files(
            mechanics=mechanics,
            matrix_rows=[self.move_row("absorb", "unreviewed")],
        )
        closed = self.run_release_files(
            mechanics=mechanics,
            matrix_rows=[self.move_row("absorb", "host")],
        )
        self.assertTrue(any("no behavioral evidence" in line and "absorb" in line for line in opened.stdout.splitlines()))
        self.assertFalse(any("no behavioral evidence" in line for line in closed.stdout.splitlines()))

    def test_closing_an_open_defect_removes_the_finding(self):
        opened_register = self.register("sample-defect", "M1-ITEM", "The sample check fails.")
        closed_register = self.register(None, None, None)
        opened = self.run_release_files(register=opened_register)
        closed = self.run_release_files(register=closed_register)
        self.assertTrue(any("open_defect" in line and "sample-defect" in line for line in opened.stdout.splitlines()))
        self.assertFalse(any("sample-defect" in line for line in closed.stdout.splitlines()))

    def test_split_lanes_receive_the_parent_findings(self):
        report = self.run_release(MECHANICS)
        self.assertNotEqual(report.returncode, 0)
        totals = self.lane_totals(report.stdout)
        manifest = json.loads((ROOT / 'docs/plans/lane-manifest.json').read_text())
        routing = manifest['coverage_routing']
        dex = routing['kind_owner']['species']
        ui = routing['system_owner']['system:pokedex-availability']
        self.assertEqual('M1-DEX-EVIDENCE', dex)
        self.assertEqual('M1-PC-DEX-UI', ui)
        self.assertIn('M1-JOURNEY', routing['recognize_lanes'])
        self.assertEqual(totals[dex], 302)
        self.assertEqual(totals[ui], 4)
        self.assertNotIn('M1-DEX', totals)
        self.assertNotIn('M1-PC-DEX', totals)
        self.assertNotIn('M2-A', totals)
        self.assertNotIn('M2-B', totals)
        self.assertNotIn('M2-F2', totals)
        self.assertEqual(
            totals['M2-A0'] + totals['M2-A1'] + totals['M2-A2'] + totals['M2-A3'] + totals['M2-A4'],
            1670,
        )
        self.assertEqual(totals['M2-B-SILPH'] + totals['M2-B-SAFFRON'], 336)
        self.assertEqual(totals['M2-F2-CORNER'] + totals['M2-F2-SERVICES'], 211)
        sections = self.lane_sections(report.stdout)
        dex_lines = sections[dex]
        self.assertEqual(sum(1 for line in dex_lines if 'species:' in line), 302)
        self.assertEqual(sum(1 for line in dex_lines if 'regional_fidelity' in line), 151)
        self.assertEqual(sum(1 for line in dex_lines if 'full_mechanics' in line), 151)
        self.assertFalse(any('species:' in line for line in sections[ui]))
        self.assertTrue(any('oak-pc' in line for line in sections[ui]))
        self.assertTrue(any('system:pokedex-availability' in line for line in sections[ui]))
        self.assertTrue(any('PALLET_TOWN' in line for line in sections['M2-A1']))
        self.assertTrue(any('CERULEAN_CITY' in line for line in sections['M2-A2']))
        self.assertTrue(any('ROCKET_HIDEOUT' in line for line in sections['M2-A3']))
        self.assertTrue(any('SAFARI_ZONE' in line for line in sections['M2-A4']))
        self.assertTrue(any('system:original-progression' in line for line in sections['M2-A0']))
        self.assertTrue(any('SILPH_CO' in line for line in sections['M2-B-SILPH']))
        self.assertTrue(any('ROUTE_16_FLY_HOUSE' in line or 'SAFFRON_CITY' in line for line in sections['M2-B-SAFFRON']))
        self.assertTrue(any('GAME_CORNER' in line for line in sections['M2-F2-CORNER']))
        self.assertFalse(any('GAME_CORNER' in line for line in sections['M2-F2-SERVICES']))
        self.assertTrue(any('CELADON_MART' in line or 'CELADON_DINER' in line for line in sections['M2-F2-SERVICES']))
        self.assertFalse(any('SILPH_CO' in line for line in sections['M2-B-SAFFRON']))
        self.assertFalse(any('ROUTE_16_FLY_HOUSE' in line for line in sections['M2-A4']))

    def test_coverage_routing_names_the_species_and_pc_lanes(self):
        from tools.check_coverage_matrix import plan_lane, row_lane
        species = {"id": "species:mew", "kind": "species"}
        system = {"id": "system:pokedex-availability", "kind": "system"}
        routed = {
            "kind_owner": {"species": "M1-DEX-EVIDENCE"},
            "system_owner": {"system:pokedex-availability": "M1-PC-DEX-UI"},
        }
        self.assertEqual("M1-DEX-EVIDENCE", row_lane(species, routed))
        self.assertEqual("M1-PC-DEX-UI", row_lane(system, routed))
        alt = {
            "kind_owner": {"species": "LANE-SPECIES"},
            "system_owner": {"system:pokedex-availability": "LANE-PC"},
        }
        self.assertEqual("LANE-SPECIES", row_lane(species, alt))
        self.assertEqual("LANE-PC", row_lane(system, alt))
        self.assertEqual("M1-PC-DEX-UI", plan_lane("M1-PC-DEX", ["M1-PC-DEX-UI", "M2-A0", "M2-A1"]))
        self.assertEqual("M2-A", plan_lane("M2-A", ["M2-A0", "M2-A1", "M2-A2"]))
        self.assertIsNone(plan_lane("M2-", ["M2-A0", "M2-A1"]))

    def test_species_fragment_keeps_acceptance_and_scopes_method_ids(self):
        from tools.check_coverage_matrix import apply_species_fragment
        project = self.isolated_project()
        species_path = project / "docs/validation/pokedex-evidence/bulbasaur.json"
        body = json.dumps({"game": ["wild:old_rod:5", "gift:starter:OAKS_LAB:5"]}, sort_keys=True).encode()
        document = json.loads(MATRIX.read_text())
        original = next(row for row in document["rows"] if row["id"] == "species:bulbasaur")
        system_before = next(row for row in document["rows"] if row["id"] == "system:pokedex-availability")
        fragment = {
            "lane": "M1-DEX",
            "evidence": {
                "m1-dex-bulbasaur": {
                    "path": "docs/validation/pokedex-evidence/bulbasaur.json",
                    "sha256": hashlib.sha256(body).hexdigest(),
                    "kind": "host",
                    "scope": "English Blue obtainability for BULBASAUR.",
                }
            },
            "row_updates": [{
                "id": "species:bulbasaur",
                "facet": "campaign_path",
                "evidence_add": ["m1-dex-bulbasaur"],
                "notes": "English Blue obtainability matches pokered af519899719f.",
            }],
            "system_update": {
                "id": "system:pokedex-availability",
                "evidence_add": ["m1-dex-bulbasaur"],
                "notes": "Host obtainability record. Acceptance stays deferred.",
                "promote": False,
            },
            "pending_species_proofs": [{
                "id": "species:bulbasaur",
                "facet": "regional_fidelity",
                "promote": False,
                "blocked_by": "W1-GATE-B",
            }],
        }
        species_path.write_bytes(body)
        applied = apply_species_fragment(document, fragment, project, project)
        row = next(item for item in applied["rows"] if item["id"] == "species:bulbasaur")
        system = next(item for item in applied["rows"] if item["id"] == "system:pokedex-availability")
        self.assertEqual(
            ["gift:starter:OAKS_LAB:5", "wild:old_rod:5"],
            row["inventory_ids"],
        )
        self.assertEqual("English Blue obtainability matches pokered af519899719f.", row["campaign_path"]["notes"])
        self.assertEqual(original["campaign_path"]["verification"], row["campaign_path"]["verification"])
        self.assertEqual(["exposure-current", "m1-dex-bulbasaur"], row["campaign_path"]["evidence"])
        self.assertEqual(original["regional_fidelity"], row["regional_fidelity"])
        self.assertEqual(original["full_mechanics"], row["full_mechanics"])
        self.assertEqual("Host obtainability record. Acceptance stays deferred.", system["campaign_path"]["notes"])
        self.assertEqual(system_before["campaign_path"]["verification"], system["campaign_path"]["verification"])
        self.assertEqual(system_before["regional_fidelity"], system["regional_fidelity"])
        self.assertEqual(system_before["full_mechanics"], system["full_mechanics"])
        self.assertEqual(document.get("accepted_milestone_rows"), applied.get("accepted_milestone_rows"))
        self.assertIn("m1-dex-bulbasaur", applied["evidence"])
        again = apply_species_fragment(applied, fragment, project, project)
        cited = next(item for item in again["rows"] if item["id"] == "species:bulbasaur")
        self.assertEqual(["exposure-current", "m1-dex-bulbasaur"], cited["campaign_path"]["evidence"])
        promoted = json.loads(json.dumps(fragment))
        promoted["pending_species_proofs"][0]["promote"] = True
        with self.assertRaises(ValueError):
            apply_species_fragment(document, promoted, project, project)
        report = self.run_release_matrix(applied, project)
        sections = self.lane_sections(report.stdout)
        evidence = sections["M1-DEX-EVIDENCE"]
        self.assertTrue(any("species:bulbasaur regional_fidelity" in line for line in evidence))
        self.assertTrue(any("species:bulbasaur full_mechanics" in line for line in evidence))
        self.assertFalse(any("species:bulbasaur" in line for line in sections["M1-PC-DEX-UI"]))

    def test_scoped_species_proof_closes_only_the_named_dex_facets(self):
        from tools.check_coverage_matrix import validate
        document = json.loads(MATRIX.read_text())
        bulbasaur = next(row for row in document["rows"] if row["id"] == "species:bulbasaur")
        magikarp = next(row for row in document["rows"] if row["id"] == "species:magikarp")
        self.assertEqual(["gift:starter:OAKS_LAB:5"], bulbasaur["inventory_ids"])
        self.assertEqual([
            "gift:npc:MT_MOON_POKECENTER:5",
            "wild:old_rod:5",
            "wild:super_rod:FUCHSIA_CITY:15",
            "wild:super_rod:ROUTE_12:15",
            "wild:super_rod:ROUTE_13:15",
            "wild:super_rod:ROUTE_17:15",
            "wild:super_rod:ROUTE_18:15",
        ], magikarp["inventory_ids"])
        self.assertEqual(
            "English Blue obtainability matches pokered af519899719f.",
            bulbasaur["campaign_path"]["notes"],
        )
        watched = ["species:bulbasaur regional_fidelity", "species:bulbasaur full_mechanics"]
        project = self.isolated_project()
        covers = [
            {
                "row": "species:bulbasaur",
                "behavior": facet_name,
                "implementation": bulbasaur[facet_name]["implementation"],
                "inventory_ids": list(bulbasaur["inventory_ids"]),
            }
            for facet_name in ("regional_fidelity", "full_mechanics")
        ]
        proof = project / "docs/validation/coverage-evidence/w1-gate-b-species-proof.json"
        body = json.dumps({"covers": covers}, sort_keys=True).encode()
        proof.write_bytes(body)
        document["evidence"]["species-proof"] = {
            "path": "docs/validation/coverage-evidence/w1-gate-b-species-proof.json",
            "sha256": hashlib.sha256(body).hexdigest(),
            "kind": "host",
            "covers": covers,
        }
        document["accepted_milestone_rows"] = ["species:bulbasaur"]
        for facet_name in ("regional_fidelity", "full_mechanics"):
            bulbasaur[facet_name]["verification"] = "accepted_milestone"
            bulbasaur[facet_name]["evidence"] = ["species-proof"]
        validate(document, project)
        closed = self.run_release_matrix(document, project)
        closed_subjects = set(self.finding_subjects(closed.stdout, "missing_acceptance"))
        self.assertFalse(any(subject in closed_subjects for subject in watched))
        self.assertIn("species:ivysaur regional_fidelity", closed_subjects)
        evidence = self.lane_sections(closed.stdout)["M1-DEX-EVIDENCE"]
        self.assertFalse(any("species:bulbasaur regional_fidelity" in line for line in evidence))
        self.assertEqual(300, sum(1 for line in evidence if "species:" in line))
        bulbasaur["regional_fidelity"]["evidence"] = ["profile"]
        bulbasaur["full_mechanics"]["evidence"] = ["profile"]
        document["evidence"]["species-proof"]["covers"] = []
        with self.assertRaises(AssertionError):
            validate(document, project)
        reopened = self.run_release_matrix(document, project)
        reopened_subjects = set(self.finding_subjects(reopened.stdout, "missing_acceptance"))
        self.assertTrue(all(subject in reopened_subjects for subject in watched))

    def test_invalid_profile_hash_reopens_every_citing_facet(self):
        document = json.loads(MATRIX.read_text())
        document['evidence']['profile']['sha256'] = '0' * 64
        report = self.run_release_matrix(document)
        stale = set(self.finding_subjects(report.stdout, 'stale_acceptance'))
        self.assertNotIn('profile', stale)
        self.assertEqual(stale, {
            'system:device campaign_path',
            'system:device full_mechanics',
            'system:device regional_fidelity',
            'system:resource campaign_path',
            'system:resource full_mechanics',
            'system:resource regional_fidelity',
        })
        self.assertFalse(any(line.startswith('- `structural_assert`') for line in report.stdout.splitlines()))
        self.assertIn('| structural_assert | 0 |', report.stdout)

    def test_scoped_evidence_closes_absorb_and_pallet_until_proof_is_removed(self):
        from tools.check_coverage_matrix import validate
        document = json.loads(MATRIX.read_text())
        pallet = next(row for row in document['rows'] if row['id'] == 'map:PALLET_TOWN')
        watched = ['map:PALLET_TOWN full_mechanics', 'move:absorb', *pallet['inventory_ids']]
        project = self.isolated_project()
        covers = [
            {
                'row': 'move:absorb',
                'behavior': 'full_mechanics',
                'implementation': 'indexed',
                'inventory_ids': [],
            },
            {
                'row': 'map:PALLET_TOWN',
                'behavior': 'full_mechanics',
                'implementation': 'partial',
                'inventory_ids': list(pallet['inventory_ids']),
            },
        ]
        proof = project / 'docs/validation/coverage-evidence/w1-gate-b-scoped-proof.json'
        body = json.dumps({'covers': covers}, sort_keys=True).encode()
        proof.write_bytes(body)
        document['evidence']['scoped-proof'] = {
            'path': 'docs/validation/coverage-evidence/w1-gate-b-scoped-proof.json',
            'sha256': hashlib.sha256(body).hexdigest(),
            'kind': 'measurement',
            'covers': covers,
        }
        self.promote(document, 'scoped-proof')
        self.assertTrue(validate(document, project)['ok'])
        closed = self.run_release_matrix(document, project)
        for subject in watched:
            self.assertNotIn(subject, self.finding_subjects(closed.stdout, 'missing_acceptance'))
        unrelated = json.loads(MATRIX.read_text())
        self.promote(unrelated, 'profile')
        with self.assertRaises(AssertionError):
            validate(unrelated, ROOT)
        substituted = self.run_release_matrix(unrelated)
        for subject in watched:
            self.assertIn(subject, self.finding_subjects(substituted.stdout, 'missing_acceptance'))
        self.assertIn(
            'map:PALLET_TOWN full_mechanics',
            self.finding_subjects(substituted.stdout, 'stale_acceptance'),
        )
        self.assertIn('move:absorb full_mechanics', self.finding_subjects(substituted.stdout, 'stale_acceptance'))
        proof.unlink()
        deleted = self.run_release_matrix(document, project)
        for subject in watched:
            self.assertIn(subject, self.finding_subjects(deleted.stdout, 'missing_acceptance'))
        self.assertNotIn('scoped-proof', self.finding_subjects(deleted.stdout, 'stale_acceptance'))
        self.assertIn('move:absorb full_mechanics', self.finding_subjects(deleted.stdout, 'stale_acceptance'))
        self.assertIn('map:PALLET_TOWN full_mechanics', self.finding_subjects(deleted.stdout, 'stale_acceptance'))
        proof.write_bytes(body)
        document['evidence']['scoped-proof']['sha256'] = '0' * 64
        invalidated = self.run_release_matrix(document, project)
        for subject in watched:
            self.assertIn(subject, self.finding_subjects(invalidated.stdout, 'missing_acceptance'))
        stale = self.finding_subjects(invalidated.stdout, 'stale_acceptance')
        self.assertNotIn('scoped-proof', stale)
        self.assertEqual(stale.count('move:absorb full_mechanics'), 1)
        self.assertEqual(stale.count('map:PALLET_TOWN full_mechanics'), 1)

    def test_closing_kanto_provenance_drops_one_open_defect(self):
        from tools.check_coverage_matrix import defect_findings
        text = (ROOT / "docs/validation/defect-register.md").read_text()
        closed = defect_findings(text)
        self.assertFalse(any(item["subject"] == "kanto-provenance" for item in closed))
        needle = "| mewtwo-catch-diagnostic |"
        reopened = (
            "| kanto-provenance | W0-4c | The provenance check failed. | "
            "`120a55b7` | not accepted | `tools/generate_region_registrations.py:110` |\n"
            + needle
        )
        opened = defect_findings(text.replace(needle, reopened, 1))
        self.assertEqual(len(opened), len(closed) + 1)
        self.assertEqual(
            {item["subject"] for item in opened} - {item["subject"] for item in closed},
            {"kanto-provenance"},
        )

    def test_prose_covers_on_world_profile_close_nothing(self):
        document = json.loads(MATRIX.read_text())
        before = self.run_release_matrix(document)
        self.assertIn("Findings: 3636.", before.stdout)
        profile_path = ROOT / "docs/validation/world-profile.md"
        profile = profile_path.read_bytes()
        self.assertEqual(hashlib.sha256(profile).hexdigest(), document["evidence"]["profile"]["sha256"])
        pallet = next(row for row in document["rows"] if row["id"] == "map:PALLET_TOWN")
        absorb = next(row for row in document["rows"] if row["id"] == "move:absorb")
        document["evidence"]["profile"]["covers"] = [
            {
                "row": "move:absorb",
                "behavior": "full_mechanics",
                "implementation": absorb["full_mechanics"]["implementation"],
                "inventory_ids": list(absorb.get("inventory_ids") or []),
            },
            {
                "row": "map:PALLET_TOWN",
                "behavior": "full_mechanics",
                "implementation": pallet["full_mechanics"]["implementation"],
                "inventory_ids": list(pallet["inventory_ids"]),
            },
        ]
        before_subjects = set(self.finding_subjects(before.stdout, "missing_acceptance"))
        self.promote(document, "profile")
        after = self.run_release_matrix(document)
        self.assertEqual(profile, profile_path.read_bytes())
        loophole = [
            "map:PALLET_TOWN full_mechanics",
            "move:absorb",
            "pokered:PALLET_TOWN",
            "pokered:PALLET_TOWN:background_events:1",
            "pokered:PALLET_TOWN:background_events:2",
            "pokered:PALLET_TOWN:background_events:3",
            "pokered:PALLET_TOWN:background_events:4",
            "pokered:PALLET_TOWN:connection:north",
            "pokered:PALLET_TOWN:connection:south",
            "pokered:PALLET_TOWN:objects:1",
            "pokered:PALLET_TOWN:objects:2",
            "pokered:PALLET_TOWN:objects:3",
            "pokered:PALLET_TOWN:transport:fly",
            "pokered:PALLET_TOWN:warps:1",
            "pokered:PALLET_TOWN:warps:2",
            "pokered:PALLET_TOWN:warps:3",
        ]
        subjects = set(self.finding_subjects(after.stdout, "missing_acceptance"))
        self.assertTrue(all(subject in subjects for subject in loophole))
        self.assertEqual(set(), before_subjects - subjects)
        self.assertIn("Findings: 3639.", after.stdout)
        self.assertIn("| structural_assert | 0 |", after.stdout)
        stale = set(self.finding_subjects(after.stdout, "stale_acceptance"))
        self.assertEqual(stale, {"map:PALLET_TOWN full_mechanics", "move:absorb full_mechanics"})

    def test_registered_test_id_closes_its_facet_when_the_file_hash_matches(self):
        document = json.loads(MATRIX.read_text())
        absorb = next(row for row in document["rows"] if row["id"] == "move:absorb")
        test_id = (
            "tools.tests.test_coverage_release.ReleaseCoverageTests."
            "test_registered_test_id_closes_its_facet_when_the_file_hash_matches"
        )
        rel = "tools/tests/test_coverage_release.py"
        document["evidence"]["behavior"] = {
            "path": rel,
            "sha256": hashlib.sha256((ROOT / rel).read_bytes()).hexdigest(),
            "kind": "host",
            "test_id": test_id,
            "covers": [{
                "row": "move:absorb",
                "behavior": "full_mechanics",
                "implementation": absorb["full_mechanics"]["implementation"],
                "inventory_ids": list(absorb.get("inventory_ids") or []),
            }],
        }
        document["accepted_milestone_rows"] = ["move:absorb"]
        absorb["full_mechanics"]["verification"] = "accepted_milestone"
        absorb["full_mechanics"]["evidence"] = ["behavior"]
        closed = self.run_release_matrix(document)
        self.assertNotIn("move:absorb", self.finding_subjects(closed.stdout, "missing_acceptance"))
        bare = json.loads(json.dumps(document))
        del bare["evidence"]["behavior"]["test_id"]
        opened = self.run_release_matrix(bare)
        self.assertIn("move:absorb", self.finding_subjects(opened.stdout, "missing_acceptance"))

    def test_injected_fragment_reports_unknown_facets_without_crashing(self):
        project = self.isolated_project()
        fragment = {
            "lane": "M1-DEX-EVIDENCE",
            "promote": False,
            "evidence": {},
            "system_update": {
                "id": "system:pokedex-availability",
                "evidence_add": [],
                "notes": "missing from this matrix",
                "promote": False,
            },
            "pending_species_proofs": [{
                "id": "species:bulbasaur",
                "facet": "regional_fidelity",
                "promote": False,
            }],
        }
        evidence = project / "docs/validation/pokedex-evidence"
        (evidence / "fragment.json").write_text(json.dumps(fragment))
        report = self.run_release_files(evidence_root=project)
        self.assertNotIn("Traceback", report.stderr)
        self.assertNotIn("KeyError", report.stderr)
        subjects = self.finding_subjects(report.stdout, "structural_assert")
        self.assertIn("system:pokedex-availability campaign_path", subjects)
        self.assertIn("species:bulbasaur regional_fidelity", subjects)
        self.assertTrue(any("unknown facet" in line for line in report.stdout.splitlines()))

    def test_zz_evidence_tree_is_unchanged_after_the_module(self):
        if os.environ.get("COVERAGE_EVIDENCE_GUARD") == "1":
            return
        before = evidence_tree_hash(ROOT)
        env = os.environ.copy()
        env["COVERAGE_EVIDENCE_GUARD"] = "1"
        result = subprocess.run(
            [sys.executable, "-m", "unittest", "tools.tests.test_coverage_release"],
            cwd=ROOT,
            env=env,
            text=True,
            capture_output=True,
            check=False,
        )
        after = evidence_tree_hash(ROOT)
        self.assertEqual(before, after)
        self.assertEqual(result.returncode, 0, result.stdout[-2000:] + result.stderr[-2000:])

    def row(self, row_id, kind, verification="unreviewed"):
        facet = {
            "implementation": "indexed",
            "verification": verification,
            "evidence": ["production-moves"],
            "notes": "indexed",
        }
        return {
            "id": row_id,
            "kind": kind,
            "source": {},
            "dependencies": [],
            "campaign_path": facet,
            "regional_fidelity": facet,
            "full_mechanics": facet,
        }

    def move_row(self, key, verification):
        row = self.row("move:" + key, "move", verification)
        row["source"] = {"canonical_key": key}
        return row

    def register(self, defect_id, owner, check):
        lines = [
            "# Defect register",
            "",
            "## Open defects",
            "",
            "| Id | Owner | Failing check | Fixing commit | Independent acceptance | Evidence |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
        if defect_id:
            lines.append(f"| {defect_id} | {owner} | {check} | none | not accepted | `Source/data/items.lua` |")
        lines.extend(["", "## Counts by owner", ""])
        return "\n".join(lines) + "\n"

    def isolated_project(self):
        root = Path(tempfile.mkdtemp(prefix="coverage-release-"))
        os.symlink(ROOT / "Source", root / "Source")
        os.symlink(ROOT / "tools", root / "tools")
        (root / "docs").mkdir()
        os.symlink(ROOT / "docs" / "plans", root / "docs" / "plans")
        validation = root / "docs" / "validation"
        validation.mkdir()
        source = ROOT / "docs" / "validation"
        for child in source.iterdir():
            if child.name in {"pokedex-evidence", "coverage-evidence"}:
                continue
            os.symlink(child, validation / child.name)
        for name in ("pokedex-evidence", "coverage-evidence"):
            src = source / name
            dest = validation / name
            if src.is_dir():
                shutil.copytree(src, dest, symlinks=True)
            else:
                dest.mkdir()
        self.addCleanup(shutil.rmtree, root, True)
        return root

    def run_release_files(self, world=None, mechanics=None, matrix_rows=None, register=None, evidence_root=None):
        payload = {
            "schema_version": 1,
            "rows": matrix_rows or [],
            "snapshot": {"source_sha256": "0" * 64},
            "evidence": {},
        }
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            matrix = root / "matrix.json"
            matrix.write_text(json.dumps(payload))
            command = [sys.executable, str(CHECKER), "--project", str(ROOT), "--matrix", str(matrix), "--release"]
            if world is not None:
                path = root / "world.json"
                path.write_text(json.dumps(world))
                command.extend(["--world", str(path)])
            if mechanics is not None:
                path = root / "mechanics.json"
                path.write_text(json.dumps(mechanics))
                command.extend(["--mechanics", str(path)])
            register_path = root / "defects.md"
            register_path.write_text(register if register is not None else self.register(None, None, None))
            command.extend(["--defect-register", str(register_path)])
            if evidence_root is not None:
                command.extend(["--evidence-root", str(evidence_root)])
            return subprocess.run(command, cwd=ROOT, text=True, capture_output=True, check=False)

    def promote(self, document, evidence_id):
        document['accepted_milestone_rows'] = ['map:PALLET_TOWN', 'move:absorb']
        for row_id in document['accepted_milestone_rows']:
            row = next(item for item in document['rows'] if item['id'] == row_id)
            row['full_mechanics']['verification'] = 'accepted_milestone'
            row['full_mechanics']['evidence'] = [evidence_id]

    def finding_subjects(self, text, code):
        prefix = f'- `{code}` `'
        found = []
        for line in text.splitlines():
            if not line.startswith(prefix):
                continue
            found.append(line[len(prefix):].split('`', 1)[0])
        return found

    def lane_totals(self, text):
        totals = {}
        in_table = False
        for line in text.splitlines():
            if line.startswith('## Totals by lane'):
                in_table = True
                continue
            if in_table and line.startswith('## '):
                break
            if not in_table or not line.startswith('| ') or line.startswith('| Lane') or line.startswith('| ---'):
                continue
            lane, count = [cell.strip() for cell in line.strip().strip('|').split('|')]
            totals[lane] = int(count)
        return totals

    def lane_sections(self, text):
        sections = {}
        current = None
        for line in text.splitlines():
            if line.startswith('## ') and not line.startswith('## Totals'):
                current = line[3:]
                sections[current] = []
            elif current and line.startswith('- '):
                sections[current].append(line)
        return sections

    def run_release_matrix(self, document, project=None):
        project = Path(project) if project is not None else ROOT
        with tempfile.TemporaryDirectory() as folder:
            matrix = Path(folder) / 'matrix.json'
            matrix.write_text(json.dumps(document))
            return subprocess.run(
                [sys.executable, str(CHECKER), '--project', str(project), '--matrix', str(matrix), '--release'],
                cwd=ROOT,
                text=True,
                capture_output=True,
                check=False,
            )

    def run_release(self, mechanics):
        return subprocess.run(
            [sys.executable, str(CHECKER), "--project", str(ROOT), "--matrix", str(MATRIX), "--release", "--mechanics", str(mechanics)],
            cwd=ROOT,
            text=True,
            capture_output=True,
            check=False,
        )


if __name__ == "__main__":
    unittest.main()
