"""Battle-menu and clip decisions for the lane B simulator driver.

The move list is already open when a Hyper Potion becomes the plan, and a
failed ffmpeg encode used to raise out of the fight before the save.

A harness `record` command holds its request open until every named frame
is stored, and the runtime accepts no other request until then. Recording
the whole clip on the first step leaves the player standing with no
buttons. Each live command is recorded only for the frames it consumes,
and the saved frames stay in capture order. A later recording of the
same name overwrites the low frame numbers of a chunk and leaves the
old tail on disk. That tail is an earlier segment, not the end of the
new chunk.
"""
import re
import subprocess
from pathlib import Path


def leave_move_menu_for_item(in_move_select, plan):
    """B leaves FIGHT's move list so the bag command can use the item."""
    return bool(in_move_select) and isinstance(plan, tuple) and len(plan) > 0 and plan[0] == 'item'


def battle_continues_after_clip(returncode):
    """A gray-clip encode never cancels the battle or the save after it."""
    del returncode
    return True


def command_span(commands):
    """Frames a harness request spends running these commands."""
    span = 0
    for command in commands:
        parts = str(command).split()
        if len(parts) >= 2 and parts[0] == 'wait' and parts[1].isdigit():
            span += int(parts[1])
        else:
            span += 1
    return span


def attach_record(commands, name, chunk, clip_left):
    """Prefix one live command with a record that ends when that input ends.

    The record count is the record command's own frame plus the frames the
    rest of the request consumes, and never more than the frames still owed
    to the clip. It is never the whole remaining clip, so the request cannot
    sit open after the buttons stop.
    """
    commands = [str(command) for command in commands]
    if clip_left <= 0:
        return commands, 0, clip_left
    take = min(command_span(commands) + 1, clip_left)
    recorded = [f'record {name}-{int(chunk):04d} {take}', *commands]
    if int(recorded[0].split()[-1]) > command_span(recorded):
        raise ValueError('record outlives the commands in its request')
    return recorded, take, clip_left - take


def clip_frames(folder, name, since=None):
    """Display frames in capture order.

    ``since`` is a nanosecond timestamp from the moment this clip was armed.
    A later recording of the same name reuses the low frame numbers and
    leaves the previous clip's higher frames on disk. Those older files are
    a different recording. Including them splices that recording's tail,
    such as a bag menu, onto this recording's battle.

    One ``record`` writes a chunk as frames 1..N, in that order. The next
    recording of the same name starts again at frame 1 and overwrites only
    as many files as it captures. The previous recording's higher frame
    numbers stay on disk with their old write times, so a sort of every
    file by time plays the tail of an old chunk in the middle of the new
    one. A drop in write time as the frame number increases is that leftover
    tail. It is its own earlier segment. Inside a segment the frame number
    is the order, and the segments play by the time they were captured.
    """
    pattern = re.compile(rf'^{re.escape(name)}-(\d+)-(\d+)-display\.png$')
    by_chunk = {}
    for path in Path(folder).glob(f'{name}-*-display.png'):
        match = pattern.match(path.name)
        if path.name.endswith('-display.png') and match:
            mtime = path.stat().st_mtime_ns
            if since is not None and mtime < since:
                continue
            by_chunk.setdefault(int(match.group(1)), []).append(
                (int(match.group(2)), mtime, path))
    segments = []
    for chunk, items in by_chunk.items():
        items.sort()
        current = [items[0]]
        for frame, mtime, path in items[1:]:
            if mtime < current[-1][1]:
                segments.append((chunk, current))
                current = []
            current.append((frame, mtime, path))
        segments.append((chunk, current))
    segments.sort(key=lambda item: (item[1][0][1], item[0], item[1][0][0]))
    return [path for _, segment in segments for _, _, path in segment]


