#!/usr/bin/env python3
"""Continue POKéDEX draws charmap $BA at the 12px fit, not the grid cell.

pret/pokered af519899 constants/charmap.asm maps "é" to $ba. That tile in
gfx/font/font.png is the acute e. TitleState draws the Continue summary
with GbFont.drawFitString, and the default fit is 12. floor(i * 8 / 12)
turns the two-pixel accent into a detached three-pixel blob.

GbFont.drawString samples the same tile into the 20 by 13 cell. That is
the native grid scale used by the other glyphs. The unpatched Continue
pixels are the 12px blob. tools/notes/lane-e-continue-e-acute.patch draws
é through tileImage when the caller did not request a smaller fit, and
those pixels match the pokered tile on the 20 by 13 cell.
"""

import subprocess
import tempfile
import unittest
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
NOTE = ROOT / "tools/notes/lane-e-continue-e-acute.patch"
POKERED = Path("/tmp/pokered/gfx/font/font.png")
PORT = ROOT / "Source/images/title/font/font.png"
FONT = ROOT / "Source/game/gbFont.lua"
TITLE = ROOT / "Source/game/titleState.lua"
COL, ROW = 20, 13
FIT = 12
INDEX = 0xBA - 0x80


def tile_bits(path):
    image = Image.open(path).convert("L")
    sx, sy = (INDEX % 16) * 8, (INDEX // 16) * 8
    bits = []
    for y in range(8):
        bits.append(tuple(1 if image.getpixel((sx + x, sy + y)) < 128 else 0 for x in range(8)))
    return bits


def sample(bits, width, height):
    rows = []
    for y in range(height):
        source_y = (y * 8) // height
        rows.append(tuple(bits[source_y][(x * 8) // width] for x in range(width)))
    return tuple(rows)


def ink(rows):
    return [(x, y) for y, row in enumerate(rows) for x, bit in enumerate(row) if bit]


def continue_pixels(source, bits):
    """Pixels Continue actually stamps for é, from the drawFitString body."""
    body = source[source.index("function GbFont.drawFitString"):source.index("function GbFont.drawChar")]
    if 'char == "é" and size == nil' in body and "tileImage(sheetName, glyph)" in body:
        return sample(bits, COL, ROW)
    return sample(bits, FIT, FIT)


def save_crop(path, rows, scale=8):
    path.parent.mkdir(parents=True, exist_ok=True)
    height = len(rows)
    width = len(rows[0])
    image = Image.new("L", (width * scale, height * scale), 255)
    for y, row in enumerate(rows):
        for x, bit in enumerate(row):
            if bit:
                for dy in range(scale):
                    for dx in range(scale):
                        image.putpixel((x * scale + dx, y * scale + dy), 0)
    image.save(path)


class ContinueAcuteTests(unittest.TestCase):
    def test_continue_e_matches_pokered_tile_on_the_native_grid_after_the_note(self):
        pokered = tile_bits(POKERED)
        port = tile_bits(PORT)
        self.assertEqual(pokered, port, "port font.png tile $BA differs from pokered")
        native = sample(pokered, COL, ROW)
        fitted = sample(pokered, FIT, FIT)
        self.assertNotEqual(fitted, native)
        # The 12px accent is a 3px blob on the first two rows, detached from
        # the e. The native cell keeps the acute on the same rows as tile $BA.
        self.assertEqual(fitted[0], (0, 0, 0, 1, 1, 1, 0, 0, 0, 0, 0, 0))
        self.assertEqual(fitted[2][:3], (1, 1, 1))
        self.assertEqual(native[0][5:10], (1, 1, 1, 1, 1))
        self.assertGreater(len(ink(native)), 0)

        title = TITLE.read_text(encoding="utf-8")
        continue_draw = title[title.index('self.phase == "continue-info"'):]
        self.assertIn("GbFont.drawFitString(cell.label, spec.labelCol, spec.row)", continue_draw)
        self.assertIn("POKéDEX", (ROOT / "Source/game/titleIdle.lua").read_text(encoding="utf-8"))

        live = FONT.read_text(encoding="utf-8")
        live_pixels = continue_pixels(live, pokered)
        self.assertEqual(live_pixels, fitted)
        self.assertNotEqual(live_pixels, native)

        with tempfile.TemporaryDirectory() as directory:
            tree = Path(directory)
            destination = tree / "Source/game/gbFont.lua"
            destination.parent.mkdir(parents=True)
            destination.write_text(live, encoding="utf-8")
            subprocess.run(["git", "init", "-q"], cwd=tree, check=True)
            subprocess.run(["git", "add", "Source/game/gbFont.lua"], cwd=tree, check=True)
            applied = subprocess.run(["git", "apply", str(NOTE)], cwd=tree, check=False, capture_output=True, text=True)
            self.assertEqual(applied.returncode, 0, applied.stderr)
            patched = destination.read_text(encoding="utf-8")
        patched_pixels = continue_pixels(patched, pokered)
        self.assertEqual(patched_pixels, native)
        self.assertNotEqual(patched_pixels, fitted)
        crops = Path("/opt/cursor/artifacts/lane-g-credits-r2")
        save_crop(crops / "e-acute-before.png", fitted)
        save_crop(crops / "e-acute-after.png", native)
        # Side by side, 8x8 reference then the 12px blob then the native cell.
        reference = sample(pokered, 8, 8)
        sheet = Image.new("L", (8 * 8 + 16 + 12 * 8 + 16 + COL * 8, max(8, FIT, ROW) * 8), 255)
        def blit(rows, origin):
            for y, row in enumerate(rows):
                for x, bit in enumerate(row):
                    if bit:
                        for dy in range(8):
                            for dx in range(8):
                                sheet.putpixel((origin + x * 8 + dx, y * 8 + dy), 0)
        blit(reference, 0)
        blit(fitted, 8 * 8 + 16)
        blit(native, 8 * 8 + 16 + 12 * 8 + 16)
        sheet.save(crops / "e-acute-before-after.png")


if __name__ == "__main__":
    unittest.main()
