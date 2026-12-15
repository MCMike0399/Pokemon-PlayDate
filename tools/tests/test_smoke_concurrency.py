import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import unittest

ROOT = Path(__file__).resolve().parents[2]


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
