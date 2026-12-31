"""Host checks for the capped container launcher.

No container is started. The launcher is fed a fake docker, a private lock,
and a fake process list.
"""
import contextlib
import fcntl
import io
import json
import os
import signal
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

from tools.harness import sim_container


class _Stream:
    def poll(self):
        return 0

    def terminate(self):
        pass

    def kill(self):
        pass

    def wait(self, timeout=None):
        return 0


class FakeDocker:
    def __init__(self, memory=None, swap=None, oom=False, wait_code=0, rows=None,
                 fail_create=False, fail_start=False, fail_ps=False, on_create=None,
                 on_wait=None, block_wait=False):
        self.memory = sim_container.MEMORY_BYTES if memory is None else memory
        self.swap = sim_container.MEMORY_BYTES if swap is None else swap
        self.oom = oom
        self.wait_code = wait_code
        self.rows = rows or []
        self.fail_create = fail_create
        self.fail_start = fail_start
        self.fail_ps = fail_ps
        self.on_create = on_create
        self.on_wait = on_wait
        self.block_wait = block_wait
        self.calls = []
        self.stopped = threading.Event()

    def __call__(self, args, stream=False):
        self.calls.append(list(args))
        if stream:
            return _Stream()
        op = args[0]
        if op == "ps":
            if self.fail_ps:
                return sim_container.CommandResult(1, "", "daemon down")
            body = "".join(json.dumps(row) + "\n" for row in self.rows)
            return sim_container.CommandResult(0, body)
        if op == "create":
            if self.on_create:
                self.on_create()
            if self.fail_create:
                return sim_container.CommandResult(1, "", "denied")
            return sim_container.CommandResult(0, "id\n")
        if op == "start":
            if self.fail_start:
                return sim_container.CommandResult(1, "", "start refused")
            return sim_container.CommandResult(0, "")
        if op == "inspect":
            running = "false" if self.stopped.is_set() else "true"
            flag = "true" if self.oom else "false"
            text = "%d %d %s 0 %s\n" % (self.memory, self.swap, flag, running)
            return sim_container.CommandResult(0, text)
        if op == "exec":
            return sim_container.CommandResult(0, "")
        if op == "wait":
            if self.on_wait:
                self.on_wait()
            if self.block_wait and not self.stopped.wait(5):
                raise AssertionError("container was not stopped")
            return sim_container.CommandResult(0, "%d\n" % self.wait_code)
        if op == "stop":
            self.stopped.set()
            return sim_container.CommandResult(0, "")
        if op == "rm":
            return sim_container.CommandResult(0, "")
        raise AssertionError("unexpected docker %s" % op)


class SimContainerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.lock_path = str(root / "heavy.lock")
        self.meminfo = str(root / "meminfo")
        self.proc = str(root / "proc")
        self.home = str(root / "home")
        self.cwd = str(root / "work")
        self.sdk = str(root / "sdk")
        Path(self.proc).mkdir()
        Path(self.home).mkdir()
        Path(self.cwd).mkdir()
        Path(self.sdk, "bin").mkdir(parents=True)
        self.slice = str(root / "agent-containers.slice")
        self.write_slice(16 * 1024 ** 3, 1024 ** 3)
        binary = Path(self.sdk) / "bin" / sim_container.SIMULATOR_BIN_NAME
        binary.write_text("", encoding="utf-8")
        self.env = {
            "HOME": self.home,
            "PLAYDATE_SIM_HOME": str(root / "sim-home"),
            "PLAYDATE_SDK_PATH": self.sdk,
            "SIM_DISPLAY": ":100",
            "PLAYDATE_SIM_IMAGE": "m1-playdate-sim:local",
        }
        self.write_mem(20 * 1024 * 1024)

    def write_mem(self, kib):
        Path(self.meminfo).write_text("MemAvailable: %d kB\n" % kib, encoding="utf-8")

    def write_slice(self, maximum, current):
        root = Path(self.slice)
        root.mkdir(parents=True, exist_ok=True)
        (root / "memory.max").write_text("%d\n" % maximum, encoding="utf-8")
        (root / "memory.current").write_text("%d\n" % current, encoding="utf-8")

    def launch(self, docker, argv=None):
        if argv is None:
            argv = ["--", "/bin/sleep", "5"]
        err = io.StringIO()
        code = sim_container.run(
            argv, docker=docker, lock_path=self.lock_path, meminfo_path=self.meminfo,
            proc_root=self.proc, environ=self.env, cwd=self.cwd, stderr=err,
            slice_path=self.slice)
        return code, err.getvalue()

    def lock_is_free(self):
        self.assertTrue(os.path.isfile(self.lock_path))
        fd = os.open(self.lock_path, os.O_RDWR)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            fcntl.flock(fd, fcntl.LOCK_UN)
            return True
        except BlockingIOError:
            return False
        finally:
            os.close(fd)

    def created_name(self, docker):
        create = next(call for call in docker.calls if call[0] == "create")
        return create[create.index("--name") + 1]

    def assert_only_our_container_was_stopped(self, docker):
        name = self.created_name(docker)
        self.assertRegex(name, r"^playdate-sim-\d+-[0-9a-f]{8}$")
        touched = [call for call in docker.calls if call[0] in {"stop", "rm", "kill"}]
        self.assertTrue(any(call[0] == "rm" and call[-1] == name for call in touched))
        for call in touched:
            self.assertEqual(call[-1], name)
        return name

    def test_create_pins_twelve_gigabytes_without_auto_remove(self):
        self.assertEqual(sim_container.MEMORY_BYTES, 12 * 1024 ** 3)
        self.assertEqual(sim_container.MEMORY_BYTES, 12884901888)
        self.assertEqual(sim_container.MIN_AVAILABLE_KIB, 6 * 1024 * 1024)
        self.assertEqual(sim_container.HOST_STOP_KIB, 2 * 1024 * 1024)
        docker = FakeDocker()
        code, err = self.launch(docker)
        self.assertEqual(code, 0)
        create = next(call for call in docker.calls if call[0] == "create")
        image_at = create.index("m1-playdate-sim:local")
        self.assertEqual(create[create.index("--memory") + 1], "12g")
        self.assertEqual(create[create.index("--memory-swap") + 1], "12g")
        self.assertEqual(create.count("--memory"), 1)
        self.assertEqual(create.count("--memory-swap"), 1)
        self.assertNotIn("--rm", create)
        self.assertLess(create.index("--memory"), image_at)
        self.assertLess(create.index("--memory-swap"), image_at)
        self.assertEqual(create[-2:], ["/bin/sleep", "5"])
        self.assertIn("sim-container-go", create[create.index("-c") + 1])
        self.assertLess(image_at, create.index("-c"))
        self.assertLess(create.index("-c"), create.index("/bin/sleep"))
        ops = [call[0] for call in docker.calls]
        self.assertEqual(ops, [
            "ps", "create", "start", "inspect", "logs", "exec", "wait", "inspect", "stop", "rm"])
        self.assertLess(ops.index("start"), ops.index("inspect"))
        self.assertLess(ops.index("inspect"), ops.index("exec"))
        released = next(call for call in docker.calls if call[0] == "exec")
        self.assertEqual(released[-2:], ["touch", "/tmp/sim-container-go"])
        self.assertIn("memory=12884901888", err)
        self.assertIn("memory_swap=12884901888", err)
        self.assert_only_our_container_was_stopped(docker)
        self.assertTrue(self.lock_is_free())

    def test_cli_rejects_memory_lock_and_remove_options(self):
        for argv in (["--memory", "0"], ["--memory-swap", "0"], ["--lock", self.lock_path], ["--rm"]):
            with self.subTest(argv=argv):
                with self.assertRaises(SystemExit):
                    with contextlib.redirect_stderr(io.StringIO()):
                        sim_container.parse_args(argv)
        with self.assertRaises(SystemExit):
            with contextlib.redirect_stderr(io.StringIO()):
                sim_container.parse_args(["--timeout", "-1"])

    def test_default_argv_uses_the_sdk_binary(self):
        docker = FakeDocker()
        code, _err = self.launch(docker, [])
        self.assertEqual(code, 0)
        create = next(call for call in docker.calls if call[0] == "create")
        self.assertEqual(create[-4], "/usr/bin/stdbuf")
        self.assertEqual(create[-3:-1], ["-o0", "-e0"])
        self.assertTrue(create[-1].endswith("/bin/" + sim_container.SIMULATOR_BIN_NAME))
        self.assertEqual(create[create.index("--memory") + 1], "12g")
        self.assertNotIn("--rm", create)

    def test_wrong_live_limit_stops_before_the_payload(self):
        cases = (
            (sim_container.MEMORY_BYTES, -1),
            (sim_container.MEMORY_BYTES - 1, sim_container.MEMORY_BYTES),
        )
        for memory, swap in cases:
            with self.subTest(memory=memory, swap=swap):
                docker = FakeDocker(memory=memory, swap=swap)
                code, err = self.launch(docker)
                self.assertEqual(code, sim_container.EXIT_LIMIT)
                self.assertNotIn("exec", [call[0] for call in docker.calls])
                self.assertIn("SIMULATOR_LIMIT", err)
                self.assertIn("memory=%d" % memory, err)
                self.assertIn("memory_swap=%d" % swap, err)
                self.assertIn("expected=12884901888", err)
                self.assert_only_our_container_was_stopped(docker)
                self.assertTrue(self.lock_is_free())

    def test_a_running_container_is_reported_and_not_removed(self):
        rows = [
            {"ID": "pdc1", "Names": "compiler", "Image": "playdate-pdc:latest", "Command": "pdc"},
            {"ID": "sdk1", "Names": "harness-44-sdk", "Image": "ubuntu:24.04", "Command": "/bin/bash"},
            {"ID": "sim1", "Names": "already-up", "Image": "m1-playdate-sim:local", "Command": "/bin/sleep"},
            {"ID": "sim2", "Names": "host-binary", "Image": "ubuntu:24.04",
             "Command": sim_container.SIMULATOR_BIN_NAME},
        ]
        docker = FakeDocker(rows=rows)
        code, err = self.launch(docker)
        self.assertEqual(code, sim_container.EXIT_BUSY)
        self.assertEqual([call[0] for call in docker.calls], ["ps"])
        self.assertIn("already-up", err)
        self.assertIn("sim1", err)
        self.assertIn("host-binary", err)
        self.assertIn("SIMULATOR_BUSY container", err)
        self.assertNotIn("compiler", err)
        self.assertNotIn("harness-44-sdk", err)
        self.assertNotIn("kill", err)
        self.assertTrue(self.lock_is_free())

    def test_a_running_process_is_reported_and_not_signaled(self):
        binary = sim_container.SIMULATOR_BIN_NAME
        self.write_proc(4321, ["/usr/bin/" + binary, "--leave-this-process"])
        self.write_proc(4322, ["python3", "tools/harness/sim_container.py", "--", "/opt/" + binary])
        docker = FakeDocker()
        code, err = self.launch(docker)
        self.assertEqual(code, sim_container.EXIT_BUSY)
        self.assertEqual([call[0] for call in docker.calls], ["ps"])
        self.assertIn("pid=4321", err)
        self.assertIn("leave-this-process", err)
        self.assertNotIn("pid=4322", err)
        self.assertNotIn("stop", [call[0] for call in docker.calls])
        self.assertTrue(self.lock_is_free())

    def write_proc(self, pid, args):
        slot = Path(self.proc) / str(pid)
        slot.mkdir(exist_ok=True)
        (slot / "cmdline").write_bytes(b"\0".join(arg.encode() for arg in args) + b"\0")

    def write_status(self, pid, ppid):
        slot = Path(self.proc) / str(pid)
        slot.mkdir(exist_ok=True)
        (slot / "status").write_text("Name: test\nPPid: %d\n" % ppid, encoding="utf-8")

    def test_docker_ps_failure_starts_nothing(self):
        docker = FakeDocker(fail_ps=True)
        code, err = self.launch(docker)
        self.assertEqual(code, sim_container.EXIT_BUSY)
        self.assertEqual([call[0] for call in docker.calls], ["ps"])
        self.assertIn("daemon down", err)
        self.assertTrue(self.lock_is_free())

    def test_six_gigabytes_is_the_minimum_available(self):
        self.write_mem(sim_container.MIN_AVAILABLE_KIB - 1)
        docker = FakeDocker()
        code, err = self.launch(docker)
        self.assertEqual(code, sim_container.EXIT_MEMORY)
        self.assertEqual([call[0] for call in docker.calls], ["ps"])
        self.assertIn("SIMULATOR_MEMORY", err)
        self.assertIn("available_kib=%d" % (sim_container.MIN_AVAILABLE_KIB - 1), err)
        self.assertIn("required_kib=%d" % sim_container.MIN_AVAILABLE_KIB, err)
        self.assertIn("slice_headroom=", err)
        self.assertTrue(self.lock_is_free())

        self.write_mem(sim_container.MIN_AVAILABLE_KIB)
        docker = FakeDocker()
        code, err = self.launch(docker)
        self.assertEqual(code, 0, err)
        self.assertNotIn("SIMULATOR_MEMORY", err)
        self.assertIn("available_kib=%d" % sim_container.MIN_AVAILABLE_KIB, err)
        self.assertIn("required_kib=%d" % sim_container.MIN_AVAILABLE_KIB, err)
        self.assertIn("slice_max=", err)
        self.assertIn("slice_headroom=", err)
        self.assertIn("required_headroom=%d" % sim_container.SLICE_HEADROOM_BYTES, err)
        self.assertIn("create", [call[0] for call in docker.calls])

    def test_oom_killed_is_its_own_failure(self):
        docker = FakeDocker(oom=True, wait_code=137)
        code, err = self.launch(docker)
        self.assertEqual(code, sim_container.EXIT_OOM)
        self.assertIn("SIMULATOR_OOM", err)
        self.assertIn("OOMKilled=true", err)
        self.assertNotIn("SIMULATOR_TIMEOUT", err)
        self.assertIn("exec", [call[0] for call in docker.calls])
        self.assert_only_our_container_was_stopped(docker)

    def test_exit_137_without_our_stop_is_an_oom_failure(self):
        docker = FakeDocker(oom=False, wait_code=137)
        code, err = self.launch(docker)
        self.assertEqual(code, sim_container.EXIT_OOM)
        self.assertIn("SIMULATOR_OOM", err)
        self.assertIn("exit=137", err)
        self.assertNotIn("SIMULATOR_TIMEOUT", err)
        self.assert_only_our_container_was_stopped(docker)

    def test_payload_exit_code_is_preserved(self):
        docker = FakeDocker(wait_code=2)
        code, err = self.launch(docker)
        self.assertEqual(code, 2)
        self.assertNotIn("SIMULATOR_OOM", err)
        self.assertNotIn("SIMULATOR_TIMEOUT", err)
        self.assertNotIn("SIMULATOR_LIMIT", err)

    def test_timeout_removes_only_our_container(self):
        docker = FakeDocker(wait_code=137, block_wait=True)
        code, err = self.launch(docker, ["--timeout", "0.2", "--", "/bin/sleep", "30"])
        self.assertEqual(code, sim_container.EXIT_TIMEOUT, err)
        self.assertIn("SIMULATOR_TIMEOUT", err)
        self.assertNotIn("SIMULATOR_OOM", err)
        self.assertIn("exec", [call[0] for call in docker.calls])
        self.assert_only_our_container_was_stopped(docker)
        self.assertTrue(self.lock_is_free())

    def test_signal_stop_is_not_an_oom_failure(self):
        docker = FakeDocker(wait_code=137)

        def on_wait():
            signal.getsignal(signal.SIGTERM)(signal.SIGTERM, None)

        docker.on_wait = on_wait
        code, err = self.launch(docker)
        self.assertEqual(code, 128 + signal.SIGTERM, err)
        self.assertIn("SIMULATOR_SIGNAL", err)
        self.assertNotIn("SIMULATOR_OOM", err)
        self.assertIn("exec", [call[0] for call in docker.calls])
        self.assert_only_our_container_was_stopped(docker)
        self.assertTrue(self.lock_is_free())

    def test_lock_is_held_during_create_and_released_after(self):
        seen = []
        docker = FakeDocker()

        def on_create():
            seen.append(self.lock_is_free())

        docker.on_create = on_create
        code, err = self.launch(docker)
        self.assertEqual(code, 0, err)
        self.assertEqual(seen, [False])
        self.assertTrue(os.path.isfile(self.lock_path))
        self.assertTrue(self.lock_is_free())

    def test_create_failure_does_not_remove_anything(self):
        docker = FakeDocker(fail_create=True)
        code, err = self.launch(docker)
        self.assertEqual(code, sim_container.EXIT_LIMIT)
        self.assertIn("denied", err)
        self.assertNotIn("stop", [call[0] for call in docker.calls])
        self.assertNotIn("rm", [call[0] for call in docker.calls])
        self.assertNotIn("kill", [call[0] for call in docker.calls])
        self.assertTrue(self.lock_is_free())

    def test_start_failure_removes_only_the_created_container(self):
        docker = FakeDocker(fail_start=True)
        code, err = self.launch(docker)
        self.assertEqual(code, sim_container.EXIT_LIMIT)
        self.assertIn("start refused", err)
        self.assertNotIn("exec", [call[0] for call in docker.calls])
        self.assert_only_our_container_was_stopped(docker)
        self.assertTrue(self.lock_is_free())

    def test_a_compiler_container_does_not_block(self):
        rows = [
            {"ID": "pdc1", "Names": "compiler", "Image": "playdate-pdc:latest", "Command": "pdc"},
            {"ID": "sdk1", "Names": "m1-residency-sdk", "Image": "ubuntu:24.04", "Command": "/bin/bash"},
        ]
        docker = FakeDocker(rows=rows)
        code, err = self.launch(docker)
        self.assertEqual(code, 0, err)
        self.assertNotIn("SIMULATOR_BUSY", err)
        self.assert_only_our_container_was_stopped(docker)

    def test_a_parent_command_is_not_a_second_simulator(self):
        parent = 4242
        me = os.getpid()
        binary = sim_container.SIMULATOR_BIN_NAME
        self.write_proc(me, ["python3", "tools/harness/sim_container.py"])
        self.write_status(me, parent)
        self.write_proc(parent, ["/usr/bin/stdbuf", "-o0", "-e0", "/opt/sdk/bin/" + binary, "/outside/Harness.pdx"])
        self.write_status(parent, 1)
        self.write_proc(5151, ["/usr/bin/" + binary, "--other"])
        docker = FakeDocker()
        code, err = self.launch(docker)
        self.assertEqual(code, sim_container.EXIT_BUSY)
        self.assertIn("pid=5151", err)
        self.assertNotIn("pid=%d" % parent, err)
        self.assertNotIn("pid=%d" % me, err)
        self.assertEqual([call[0] for call in docker.calls], ["ps"])
        self.assertTrue(self.lock_is_free())

    def test_an_ancestor_holding_the_lock_is_refused(self):
        fd = os.open(self.lock_path, os.O_CREAT | os.O_RDWR, 0o644)
        self.addCleanup(os.close, fd)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        project = str(Path(__file__).resolve().parents[2])
        script = (
            "import sys\n"
            "sys.path.insert(0, %r)\n"
            "from tools.harness import sim_container\n"
            "class Boom:\n"
            "    def __call__(self, args, stream=False):\n"
            "        raise SystemExit(9)\n"
            "err = __import__('io').StringIO()\n"
            "code = sim_container.run(\n"
            "    ['--', '/bin/true'], docker=Boom(), lock_path=%r,\n"
            "    meminfo_path=%r, proc_root='/proc', environ=%r, cwd=%r, stderr=err)\n"
            "sys.stderr.write(err.getvalue())\n"
            "raise SystemExit(code)\n"
        ) % (project, self.lock_path, self.meminfo, self.env, self.cwd)
        result = subprocess.run(
            [sys.executable, "-c", script], capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, sim_container.EXIT_NESTED, result.stderr)
        self.assertIn("SIMULATOR_LOCK", result.stderr)
        self.assertIn("refusing to wait", result.stderr)
        self.assertIn("pid=%d" % os.getpid(), result.stderr)
        self.assertNotIn("simulator container", result.stderr)
        fcntl.flock(fd, fcntl.LOCK_UN)
        self.assertTrue(self.lock_is_free())

    def test_an_outside_bundle_mounts_its_output_directory(self):
        output = Path(self.tmp.name) / "phase2-out"
        bundle = output / "Harness.pdx"
        bundle.mkdir(parents=True)
        (bundle / "pdxinfo").write_text("name=Harness\n", encoding="utf-8")
        (output / "frames").mkdir()
        inside = Path(self.cwd) / "Inside.pdx"
        inside.mkdir()
        binary = str(Path(self.sdk) / "bin" / sim_container.SIMULATOR_BIN_NAME)
        docker = FakeDocker()
        code, err = self.launch(docker, ["--", "/usr/bin/stdbuf", "-o0", "-e0", binary, str(bundle), str(inside)])
        self.assertEqual(code, 0, err)
        create = next(call for call in docker.calls if call[0] == "create")
        mounts = [create[index + 1] for index, item in enumerate(create) if item == "-v"]
        output_real = os.path.realpath(output)
        self.assertIn(output_real + ":" + output_real, mounts)
        self.assertNotIn(os.path.realpath(bundle) + ":" + os.path.realpath(bundle), mounts)
        self.assertFalse(any(item.startswith("/usr/") or item.startswith("/bin/") for item in mounts))
        self.assertTrue(any(item.split(":", 1)[0] == os.path.realpath(self.cwd) for item in mounts))
        self.assertNotIn(os.path.realpath(inside) + ":" + os.path.realpath(inside), mounts)
        self.assert_only_our_container_was_stopped(docker)

    def test_slice_headroom_of_four_gigabytes_allows_a_start_and_records_it(self):
        self.assertEqual(sim_container.SLICE_HEADROOM_BYTES, 4 * 1024 ** 3)
        maximum = 17 * 1024 ** 3
        current = maximum - sim_container.SLICE_HEADROOM_BYTES
        self.write_slice(maximum, current)
        docker = FakeDocker()
        code, err = self.launch(docker)
        self.assertEqual(code, 0, err)
        self.assertNotIn("SIMULATOR_MEMORY", err)
        self.assertIn("slice_max=%d" % maximum, err)
        self.assertIn("slice_current=%d" % current, err)
        self.assertIn("slice_headroom=%d" % sim_container.SLICE_HEADROOM_BYTES, err)
        self.assertIn("required_headroom=%d" % sim_container.SLICE_HEADROOM_BYTES, err)
        self.assertIn("create", [call[0] for call in docker.calls])

    def test_slice_headroom_under_four_gigabytes_refuses_and_reports_the_numbers(self):
        maximum = 12 * 1024 ** 3
        current = maximum - sim_container.SLICE_HEADROOM_BYTES + 1
        self.write_slice(maximum, current)
        docker = FakeDocker()
        code, err = self.launch(docker)
        self.assertEqual(code, sim_container.EXIT_MEMORY)
        self.assertEqual([call[0] for call in docker.calls], ["ps"])
        self.assertIn("slice_max=%d" % maximum, err)
        self.assertIn("slice_current=%d" % current, err)
        self.assertIn("slice_headroom=%d" % (maximum - current), err)
        self.assertIn("required_headroom=%d" % sim_container.SLICE_HEADROOM_BYTES, err)
        self.assertTrue(self.lock_is_free())

    def test_an_unreadable_slice_refuses_to_start(self):
        docker = FakeDocker()
        Path(self.slice, "memory.max").unlink()
        code, err = self.launch(docker)
        self.assertEqual(code, sim_container.EXIT_MEMORY)
        self.assertEqual([call[0] for call in docker.calls], ["ps"])
        self.assertIn("slice_unreadable", err)
        self.assertNotIn("create", [call[0] for call in docker.calls])

        self.write_slice(12 * 1024 ** 3, 1024 ** 3)
        (Path(self.slice) / "memory.max").write_text("max\n", encoding="utf-8")
        docker = FakeDocker()
        code, err = self.launch(docker)
        self.assertEqual(code, sim_container.EXIT_MEMORY)
        self.assertIn("slice_unreadable", err)
        self.assertEqual([call[0] for call in docker.calls], ["ps"])

        self.write_slice(12 * 1024 ** 3, 1024 ** 3)
        (Path(self.slice) / "memory.current").unlink()
        docker = FakeDocker()
        code, err = self.launch(docker)
        self.assertEqual(code, sim_container.EXIT_MEMORY)
        self.assertIn("slice_unreadable", err)
        self.assertNotIn("create", [call[0] for call in docker.calls])
        missing = str(Path(self.tmp.name) / "no-such-slice")
        self.slice = missing
        docker = FakeDocker()
        code, err = self.launch(docker)
        self.assertEqual(code, sim_container.EXIT_MEMORY)
        self.assertIn("slice_unreadable", err)
        self.assertEqual([call[0] for call in docker.calls], ["ps"])

    def test_slice_stop_fires_before_the_nine_gigabyte_container_stop(self):
        from tools.harness.restarting import MEMORY_BUDGET_BYTES
        maximum = 12 * 1024 ** 3
        self.assertEqual(sim_container.CONTAINER_STOP_BYTES, 9 * 1024 ** 3)
        self.assertEqual(MEMORY_BUDGET_BYTES, sim_container.CONTAINER_STOP_BYTES)
        self.write_slice(maximum, maximum - sim_container.SLICE_MARGIN_BYTES)
        slice_max, slice_current = sim_container.read_slice_memory(self.slice)
        under = sim_container.CONTAINER_STOP_BYTES - 1
        self.assertEqual(
            sim_container.resident_stop_reason(under, slice_max, slice_current),
            "SLICE_MEMORY")
        self.write_slice(maximum, maximum - sim_container.SLICE_MARGIN_BYTES - 1)
        slice_max, slice_current = sim_container.read_slice_memory(self.slice)
        roomy = sim_container.HOST_STOP_KIB
        self.assertIsNone(sim_container.resident_stop_reason(
            under, slice_max, slice_current, host_available_kib=roomy))
        self.assertEqual(
            sim_container.resident_stop_reason(
                sim_container.CONTAINER_STOP_BYTES, slice_max, slice_current,
                host_available_kib=roomy),
            "MEMORY_BUDGET")

    def test_host_memory_under_two_gigabytes_is_its_own_stop(self):
        self.assertEqual(sim_container.HOST_STOP_KIB, 2 * 1024 * 1024)
        self.write_mem(sim_container.HOST_STOP_KIB - 1)
        available = sim_container.read_available_kib(self.meminfo)
        maximum = 16 * 1024 ** 3
        current = 1024 ** 3
        self.write_slice(maximum, current)
        slice_max, slice_current = sim_container.read_slice_memory(self.slice)
        under = sim_container.CONTAINER_STOP_BYTES - 1
        self.assertEqual(
            sim_container.resident_stop_reason(
                under, slice_max, slice_current, host_available_kib=available),
            "HOST_MEMORY")
        self.assertIsNone(sim_container.resident_stop_reason(
            under, slice_max, slice_current, host_available_kib=sim_container.HOST_STOP_KIB))
        self.write_slice(maximum, maximum - sim_container.SLICE_MARGIN_BYTES)
        slice_max, slice_current = sim_container.read_slice_memory(self.slice)
        self.assertEqual(
            sim_container.resident_stop_reason(
                under, slice_max, slice_current, host_available_kib=available),
            "SLICE_MEMORY")
        self.write_slice(maximum, current)
        slice_max, slice_current = sim_container.read_slice_memory(self.slice)
        self.assertEqual(
            sim_container.resident_stop_reason(
                sim_container.CONTAINER_STOP_BYTES, slice_max, slice_current,
                host_available_kib=available),
            "MEMORY_BUDGET")
        self.assertEqual(
            sim_container.resident_stop_reason(
                under, slice_max, slice_current, host_available_kib=None),
            "HOST_MEMORY")

    def test_default_create_omits_network_and_video_driver(self):
        docker = FakeDocker()
        code, err = self.launch(docker)
        self.assertEqual(code, 0, err)
        create = next(call for call in docker.calls if call[0] == "create")
        self.assertNotIn("--network", create)
        self.assertFalse(any(item.startswith("SDL_VIDEODRIVER=") for item in create))
        self.assertEqual(create[create.index("--memory") + 1], "12g")

    def test_network_none_is_passed_before_the_image(self):
        self.env["SIM_DOCKER_NETWORK"] = "none"
        docker = FakeDocker()
        code, err = self.launch(docker)
        self.assertEqual(code, 0, err)
        create = next(call for call in docker.calls if call[0] == "create")
        image_at = create.index("m1-playdate-sim:local")
        network_at = create.index("--network")
        self.assertEqual(create[network_at + 1], "none")
        self.assertLess(network_at, image_at)
        self.assertEqual(create[create.index("--memory") + 1], "12g")
        self.assertEqual(create[create.index("--memory-swap") + 1], "12g")
        self.assertNotIn("--rm", create)

    def test_other_network_values_are_refused(self):
        for value in ("host", "bridge", "default", "NONE", "none "):
            with self.subTest(value=value):
                self.env["SIM_DOCKER_NETWORK"] = value
                docker = FakeDocker()
                code, err = self.launch(docker)
                self.assertEqual(code, sim_container.EXIT_LIMIT)
                self.assertIn("SIMULATOR_LIMIT", err)
                self.assertIn("SIM_DOCKER_NETWORK", err)
                self.assertFalse(any(call[0] == "create" for call in docker.calls))
                self.assertFalse(os.path.exists(self.lock_path) and not self.lock_is_free())

    def test_extra_bind_overlays_and_a_broad_source_is_refused(self):
        sdk = Path(self.tmp.name) / "real-sdk"
        mailbox = Path(self.tmp.name) / "mailbox"
        sdk.mkdir()
        mailbox.mkdir()
        self.env["SIM_BIND_MOUNTS"] = "%s:/sdk:ro;%s:/sdk/Disk/Data" % (sdk, mailbox)
        docker = FakeDocker()
        code, err = self.launch(docker)
        self.assertEqual(code, 0, err)
        create = next(call for call in docker.calls if call[0] == "create")
        image_at = create.index("m1-playdate-sim:local")
        mounts = [create[index + 1] for index, item in enumerate(create) if item == "-v" and index < image_at]
        self.assertLess(mounts.index(str(sdk) + ":/sdk:ro"), mounts.index(str(mailbox) + ":/sdk/Disk/Data"))
        for value in ("/var/tmp:/var/tmp", "/tmp:/tmp", "relative:/sdk", str(sdk) + ":relative"):
            with self.subTest(value=value):
                self.env["SIM_BIND_MOUNTS"] = value
                docker = FakeDocker()
                code, err = self.launch(docker)
                self.assertEqual(code, sim_container.EXIT_LIMIT, err)
                self.assertIn("SIM_BIND_MOUNTS", err)
                self.assertFalse(any(call[0] == "create" for call in docker.calls))
        missing = str(Path(self.tmp.name) / "missing-mailbox")
        self.env["SIM_BIND_MOUNTS"] = missing + ":/sdk/Disk/Data"
        docker = FakeDocker()
        code, err = self.launch(docker)
        self.assertEqual(code, sim_container.EXIT_LIMIT, err)
        self.assertIn("not a directory", err)
        self.assertFalse(any(call[0] == "create" for call in docker.calls))

    def test_video_driver_is_forwarded_only_when_set(self):
        self.env["SDL_VIDEODRIVER"] = "x11"
        docker = FakeDocker()
        code, err = self.launch(docker)
        self.assertEqual(code, 0, err)
        create = next(call for call in docker.calls if call[0] == "create")
        image_at = create.index("m1-playdate-sim:local")
        video_at = create.index("SDL_VIDEODRIVER=x11")
        self.assertLess(video_at, image_at)
        self.assertLess(create.index("SDL_AUDIODRIVER=dummy"), video_at)
        self.env.pop("SDL_VIDEODRIVER")
        docker = FakeDocker()
        code, err = self.launch(docker)
        self.assertEqual(code, 0, err)
        create = next(call for call in docker.calls if call[0] == "create")
        self.assertFalse(any(item.startswith("SDL_VIDEODRIVER=") for item in create))
