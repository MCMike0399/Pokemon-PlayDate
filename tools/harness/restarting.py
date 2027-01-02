"""Owned multi-process jobs. No Simulator or filesystem work at import time."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import zlib

from tools.harness.journey_client import JourneyClient
from tools.harness.protocol import Client, ProtocolError, atomic_json

# Only these protocol publications are removed between stopped processes.
TRANSIENT = frozenset({'ready.json', 'heartbeat.json', 'request.json', 'result.json',
                       'rejected.json', 'cancel.json', 'runtime-error.json', 'captures-final.json',
                       'catalog-invariance-before.json', 'catalog-invariance-after.json',
                       'journey-history-pause.json', 'journey-history-ack.json', 'journey-startup-request.json'})


class UnconfirmedExit(ProtocolError):
    """Keep private Data when its owned producer cannot be confirmed dead."""


class _BootRetry(Exception):
    """The launcher died before ready.json. The menu save can be tried once more."""

    def __init__(self, error):
        self.error = error


def _resume_shape(resume):
    receipt = resume.get('receipt') if isinstance(resume, dict) else None
    digest = receipt.get('sha256') if isinstance(receipt, dict) else ''
    saves = resume.get('saves') if isinstance(resume, dict) else None
    build = resume.get('build_id') if isinstance(resume, dict) else None
    session = resume.get('session_id') if isinstance(resume, dict) else None
    if (not isinstance(resume, dict) or set(resume) != {'build_id', 'session_id', 'receipt', 'saves'}
            or not isinstance(build, str) or not build or any(char.isspace() for char in build)
            or not isinstance(session, str) or not session or any(char.isspace() for char in session)
            or not isinstance(receipt, dict) or set(receipt) != {'path', 'sha256'}
            or not isinstance(receipt.get('path'), str) or not receipt['path']
            or not isinstance(digest, str) or len(digest) != 64
            or any(char not in '0123456789abcdef' for char in digest)
            or not isinstance(saves, str) or not saves):
        raise ProtocolError('resume_from requires the menu-save build, session, receipt, and save directory')


def validate(scenario, qualification=False):
    if 'processes' not in scenario:
        return
    if qualification or any(key in scenario for key in ('commands', 'requests', 'journey', 'outputs')):
        raise ProtocolError('processes cannot mix with commands/requests/journey/outputs/qualification')
    if set(scenario) - {'processes', 'initial_save', 'resume_from'}:
        raise ProtocolError('unknown process scenario fields')
    if 'resume_from' in scenario:
        _resume_shape(scenario['resume_from'])
    from tools.harness.brock_journey import MAX_PROCESS_GROUPS
    groups = scenario['processes']
    if not isinstance(groups, list) or not 2 <= len(groups) <= MAX_PROCESS_GROUPS:
        raise ProtocolError('processes requires 2..%d process groups' % MAX_PROCESS_GROUPS)
    first = groups[0].get('journey', {}) if isinstance(groups[0], dict) else {}
    resume = scenario.get('resume_from')
    if resume is not None and (first.get('name') != 'brock-continue' or first.get('segment') != 'brock'):
        raise ProtocolError('Brock resume must start from the menu save')
    if first.get('name') == 'midgame-natural':
        from tools.harness.midgame_journey import validate_scenario
        validate_scenario(scenario)
        return
    if first.get('name') == 'vermilion-natural':
        starting = scenario.get('initial_save', {})
        if (not isinstance(starting, dict) or set(starting) != {'milestone', 'starter'}
                or starting['milestone'] not in {'5.3', '5.4'}
                or starting['starter'] != first.get('starter', 'squirtle')):
            raise ProtocolError('Vermilion requires its Cerulean save or an earned checkpoint')
        # Exact slot hashes and the accepted Cerulean origin are checked before boot.
    for index, group in enumerate(groups):
        if not isinstance(group, dict) or set(group) - {'restart', 'requests', 'journey', 'outputs'}:
            raise ProtocolError('invalid process group fields')
        if (index == 0 and 'restart' in group) or (index > 0 and group.get('restart') is not True):
            raise ProtocolError('each later process group requires restart:true; first cannot restart')
        if ('requests' in group) == ('journey' in group):
            raise ProtocolError('process group requires exactly one of requests or known journey')
        if 'requests' in group:
            requests = group['requests']
            if not isinstance(requests, list) or not requests or any(not isinstance(value, list) or not value for value in requests):
                raise ProtocolError('process requests requires nonempty command arrays')
        else:
            journey=group['journey']
            allowed={'name','starter','seed','max_actions','max_steps','max_encounters','location','training_level','max_training_battles','max_capture_attempts','max_blackouts','evolution_policy','fossil','max_transitions','max_puzzle_attempts','case','supplementary','segment'}
            if isinstance(journey,dict) and isinstance(journey.get('name'),str) and journey['name'].startswith('vermilion-'):
                allowed = allowed | {'content_scope', 'vermilion_actions','collection_steps','collection_battles','collection_phase_battles','collection_balls','collection_ball_stock','collection_balls_per_battle','collection_money_reserve'}
            if not isinstance(journey,dict) or set(journey)-allowed or journey.get('name') not in {'brock-natural','brock-continue','npc-motion-save','npc-motion-continue','cerulean-natural','cerulean-continue','vermilion-natural','vermilion-continue','vermilion-supplementary','vermilion-supplementary-continue'}:
                raise ProtocolError('unknown or malformed process journey')
            name=journey['name']
            if 'segment' in journey and (not name.startswith('brock') or journey.get('segment') != 'brock'):
                raise ProtocolError('segment is only the Brock menu-save route')
            if not name.startswith('vermilion-') and set(journey) & {'max_puzzle_attempts','case','supplementary'}:
                raise ProtocolError('Vermilion options cannot mix with earlier journeys')
            if name.startswith('npc-motion'):
                if set(journey)&{'training_level','max_training_battles','max_capture_attempts','max_blackouts','evolution_policy'}:raise ProtocolError('Brock options cannot mix with NPC motion')
                from tools.harness.motion_journey import validate_config
                validate_config(journey)
                if name=='npc-motion-save' and index!=0:
                    raise ProtocolError('motion Save must be first process')
                if name=='npc-motion-continue' and (index==0 or groups[index-1].get('journey',{}).get('name') not in {'npc-motion-save','npc-motion-continue'}):
                    raise ProtocolError('motion Continue requires prior saved motion receipt')
            elif name.startswith('vermilion-'):
                from tools.harness.vermilion_journey import validate_process_journey
                validate_process_journey(journey,index,groups[index-1].get('journey',{}) if index else {})
            elif name.startswith('cerulean-'):
                from tools.harness.cerulean_journey import validate_process_journey
                validate_process_journey(journey,index,groups[index-1].get('journey',{}) if index else {})
            else:
                if set(journey)&{'fossil','max_transitions'}:raise ProtocolError('Cerulean options cannot mix with Brock')
                if 'location' in journey:raise ProtocolError('location is only supported for NPC motion')
                if journey.get('evolution_policy','accept')not in {'accept','cancel'}:raise ProtocolError('invalid Brock evolution policy')
                if name=='brock-natural' and index!=0:
                    raise ProtocolError('new-game journey must be first process')
                if name=='brock-continue' and index==0 and resume is None:
                    raise ProtocolError('Continue journey requires prior saved journey receipt')
                if name=='brock-continue' and index>0 and groups[index-1].get('journey',{}).get('name') not in {'brock-natural','brock-continue'}:
                    raise ProtocolError('Continue journey requires prior saved journey receipt')
                for name,low,high in [('seed',-2147483648,2147483647),('max_actions',1,20000),('max_steps',1,5000),('max_encounters',1,64),('training_level',8,20),('max_training_battles',1,256),('max_capture_attempts',1,24),('max_blackouts',0,2)]:
                    if name in journey and (type(journey[name]) is not int or not low<=journey[name]<=high):
                        raise ProtocolError('invalid process journey bound: '+name)
                if journey.get('starter','squirtle')not in {'squirtle','bulbasaur','charmander'}:raise ProtocolError('Brock journey requires an original Kanto starter')
        outputs = group.get('outputs', [])
        if not isinstance(outputs, list):
            raise ProtocolError('process outputs requires an array')
        for value in outputs:
            if not isinstance(value, str) or not value or Path(value).is_absolute() or '..' in Path(value).parts:
                raise ProtocolError('invalid process output path')



def _brock_phase_names():
    from tools.harness.brock_journey import LEGACY_SEGMENTS, PHASE_NAMES
    return set(PHASE_NAMES).union(LEGACY_SEGMENTS)


def _hex_token(value, length):
    return (isinstance(value, str) and len(value) == length
            and all(char in '0123456789abcdef' for char in value))


def packet_keys_ok(packet):
    """Base receipt keys stay required. Brock may add resume fields beside state."""
    base = {'schema', 'kind', 'build_id', 'session_id', 'state'}
    if not isinstance(packet, dict) or not base <= set(packet):
        return False
    extra = set(packet) - base
    if not extra:
        return True
    allowed = {'segment', 'segment_complete', 'witnesses', 'parent_session_id',
               'lineage_head', 'source_sha256', 'pdx_sha256', 'sdk_version',
               'dev_sha256'}
    if packet.get('kind') != 'brock-saved' or extra - allowed:
        return False
    if 'segment' in packet and packet['segment'] not in _brock_phase_names():
        return False
    if 'segment_complete' in packet and type(packet['segment_complete']) is not bool:
        return False
    if 'parent_session_id' in packet:
        parent = packet['parent_session_id']
        if not isinstance(parent, str) or not parent or any(char.isspace() for char in parent):
            return False
    if 'lineage_head' in packet and not _hex_token(packet['lineage_head'], 40):
        return False
    if 'source_sha256' in packet and not _hex_token(packet['source_sha256'], 64):
        return False
    if 'pdx_sha256' in packet and not _hex_token(packet['pdx_sha256'], 64):
        return False
    if 'sdk_version' in packet:
        sdk = packet['sdk_version']
        if not isinstance(sdk, str) or not sdk or any(char.isspace() for char in sdk) or len(sdk) > 32:
            return False
    # dev_sha256 is lineage only. It never decides whether a save resumes.
    if 'dev_sha256' in packet and not _hex_token(packet['dev_sha256'], 64):
        return False
    if 'witnesses' in packet:
        witnesses = packet['witnesses']
        names = {'capture', 'preparation_switch', 'forest_potion'}
        if (not isinstance(witnesses, dict) or set(witnesses) != names
                or any(type(value) is not bool for value in witnesses.values())):
            return False
    return True


def source_hash_of(build_id):
    """Source half of revision:source. HEAD is not part of the game identity."""
    if not isinstance(build_id, str) or build_id.count(':') != 1:
        return None
    _head, source = build_id.split(':')
    if not _hex_token(source, 64):
        return None
    return source


def lineage_head_of(build_id):
    if not isinstance(build_id, str) or build_id.count(':') != 1:
        return None
    head, _source = build_id.split(':')
    if not _hex_token(head, 40):
        return None
    return head


def _sdk_text(value):
    return isinstance(value, str) and bool(value) and not any(char.isspace() for char in value) and len(value) <= 32


# pdxinfo carries the session bundle id and the compiler clock. The imported
# harness_build module carries HEAD, the session, and the output path. Neither
# is the game the save ran.
_PDX_SKIP = {'pdxinfo'}
_PDZ_SKIP = {'dev/harness_build'}


def _pdz_entries(data):
    if not data.startswith(b'Playdate PDZ'):
        raise ValueError('not a pdz')
    pos = 16
    entries = []
    while pos < len(data):
        if pos + 4 > len(data):
            raise ValueError('truncated pdz')
        pos += 4
        end = data.find(b'\0', pos)
        if end < 0:
            raise ValueError('truncated pdz name')
        name = data[pos:end].decode('utf-8')
        pos = end + 1
        if pos % 4:
            pos += 4 - (pos % 4)
        if pos + 4 > len(data):
            raise ValueError('truncated pdz size')
        size = int.from_bytes(data[pos:pos + 4], 'little')
        pos += 4
        inflater = zlib.decompressobj()
        body = inflater.decompress(data[pos:])
        inflater.flush()
        consumed = len(data) - pos - len(inflater.unused_data)
        if consumed <= 0 or len(body) != size:
            raise ValueError('pdz inflate mismatch')
        entries.append((name, body))
        pos += consumed
    if pos != len(data):
        raise ValueError('pdz trailing bytes')
    return entries


def pdx_digest(bundle, shipped=False):
    """Hash the compiled game. Identity stamps are omitted so HEAD can move.

    shipped=True also omits every dev/ entry. The harness bundle compiles
    Source/dev/harness.lua into main.pdz, so a dev-only edit changes the
    legacy digest and must not refuse a save. A non-dev byte still does.
    """
    root = Path(bundle)
    if root.is_symlink() or not root.is_dir():
        raise ProtocolError('compiled pdx is missing')
    digest = hashlib.sha256()
    files = [path for path in root.rglob('*') if path.is_file() and not path.is_symlink()]
    for path in sorted(files, key=lambda item: item.relative_to(root).as_posix()):
        relative = path.relative_to(root).as_posix()
        if relative in _PDX_SKIP or (shipped and _dev_relative(relative)):
            continue
        raw = path.read_bytes()
        if raw.startswith(b'Playdate PDZ'):
            try:
                entries = _pdz_entries(raw)
            except (ValueError, UnicodeError) as error:
                raise ProtocolError('compiled pdx is unreadable') from error
            for name, body in entries:
                if name in _PDZ_SKIP or (shipped and _dev_relative(name)):
                    continue
                digest.update(relative.encode())
                digest.update(b'\0')
                digest.update(name.encode())
                digest.update(b'\0')
                digest.update(body)
                digest.update(b'\0')
        else:
            digest.update(relative.encode())
            digest.update(b'\0')
            digest.update(raw)
            digest.update(b'\0')
    return digest.hexdigest()


def _dev_relative(relative):
    return relative == 'dev' or relative.startswith('dev/')


def _source_files(source_dir):
    root = Path(source_dir)
    if root.is_symlink() or not root.is_dir():
        raise ProtocolError('shipped Source is missing')
    files = []
    for path in sorted(root.rglob('*')):
        if path.is_symlink() or not path.is_file():
            continue
        relative = path.relative_to(root).as_posix()
        if _dev_relative(relative) or relative.startswith('data/harness-suite-source/'):
            continue
        files.append((relative, path))
    return files


def shipped_source_digest(source_dir, original_pdxinfo=None):
    """Hash Source without Source/dev. Session pdxinfo is put back first."""
    digest = hashlib.sha256()
    for relative, path in _source_files(source_dir):
        if relative == 'pdxinfo' and original_pdxinfo is not None:
            data = original_pdxinfo.encode() if isinstance(original_pdxinfo, str) else original_pdxinfo
        else:
            data = path.read_bytes()
        digest.update(('Source/' + relative).encode())
        digest.update(b'\0')
        digest.update(data)
    return digest.hexdigest()


def dev_source_digest(source_dir):
    """Hash Source/dev for the lineage. harness_build.lua is per session."""
    root = Path(source_dir)
    if root.is_symlink() or not root.is_dir():
        return None
    digest = hashlib.sha256()
    found = False
    for path in sorted(root.rglob('*')):
        if path.is_symlink() or not path.is_file():
            continue
        relative = path.relative_to(root).as_posix()
        if not relative.startswith('dev/') or relative == 'dev/harness_build.lua':
            continue
        found = True
        digest.update(('Source/' + relative).encode())
        digest.update(b'\0')
        digest.update(path.read_bytes())
    if not found:
        return None
    return digest.hexdigest()


def shipped_game_from_tree(source_dir, bundle, sdk, original_pdxinfo=None):
    if not _sdk_text(sdk):
        return None
    try:
        source = shipped_source_digest(source_dir, original_pdxinfo)
        pdx = pdx_digest(bundle, shipped=True)
    except (OSError, ProtocolError):
        return None
    if not (_hex_token(source, 64) and _hex_token(pdx, 64)):
        return None
    return {'source_sha256': source, 'pdx_sha256': pdx, 'sdk_version': sdk}


def current_shipped_game(metadata):
    """Shipped Source, shipped pdx, and SDK of the build that is about to run."""
    if not isinstance(metadata, dict):
        return None
    bundle = metadata.get('bundle')
    if not isinstance(bundle, str) or not bundle:
        return None
    root = Path(bundle).parent
    staged = root / 'Source'
    project = metadata.get('project')
    original = metadata.get('original_pdxinfo')
    if staged.is_dir() and not staged.is_symlink():
        return shipped_game_from_tree(staged, bundle, metadata.get('sdk_version'), original)
    if isinstance(project, str) and (Path(project) / 'Source').is_dir():
        return shipped_game_from_tree(Path(project) / 'Source', bundle, metadata.get('sdk_version'))
    return None


def _producer_root(receipt_path):
    path = Path(receipt_path) if receipt_path is not None else None
    if path is None:
        return None
    process_dir = path.parent
    processes = process_dir.parent
    run_root = processes.parent
    if processes.name != 'processes' or not process_dir.name.isdigit():
        return None
    return run_root


def saved_shipped_game(packet, receipt_path):
    """Shipped triple of the run that wrote the receipt.

    A legacy receipt stores the full Source fingerprint and the pdx digest
    that includes dev/harness. Those stamps still have to match the producer
    files, so a swapped pdx is refused. The value compared to the new build
    is recomputed with dev left out. A receipt that carries dev_sha256 already
    stores the shipped triple; the producer files must match it, and the dev
    hash itself is not compared.
    """
    if not isinstance(packet, dict):
        return None
    root = _producer_root(receipt_path)
    if root is None:
        return None
    build_path = root / 'build.json'
    bundle = root / 'Harness.pdx'
    source_dir = root / 'Source'
    if any(path.is_symlink() for path in (build_path, bundle, source_dir)):
        return None
    if not build_path.is_file() or not bundle.is_dir() or not source_dir.is_dir():
        return None
    try:
        meta = json.loads(build_path.read_text())
    except (OSError, UnicodeError, ValueError):
        return None
    if not isinstance(meta, dict) or not _sdk_text(meta.get('sdk_version')):
        return None
    full = source_hash_of(packet.get('build_id'))
    recorded = meta.get('source_sha256')
    if not full or (recorded is not None and recorded != full):
        return None
    legacy = 'dev_sha256' not in packet
    if legacy:
        stamped = packet.get('source_sha256')
        if stamped is not None and stamped != full:
            return None
        if packet.get('sdk_version') not in (None, meta.get('sdk_version')):
            return None
        if packet.get('pdx_sha256') is not None:
            try:
                if packet.get('pdx_sha256') != pdx_digest(bundle):
                    return None
            except ProtocolError:
                return None
    try:
        shipped = shipped_game_from_tree(source_dir, bundle, meta.get('sdk_version'), meta.get('original_pdxinfo'))
    except (OSError, ProtocolError):
        return None
    if shipped is None:
        return None
    if not legacy:
        if packet.get('source_sha256') != shipped['source_sha256']:
            return None
        if packet.get('pdx_sha256') != shipped['pdx_sha256']:
            return None
        if packet.get('sdk_version') != shipped['sdk_version']:
            return None
    return shipped


def _explicit_game(packet):
    """Identity stored on a receipt. Incomplete records fall through to the pdx."""
    if not isinstance(packet, dict):
        return None
    source = packet.get('source_sha256') or source_hash_of(packet.get('build_id'))
    pdx = packet.get('pdx_sha256')
    sdk = packet.get('sdk_version')
    if not (_hex_token(source, 64) and _hex_token(pdx, 64) and _sdk_text(sdk)):
        return None
    claimed = source_hash_of(packet.get('build_id'))
    if claimed and claimed != source:
        return None
    return {'source_sha256': source, 'pdx_sha256': pdx, 'sdk_version': sdk}


def _producer_game(receipt_path, packet):
    """Old Brock receipts name only HEAD:source. The pdx and SDK sit beside it."""
    path = Path(receipt_path) if receipt_path is not None else None
    if path is None:
        return None
    process_dir = path.parent
    processes = process_dir.parent
    run_root = processes.parent
    if processes.name != 'processes' or not process_dir.name.isdigit():
        return None
    build_path = run_root / 'build.json'
    bundle = run_root / 'Harness.pdx'
    if build_path.is_symlink() or not build_path.is_file() or bundle.is_symlink() or not bundle.is_dir():
        return None
    try:
        meta = json.loads(build_path.read_text())
    except (OSError, UnicodeError, ValueError):
        return None
    source = source_hash_of(packet.get('build_id'))
    recorded = meta.get('source_sha256')
    if not source or (recorded is not None and recorded != source):
        return None
    sdk = meta.get('sdk_version')
    if not _sdk_text(sdk):
        return None
    try:
        pdx = pdx_digest(bundle)
    except ProtocolError:
        return None
    return {'source_sha256': source, 'pdx_sha256': pdx, 'sdk_version': sdk}


def current_game(metadata):
    """What this process compiled: Source hash, pdx hash, SDK version."""
    if not isinstance(metadata, dict):
        return None
    source = metadata.get('source_sha256') or source_hash_of(metadata.get('build_id'))
    sdk = metadata.get('sdk_version')
    if not _hex_token(source, 64) or not _sdk_text(sdk):
        return None
    claimed = source_hash_of(metadata.get('build_id'))
    if claimed and claimed != source:
        return None
    pdx = metadata.get('pdx_sha256')
    if not _hex_token(pdx, 64):
        bundle = metadata.get('bundle')
        if not bundle:
            return None
        try:
            pdx = pdx_digest(bundle)
        except ProtocolError:
            return None
        metadata['pdx_sha256'] = pdx
    return {'source_sha256': source, 'pdx_sha256': pdx, 'sdk_version': sdk}


def saved_game(packet, receipt_path):
    return _explicit_game(packet) or _producer_game(receipt_path, packet)


def _same_build(packet, metadata, receipt_path=None):
    """Brock continues on the same Source, pdx, and SDK. Other journeys keep HEAD and the session."""
    if not isinstance(packet, dict):
        return False
    if packet.get('kind') != 'brock-saved':
        if packet.get('build_id') != metadata.get('build_id'):
            return False
        return packet.get('session_id') == metadata.get('session_id')
    saved = saved_game(packet, receipt_path)
    current = current_game(metadata)
    if saved and current and saved == current:
        return True
    # Source/dev/harness.lua is inside the harness pdx. A dev-only edit changes
    # the full fingerprint and the legacy digest. The shipped Source, the pdx
    # with dev/ left out, and the SDK are the save. dev_sha256 is not compared.
    shipped_saved = saved_shipped_game(packet, receipt_path)
    shipped_current = current_shipped_game(metadata)
    return bool(shipped_saved and shipped_current and shipped_saved == shipped_current)


def read_receipt(reference, metadata):
    if not isinstance(reference,dict) or set(reference)!={'path','sha256'}:
        raise ProtocolError('missing prior immutable journey receipt')
    path=Path(reference['path'])
    if path.is_symlink() or not path.is_file():raise ProtocolError('missing prior immutable journey receipt')
    raw=path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=reference['sha256']:raise ProtocolError('prior journey receipt changed')
    try:packet=json.loads(raw)
    except (UnicodeDecodeError,ValueError) as error:raise ProtocolError('malformed prior journey receipt')from error
    if not packet_keys_ok(packet) or packet['schema']!=1 or packet['kind'] not in {'brock-saved','npc-motion-saved','cerulean-saved','vermilion-saved','midgame-saved'} or not _same_build(packet, metadata, path):
        raise ProtocolError('wrong-build or malformed prior journey receipt')
    if packet["kind"] == "midgame-saved":
        from tools.harness.midgame_journey import validate_receipt_state
        validate_receipt_state(packet["state"])
    if packet["kind"]=="vermilion-saved":
        from tools.harness.vermilion_journey import validate_receipt_state
        validate_receipt_state(packet["state"])
    if packet["kind"]=="cerulean-saved":
        from tools.harness.cerulean_journey import validate_receipt_state
        validate_receipt_state(packet["state"])
    if packet["kind"]=="npc-motion-saved":
        from tools.harness.motion_journey import validate_receipt_state
        validate_receipt_state(packet["state"])
    return packet


def check_owner(owner, data):
    if owner.path.resolve() != (data / 'owner.lock').resolve() or owner.stream is None or owner.stream.closed:
        raise ProtocolError('restart requires the same live private owner lock')


def stop_owned(process, owner, data):
    """SIGTERM, then wait for docker stop. SIGKILL only after that wait.

    The capped launcher handles SIGTERM with docker stop -t 2 and docker rm.
    A 3s wait expired on the fat slices and the following SIGKILL was return -9.
    """
    check_owner(owner, data)
    if process.poll() is None:
        from tools.harness.run import SIMULATOR_SHUTDOWN_SECONDS
        process.terminate()
        try:
            process.wait(timeout=SIMULATOR_SHUTDOWN_SECONDS)
        except subprocess.TimeoutExpired:
            process.kill()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired as error:
                raise UnconfirmedExit("owned Simulator exit unconfirmed; private Data retained") from error
    if process.poll() is None:
        raise UnconfirmedExit('owned Simulator exit unconfirmed; private Data retained')
    return process.returncode


def process_alive(pid):
    """True while the pid exists, including a zombie that has not been reaped."""
    if type(pid) is not int or pid <= 0:
        raise ProtocolError('owned process pid is missing')
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _direct_child(pid):
    path = Path(f'/proc/{pid}/status')
    try:
        text = path.read_text()
    except OSError as error:
        raise ProtocolError('cannot confirm owned process parent') from error
    ppid = None
    for line in text.splitlines():
        if line.startswith('PPid:'):
            ppid = int(line.split()[1])
    if ppid != os.getpid():
        raise ProtocolError('refusing to signal a process this owner did not spawn')


def _signal_owned(pid, pgid, sig):
    try:
        if pgid == os.getpgrp():
            os.kill(pid, sig)
        else:
            os.killpg(pgid, sig)
    except ProcessLookupError:
        return


def _process_state(pid):
    try:
        text = Path(f'/proc/{pid}/status').read_text()
    except OSError:
        return 'gone'
    for line in text.splitlines():
        if line.startswith('State:'):
            return line.split()[1]
    return 'unknown'


def _wait_until_stopped(pid, grace):
    """True when the pid is still running after grace. A zombie counts as stopped."""
    deadline = time.monotonic() + grace
    while _process_state(pid) not in {'gone', 'Z'}:
        if time.monotonic() >= deadline:
            return True
        time.sleep(0.02)
    return False


def _signal_if_ours(pid, pgid, sig):
    if _process_state(pid) == 'gone':
        return
    _direct_child(pid)
    try:
        current = os.getpgid(pid)
    except ProcessLookupError:
        return
    if current != pgid:
        raise ProtocolError('owned process group changed')
    _signal_owned(pid, pgid, sig)


def kill_owned_process(process, grace=0.4):
    """Kill a process this owner spawned and confirm the pid is gone.

    Signals go out only while the pid is still our child, including a zombie
    that has not been reaped. A session leader's group is signaled so a child
    that ignores SIGTERM dies. A process in the caller's group is signaled by
    pid only. The pid is not signaled after it has been reaped.
    """
    pid = getattr(process, 'pid', None)
    if type(pid) is not int or pid <= 0:
        raise ProtocolError('owned process pid is missing')
    if process.poll() is not None:
        return process.returncode
    if sys.platform != 'linux':
        process.kill()
        try:
            process.wait(timeout=max(grace, 0.1))
        except subprocess.TimeoutExpired as error:
            raise UnconfirmedExit('owned process still alive after SIGKILL') from error
        return process.returncode
    if _process_state(pid) == 'gone':
        process.wait(timeout=max(grace, 0.1))
        return process.poll()
    _direct_child(pid)
    try:
        pgid = os.getpgid(pid)
    except ProcessLookupError:
        process.wait(timeout=max(grace, 0.1))
        return process.poll()
    _signal_if_ours(pid, pgid, signal.SIGTERM)
    if _wait_until_stopped(pid, grace):
        _signal_if_ours(pid, pgid, signal.SIGKILL)
    elif _process_state(pid) == 'Z' and pgid != os.getpgrp():
        _signal_if_ours(pid, pgid, signal.SIGKILL)
    if _wait_until_stopped(pid, grace) and _process_state(pid) not in {'gone', 'Z'}:
        raise UnconfirmedExit('owned process still alive after SIGKILL')
    try:
        process.wait(timeout=max(grace, 0.1))
    except subprocess.TimeoutExpired as error:
        raise UnconfirmedExit('owned process still alive after SIGKILL') from error
    if process_alive(pid):
        raise UnconfirmedExit('owned process still alive after SIGKILL')
    return process.returncode


def clear_handshake(data, owner):
    check_owner(owner, data)
    for name in sorted(TRANSIENT):
        for path in (data / name, data / (name + '.tmp')):
            # Refuse directory/symlink substitution rather than traverse it.
            if path.is_symlink() or (path.exists() and not path.is_file()):
                raise ProtocolError('invalid transient protocol path: ' + path.name)
            path.unlink(missing_ok=True)
    if (data / 'ready.json').exists():
        raise ProtocolError('stale ready handshake remains')


def durable_hashes(data):
    result = {}
    for path in sorted(data.rglob('*')):
        relative = path.relative_to(data)
        if path.is_symlink():
            raise ProtocolError('private Data contains symlink: ' + relative.as_posix())
        name = relative.as_posix()
        if relative.parts[0] == 'recent' or name in {'owner.lock', 'trace.jsonl', 'captures.jsonl', 'boot-trace.tsv'}:
            continue
        if name in TRANSIENT or name in {item + '.tmp' for item in TRANSIENT}:
            continue
        # Boot refreshes handshake files and the checksums beside them.
        # Those checksums are not the save.
        if name.endswith('.sha256') and name[:-len('.sha256')] in TRANSIENT:
            continue
        if path.is_file():
            result[relative.as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def archive_generation(data, output, evidence, trace_start):
    # Called only after confirmed process exit; producers cannot overwrite copies.
    # Opening and closing another descriptor for a POSIX-locked inode releases
    # this process's record lock. Never read the live fence during archival.
    shutil.copytree(data, evidence / 'runtime-data',
                    ignore=lambda directory, names: {'owner.lock'} if Path(directory) == data else set())
    trace = data / 'trace.jsonl'
    content = trace.read_bytes() if trace.exists() else b''
    if trace_start > len(content):
        raise ProtocolError('runtime trace was truncated across restart')
    (evidence / 'trace.jsonl').write_bytes(content[trace_start:])
    if (output / 'frames').exists():
        shutil.move(str(output / 'frames'), evidence / 'frames')
    (output / 'frames').mkdir()
    for name in ('captures.json', 'catalog.json', 'artifact-finalization.json'):
        path = output / name
        if path.exists():
            shutil.move(str(path), evidence / name)
    return len(content)


def import_chain_save(scenario, project, data, output):
    spec = scenario.get('initial_save')
    if spec is None:
        return None
    if (not isinstance(spec, dict) or set(spec) not in ({'milestone', 'starter'}, {'milestone', 'starter', 'resume'})
            or spec['milestone'] not in {'5.2', '5.3', '5.4', '5.5a', '5.5b'}
            or spec['starter'] not in {'bulbasaur', 'squirtle', 'charmander'}):
        raise ProtocolError('unknown starting save')
    first = scenario['processes'][0]['journey']
    expected = spec['milestone']
    if expected in {'5.5a', '5.5b'} and first.get('name') != 'midgame-natural':
        raise ProtocolError('accepted midgame starting save requires its next midgame packet')
    if first.get('name') == 'midgame-natural':
        from tools.harness.midgame_journey import validate_scenario
        validate_scenario(scenario)
    if first.get('name') == 'vermilion-natural' and expected not in {'5.3', '5.4'}:
        raise ProtocolError('Vermilion must start from Cerulean or its earned checkpoint')
    if (first.get('name') not in {'cerulean-natural', 'vermilion-natural', 'midgame-natural'}
            or first.get('starter') != spec['starter'] or spec['milestone'] != expected):
        raise ProtocolError('starting save does not match journey')
    manifest = json.loads((project / 'docs/validation/chain-saves.json').read_text())
    records = [row for row in manifest['saves'] if row['starter'] == spec['starter']
               and row['from_milestone'] == spec['milestone']]
    if len(records) != 1:
        raise ProtocolError('starting save requires exactly one chain record')
    record = records[0]
    if first['name'] == 'midgame-natural':
        from tools.harness.midgame_journey import validate_chain_record
        validate_chain_record(record, spec, project)
        if spec['milestone'] in {'5.5a', '5.5b'}:
            record = dict(record, accepted_boundary=accepted_midgame_boundary(record, project))
    if first['name'] == 'vermilion-natural':
        origin = record
        if spec['milestone'] == '5.4':
            if record.get('resume_checkpoint') is not True or record.get('origin_milestone') != '5.3':
                raise ProtocolError('in-progress save lacks its Cerulean origin')
            origin = next(row for row in manifest['saves']
                          if row['starter'] == spec['starter'] and row['from_milestone'] == '5.3')
        proof = json.loads((project / 'docs/validation/cerulean-acceptance-20261028.json').read_text())
        if (proof.get('milestone_accepted') is not True or proof.get('milestone') != '5.3'
                or origin.get('accepted_commit') != proof.get('accepted_main_code')
                or origin.get('accepted_source_sha256') != proof.get('source_sha256')
                or not any(row.get('starter') == spec['starter'] for row in proof.get('starters', []))):
            raise ProtocolError('starting save lacks accepted Cerulean proof')
    if 'resume' in spec:
        if first.get('name') != 'midgame-natural':
            raise ProtocolError('partial checkpoint resume is only supported for midgame')
        return import_midgame_partial(spec, first, record, project, data, output)
    if len(record['files']) != 2 or {item['file'] for item in record['files']} != {'adventure.a.json', 'adventure.b.json'}:
        raise ProtocolError('starting save must include both exact slots')
    contents = {}
    for item in record['files']:
        name = item['file']
        if name not in {'adventure.a.json', 'adventure.b.json'}:
            raise ProtocolError('unexpected starting save file')
        slot = Path(record['directory']) / name
        if slot.is_symlink() or not slot.is_file():
            raise ProtocolError('invalid accepted starting slot')
        content = slot.read_bytes()
        if hashlib.sha256(content).hexdigest() != item['sha256']:
            raise ProtocolError('accepted starting save checksum changed')
        contents[name] = content
    for name, content in contents.items():
        (data / name).write_bytes(content)
    atomic_json(output / 'starting-save.json', record)
    return record


def accepted_midgame_boundary(record, project, *, chain_manifest=None):
    """Bind accepted A/B bytes to earned ancestry and a stopped real Continue.

    Read only: no Simulator API, private Data owner, lock, or save edits.
    """
    from tools.harness.midgame_journey import validate_chain_record
    milestone = record['from_milestone']
    validate_chain_record(record, {'milestone': milestone, 'starter': record['starter']}, project)
    root = Path(record['source'])
    run = json.loads((root / 'run.json').read_bytes())
    outcome = json.loads((root / 'outcome.json').read_bytes())
    provenance = json.loads((Path(record['directory']) / 'provenance.json').read_bytes())
    wanted = {item['file']: item['sha256'] for item in record['files']}
    if len(record['files']) != 2 or set(wanted) != {'adventure.a.json', 'adventure.b.json'}:
        raise ProtocolError('accepted A requires both exact slot hashes')
    if (outcome.get('ok') is not True or outcome.get('session_id') != run.get('session_id')
            or provenance.get('evidence') != str(root) or provenance.get('files') != record['files']
            or provenance.get('milestone') != milestone or provenance.get('starter') != record['starter']
            or provenance.get('source_sha256') != record['journey_source_sha256']
            or provenance.get('build_id') != run.get('build_id')):
        raise ProtocolError('accepted A producer/provenance binding differs')
    manifest_path = Path(project) / 'docs/validation/chain-saves.json'
    manifest_bytes = manifest_path.read_bytes() if chain_manifest is None else chain_manifest
    manifest = json.loads(manifest_bytes)
    ancestors = [row for row in manifest['saves'] if row['starter'] == record['starter']
                 and row['from_milestone'] == ('5.5a' if milestone == '5.5b' else '5.4')]
    prior = provenance.get('starting_save', {})
    ignored = {'resume', 'accepted_boundary'} if milestone == '5.5b' else {'resume'}
    if len(ancestors) != 1 or {k: v for k, v in prior.items() if k not in ignored} != ancestors[0]:
        raise ProtocolError('accepted boundary lacks exact earned previous milestone ancestry')
    validate_chain_record(ancestors[0], {'milestone': ancestors[0]['from_milestone'], 'starter': record['starter']}, project)
    if milestone == '5.5b':
        # The producer used a pre-B chain manifest. Verify that immutable Git
        # object; never replace its frozen hash with today's enlarged manifest.
        producer_commit = run['build_id'].split(':')[0]
        historical = subprocess.check_output(['git', '-C', str(project), 'show',
                                              producer_commit + ':docs/validation/chain-saves.json'])
        if prior.get('accepted_boundary') != accepted_midgame_boundary(
                ancestors[0], project, chain_manifest=historical):
            raise ProtocolError('accepted B frozen A authority differs')
        proof = json.loads((Path(project) / record['acceptance']).read_bytes())
        authority = next(row for row in proof['starters'] if row['starter'] == record['starter'])
        for filename, field in [('run.json', 'run_sha256'), ('outcome.json', 'outcome_sha256')]:
            if hashlib.sha256((root / filename).read_bytes()).hexdigest() != authority[field]:
                raise ProtocolError('accepted B producer evidence checksum changed')
        if run.get('build_id') != authority['build_id']:
            raise ProtocolError('accepted B producer build differs')
    groups = run.get('processes', [])
    if len(groups) != 2:
        raise ProtocolError('accepted A requires two actual process generations')
    first, last = groups
    if (any(row.get('status') != 'exited' or 'returncode' not in row for row in groups)
            or type(first.get('pid')) is not int or type(last.get('pid')) is not int
            or first['pid'] == last['pid'] or last.get('previous_pid') != first['pid']
            or last.get('previous_exit_confirmed') is not True or last.get('fresh_ready') is not True):
        raise ProtocolError('accepted A producer has no confirmed actual restart/exit')
    receipts = []
    for group in groups:
        reference = group['journey_receipt']
        expected = group['evidence'] + '/journey-receipt.json'
        if reference['path'] != expected or Path(group['evidence']).parts not in {
                ('processes', '0001'), ('processes', '0002')}:
            raise ProtocolError('accepted A receipt escaped its stopped generation')
        packet = read_receipt(dict(path=str(root / expected), sha256=reference['sha256']), run)
        state = packet['state']
        if (packet['kind'] != 'midgame-saved' or state['packet'] != milestone
                or state['starter'] != record['starter']):
            raise ProtocolError('accepted A receipt route identity differs')
        receipts.append(packet)
        for name, digest in wanted.items():
            slot = root / group['evidence'] / 'runtime-data' / name
            if (group.get('durable_after', {}).get(name) != digest or slot.is_symlink()
                    or hashlib.sha256(slot.read_bytes()).hexdigest() != digest):
                raise ProtocolError('accepted A stopped archive slot changed')
    if milestone == '5.5b':
        slots = []
        for name, digest in wanted.items():
            path = Path(record['directory']) / name
            if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                raise ProtocolError('accepted B canonical slot changed')
            slot = json.loads(path.read_bytes())
            if (set(slot) != {'format', 'schema', 'sequence', 'checksum', 'payload'}
                    or slot['format'] != 'pokemon-playdate-save' or slot['schema'] != 1
                    or not isinstance(slot['payload'], str)):
                raise ProtocolError('accepted B slot envelope differs')
            sequence = int(slot['sequence'])
            wire = ('1\n' + str(sequence) + '\n' + slot['payload']).encode()
            checksum = 2166136261
            for byte in wire:
                checksum = ((checksum ^ byte) * 16777619) & 0xffffffff
            if f'{checksum:08x}' != slot['checksum']:
                raise ProtocolError('accepted B slot checksum differs')
            slots.append((sequence, json.loads(slot['payload'])))
        if max(slots, key=lambda row: row[0])[1] != receipts[-1]['state']['codec']:
            raise ProtocolError('accepted B saved codec differs from actual Continue')
    if receipts[0] != receipts[1]:
        raise ProtocolError('accepted A actual Continue codec differs from Save')
    # Verify the recorded partial chain, including its stopped producer and slots.
    for reference in prior.get('resume', {}).get('ancestry', []):
        marker_path = Path(reference['path'])
        if marker_path.is_symlink() or hashlib.sha256(marker_path.read_bytes()).hexdigest() != reference['sha256']:
            raise ProtocolError('accepted A partial ancestry marker changed')
        marker = json.loads(marker_path.read_bytes())
        generation = marker_path.parent
        ancestor_run = json.loads((generation.parent.parent / 'run.json').read_bytes())
        process = next((row for row in ancestor_run['processes']
                        if row.get('evidence') == generation.relative_to(generation.parent.parent).as_posix()), None)
        if (process is None or process.get('status') not in {'exited', 'failed-exited'}
                or 'returncode' not in process
                or any(marker.get(k) != ancestor_run.get(k) for k in ('build_id', 'session_id'))):
            raise ProtocolError('accepted A ancestry producer exit unconfirmed')
        for item in marker['files']:
            archived = generation / 'runtime-data' / item['file']
            if (item['file'] not in wanted or archived.is_symlink()
                    or hashlib.sha256(archived.read_bytes()).hexdigest() != item['sha256']):
                raise ProtocolError('accepted A ancestry archive changed')
    return dict(state=receipts[-1]['state'], receipt=last['journey_receipt'],
                acceptance_sha256=hashlib.sha256((Path(project) / record['acceptance']).read_bytes()).hexdigest(),
                chain_manifest_sha256=hashlib.sha256(manifest_bytes).hexdigest(),
                producer_run_sha256=hashlib.sha256((root / 'run.json').read_bytes()).hexdigest())


def import_midgame_partial(spec, journey, origin, project, data, output):
    """Read a real Save marker only after its owned process exited and was archived.

    The marker binds both slot hashes and the complete actual Save observation.
    A failed journey remains failed; only its last verified Save is resumable.
    """
    from tools.harness.midgame_journey import validate_partial_state
    reference = spec['resume']
    path = Path(reference['path'])
    if path.is_symlink() or not path.is_file() or path.name != 'partial-save.json':
        raise ProtocolError('missing immutable midgame partial Save marker')
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != reference['sha256']:
        raise ProtocolError('partial Save marker checksum changed')
    marker = json.loads(raw)
    if (not isinstance(marker, dict) or set(marker) != {'schema', 'kind', 'state', 'files',
            'starting_save', 'build_id', 'session_id'}
            or marker['schema'] != 1 or marker['kind'] != 'midgame-partial'):
        raise ProtocolError('malformed partial Save marker')
    validate_partial_state(marker['state'])
    if any(marker['state'][key] != journey[key] for key in ('starter', 'packet', 'content_scope')):
        raise ProtocolError('partial Save marker changed starter/route scope')
    # Do not accept an arbitrary relocated slot directory or a live producer.
    generation, run_root = path.parent, path.parent.parent.parent
    run = json.loads((run_root / 'run.json').read_bytes())
    process = next((row for row in run['processes']
                    if row.get('evidence') == generation.relative_to(run_root).as_posix()), None)
    if (any(marker[key] != run[key] for key in ('build_id', 'session_id'))
            or process is None or process.get('status') not in {'exited', 'failed-exited'}
            or 'returncode' not in process):
        raise ProtocolError('partial Save producer has not confirmed its owned exit')
    prior = marker['starting_save']
    original = {key: value for key, value in prior.items() if key != 'resume'}
    if original != origin:
        raise ProtocolError('partial Save lacks the exact accepted starter ancestry')
    # Accepted slots are still checked and never written, even on a tooling retry.
    for item in origin['files']:
        accepted = Path(origin['directory']) / item['file']
        if accepted.is_symlink() or hashlib.sha256(accepted.read_bytes()).hexdigest() != item['sha256']:
            raise ProtocolError('accepted starting ancestor changed')
    files = marker['files']
    if (not isinstance(files, list) or len(files) != 2
            or {item['file'] for item in files} != {'adventure.a.json', 'adventure.b.json'}):
        raise ProtocolError('partial Save requires both exact slot hashes')
    contents = {}
    for item in files:
        archived = generation / 'runtime-data' / item['file']
        if archived.is_symlink() or not archived.is_file():
            raise ProtocolError('partial Save slots are not in the stopped-process archive')
        content = archived.read_bytes()
        if hashlib.sha256(content).hexdigest() != item['sha256']:
            raise ProtocolError('archived slots differ from the last verified real Save')
        contents[item['file']] = content
    record = dict(origin)
    ancestry = list(prior.get('resume', {}).get('ancestry', []))
    ancestry.append(dict(reference))
    record['resume'] = dict(reference, state=marker['state'], files=files,
                            directory=str(generation / 'runtime-data'), ancestry=ancestry)
    for name, content in contents.items():
        (data / name).write_bytes(content)
    atomic_json(output / 'starting-save.json', record)
    return record


def export_chain_save(scenario, data, output, metadata):
    spec = scenario.get('initial_save')
    if spec is None:
        return
    first = scenario['processes'][0].get('journey', {})
    if first.get('name') == 'midgame-natural' and first.get('packet') not in {'5.5a', '5.5b', '5.5c'}:
        return  # A partial route checkpoint never exports final 5.5a slots.
    if first.get('name') == 'vermilion-natural' and (
            len(scenario['processes']) != 2
            or scenario['processes'][1].get('journey', {}).get('name') != 'vermilion-continue'):
        raise ProtocolError('Vermilion chain export requires its two-process Save/Continue')
    if first.get('name') == 'midgame-natural':
        if (len(scenario['processes']) != 2
                or scenario['processes'][1].get('journey', {}).get('name') != 'midgame-continue'):
            raise ProtocolError('midgame export requires actual process Save/Continue')
        run_record = json.loads((output / 'run.json').read_bytes())
        if len(run_record['processes']) != 2 or any(row.get('status') != 'exited' for row in run_record['processes']):
            raise ProtocolError('midgame export requires two confirmed exited processes')
        before, after = run_record['processes']
        if (before.get('pid') == after.get('pid') or not after.get('previous_exit_confirmed')
                or after.get('previous_pid') != before.get('pid') or not after.get('fresh_ready')
                or any('returncode' not in row for row in (before, after))):
            raise ProtocolError('midgame export lacks confirmed actual process restart')
        last = after['journey_receipt']
        initial = before['journey_receipt']
        saved = read_receipt(dict(path=str(output / initial['path']), sha256=initial['sha256']), metadata)
        receipt = read_receipt(dict(path=str(output / last['path']), sha256=last['sha256']), metadata)
        if (receipt.get('kind') != 'midgame-saved'
                or any(receipt['state'].get(key) != first.get(key) for key in ('starter', 'packet', 'content_scope'))):
            raise ProtocolError('midgame export changed journey identity')
        if receipt != saved:
            raise ProtocolError('midgame export Continue differs from actual Save receipt')
        for name in ('adventure.a.json', 'adventure.b.json'):
            slot = data / name
            if slot.is_symlink() or hashlib.sha256(slot.read_bytes()).hexdigest() != after.get('durable_after', {}).get(name):
                raise ProtocolError('midgame export differs from confirmed stopped slots')
        if receipt['state']['packet'] != first['packet']:
            raise ProtocolError('midgame export cannot use another route receipt')
    milestone = first['packet'] if first.get('name') == 'midgame-natural' else '5.4' if first.get('name') == 'vermilion-natural' else '5.3'
    destination = Path.home() / 'Developer/Pokemon-PlayDate-env/evidence/chain' / milestone / spec['starter']
    destination.mkdir(parents=True, exist_ok=True)
    files = []
    for name in ('adventure.a.json', 'adventure.b.json'):
        content = (data / name).read_bytes()
        (destination / name).write_bytes(content)
        files.append({'file': name, 'sha256': hashlib.sha256(content).hexdigest()})
    atomic_json(destination / 'provenance.json', {
        'milestone': milestone, 'starter': spec['starter'], 'evidence': str(output),
        'build_id': metadata['build_id'], 'files': files,
        'source_sha256': metadata.get('source_sha256'),
        'starting_save': json.loads((output / 'starting-save.json').read_text()),
        'status': 'journey passed Save/Continue; milestone review pending'})


# Fixed limits for the explicitly opted-in existing journey owner. These do not
# relax any outer owner guard. No census producer or controller is imported.
HISTORY_TRIGGER = 736 * 1024**2
HISTORY_MAX_CLEARS = 64
HISTORY_MAX_CALLS = 131
SIMULATOR_SHA256 = 'ebaeca5c65f3d613f06c8a3d701e90c01f292f13fc66f24a680e4357c5b447cf'


def file_sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def history_options(args, scenario=None):
    helper, pin = getattr(args, 'history_helper', None), getattr(args, 'history_helper_sha256', None)
    if bool(helper) != bool(pin):
        raise ProtocolError('history helper and SHA256 must be supplied together')
    if not helper:
        return False
    if (not isinstance(pin, str) or len(pin) != 64 or any(c not in '0123456789abcdef' for c in pin)
            or Path(helper).is_symlink() or not Path(helper).is_file() or file_sha(helper) != pin):
        raise ProtocolError('history helper pin mismatch')
    if scenario is not None and (getattr(args, 'qualification', False)
            or not scenario.get('processes')
            or any(not group.get('journey') for group in scenario['processes'])):
        raise ProtocolError('history clearing requires existing process journeys')
    return True


def native_process_identity(pid):
    """Darwin proc_bsdinfo start fields, not a rounded ps display timestamp."""
    import ctypes
    import struct
    library = ctypes.CDLL('/usr/lib/libproc.dylib', use_errno=True)
    library.proc_pidinfo.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_uint64, ctypes.c_void_p, ctypes.c_int]
    library.proc_pidinfo.restype = ctypes.c_int
    buffer = ctypes.create_string_buffer(136)
    size = library.proc_pidinfo(pid, 3, 0, buffer, len(buffer))  # PROC_PIDTBSDINFO
    if size != len(buffer):
        raise ProtocolError('cannot pin owned process start time')
    parent = struct.unpack_from('=I', buffer.raw, 16)[0]
    import os
    if parent != os.getpid():
        raise ProtocolError('Simulator is not a direct child of this owner')
    sec, usec = struct.unpack_from('=QQ', buffer.raw, 120)
    return dict(start_sec=sec, start_usec=usec, owner_pid=parent)


def linux_status_bytes(pid):
    """VmHWM and VmRSS from /proc, in bytes. VmHWM is the peak, not current."""
    try:
        text = Path(f'/proc/{pid}/status').read_text()
    except OSError as error:
        raise ProtocolError('cannot inspect Linux resident set') from error
    found = {}
    for line in text.splitlines():
        for key in ('VmHWM', 'VmRSS'):
            if line.startswith(key + ':'):
                found[key] = int(line.split()[1]) * 1024
    if 'VmHWM' not in found:
        raise ProtocolError('cannot inspect Linux resident set')
    return found


def linux_vmhwm_bytes(pid):
    """Peak resident set from /proc, not Darwin phys_footprint."""
    return linux_status_bytes(pid)['VmHWM']


# The launcher pid is the docker client. Battle growth is inside the container.
MEMORY_BUDGET_BYTES = 9 * 1024**3
# Clean stops. None of these is a game failure or an unexpected-exit retry.
CLEAN_MEMORY_STOPS = frozenset({'MEMORY_BUDGET', 'SLICE_MEMORY', 'HOST_MEMORY'})
# docker create can block before any container exists. Those misses are not a
# dead sampler. Once the container is visible, unread samples still count.
CONTAINER_BOOT_GRACE = 45.0
SAMPLE_MISS_LIMIT = 20
_MEM_UNITS = {
    'b': 1, 'kb': 1000, 'kib': 1024, 'mb': 1000**2, 'mib': 1024**2,
    'gb': 1000**3, 'gib': 1024**3, 'tb': 1000**4, 'tib': 1024**4,
}


def memory_budget_tripped(simulator_bytes):
    return type(simulator_bytes) is int and simulator_bytes >= MEMORY_BUDGET_BYTES


def interruption_result(kind, session_id, memory_bytes=None, last_checkpoint=None, slice_current=None, slice_max=None, available_kib=None):
    if kind not in CLEAN_MEMORY_STOPS | {'SEGMENT_BUDGET'}:
        raise ProtocolError('unknown journey interruption')
    row = {
        'ok': False,
        'interruption': kind,
        'game_failure': False,
        'error': kind,
        'session_id': session_id,
        'memory_bytes': memory_bytes,
        'last_checkpoint': last_checkpoint,
    }
    if slice_current is not None:
        row['slice_current'] = slice_current
    if slice_max is not None:
        row['slice_max'] = slice_max
    if available_kib is not None:
        row['available_kib'] = available_kib
    return row


def parse_docker_mem(text):
    """Used side of `docker stats` MemUsage, in bytes. None when it does not parse."""
    if not isinstance(text, str) or not text.strip():
        return None
    used = text.split('/', 1)[0].strip().replace(' ', '')
    match = re.fullmatch(r'([0-9]*\.?[0-9]+)([A-Za-z]+)', used)
    if not match:
        return None
    unit = _MEM_UNITS.get(match.group(2).lower())
    if unit is None:
        return None
    return int(float(match.group(1)) * unit)


def latest_simulator_memory(evidence):
    """Last container sample visible from a journey evidence directory."""
    evidence = Path(evidence)
    last = None
    found = False
    for folder in (evidence, evidence.parent, evidence.parent.parent):
        path = folder / 'linux-resident-samples.jsonl'
        if not path.is_file():
            continue
        for line in path.read_text().splitlines():
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict) and 'simulator_bytes' in row:
                last = row.get('simulator_bytes')
                found = True
    return last if found else None


def _cgroup_memory(full_id):
    root = Path('/sys/fs/cgroup')
    candidates = (
        root / 'system.slice' / ('docker-%s.scope' % full_id) / 'memory.current',
        root / 'docker' / full_id / 'memory.current',
        root / full_id / 'memory.current',
    )
    for path in candidates:
        if not path.is_file():
            continue
        try:
            return path, int(path.read_text().strip())
        except (OSError, ValueError):
            continue
    parent = root / 'system.slice'
    if parent.is_dir():
        mem = parent / ('docker-%s.scope' % full_id) / 'memory.current'
        if mem.is_file():
            try:
                return mem, int(mem.read_text().strip())
            except (OSError, ValueError):
                return None
    return None


def _docker_stats_bytes(full_id):
    try:
        proc = subprocess.run(
            ['docker', 'stats', '--no-stream', '--format', '{{.MemUsage}}', full_id],
            capture_output=True, text=True, timeout=8, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return parse_docker_mem(proc.stdout or '')


def last_checkpoint_name(evidence):
    if evidence is None:
        return None
    for name in ('journey-summary.json', 'journey-progress.json'):
        path = Path(evidence) / name
        if not path.is_file():
            continue
        try:
            data = json.loads(path.read_text())
        except ValueError:
            continue
        rows = data.get('checkpoints') if isinstance(data, dict) else None
        if isinstance(rows, list) and rows and isinstance(rows[-1], dict):
            label = rows[-1].get('name')
            if isinstance(label, str):
                return label
    return None


def sample_miss_counts(simulator_bytes, container_seen, age_seconds):
    """Count a missing sample after the container exists, or after boot grace."""
    if simulator_bytes is not None:
        return False
    if container_seen:
        return True
    return type(age_seconds) in (int, float) and age_seconds >= CONTAINER_BOOT_GRACE


class MemoryStopWatch:
    """Tell a blocked step that a memory stop has already fired.

    Client.send polls history.check while it waits for a result. The guard
    sets budget and signals the Simulator. This raises that same budget on
    the next poll, so the driver records the interruption instead of sitting
    through the rest of a step that can no longer return.
    """

    def __init__(self, guard):
        self.guard = guard
        self.failed = False

    def before_send(self):
        self.check()

    def check(self, command_deadline=None):
        budget = getattr(self.guard, 'budget', None)
        if budget in CLEAN_MEMORY_STOPS:
            raise ProtocolError(budget)

    def completed(self, result, deadline):
        return None


class LinuxResidentGuard:
    """Stop at the first of 9 GiB in this container, 1 GiB below the slice max, or host MemAvailable under 2 GiB.

    The launcher pid is not the game. An unreadable slice is SLICE_MEMORY.
    An unreadable MemAvailable is HOST_MEMORY. The recorded budget names which one fired.

    Samples are the container cgroup, about once a second. Misses before the
    container exists wait through the boot grace. Twenty misses after the
    container is visible, or after that grace, are a harness error.
    Host VmHWM of the docker client is recorded and is not the tripwire.
    """
    def __init__(self, process, output, slice_dir=None, headroom_bytes=None, meminfo_path=None):
        self.process = process
        self.output = output
        self.error = None
        self.budget = None
        self.peak_bytes = 0
        self.simulator_bytes = None
        self.samples = []
        self.missing = 0
        self.started = time.monotonic()
        self.container_seen = False
        self.cgroup = None
        self.container = None
        self.slice_dir = slice_dir
        self.slice_current = None
        self.slice_max = None
        self.meminfo_path = meminfo_path or '/proc/meminfo'
        self.available_kib = None
        self.detail = None
        self.headroom_bytes = headroom_bytes if type(headroom_bytes) is int and not isinstance(headroom_bytes, bool) else None
        self.baseline_bytes = None
        self.segment_yield = False
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._run, name='linux-resident-guard', daemon=True)
        self.thread.start()

    def _sample(self, status, simulator_bytes):
        row = {
            't': time.monotonic(),
            'vmhwm': status.get('VmHWM', 0),
            'vmrss': status.get('VmRSS', 0),
            'simulator_bytes': simulator_bytes,
        }
        self.samples.append(row)
        self.simulator_bytes = simulator_bytes
        with (Path(self.output) / 'linux-resident-samples.jsonl').open('a') as stream:
            stream.write(json.dumps(row) + '\n')

    def _container_id(self):
        if self.container:
            return self.container
        prefix = 'playdate-sim-%d-' % self.process.pid
        try:
            proc = subprocess.run(
                ['docker', 'ps', '--filter', 'name=' + prefix, '--no-trunc', '--format', '{{.ID}}'],
                capture_output=True, text=True, timeout=5, check=False)
        except (OSError, subprocess.TimeoutExpired):
            return None
        ids = [line.strip() for line in (proc.stdout or '').splitlines() if line.strip()]
        if len(ids) == 1 and all(char in '0123456789abcdef' for char in ids[0]):
            self.container = ids[0]
            self.container_seen = True
        return self.container

    def _container_bytes(self):
        if self.cgroup is not None:
            try:
                return int(self.cgroup.read_text().strip())
            except (OSError, ValueError):
                self.cgroup = None
        full = self._container_id()
        if not full:
            return None
        found = _cgroup_memory(full)
        if found is not None:
            self.cgroup, value = found
            return value
        return _docker_stats_bytes(full)

    def _stop(self, kill=False):
        if kill:
            self.process.kill()
        else:
            self.process.terminate()

    def _run(self):
        while not self.stop.is_set():
            if self.process.poll() is not None:
                return
            try:
                status = linux_status_bytes(self.process.pid)
            except ProtocolError as error:
                self.error = str(error)
                self._stop(kill=True)
                return
            try:
                simulator = self._container_bytes()
            except Exception:
                simulator = None
            self._sample(status, simulator)
            if simulator is not None:
                self.container_seen = True
            if sample_miss_counts(simulator, self.container_seen, time.monotonic() - self.started):
                self.missing += 1
                if self.missing >= SAMPLE_MISS_LIMIT:
                    self.error = 'simulator memory unsamplable'
                    self._stop()
                    return
            elif simulator is not None:
                self.missing = 0
                if simulator > self.peak_bytes:
                    self.peak_bytes = simulator
                if self.baseline_bytes is None:
                    self.baseline_bytes = simulator
                from tools.harness.brock_journey import growth_reaches_headroom
                if (not self.segment_yield and growth_reaches_headroom(
                        self.baseline_bytes, simulator, self.headroom_bytes)):
                    self.segment_yield = True
                    atomic_json(Path(self.output) / 'segment-yield.json', {
                        'reason': 'headroom',
                        'baseline_bytes': self.baseline_bytes,
                        'simulator_bytes': simulator,
                        'headroom_bytes': self.headroom_bytes,
                    })
                from tools.harness.sim_container import (
                    DEFAULT_SLICE_CGROUP, read_available_kib, read_slice_memory, resident_stop_reason,
                )
                slice_dir = self.slice_dir or DEFAULT_SLICE_CGROUP
                try:
                    self.slice_max, self.slice_current = read_slice_memory(slice_dir)
                except (OSError, ValueError) as error:
                    self.budget = 'SLICE_MEMORY'
                    self.error = 'SLICE_MEMORY'
                    self.detail = 'slice memory unreadable: %s' % error
                    self._stop()
                    return
                host_error = None
                try:
                    self.available_kib = read_available_kib(self.meminfo_path)
                except (OSError, ValueError, IndexError) as error:
                    self.available_kib = None
                    host_error = error
                reason = resident_stop_reason(
                    simulator, self.slice_max, self.slice_current, MEMORY_BUDGET_BYTES,
                    host_available_kib=self.available_kib)
                if reason:
                    self.budget = reason
                    self.error = reason
                    if reason == 'HOST_MEMORY' and host_error is not None:
                        self.detail = 'host memory unreadable: %s' % host_error
                    elif reason == 'HOST_MEMORY':
                        self.detail = 'available_kib=%s' % self.available_kib
                    else:
                        self.detail = reason
                    self._stop()
                    return
            if shutil.disk_usage(self.output).free < 30 * 1024**3:
                self.error = 'journey disk reserve below 30 GiB'
                self._stop(kill=True)
                return
            self.stop.wait(1.0)

    def close(self):
        self.stop.set()
        self.thread.join(2)
        atomic_json(Path(self.output) / 'linux-resident.json', {
            'metric': 'container-memory.current',
            'peak_bytes': self.peak_bytes,
            'limit_bytes': MEMORY_BUDGET_BYTES,
            'error': self.error,
            'stop': self.budget,
            'detail': self.detail,
            'slice_current': self.slice_current,
            'slice_max': self.slice_max,
            'available_kib': self.available_kib,
            'headroom_bytes': self.headroom_bytes,
            'baseline_bytes': self.baseline_bytes,
            'segment_yield': self.segment_yield,
            'samples': len(self.samples),
        })


def host_footprint(pid):
    import ctypes
    class Usage(ctypes.Structure):
        _fields_ = [('uuid', ctypes.c_uint8 * 16)] + [
            (name, ctypes.c_uint64) for name in ('user', 'system', 'idle', 'interrupt',
                'pageins', 'wired', 'resident', 'footprint', 'start', 'exit')]
    usage = Usage()
    library = ctypes.CDLL('/usr/lib/libproc.dylib', use_errno=True)
    library.proc_pid_rusage.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_void_p]
    library.proc_pid_rusage.restype = ctypes.c_int
    if library.proc_pid_rusage(pid, 0, ctypes.byref(usage)) != 0:
        raise ProtocolError('cannot inspect owned Simulator footprint')
    return usage.footprint


def validate_journey_pause(value, result):
    if (not value or value.get('id') != result.get('id') or value.get('tick') != result.get('tick')
            or result.get('status') != 'ok' or result.get('history_paused') is not True):
        raise ProtocolError('foreign or incomplete journey history pause')
    snapshot = result.get('snapshot', {})
    player = snapshot.get('player', {})
    title = snapshot.get('title', {})
    ready_title = (snapshot.get('root') == 'title' and snapshot.get('stack') == 'title'
                   and title.get('phase') == 'menu' and title.get('menu', {}).get('active') is True
                   and player.get('present') is False)
    exploring = (snapshot.get('root') == 'overworld' and snapshot.get('overworld') == 'explore'
                 and player.get('settled') is True and player.get('moving') is False
                 and not player.get('isJumping') and not player.get('pendingEdgeDoor'))
    if not (exploring or ready_title):
        raise ProtocolError('journey history boundary is not settled exploration or ready title')


def validate_startup_pause(value, expected):
    if (not isinstance(value, dict) or not expected
            or any(value.get(key) != item for key, item in expected.items())
            or value.get('tick') != 0 or value.get('status') != 'startup'
            or value.get('startup_stage') != 'title-preparing'
            or value.get('history_startup_version') != 1
            or value.get('root') != 'title' or value.get('stack') != 'title'
            or value.get('title_phase') != 'preparing'
            or value.get('player_present') is not False
            or value.get('injected_input') is not False or value.get('recording') is not False):
        raise ProtocolError('foreign or unsafe startup history pause')


class JourneyHistory:
    """A bounded hook on the existing owner/client; never drives game commands."""
    def __init__(self, args, metadata, output, evidence, process, client, startup=None):
        self.startup = startup
        self.startup_serviced = False
        self.startup_consumed = False
        self.helper = Path(args.history_helper).expanduser().absolute()
        self.pin = args.history_helper_sha256
        self.metadata, self.output, self.evidence = metadata, output, evidence
        self.process, self.client = process, client
        self.calls = self.clears = 0
        self.failed = False
        self.pause = None
        self.started = self.progress = time.monotonic()
        self.tick = None

    def check(self, command_deadline=None):
        try:
            now = time.monotonic()
            if self.process.poll() is not None:
                raise ProtocolError('owned journey process exited')
            footprint = host_footprint(self.process.pid)
            if footprint > 1024**3:
                raise ProtocolError('owned Simulator exceeds 1 GiB host footprint')
            if shutil.disk_usage(self.output).free < 30 * 1024**3:
                raise ProtocolError('journey disk reserve below 30 GiB')
            heartbeat = self.client.read('heartbeat.json')
            if heartbeat and heartbeat.get('tick') != self.tick:
                self.tick, self.progress = heartbeat.get('tick'), now
            if now - self.progress > 60 or now - self.started > 14400:
                raise ProtocolError('journey progress or whole-owner deadline expired')
            if command_deadline is not None and now >= command_deadline:
                raise ProtocolError('journey command deadline expired during history pause')
            self.client._check_runtime_failure()
            return footprint
        except BaseException:
            self.failed = True
            raise

    def startup_poll(self, deadline):
        try:
            self.check(deadline)
            if self.failed:
                raise ProtocolError('history owner failed; stop without replay')
            pause = self.client.read('journey-history-pause.json')
            if self.startup_serviced:
                # The publication may remain until the coroutine consumes ACK.
                if pause is None:
                    self.startup_consumed = True
                if pause and (self.startup_consumed or pause != self.startup_publication):
                    raise ProtocolError('startup history publication changed after acknowledgement')
                return
            if pause is None:
                return
            validate_startup_pause(pause, self.startup)
            if (self.client.data / 'journey-history-ack.json').exists():
                raise ProtocolError('startup acknowledgement already exists')
            self.pause = pause
            self.clear(deadline)
            self.check(deadline)
            if self.client.read('journey-history-pause.json') != pause:
                raise ProtocolError('startup history pause changed before acknowledgement')
            ack = {key: pause[key] for key in (*self.client.identity, 'id', 'tick',
                'generation', 'startup_stage', 'history_startup_version')}
            atomic_json(self.evidence / 'startup-pause.json', pause)
            atomic_json(self.client.data / 'journey-history-ack.json', ack)
            self.startup_publication = pause
            self.startup_serviced = True
            self.pause = None
        except BaseException:
            self.failed = True
            raise

    def clear(self, deadline):
        if self.failed or self.clears >= HISTORY_MAX_CLEARS:
            raise ProtocolError('journey history Clear bound reached or owner failed')
        operations = ['inspect', 'show-log', 'clear', 'inspect'] if not self.clears else ['clear', 'inspect']
        for operation in operations:
            self.invoke(operation, deadline)
            if operation == 'clear':
                self.clears += 1

    def before_send(self):
        self.check()
        if self.failed:
            raise ProtocolError('history owner failed; stop without replay')
        if self.pause:
            atomic_json(self.client.data / 'journey-history-ack.json', self.pause)
            self.pause = None

    def invoke(self, operation, deadline):
        if self.calls >= HISTORY_MAX_CALLS or file_sha(self.helper) != self.pin:
            raise ProtocolError('history helper bound or pin changed')
        self.calls += 1
        before = self.check(deadline)
        began = time.monotonic()
        pins = [str(self.output), file_sha(self.output / 'build.json'),
                file_sha(self.evidence / 'process.json'), 'JOURNEY',
                (self.evidence / 'process.json').relative_to(self.output).as_posix()]
        child = subprocess.Popen([str(self.helper), operation, *pins],
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        stdout = stderr = ''
        inspection_captures = []
        try:
            while True:
                self.check(deadline)
                if time.monotonic() - began >= 9:
                    raise ProtocolError('history helper timed out; no replay or acknowledgement')
                try:
                    stdout, stderr = child.communicate(timeout=.05)
                    break
                except subprocess.TimeoutExpired:
                    pass
            after = self.check(deadline)
            if child.returncode != 0:
                raise ProtocolError('history helper refused: ' + stderr[-1200:])
            reply = json.loads(stdout)
            if operation == 'clear' and reply not in (
                    {'ax_press_accepted': True, 'pid': self.process.pid},
                    {'clear_requested': True, 'mechanism': 'verified-window-broom', 'pid': self.process.pid}):
                raise ProtocolError('history Clear acknowledgement differs')
            if operation == 'inspect':
                if not isinstance(reply, list):
                    raise ProtocolError('history inspection is not a listing')
                captures = [row for row in reply if row.get('scope') == 'inspection capture']
                if len(captures) > 1 or (not captures and self.clears):
                    raise ProtocolError('history inspection capture missing or ambiguous')
                for capture in captures:
                    path = Path(capture['path'])
                    import re
                    if (path.parent != self.output or path.is_symlink() or
                            not re.fullmatch(r'malloc-log-inspection-[0-9A-Fa-f-]{36}\.png', path.name)
                            or capture.get('returncode') != '0'):
                        raise ProtocolError('history inspection capture identity differs')
                    from tools.harness.run import verify_png
                    verify_png(path)
                    inspection_captures.append(dict(capture, sha256=file_sha(path)))
            if operation == 'show-log':
                accepted = ({'malloc_log_open_requested': True, 'pid': self.process.pid},
                            {'malloc_log_already_open': True, 'pid': self.process.pid})
                if reply not in accepted:
                    raise ProtocolError('history Show Malloc Log acknowledgement differs')
                # Do not wait for the populated profiler view to materialize.
                # Clear independently verifies window readiness and fails closed.
            return reply
        except BaseException:
            self.failed = True
            raise
        finally:
            if child.poll() is None:
                child.kill()
            stdout, stderr = child.communicate()
            try:
                after = host_footprint(self.process.pid)
            except BaseException:
                after = None  # Preserve the original helper/producer failure.
            with (self.evidence / 'malloc-clear.jsonl').open('a') as stream:
                stream.write(json.dumps(dict(operation=operation, calls=self.calls, clears=self.clears,
                    helper_sha256=self.pin, pins=pins, pause=self.pause, failed=self.failed,
                    elapsed_ms=(time.monotonic()-began)*1000, returncode=child.returncode,
                    stdout=stdout, stderr=stderr, inspection_captures=inspection_captures, host_before_bytes=before,
                    host_after_bytes=after), sort_keys=True) + '\n')

    def completed(self, result, deadline):
        try:
            footprint = self.check(deadline)
            if result.get('history_paused') is not True:
                return
            pause = self.client.read('journey-history-pause.json')
            validate_journey_pause(pause, result)
            self.pause = pause
            if self.clears and footprint < HISTORY_TRIGGER:
                return
            self.clear(deadline)
        except BaseException:
            self.failed = True
            raise


HEAVY_LOCK = "/var/tmp/pokemon-heavy.lock"


def heavy_lock_busy(path=HEAVY_LOCK):
    """True when another launcher holds the shared simulator lock.

    The probe takes the lock and releases it. It does not wrap a launch.
    """
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o644)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return True
    else:
        fcntl.flock(fd, fcntl.LOCK_UN)
        return False
    finally:
        os.close(fd)


def simulator_container_busy():
    """True when a playdate-sim container is visible or docker cannot be asked."""
    try:
        proc = subprocess.run(
            ["docker", "ps", "--format", "{{.Names}}"],
            capture_output=True, text=True, timeout=5, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return True
    if proc.returncode != 0:
        return True
    return any(line.startswith("playdate-sim-") for line in proc.stdout.splitlines())


def wait_for_simulator_turn(output):
    """Block until this process can start the launcher without sharing it.

    A neighbor may restart the moment its case ends. Compiling does not hold
    the lock, so the wait sits after the build and before the launcher.
    """
    while heavy_lock_busy() or simulator_container_busy():
        if shutil.disk_usage(output).free < 31 * 1024 ** 3:
            raise ProtocolError("journey admission requires 31 GiB disk headroom")
        time.sleep(0.2)


SAVE_NAMES = ('adventure.a.json', 'adventure.b.json', 'adventure.candidate.json')
CONTINUE_NAMES = {'brock-continue', 'npc-motion-continue', 'cerulean-continue', 'vermilion-continue',
                  'vermilion-supplementary-continue', 'midgame-continue'}


def boot_retry_allowed(error, ready_present, container_busy, lock_busy, attempt, durable_same):
    """One retry when the container never became readable and the menu save is intact."""
    return (error == 'simulator memory unsamplable' and ready_present is False
            and container_busy is False and lock_busy is False and attempt == 1
            and durable_same is True)


# Exits this launcher asked for, or that mean admission, OOM, or our own signal.
_EXPECTED_EXIT = frozenset({0, 4, 124, 137, 143})


def unexpected_payload_exit(returncode, game_reported, durable_same, budget):
    """True when the Simulator died before the game reported an error.

    A memory stop, an admission refusal, a signal this process sent, and a
    changed menu save are not this path.
    """
    if game_reported or durable_same is not True:
        return False
    if budget in CLEAN_MEMORY_STOPS:
        return False
    if type(returncode) is not int or isinstance(returncode, bool):
        return False
    if returncode <= 0 or returncode in _EXPECTED_EXIT:
        return False
    return True


BLACKOUT_INTERRUPTION = "genuine blackout; explicit recovery required"


def blackout_restart(error, durable_same):
    """A blackout is an interruption. The next process reloads the last menu save.

    The driver must not menu-save that loss. A save the blackout itself wrote
    is rejected, because that state is not the resume point.
    """
    if str(error) != BLACKOUT_INTERRUPTION:
        return False
    if not durable_same:
        raise ProtocolError("blackout wrote a save")
    return True


def unexpected_exit_action(returncode, game_reported, durable_same, streak, budget):
    """One retry from the same menu save. The next unexpected exit stops the run."""
    if not unexpected_payload_exit(returncode, game_reported, durable_same, budget):
        return None
    if streak == 0:
        return 'retry'
    return 'stop'


def game_reported_error(data, evidence):
    """True when the game published runtime-error.json. A symlink counts."""
    for folder in (data, evidence):
        if folder is None:
            continue
        path = Path(folder) / 'runtime-error.json'
        if path.is_symlink() or path.is_file():
            return True
    return False


def bytes_per_minute(samples):
    """Container growth per minute across one segment's samples. None if too short.

    The sample list is unchanged. A last sample that fell is the container
    collapsing during teardown, so that one point is not the endpoint.
    A window that does not grow is not published as 0.
    """
    points = []
    for row in samples or ():
        if not isinstance(row, dict):
            continue
        stamp, used = row.get('t'), row.get('simulator_bytes')
        if type(stamp) not in (int, float) or isinstance(stamp, bool):
            continue
        if type(used) is not int or isinstance(used, bool):
            continue
        points.append((stamp, used))
    if len(points) >= 3 and points[-1][1] < points[-2][1]:
        points.pop()
    if len(points) < 2:
        return None
    elapsed = points[-1][0] - points[0][0]
    if elapsed < 30:
        return None
    growth = points[-1][1] - points[0][1]
    if growth <= 0:
        return None
    return int(growth * 60 / elapsed)


def record_launch_headroom(record, attempt):
    """Read the shared slice and host MemAvailable for this launch."""
    from tools.harness.sim_container import (
        DEFAULT_SLICE_CGROUP, MIN_AVAILABLE_KIB, read_available_kib, read_slice_memory,
    )
    entry = {'attempt': attempt, 'required_kib': MIN_AVAILABLE_KIB}
    try:
        available = read_available_kib('/proc/meminfo')
    except (OSError, ValueError, IndexError) as error:
        entry['available_error'] = str(error)
    else:
        entry['available_kib'] = available
        record['available_kib'] = available
    try:
        slice_max, slice_current = read_slice_memory(DEFAULT_SLICE_CGROUP)
    except (OSError, ValueError) as error:
        entry['error'] = str(error)
        record.setdefault('launches', []).append(entry)
        record['slice_error'] = str(error)
        return None
    headroom = slice_max - slice_current
    entry.update(slice_max=slice_max, slice_current=slice_current, slice_headroom=headroom)
    record.setdefault('launches', []).append(entry)
    record['slice_max'] = slice_max
    record['slice_current'] = slice_current
    record['slice_headroom'] = headroom
    return headroom


def configured_segment_seconds(output, headroom):
    """Later slices use the first segment's rate and this launch's headroom."""
    from tools.harness.brock_journey import segment_limit_seconds
    path = Path(output) / 'segment-rate.json'
    if path.is_symlink() or not path.is_file():
        return None
    try:
        packet = json.loads(path.read_text())
    except (OSError, ValueError):
        return None
    if not isinstance(packet, dict):
        return None
    return segment_limit_seconds(headroom, packet.get('bytes_per_minute'))


def remember_segment_rate(output, samples, generation):
    """Keep the first measured rate. Later slices do not replace it."""
    path = Path(output) / 'segment-rate.json'
    if path.exists() or path.is_symlink():
        return None
    rate = bytes_per_minute(samples)
    if rate is None:
        return None
    atomic_json(path, {'bytes_per_minute': rate, 'generation': generation})
    return rate


def launcher_logs(evidence):
    """Tail of the failed launch and its one retry. Symlinks are not read."""
    logs = {}
    root = Path(evidence) if evidence is not None else None
    if root is None:
        return logs
    for name in ('simulator-attempt-1.log', 'simulator.log'):
        path = root / name
        if path.is_symlink() or not path.is_file():
            continue
        logs[name] = path.read_text(errors='replace')[-4000:]
    return logs


def wait_ready(client, process, guard, timeout):
    """Poll ready.json. An unsamplable container stops the wait immediately."""
    deadline = time.monotonic() + timeout
    while True:
        if guard is not None and guard.error == 'simulator memory unsamplable':
            raise ProtocolError('simulator memory unsamplable')
        if process.poll() is not None:
            raise ProtocolError('Simulator exited during fresh ready handshake')
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise ProtocolError('ready handshake timed out')
        try:
            return JourneyClient(client).ready(min(1.0, remaining))
        except ProtocolError as error:
            if str(error) != 'ready handshake timed out':
                raise


def install_resume_saves(scenario, metadata, data, output):
    """Copy an unmodified menu save when the game that runs is the same.

    The game is the Source hash, the compiled pdx, and the SDK version.
    HEAD is recorded on the receipt and is not compared. A different Source
    or pdx raises before any save byte is written. The copied files are the
    two slots and the candidate only. Checksums, handshake files, and traces
    stay behind.
    """
    resume = scenario.get('resume_from')
    if resume is None:
        return None
    current = current_game(metadata)
    resume_source = source_hash_of(resume.get('build_id'))
    if current is None or resume_source != current['source_sha256']:
        # The named build id is the full fingerprint. A dev-only edit still
        # resumes when the shipped triple matches. Any other miss keeps this
        # admission error. A matching source half still reports wrong-build.
        try:
            packet = read_receipt(resume['receipt'], metadata)
        except ProtocolError as error:
            text = str(error)
            if 'wrong-build' in text or 'malformed' in text or 'missing prior' in text:
                raise ProtocolError('resume build id does not match this process') from error
            raise
    else:
        packet = read_receipt(resume['receipt'], metadata)
    if packet.get('kind') != 'brock-saved' or packet.get('session_id') != resume.get('session_id'):
        raise ProtocolError('resume receipt is not the named menu save')
    source = Path(resume['saves'])
    if source.is_symlink() or not source.is_dir():
        raise ProtocolError('resume save directory has no menu save')
    copied = False
    for name in SAVE_NAMES:
        src = source / name
        if not src.exists() and not src.is_symlink():
            continue
        if src.is_symlink() or not src.is_file():
            raise ProtocolError('resume save directory has no menu save')
        dest = Path(data) / name
        if dest.is_symlink() or dest.exists():
            raise ProtocolError('resume refuses to overwrite a save')
        raw = src.read_bytes()
        dest.write_bytes(raw)
        if dest.read_bytes() != raw:
            raise ProtocolError('resume save copy differs from the menu save')
        copied = True
    if not copied:
        raise ProtocolError('resume save directory has no menu save')
    metadata['parent_session_id'] = packet['session_id']
    return {'path': resume['receipt']['path'], 'sha256': resume['receipt']['sha256']}


def run(args, scenario, metadata, output, data, owner, runner):
    """Run approved groups under the caller's uninterrupted global/private locks."""
    # M2-SURF-STRENGTH
    from tools.harness.late_sea import install as _install_late_sea
    _install_late_sea()
    processes = []
    process = client = evidence = guard = None
    sequence = trace_start = 0
    finalized = archived = False
    prior_pid = None
    expected_durable = None
    prior_receipt = None
    resume_reference = None
    boot_stopped = None
    route_done = False
    unexpected_streak = 0
    segmented = any(isinstance(group, dict) and isinstance(group.get('journey'), dict) and 'segment' in group['journey']
                    for group in scenario.get('processes', []))

    def publish():
        atomic_json(output / 'run.json', dict(metadata, processes=processes))

    try:
        resume_reference = install_resume_saves(scenario, metadata, data, output)
        for generation, group in enumerate(scenario['processes'], 1):
            check_owner(owner, data)
            evidence = output / 'processes' / f'{generation:04d}'
            evidence.mkdir(parents=True, exist_ok=False)
            finalized = archived = False
            client = None
            # Old process was quiesced, stopped, confirmed dead and archived
            # before reaching this boundary. No saves or trace are removed.
            before = durable_hashes(data)
            clear_handshake(data, owner)
            if durable_hashes(data) != before:
                raise ProtocolError('restart cleanup changed durable files')
            expected_durable = before
            record = {'generation': generation, 'status': 'launching', 'evidence': str(evidence.relative_to(output)),
                      'first_sequence': sequence + 1, 'durable_before': before,
                      'previous_pid': prior_pid, 'previous_exit_confirmed': generation == 1 or processes[-1]['status'] == 'exited'}
            processes.append(record); publish()
            from tools.harness import catalog_qualification
            catalog_qualification.prepare(output)
            launched = False
            boot_attempt = 0
            while not launched:
                boot_attempt += 1
                record['boot_attempt'] = boot_attempt
                try:
                    with (evidence / 'simulator.log').open('w') as log:
                        runner.simulator_preflight()
                        if (metadata.get('history_clear') or sys.platform != 'darwin') and shutil.disk_usage(output).free < 31 * 1024**3:
                            raise ProtocolError('journey admission requires 31 GiB disk headroom')
                        if sys.platform != 'darwin':
                            wait_for_simulator_turn(output)
                        if guard is not None:
                            guard.close()
                            if guard.budget in CLEAN_MEMORY_STOPS:
                                raise ProtocolError(guard.budget)
                            if guard.error:
                                raise ProtocolError(guard.error)
                            guard = None
                        startup = None
                        if metadata.get('history_clear'):
                            if metadata.get('history_startup_version') != 1:
                                raise ProtocolError('journey startup feature missing from actual build')
                            import uuid
                            startup = dict(protocol=1, build_id=metadata['build_id'], session_id=metadata['session_id'],
                                id='startup-' + uuid.uuid4().hex, generation=generation, history_startup_version=1)
                            atomic_json(data / 'journey-startup-request.json', startup)
                        marker = output / 'segment-yield.json'
                        if marker.is_symlink():
                            raise ProtocolError('segment yield marker is a symlink')
                        if marker.is_file():
                            marker.unlink()
                        record_launch_headroom(record, boot_attempt)
                        process = subprocess.Popen([metadata['simulator'], metadata['bundle']], stdout=log, stderr=subprocess.STDOUT)
                        if sys.platform != 'darwin' and not metadata.get('history_clear'):
                            guard = LinuxResidentGuard(process, output, headroom_bytes=record.get('slice_headroom'))
                        record['pid'] = process.pid
                        if process.pid == prior_pid:
                            raise ProtocolError('restart did not produce a new PID')
                        record['launched_ns'] = time.time_ns(); publish()
                        if metadata.get('history_clear'):
                            record.update(native_process_identity(process.pid), build_id=metadata['build_id'],
                                session_id=metadata['session_id'], history_identity='JOURNEY',
                                simulator_sha256=file_sha(metadata['simulator']))
                            if record['simulator_sha256'] != SIMULATOR_SHA256:
                                raise ProtocolError('journey Simulator executable pin differs')
                        client = Client(data, metadata['build_id'], metadata['session_id'], evidence, owner=owner)
                        client.sequence = sequence
                        if metadata.get('history_clear'):
                            record.update(startup_id=startup['id'], history_startup_version=1, fresh_ready=False,
                                          simulator=metadata['simulator'])
                            atomic_json(evidence / 'process.json', record); publish()
                            client.history = JourneyHistory(args, metadata, output, evidence, process, client, startup)
                        # No prior ready exists, and the old publisher is confirmed dead.
                        try:
                            ready = wait_ready(client, process, guard, args.ready_timeout)
                        except ProtocolError as ready_error:
                            if guard is not None and guard.error == 'simulator memory unsamplable':
                                raise _BootRetry(ProtocolError('simulator memory unsamplable')) from ready_error
                            raise
                        if process.poll() is not None:
                            raise ProtocolError('Simulator exited during fresh ready handshake')
                        if generation > 1 and durable_hashes(data) != expected_durable:
                            raise ProtocolError('boot changed durable files across restart')
                        record.update(status='ready', fresh_ready=True, ready_tick=ready.get('tick'), ready_observed_ns=time.time_ns())
                        atomic_json(evidence / 'process.json', record); publish()
                        if guard is not None and client.history is None:
                            client.history = MemoryStopWatch(guard)
                        headroom = record.get('slice_headroom')
                        if isinstance(group.get('journey'), dict) and type(headroom) is int and not isinstance(headroom, bool) and headroom > 0:
                            group['journey']['segment_headroom'] = headroom
                            record['segment_headroom'] = headroom
                        limit = configured_segment_seconds(output, record.get('slice_headroom'))
                        if limit is not None and isinstance(group.get('journey'), dict):
                            group['journey']['segment_seconds'] = limit
                            record['segment_limit_seconds'] = limit
                        if 'journey' in group:
                            from tools.harness import journeys
                            prior = None
                            if group['journey']['name'] in CONTINUE_NAMES:
                                # A blackout leaves prior_receipt unset. Continue
                                # the last menu save, which is still the resume.
                                reference = prior_receipt if prior_receipt is not None else resume_reference
                                prior = read_receipt(reference, metadata)
                                if isinstance(prior, dict):
                                    prior = dict(prior)
                                    prior['_receipt_path'] = reference['path']
                            summary=journeys.run(client,{'journey':group['journey']},evidence,
                                build_evidence=output,prior_receipt=prior,capture_dir=output/'frames')
                            if not isinstance(summary,dict)or summary.get('ok') is not True:raise ProtocolError('process journey failed')
                            if summary.get('segment'):
                                record['segment'] = summary['segment']
                            if summary.get('segment_seconds') is not None:
                                record['segment_seconds'] = summary['segment_seconds']
                            if summary.get('route_complete') is True:
                                route_done = True
                                record['route_complete'] = True
                            receipt=summary.get('receipt')
                            if not isinstance(receipt,dict)or set(receipt)!={'path','sha256'}or receipt['path']!='journey-receipt.json':raise ProtocolError('successful journey missing immutable receipt')
                            prior_receipt={'path':str(evidence/'journey-receipt.json'),'sha256':receipt['sha256']}
                            read_receipt(prior_receipt,metadata)
                            record['journey_receipt']={'path':str((evidence/'journey-receipt.json').relative_to(output)),'sha256':receipt['sha256']}
                            record['journey_summary']='journey-summary.json'
                        else:
                            for commands in group['requests']:
                                result = JourneyClient(client).send(commands, args.timeout, args.max_frames)
                                runner.verify_request_outputs(commands, result, output)
                            prior_receipt=None
                        for path in group.get('outputs', []):
                            runner.verify_png(output / 'frames' / path)
                        runner.finalize_captures(client, data, output)
                        finalized = True
                        runner.qualify_catalog(client, data, output)
                        runner.qualify_field_items(client, data, output)
                        sequence = client.sequence
                        record['last_sequence'] = sequence
                        record['status'] = 'quiescent'; publish()
                        # Freeze the rate before docker stop. Samples taken while
                        # the container is exiting can zero the first segment.
                        rate_samples = list(guard.samples) if guard is not None else ()
                        if guard is not None:
                            guard.stop.set()
                        record['returncode'] = stop_owned(process, owner, data)
                        record['status'] = 'exited'
                        prior_pid = process.pid
                        process = None
                        trace_start = archive_generation(data, output, evidence, trace_start)
                        archived = True
                        record['durable_after'] = durable_hashes(data)
                        if guard is not None and guard.peak_bytes:
                            record['simulator_memory_bytes'] = guard.peak_bytes
                        if guard is not None:
                            measured = bytes_per_minute(rate_samples)
                            if measured is not None:
                                record['bytes_per_minute'] = measured
                                record['mib_per_minute'] = round(measured / (1024 * 1024), 3)
                            remember_segment_rate(output, rate_samples, generation)
                        atomic_json(evidence / 'process.json', record); publish()
                        unexpected_streak = 0
                        if route_done:
                            launched = True
                            break
                    unexpected_streak = 0
                    launched = True
                except _BootRetry as retry:
                    if process is not None:
                        record['returncode'] = stop_owned(process, owner, data)
                        process = None
                    reason = guard.error if guard is not None and guard.error else str(retry.error)
                    ready_present = (data / 'ready.json').exists()
                    container_busy = simulator_container_busy()
                    lock_busy = heavy_lock_busy()
                    # docker create can finish after the launcher is killed. Give
                    # that container a moment to appear before starting another.
                    if not ready_present and not container_busy and not lock_busy:
                        time.sleep(2)
                        container_busy = simulator_container_busy()
                        lock_busy = heavy_lock_busy()
                    allowed = boot_retry_allowed(
                        reason, ready_present, container_busy, lock_busy, boot_attempt,
                        durable_hashes(data) == expected_durable)
                    if not allowed:
                        boot_stopped = reason
                        raise retry.error
                    if guard is not None:
                        guard.close()
                        guard = None
                    attempt_log = evidence / 'simulator-attempt-1.log'
                    current_log = evidence / 'simulator.log'
                    if current_log.is_file() and not current_log.is_symlink() and not attempt_log.exists():
                        current_log.rename(attempt_log)
                    clear_handshake(data, owner)
                    if durable_hashes(data) != expected_durable:
                        boot_stopped = reason
                        raise ProtocolError('restart cleanup changed durable files')
                    client = None
                except ProtocolError as error:
                    if blackout_restart(error, durable_hashes(data) == expected_durable):
                        # The loss is not a receipt. The next group Continues
                        # the menu save that was already on disk.
                        rate_samples = list(guard.samples) if guard is not None else ()
                        if guard is not None:
                            guard.stop.set()
                        if process is not None:
                            record['returncode'] = stop_owned(process, owner, data)
                            prior_pid = process.pid
                            process = None
                        if durable_hashes(data) != expected_durable:
                            raise ProtocolError('blackout wrote a save')
                        record['status'] = 'exited'
                        record['interruption'] = 'blackout'
                        record['game_failure'] = False
                        record['error'] = str(error)
                        trace_start = archive_generation(data, output, evidence, trace_start)
                        archived = True
                        record['durable_after'] = durable_hashes(data)
                        if guard is not None and guard.peak_bytes:
                            record['simulator_memory_bytes'] = guard.peak_bytes
                        if guard is not None:
                            measured = bytes_per_minute(rate_samples)
                            if measured is not None:
                                record['bytes_per_minute'] = measured
                                record['mib_per_minute'] = round(measured / (1024 * 1024), 3)
                            guard.close()
                            guard = None
                        atomic_json(evidence / 'process.json', record); publish()
                        client = None
                        launched = True
                        break
                    code = process.poll() if process is not None else None
                    budget = guard.budget if guard is not None else None
                    reported = game_reported_error(data, evidence)
                    action = unexpected_exit_action(
                        code, reported, durable_hashes(data) == expected_durable,
                        unexpected_streak, budget)
                    if action is None:
                        raise
                    reason = 'simulator exited %s before a game error: %s' % (code, error)
                    record.setdefault('unexpected_exits', []).append({
                        'returncode': code, 'error': str(error), 'attempt': unexpected_streak + 1,
                    })
                    record['unexpected_exit_reason'] = reason
                    if action == 'stop':
                        atomic_json(output / 'outcome.json', {
                            'ok': False, 'game_failure': False,
                            'error': 'simulator exited unexpectedly',
                            'reason': reason, 'returncode': code,
                            'session_id': metadata['session_id'],
                            'process_generations': len(processes),
                            'captures_finalized': finalized,
                            'unexpected_exits': record.get('unexpected_exits'),
                        })
                        return 2
                    if process is not None:
                        record['returncode'] = stop_owned(process, owner, data)
                        process = None
                    if guard is not None:
                        guard.close()
                        guard = None
                    unexpected_streak += 1
                    attempt_log = evidence / ('simulator-attempt-%d.log' % unexpected_streak)
                    current_log = evidence / 'simulator.log'
                    if current_log.is_file() and not current_log.is_symlink() and not attempt_log.exists():
                        current_log.rename(attempt_log)
                    if not simulator_container_busy() and not heavy_lock_busy():
                        time.sleep(2)
                    if simulator_container_busy() or heavy_lock_busy():
                        raise ProtocolError(reason + '; simulator still busy')
                    clear_handshake(data, owner)
                    if durable_hashes(data) != expected_durable:
                        raise ProtocolError('restart cleanup changed durable files')
                    client = None
            if route_done:
                break
        if segmented and not route_done:
            outcome = interruption_result('SEGMENT_BUDGET', metadata['session_id'],
                last_checkpoint=last_checkpoint_name(evidence))
            outcome['segment'] = processes[-1].get('segment') if processes else None
            outcome['process_generations'] = len(processes)
            atomic_json(output / 'outcome.json', outcome)
            return 2
        export_chain_save(scenario, data, output, metadata)
        atomic_json(output / 'outcome.json', {'ok': True, 'session_id': metadata['session_id'],
                                             'process_generations': len(processes)})
        print(output)
        return 0
    except BaseException as error:
        budget = guard.budget if guard is not None else None
        unsamplable = (boot_stopped == 'simulator memory unsamplable'
                       or (guard is not None and guard.error == 'simulator memory unsamplable'))
        if budget not in CLEAN_MEMORY_STOPS and not unsamplable and guard is not None and guard.error:
            error = ProtocolError(guard.error)
        if processes:
            failed = {'status': 'failed', 'error': str(error)}
            if budget in CLEAN_MEMORY_STOPS:
                failed['stop'] = budget
            if guard is not None and guard.peak_bytes:
                failed['simulator_memory_bytes'] = guard.peak_bytes
            if guard is not None and guard.available_kib is not None:
                failed['available_kib'] = guard.available_kib
            if guard is not None:
                measured = bytes_per_minute(guard.samples)
                if measured is not None:
                    failed['bytes_per_minute'] = measured
                    failed['mib_per_minute'] = round(measured / (1024 * 1024), 3)
            processes[-1].update(failed)
            atomic_json(evidence / 'process.json', processes[-1])
            publish()
        # Never reset/recover a failed command into success. A poisoned pending
        # request cannot safely quiesce; stop its owned producer and archive it.
        if (client is not None and not finalized and client._pending_id is None
                and not metadata.get('history_clear')):
            try:
                runner.finalize_captures(client, data, output)
                finalized = True
            except BaseException as capture_error:
                atomic_json(output / 'artifact-finalization.json', {'quiescent': False, 'error': str(capture_error)})
        if budget in CLEAN_MEMORY_STOPS or unsamplable:
            if budget in CLEAN_MEMORY_STOPS:
                outcome = interruption_result(budget, metadata['session_id'],
                    memory_bytes=guard.peak_bytes or guard.simulator_bytes,
                    last_checkpoint=last_checkpoint_name(evidence),
                    slice_current=guard.slice_current, slice_max=guard.slice_max,
                    available_kib=guard.available_kib)
            else:
                outcome = {'ok': False, 'game_failure': False, 'error': 'simulator memory unsamplable',
                           'session_id': metadata['session_id'],
                           'last_checkpoint': last_checkpoint_name(evidence),
                           'launcher_logs': launcher_logs(evidence)}
            outcome['process_generations'] = len(processes)
            outcome['captures_finalized'] = finalized
            atomic_json(output / 'outcome.json', outcome)
            return 2
        atomic_json(output / 'outcome.json', {'ok': False, 'session_id': metadata['session_id'],
                                             'error': str(error), 'process_generations': len(processes),
                                             'captures_finalized': finalized})
        return 1
    finally:
        if guard is not None:
            guard.close()
        if process is not None:
            try:
                returncode = stop_owned(process, owner, data)
                if processes:
                    processes[-1].update(status='failed-exited', returncode=returncode)
            except UnconfirmedExit as error:
                if processes:
                    processes[-1].update(status='exit-unconfirmed', error=str(error))
                atomic_json(output / 'outcome.json', {'ok':False, 'error':str(error),
                    'session_id':metadata['session_id'], 'data_retained':str(data)})
                raise
            finally:
                if processes:
                    atomic_json(evidence / "process.json", processes[-1])
                publish()
        if evidence is not None and not archived:
            archive_generation(data, output, evidence, trace_start)
