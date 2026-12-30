#!/usr/bin/env python3
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.harness.run import ProtocolError, sdk_path
from tools.measure_boot_budget import LUA_PEAK_BUDGET_KIB

BOUND_KIB = 176
SUM_BOUND_KIB = 2800
THIRD_LAP_KIB = 64
POOL_INI = Path.home() / ".config/Playdate Simulator/Playdate Simulator.ini"
POOL_LINE = "MallocPoolSize=16645684"
MAP_COUNT = 50
HARNESS_ANCHOR = (
    '    elseif op == "warp" then valid = integer(args[1], 0, 10000) '
    'and integer(args[2], 0, 10000) and #args == 2\n'
)
HARNESS_INSERT = (
    HARNESS_ANCHOR
    + '    elseif op == "switchzone" then valid = #args == 1 '
    'and WorldDeltas.describeZone(args[1]) ~= nil\n'
)
AUTOPILOT_ANCHOR = """        results[#results + 1] = "pokemon none"
        end
        return true
    end
"""
AUTOPILOT_INSERT = """        results[#results + 1] = "pokemon none"
        end
        return true

    elseif name == "switchzone" then
        player = nil
        local key = cmd[2]
        assert(game.machine:is("overworld"), "switchzone requires overworld")
        assert(WorldDeltas.describeZone(key), "unknown zone")
        switchZone(key)
        game.machine:change("overworld", { respawn = true })
        player = game.player
        results[#results + 1] = "switchzone " .. tostring(currentZone and currentZone.stableID)
        return true
    end
"""
DEPARTED_CALLS = (
    "SourceMaps.releaseRetainedRuntime",
    "SourceMaps._releaseTileGrids",
    "SourceMaps.releaseTileCatalogue",
    "SourceActors.releaseDepartedProfiles",
    "WorldDeltas.disposeImportedCache",
    "SourceEvents.releaseRecentContent",
    "KantoSynth.unloadAll",
    "WorldTiles:releaseDepartedImports",
    "SliceSprites.releaseDepartedStrips",
    "CeruleanContent.releaseDepartedStrips",
    "FieldMoves.releaseDepartedMaps",
    "FieldEncounters.releaseDepartedZone",
    'collectgarbage("collect")',
)


def _function_body(text, signature):
    start = text.find(signature)
    if start < 0:
        raise AssertionError(f"missing {signature}")
    nxt = text.find("\nfunction ", start + len(signature))
    local_nxt = text.find("\nlocal function ", start + len(signature))
    ends = [pos for pos in (nxt, local_nxt) if pos >= 0]
    end = min(ends) if ends else len(text)
    return text[start:end]


def plateau_rows():
    data = json.loads((ROOT / "Source/data/sourceMaps.json").read_text())
    ranked = []
    cave = None
    city = None
    for name, entry in data["maps"].items():
        row = (entry["width"] * entry["height"], name, entry["key"])
        ranked.append(row)
        if name == "CeruleanCave1F":
            cave = row
        elif name == "CeruleanCity":
            city = row
    ranked.sort(key=lambda row: (-row[0], row[1]))
    chosen = list(ranked[:MAP_COUNT])
    if cave not in chosen:
        chosen = ranked[: MAP_COUNT - 1] + [cave]
    without_cave = [row for row in chosen if row[1] != "CeruleanCave1F"]
    ordered = []
    for row in without_cave:
        ordered.append(row)
        if row[1] == "CeruleanCity":
            ordered.append(cave)
    if cave not in ordered:
        ordered.append(cave)
    if city not in ordered:
        raise AssertionError("Cerulean City missing from the plateau set")
    return ordered


def _restore(saved):
    for path, text in saved.items():
        path.write_text(text)


