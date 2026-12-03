#!/usr/bin/env python3
"""The forget list still asks "Forget X and learn Y?" and skips Poof.

pret/pokered af519899 engine/pokemon/learn_move.asm writes the move when
the list returns it. data/text/text_4.asm then prints _OneTwoAndText
("1, 2 and..."), _PoofText (" Poof!") on that same line, _ForgotAndText
("<MON> forgot" / "<OLD>!" then "And...") and _LearnedMove1Text
("<MON> learned" / "<NEW>!"). There is no "Forget X and learn Y?" page.

This fails on the live LearningState, which still sets that prompt and
then only the forgot and learned rows. The note is
tools/notes/lane-e-learn-forget-sequence.patch. Landing it edits Source,
so E regenerates docs/validation/coverage-current.json. MallocPoolSize
stays 16645684. No skip.
"""

import subprocess
import tarfile
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "Source/game/learningState.lua"
NOTE = ROOT / "tools/notes/lane-e-learn-forget-sequence.patch"
POKERED = Path("/tmp/pokered")


def replacement(text):
    return text.split("function LearningState:showReplacement", 1)[1].split(
        "\nfunction ", 1)[0]


def patched_source():
    with tempfile.TemporaryDirectory(prefix="lane-e-learn-sequence-") as directory:
        dest = Path(directory)
        archive = dest / "head.tar"
        subprocess.run(["git", "archive", "HEAD", "-o", str(archive)], cwd=ROOT, check=True)
        with tarfile.open(archive) as bundle:
            bundle.extractall(dest, filter="data")
        subprocess.run(["git", "apply", str(NOTE)], cwd=dest, check=True)
        return (dest / "Source/game/learningState.lua").read_text(encoding="utf-8")


class LearnForgetSequenceTests(unittest.TestCase):
    def test_pokered_poofs_then_forgot_and_learned(self):
        text = (POKERED / "data/text/text_4.asm").read_text(encoding="utf-8")
        one = text.split("_OneTwoAndText::", 1)[1].split("_PoofText::", 1)[0]
        poof = text.split("_PoofText::", 1)[1].split("_ForgotAndText::", 1)[0]
        forgot = text.split("_ForgotAndText::", 1)[1].split("_HMCantDeleteText::", 1)[0]
        learned = text.split("_LearnedMove1Text::", 1)[1].split("_WhichMoveToForgetText::", 1)[0]
        self.assertIn('text "1, 2 and...@"', one)
        self.assertIn('text " Poof!@"', poof)
        self.assertIn('text " forgot"', forgot)
        self.assertIn('para "And..."', forgot)
        self.assertIn('text " learned"', learned)
        asm = (POKERED / "engine/pokemon/learn_move.asm").read_text(encoding="utf-8")
        learned = asm.split("call GetMoveName", 1)[1].split(".next", 1)[0]
        self.assertIn("OneTwoAndText", learned)
        self.assertIn("PrintText", learned)
        self.assertNotIn("Forget", learned)
        note = NOTE.read_text(encoding="utf-8")
        self.assertNotIn("MallocPoolSize", note)
        self.assertIn("1, 2 and... Poof!", note)

    def test_live_list_still_asks_forget_and_learn(self):
        text = SOURCE.read_text(encoding="utf-8")
        body = replacement(text)
        missing = [
            '{ text = "1, 2 and...", ending = "done" }',
            '{ text = "1, 2 and... Poof!", ending = "done" }',
            '{ text = "And...", ending = "prompt" }',
        ]
        absent = [item for item in missing if item not in body]
        self.assertEqual(absent, [], "forget sequence still misses " + ", ".join(absent))
        self.assertNotIn("showConfirmation", body)
        self.assertNotIn('Forget "', text)

    def test_note_writes_the_move_and_says_poof(self):
        text = patched_source()
        body = replacement(text)
        self.assertIn('{ text = "1, 2 and...", ending = "done" }', body)
        self.assertIn('{ text = "1, 2 and... Poof!", ending = "done" }', body)
        self.assertIn('{ text = "And...", ending = "prompt" }', body)
        self.assertIn('forgot\\n"', body)
        self.assertIn('learned\\n"', body)
        self.assertNotIn("showConfirmation", text)
        self.assertNotIn('Forget "', text)


if __name__ == "__main__":
    unittest.main()
