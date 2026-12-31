#!/usr/bin/env python3
"""Run one container with a fixed 12 GiB memory cap.

The host SDK wrapper execs this launcher. It does not take a memory flag,
a swap flag, or a lock path.

    python3 tools/harness/sim_container.py [--timeout SEC] -- command arg...
    python3 tools/harness/sim_container.py [--timeout SEC] [extra payload args]

With no command, the payload is stdbuf and PLAYDATE_SDK_PATH's simulator
binary. --timeout bounds that payload. It does not include the wait for
/var/tmp/pokemon-heavy.lock.

After the container starts, HostConfig.Memory and HostConfig.MemorySwap are
read back. The payload is released only when both are exactly 12 GiB
(12884901888). Otherwise this process stops and removes that container and
exits before the payload runs.

A running simulator container or process, or MemAvailable below 6 GiB, is
printed and left alone. The shared agent-containers.slice is read from its
cgroup files. Every launch records that slice's max, current, and headroom,
and the host MemAvailable beside it. Less than 4 GiB of slice headroom, host
MemAvailable below 6 GiB, or an unreadable slice or meminfo, refuses the
start and prints the numbers. There is no fallback that starts without those
readings.
Ancestors are not treated as another simulator.
This process stops and removes only the container it created, including on
failure, timeout, SIGTERM, SIGINT, and SIGHUP. OOMKilled, or an exit of 137
that this process did not request, is SIMULATOR_OOM rather than a payload
result.

This process holds /var/tmp/pokemon-heavy.lock only while it runs, and
releases it on every exit. An ancestor that already holds the lock is
refused. Waiting would deadlock, because that ancestor is waiting for
this process.

SIM_DOCKER_NETWORK is not a flag. Unset, it leaves the default bridge and
does not pass --network. The only accepted value is none, which passes
--network none. SIM_BIND_MOUNTS is a semicolon-separated list of absolute
src:dst or src:dst:ro binds, applied after the standard mounts so a later
entry can overlay an earlier one. A source that is missing, relative, or
too broad is refused before a container is created. SDL_VIDEODRIVER is
forwarded only when that variable is set.
"""
import argparse
import fcntl
import json
import os
import secrets
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

MEMORY_BYTES = 12 * 1024 ** 3
MEMORY_SPEC = "12g"
# Start only with 6 GiB MemAvailable. During a run, stop under 2 GiB.
MIN_AVAILABLE_KIB = 6 * 1024 * 1024
HOST_STOP_KIB = 2 * 1024 * 1024
# The slice is shared and is what protects the host. Start only with 4 GiB
# free there. Stop a run at the first of 9 GiB inside this container, the
# slice within 1 GiB of memory.max, or host MemAvailable under 2 GiB.
SLICE_HEADROOM_BYTES = 4 * 1024 ** 3
SLICE_MARGIN_BYTES = 1 * 1024 ** 3
CONTAINER_STOP_BYTES = 9 * 1024 ** 3
DEFAULT_SLICE_CGROUP = "/sys/fs/cgroup/agent.slice/agent-containers.slice"
LOCK_PATH = "/var/tmp/pokemon-heavy.lock"
DEFAULT_IMAGE = "m1-playdate-sim:local"
DEFAULT_HOME = "/var/tmp/playdate-sim-home"
SIMULATOR_BIN_NAME = "PlaydateSimulator.bin"
RELEASE_FILE = "/tmp/sim-container-go"
WAITER = 'while [ ! -f /tmp/sim-container-go ]; do sleep 0.05; done; exec "$@"'

EXIT_BUSY = 3
EXIT_MEMORY = 4
EXIT_LIMIT = 5
EXIT_NESTED = 6
EXIT_OOM = 137
EXIT_TIMEOUT = 124
BROAD_MOUNTS = {
    "/", "/var", "/var/tmp", "/tmp", "/home", "/usr", "/bin", "/sbin",
    "/lib", "/lib64", "/proc", "/sys", "/dev", "/etc", "/run", "/boot", "/opt",
}
SYSTEM_PREFIXES = (
    "/usr/", "/bin/", "/sbin/", "/lib/", "/lib64/", "/proc/", "/sys/",
    "/dev/", "/etc/", "/run/", "/boot/",
)