def _inject(root):
    # Harness publishes switchzone. Splice it only into a tree that lacks it.
    edits = (
        (root / "Source/dev/harness.lua", HARNESS_ANCHOR, HARNESS_INSERT, 'elseif op == "switchzone"'),
        (root / "Source/dev/autopilot.lua", AUTOPILOT_ANCHOR, AUTOPILOT_INSERT, 'elseif name == "switchzone"'),
    )
    saved = {}
    try:
        for path, old, new, already in edits:
            text = path.read_text()
            if already in text:
                continue
            if text.count(old) != 1:
                raise RuntimeError(f"switchzone anchor missing in {path}")
            saved[path] = text
            path.write_text(text.replace(old, new, 1))
    except Exception:
        _restore(saved)
        raise
    return saved


def parse_trace(text):
    rows = []
    for line in text.splitlines():
        parts = line.split("\t")
        if not parts or not parts[0].isdigit() or len(parts) < 7:
            continue
        rows.append({
            "phase": parts[1],
            "heap_kib": float(parts[5]),
            "peak_kib": float(parts[6]),
        })
    return rows


class ResidencyPlateauTest(unittest.TestCase):
    def test_fly_drops_the_same_departed_resources_as_a_door(self):
        zone = (ROOT / "Source/world/zone.lua").read_text()
        fly_file = (ROOT / "Source/game/fieldTravelRuntime.lua").read_text()
        door = _function_body(zone, "local function releaseDepartingWorld()")
        switch = _function_body(zone, "function switchZone(key)")
        origin = _function_body(fly_file, "local function releaseFlyOrigin(")
        fly = _function_body(fly_file, "function FieldTravelRuntime.fly(")
        self.assertLess(switch.find("releaseDepartingWorld"), switch.find("WorldDeltas.ensureZone"))
        self.assertLess(fly.find("releaseFlyOrigin"), fly.find("WorldDeltas.ensureZone"))
        create = _function_body(
            (ROOT / "Source/world/sourceMapProvider.lua").read_text(),
            "function SourceMaps.createZone(",
        )
        self.assertLess(create.find("SourceBindings.specs"), create.find("adapter.prepare"))
        self.assertLess(create.find("options.terrainFixture"), create.find("adapter.prepare"))
        for call in DEPARTED_CALLS:
            self.assertIn(call, door, call)
            self.assertIn(call, origin, call)
        self.assertNotIn("MallocPoolSize=", fly_file)
        self.assertNotIn("MallocPoolSize=", zone)

    def test_fifty_maps_plateau_on_the_second_lap(self):
        rows = plateau_rows()
        self.assertEqual(len(rows), MAP_COUNT)
        names = [row[1] for row in rows]
        self.assertEqual(names.count("CeruleanCave1F"), 1)
        self.assertEqual(names[names.index("CeruleanCity") + 1], "CeruleanCave1F")
        pool = POOL_INI.read_text(encoding="utf-8")
        self.assertIn(POOL_LINE, pool)
        try:
            sdk = sdk_path(os.environ.get("PLAYDATE_SDK_PATH"))
        except ProtocolError as error:
            raise RuntimeError(str(error)) from error
        output = Path(os.environ.get(
            "M1_PLATEAU_OUTPUT",
            tempfile.mkdtemp(prefix="m1-plateau-"),
        ))
        if output.exists():
            shutil.rmtree(output)
        scenario_dir = Path(tempfile.mkdtemp(prefix="m1-plateau-scenario-"))
        self.addCleanup(shutil.rmtree, scenario_dir, True)
        prelude = [{
            "op": "fixture",
            "options": {
                "intro": "skip",
                "opening": False,
                "seed": 1,
                "zone": "kanto_viridian_city",
                "entry": {"x": 20, "y": 35, "facing": "up"},
                "player_pokemon": {"species": "squirtle", "level": 5},
            },
        }, "encounters off", "snapshot"]
        switches = [
            f"switchzone {key}"
            for _lap in (1, 2, 3)
            for _area, _name, key in rows
        ]
        # One request's spilled snapshots stop reloading past a few dozen
        # full command records. Short requests keep every result.
        requests = [prelude]
        for start in range(0, len(switches), 12):
            requests.append(switches[start:start + 12])
        (scenario_dir / "scenario.json").write_text(json.dumps({"requests": requests}))
        saved = _inject(ROOT)
        try:
            proc = subprocess.run(
                [
                    sys.executable, "tools/harness/run.py",
                    "--sdk", str(sdk),
                    "--output", str(output),
                    "--scenario", str(scenario_dir / "scenario.json"),
                    "--ready-timeout", "180",
                    "--timeout", "1200",
                    "--max-frames", "18000",
                ],
                cwd=ROOT,
                check=False,
                text=True,
                capture_output=True,
            )
        finally:
            _restore(saved)
        outcome_path = output / "outcome.json"
        outcome = json.loads(outcome_path.read_text()) if outcome_path.is_file() else {
            "ok": False, "error": proc.stderr or proc.stdout or "no outcome",
        }
        trace_path = output / "runtime-data" / "boot-trace.tsv"
        trace_rows = parse_trace(trace_path.read_text()) if trace_path.is_file() else []
        visits = {row[1]: [] for row in rows}
        for trace in trace_rows:
            phase = trace["phase"]
            if not phase.startswith("map.") or not phase.endswith(".zone.end"):
                continue
            name = phase[len("map."):-len(".zone.end")]
            if name in visits:
                visits[name].append(trace)
        table = []
        growths = []
        third = []
        extras = []
        for _area, name, key in rows:
            seen = visits[name]
            if len(seen) > (4 if name == "ViridianCity" else 3):
                extras.append(name)
            laps = seen[-3:] if len(seen) >= 3 else []
            heaps = [item["heap_kib"] for item in laps]
            peak = max((item["peak_kib"] for item in seen), default=None)
            growth = None if len(heaps) < 2 else heaps[1] - heaps[0]
            lap3_growth = None if len(heaps) < 3 else heaps[2] - heaps[1]
            if growth is not None:
                growths.append(growth)
            if lap3_growth is not None:
                third.append(lap3_growth)
            table.append({
                "map": name,
                "key": key,
                "lap1_zone_end_kib": None if len(heaps) < 1 else round(heaps[0], 3),
                "lap2_zone_end_kib": None if len(heaps) < 2 else round(heaps[1], 3),
                "lap3_zone_end_kib": None if len(heaps) < 3 else round(heaps[2], 3),
                "peak_kib": None if peak is None else round(peak, 3),
                "growth_kib": None if growth is None else round(growth, 3),
                "lap3_growth_kib": None if lap3_growth is None else round(lap3_growth, 3),
            })
        (output / "zone-end-heaps.json").write_text(json.dumps(table, indent=2) + "\n")
        missing = [item["map"] for item in table if item["lap3_zone_end_kib"] is None]
        over = [item for item in table if item["peak_kib"] is not None and item["peak_kib"] > LUA_PEAK_BUDGET_KIB]
        climbed = [item for item in table if item["growth_kib"] is not None and item["growth_kib"] > BOUND_KIB]
        third_total = None if len(third) != MAP_COUNT else round(sum(third), 3)
        detail = json.dumps({
            "ok": outcome.get("ok"),
            "error": outcome.get("error"),
            "missing": missing[:8],
            "extra_builds": extras[:8],
            "over_budget": over[:8],
            "climbed": climbed[:8],
            "max_growth_kib": None if not growths else round(max(growths), 3),
            "third_lap_total_kib": third_total,
            "returncode": proc.returncode,
            "table": str(output / "zone-end-heaps.json"),
        }, sort_keys=True)
        self.assertTrue(outcome.get("ok"), detail)
        self.assertEqual(missing, [], detail)
        self.assertEqual(extras, [], detail)
        self.assertEqual(over, [], detail)
        self.assertEqual(climbed, [], detail)
        self.assertLessEqual(sum(growths), SUM_BOUND_KIB, detail)
        self.assertLessEqual(third_total, THIRD_LAP_KIB, detail)
        self.assertIn(POOL_LINE, POOL_INI.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
