#!/usr/bin/env python3
"""The Viridian Center return must name what it kept and stay within 96 KiB.

switchZone from the Center through Mt. Moon 1F, Route 4 and Cerulean, then
back, collects at map.ViridianPokecenter.definition.begin before the next
decode. On main the return still holds SourceMaps.tileIndex, the decoded
tiles.json catalogue (943 keys). That walk grew 891.4 KiB (11189.2 to
12080.6). tools/notes/lane-e-departed-tile-heap-fit.patch reads one tile,
drops that table, drops imported tile-registry slots, and drops the two
cached tileset imagetables. After that patch the same walk is tileIndex
clear and still about 270 KiB over the first visit, so this test stays red
until the rest is released. MallocPoolSize stays 16645684. Regenerate
docs/validation/coverage-current.json when landing the patch.
"""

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

PHASE = "map.ViridianPokecenter.definition.begin"
BOUND_KIB = 96
POOL_INI = Path.home() / ".config/Playdate Simulator/Playdate Simulator.ini"
HARNESS_ANCHOR = (
    '    elseif op == "warp" then valid = integer(args[1], 0, 10000) '
    'and integer(args[2], 0, 10000) and #args == 2\n'
)
HARNESS_INSERT = (
    HARNESS_ANCHOR
    + '    elseif op == "switchzone" then valid = #args == 1 '
    'and WorldDeltas.describeZone(args[1]) ~= nil\n'
)
AUTOPILOT_ANCHOR = """            results[#results + 1] = "pokemon none"
        end
        return true
    end
"""
AUTOPILOT_INSERT = """            results[#results + 1] = "pokemon none"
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
PROVIDER_ANCHOR = """        BootTrace.mark("map." .. name .. ".definition.begin")
    end
"""
PROVIDER_INSERT = """        BootTrace.mark("map." .. name .. ".definition.begin")
        if SourceMaps._departedCatalogueProbe then
            BootTrace.mark(SourceMaps._departedCatalogueProbe())
        end
    end
"""
PROBE_ANCHOR = """    if not ok then error(result, 0) end
    return result
end
"""
PROBE_INSERT = PROBE_ANCHOR + """
function SourceMaps._departedCatalogueProbe()
    local keys = 0
    if tileIndex ~= nil then
        for _ in pairs(tileIndex) do keys = keys + 1 end
    end
    local cacheKeys = 0
    if type(tileCache) == "table" then
        for _ in pairs(tileCache) do cacheKeys = cacheKeys + 1 end
    end
    local imported = 0
    if WorldTiles and WorldTiles.maxID then
        imported = math.max(0, WorldTiles:maxID() - 37)
    end
    return string.format(
        "probe.catalogue tileIndex=%s keys=%d tileCache=%d imported=%d",
        tileIndex ~= nil and "held" or "clear", keys, cacheKeys, imported)
end
"""
COMMANDS = [
    {
        "op": "fixture",
        "options": {
            "intro": "skip",
            "opening": False,
            "seed": 1,
            "zone": "kanto_viridian_center",
            "entry": {"x": 7, "y": 4, "facing": "right"},
            "player_pokemon": {"species": "squirtle", "level": 5},
        },
    },
    "encounters off",
    "snapshot",
    "switchzone kanto_mt_moon_1f",
    "switchzone kanto_route_4",
    "switchzone kanto_cerulean_city",
    "switchzone kanto_viridian_center",
    "record center-return 8",
    "snapshot",
]


def parse_trace(text):
    rows = []
    for line in text.splitlines():
        parts = line.split("\t")
        if not parts or not parts[0].isdigit() or len(parts) < 7:
            continue
        rows.append({"phase": parts[1], "heap_kib": float(parts[5])})
    return rows


def _restore(saved):
    for path, text in saved.items():
        path.write_text(text)


def _inject(root):
    edits = (
        (root / "Source/dev/harness.lua", HARNESS_ANCHOR, HARNESS_INSERT),
        (root / "Source/dev/autopilot.lua", AUTOPILOT_ANCHOR, AUTOPILOT_INSERT),
        (root / "Source/world/sourceMapProvider.lua", PROVIDER_ANCHOR, PROVIDER_INSERT),
        (root / "Source/world/sourceMaps.lua", PROBE_ANCHOR, PROBE_INSERT),
    )
    saved = {}
    try:
        for path, old, new in edits:
            text = path.read_text()
            if text.count(old) != 1:
                raise RuntimeError(f"probe anchor missing or repeated in {path}")
            saved[path] = text
            path.write_text(text.replace(old, new, 1))
    except Exception:
        _restore(saved)
        raise
    return saved


def center_probes(rows):
    paired = []
    pending = None
    for row in rows:
        if row["phase"] == PHASE:
            pending = row
        elif pending is not None and row["phase"].startswith("probe.catalogue "):
            paired.append((pending, row))
            pending = None
    return paired


class DepartedTileHeapFitTests(unittest.TestCase):
    def test_center_return_names_the_catalogue_and_stays_within_96_kib(self):
        pool = POOL_INI.read_text(encoding="utf-8")
        self.assertIn("MallocPoolSize=16645684", pool)
        self.assertNotIn("MallocPoolSize", (ROOT / "tools/notes/lane-e-departed-tile-heap-fit.patch").read_text())
        try:
            sdk = sdk_path(os.environ.get("PLAYDATE_SDK_PATH"))
        except ProtocolError as error:
            raise RuntimeError(str(error)) from error
        output = Path(tempfile.mkdtemp(prefix="departed-heap-fit-"))
        shutil.rmtree(output)
        self.addCleanup(shutil.rmtree, output, True)
        scenario_dir = Path(tempfile.mkdtemp(prefix="departed-heap-fit-scenario-"))
        self.addCleanup(shutil.rmtree, scenario_dir, True)
        (scenario_dir / "scenario.json").write_text(json.dumps({"commands": COMMANDS}))
        saved = _inject(ROOT)
        try:
            proc = subprocess.run(
                [
                    sys.executable, "tools/harness/run.py",
                    "--sdk", str(sdk),
                    "--output", str(output),
                    "--scenario", str(scenario_dir / "scenario.json"),
                    "--ready-timeout", "150",
                    "--timeout", "300",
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
        rows = parse_trace(trace_path.read_text()) if trace_path.is_file() else []
        paired = center_probes(rows)
        detail = {
            "ok": outcome.get("ok"),
            "error": outcome.get("error"),
            "centers": [
                {
                    "heap_kib": round(begin["heap_kib"], 3),
                    "retained": probe["phase"],
                }
                for begin, probe in paired
            ],
            "returncode": proc.returncode,
        }
        self.assertTrue(outcome.get("ok"), json.dumps(detail))
        self.assertGreaterEqual(len(paired), 2, json.dumps(detail))
        first, last = paired[0][0]["heap_kib"], paired[-1][0]["heap_kib"]
        growth = last - first
        retained = paired[-1][1]["phase"]
        message = (
            f"Viridian Center definition grew from {first:.1f} KiB to {last:.1f} KiB "
            f"({growth:.1f} KiB). Return retains {retained}. Bound is {BOUND_KIB} KiB. "
            f"{json.dumps(detail)}"
        )
        self.assertLessEqual(growth, BOUND_KIB, message)
        self.assertIn("tileIndex=clear", retained, message)
        self.assertIn("keys=0", retained, message)


if __name__ == "__main__":
    unittest.main()