SIMULATOR_IMAGES = {"m1-playdate-sim", "playdate-sim"}
CATCHABLE = (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)


class CommandResult:
    def __init__(self, returncode, stdout="", stderr=""):
        self.returncode = returncode
        self.stdout = stdout or ""
        self.stderr = stderr or ""


class Launch:
    def __init__(self, docker):
        self.docker = docker
        self.name = None
        self.created = False
        self.reason = None
        self.signum = None

    def request_stop(self, reason, signum=None):
        if self.reason is not None:
            return False
        self.reason = reason
        self.signum = signum
        if self.created and self.name:
            _call(self.docker, ["stop", "-t", "2", self.name])
        return True


def say(stderr, text):
    stderr.write(text + "\n")
    flush = getattr(stderr, "flush", None)
    if flush:
        flush()


def real_docker(args, stream=False):
    command = ["docker", *args]
    if stream:
        return subprocess.Popen(command, stdin=subprocess.DEVNULL)
    timeout = 20 if args and args[0] in {"stop", "rm"} else None
    try:
        completed = subprocess.run(
            command, stdin=subprocess.DEVNULL, capture_output=True,
            text=True, timeout=timeout)
    except subprocess.TimeoutExpired as error:
        return CommandResult(124, "", "docker %s timed out: %s" % (args[0], error))
    return CommandResult(completed.returncode, completed.stdout, completed.stderr)


def _call(docker, args, stream=False):
    try:
        return docker(args, stream=stream)
    except Exception as error:
        return CommandResult(1, "", str(error))


def parse_args(argv):
    parser = argparse.ArgumentParser(prog="tools/harness/sim_container.py")
    parser.add_argument("--timeout", type=float, default=None)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    if args.timeout is not None and args.timeout < 0:
        parser.error("timeout must be zero or greater")
    command = list(args.command)
    if command and command[0] == "--":
        command = command[1:]
    return args.timeout, command


def default_command(sdk_path, extra):
    binary = str(Path(sdk_path) / "bin" / SIMULATOR_BIN_NAME)
    return ["/usr/bin/stdbuf", "-o0", "-e0", binary, *list(extra or ())]


def image_name(image):
    return image.rsplit("/", 1)[-1].split(":", 1)[0]


def is_simulator_container(image, command):
    if image_name(image or "") in SIMULATOR_IMAGES:
        return True
    return "PlaydateSimulator" in (command or "")


def ancestor_pids(proc_root, pid):
    found = []
    seen = set()
    current = pid
    root = Path(proc_root)
    while current and current > 0 and current not in seen:
        seen.add(current)
        try:
            text = (root / str(current) / "status").read_text(encoding="utf-8", errors="replace")
        except OSError:
            break
        parent = None
        for line in text.splitlines():
            if line.startswith("PPid:"):
                parent = int(line.split()[1])
                break
        if parent is None or parent <= 0 or parent == current:
            break
        found.append(parent)
        current = parent
    return found


def simulator_processes(proc_root, own_pid):
    found = []
    root = Path(proc_root)
    if not root.is_dir():
        return found
    ancestors = set(ancestor_pids(proc_root, own_pid))
    for entry in sorted(root.iterdir(), key=lambda item: item.name):
        if not entry.name.isdigit():
            continue
        pid = int(entry.name)
        if pid == own_pid or pid in ancestors:
            continue
        try:
            raw = (entry / "cmdline").read_bytes()
        except OSError:
            continue
        if not raw:
            continue
        text = raw.replace(b"\x00", b" ").decode("utf-8", "replace").strip()
        if "sim_container.py" in text or "PlaydateSimulator" not in text:
            continue
        if len(text) > 2000:
            text = text[:2000] + "..."
        found.append((pid, text))
    return found


def read_available_kib(meminfo_path):
    text = Path(meminfo_path).read_text(encoding="utf-8")
    for line in text.splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1])
    raise ValueError("MemAvailable missing")


