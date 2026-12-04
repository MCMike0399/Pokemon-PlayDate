"""The save YES/NO frame stays on pokered's overlapping box.

pret/pokered af519899 SaveTheGame_YesOrNo is hlcoord 0, 7 with
lb bc, 8, 1. YES_NO_MENU is two_option_menu 4, 3, FALSE.
TextBoxBorder draws the right and bottom edges one tile past the
inner run, so the frame is columns 0-5 and rows 7-11.
PrintSaveScreenText places TIME at column 5 row 8, the right border.
textBox(0, 7, 4, 3) is that box. Covering the T is the faithful frame.
No skip.
"""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SAVE = ROOT / "Source/game/saveScreen.lua"
POKERED = Path("/tmp/pokered")


def function_body(text, name):
    lines = text.splitlines()
    start = None
    for index, line in enumerate(lines):
        if line.startswith(name + ":") or line.startswith(name + "::"):
            start = index + 1
            break
    if start is None:
        raise AssertionError("missing " + name)
    body = []
    for line in lines[start:]:
        if line and not line[0].isspace() and not line.startswith(";") and not line.startswith("."):
            break
        body.append(line)
    return body


def outer(col, row, inner_w, inner_h):
    return (col, row, col + inner_w + 1, row + inner_h + 1)


class SaveYesNoFrameTests(unittest.TestCase):
    def test_live_save_yes_no_frame_matches_pokered_outer_box(self):
        save = (POKERED / "engine/menus/save.asm").read_text()
        confirm = function_body(save, "SaveTheGame_YesOrNo")
        origin = None
        for line in confirm:
            stripped = line.strip()
            if stripped.startswith("hlcoord "):
                col, row = stripped.split("hlcoord ", 1)[1].split(";")[0].split(",")
                origin = (int(col.strip(), 0), int(row.strip(), 0))
                break
        strings = (POKERED / "data/yes_no_menu_strings.asm").read_text().splitlines()
        menu = next(line for line in strings if line.strip().startswith("two_option_menu "))
        width, height, blank = [part.strip() for part in menu.split("two_option_menu ", 1)[1].split(",")[:3]]
        self.assertEqual(origin, (0, 7))
        self.assertEqual((int(width, 0), int(height, 0), blank), (4, 3, "FALSE"))
        frame = outer(0, 7, 4, 3)
        self.assertEqual(frame, (0, 7, 5, 11))
        draw = SAVE.read_text().split("function SaveScreen.draw", 1)[1].split("\nfunction ", 1)[0]
        self.assertIn("TitleIdle.textBox(0, 7, 4, 3)", draw)
        self.assertIn('saveFitString("TIME", 5, 8)', draw)
        self.assertIn('saveFitString("YES", 2, 8)', draw)
        self.assertIn('saveFitString("NO", 2, 10)', draw)
        time_tile = (5, 8)
        self.assertTrue(frame[0] <= time_tile[0] <= frame[2] and frame[1] <= time_tile[1] <= frame[3])


if __name__ == "__main__":
    unittest.main()
