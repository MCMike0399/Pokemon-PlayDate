"""Saved journey legs, geometry preflight, and acceptance rules.

A leg file is the only input to a replay. The result hash covers the command
transcript. Acceptance mode rejects fixture, teleport, and debug commands.
Prep mode may start a bounded number of direct battles and still rejects the
other three.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid

from tools.harness.protocol import ProtocolError, atomic_json
from tools.harness.restarting import kill_owned_process, process_alive
from tools.harness.starter_journeys import COLUMNS, DRIVERS

DIRECTIONS = {'up': (0, -1), 'down': (0, 1), 'left': (-1, 0), 'right': (1, 0)}
FACINGS = frozenset(DIRECTIONS)
LEG_KEYS = frozenset({
    'schema', 'kind', 'id', 'starter', 'seed', 'mode', 'prep_battle_cap',
    'start', 'waypoints', 'commands',
})
START_KEYS = frozenset({'zone', 'x', 'y', 'facing'})
POINT_KEYS = frozenset({'zone', 'x', 'y'})
ALLOWED = frozenset({'press', 'wait', 'hold', 'release', 'gamestate'})
NAMED = {
    'fixture': 'fixture',
    'seed': 'fixture',
    'warp': 'teleport',
    'move': 'teleport',
    'teleport': 'teleport',
}
PROJECT = Path(__file__).resolve().parents[2]


class RecoveryError(ProtocolError):
    def __init__(self, reason, detail, errors=None):
        self.reason = reason
        self.errors = list(errors or [])
        super().__init__(detail)


def canonical_bytes(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()


def transcript_bytes(leg, rows):
    header = {
        'kind': 'leg', 'id': leg['id'], 'starter': leg['starter'],
        'seed': leg['seed'], 'mode': leg['mode'],
    }
    lines = [canonical_bytes(header)]
    lines.extend(canonical_bytes(row) for row in rows)
    return b'\n'.join(lines) + b'\n'


def result_hash(payload):
    return hashlib.sha256(payload).hexdigest()


def command_op(command):
    if isinstance(command, str):
        parts = command.split()
        if not parts:
            raise RecoveryError('command', 'empty command')
        return parts[0]
    if isinstance(command, dict):
        op = command.get('op')
        if not isinstance(op, str) or not op:
            raise RecoveryError('command', 'command op is missing')
        return op
    raise RecoveryError('command', 'command must be a string or an object')


def canonical_command(command):
    if isinstance(command, str):
        return ' '.join(command.split())
    if isinstance(command, dict):
        return json.loads(canonical_bytes(command).decode())
    raise RecoveryError('command', 'command must be a string or an object')


def policy_block(leg, command):
    op = command_op(command)
    if op in ALLOWED:
        return None
    if op == 'battle':
        return None if leg['mode'] == 'prep' else 'debug'
    return NAMED.get(op, 'debug')


def _integer(value, name):
    if type(value) is not int:
        raise RecoveryError('leg', f'{name} must be an integer')
    return value


def _point(value, name, facing=False):
    keys = START_KEYS if facing else POINT_KEYS
    if not isinstance(value, dict) or set(value) != keys:
        raise RecoveryError('leg', f'{name} fields are invalid')
    if not isinstance(value['zone'], str) or not value['zone']:
        raise RecoveryError('leg', f'{name} zone is missing')
    _integer(value['x'], name + ' x')
    _integer(value['y'], name + ' y')
    if facing and value['facing'] not in FACINGS:
        raise RecoveryError('leg', f'{name} facing is invalid')
    return value


def parse_leg(data):
    if not isinstance(data, dict) or set(data) != LEG_KEYS:
        raise RecoveryError('leg', 'leg fields are invalid')
    if data['schema'] != 1 or data['kind'] != 'journey-leg':
        raise RecoveryError('leg', 'leg schema is invalid')
    if not isinstance(data['id'], str) or not data['id']:
        raise RecoveryError('leg', 'leg id is missing')
    if data['starter'] not in DRIVERS:
        raise RecoveryError('leg', 'starter must be charmander, squirtle or bulbasaur')
    _integer(data['seed'], 'seed')
    if data['mode'] not in {'acceptance', 'prep'}:
        raise RecoveryError('leg', 'mode must be acceptance or prep')
    cap = _integer(data['prep_battle_cap'], 'prep_battle_cap')
    if cap < 0:
        raise RecoveryError('leg', 'prep_battle_cap must be zero or more')
    start = _point(data['start'], 'start', facing=True)
    if not isinstance(data['waypoints'], list) or not data['waypoints']:
        raise RecoveryError('leg', 'waypoints are missing')
    waypoints = [_point(point, 'waypoint') for point in data['waypoints']]
    if not isinstance(data['commands'], list) or not data['commands']:
        raise RecoveryError('leg', 'commands are missing')
    commands = [canonical_command(command) for command in data['commands']]
    for command in commands:
        command_op(command)
    return {
        'schema': 1,
        'kind': 'journey-leg',
        'id': data['id'],
        'starter': data['starter'],
        'seed': data['seed'],
        'mode': data['mode'],
        'prep_battle_cap': cap,
        'start': start,
        'waypoints': waypoints,
        'commands': commands,
    }


def load_leg(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise RecoveryError('leg', 'leg file is missing')
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, UnicodeError, ValueError) as error:
        raise RecoveryError('leg', 'leg file is not JSON') from error
    return parse_leg(data)


def save_leg(path, leg):
    atomic_json(Path(path), parse_leg(leg))


class Grid:
    def __init__(self, zone, rows):
        if not rows or any(len(row) != len(rows[0]) for row in rows):
            raise RecoveryError('geometry', f'{zone} collision is not rectangular')
        if any(any(cell not in '#.' for cell in row) for row in rows):
            raise RecoveryError('geometry', f'{zone} collision uses an unknown cell')
        self.zone = zone
        self.rows = tuple(rows)
        self.width = len(rows[0])
        self.height = len(rows)

    def contains(self, x, y):
        return 0 <= x < self.width and 0 <= y < self.height

    def open_cell(self, x, y):
        return self.contains(x, y) and self.rows[y][x] == '.'


def load_geometry(path=None):
    """Load Pallet Town from the live source collision grid.

    A 1 in that grid is blocked. parcel_journey compares it with
    int(not land_passable). The reviewed parcel_authored.json grid is retired.
    """
    path = Path(path) if path else PROJECT / 'Source' / 'data' / 'zRemainder' / 'PalletTown.json'
    data = json.loads(path.read_text(encoding='utf-8'))
    rows = []
    for row in data['collision']:
        if any(cell not in (0, 1) for cell in row):
            raise RecoveryError('geometry', 'Pallet Town collision is not 0 or 1')
        rows.append(''.join('#' if cell else '.' for cell in row))
    return {'pallet_town': Grid('pallet_town', rows)}


def _point_key(point):
    return (point['zone'], point['x'], point['y'])


def preflight(leg, geometry):
    errors = []
    known = {_point_key(point) for point in leg['waypoints']}
    if _point_key(leg['start']) not in known:
        errors.append('start is not a waypoint')
    for index, point in enumerate(leg['waypoints']):
        grid = geometry.get(point['zone'])
        label = f'waypoint {index} {point["zone"]} {point["x"]},{point["y"]}'
        if grid is None:
            errors.append(f'{label} is not in the geometry')
        elif not grid.contains(point['x'], point['y']):
            errors.append(f'{label} is outside the map')
        elif not grid.open_cell(point['x'], point['y']):
            errors.append(f'{label} is solid')
    if errors:
        raise RecoveryError('geometry', '; '.join(errors), errors)


def check_policy(leg):
    blocked = []
    battles = 0
    for index, command in enumerate(leg['commands']):
        reason = policy_block(leg, command)
        if reason:
            blocked.append((reason, f'command {index} is a {reason}'))
        if command_op(command) == 'battle':
            battles += 1
    if battles > leg['prep_battle_cap']:
        blocked.append(('prep-cap', f'prep battles {battles} exceed cap {leg["prep_battle_cap"]}'))
    if blocked:
        raise RecoveryError(blocked[0][0], '; '.join(item[1] for item in blocked), [item[1] for item in blocked])


class GridWorld:
    def __init__(self, geometry, zone, x, y, facing):
        self.geometry = geometry
        self.zone = zone
        self.x = x
        self.y = y
        self.facing = facing

    def _place(self, kind, **extra):
        observed = {'kind': kind, 'zone': self.zone, 'x': self.x, 'y': self.y, 'facing': self.facing}
        observed.update(extra)
        return observed

    def apply(self, command):
        if isinstance(command, str):
            parts = command.split()
            if len(parts) == 2 and parts[0] == 'press' and parts[1] in DIRECTIONS:
                dx, dy = DIRECTIONS[parts[1]]
                self.facing = parts[1]
                grid = self.geometry.get(self.zone)
                nx, ny = self.x + dx, self.y + dy
                if grid is not None and grid.open_cell(nx, ny):
                    self.x, self.y = nx, ny
                return self._place('step')
            if len(parts) == 2 and parts[0] == 'wait' and parts[1].isdigit() and int(parts[1]) >= 1:
                return self._place('wait')
            if len(parts) == 2 and parts[0] in {'hold', 'release'} and (parts[1] in DIRECTIONS or parts[1] in {'a', 'b'}):
                return self._place(parts[0])
            if len(parts) == 3 and parts[0] == 'battle' and parts[1] and parts[2].isdigit() and 1 <= int(parts[2]) <= 100:
                return self._place('battle', species=parts[1], level=int(parts[2]))
            if command == 'gamestate':
                return self._place('boot')
        raise RecoveryError('command', f'unsupported command: {command!r}')


def _write_bytes(path, payload):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    temporary.write_bytes(payload)
    os.replace(temporary, path)


def _load_progress(path, leg):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        return []
    try:
        packet = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, UnicodeError, ValueError) as error:
        raise RecoveryError('resume', 'progress file is not JSON') from error
    if not isinstance(packet, dict) or packet.get('id') != leg['id'] or packet.get('starter') != leg['starter']:
        raise RecoveryError('resume', 'progress leg does not match the file')
    rows = packet.get('rows')
    if not isinstance(rows, list):
        raise RecoveryError('resume', 'progress rows are missing')
    if len(rows) > len(leg['commands']):
        raise RecoveryError('resume', 'progress is longer than the leg')
    for index, row in enumerate(rows):
        if not isinstance(row, dict) or row.get('index') != index:
            raise RecoveryError('resume', 'progress index does not match the leg')
        if row.get('command') != leg['commands'][index]:
            raise RecoveryError('resume', 'progress commands do not match the leg file')
        observed = row.get('observation')
        if not isinstance(observed, dict) or any(key not in observed for key in ('zone', 'x', 'y', 'facing')):
            raise RecoveryError('resume', 'progress observation is missing')
    return rows


def _check_landings(leg, rows):
    known = {_point_key(point) for point in leg['waypoints']}
    errors = []
    for row in rows:
        observed = row['observation']
        key = (observed.get('zone'), observed.get('x'), observed.get('y'))
        if key not in known:
            errors.append(f'step {row["index"]} landed on {key[0]} {key[1]},{key[2]}')
    if errors:
        raise RecoveryError('geometry', '; '.join(errors), errors)


def replay(path, geometry, transcript_path, progress_path=None, stop_after=None):
    """Read a saved leg and execute its remaining commands.

    A progress file continues a partial run. The result hash covers the full
    transcript, so a finished resume matches a fresh replay of the same file.
    """
    leg = load_leg(path)
    check_policy(leg)
    preflight(leg, geometry)
    if stop_after is not None and (type(stop_after) is not int or stop_after < 1):
        raise RecoveryError('leg', 'stop_after must be a positive integer')
    rows = _load_progress(progress_path, leg) if progress_path else []
    if rows:
        last = rows[-1]['observation']
        world = GridWorld(geometry, last['zone'], last['x'], last['y'], last['facing'])
    else:
        start = leg['start']
        world = GridWorld(geometry, start['zone'], start['x'], start['y'], start['facing'])
    limit = len(leg['commands']) if stop_after is None else min(len(leg['commands']), stop_after)
    while len(rows) < limit:
        index = len(rows)
        command = leg['commands'][index]
        observation = world.apply(command)
        row = {'index': index, 'command': command, 'observation': observation}
        _check_landings(leg, [row])
        rows.append(row)
        if progress_path:
            atomic_json(Path(progress_path), {
                'schema': 1, 'id': leg['id'], 'starter': leg['starter'], 'rows': rows,
            })
    payload = transcript_bytes(leg, rows)
    _write_bytes(transcript_path, payload)
    return {
        'id': leg['id'],
        'starter': leg['starter'],
        'mode': leg['mode'],
        'steps': len(rows),
        'x': world.x,
        'y': world.y,
        'result_hash': result_hash(payload),
        'transcript': str(transcript_path),
    }


def stable_view(snapshot):
    player = snapshot.get('player') if isinstance(snapshot.get('player'), dict) else {}
    title = snapshot.get('title') if isinstance(snapshot.get('title'), dict) else {}
    return {
        'root': snapshot.get('root'),
        'stack': snapshot.get('stack'),
        'zone': snapshot.get('zone'),
        'overworld': snapshot.get('overworld'),
        'player': {
            'x': player.get('x'),
            'y': player.get('y'),
            'facing': player.get('facing'),
            'settled': player.get('settled'),
        },
        'title_phase': title.get('phase'),
    }


def boot_leg():
    """One gamestate command. Smoke asserts overworld>dialog at tick 1.

    This build can still be on the title screen there. The boot leg records
    the live stack instead of sending that assert, a fixture, or intro skip.
    """
    return {
        'schema': 1,
        'kind': 'journey-leg',
        'id': 'boot-observe',
        'starter': 'squirtle',
        'seed': 42,
        'mode': 'acceptance',
        'prep_battle_cap': 0,
        'start': {'zone': 'pallet_town', 'x': 5, 'y': 6, 'facing': 'down'},
        'waypoints': [{'zone': 'pallet_town', 'x': 5, 'y': 6}],
        'commands': ['gamestate'],
    }


def _expect(condition, reason, detail):
    if not condition:
        raise RecoveryError(reason, detail)


def _reject(path, geometry, transcript, reason):
    try:
        replay(path, geometry, transcript)
    except RecoveryError as error:
        _expect(error.reason == reason, 'proof', f'wanted {reason}, got {error.reason}: {error}')
        _expect(not Path(transcript).exists(), 'proof', f'{reason} wrote a transcript')
        return
    raise RecoveryError('proof', f'{reason} was accepted')


def _finish(proc):
    if proc.poll() is None:
        proc.kill()
        proc.wait(timeout=1)


def _wait_file(path, proc, detail):
    deadline = time.monotonic() + 2
    while not Path(path).is_file():
        if proc.poll() is not None or time.monotonic() > deadline:
            raise RecoveryError('kill', detail)
        time.sleep(0.02)


def prove_kill(output):
    import signal
    ignorer = (
        'import pathlib, signal, sys, time\n'
        'signal.signal(signal.SIGTERM, signal.SIG_IGN)\n'
        'pathlib.Path(sys.argv[1]).write_text("ready")\n'
        'time.sleep(120)\n'
    )
    ready = Path(output) / 'leader.ready'
    leader = subprocess.Popen([sys.executable, '-c', ignorer, str(ready)], start_new_session=True)
    try:
        _wait_file(ready, leader, 'leader did not install the SIGTERM ignore')
        os.killpg(leader.pid, signal.SIGTERM)
        time.sleep(0.2)
        _expect(process_alive(leader.pid), 'kill', 'SIGTERM killed a process that ignores it')
        kill_owned_process(leader, grace=0.3)
        _expect(leader.poll() is not None and not process_alive(leader.pid), 'kill', 'leader still alive after helper')
    except BaseException:
        _finish(leader)
        raise
    child_ready = Path(output) / 'child.ready'
    pid_path = Path(output) / 'child.pid'
    parent = (
        'import pathlib, subprocess, sys\n'
        'child = subprocess.Popen([sys.executable, "-c", sys.argv[2], sys.argv[3]])\n'
        'pathlib.Path(sys.argv[1]).write_text(str(child.pid))\n'
        'child.wait()\n'
    )
    child_proc = subprocess.Popen(
        [sys.executable, '-c', parent, str(pid_path), ignorer, str(child_ready)],
        start_new_session=True)
    try:
        _wait_file(pid_path, child_proc, 'child pid was not published')
        _wait_file(child_ready, child_proc, 'child did not install the SIGTERM ignore')
        child_pid = int(pid_path.read_text())
        os.kill(child_pid, signal.SIGTERM)
        time.sleep(0.2)
        _expect(process_alive(child_pid), 'kill', 'SIGTERM killed the child that ignores it')
        _expect(process_alive(child_proc.pid), 'kill', 'session leader died before the helper ran')
        kill_owned_process(child_proc, grace=0.3)
        deadline = time.monotonic() + 1
        while process_alive(child_pid) and time.monotonic() < deadline:
            time.sleep(0.02)
        _expect(not process_alive(child_proc.pid), 'kill', 'session leader still alive')
        _expect(not process_alive(child_pid), 'kill', 'child that ignored SIGTERM still alive')
    except BaseException:
        _finish(child_proc)
        raise
    keeper = subprocess.Popen(['sleep', '30'])
    victim = subprocess.Popen(['sleep', '30'])
    try:
        kill_owned_process(victim, grace=0.3)
        _expect(not process_alive(victim.pid), 'kill', 'same-group victim still alive')
        _expect(process_alive(keeper.pid), 'kill', 'same-group keeper was signaled')
    finally:
        _finish(keeper)
        _finish(victim)
    return {
        'sigterm_ignored_then_killed': True,
        'group_child_killed': True,
        'caller_group_preserved': True,
    }


def _prep_leg(count, cap):
    return {
        'schema': 1,
        'kind': 'journey-leg',
        'id': f'prep-{count}',
        'starter': 'charmander',
        'seed': 42,
        'mode': 'prep',
        'prep_battle_cap': cap,
        'start': {'zone': 'pallet_town', 'x': 5, 'y': 6, 'facing': 'down'},
        'waypoints': [{'zone': 'pallet_town', 'x': 5, 'y': 6}],
        'commands': [f'battle rattata {index}' for index in range(2, 2 + count)],
    }


def prove_host(output):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    geometry = load_geometry()
    hashes = {}
    for starter, driver in DRIVERS.items():
        path = output / f'{starter}.leg.json'
        save_leg(path, driver())
        first = replay(path, geometry, output / f'{starter}-a.jsonl')
        second = replay(path, geometry, output / f'{starter}-b.jsonl')
        _expect(first['result_hash'] == second['result_hash'], 'proof', f'{starter} replay hash changed')
        _expect((output / f'{starter}-a.jsonl').read_bytes() == (output / f'{starter}-b.jsonl').read_bytes(),
                'proof', f'{starter} transcripts differ')
        _expect(first['x'] == COLUMNS[starter] and first['y'] == 6, 'proof', f'{starter} did not land on its column')
        hashes[starter] = first['result_hash']
    _expect(len(set(hashes.values())) == 3, 'proof', 'starter result hashes are not distinct')

    mutated_path = output / 'mutated.leg.json'
    mutated = load_leg(output / 'bulbasaur.leg.json')
    mutated['commands'] = mutated['commands'][:-1]
    save_leg(mutated_path, mutated)
    changed = replay(mutated_path, geometry, output / 'mutated.jsonl')
    _expect(changed['result_hash'] != hashes['bulbasaur'], 'proof', 'editing the leg file left the hash unchanged')

    base = load_leg(output / 'charmander.leg.json')
    samples = (
        ('fixture.leg.json', {**base, 'commands': [{'op': 'fixture', 'options': {'intro': 'skip'}}]}, 'fixture'),
        ('warp.leg.json', {**base, 'commands': ['warp 1 1']}, 'teleport'),
        ('move.leg.json', {**base, 'commands': ['move right 4']}, 'teleport'),
        ('debug.leg.json', {**base, 'commands': ['debug open']}, 'debug'),
        ('intro.leg.json', {**base, 'commands': ['intro skip']}, 'debug'),
        ('battle.leg.json', {**base, 'commands': ['battle rattata 3']}, 'debug'),
        ('encounters.leg.json', {**base, 'commands': ['encounters off']}, 'debug'),
        ('seed.leg.json', {**base, 'commands': ['seed 1']}, 'fixture'),
        ('face.leg.json', {**base, 'commands': ['face up']}, 'debug'),
        ('mash.leg.json', {**base, 'commands': ['mash a 4']}, 'debug'),
    )
    for name, leg, reason in samples:
        path = output / name
        save_leg(path, leg)
        _reject(path, geometry, output / (name + '.jsonl'), reason)

    solid = load_leg(output / 'charmander.leg.json')
    solid['waypoints'] = [{'zone': 'pallet_town', 'x': 0, 'y': 6}, {'zone': 'pallet_town', 'x': 99, 'y': 6}]
    solid['start'] = {'zone': 'pallet_town', 'x': 0, 'y': 6, 'facing': 'down'}
    solid_path = output / 'solid.leg.json'
    save_leg(solid_path, solid)
    try:
        replay(solid_path, geometry, output / 'solid.jsonl')
    except RecoveryError as error:
        _expect(error.reason == 'geometry', 'proof', f'geometry reason was {error.reason}')
        _expect(len(error.errors) == 2, 'proof', f'geometry errors were {error.errors}')
        _expect(not (output / 'solid.jsonl').exists(), 'proof', 'solid preflight wrote a transcript')
    else:
        raise RecoveryError('proof', 'solid waypoints were accepted')

    over = output / 'prep-over.leg.json'
    save_leg(over, _prep_leg(3, 2))
    _reject(over, geometry, output / 'prep-over.jsonl', 'prep-cap')
    under = output / 'prep-under.leg.json'
    save_leg(under, _prep_leg(2, 2))
    capped = replay(under, geometry, output / 'prep-a.jsonl')
    capped_again = replay(under, geometry, output / 'prep-b.jsonl')
    _expect(capped['result_hash'] == capped_again['result_hash'], 'proof', 'prep replay hash changed')

    progress = output / 'resume-progress.json'
    partial = replay(output / 'bulbasaur.leg.json', geometry, output / 'partial.jsonl', progress, stop_after=2)
    _expect(partial['steps'] == 2, 'proof', 'partial leg did not stop at 2')
    resumed = replay(output / 'bulbasaur.leg.json', geometry, output / 'resume.jsonl', progress)
    fresh = replay(output / 'bulbasaur.leg.json', geometry, output / 'fresh.jsonl')
    _expect(resumed['result_hash'] == fresh['result_hash'] == hashes['bulbasaur'], 'proof', 'resume hash diverged')
    again = replay(output / 'bulbasaur.leg.json', geometry, output / 'resume-again.jsonl', progress)
    _expect(again['result_hash'] == hashes['bulbasaur'], 'proof', 'second resume hash diverged')

    killed = prove_kill(output)
    rejected = [reason for _, _, reason in samples]
    report = {
        'status': 'VERIFIED', 'hashes': hashes, 'prep_hash': capped['result_hash'],
        'kill': killed, 'rejected': rejected, 'geometry': 'Source/data/zRemainder/PalletTown.json',
        'executor': 'GridWorld',
    }
    atomic_json(output / 'host-proof.json', report)
    return report


def _snapshot(output):
    path = Path(output) / '00001-result.json'
    if path.is_symlink() or not path.is_file():
        detail = _simulator_detail(output)
        raise RecoveryError('simulator', 'missing command result ' + detail)
    result = json.loads(path.read_text(encoding='utf-8'))
    if result.get('status') != 'ok' or not isinstance(result.get('snapshot'), dict):
        raise RecoveryError('simulator', 'command result was not ok')
    if not result['snapshot'].get('root'):
        raise RecoveryError('simulator', 'snapshot has no root')
    return result['snapshot']


def _simulator_detail(output):
    chunks = []
    for name in ('outcome.json', 'simulator.log'):
        path = Path(output) / name
        if path.is_file():
            chunks.append(path.read_text(encoding='utf-8', errors='replace')[-400:])
    return ' '.join(chunks)[-800:]


def _run_simulator_once(scenario, output):
    output = Path(output)
    if output.exists():
        raise RecoveryError('simulator', 'simulator output already exists')
    script = (
        '. tools/cloud/env.sh\n'
        'exec python3 tools/harness/run.py --scenario "$1" --output "$2" '
        '--ready-timeout 90 --timeout 60\n'
    )
    proc = subprocess.Popen(
        ['bash', '-c', script, 'bash', str(scenario), str(output)],
        cwd=PROJECT, start_new_session=True)
    try:
        code = proc.wait(timeout=240)
    except subprocess.TimeoutExpired as error:
        kill_owned_process(proc, grace=1)
        raise RecoveryError('simulator', 'simulator run timed out and was killed') from error
    if proc.poll() is None:
        kill_owned_process(proc, grace=1)
    if code != 0:
        raise RecoveryError('simulator', f'simulator exited {code} ' + _simulator_detail(output))
    return _snapshot(output)


def _run_simulator(scenario, output):
    """Launch one isolated Simulator run.

    A second boot in the same proof has failed inside dev/catalog.lua with
    "not enough memory" while the first boot reached gamestate. That catalog
    path belongs to M1-HARNESS. One fresh directory is the retry.
    """
    last = None
    for attempt in (1, 2):
        target = output if attempt == 1 else Path(str(output) + '-retry')
        try:
            return _run_simulator_once(scenario, target)
        except RecoveryError as error:
            last = error
            text = str(error)
            if 'not enough memory' not in text and 'timed out' not in text:
                raise
    raise last


def prove_simulator(output):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    sdk = Path.home() / 'Developer' / 'PlaydateSDK' / 'bin' / 'PlaydateSimulator'
    if not sdk.is_file():
        report = {'status': 'INCONCLUSIVE', 'reason': 'Playdate SDK is not installed'}
        atomic_json(output / 'sim-proof.json', report)
        return report
    geometry = load_geometry()
    leg_path = output / 'boot.leg.json'
    save_leg(leg_path, boot_leg())
    leg = load_leg(leg_path)
    check_policy(leg)
    preflight(leg, geometry)
    scenario = output / 'boot-scenario.json'
    atomic_json(scenario, {'commands': leg['commands']})
    hashes = []
    views = []
    ticks = []
    for index in (1, 2):
        snapshot = _run_simulator(scenario, output / f'sim-{index}')
        view = stable_view(snapshot)
        rows = [{'index': 0, 'command': 'gamestate', 'observation': view}]
        payload = transcript_bytes(leg, rows)
        _write_bytes(output / f'sim-{index}-transcript.jsonl', payload)
        hashes.append(result_hash(payload))
        views.append(view)
        ticks.append(snapshot.get('tick'))
    matched = hashes[0] == hashes[1]
    report = {
        'status': 'VERIFIED' if matched else 'NOT VERIFIED',
        'result_hash': hashes[0] if matched else None,
        'hashes': hashes,
        'views': views,
        'ticks': ticks,
        'hash_excludes': ['tick'],
        'preflight_zone': 'pallet_town',
        'observed_zone': views[0].get('zone'),
        'smoke_stack_expected': 'overworld>dialog',
        'smoke_would_fail': views[0].get('stack') != 'overworld>dialog',
        'workaround': 'boot leg sends gamestate and records the live stack',
        'retried': any((output / f'sim-{index}-retry').exists() for index in (1, 2)),
    }
    atomic_json(output / 'sim-proof.json', report)
    if not matched:
        raise RecoveryError('simulator', 'simulator replay hash changed')
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description='Replay a saved journey leg and check acceptance rules.')
    parser.add_argument('--prove-host', action='store_true')
    parser.add_argument('--prove-sim', action='store_true')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args(argv)
    if not args.prove_host and not args.prove_sim:
        parser.error('pass --prove-host, --prove-sim, or both')
    output = args.output or Path('/tmp') / f'w0-5-journey-{uuid.uuid4().hex}'
    report = {}
    try:
        if args.prove_host:
            report['host'] = prove_host(output / 'host')
        if args.prove_sim:
            report['simulator'] = prove_simulator(output / 'sim')
    except RecoveryError as error:
        print(json.dumps({'ok': False, 'reason': error.reason, 'detail': str(error), 'output': str(output)}))
        return 1
    print(json.dumps({'ok': True, 'output': str(output), 'report': report}, sort_keys=True))
    return 0


if __name__ == '__main__':
    sys.exit(main())
