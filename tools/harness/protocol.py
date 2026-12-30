"""Versioned, exclusively owned Simulator mailbox. No Simulator dependencies.

Runtime replies (ready.json, result.json, rejected.json, runtime-error.json,
heartbeat.json, and every other file publish() writes) stay plain JSON. The
runtime writes name.sha256, the lowercase hex SHA-256 of the exact body
bytes, and then renames the body into place.

Client.read returns a pending result.json only when that digest matches.
An empty body, a truncated body, or a same-id body whose bytes do not match
is not a reply yet, and send() keeps waiting. A JSON object with no digest
is still a reply, so host fault injection keeps working. A digest-less body
that does not parse is malformed.

Journey drivers call Client.ready, Client.send, Client.recover,
Client.quiesce, and Client.close. Leave the live result.json unread.

switchzone <zone-key> is a harness command, not a debug teleport. From the
overworld it calls switchZone(key) and then change("overworld", {respawn =
true}), which is the production zone switch. The autopilot result line is
"switchzone <stableID>". One argument, and WorldDeltas.describeZone must
know the key.
"""
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import time
import uuid

PROTOCOL = 1


def shared_lock_directory():
    """Directory for the machine-wide harness flocks.

    Darwin keeps /private/tmp. Linux uses /tmp, which is the same role.
    Callers must not create a /private tree to imitate a Mac.
    """
    if sys.platform == 'darwin':
        return Path('/private/tmp')
    return Path('/tmp')


class ProtocolError(RuntimeError):
    pass


INT32_TAG = '__harness_int32_v1'
INT32_RESERVED_PREFIX = '__harness_int32'
INT32_MIN, INT32_MAX = -(1 << 31), (1 << 31) - 1
EXACT_SMALL_INTEGER_LIMIT = 1 << 24


def encode_wire_values(value):
    """Protocol-v1 value extension: preserve native int32 through SDK float32 JSON.

    The tag is generated only here. Caller-supplied reserved objects are rejected
    rather than interpreted as an escape hatch. Regular strings are untouched.
    """
    if value is None or type(value) in (bool, str):
        return value
    if type(value) is int:
        if not INT32_MIN <= value <= INT32_MAX:
            raise ProtocolError('integer outside native signed-int32 bounds')
        if value <= -EXACT_SMALL_INTEGER_LIMIT or value >= EXACT_SMALL_INTEGER_LIMIT:
            return {INT32_TAG: str(value)}
        return value
    if type(value) is float:
        if not math.isfinite(value):
            raise ProtocolError('nonfinite numeric command value')
        if value <= -EXACT_SMALL_INTEGER_LIMIT or value >= EXACT_SMALL_INTEGER_LIMIT:
            raise ProtocolError('large floating command value is not a native int32')
        return value
    if type(value) in (list, tuple):
        return [encode_wire_values(item) for item in value]
    if type(value) is dict:
        for key in value:
            if type(key) is not str:
                raise ProtocolError('command object keys must be strings')
            if key.startswith(INT32_RESERVED_PREFIX):
                raise ProtocolError('reserved harness integer tag collision')
        return {key: encode_wire_values(item) for key, item in value.items()}
    raise ProtocolError('unsupported command value type: ' + type(value).__name__)


def encode_commands(commands):
    if type(commands) not in (list, tuple):
        raise ProtocolError('commands must be an array')
    # Fixture seeds are integers, not numeric-looking floats/strings/bools. The
    # runtime additionally validates tagged values and exact-small JSON numbers.
    for command in commands:
        if type(command) is not dict:
            continue
        if command.get('op') == 'fixture':
            options = command.get('options', {})
            if type(options) is dict and 'seed' in options and type(options['seed']) is not int:
                raise ProtocolError('fixture seed requires a native Python integer')
        if command.get('op') == 'seed':
            args = command.get('args', [])
            if type(args) in (list, tuple) and args and type(args[0]) not in (str, int):
                raise ProtocolError('seed argument requires an integer or canonical integer text')
    return encode_wire_values(commands)


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    with temporary.open('w', encoding='utf-8') as stream:
        # SDK JSON's \u escape path can emit non-UTF8 single bytes (e.g. E9).
        # Publish literal UTF8 so accented production text survives exactly.
        json.dump(value, stream, sort_keys=True, ensure_ascii=False)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


