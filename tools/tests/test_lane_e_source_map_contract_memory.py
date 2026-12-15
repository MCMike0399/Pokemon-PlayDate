"""Contract sessions must not keep the shared compact catalogue resident.

pret/pokered af519899 is the map source. The harness registers the Pewter,
Cerulean, Vermilion and midgame catalog exporters at boot. Each membership
walk calls SourceMaps._sharedCompact(), which retains compact.json. A
contracts source-maps session never draws the catalog, so that catalogue
stays beside every Zone and the first Route 2 decode raises "not enough
memory". Fixture scopes replace a map key (fixture_Route22) while the lazy
provider still reads the shipped entry file, so the entry no longer matches
the manifest.

These checks fail until the registration releases the compact and a lazy
load prefers the active compact.
"""

import subprocess
import tempfile
import unittest
from pathlib import Path

from tools.tests import _env as host_env

ROOT = Path(__file__).resolve().parents[2]


class SourceMapContractMemoryTests(unittest.TestCase):
    def test_catalog_registration_releases_the_shared_compact(self):
        text = (ROOT / "tools/harness/dev_imports.lua").read_text(encoding="utf-8")
        pewter = text.index("PewterCatalogExporter.register()")
        cerulean = text.index("CeruleanCatalogExporter.register()")
        first = text.index("SourceMaps._releaseSharedCompact()", cerulean)
        self.assertLess(pewter, cerulean)
        self.assertLess(cerulean, first)
        self.assertIn('collectgarbage("collect")', text[first:first + 180])
        vermilion = text.index("VermilionCatalogExporter.register()")
        midgame = text.index("MidgameCatalogExporter.register()")
        second = text.index("SourceMaps._releaseSharedCompact()", midgame)
        self.assertLess(vermilion, midgame)
        self.assertLess(midgame, second)
        self.assertIn('collectgarbage("collect")', text[second:second + 180])

    def test_lazy_load_prefers_the_active_compact_over_the_shipped_entry(self):
        imported = (ROOT / "Source/world/importedMaps.lua").read_text(encoding="utf-8")
        load = imported[imported.index("local function loadHeavy"):imported.index("local function dropHeavy")]
        active = load.index("_activeCompactMap")
        shipped = load.index('entry-"')
        self.assertLess(active, shipped)
        maps = (ROOT / "Source/world/sourceMaps.lua").read_text(encoding="utf-8")
        body = maps[maps.index("function SourceMaps._activeCompactMap"):maps.index("function SourceMaps._releaseSharedCompact")]
        self.assertIn("if not compact then return nil end", body)
        self.assertIn("compact.maps[name]", body)
        self.assertNotIn("compactData", body)

    def test_catalogue_copies_share_immutable_tile_rows(self):
        maps = (ROOT / "Source/world/sourceMaps.lua").read_text(encoding="utf-8")
        body = maps[maps.index("local function copyCatalogue"):maps.index("function SourceMaps.compact")]
        for field in ("tile_rows", "palette", "warps", "tileset"):
            self.assertIn(f"{field} = true", body)
        self.assertIn("SHARED_FIELDS[field]", body)
        self.assertIn("detached[field] = item", body)
        self.assertIn("tiles[tileKey] = tile", body)
        compact = maps[maps.index("function SourceMaps.compact"):maps.index("function SourceMaps._sharedCompact")]
        self.assertIn("copyCatalogue(compactData())", compact)
        record = maps[maps.index("local function readRecord"):maps.index("function SourceMaps.record")]
        self.assertIn("copyCatalogue(record)", record)

    def test_full_map_contracts_do_not_keep_a_second_expanded_copy(self):
        text = (ROOT / "Source/dev/sourceMapContracts.lua").read_text(encoding="utf-8")
        every = text[text.index('test("every production Zone'):text.index('test("isolated facades')]
        self.assertIn("SourceMaps._runtimePadded(name)", every)
        self.assertNotIn("SourceMaps.padded(name)", every)
        terrain = text[text.index('test("source terrain queries'):text.index('test("compatibility dispatch')]
        self.assertIn("SourceMaps._sharedCompact()", terrain)
        self.assertNotIn("SourceMaps.compact()", terrain)
        isolated = text[text.index('test("isolated facades'):text.index('test("all construction facades')]
        create = isolated.index("SourceMaps.createZone")
        self.assertLess(isolated.index("isolated = nil"), create)
        self.assertIn('collectgarbage("collect")', isolated[create:isolated.index("same(provider:snapshot()")])
        self.assertNotIn("registries[isolated.registry] = true", isolated)
        self.assertIn("isolated.registry._isolatedProof", isolated)

    def test_selected_suite_drops_the_other_contract_closures(self):
        text = (ROOT / "Source/dev/contracts.lua").read_text(encoding="utf-8")
        run = text[text.index("function Contracts.run"):text.index("function Contracts.", text.index("function Contracts.run") + 1)]
        call = run.index("Contracts.releaseUnselected(only)")
        invoke = run.index("suite.run")
        self.assertLess(call, invoke)
        body = text[text.index("function Contracts.releaseUnselected"):text.index("function Contracts.run")]
        self.assertIn("string.dump", body)
        self.assertIn("suite.run = nil", body)
        self.assertIn("_G[key] = nil", body)

    def test_absent_catalogue_key_falls_through_to_the_base_store(self):
        with tempfile.TemporaryDirectory() as directory:
            host = Path(directory) / "tile_record_host.lua"
            host.write_text(TILE_RECORD_HOST, encoding="utf-8")
            completed = subprocess.run(
                [host_env.lua_binary(), str(host), str(ROOT)],
                check=False,
                capture_output=True,
                text=True,
            )
        self.assertEqual(completed.returncode, 0, completed.stderr or completed.stdout)
        self.assertEqual(completed.stdout, "ok\n")


