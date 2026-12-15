"""Recovery qualification for the two-slot save store.

Each cell names the slot that loads, the title menu and continue box the
player sees, and the bytes that must survive outside the damaged slot.
"""

import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCENARIOS = Path(__file__).resolve().parent / "save_recovery_scenarios"
SCRIPT = SCENARIOS / "qualify.lua"


def lua_bin():
    for name in ("lua5.4", "lua"):
        found = shutil.which(name)
        if found:
            return found
    raise AssertionError("lua5.4 is not on PATH")


def digest(path):
    if not path.is_file():
        return None
    return hashlib.sha256(path.read_bytes()).hexdigest()


class SaveRecoveryQualificationTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.lua = lua_bin()

    def tearDown(self):
        self._tmp.cleanup()

    def spec(self, name):
        return json.loads((SCENARIOS / name).read_text(encoding="utf-8"))

    def host(self, *args):
        proc = subprocess.run(
            [self.lua, str(SCRIPT), str(self.root), *args],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            self.fail(f"{args}\n{proc.stderr}\n{proc.stdout}")
        return json.loads(proc.stdout)

    def slot(self, role):
        return self.root / f"adventure.{role}.json"

    def hashes(self):
        return {role: digest(self.slot(role)) for role in ("a", "b", "candidate")}

    def assert_view(self, view, expected):
        for key, value in expected.items():
            self.assertEqual(view[key], value, key)

    def assert_fields(self, name, expected):
        continued = self.host("continue-session", name)
        self.assertTrue(continued["equal"], continued.get("field"))
        self.assertIsNone(continued["field"])
        session = continued["session"]
        for key, value in expected.items():
            self.assertEqual(session[key], value, key)
        return continued

    def test_newest_corrupt_continues_the_older_adventure(self):
        expected = self.spec("newest-corrupt.json")
        fixture = (ROOT / "tools/fixtures/lorelei-1337/adventure.a.json").read_bytes()
        seeded = self.host("seed-lorelei")
        self.assertTrue(seeded["ok"], seeded.get("reason"))
        self.assertEqual(seeded["slot"], "b")
        self.assertEqual(seeded["sequence"], 1338)
        self.assertEqual(seeded["money"], 277)
        self.assertEqual(self.slot("a").read_bytes(), fixture)
        before = self.hashes()
        self.host("corrupt", "b")
        continued = self.host("continue-lorelei")
        self.assertTrue(continued["equal"], continued.get("field"))
        self.assertIsNone(continued["field"])
        self.assertEqual(continued["session"], expected["session"])
        self.assertEqual(continued["stay"], expected["stay"])
        self.assertEqual(continued["fight"], expected["fight"])
        view = continued["view"]
        self.assert_view(view, expected["view"])
        self.assertEqual(view["files"]["a"]["state"], "valid")
        self.assertEqual(view["files"]["a"]["sequence"], 1337)
        self.assertEqual(view["files"]["b"]["state"], "corrupt")
        self.assertEqual(self.slot("a").read_bytes(), fixture)
        self.assertNotEqual(self.hashes()["b"], before["b"])
        refused = self.host("refuse-lorelei")
        self.assertFalse(refused["ok"])
        self.assertEqual(refused["reason"], "recovery-required")
        self.assertEqual(self.slot("a").read_bytes(), fixture)

    def test_both_corrupt_offers_new_game_and_keeps_the_damaged_bytes(self):
        expected = self.spec("both-corrupt.json")
        self.host("save", "older")
        self.host("save", "newer")
        self.host("corrupt", "a")
        self.host("corrupt", "b")
        damaged = {role: self.slot(role).read_bytes() for role in ("a", "b")}
        view = self.host("observe")
        self.assert_view(view, expected["damaged"])
        self.assertNotIn("CONTINUE", view["menu"])
        refused = self.host("save", "fresh")
        self.assertFalse(refused["ok"])
        self.assertEqual(refused["reason"], "recovery-required")
        self.assertEqual(self.slot("a").read_bytes(), damaged["a"])
        self.assertEqual(self.slot("b").read_bytes(), damaged["b"])
        started = self.host("new-game", "fresh")
        self.assertTrue(started["snapshotUnchanged"])
        self.assertTrue(started["ok"])
        self.assertEqual(started["reason"], "published")
        self.assert_view(started["view"], expected["afterNewGame"])
        archive = self.root
        self.assertEqual((archive / "adventure-archive-1.a.json").read_bytes(), damaged["a"])
        self.assertEqual((archive / "adventure-archive-1.b.json").read_bytes(), damaged["b"])
        self.assertEqual(self.slot("b").read_bytes(), damaged["b"])
        self.assertNotEqual(self.slot("a").read_bytes(), damaged["a"])
        self.assert_fields("fresh", expected["session"])

    def test_interrupted_write_kills_the_writer_and_keeps_the_prior_slot(self):
        expected = self.spec("interrupted-write.json")["view"]
        proc = subprocess.Popen(
            [self.lua, str(SCRIPT), str(self.root), "seed-and-stall"],
            cwd=ROOT,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            marker = self.root / "MIDWRITE"
            deadline = time.time() + 15
            while time.time() < deadline and not marker.exists():
                if proc.poll() is not None:
                    self.fail(f"writer exited {proc.returncode} before the write: {proc.stderr.read()}")
                time.sleep(0.05)
            self.assertTrue(marker.is_file(), "writer never entered the candidate write")
            full, partial, writer = marker.read_text().split()
            self.assertEqual(int(writer), proc.pid)
            candidate = self.slot("candidate").read_bytes()
            self.assertEqual(len(candidate), int(partial))
            self.assertLess(len(candidate), int(full))
            self.assertGreater(len(candidate), 0)
            published = self.hashes()
            os.kill(proc.pid, signal.SIGKILL)
            code = proc.wait(timeout=5)
            self.assertEqual(code, -signal.SIGKILL)
            self.assertEqual(self.hashes()["a"], published["a"])
            self.assertEqual(self.hashes()["b"], published["b"])
            self.assertEqual(self.slot("candidate").read_bytes(), candidate)
            view = self.host("observe")
            self.assertNotEqual(view["pid"], proc.pid)
            self.assert_view(view, expected)
            self.assertEqual(view["files"]["a"]["state"], "valid")
            self.assertEqual(view["files"]["a"]["sequence"], 1)
            self.assertEqual(view["files"]["b"]["state"], "valid")
            self.assertEqual(view["files"]["b"]["sequence"], 2)
            self.assertEqual(view["files"]["candidate"]["state"], "corrupt")
            self.assertNotEqual(view["adventureId"], "interrupted")
            self.assert_fields("newer", self.spec("interrupted-write.json")["session"])
        finally:
            if proc.poll() is None:
                os.kill(proc.pid, signal.SIGKILL)
                proc.wait(timeout=5)
            proc.stderr.close()

    def test_archive_restore_returns_the_backed_up_adventure(self):
        expected = self.spec("archive-recovery.json")
        self.host("save", "older")
        original = self.slot("a").read_bytes()
        started = self.host("new-game", "fresh")
        self.assertTrue(started["snapshotUnchanged"])
        self.assertTrue(started["ok"])
        archived = (self.root / "adventure-archive-1.a.json").read_bytes()
        self.assertEqual(archived, original)
        self.host("corrupt", "a")
        damaged = self.host("observe")
        self.assert_view(damaged, expected["damaged"])
        self.assertNotIn("CONTINUE", damaged["menu"])
        restored = self.host("recover", "backup-published")
        self.assertTrue(restored["ok"])
        self.assertEqual(restored["reason"], "published")
        self.assert_view(restored["view"], expected["restored"])
        self.assertEqual((self.root / "adventure-archive-1.a.json").read_bytes(), archived)
        self.assertNotEqual(restored["pid"], damaged["pid"])
        self.assert_fields("older", expected["session"])

    def test_new_game_archives_the_prior_adventure_before_replacement(self):
        expected = self.spec("safe-new-game.json")
        self.host("save", "older")
        original = self.slot("a").read_bytes()
        started = self.host("new-game", "fresh")
        self.assertTrue(started["snapshotUnchanged"])
        self.assertTrue(started["ok"])
        self.assert_view(started["view"], expected["afterSave"])
        self.assert_fields("fresh", expected["fresh"])
        self.assertEqual(started["view"]["prompts"]["newGame"], expected["newGamePrompt"])
        self.assertEqual(started["view"]["prompts"]["recovery"], expected["recoveryPrompt"])
        self.assertEqual(started["view"]["prompts"]["recovered"], expected["recoveredMessage"])
        archived = (self.root / "adventure-archive-1.a.json").read_bytes()
        self.assertEqual(archived, original)
        self.assertNotEqual(self.slot("a").read_bytes(), original)
        restored = self.host("recover", "backup-published")
        self.assertTrue(restored["ok"])
        self.assert_view(restored["view"], expected["afterRestore"])
        self.assert_fields("older", expected["older"])
        self.assertEqual((self.root / "adventure-archive-1.a.json").read_bytes(), archived)

    def pokedex(self):
        text = (ROOT / "Source/data/pokedexData.lua").read_text(encoding="utf-8")
        return re.findall(r'species = "([^"]+)", name = "([^"]*)"', text)

    def test_full_pc_and_hall_rematch_survive_restart_and_newest_corruption(self):
        expected = self.spec("full-pc-hall.json")
        saved = self.host("save-session", "full")
        self.assertTrue(saved["ok"], saved.get("reason"))
        self.assertEqual(saved["slot"], "a")
        loaded = self.host("observe-session")
        self.assertNotEqual(loaded["pid"], saved["pid"])
        self.assert_view(loaded, expected["identity"])
        self.assertEqual(loaded["menu"], expected["cleanMenu"])
        self.assertEqual(loaded["slot"], "a")
        self.assertEqual(loaded["reason"], "published")
        kept = self.slot("a").read_bytes()
        scratch = self.host("save-session", "scratch")
        self.assertTrue(scratch["ok"], scratch.get("reason"))
        self.assertEqual(scratch["slot"], "b")
        self.assertNotEqual(scratch["pid"], loaded["pid"])
        newest = self.host("observe-session")
        self.assertEqual(newest["adventureId"], "scratch")
        self.assertEqual(newest["storageCount"], 0)
        self.assertEqual(newest["hallTeamCount"], 0)
        self.host("corrupt", "b")
        survived = self.host("continue-session")
        self.assertNotEqual(survived["pid"], scratch["pid"])
        self.assertTrue(survived["equal"], survived.get("field"))
        self.assertIsNone(survived["field"])
        session = survived["session"]
        stored = session.pop("stored")
        self.assertEqual(session, expected["session"])
        dex = self.pokedex()
        self.assertEqual(len(dex), session["ownedCount"])
        self.assertEqual(len(stored), 240)
        for index, mon in enumerate(stored):
            species, name = dex[index % len(dex)]
            self.assertEqual(mon["species"], species)
            self.assertEqual(mon["name"], name)
            self.assertEqual(mon["level"], (index % 100) + 1)
        view = survived["view"]
        self.assert_view(view, expected["identity"])
        self.assertEqual(view["menu"], expected["damagedMenu"])
        self.assertEqual(view["slot"], "a")
        self.assertEqual(view["reason"], "recovered-published")
        self.assertEqual(view["files"]["b"]["state"], "corrupt")
        self.assertEqual(self.slot("a").read_bytes(), kept)
        self.assertNotEqual(view["adventureId"], "scratch")