def read_slice_memory(slice_dir):
    """Byte counts from a cgroup directory. Missing or non-numeric files raise."""
    root = Path(slice_dir)
    try:
        max_text = (root / "memory.max").read_text(encoding="utf-8").strip()
        current_text = (root / "memory.current").read_text(encoding="utf-8").strip()
    except OSError:
        raise
    if not max_text.isdigit() or not current_text.isdigit():
        raise ValueError("slice memory is not a byte count")
    return int(max_text), int(current_text)


def resident_stop_reason(container_bytes, slice_max, slice_current,
                         container_limit=CONTAINER_STOP_BYTES, host_available_kib=None):
    """Which clean stop fired, or None.

    The shared slice is first, then this container, then host MemAvailable.
    A missing host reading is HOST_MEMORY once the other two are clear.
    Equality at 2 GiB does not stop. There is no silent skip.
    """
    if type(slice_max) is not int or type(slice_current) is not int:
        raise ValueError("slice memory is not a byte count")
    if slice_current >= slice_max - SLICE_MARGIN_BYTES:
        return "SLICE_MEMORY"
    if type(container_bytes) is int and container_bytes >= container_limit:
        return "MEMORY_BUDGET"
    if type(host_available_kib) is not int or host_available_kib < HOST_STOP_KIB:
        return "HOST_MEMORY"
    return None


def ensure_fake_home(fake_home, real_home):
    fake = Path(fake_home)
    (fake / ".local" / "share").mkdir(parents=True, exist_ok=True)
    (fake / ".config").mkdir(parents=True, exist_ok=True)
    src = Path(real_home) / ".config" / "Playdate Simulator"
    dst = fake / ".config" / "Playdate Simulator"
    if src.is_dir() and not dst.exists():
        try:
            shutil.copytree(src, dst)
        except FileExistsError:
            pass


def add_mount(args, src, dst, read_only=False):
    if not src or not os.path.isdir(src):
        return
    spec = src + ":" + dst + (":ro" if read_only else "")
    args.extend(["-v", spec])


def mounted_sources(args):
    sources = []
    for index, item in enumerate(args):
        if item != "-v" or index + 1 >= len(args):
            continue
        source = args[index + 1].split(":", 1)[0]
        if source:
            sources.append(os.path.realpath(source))
    return sources


def too_broad(path):
    real = os.path.realpath(path)
    if real in BROAD_MOUNTS:
        return True
    home = os.path.realpath(os.path.expanduser("~"))
    if real == home:
        return True
    return any(real == prefix.rstrip("/") or real.startswith(prefix) for prefix in SYSTEM_PREFIXES)


def network_args(env):
    """Return docker --network args, or refuse anything except an explicit none."""
    value = env.get("SIM_DOCKER_NETWORK")
    if value is None or value == "":
        return []
    if value == "none":
        return ["--network", "none"]
    raise ValueError("SIM_DOCKER_NETWORK must be unset or none, not %r" % (value,))


def extra_binds(env):
    """Parse SIM_BIND_MOUNTS. Each entry is absolute src:dst or src:dst:ro."""
    raw = env.get("SIM_BIND_MOUNTS") or ""
    specs = []
    for entry in raw.split(";"):
        entry = entry.strip()
        if not entry:
            continue
        read_only = False
        if entry.endswith(":ro"):
            read_only = True
            entry = entry[:-3]
        elif entry.endswith(":rw"):
            entry = entry[:-3]
        src, sep, dst = entry.rpartition(":")
        if not sep or not src or not dst:
            raise ValueError("SIM_BIND_MOUNTS entry needs src:dst or src:dst:ro")
        if not os.path.isabs(src) or not os.path.isabs(dst):
            raise ValueError("SIM_BIND_MOUNTS paths must be absolute: " + entry)
        if too_broad(src):
            raise ValueError("SIM_BIND_MOUNTS source is too broad: " + src)
        if not os.path.isdir(src):
            raise ValueError("SIM_BIND_MOUNTS source is not a directory: " + src)
        specs.append((src, dst, read_only))
    return specs


