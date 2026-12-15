"""Release findings appear and disappear with the proof that closes them."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CHECKER = ROOT / "tools/check_coverage_matrix.py"
MATRIX = ROOT / "docs/validation/coverage-current.json"
MECHANICS = ROOT / "docs/validation/inventory-mechanics.json"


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

    def run_release_files(self, world=None, mechanics=None, matrix_rows=None, register=None):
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
            return subprocess.run(command, cwd=ROOT, text=True, capture_output=True, check=False)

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