def encode_clip(frames, target):
    """Write every frame, in the given order, as a 30fps gray game screen.

    The concat demuxer presents these PNGs at 25fps and drops the ones that
    miss a tick, so a continuous recording has to be an image sequence at
    the capture rate.
    """
    frames = [Path(frame) for frame in frames]
    target = Path(target)
    if not frames:
        raise ValueError('encode_clip requires frames')
    sequence = target.parent / f'.{target.stem}-frames'
    if sequence.exists():
        for child in sequence.iterdir():
            child.unlink()
    else:
        sequence.mkdir(parents=True)
    for index, frame in enumerate(frames, start=1):
        link = sequence / f'f{index:05d}.png'
        if link.exists() or link.is_symlink():
            link.unlink()
        link.symlink_to(frame)
    command = [
        'ffmpeg', '-y', '-framerate', '30', '-i', str(sequence / 'f%05d.png'),
        '-vf', "lutrgb=r='gte(val\\,128)*255':g='gte(val\\,128)*255':b='gte(val\\,128)*255',format=gray",
        '-c:v', 'libx264', '-crf', '0', '-pix_fmt', 'gray', str(target),
    ]
    done = subprocess.run(command, capture_output=True, text=True)
    for child in sequence.iterdir():
        child.unlink()
    sequence.rmdir()
    if done.returncode != 0 or not target.exists():
        raise RuntimeError((done.stderr or 'ffmpeg failed')[-400:])
    return target


def _chunk_groups(frames):
    groups = []
    current = None
    last = None
    for path in frames:
        match = re.search(r'-(\d+)-(\d+)-display\.png$', path.name)
        chunk = int(match.group(1)) if match else 0
        if chunk != last:
            current = []
            groups.append(current)
            last = chunk
        current.append(path)
    return groups


def _scene_class(path):
    """Map tiles are the large frames. Battle text and torn battle buffers are smaller."""
    return 'map' if path.stat().st_size >= 6000 else 'battle'


def coherent_clip_frames(folder, name):
    """Drop a chunk's leading frames when they revive a scene that chunk already left.

    Each recorded command screenshots the working image. After a battle the
    next command's first frames can still hold the previous battle, including
    a byte-for-byte copy of a frame the previous command had already moved
    past, and then the real map. A frame that repeats one of those abandoned
    images, or a leading battle run on a command that starts and ends on the
    map, is not a second live scene.
    """
    groups = _chunk_groups(clip_frames(folder, name))
    superseded = set()
    last_class = None
    kept = []
    for group in groups:
        digest = [path.read_bytes() for path in group]
        classes = [_scene_class(path) for path in group]
        start = 0
        while start < len(group) and digest[start] in superseded:
            start += 1
        # A command that was already on the map can still open with a torn
        # battle buffer and only reach the map partway through. Drop that
        # prefix. A battle that is still underway stays, because the previous
        # command ended on the battle and these frames match it.
        if last_class is not None and last_class in classes[start:]:
            while start < len(group) and classes[start] != last_class:
                start += 1
        chosen = group[start:]
        kept.extend(chosen)
        final = digest[-1]
        for picture in digest:
            if picture != final:
                superseded.add(picture)
        if chosen:
            last_class = _scene_class(chosen[-1])
    return kept


# Lance's pokered sets, from WriteMonMoves at those levels plus Barrier in
# slot 3 of his fifth Pokemon. Every one of them keeps Hyper Beam.
LANCE_MOVES = {
    'gyarados': ('dragonRage', 'leer', 'hydroPump', 'hyperBeam'),
    'dragonair': ('agility', 'slam', 'dragonRage', 'hyperBeam'),
    'aerodactyl': ('supersonic', 'bite', 'takeDown', 'hyperBeam'),
    'dragonite': ('agility', 'slam', 'barrier', 'hyperBeam'),
}
# Poliwhirl's Water move is the Aerodactyl lead and the Dragon hit. Venusaur
# is the switch for a Hyper Beam, and Hypno only stays while he can act.
LANCE_ORDER = ('poliwhirl', 'venusaur', 'pidgeot', 'hypno', 'venomoth', 'golbat')
KEY_SPECIES = ('venusaur', 'poliwhirl', 'hypno', 'pidgeot', 'venomoth', 'golbat')
AGATHA_ORDER = ('hypno', 'venomoth', 'poliwhirl', 'golbat', 'venusaur', 'pidgeot')
LORELEI_ORDER = ('poliwhirl', 'venusaur', 'pidgeot', 'hypno', 'venomoth', 'golbat')
# Onix wants Grass. The fighting trio wants Psychic, then Flying.
BRUNO_ORDER = ('venusaur', 'poliwhirl', 'pidgeot', 'golbat', 'hypno', 'venomoth')
BRUNO_FIGHTING = ('hypno', 'pidgeot', 'golbat', 'venomoth', 'venusaur', 'poliwhirl')
HP_HEAL = 0.30
HP_BEAM = 0.45
FOE_DANGEROUS = 0.18


