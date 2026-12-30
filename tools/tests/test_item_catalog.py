"""Committed Blue catalog against pokered constants, prices, names, and marts.

Clerk script labels stay mart keys because the shop join and the link-cable
pin use those strings. They are not item definitions.
"""
import re
import unittest
from pathlib import Path

from tools.tests import _env as host_env

ROOT = Path(__file__).resolve().parents[2]
ITEMS = ROOT / "Source/data/items.lua"
EXCLUDED = {
    "SURFBOARD", "SAFARI_BALL", "POKEDEX", "BOULDERBADGE", "CASCADEBADGE",
    "THUNDERBADGE", "RAINBOWBADGE", "SOULBADGE", "MARSHBADGE", "VOLCANOBADGE",
    "EARTHBADGE", "ITEM_2C", "ITEM_32", "COIN", "NO_ITEM",
}
DISPLAY = {"POKE_BALL": "POKE BALL", "POKE_DOLL": "POKE DOLL", "POKE_FLUTE": "POKE FLUTE"}
VITAMIN = {"hpUp": "hp", "protein": "atk", "iron": "def", "carbos": "spe", "calcium": "spa"}
REPEL = {"repel": 100, "superRepel": 200, "maxRepel": 250}


def pokered_ids(text):
    value = 0
    ids = {}
    in_macro = False
    for raw in text.splitlines():
        line = raw.split(";", 1)[0]
        if re.match(r"\s*MACRO\b", line):
            in_macro = True
            continue
        if re.match(r"\s*ENDM\b", line):
            in_macro = False
            continue
        if in_macro:
            continue
        jump = re.search(r"\bconst_next\s+\$([0-9A-Fa-f]+)", line)
        if jump:
            value = int(jump.group(1), 16)
            continue
        const = re.search(r"\bconst\s+([A-Z0-9_]+)", line)
        if const:
            ids[const.group(1)] = value
            value += 1
            continue
        hm = re.search(r"\badd_hm\s+([A-Z0-9_]+)", line)
        if hm:
            ids["HM_" + hm.group(1)] = value
            value += 1
            continue
        tm = re.search(r"\badd_tm\s+([A-Z0-9_]+)", line)
        if tm:
            ids["TM_" + tm.group(1)] = value
            value += 1
    return ids


def lua_value(raw):
    if raw == "nil":
        return None
    if raw == "true":
        return True
    if raw == "false":
        return False
    if raw.startswith('"'):
        return raw[1:-1]
    return int(raw)


def definitions(text):
    found = {}
    for line in text.splitlines():
        ident = re.search(r'\["id"\] = "(\w+)"', line)
        if not ident:
            continue
        item = {}
        for key, raw in re.findall(r'\["(\w+)"\] = (nil|true|false|-?\d+|"(?:\\.|[^"\\])*")', line):
            item[key] = lua_value(raw)
        found[ident.group(1)] = item
    return found


def marts(text):
    body = text.split("marts = {", 1)[1].split("\n    },", 1)[0]
    found = {}
    for key, stock in re.findall(r"^\s+(\w+) = \{ ([^}]*) \},$", body, re.M):
        found[key] = re.findall(r'"(\w+)"', stock)
    return found


def source_marts(text, symbols):
    found = {}
    for label, stock in re.findall(r"^(\w+)::[^\n]*\n\s*script_mart\s+([^\n]+)", text, re.M):
        if label.startswith("Unused"):
            continue
        key = label[0].lower() + label[1:]
        found[key] = [symbols[token.strip()] for token in stock.split(",")]
    return found