def option_error(env):
    try:
        network_args(env)
        extra_binds(env)
    except ValueError as error:
        return str(error)
    return None


def covered(path, roots):
    real = os.path.realpath(path)
    for root in roots:
        if real == root or real.startswith(root + os.sep):
            return True
    return False


def output_mounts(command, cwd, mounted):
    """Mount an outside-checkout bundle's output directory and nothing wider."""
    found = []
    seen = set(mounted)
    cwd_real = os.path.realpath(cwd)
    for arg in command or ():
        if not arg or not os.path.isabs(arg) or not os.path.exists(arg):
            continue
        if not os.path.isdir(arg):
            continue
        candidate = arg
        if os.path.basename(arg.rstrip(os.sep)).endswith(".pdx"):
            parent = os.path.dirname(os.path.abspath(arg.rstrip(os.sep)))
            if parent:
                candidate = parent
        if not os.path.isdir(candidate):
            continue
        real = os.path.realpath(candidate)
        if real == cwd_real or real.startswith(cwd_real + os.sep):
            continue
        if real in seen or covered(real, seen) or too_broad(real):
            continue
        seen.add(real)
        found.append(real)
    return found


def mount_args(env, cwd, fake_home, command=()):
    args = []
    add_mount(args, "/tmp/.X11-unix", "/tmp/.X11-unix")
    overlay = env.get("PLAYDATE_SDK_PATH")
    add_mount(args, overlay, overlay)
    real = env.get("PLAYDATE_REAL_SDK")
    if not real:
        real = os.path.join(env.get("HOME") or str(Path.home()), "Developer", "PlaydateSDK")
    add_mount(args, real, real, read_only=True)
    add_mount(args, cwd, cwd)
    add_mount(args, fake_home, fake_home)
    tmpdir = env.get("TMPDIR")
    if tmpdir and os.path.isdir(tmpdir):
        cwd_real = os.path.realpath(cwd)
        tmp_real = os.path.realpath(tmpdir)
        outside = tmp_real != cwd_real and not tmp_real.startswith(cwd_real + os.sep)
        if outside:
            add_mount(args, tmpdir, tmpdir)
    for extra in output_mounts(command, cwd, mounted_sources(args)):
        add_mount(args, extra, extra)
    # Explicit binds come last so a mailbox can overlay a read-only SDK.
    for src, dst, read_only in extra_binds(env):
        spec = src + ":" + dst + (":ro" if read_only else "")
        args.extend(["-v", spec])
    return args


def create_args(name, command, env, cwd, fake_home):
    display = env.get("SIM_DISPLAY") or env.get("DISPLAY") or ":99"
    image = env.get("PLAYDATE_SIM_IMAGE") or DEFAULT_IMAGE
    args = ["create", "--name", name, "--init"]
    args.extend(network_args(env))
    args.extend([
        "--memory", MEMORY_SPEC, "--memory-swap", MEMORY_SPEC,
        "--user", "%d:%d" % (os.getuid(), os.getgid()),
        "-e", "DISPLAY=" + display,
        "-e", "SDL_AUDIODRIVER=dummy",
        "-e", "HOME=" + fake_home,
    ])
    video = env.get("SDL_VIDEODRIVER")
    if video:
        args.extend(["-e", "SDL_VIDEODRIVER=" + video])
    args.extend(mount_args(env, cwd, fake_home, command))
    args.extend(["-w", cwd, image, "/bin/sh", "-c", WAITER, "_", *command])
    return args


def new_name():
    return "playdate-sim-%d-%s" % (os.getpid(), secrets.token_hex(4))


def parse_inspect(text):
    memory, swap, oom, exit_code, running = text.split()
    return (
        int(memory), int(swap), oom.lower() == "true",
        int(exit_code), running.lower() == "true",
    )