TILE_RECORD_HOST = r"""
local ROOT = assert(arg[1], "repo path required")
local SOURCE = ROOT .. "/Source/"

json = {}
local function decodeJson(text)
    local i, n = 1, #text
    local function peek()
        return text:sub(i, i)
    end
    local function skip()
        while i <= n and text:sub(i, i):match("%s") do i = i + 1 end
    end
    local parse
    local function parseString()
        i = i + 1
        local out = {}
        while i <= n do
            local c = text:sub(i, i)
            if c == '"' then
                i = i + 1
                return table.concat(out)
            end
            if c == "\\" then
                local esc = text:sub(i + 1, i + 1)
                local simple = {['"'] = '"', ["\\"] = "\\", ["/"] = "/", b = "\b", f = "\f", n = "\n", r = "\r", t = "\t"}
                if esc == "u" then
                    local hex = text:sub(i + 2, i + 5)
                    out[#out + 1] = utf8.char(assert(tonumber(hex, 16), "bad unicode escape"))
                    i = i + 6
                else
                    out[#out + 1] = assert(simple[esc], "bad string escape")
                    i = i + 2
                end
            else
                out[#out + 1] = c
                i = i + 1
            end
        end
        error("unterminated string")
    end
    local function parseNumber()
        local start = i
        if peek() == "-" then i = i + 1 end
        while text:sub(i, i):match("%d") do i = i + 1 end
        if peek() == "." then
            i = i + 1
            while text:sub(i, i):match("%d") do i = i + 1 end
        end
        if text:sub(i, i):match("[eE]") then
            i = i + 1
            if text:sub(i, i):match("[+-]") then i = i + 1 end
            while text:sub(i, i):match("%d") do i = i + 1 end
        end
        local value = assert(tonumber(text:sub(start, i - 1)), "bad number")
        return math.tointeger(value) or value
    end
    function parse()
        skip()
        local c = peek()
        if c == '"' then return parseString() end
        if c == "-" or c:match("%d") then return parseNumber() end
        if text:sub(i, i + 3) == "true" then i = i + 4; return true end
        if text:sub(i, i + 4) == "false" then i = i + 5; return false end
        if text:sub(i, i + 3) == "null" then i = i + 4; return nil end
        if c == "[" then
            i = i + 1
            local array = {}
            skip()
            if peek() == "]" then i = i + 1; return array end
            while true do
                array[#array + 1] = parse()
                skip()
                local mark = peek()
                if mark == "]" then i = i + 1; return array end
                assert(mark == ",", "expected comma in array")
                i = i + 1
            end
        end
        if c == "{" then
            i = i + 1
            local object = {}
            skip()
            if peek() == "}" then i = i + 1; return object end
            while true do
                skip()
                assert(peek() == '"', "expected object key")
                local key = parseString()
                skip()
                assert(peek() == ":", "expected colon")
                i = i + 1
                object[key] = parse()
                skip()
                local mark = peek()
                if mark == "}" then i = i + 1; return object end
                assert(mark == ",", "expected comma in object")
                i = i + 1
            end
        end
        error("unexpected json at " .. i .. ": " .. text:sub(i, i + 20))
    end
    local value = parse()
    skip()
    assert(i > n, "trailing json")
    return value
end

function json.decode(text)
    return decodeJson(text)
end

playdate = {
    file = {
        open = function(path)
            local handle = assert(io.open(SOURCE .. path, "r"))
            return {
                read = function(_, limit)
                    return handle:read(limit)
                end,
                close = function()
                    handle:close()
                end,
            }
        end,
    },
}

local chunk = assert(loadfile(SOURCE .. "world/sourceMaps.lua"))
chunk()

assert(SourceMaps.tileRecord("base:2") == nil, "base:2 is not in tiles.json and must not raise")
assert(SourceMaps.tileRecord(nil) == nil)
assert(SourceMaps.tileRecord(2) == nil)

local present = SourceMaps.tileRecord("adapter:pewter:void")
assert(type(present) == "table" and present.key == "adapter:pewter:void", "catalogue key was dropped")
assert(present.collision == 1)

local baseStore = {["base:2"] = {key = "base:2", collision = 0}}
local resolved = SourceMaps.tileRecord("base:2") or baseStore["base:2"]
assert(resolved.key == "base:2" and resolved.collision == 0, "lazy lookup did not use the base store")

local missingOk, missingErr = pcall(function()
    local value = SourceMaps.tileRecord("not-a-tile") or nil
    assert(value, "unknown persistent imported tile key: not-a-tile")
end)
assert(not missingOk, "a key in neither catalogue nor base store was accepted")
assert(tostring(missingErr):find("unknown persistent imported tile key", 1, true), tostring(missingErr))

io.write("ok\n")
"""


if __name__ == "__main__":
    unittest.main()
