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

import unittest
from pathlib import Path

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


if __name__ == "__main__":
    unittest.main()