def inspect_container(docker, name):
    result = _call(docker, [
        "inspect", "--format",
        "{{.HostConfig.Memory}} {{.HostConfig.MemorySwap}} "
        "{{.State.OOMKilled}} {{.State.ExitCode}} {{.State.Running}}",
        name,
    ])
    if result.returncode != 0:
        return None, result
    try:
        return parse_inspect(result.stdout.strip()), result
    except (ValueError, IndexError):
        result.returncode = 1
        result.stderr = result.stdout or result.stderr or "unreadable inspect"
        return None, result


def preflight(docker, proc_root, meminfo_path, stderr, slice_path=DEFAULT_SLICE_CGROUP):
    problems = []
    busy = False
    for pid, command in simulator_processes(proc_root, os.getpid()):
        problems.append("SIMULATOR_BUSY process pid=%d cmd=%s" % (pid, command))
        busy = True
    listed = _call(docker, ["ps", "--no-trunc", "--format", "{{json .}}"])
    if listed.returncode != 0:
        detail = (listed.stderr or listed.stdout).strip() or "docker ps failed"
        problems.append("SIMULATOR_BUSY docker ps failed: " + detail)
        busy = True
    else:
        for line in listed.stdout.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                problems.append("SIMULATOR_BUSY docker ps returned " + line)
                busy = True
                continue
            image = row.get("Image") or ""
            command = row.get("Command") or ""
            if not is_simulator_container(image, command):
                continue
            problems.append(
                "SIMULATOR_BUSY container id=%s name=%s image=%s command=%s" % (
                    row.get("ID") or "", row.get("Names") or "", image, command))
            busy = True
    try:
        available = read_available_kib(meminfo_path)
    except (OSError, ValueError, IndexError) as error:
        problems.append(
            "SIMULATOR_MEMORY available_kib=missing required_kib=%d (%s)" % (
                MIN_AVAILABLE_KIB, error))
        available = None
    else:
        say(stderr, "available_kib=%d required_kib=%d" % (available, MIN_AVAILABLE_KIB))
        if available < MIN_AVAILABLE_KIB:
            problems.append(
                "SIMULATOR_MEMORY available_kib=%d required_kib=%d" % (
                    available, MIN_AVAILABLE_KIB))
    slice_max = slice_current = None
    try:
        slice_max, slice_current = read_slice_memory(slice_path)
    except (OSError, ValueError) as error:
        problems.append(
            "SIMULATOR_MEMORY slice_unreadable path=%s (%s)" % (slice_path, error))
    else:
        headroom = slice_max - slice_current
        say(stderr, "slice_max=%d slice_current=%d slice_headroom=%d required_headroom=%d" % (
            slice_max, slice_current, headroom, SLICE_HEADROOM_BYTES))
        if headroom < SLICE_HEADROOM_BYTES:
            problems.append(
                "SIMULATOR_MEMORY slice_max=%d slice_current=%d slice_headroom=%d required_headroom=%d" % (
                    slice_max, slice_current, headroom, SLICE_HEADROOM_BYTES))
    for line in problems:
        say(stderr, line)
    if busy:
        return EXIT_BUSY
    if available is None or available < MIN_AVAILABLE_KIB:
        return EXIT_MEMORY
    if slice_max is None or slice_max - slice_current < SLICE_HEADROOM_BYTES:
        return EXIT_MEMORY
    return None


def signal_exit(launch, stderr):
    say(stderr, "SIMULATOR_SIGNAL signal=%s" % launch.signum)
    return 128 + (launch.signum or signal.SIGTERM)


def interrupted_exit(launch, stderr):
    if launch.reason == "signal":
        return signal_exit(launch, stderr)
    if launch.reason == "timeout":
        say(stderr, "SIMULATOR_TIMEOUT exit=none")
        return EXIT_TIMEOUT
    return None


def classify_exit(launch, exit_code, oom, stderr):
    if oom or (exit_code == 137 and launch.reason is None):
        known = "true" if oom else "false"
        say(stderr, "SIMULATOR_OOM OOMKilled=%s exit=%s" % (known, exit_code))
        return EXIT_OOM
    if launch.reason == "timeout":
        say(stderr, "SIMULATOR_TIMEOUT exit=%s" % exit_code)
        return EXIT_TIMEOUT
    if launch.reason == "signal":
        return signal_exit(launch, stderr)
    return exit_code