def _hp_ratio(mon):
    return (mon.get('hp') or 0) / max(1, mon.get('maxHP') or 1)


def _alive(mon):
    return (mon.get('hp') or 0) > 0


def _status(mon):
    status = mon.get('status') or 'none'
    return None if status in ('none', '') else status


def foe_must_recharge(message):
    return 'must recharge' in (message or '').lower()


def foe_threatens_hyper_beam(foe_moves, message):
    return 'hyperBeam' in (foe_moves or ()) and not foe_must_recharge(message)


def _order_for(species):
    if species in LANCE_MOVES:
        return LANCE_ORDER
    if species in ('gengar', 'haunter', 'gastly', 'golbat', 'arbok'):
        return AGATHA_ORDER
    if species in ('dewgong', 'cloyster', 'slowbro', 'jynx', 'lapras'):
        return LORELEI_ORDER
    if species == 'onix':
        return BRUNO_ORDER
    if species in ('hitmonlee', 'hitmonchan', 'machamp'):
        return BRUNO_FIGHTING
    if species in ('alakazam', 'exeggutor'):
        return ('venomoth', 'pidgeot', 'venusaur', 'poliwhirl', 'golbat', 'hypno')
    if species in ('rhydon', 'charizard', 'arcanine'):
        return ('poliwhirl', 'venusaur', 'pidgeot', 'venomoth', 'hypno', 'golbat')
    return KEY_SPECIES


def planned_index(members, species):
    """The first living answer at a quarter HP or more. A sleeper waits."""
    fallback = None
    for name in _order_for(species or ''):
        for index, mon in enumerate(members or [], 1):
            if mon.get('species') != name or (mon.get('hp') or 0) <= 0:
                continue
            if mon.get('status') in ('freeze', 'sleep'):
                continue
            if name == 'hypno' and mon.get('status') == 'paralyze':
                continue
            ratio = (mon.get('hp') or 0) / max(1, mon.get('maxHP') or 1)
            if ratio >= 0.25:
                return index
            if fallback is None:
                fallback = index
    return fallback


def incoming_from_message(message):
    """The species named by 'about to use HITMONCHAN'. The prompt replaces that line."""
    text = message or ''
    marker = 'about to use '
    at = text.lower().find(marker)
    if at < 0:
        return None
    name = text[at + len(marker):].split('!')[0].split('\n')[0]
    name = ''.join(ch for ch in name.lower() if ch.isalnum())
    return name or None


def shift_prompt(members, active, incoming):
    """Buttons for 'Will RED change POKéMON?'.

    The cursor starts on YES. A opens the party for the planned switch.
    Down then A is NO, and the foe sends the next Pokémon with no party menu.
    `incoming` is the species from the line the prompt just replaced. The
    battle snapshot still names the fainted Pokémon.
    """
    want = planned_index(members, incoming)
    if want and want != active:
        return ['wait 14', 'press a', 'wait 8'], want
    return ['wait 14', 'press down', 'press a', 'wait 8'], None


def _find(members, species, predicate):
    for index, mon in enumerate(members or [], 1):
        if mon.get('species') == species and predicate(mon):
            return index, mon
    return None, None


def heal_choice(bag, mon):
    """Sleep takes an Awakening or a Full Heal. The last Full Restore stays for a status."""
    bag = bag or {}
    status = _status(mon)
    if status == 'sleep':
        if bag.get('awakening', 0) > 0:
            return 'awakening'
        if bag.get('fullHeal', 0) > 0:
            return 'fullHeal'
        if bag.get('fullRestore', 0) > 0:
            return 'fullRestore'
    if status in ('paralyze', 'freeze', 'burn', 'poison', 'badPoison'):
        if bag.get('fullHeal', 0) > 0:
            return 'fullHeal'
        if bag.get('fullRestore', 0) > 0:
            return 'fullRestore'
    if bag.get('maxPotion', 0) > 0:
        return 'maxPotion'
    if bag.get('hyperPotion', 0) > 0:
        return 'hyperPotion'
    if bag.get('fullRestore', 0) >= 2:
        return 'fullRestore'
    return None


