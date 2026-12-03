#!/usr/bin/env python3
"""Learn and forget boxes are still the system-font battle box.

pret/pokered af519899 engine/pokemon/learn_move.asm and data/text/text_4.asm
print into MESSAGE_BOX (data/text_boxes.asm: hlcoord 0, 12 through 19, 17).
Text sits at column 1, rows 14 and 16. cont and para place ▼ at 18, 16.
The last TryingToLearn page, WhichMoveToForgetText and AbandonLearningText
are done, so they have no ▼.

TryingToLearn opens YES/NO at hlcoord 14, 7 with two_option_menu 4, 3.
The cursor is column 15, YES row 8, NO row 10. The forget list is
hlcoord 4, 7, b=4, c=14. Names start at column 6, row 8, one row apart,
with the cursor at column 5. FormatMovesString copies the name only.

This fails on the live LearningState, which fills y=180 and draws
menu:draw(300, 184, 92, 52) and menu:draw(80, 84, 308, 88). The note is
tools/notes/lane-e-learn-forget-boxes.patch. Landing it edits Source, so
E regenerates docs/validation/coverage-current.json. MallocPoolSize stays
16645684. No skip.
"""

import subprocess
import tarfile
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "Source/game/learningState.lua"
NOTE = ROOT / "tools/notes/lane-e-learn-forget-boxes.patch"
POKERED = Path("/tmp/pokered")


def draw_body(text):
    return text.split("function LearningState:draw()", 1)[1].split("\nfunction ", 1)[0]


def patched_source():
    with tempfile.TemporaryDirectory(prefix="lane-e-learn-boxes-") as directory:
        dest = Path(directory)
        archive = dest / "head.tar"
        subprocess.run(["git", "archive", "HEAD", "-o", str(archive)], cwd=ROOT, check=True)
        with tarfile.open(archive) as bundle:
            bundle.extractall(dest, filter="data")
        subprocess.run(["git", "apply", str(NOTE)], cwd=dest, check=True)
        return (dest / "Source/game/learningState.lua").read_text(encoding="utf-8")


class LearnForgetBoxTests(unittest.TestCase):
    def test_pokered_places_the_message_box_yes_no_and_name_list(self):
        asm = (POKERED / "engine/pokemon/learn_move.asm").read_text(encoding="utf-8")
        trying = asm.split("TryingToLearn:", 1)[1].split("AbandonLearning:", 1)[0]
        self.assertIn("hlcoord 14, 7", trying)
        self.assertIn("lb bc, 8, 15", trying)
        self.assertIn("hlcoord 4, 7", trying)
        self.assertIn("ld b, 4", trying)
        self.assertIn("ld c, 14", trying)
        self.assertIn("hlcoord 6, 8", trying)
        self.assertIn("ld a, 8", trying)
        self.assertIn("ld a, 5", trying)
        boxes = (POKERED / "data/text_boxes.asm").read_text(encoding="utf-8")
        self.assertIn("db MESSAGE_BOX,       0, 12, 19, 17", boxes)
        text = (POKERED / "data/text/text_4.asm").read_text(encoding="utf-8")
        trying_text = text.split("_TryingToLearnText::", 1)[1].split("_OneTwoAndText::", 1)[0]
        self.assertIn('line "trying to learn"', trying_text)
        self.assertIn("cont", trying_text)
        self.assertIn("\tdone", trying_text)
        moves = (POKERED / "engine/battle/misc.asm").read_text(encoding="utf-8")
        formatted = moves.split("FormatMovesString:", 1)[1].split("\n\n", 1)[0]
        self.assertIn("ld a, '<NEXT>'", formatted)
        self.assertNotIn("PP", formatted)
        note = NOTE.read_text(encoding="utf-8")
        self.assertNotIn("MallocPoolSize", note)

    def test_live_learn_box_is_the_system_font_battle_box(self):
        text = SOURCE.read_text(encoding="utf-8")
        draw = draw_body(text)
        missing = [
            "GbFont.drawBox(TitleIdle.textBox(0, 12, 18, 4))",
            "NamingScreen.yesNoBox()",
            "GbFont.drawBox(TitleIdle.textBox(4, 7, 14, 4))",
            'askEndings = { "cont", "para", "cont", "para", "cont", "done" }',
            'ending = "cont"',
        ]
        absent = [item for item in missing if item not in text]
        self.assertEqual(absent, [], "learn box still misses " + ", ".join(absent))
        self.assertNotIn("self.menu:draw(300, 184, 92, 52)", draw)
        self.assertNotIn("self.menu:draw(80, 84, 308, 88)", draw)
        self.assertNotIn("gfx.fillRect(0, boxY, 400, boxH)", text)
        listed = text.split("function LearningState:drawMoveList()", 1)
        self.assertEqual(len(listed), 2, "drawMoveList is missing")
        body = listed[1].split("\nfunction ", 1)[0]
        self.assertIn("GbFont.drawString(moveData[key].name, 6, row)", body)
        self.assertNotIn("maxPP", body)

    def test_note_draws_the_pokered_boxes(self):
        text = patched_source()
        draw = draw_body(text)
        self.assertIn("GbFont.drawBox(TitleIdle.textBox(0, 12, 18, 4))", text)
        self.assertIn("NamingScreen.yesNoBox()", text)
        self.assertIn("GbFont.drawBox(TitleIdle.textBox(4, 7, 14, 4))", text)
        self.assertIn('askEndings = { "cont", "para", "cont", "para", "cont", "done" }', text)
        self.assertNotIn("self.menu:draw(300, 184, 92, 52)", draw)
        self.assertNotIn("self.menu:draw(80, 84, 308, 88)", draw)
        self.assertNotIn("gfx.fillRect(0, boxY, 400, boxH)", text)
        listed = text.split("function LearningState:drawMoveList()", 1)[1].split("\nfunction ", 1)[0]
        self.assertIn("GbFont.drawString(moveData[key].name, 6, row)", listed)
        self.assertNotIn("maxPP", listed)


if __name__ == "__main__":
    unittest.main()