class OwnerLock:
    def __init__(self, path, history=False):
        self.history = history
        self.path = Path(path)
        self.stream = None

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.stream = (os.fdopen(os.open(self.path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600), 'a+')
                       if self.history else self.path.open('a+'))
        try:
            (fcntl.lockf if self.history else fcntl.flock)(self.stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            self.stream.close()
            raise ProtocolError('run already has an owner') from error
        self.stream.seek(0)
        self.stream.truncate()
        json.dump({'pid': os.getpid()}, self.stream)
        self.stream.flush()
        return self

    def __exit__(self, *args):
        (fcntl.lockf if self.history else fcntl.flock)(self.stream, fcntl.LOCK_UN)
        self.stream.close()


class Client:
    def __init__(self, data_dir, build_id, session_id, evidence_dir, owner=None):
        self.data = Path(data_dir)
        self._owns_lock = owner is None
        self.owner = owner or OwnerLock(self.data / 'owner.lock')
        if self._owns_lock:
            self.owner.__enter__()
        if (self.owner.path.resolve() != (self.data / 'owner.lock').resolve()
                or self.owner.stream is None or self.owner.stream.closed):
            raise ProtocolError('client requires the live owner lock for this Data directory')
        self.evidence = Path(evidence_dir)
        self.identity = {'protocol': PROTOCOL, 'build_id': build_id, 'session_id': session_id}
        self.sequence = 0
        self._pending_id = None
        self._quiescent_result = None
        self._runtime_failure = None
        self.history = None

    def close(self):
        if self._owns_lock and self.owner.stream is not None and not self.owner.stream.closed:
            self.owner.__exit__()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def _check_owner(self):
        if self.owner.stream is None or self.owner.stream.closed:
            raise ProtocolError('client owner lock is no longer held')

    def _check_runtime_failure(self):
        if self._runtime_failure is None:
            failure = self.read('runtime-error.json')
            if failure is None:
                return
            if not isinstance(failure.get('error'), str):
                raise ProtocolError('malformed runtime-error.json: error string required')
            self._runtime_failure = failure
            atomic_json(self.evidence / 'runtime-error.json', failure)
        raise ProtocolError('runtime error: ' + self._runtime_failure['error'])

    def envelope(self, **values):
        return dict(self.identity, **values)

    def _digest_matches(self, digest, raw):
        if len(digest) != 64 or any(character not in '0123456789abcdef' for character in digest):
            return False
        return hashlib.sha256(raw).hexdigest() == digest

    def _decode_body(self, filename, raw):
        if raw == b'':
            return None
        try:
            value = json.loads(raw.decode('utf-8'))
        except (UnicodeDecodeError, ValueError) as error:
            return error
        if not isinstance(value, dict):
            raise ProtocolError(f'malformed {filename}: object required')
        return value

    def read(self, filename):
        path = self.data / filename
        if not path.exists():
            return None
        try:
            raw = path.read_bytes()
        except OSError:
            return None
        parsed = self._decode_body(filename, raw)
        digest_path = Path(str(path) + '.sha256')
        if digest_path.exists():
            try:
                digest = digest_path.read_text(encoding='utf-8').strip()
            except OSError:
                digest = ''
            if not self._digest_matches(digest, raw):
                # A torn or not-yet-renamed body is not a reply. A finished
                # JSON object with a different id stays visible so a stale
                # reply can be archived and a host fault injection can fail.
                if isinstance(parsed, Exception) or parsed is None:
                    return None
                if filename == 'result.json' and parsed.get('id') == self._pending_id:
                    return None
        elif isinstance(parsed, Exception):
            raise ProtocolError(f'malformed {filename}: {parsed}') from parsed
        elif parsed is None:
            raise ProtocolError(f'malformed {filename}: empty reply')
        if isinstance(parsed, Exception):
            raise ProtocolError(f'malformed {filename}: {parsed}') from parsed
        if parsed is None:
            raise ProtocolError(f'malformed {filename}: empty reply')
        for key, value in self.identity.items():
            if parsed.get(key) != value:
                raise ProtocolError(f'{filename}: wrong {key}')
        return parsed

    def ready(self, timeout=15):
        self._check_owner()
        deadline = time.monotonic() + timeout
        try:
            while time.monotonic() < deadline:
                if self.history:
                    self.history.startup_poll(deadline)
                result = self.read('ready.json')
                if result:
                    if result.get('status') != 'ready':
                        raise ProtocolError('runtime not ready')
                    if self.history and not self.history.startup_serviced:
                        raise ProtocolError('runtime ready without startup history barrier')
                    if self.history and (self.read('journey-history-pause.json') is not None
                            or (self.data / 'journey-history-ack.json').exists()):
                        raise ProtocolError('runtime ready before startup acknowledgement consumed')
                    atomic_json(self.evidence / 'ready.json', result)
                    return result
                time.sleep(.05)
            ready_path = self.data / 'ready.json'
            if ready_path.exists():
                try:
                    text = ready_path.read_text(encoding='utf-8')
                    if text == '':
                        raise ProtocolError('malformed ready.json: empty reply')
                    json.loads(text)
                except ProtocolError:
                    raise
                except (UnicodeDecodeError, ValueError, OSError) as error:
                    raise ProtocolError(f'malformed ready.json: {error}') from error
            raise ProtocolError('ready handshake timed out')
        except BaseException:
            if self.history:
                self.history.failed = True
            raise

    def send(self, commands, timeout=60, max_frames=1800):
        self._check_owner()
        self._check_runtime_failure()
        if self._quiescent_result is not None:
            raise ProtocolError('runtime is quiescent; start a new session')
        if self._pending_id is not None:
            raise ProtocolError('unconfirmed pending request; recover or close this client before sending')
        if self.history:
            self.history.before_send()
        wire_commands = encode_commands(commands)
        if type(max_frames) is not int or not 1 <= max_frames <= 18000:
            raise ProtocolError('max_frames requires an integer in 1..18000')
        self.sequence += 1
        request_id = f'{self.sequence:05d}-{uuid.uuid4().hex}'
        request = self.envelope(id=request_id, commands=wire_commands, max_frames=max_frames)
        atomic_json(self.evidence / f'{self.sequence:05d}-request.json', request)
        self._pending_id = request_id
        atomic_json(self.data / 'request.json', request)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.history:
                self.history.check()
            self._check_runtime_failure()
            rejected = self.read('rejected.json')
            if rejected and rejected.get('id') == request_id:
                self._pending_id = None
                raise ProtocolError(f"runtime rejected request: {rejected.get('error')}")
            result = self.read('result.json')
            if result:
                if result.get('id') != request_id:
                    # Old replies are never accepted; archive for diagnosis and keep waiting.
                    atomic_json(self.evidence / 'stale-result.json', result)
                else:
                    atomic_json(self.evidence / f'{self.sequence:05d}-result.json', result)
                    if result.get('status') in ('error', 'timeout', 'cancelled'):
                        self._pending_id = None
                    if result.get('status') != 'ok':
                        raise ProtocolError(f"runtime {result.get('status')}: {result.get('error', '')}")
                    entries = result.get('results')
                    if not isinstance(entries, list) or len(entries) != len(commands):
                        raise ProtocolError('incomplete per-command results')
                    for position, entry in enumerate(entries, 1):
                        if not isinstance(entry, dict) or entry.get('command') != position or entry.get('status') != 'ok':
                            raise ProtocolError('invalid per-command result')
                    if not isinstance(result.get('snapshot'), dict):
                        raise ProtocolError('missing final snapshot')
                    self._pending_id = None
                    if result.get('quiescent') is True:
                        self._quiescent_result = result
                    if self.history and not self._quiescent_result:
                        self.history.completed(result, deadline)
                    return result
            time.sleep(.025)
        if self.history:
            self.history.failed = True
            raise ProtocolError('journey command timed out; stop owned runtime without reset or replay')
        atomic_json(self.data / 'cancel.json', self.envelope(id=request_id))
        # Cancellation is a protocol barrier. Never issue another request until acknowledged.
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            result = self.read('result.json')
            if result and result.get('id') == request_id and result.get('status') == 'cancelled':
                atomic_json(self.evidence / f'{self.sequence:05d}-result.json', result)
                self._pending_id = None
                raise ProtocolError('command timed out; cancellation acknowledged')
            time.sleep(.025)
        score = ''
        path = self.data / 'contract-progress.json'
        if path.exists():
            try:
                row = json.loads(path.read_text(encoding='utf-8'))
            except (ValueError, OSError):
                row = None
            if isinstance(row, dict) and row.get('status') in ('scored', 'returned'):
                atomic_json(self.evidence / 'contract-score.json', row)
                score = (f"; contract {row.get('status')} ok={row.get('ok')} passed={row.get('passed')} "
                         f"failed={row.get('failed')} heap_kib={row.get('heap_kib')}")
        raise ProtocolError('command timed out; cancellation unconfirmed; terminate owned runtime' + score)

    def recover(self, timeout=5):
        """Confirm pending termination, then reset the actual runtime before reuse."""
        self._check_owner()
        if self.history:
            raise ProtocolError('history journey cannot recover/reset; stop owned runtime')
        self._check_runtime_failure()
        request_id = self._pending_id
        if request_id is not None:
            atomic_json(self.data / 'cancel.json', self.envelope(id=request_id))
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                try:
                    result = self.read('result.json')
                except ProtocolError:
                    result = None  # corrupted reply may be replaced by real runtime
                if (result and result.get('id') == request_id
                        and result.get('status') in ('ok', 'error', 'timeout', 'cancelled')):
                    atomic_json(self.evidence / f'{self.sequence:05d}-recovery-terminal.json', result)
                    self._pending_id = None
                    break
                time.sleep(.025)
            if self._pending_id is not None:
                raise ProtocolError('recovery unconfirmed; terminate owned runtime and close client')
        try:
            return self.send([{'op': 'fixture', 'options': {'seed': 0}}], timeout=timeout)
        except BaseException:
            # Even a terminal failure to reset does not establish a safe
            # baseline. Keep this client blocked until another recovery/close.
            self._pending_id = self._pending_id or 'unconfirmed-recovery-reset'
            raise

    def quiesce(self):
        """Freeze the producer after its final completed frame and publications."""
        self._check_owner()
        if self._quiescent_result is not None:
            return self._quiescent_result
        result = self.send(['quiesce'], timeout=5, max_frames=180)
        if result.get('quiescent') is not True:
            raise ProtocolError('missing quiescent acknowledgement')
        return result