def choose_battle_item(members, foe, bag, message='', foe_moves=(), skip=(), active=None):
    """The item to use before FIGHT, and the party slot it targets.

    A fainted key Pokemon is revived while the foe still has a fight left.
    A preferred Pokemon under the HP line gets a potion. Paralysis on that
    Pokemon, Hypno first, spends a Full Restore. The score of whoever is
    already on the field does not cancel the revive.
    """
    members = list(members or [])
    bag = bag or {}
    foe = foe or {}
    if (foe.get('hp') or 0) <= 0:
        return None
    foe_ratio = (foe.get('hp') or 0) / max(1, foe.get('maxHP') or 1)
    dangerous = foe_ratio >= FOE_DANGEROUS
    order = _order_for(foe.get('species') or '')
    skipped = set(skip or ())
    revive_item = 'revive' if bag.get('revive', 0) > 0 else None
    if revive_item is None and bag.get('maxRevive', 0) > 0:
        revive_item = 'maxRevive'
    if dangerous and revive_item:
        # One Revive for the answer who is down. A later fainted teammate
        # waits, so the bag still has a bottle for the next room.
        for species in order:
            if species not in KEY_SPECIES:
                continue
            index, mon = _find(members, species, lambda mon: True)
            if not index or index in skipped or mon is None:
                continue
            if not _alive(mon):
                return (revive_item, index)
            break

    def cure_item(mon):
        if _status(mon) not in ('paralyze', 'freeze', 'sleep', 'burn', 'poison', 'badPoison'):
            return None
        return heal_choice(bag, mon)

    if active and 1 <= active <= len(members):
        mon = members[active - 1]
        item = cure_item(mon) if mon.get('species') in KEY_SPECIES and _alive(mon) else None
        if item:
            return (item, active)
    for species in order:
        index, mon = _find(members, species, _alive)
        if not index or index in skipped:
            continue
        item = cure_item(mon)
        if item:
            return (item, index)
        break
    if not dangerous:
        return None
    limit = HP_BEAM if foe_threatens_hyper_beam(foe_moves, message) else HP_HEAL
    # The Pokémon who is out gets the potion. A full teammate earlier in
    # the list must not hide him.
    if active and 1 <= active <= len(members):
        mon = members[active - 1]
        if mon.get('species') in KEY_SPECIES and _alive(mon) and _hp_ratio(mon) < limit:
            item = heal_choice(bag, mon)
            if item:
                return (item, active)
    for species in order:
        index, mon = _find(members, species, _alive)
        if not index or index in skipped:
            continue
        if _hp_ratio(mon) < limit:
            item = heal_choice(bag, mon)
            if item:
                return (item, index)
        break
    return None


def choose_field(members, foe_species, message='', foe_moves=()):
    """Who should be on the field for Lance, or None when another picker decides.

    Poliwhirl leads the Water hits. He steps aside for a conscious teammate
    when Hyper Beam is live and his own HP is under the line. A recharge
    turn is the turn to attack, so he stays. A paralyzed Hypno does not.
    """
    if foe_species not in LANCE_MOVES:
        return None
    members = list(members or [])
    living = [(index, mon) for index, mon in enumerate(members, 1) if _alive(mon)]
    if not living:
        return None

    def can_fight(mon):
        return not (mon.get('species') == 'hypno' and _status(mon) == 'paralyze')

    pool = [(index, mon) for index, mon in living if can_fight(mon)] or living
    beam = foe_threatens_hyper_beam(foe_moves or LANCE_MOVES[foe_species], message)
    answer = None
    for species in LANCE_ORDER:
        for index, mon in pool:
            if mon.get('species') == species and _hp_ratio(mon) >= 0.25:
                answer = (index, mon)
                break
        if answer:
            break
    if answer is None:
        answer = pool[0]
    if beam and _hp_ratio(answer[1]) < HP_BEAM:
        safer = [pair for pair in pool if _hp_ratio(pair[1]) >= HP_BEAM and pair[0] != answer[0]]
        if safer:
            safer.sort(key=lambda pair: _hp_ratio(pair[1]), reverse=True)
            return safer[0][0]
    return answer[0]


def walk_allowed(state):
    """A direction while a battle is still ongoing steps the player and can roll an encounter."""
    if not isinstance(state, dict) or state.get('root') != 'overworld':
        return False
    battle = state.get('battle') or {}
    if battle.get('present') is False or not battle.get('phase'):
        return True
    return battle.get('phase') == 'ended' or battle.get('outcome') not in (None, 'ongoing')