class ItemCatalogTests(unittest.TestCase):
    def test_catalog_matches_pokered_and_clerk_labels_are_not_items(self):
        root = host_env.pokered_reference()
        ids = pokered_ids((root / "constants/item_constants.asm").read_text())
        names = re.findall(r'li "([^"]+)"', (root / "data/items/names.asm").read_text())
        prices = {
            symbol: int(value)
            for value, symbol in re.findall(
                r"bcd3\s+(\d+)\s*;\s*(\w+)", (root / "data/items/prices.asm").read_text()
            )
        }
        flags = {
            symbol: value == "TRUE"
            for value, symbol in re.findall(
                r"dbit\s+(TRUE|FALSE)\s*;\s*(\w+)", (root / "data/items/key_items.asm").read_text()
            )
        }
        text = ITEMS.read_text()
        rows = definitions(text)
        by_symbol = {item["symbol"]: item for item in rows.values() if item.get("symbol")}
        self.assertEqual(by_symbol["LINK_CABLE"]["numericId"], 251)
        self.assertNotIn(251, ids.values())
        for symbol, number in ids.items():
            if symbol in EXCLUDED or symbol.startswith("FLOOR_"):
                self.assertNotIn(symbol, by_symbol)
                continue
            item = by_symbol[symbol]
            self.assertEqual(item["numericId"], number, symbol)
            if number <= 83 and symbol != "NO_ITEM":
                self.assertEqual(item["price"], prices[symbol], symbol)
                self.assertEqual(item["keyItem"], flags[symbol], symbol)
                shown = DISPLAY.get(symbol, names[number - 1])
                self.assertEqual(item["name"], shown, symbol)
        shelves = marts(text)
        expected = source_marts((root / "data/items/marts.asm").read_text(), {
            item["symbol"]: item["id"] for item in rows.values()
        })
        expected["celadonMart4FClerkText"] = expected["celadonMart4FClerkText"] + ["linkCable"]
        self.assertEqual(shelves, expected)
        for key in shelves:
            self.assertNotIn(key, rows)
            self.assertIn("Clerk", key[0].upper() + key[1:])
        self.assertTrue(all("Clerk" not in item_id for item_id in rows))

    def test_field_and_vitamin_effects_are_explicit(self):
        rows = definitions(ITEMS.read_text())
        for item_id, stat in VITAMIN.items():
            item = rows[item_id]
            self.assertEqual(item["effect"], "vitamin")
            self.assertEqual(item["stat"], stat)
            self.assertEqual(item["amount"], 10)
            self.assertEqual(item["cap"], 100)
        self.assertEqual(rows["rareCandy"]["effect"], "level")
        self.assertEqual(rows["escapeRope"]["effect"], "escape")
        self.assertEqual(rows["pokeDoll"]["effect"], "doll")
        for item_id, steps in REPEL.items():
            self.assertEqual(rows[item_id]["effect"], "repel")
            self.assertEqual(rows[item_id]["steps"], steps)
        for item_id in ("nugget", "expAll"):
            self.assertEqual(rows[item_id]["effect"], "passive")
            self.assertEqual(rows[item_id]["passive"], "unusable-in-blue")
        self.assertEqual(rows["pokeBall"]["effect"], "ball")
        self.assertEqual(rows["pokeBall"]["where"], "Source/domain/capture.lua")
        self.assertEqual(rows["tm01"]["effect"], "machine")
        self.assertEqual(rows["hm01"]["where"], "Source/domain/teaching.lua")
        self.assertEqual(rows["oldRod"]["effect"], "rod")
        self.assertEqual(rows["townMap"]["effect"], "field")
        self.assertEqual(rows["oaksParcel"]["effect"], "elsewhere")
        self.assertEqual(rows["ppUp"]["effect"], "blocked")
        self.assertEqual(rows["ppUp"]["blocked"], "pp-boost-persistence")
        self.assertEqual(rows["fireStone"]["effect"], "evolution")
        for item_id in ("guardSpec", "direHit"):
            self.assertEqual(rows[item_id]["effect"], "unsupported")
            self.assertEqual(rows[item_id]["owner"], "M1-BATRULE")
        unsupported = sorted(item_id for item_id, item in rows.items() if item.get("effect") == "unsupported")
        self.assertEqual(unsupported, ["direHit", "guardSpec"])
        self.assertEqual(rows["linkCable"]["price"], 2100)
        self.assertEqual(rows["linkCable"]["sellPrice"], 1050)
        self.assertEqual(rows["linkCable"]["effect"], "evolution")


if __name__ == "__main__":
    unittest.main()