def stop_logs(logs):
    if logs is None:
        return
    poll = getattr(logs, "poll", None)
    if poll is not None and poll() is None:
        logs.terminate()
    wait = getattr(logs, "wait", None)
    if wait is None:
        return
    try:
        wait(timeout=2)
    except Exception:
        kill = getattr(logs, "kill", None)
        if kill:
            kill()


def remove_container(docker, name):
    if not name:
        return
    _call(docker, ["stop", "-t", "2", name])
    _call(docker, ["rm", "-f", name])


def release_payload(docker, name):
    last = CommandResult(1, "", "payload was not released")
    for _ in range(50):
        last = _call(docker, ["exec", name, "touch", RELEASE_FILE])
        if last.returncode == 0:
            return True
        time.sleep(0.05)
    return False


def execute(launch, docker, command, env, cwd, fake_home, timeout, proc_root, meminfo_path, stderr, slice_path):
    refused = preflight(docker, proc_root, meminfo_path, stderr, slice_path)
    if refused is not None:
        return refused
    if launch.reason == "signal":
        return signal_exit(launch, stderr)
    name = new_name()
    launch.name = name
    created = _call(docker, create_args(name, command, env, cwd, fake_home))
    if created.returncode != 0:
        detail = (created.stderr or created.stdout).strip()
        say(stderr, "SIMULATOR_LIMIT create failed: " + detail)
        return EXIT_LIMIT
    launch.created = True
    say(stderr, "simulator container %s" % name)
    timer = None
    logs = None
    try:
        started = _call(docker, ["start", name])
        if started.returncode != 0:
            detail = (started.stderr or started.stdout).strip()
            say(stderr, "SIMULATOR_LIMIT start failed: " + detail)
            return EXIT_LIMIT
        interrupted = interrupted_exit(launch, stderr)
        if interrupted is not None:
            return interrupted
        inspected, raw = inspect_container(docker, name)
        if inspected is None:
            detail = (raw.stderr or raw.stdout).strip()
            say(stderr, "SIMULATOR_LIMIT inspect failed: " + detail)
            return EXIT_LIMIT
        memory, swap, _oom, _exit_code, _running = inspected
        if memory != MEMORY_BYTES or swap != MEMORY_BYTES:
            say(stderr, "SIMULATOR_LIMIT memory=%d memory_swap=%d expected=%d" % (
                memory, swap, MEMORY_BYTES))
            launch.reason = "limit"
            return EXIT_LIMIT
        say(stderr, "simulator limit memory=%d memory_swap=%d" % (memory, swap))
        logs = _call(docker, ["logs", "-f", name], stream=True)
        if isinstance(logs, CommandResult):
            say(stderr, "simulator logs unavailable: " + (logs.stderr or "failed"))
            logs = None
        if not release_payload(docker, name):
            say(stderr, "SIMULATOR_LIMIT payload was not released")
            return EXIT_LIMIT
        if timeout is not None:
            timer = threading.Timer(timeout, lambda: launch.request_stop("timeout"))
            timer.daemon = True
            timer.start()
        interrupted = interrupted_exit(launch, stderr)
        if interrupted is not None:
            return interrupted
        waited = _call(docker, ["wait", name])
        if timer is not None:
            timer.cancel()
        if waited.returncode != 0 or not waited.stdout.strip():
            detail = (waited.stderr or waited.stdout).strip() or "docker wait failed"
            say(stderr, "SIMULATOR_ERROR " + detail)
            return 1
        exit_code = int(waited.stdout.strip().splitlines()[-1])
        inspected, raw = inspect_container(docker, name)
        if inspected is None:
            if exit_code == 137:
                say(stderr, "SIMULATOR_OOM OOMKilled=unknown exit=137")
                return EXIT_OOM
            detail = (raw.stderr or raw.stdout).strip()
            say(stderr, "SIMULATOR_ERROR inspect failed after exit %s: %s" % (exit_code, detail))
            return 1 if exit_code == 0 else exit_code
        _memory, _swap, oom, _reported, _running = inspected
        return classify_exit(launch, exit_code, oom, stderr)
    finally:
        if timer is not None:
            timer.cancel()
        stop_logs(logs)
        if launch.created:
            remove_container(docker, launch.name)


