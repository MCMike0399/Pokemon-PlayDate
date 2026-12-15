import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import time
import unittest

ROOT = Path(__file__).resolve().parents[2]


def _smoke(home, *args, extra=None):
    env = os.environ.copy()
    env["HOME"] = str(home)
    if extra:
        env.update(extra)
    result = subprocess.run(
        ["bash", str(ROOT / "tools/cloud/smoke.sh"), *args],
        cwd=ROOT,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


def _parcel_dir(home):
    env = os.environ.copy()
    env["HOME"] = str(home)
    result = subprocess.run(
        ["bash", str(ROOT / "tools/cloud/smoke.sh"), "--parcel-dir"],
        cwd=ROOT,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
    path = Path(result.stdout.strip())
    if not path.is_dir():
        raise AssertionError("parcel dir missing: %s" % path)
    return path


class SmokeParcelConcurrencyTests(unittest.TestCase):
    def test_overlapping_runs_keep_both_bundles_and_the_published_directory(self):
        home = Path(tempfile.mkdtemp(prefix="smoke-parcel-"))
        self.addCleanup(shutil.rmtree, home, True)
        published = home / "Developer/Pokemon-PlayDate-env/parcel-bundle"
        published.mkdir(parents=True)
        sentinel = published / "sentinel"
        sentinel.write_text("keep")

        a_ready = threading.Event()
        release_a = threading.Event()
        errors = []
        paths = {}

        def run_a():
            try:
                path = _parcel_dir(home)
                marker = path / "a.marker"
                marker.write_text("a")
                paths["a"] = path
                a_ready.set()
                if not release_a.wait(10):
                    raise TimeoutError("run b did not finish")
                if not marker.is_file() or marker.read_text() != "a":
                    raise AssertionError("run a marker missing at %s" % path)
            except Exception as error:
                errors.append(error)
                a_ready.set()

        def run_b():
            try:
                if not a_ready.wait(10):
                    raise TimeoutError("run a did not write")
                path = _parcel_dir(home)
                (path / "b.marker").write_text("b")
                paths["b"] = path
                if not (path / "b.marker").is_file():
                    raise AssertionError("run b marker missing at %s" % path)
            except Exception as error:
                errors.append(error)
            finally:
                release_a.set()

        thread_a = threading.Thread(target=run_a)
        thread_b = threading.Thread(target=run_b)
        thread_a.start()
        thread_b.start()
        thread_a.join()
        thread_b.join()

        self.assertFalse(errors, errors)
        self.assertNotEqual(paths["a"], paths["b"])
        self.assertEqual((paths["a"] / "a.marker").read_text(), "a")
        self.assertEqual((paths["b"] / "b.marker").read_text(), "b")
        self.assertEqual(sentinel.read_text(), "keep")

    def test_overlapping_publishes_keep_both_bundles(self):
        home = Path(tempfile.mkdtemp(prefix="smoke-publish-"))
        self.addCleanup(shutil.rmtree, home, True)
        env_root = home / "Developer/Pokemon-PlayDate-env"
        env_root.mkdir(parents=True)
        count = 8
        barrier = threading.Barrier(count)
        errors = []

        def run(slot):
            try:
                path = env_root / ("built-%d" % slot)
                path.mkdir()
                (path / "marker").write_text(str(slot))
                barrier.wait(10)
                env = os.environ.copy()
                env["HOME"] = str(home)
                subprocess.run(
                    ["bash", str(ROOT / "tools/cloud/smoke.sh"), "--publish-parcel", str(path)],
                    cwd=ROOT,
                    env=env,
                    check=True,
                    capture_output=True,
                    text=True,
                )
            except Exception as error:
                errors.append(error)

        threads = [threading.Thread(target=run, args=(slot,)) for slot in range(count)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        self.assertFalse(errors, errors)
        for slot in range(count):
            marker = env_root / ("built-%d" % slot) / "marker"
            self.assertEqual(marker.read_text(), str(slot))
        link = env_root / "parcel-bundle"
        self.assertTrue(link.is_symlink())
        self.assertEqual((link / "marker").read_text(), link.resolve().name.removeprefix("built-"))

    def test_prune_keeps_five_newest_day_old_locked_and_published(self):
        home = Path(tempfile.mkdtemp(prefix="smoke-prune-"))
        self.addCleanup(shutil.rmtree, home, True)
        root = home / "Developer/Pokemon-PlayDate-env/parcel-runs"
        root.mkdir(parents=True)
        now = time.time()
        ancient = []
        for slot in range(4):
            path = root / ("parcel.old%d" % slot)
            path.mkdir()
            (path / "marker").write_text("old%d" % slot)
            stamp = now - 3 * 86400 + slot
            os.utime(path, (stamp, stamp))
            ancient.append(path)
        for slot in range(6):
            path = root / ("parcel.new%d" % slot)
            path.mkdir()
            (path / "marker").write_text("new%d" % slot)
            os.utime(path, (now, now))
        locked = ancient[0]
        (locked / "run.lock").write_text("")
        os.utime(locked, (now - 3 * 86400, now - 3 * 86400))
        holder = subprocess.Popen(
            ["flock", "-x", str(locked / "run.lock"), "sleep", "60"],
        )

        def _stop_holder():
            if holder.poll() is None:
                holder.kill()
            holder.wait()

        self.addCleanup(_stop_holder)
        deadline = time.time() + 2
        while time.time() < deadline:
            probe = subprocess.run(
                ["flock", "-n", str(locked / "run.lock"), "true"],
            )
            if probe.returncode != 0:
                break
            time.sleep(0.05)
        else:
            self.fail("lock was not held")
        published = ancient[1]
        (published / "bundle").mkdir()
        (published / "bundle/source-manifest.json").write_text("{}\n")
        os.utime(published, (now - 3 * 86400 + 1, now - 3 * 86400 + 1))
        link = home / "Developer/Pokemon-PlayDate-env/parcel-bundle"
        link.symlink_to(published / "bundle")

        _smoke(home, "--prune-parcels")

        self.assertTrue((locked / "marker").is_file())
        self.assertTrue((published / "marker").is_file())
        for slot in range(6):
            self.assertTrue((root / ("parcel.new%d" % slot) / "marker").is_file())
        self.assertFalse((ancient[2] / "marker").exists())
        self.assertFalse((ancient[3] / "marker").exists())

    def test_skip_when_source_and_bundle_match_last_pass(self):
        home = Path(tempfile.mkdtemp(prefix="smoke-skip-"))
        self.addCleanup(shutil.rmtree, home, True)
        source = home / "tree/Source"
        source.mkdir(parents=True)
        game = source / "game.lua"
        game.write_text("return 1\n")
        bundle = home / "main.pdz"
        bundle.write_bytes(b"bundle-v1")
        parcel = home / "Developer/Pokemon-PlayDate-env/parcel-bundle"
        parcel.mkdir(parents=True)
        (parcel / "source-manifest.json").write_text("{}\n")
        extra = {
            "SMOKE_SOURCE_ROOT": str(home / "tree"),
            "SMOKE_BUNDLE_FILE": str(bundle),
        }
        _smoke(home, "--write-stamp", extra=extra)
        self.assertEqual(_smoke(home, "--skip-decision", extra=extra), "skip")
        self.assertEqual(_smoke(home, "--force", "--skip-decision", extra=extra), "run")
        bundle.write_bytes(b"bundle-v2")
        self.assertEqual(_smoke(home, "--skip-decision", extra=extra), "run")
        bundle.write_bytes(b"bundle-v1")
        _smoke(home, "--write-stamp", extra=extra)
        game.write_text("return 2\n")
        self.assertEqual(_smoke(home, "--skip-decision", extra=extra), "run")