def install_handlers(launch):
    previous = {}

    def handler(signum, _frame):
        launch.request_stop("signal", signum)

    for signum in CATCHABLE:
        previous[signum] = signal.signal(signum, handler)
    return previous


def restore_handlers(previous):
    for signum, handler in previous.items():
        signal.signal(signum, handler)


def flock_holders(locks_text, device, inode):
    major = os.major(device)
    minor = os.minor(device)
    holders = []
    for line in locks_text.splitlines():
        parts = line.split()
        if len(parts) < 6 or parts[1] != "FLOCK":
            continue
        try:
            pid = int(parts[4])
            dev_major, dev_minor, dev_inode = parts[5].split(":")
            if (int(dev_major, 16), int(dev_minor, 16), int(dev_inode)) != (major, minor, inode):
                continue
        except (ValueError, IndexError):
            continue
        holders.append(pid)
    return holders


def ancestor_lock_holder(lock_path, proc_root, locks_path):
    try:
        st = os.stat(lock_path)
        text = Path(locks_path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    ancestors = set(ancestor_pids(proc_root, os.getpid()))
    for pid in flock_holders(text, st.st_dev, st.st_ino):
        if pid in ancestors:
            return pid
    return None


def acquire_lock(lock_path, launch, stderr, proc_root="/proc", locks_path="/proc/locks"):
    fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o644)
    announced = False
    while True:
        if launch.reason == "signal":
            return fd, False
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return fd, True
        except BlockingIOError:
            holder = ancestor_lock_holder(lock_path, proc_root, locks_path)
            if holder is not None:
                say(stderr,
                    "SIMULATOR_LOCK ancestor pid=%d already holds %s; refusing to wait. "
                    "Do not start this launcher under flock." % (holder, lock_path))
                launch.reason = "nested"
                return fd, False
            if not announced:
                say(stderr, "waiting for %s" % lock_path)
                announced = True
            time.sleep(0.2)


def release_lock(fd):
    try:
        fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)


def run(argv, docker=None, lock_path=LOCK_PATH, meminfo_path="/proc/meminfo",
        proc_root="/proc", environ=None, cwd=None, stderr=None, locks_path="/proc/locks",
        slice_path=DEFAULT_SLICE_CGROUP):
    timeout, command = parse_args(argv)
    stderr = stderr or sys.stderr
    env = dict(os.environ if environ is None else environ)
    problem = option_error(env)
    if problem:
        say(stderr, "SIMULATOR_LIMIT " + problem)
        return EXIT_LIMIT
    cwd = cwd or os.getcwd()
    if not command:
        sdk = env.get("PLAYDATE_SDK_PATH") or ""
        binary = Path(sdk) / "bin" / SIMULATOR_BIN_NAME
        if not binary.is_file():
            say(stderr, "SIMULATOR_LIMIT missing %s" % binary)
            return EXIT_LIMIT
        command = default_command(sdk, [])
    fake_home = env.get("PLAYDATE_SIM_HOME") or DEFAULT_HOME
    ensure_fake_home(fake_home, env.get("HOME") or str(Path.home()))
    docker = docker or real_docker
    launch = Launch(docker)
    previous = install_handlers(launch)
    fd = None
    held = False
    try:
        fd, held = acquire_lock(lock_path, launch, stderr, proc_root, locks_path)
        if not held:
            if launch.reason == "nested":
                return EXIT_NESTED
            return signal_exit(launch, stderr)
        return execute(
            launch, docker, command, env, cwd, fake_home, timeout,
            proc_root, meminfo_path, stderr, slice_path)
    finally:
        if held and fd is not None:
            release_lock(fd)
        elif fd is not None:
            os.close(fd)
        restore_handlers(previous)


def main(argv=None):
    return run(sys.argv[1:] if argv is None else argv)


if __name__ == "__main__":
    sys.exit(main())
