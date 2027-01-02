"""Bounded source-driven Brock journey; receives an already-owned Client.

No process launch, mailbox access, RNG simulation, Source writes or save copying.
Natural mode permits only the inherited first new-game seed fixture.
"""
import hashlib
import copy
import heapq
import json
import math
import time
from pathlib import Path
from tools.harness.parcel_journey import (
    ParcelJourney, Geometry, Step, sequence, load_geometry, project_connection, arrival_zone_id,
    pallet_north_gap, ROUTE1_SOUTH, NAMES as PARCEL_NAMES, REVISION, PALLET_ZONE_ID, LAB_ZONE_ID,
    PALLET_LAB_DOOR, STORY_NORTH_GAP, FLAGS,
)
from tools.harness.early_house_journey import visit_early_houses, VISITS
from tools.harness.journeys import lookup, DIRECTIONS, LAB_RIVAL_PAYOUT
from tools.harness.protocol import ProtocolError, atomic_json

MAPS={"Route2":"pokered:ROUTE_2","ViridianForestSouthGate":"pokered:VIRIDIAN_FOREST_SOUTH_GATE","ViridianForest":"pokered:VIRIDIAN_FOREST","ViridianForestNorthGate":"pokered:VIRIDIAN_FOREST_NORTH_GATE","PewterCity":"pokered:PEWTER_CITY","PewterGym":"pokered:PEWTER_GYM","PewterMart":"pokered:PEWTER_MART","PewterPokecenter":"pokered:PEWTER_POKECENTER"}
ALL_NAMES=dict(PARCEL_NAMES,**MAPS)
BROCK="pokered:PEWTER_GYM:objects:1"
JR="pokered:PEWTER_GYM:objects:2"
FOREST=[f"pokered:VIRIDIAN_FOREST:objects:{i}"for i in (2,3,4)]
FAMILIES={'squirtle':{'squirtle','wartortle','blastoise'},'bulbasaur':{'bulbasaur','ivysaur','venusaur'},'charmander':{'charmander','charmeleon','charizard'}}
FIXED_DAMAGE={'dragonRage':40,'sonicBoom':20}
# A fresh battle grew about 1 GB a minute. Yield before six minutes of play
# so the menu save and shutdown fit inside eight minutes of simulator uptime.
# After the first segment measures a rate, later slices use that rate so they
# end at or below 70% of the headroom recorded at launch, and never past 30 minutes.
# Route 24 resumes a1575d21 and 64741a82 also cap a slice at six fights or at
# 60% of the headroom measured at admission, whichever comes first. The save
# opens only while that room still holds the dialog.
SLICE_SECONDS=360
BATTLE_HOLD=300
MAX_SEGMENT_SECONDS=30 * 60
SEGMENT_FIGHT_CAP=6
SEGMENT_ROOM_NUMERATOR=60
SEGMENT_ROOM_DENOMINATOR=100
# Container bytes at the first wild intro. a1575d21 preparation-1-intro was
# 2195802030 (2094.1 MiB). 64741a82 was 2161442291 (2061.3 MiB).
FIRST_INTRO_BYTES=2195802030
# Largest later intro-to-intro step. a1575d21 fight 8 grew 421980537 (402.4 MiB).
# 64741a82 fight 8 grew 413390602 (394.2 MiB).
FIGHT_STEP_BYTES=421980537
# a1575d21 caught-fight intro 4924180004 through brock-save-dialog 6039797760.
CATCH_SAVE_BYTES=1115617756
# Bubble 2HKOs Brock's Onix from level 15, before Bide can release. Levels 13
# and 14 leave Onix alive for that release. Wartortle at 16 is not required.
TRAINING_LEVEL=15
# Continue is proven, so one campaign may use forty menu-save processes.
MAX_PROCESS_GROUPS=40
LAB_RIVAL_ID='authored:oaks_lab:npc:2'
PRIZE_TEXT='RED got ¥175\nfor winning!'
# objects:2 is the south Bug Catcher. His sight covers the path to the Potion,
# so the forest approach only enters and menu-saves. Each trainer is its own
# later slice. 'forest' remains a legacy receipt name for that approach.
FOREST_BY_PHASE={'forest-'+trainer.rsplit(':',1)[1]: trainer for trainer in FOREST}
# Route 3 objects 2..9, the Pewter-side Center, Mt Moon, Route 4, a Cerulean
# heal, then the Mart. The rival, Nugget Bridge, and the Route 24 Rocket come
# before the Bellsprout. The grind floors at level 23, the Center recomputes
# the 90% table, then the gym trainers, then Misty. Vermilion follows: Bill,
# the burgled house, the underground, the ship, Cut, and Lt. Surge. Celadon
# follows that Thunder Badge save: Route 9, Rock Tunnel, Lavender, the west
# underground, the Dept. Store, the Erika grind, then Erika. The Rainbow Badge
# save continues through the hideout, the tower, the eastern road, the Safari
# Zone, and Koga. Each one menu-saves. Koga's own save is the Soul Badge.
ROUTE3_PHASES=tuple('route3-%d'%index for index in range(2,10))
CERULEAN_PHASES=ROUTE3_PHASES+(
    'pewter-side-center','moon-rocket','moon-fossil','route4','cerulean-heal',
    'cerulean-mart','nugget-bridge','catch-bellsprout','bellsprout-grind',
    'cerulean-center','gym-trainers','misty',
    'bill','burgled-rocket','route5','underground','route6',
    'vermilion-center','vermilion-mart','ss-anne','teach-cut','surge-prep','surge',
    'route9','rock-tunnel','lavender','celadon-road','celadon-center',
    'celadon-mart','erika-prep','erika',
    'game-corner','hideout-key','hideout-giovanni','hideout-exit',
    'tower-rival','tower-ghost','tower-flute',
    'snorlax','fuchsia-road','safari','strength','koga-prep','koga',
)
PHASE_NAMES=(
    'parcel-received','parcel-delivered','parcel-ready','viridian-houses','route2-capture',
    'forest-approach',*FOREST_BY_PHASE,
    'prepared','pewter-houses','gym-jr','brock',
    *CERULEAN_PHASES,
)
# When one of these phases returns, menu-save before the next phase. The clock
# yield still splits a long phase such as the level grind. A fight is never in the
# same slice as level-8 preparation. Brock's own save is the menu save before Route 3.
# Misty saves before Bill. Surge saves before Route 9. Erika's own save is the
# Rainbow Badge, so the next slice starts at the Game Corner. Koga's own save
# is the Soul Badge, so his phase is the last one and is not a slice end.
SLICE_ENDS=frozenset({
    'route2-capture','forest-approach',*FOREST_BY_PHASE,
    'prepared','pewter-houses','gym-jr','brock',
    *(name for name in CERULEAN_PHASES if name!='koga'),
})
LEGACY_SEGMENTS={'forest':'forest-approach'}
WITNESS_NAMES=('capture','preparation_switch','forest_potion')


class SegmentYield(Exception):
    """The slice clock ran out on the overworld. Not a game failure."""


def segment_growth_budget(headroom_bytes):
    """Bytes of container growth that spend 70% of the headroom at launch."""
    if type(headroom_bytes) is not int or isinstance(headroom_bytes, bool) or headroom_bytes <= 0:
        return None
    return (headroom_bytes * 7) // 10


def growth_reaches_headroom(baseline, current, headroom):
    """True when this segment's growth has reached 70% of launch headroom."""
    budget = segment_growth_budget(headroom)
    if budget is None or type(baseline) is not int or isinstance(baseline, bool):
        return False
    if type(current) is not int or isinstance(current, bool):
        return False
    return current - baseline >= budget


def segment_limit_seconds(headroom_bytes, bytes_per_minute):
    """Play time that stays within 70% of launch headroom, at most 30 minutes.

    A measured rate of zero has no growth to budget, so the cap is 30 minutes.
    The live 70% check still ends a slice that starts growing later.
    """
    if segment_growth_budget(headroom_bytes) is None:
        return None
    if type(bytes_per_minute) is not int or isinstance(bytes_per_minute, bool) or bytes_per_minute < 0:
        return None
    if bytes_per_minute == 0:
        return MAX_SEGMENT_SECONDS
    seconds = (segment_growth_budget(headroom_bytes) * 60) // bytes_per_minute
    if seconds < 1:
        seconds = 1
    return min(MAX_SEGMENT_SECONDS, seconds)


def segment_room_bytes(headroom_bytes):
    """Bytes of container size that spend 60% of the headroom at admission."""
    if type(headroom_bytes) is not int or isinstance(headroom_bytes, bool) or headroom_bytes <= 0:
        return None
    return (headroom_bytes * SEGMENT_ROOM_NUMERATOR) // SEGMENT_ROOM_DENOMINATOR


def segment_fight_cost(fights, first_intro=FIRST_INTRO_BYTES, step=FIGHT_STEP_BYTES, catch_save=CATCH_SAVE_BYTES):
    """Container bytes after this many fights, including the catch save dialog.

    The first intro is the measured container size. Each later fight adds the
    largest measured intro step. The last fight adds the caught fight's
    intro-to-dialog growth so the menu save is not opened on a full slice.
    """
    if type(fights) is not int or isinstance(fights, bool) or fights < 1:
        return None
    if type(first_intro) is not int or isinstance(first_intro, bool) or first_intro < 0:
        return None
    if type(step) is not int or isinstance(step, bool) or step < 0:
        return None
    if type(catch_save) is not int or isinstance(catch_save, bool) or catch_save < 0:
        return None
    return first_intro + (fights - 1) * step + catch_save


def segment_fight_limit(headroom_bytes, cap=SEGMENT_FIGHT_CAP):
    """Fights that finish inside the room. Six, or fewer when 60% is smaller.

    None headroom means the admission figure is not on this process, so only
    the six-fight cap applies. A bad headroom is None. Zero means one fight
    and its save dialog do not fit.
    """
    if headroom_bytes is None:
        return cap
    room = segment_room_bytes(headroom_bytes)
    if room is None or type(cap) is not int or isinstance(cap, bool) or cap < 1:
        return None
    limit = 0
    for count in range(1, cap + 1):
        cost = segment_fight_cost(count)
        if cost is None or cost > room:
            break
        limit = count
    return limit


def should_yield(age, battle=False, limit=None):
    if type(age) not in (int, float) or isinstance(age, bool):
        return False
    cap = SLICE_SECONDS if limit is None else limit
    if type(cap) not in (int, float) or isinstance(cap, bool) or cap <= 0:
        return False
    if cap > MAX_SEGMENT_SECONDS:
        cap = MAX_SEGMENT_SECONDS
    # The short default still refuses a new battle after five minutes.
    # A measured longer slice may fight until that slice's own clock.
    if battle and cap <= SLICE_SECONDS:
        return age >= min(BATTLE_HOLD, cap)
    return age >= cap


def _segment_journey(name):
    return {'name': name, 'segment': 'brock', 'training_level': TRAINING_LEVEL}


def brock_segment_scenario(count=MAX_PROCESS_GROUPS):
    if type(count) is not int or not 2 <= count <= MAX_PROCESS_GROUPS:
        raise ProtocolError('Brock segments require 2..%d process groups' % MAX_PROCESS_GROUPS)
    groups=[{'journey': _segment_journey('brock-natural')}]
    groups.extend({'restart': True, 'journey': _segment_journey('brock-continue')} for _ in range(count - 1))
    return {'processes': groups}


def brock_resume_scenario(count=MAX_PROCESS_GROUPS):
    """Continue a menu save. The caller adds resume_from after the build id matches."""
    if type(count) is not int or not 2 <= count <= MAX_PROCESS_GROUPS:
        raise ProtocolError('Brock segments require 2..%d process groups' % MAX_PROCESS_GROUPS)
    groups=[{'journey': _segment_journey('brock-continue')}]
    groups.extend({'restart': True, 'journey': _segment_journey('brock-continue')} for _ in range(count - 1))
    return {'processes': groups}


def _continuation_game_matches(prior, identity, receipt_path):
    """True when this process is the same shipped game as the receipt.

    A legacy receipt stores the full fingerprint, and that stamp has to equal
    the build id. A receipt with dev_sha256 stores the shipped triple instead.
    The dev hash is lineage and is not compared. HEAD is lineage only.
    """
    from tools.harness.restarting import current_shipped_game, saved_shipped_game, source_hash_of
    prior_source = source_hash_of(prior.get('build_id'))
    recorded = prior.get('source_sha256')
    legacy = 'dev_sha256' not in prior
    ident_source = identity.get('source_sha256') or source_hash_of(identity.get('build_id'))
    claimed = source_hash_of(identity.get('build_id'))
    if identity.get('source_sha256') and claimed and identity.get('source_sha256') != claimed:
        return False
    exact = True
    if legacy and recorded is not None and recorded != prior_source:
        exact = False
    if not prior_source or prior_source != ident_source:
        exact = False
    for key in ('pdx_sha256', 'sdk_version'):
        left, right = prior.get(key), identity.get(key)
        if left and right and left != right:
            exact = False
    path = receipt_path or prior.get('_receipt_path')
    if exact and identity.get('shipped_game') is None:
        return True
    saved = saved_shipped_game(prior, path)
    current = identity.get('shipped_game')
    if current is None and identity.get('bundle'):
        current = current_shipped_game(identity)
    if exact:
        return bool(saved and current and saved == current) if identity.get('shipped_game') is not None else True
    return bool(saved and current and saved == current)


def continuation_parent(prior, identity, receipt_path=None):
    """Earlier session id when the same game continues under a new session.

    The game is the shipped Source, the shipped pdx, and the SDK. A legacy
    receipt still stores the full fingerprint. HEAD and Source/dev are lineage
    only. The same session keeps the parent already stored on the receipt.
    """
    if (not isinstance(prior, dict) or not isinstance(identity, dict)
            or prior.get('schema') != 1 or prior.get('kind') != 'brock-saved'):
        raise ProtocolError('missing or wrong-build Brock continuation receipt')
    if not _continuation_game_matches(prior, identity, receipt_path):
        raise ProtocolError('missing or wrong-build Brock continuation receipt')
    session = prior.get('session_id')
    if not isinstance(session, str) or not session:
        raise ProtocolError('missing or wrong-build Brock continuation receipt')
    if session == identity.get('session_id'):
        parent = prior.get('parent_session_id')
        if parent is None:
            return None
        if not isinstance(parent, str) or not parent:
            raise ProtocolError('missing or wrong-build Brock continuation receipt')
        return parent
    return session


def _party_members(party):
    if isinstance(party, dict):
        party = party.get('members')
    return party if isinstance(party, list) else None


def identity_problems(before, after):
    """Name the saved fields a Continue must reproduce. Empty means equal."""
    if not isinstance(before, dict) or not isinstance(after, dict):
        return ['state']
    problems=[]
    if before.get('zone_id') != after.get('zone_id'):
        problems.append('map')
    left, right = before.get('player') or {}, after.get('player') or {}
    if (left.get('x'), left.get('y'), left.get('facing')) != (right.get('x'), right.get('y'), right.get('facing')):
        problems.append('position')
    if before.get('party') != after.get('party'):
        problems.append('party')
    if [member.get('hp') if isinstance(member, dict) else None for member in (_party_members(before.get('party')) or [])] != [member.get('hp') if isinstance(member, dict) else None for member in (_party_members(after.get('party')) or [])]:
        if 'hp' not in problems:
            problems.append('hp')
    left_bag, right_bag = before.get('inventory') or {}, after.get('inventory') or {}
    if left_bag.get('money') != right_bag.get('money'):
        problems.append('money')
    if left_bag.get('slots') != right_bag.get('slots') or (left_bag != right_bag and left_bag.get('money') == right_bag.get('money') and 'items' not in problems):
        if left_bag.get('slots') != right_bag.get('slots') or left_bag != right_bag:
            problems.append('items')
    if before.get('flags') != after.get('flags'):
        problems.append('story flags')
    if before != after and not problems:
        problems.append('state')
    return problems


def lab_witness(before, after, trainers, stage, blue_present, messages=None):
    """Live lab oracles. The prize sentence is a screenshot, not a snapshot field."""
    problems=[]
    if before != 3000 or after != 3175:
        problems.append('money')
    try:
        registered = boolean_map(trainers, 'trainers').get(LAB_RIVAL_ID) is True
    except ProtocolError:
        registered = False
    if not registered:
        problems.append('OPP_RIVAL1')
    if stage != 'done':
        problems.append('stage')
    if blue_present:
        problems.append('BLUE')
    if messages is not None and PRIZE_TEXT not in messages:
        pass
    return problems
SOURCE_SHOP_STOCK={
    'pokered:VIRIDIAN_MART:objects:1':('pokeBall','antidote','parlyzHeal','burnHeal'),
    'pokered:PEWTER_MART:objects:1':('pokeBall','potion','escapeRope','antidote','burnHeal','awakening','parlyzHeal'),
}

def require_shop_stock(clerk,item):
    if clerk not in SOURCE_SHOP_STOCK or item not in SOURCE_SHOP_STOCK[clerk]:
        raise ProtocolError('planned purchase absent from pinned Blue source stock: '+str(clerk)+':'+str(item))

class NaturalBlackout(ProtocolError):
    """A genuine terminal loss; only an explicit bounded recovery may resume."""



def _reciprocal_grass(model,point,other,direction):
    if not model.inside(other) or not model.grass[other[1]][other[0]]:
        return False
    back = {'up': 'down', 'down': 'up', 'left': 'right', 'right': 'left'}[direction]
    forward = model.terrain_step(point, direction)
    reverse = model.terrain_step(other, back)
    return bool(forward and reverse and forward.destination == other and reverse.destination == point
                and forward.kind != 'ledge' and reverse.kind != 'ledge')


def reciprocal_grass(model):
    """Grass cells that have a passable grass neighbor in the opposite direction."""
    cells = set()
    for y in range(model.height):
        for x in range(model.width):
            point = (x, y)
            if not model.grass[y][x] or model.collision[y][x]:
                continue
            for direction, (dx, dy) in DIRECTIONS.items():
                if _reciprocal_grass(model, point, (x + dx, y + dy), direction):
                    cells.add(point)
                    break
    return cells


def training_lane(model,origin,occupied):
    candidates=[]
    for y in range(model.height):
        for x in range(model.width):
            point=(x,y)
            if not model.grass[y][x]or model.collision[y][x]or point in occupied:continue
            for direction,(dx,dy)in DIRECTIONS.items():
                other=(x+dx,y+dy)
                if not _reciprocal_grass(model,point,other,direction) or other in occupied:continue
                try:route=model.path(origin,{point},occupied)
                except ProtocolError:continue
                candidates.append((len(route),point,other))
    if not candidates:raise ProtocolError('no reachable reciprocal source grass lane')
    _,a,b=min(candidates);return a,b


def boolean_map(value,label):
    if value==[]:return {}
    if not isinstance(value,dict)or any(not isinstance(k,str)or type(v)is not bool for k,v in value.items()):raise ProtocolError('invalid boolean map: '+label)
    return value


def finite(value,label,minimum=0):
    if type(value)not in (int,float)or not math.isfinite(value)or value<minimum:raise ProtocolError('invalid move metadata: '+label)
    return value


def move_score(move,level=None):
    """Transparent heuristic only; never predicts random rolls or outcomes."""
    if not isinstance(move,dict)or not isinstance(move.get('key'),str)or type(move.get('index'))is not int:raise ProtocolError('actual legal move descriptor required')
    pp=finite(move.get('pp'),'pp')
    power=finite(move.get('power'),'power');accuracy=finite(move.get('accuracy'),'accuracy')
    if move.get('power_rule'):
        power=finite(move.get('effective_power'),'effective_power')
    if move.get('category')not in {'physical','special','status'}:raise ProtocolError('unknown move category')
    if pp<=0 or move['category']=='status':return 0
    if move.get('ohko')or move['key']in {'hornDrill','fissure','guillotine','sheerCold'}:return 0 # Dedicated OHKO path is not this damage heuristic.
    effectiveness=finite(move.get('effectiveness'),'effectiveness');stab=finite(move.get('stab'),'stab')
    if effectiveness==0:return 0
    accuracy=finite(move.get('effective_accuracy',accuracy),'effective_accuracy')
    if not 0<=accuracy<=100:raise ProtocolError('invalid effective accuracy')
    if move.get('damage_rule')=='endeavor':return finite(move.get('fixed_damage'),'fixed_damage')*accuracy/100
    if move['key'] in FIXED_DAMAGE:
        if 'effective_accuracy'not in move:raise ProtocolError('fixed damage requires actual effective_accuracy')
        return FIXED_DAMAGE[move['key']]*accuracy/100
    if power<=0:return 0
    attack=finite(move.get('attack'),'attack',minimum=0.001);defense=finite(move.get('defense'),'defense',minimum=0.001)
    base=power*attack/defense if level is None else ((2*finite(level,'level',minimum=1)/5+2)*power*attack/defense/50+2)
    return base*effectiveness*stab*(1 if move.get('accuracy')==0 else accuracy/100)


def battle_medicine_choice(journey, player, inventory, battle):
    """Default battle medicine. Cerulean replaces this for the Brock segment."""
    if getattr(journey, "_suppress_medicine", False):
        return None
    choice = getattr(journey, "battle_medicine_choice", None)
    if choice is not None and choice is not battle_medicine_choice:
        return choice(player, inventory, battle)
    return choose_battle_medicine(player, inventory)


def choose_battle_medicine(mon, inventory):
    """Use actual medicine stock and observed HP, without predicting damage."""
    hp = finite(mon.get('hp'), 'hp')
    maximum = finite(mon.get('maxHP'), 'maxHP', minimum=1)
    quantities = inventory.get('quantities', {})
    if hp <= 0:
        return None
    available = [(amount, item) for amount, item in (
        (20, 'potion'), (50, 'superPotion'), (200, 'hyperPotion'),
        (maximum, 'maxPotion'), (maximum, 'fullRestore'))
        if quantities.get(item, 0) > 0]
    missing = maximum - hp
    sufficient = [row for row in available if row[0] >= missing]
    medicine = min(sufficient)[1] if sufficient else max(available)[1] if available else None
    if medicine and hp * 3 <= maximum:
        return medicine
    if mon.get('status') in {'poison', 'badPoison'} and quantities.get('antidote', 0) > 0:
        return 'antidote'
    if medicine and hp * 3 < maximum * 2:
        return medicine
    return None


def choose_move(moves,level=None,enemy_hp=None):
    moves=sequence(moves,'battle.legal_moves');indices=set();ranked=[]
    for move in moves:
        if not isinstance(move,dict)or type(move.get('index'))is not int:raise ProtocolError('actual legal move descriptor required')
        if move['index'] in indices or not 1<=move['index']<=4:raise ProtocolError('duplicate/invalid legal move index')
        indices.add(move['index']);ranked.append((move_score(move,level),-move['index'],move))
    if not ranked:return None
    best=max(ranked,key=lambda x:x[:2])
    if best[0]<=0:return None
    # A ghost is immune to Normal. Keep the last Fire PP for that, and spend
    # Slash or Strength on anything those moves can still hit. Spend the
    # reserve when only it can finish the Pokemon that is out: Tackle that
    # leaves a Pidgey standing costs another poison tick.
    if best[2].get('pp',99)<=8:
        abundant=[row for row in ranked if row[0]>0 and row[2].get('pp',0)>=10 and row[2]['index']!=best[2]['index']]
        if abundant:
            alt=max(abundant,key=lambda row:row[:2])
            finishing=type(enemy_hp) is int and enemy_hp>0 and best[0]>=enemy_hp>alt[0]
            if not finishing and alt[0]*2>=best[0]:return alt[2]
    return best[2]


def learn_decision(pending,known):
    """Keep coverage: replace status first, otherwise weakest raw power×accuracy."""
    def strength(move):
        if not isinstance(move,dict)or not isinstance(move.get('key'),str):raise ProtocolError('learning move metadata required')
        if move.get('category')not in {'physical','special','status'}:raise ProtocolError('unknown learning move category')
        power=finite(move.get('power'),'learning power');accuracy=finite(move.get('accuracy'),'learning accuracy')
        if move.get('category')=='status':return 0
        return FIXED_DAMAGE.get(move['key'],power)*(1 if accuracy==0 else min(100,accuracy)/100)
    incoming=strength(pending);known=sequence(known,'learning.known_moves')
    if not known or len(known)>4:raise ProtocolError('invalid current learning moves')
    eligible = [i for i, move in enumerate(known) if not move.get('protected_hm', False)]
    if not eligible:
        return None
    slot = min(eligible, key=lambda i: (strength(known[i]), i))
    return slot + 1 if incoming > strength(known[slot]) else None


class SourceGeometry(Geometry):
    @classmethod
    def imported(cls,data,compact):
        if data.get('source_revision')!=REVISION or data.get('id')not in MAPS.values():raise ProtocolError('not pinned Pewter source geometry')
        width,height=data['dimensions']['cells'];runtime_width=max(13,width);pad=(runtime_width-width)//2
        if len(data['collision'])!=height or len(data['tile_ids'])!=height:raise ProtocolError('source dimensions mismatch')
        collision=[[1]*runtime_width for _ in range(height)];grass=[[False]*runtime_width for _ in range(height)];feet=[[None]*runtime_width for _ in range(height)]
        overlay=set();blocked=compact['blocked']
        for y in range(height):
            if len(data['collision'][y])!=width or len(data['tile_ids'][y])!=width:raise ProtocolError('source row mismatch')
            for x,identity in enumerate(data['tile_ids'][y]):
                if type(identity)is not int or not 1<=identity<=len(data['grids']):raise ProtocolError('invalid source tile reference')
                terrain=data['grids'][identity-1]['terrain'];value=data['collision'][y][x]
                if type(value)is not int or value!=int(not terrain['land_passable']):raise ProtocolError('source collision disagreement')
                cell=str(y*runtime_width+x+pad+1)
                if cell in blocked:
                    collision[y][x+pad]=1;overlay.add((x+pad,y))
                else:collision[y][x+pad]=value
                grass[y][x+pad],feet[y][x+pad]=terrain['grass'],terrain['foot_tile']
        events={kind:[dict(e,x=e['x']+pad)for e in entries]for kind,entries in data['events'].items()}
        model=cls(data['id'],collision,grass,feet,data['directional_rules']['ledges'],data['directional_rules']['forbidden_tile_pairs'],events)
        model.source_data=data;model.padding=pad;model.counter_feet=tuple(data['tileset']['counter_tiles']);model.overlay_blocked=overlay
        return model

    def path(self,origin,goals,occupied=(),allow_warps=()):
        goals=set(goals);occupied=set(occupied);blocked=occupied|(self.warps-set(allow_warps))|self.signs;blocked.discard(origin)
        if not self.inside(origin)or not goals or any(not self.inside(p)for p in goals):raise ProtocolError('source path endpoint outside map')
        queue=[(0,origin)];cost={origin:0};previous={}
        while queue:
            distance,point=heapq.heappop(queue)
            if distance!=cost[point]:continue
            if point in goals:
                route=[]
                while point!=origin:point,step=previous[point];route.append(step)
                return list(reversed(route))
            for direction,(dx,dy)in DIRECTIONS.items():
                step=self.terrain_step(point,direction)
                if not step or step.destination in blocked:continue
                if step.kind=='ledge'and(point[0]+dx,point[1]+dy)in occupied:continue
                x,y=step.destination;candidate=distance+(2 if step.kind=='ledge'else 1)+8*int(self.grass[y][x])
                if candidate<cost.get(step.destination,float('inf')):
                    cost[step.destination]=candidate;previous[step.destination]=(point,step);heapq.heappush(queue,(candidate,step.destination))
        raise ProtocolError(f'no source-valid Brock path in {self.name}: {origin}->{sorted(goals)}')


_FACING_DELTA = {'UP': (0, -1), 'DOWN': (0, 1), 'LEFT': (-1, 0), 'RIGHT': (1, 0)}


def project_warp_arrival(models, zone_id, event, doors):
    """Where this source warp lands. The target map has to be loaded."""
    destination = event['destination']
    constant = destination.get('map')
    if destination['kind'] == 'last_outdoor_map':
        gates = {MAPS['ViridianForestSouthGate'], MAPS['ViridianForestNorthGate']}
        constant = 'ROUTE_2' if zone_id in gates else 'PEWTER_CITY' if str(zone_id).startswith('pokered:PEWTER_') else 'VIRIDIAN_CITY'
    target = next((model for model in models.values() if getattr(model, 'source_data', {}).get('source_map_constant') == constant), None)
    if target is None:
        raise ProtocolError('unsupported source warp: ' + str(constant))
    try:
        arrival = target.events['warps'][destination['warp_index'] - 1]
    except (IndexError, KeyError, TypeError) as error:
        raise ProtocolError('source warp arrival missing') from error
    x, y = arrival['x'], arrival['y']
    tileset = target.source_data['tileset']['constant']
    if target.feet[y][x] in (doors or {}).get(tileset, []):
        y += 1
    if not target.inside((x, y)) or target.collision[y][x]:
        raise ProtocolError('source warp arrival blocked')
    return target.name, (x, y)


def project_slice_edge(models, zone_id, point, direction, model=None):
    """Source connection arrival, or None when this edge has no slice header.

    Horizontal connections stay unimplemented. A missing target map is an
    error so a live cross does not fall through to a different seam.
    The lab publishes pokered:OAKS_LAB while its grid is stored as oaks_lab,
    so a live cross passes the model it already resolved.
    """
    if model is None:
        model = models[zone_id]
    cardinal = {'up': 'north', 'down': 'south', 'left': 'west', 'right': 'east'}[direction]
    header = next((row for row in getattr(model, 'source_data', {}).get('connections', []) if row['direction'] == cardinal), None)
    if not header or header['target_header'] not in ALL_NAMES:
        return None
    target_id = ALL_NAMES[header['target_header']]
    if target_id not in models:
        raise ProtocolError('source connection target is not loaded')
    target = models[target_id]
    if direction not in {'up', 'down'}:
        raise ProtocolError('bounded slice has no implemented horizontal connection')
    if point[1] != (0 if direction == 'up' else model.height - 1):
        raise ProtocolError('connection requires real edge cell')
    arrival = (point[0] + header['entry_lateral_adjustment_cells'], target.height - 1 if direction == 'up' else 0)
    if not target.inside(arrival) or target.collision[arrival[1]][arrival[0]]:
        raise ProtocolError('source connection target blocked')
    return target_id, arrival


def trainer_sight_cells(model, trainer):
    """Padded cells this trainer watches, stopping at the first solid tile.

    Export coordinates are unpadded. The tile he stands on is not included.
    """
    x = trainer.get('x')
    y = trainer.get('y')
    if type(x) is not int or isinstance(x, bool) or type(y) is not int or isinstance(y, bool):
        return []
    tile = (x + getattr(model, 'padding', 0), y)
    span = trainer.get('sight_range_cells') or 0
    delta = _FACING_DELTA.get(trainer.get('facing_source'))
    if type(span) is not int or isinstance(span, bool) or span <= 0 or delta is None:
        return []
    cells = []
    for distance in range(1, span + 1):
        cell = (tile[0] + delta[0] * distance, tile[1] + delta[1] * distance)
        if not model.inside(cell) or model.collision[cell[1]][cell[0]]:
            break
        cells.append(cell)
    return cells


def route_blocks(models, trainers, defeated, gone=()):
    """Object tiles, plus sight of trainers that are still active.

    A defeated trainer keeps the tile he stands on and loses his sight line,
    so a beaten forest Bug Catcher does not start another battle. gone names
    object ids already picked up; those tiles are floor. A trainer who is
    still standing keeps his tile even when that id is also listed.
    """
    defeated = set(defeated or ())
    gone = {item for item in (gone or ()) if isinstance(item, str)}
    blocked = {}
    for zone, model in models.items():
        tiles = set()
        for event in model.events.get('objects', []):
            if event.get('id') in gone:
                continue
            tiles.add((event['x'], event['y']))
        blocked[zone] = tiles
    for trainer in trainers or ():
        model = models.get(trainer.get('map_id'))
        if model is None:
            continue
        # The starter-specific rival row names a map and has no standing tile.
        x = trainer.get('x')
        y = trainer.get('y')
        if type(x) is not int or isinstance(x, bool) or type(y) is not int or isinstance(y, bool):
            continue
        tile = (x + getattr(model, 'padding', 0), y)
        if model.inside(tile):
            blocked[model.name].add(tile)
        if trainer.get('id') in defeated or trainer.get('talk_only'):
            continue
        for cell in trainer_sight_cells(model, trainer):
            blocked[model.name].add(cell)
    return blocked


def plan_required_fights(model, origin, goals, trainers, defeated=(), gone=(), allow_warps=()):
    """Sight trainers who cover the only way from origin to goals, nearest first.

    A path that avoids every undefeated sight line is no fights. Otherwise the
    closest trainer who can be reached by opening only his own sight is next.
    A longer southern tile loses to a shorter path. Equal paths take the
    southern tile first, so Nugget Bridge is walked up from Cerulean.
    gone drops collected objects. allow_warps lets the path step onto a door.
    """
    origin = tuple(origin)
    goals = {tuple(cell) for cell in goals}
    defeated = set(defeated or ())
    allow_warps = set(allow_warps or ())
    roster = []
    for trainer in trainers or ():
        if not isinstance(trainer, dict) or not isinstance(trainer.get('id'), str):
            continue
        if trainer.get('map_id') not in (None, model.name):
            continue
        roster.append(trainer)
    fought = []
    for _ in range(len(roster) + 1):
        done = defeated | {trainer['id'] for trainer in fought}
        blocks = route_blocks({model.name: model}, roster, done, gone).get(model.name, set())
        try:
            model.path(origin, goals, blocks, allow_warps)
            return [trainer['id'] for trainer in fought]
        except ProtocolError as error:
            if not str(error).startswith('no source-valid'):
                raise
        best = None
        for trainer in roster:
            if trainer['id'] in done or trainer.get('talk_only'):
                continue
            sight = trainer_sight_cells(model, trainer)
            if not sight:
                continue
            open_blocks = route_blocks({model.name: model}, roster, done | {trainer['id']}, gone).get(model.name, set())
            try:
                route = model.path(origin, set(sight), open_blocks, allow_warps)
            except ProtocolError:
                continue
            rank = (len(route), -int(trainer.get('y') or 0), int(trainer.get('x') or 0), trainer['id'])
            if best is None or rank < best[0]:
                best = (rank, trainer)
        if best is None:
            raise ProtocolError('no trainer opens a path to the required goal')
        fought.append(best[1])
    raise ProtocolError('required-fight plan did not reach the goal')


def _portal_costs(model, origin, tiles, occupied):
    """Cost to step onto each portal. A warp tile can be entered, not crossed."""
    tiles = set(tiles)
    warp_goals = tiles & model.warps
    occupied = set(occupied)
    blocked = occupied | model.warps | model.signs
    blocked.discard(origin)
    queue, cost, found = [(0, origin)], {origin: 0}, {}
    if origin in tiles:
        found[origin] = 0
    while queue and len(found) < len(tiles):
        distance, point = heapq.heappop(queue)
        if distance != cost[point]:
            continue
        for direction, (dx, dy) in DIRECTIONS.items():
            step = model.terrain_step(point, direction)
            if step is None:
                continue
            if step.kind == 'ledge' and (point[0] + dx, point[1] + dy) in occupied:
                continue
            dest = step.destination
            entering = dest in warp_goals and dest != origin
            if dest in blocked and not entering:
                continue
            step_cost = distance + (2 if step.kind == 'ledge' else 1) + 8 * int(model.grass[dest[1]][dest[0]])
            if dest in tiles and step_cost < found.get(dest, float('inf')):
                found[dest] = step_cost
            if entering or step_cost >= cost.get(dest, float('inf')):
                continue
            cost[dest] = step_cost
            heapq.heappush(queue, (step_cost, dest))
    return found


def _map_portals(models, zone, origin, occupied, doors):
    """Warp and connection exits reachable without crossing another warp."""
    model = models[zone]
    blocks = occupied.get(zone, ())
    candidates = []
    for event in model.events.get('warps', []):
        tile = (event['x'], event['y'])
        try:
            arrival = project_warp_arrival(models, zone, event, doors)
        except ProtocolError:
            continue
        if arrival is None or arrival == (zone, origin):
            continue
        candidates.append((tile, {'kind': 'warp', 'from_zone': zone, 'tile': tile, 'event_id': event['id'], 'to_zone': arrival[0], 'arrival': arrival[1]}))
    for direction, cardinal in (('up', 'north'), ('down', 'south')):
        if not any(row.get('direction') == cardinal for row in getattr(model, 'source_data', {}).get('connections', [])):
            continue
        y = 0 if direction == 'up' else model.height - 1
        for x in range(model.width):
            if model.collision[y][x]:
                continue
            tile = (x, y)
            try:
                arrival = project_slice_edge(models, zone, tile, direction)
            except ProtocolError:
                continue
            if arrival is None or arrival == (zone, origin):
                continue
            candidates.append((tile, {'kind': 'cross', 'from_zone': zone, 'tile': tile, 'direction': direction, 'to_zone': arrival[0], 'arrival': arrival[1]}))
    if not candidates:
        return []
    costs = _portal_costs(model, origin, {tile for tile, _leg in candidates}, blocks)
    ready = []
    for tile, leg in candidates:
        if tile in costs:
            ready.append((costs[tile], leg))
    return ready


def plan_cross_map(models, start_zone, start, goal_zone, goals=None, trainers=(), defeated=(), doors=None):
    """Legs from a tile to a map. Each leg is one warp or one connection edge.

    The single-map walker still treats other warps as walls. This search only
    steps onto one warp or edge, then continues from the arrival the source
    header names.
    """
    if start_zone not in models or goal_zone not in models:
        raise ProtocolError('cross-map route map is not loaded')
    start, doors = tuple(start), doors or {}
    goal_cells = None if goals is None else {tuple(cell) for cell in goals}
    if not models[start_zone].inside(start):
        raise ProtocolError('cross-map route starts outside ' + start_zone)
    occupied = route_blocks(models, trainers, defeated)

    def inside_goal(zone, cell):
        if zone != goal_zone:
            return False
        if goal_cells is None or cell in goal_cells:
            return True
        allow = set(goal_cells) & models[zone].warps
        try:
            models[zone].path(cell, goal_cells, occupied.get(zone, ()), allow_warps=allow)
        except ProtocolError as error:
            if str(error).startswith('no source-valid '):
                return False
            raise
        return True

    if inside_goal(start_zone, start):
        return []
    queue, best, previous, depth = [(0, (start_zone, start))], {(start_zone, start): 0}, {}, {(start_zone, start): 0}
    reached = {start_zone}
    while queue:
        if len(best) > 48:
            raise ProtocolError('cross-map route expanded too many maps from ' + start_zone)
        total, key = heapq.heappop(queue)
        if total != best.get(key):
            continue
        zone, cell = key
        if inside_goal(zone, cell):
            legs = []
            while key in previous:
                key, leg = previous[key]
                legs.append(leg)
            return list(reversed(legs))
        for step_cost, leg in _map_portals(models, zone, cell, occupied, doors):
            nxt = (leg['to_zone'], leg['arrival'])
            candidate = total + step_cost + 1
            if candidate < best.get(nxt, float('inf')):
                best[nxt] = candidate
                previous[nxt] = (key, leg)
                depth[nxt] = depth[key] + 1
                reached.add(leg['to_zone'])
                heapq.heappush(queue, (candidate, nxt))
    dead = max(depth, key=depth.get)
    unresolved = {}
    for zone in reached:
        for event in models[zone].events.get('warps', []):
            try:
                project_warp_arrival(models, zone, event, doors)
            except ProtocolError as error:
                unresolved.setdefault(zone, str(error))
                break
    stuck = next((zone for zone in sorted(unresolved) if zone != start_zone), None)
    if stuck is None:
        where = f'missing leg at {dead[0]} {dead[1]}'
    else:
        where = f'missing leg at {stuck}: {unresolved[stuck]}'
    outgoing = sorted({leg['to_zone'] for _cost, leg in _map_portals(models, dead[0], dead[1], occupied, doors)})
    names = ', '.join(sorted(reached))
    exits = ', '.join(outgoing) if outgoing else 'none'
    raise ProtocolError(
        f'no cross-map route from {start_zone} {start} to {goal_zone}; '
        f'{where}; reached [{names}]; outgoing maps: {exits}')


def load_models(build, require_authored=True):
    build=Path(build);models=load_geometry(build, require_authored=require_authored);manifest=json.loads((build/'source-manifest.json').read_text())
    def read(relative):
        path=build/'Source'/relative
        if hashlib.sha256(path.read_bytes()).hexdigest()!=manifest.get(relative):raise ProtocolError('compiled source data hash mismatch: '+relative)
        return json.loads(path.read_text())
    compact=read('data/pewterSlice/compact.json');doors=read('data/pewterSlice/doors.json')
    if compact.get('source_revision')!=REVISION or doors.get('source_revision')!=REVISION:raise ProtocolError('wrong runtime source revision')
    for name,stable in MAPS.items():
        data=read('data/pewterSlice/'+name+'.json')
        if data['id']!=stable or compact['maps'][name]['source_sha256']!=hashlib.sha256((build/'Source/data/pewterSlice'/f'{name}.json').read_bytes()).hexdigest():raise ProtocolError('Pewter map identity mismatch')
        models[stable]=SourceGeometry.imported(data,compact['maps'][name])
    return models,doors['tilesets'],read('data/pewterSlice/trainers.json')['trainers']

class BrockJourney(ParcelJourney):
    def __init__(self,client,evidence,config,build_evidence=None,capture_dir=None):
        if config.get('starter','squirtle')not in FAMILIES:raise ProtocolError('Brock driver requires an original Kanto starter')
        for key,low,high in [('training_level',8,20),('max_training_battles',1,256),('max_capture_attempts',1,24),('max_blackouts',0,2)]:
            if key in config and (type(config[key])is not int or not low<=config[key]<=high):raise ProtocolError('invalid bounded Brock option: '+key)
        if config.get('evolution_policy','accept')not in {'accept','cancel'}:raise ProtocolError('invalid evolution policy')
        super().__init__(client,evidence,config)
        self.starter=config.get('starter','squirtle')
        self.build_evidence=Path(build_evidence or evidence);self.frames_dir=Path(capture_dir)if capture_dir else self.evidence/"frames";self.doors={};self.source_trainers={};self.learning_slot=None;self.allow_blackout=False;self.observed_moves={}
        self.training_mode=None;self.capture_pending=False;self.switch_back=False;self.switch_reset_attempts=set();self.blackouts=0;self.training_target=None
        self.summary.update(acceptance='pending',battles=[],learning=[],recoveries=[],natural=True,captures=[],party_changes=[],evolutions=[],training=[],blackouts=[])
        self.summary['process_limit']=MAX_PROCESS_GROUPS
        self.summary['preparation_policy']={
            'training_level':config.get('training_level',TRAINING_LEVEL),
            'purpose':'deliberately trained evolution witness' if config.get('training_level',TRAINING_LEVEL)>=16 else 'bounded campaign-path preparation',
            'normal_pacing_or_balance_certified':False,
        }

    def dependencies(self):
        # Artifact output and immutable compiled Source may be in different
        # process directories. Never read gameplay state from the save files.
        self.models,self.doors,trainers=load_models(self.build_evidence)
        self.source_trainers={d['id']:d for d in trainers}
        self.send('snapshot')
        for path in ['session.flags.quest','session.flags.trainers','session.inventory','session.party','session.checkpoint']:
            if lookup(self.state,path)is None:raise ProtocolError('Brock runtime dependency missing: '+path)
        self.summary['build_evidence']=str(self.build_evidence)
        dependency={'source_revision':REVISION,'status':'native journey acceptance pending','build_id':self.client.identity['build_id'],
                    'map_dimensions':{key:[model.width,model.height]for key,model in self.models.items()},
                    'required':['battle.legal_moves[*].effective_accuracy','battle.player.stat_stages.acc','battle.legal_moves','learning.move_info','learning.known_moves','last_battle_outcome.payout','last_battle_outcome.money_delta','event.trainer']}
        atomic_json(self.evidence/'brock-dependencies.json',dependency);self.summary['brock_dependencies']=dependency

    def defeated(self,id):return boolean_map(lookup(self.state,'session.flags.trainers'),'trainers').get(id,False)

    def learning(self):
        def capture():
            entries=self.summary.setdefault('learning_captures',[])
            phase=lookup(self.state,'learning.phase')
            label='brock-learning-'+str(len(entries)+1).zfill(3)+'-'+phase
            self.checkpoint(label)
            entries.append({'name':label,'learning':copy.deepcopy(self.state['learning'])})
        for _ in range(160):
            if self.state.get('root')!='learning':return
            if lookup(self.state,'learning.input_blocked'):
                self.send('wait 2')
                continue
            phase=lookup(self.state,'learning.phase')
            for info in sequence(lookup(self.state,'learning.known_moves')or [],'learning.known_moves'):self.observed_moves[info['key']]=info
            if phase=='message':
                if lookup(self.state,'learning.dialog_ready'):
                    capture();self.send('press a')
                else:self.send('wait 3')
            elif phase=='ask':
                pending=lookup(self.state,'learning.move_info');known=lookup(self.state,'learning.known_moves')
                slot=learn_decision(pending,known)
                target=1 if slot else 2
                try:
                    self.select('learning.selected',target)
                except ProtocolError:
                    # TryingToLearn keeps YES/NO inactive until the last page.
                    self.send('wait 12','press a')
                    continue
                self.learning_slot=slot
                self.summary['learning'].append({'move':pending,'replace_slot':slot,'battle_enemy':lookup(self.state,'battle.enemy.species')})
                capture();self.send('press a')
            elif phase=='replace':
                if self.learning_slot is None:raise ProtocolError('replacement appeared without explicit learning decision')
                self.select('learning.selected',self.learning_slot);capture();self.send('press a')
            elif phase in {'confirm','stop'}:
                self.select('learning.selected',1);capture();self.send('press a')
            elif phase=='idle':self.send('wait 2')
            else:raise ProtocolError('unknown explicit learning phase: '+str(phase))
        raise ProtocolError('learning exceeded bounded semantic inputs')

    def evolution(self):
        # Each actual overlay visit owns evidence and its terminal result.
        # Announce/result wait for native dialogue readiness; no fake outcome.
        info=self.state.get('evolution')
        if not isinstance(info,dict)or not isinstance(info.get('from'),str)or not isinstance(info.get('species'),str)or not info['from']or not info['species']or info['from']==info['species']:
            raise ProtocolError('actual evolution source/target metadata required')
        info=dict(info);policy=self.config.get('evolution_policy','accept')
        entry={'policy':policy,'before':copy.deepcopy(self.party()),'initial':dict(info),'result':None,'animation':None}
        self.summary['evolutions'].append(entry);prefix='brock-evolution-'+str(len(self.summary['evolutions'])).zfill(3)
        def finish():
            after=copy.deepcopy(self.party());entry['after']=after
            expected='cancelled'if policy=='cancel'else'complete'
            if entry['result']!=expected or not entry.get('result_capture'):
                raise ProtocolError('evolution exited without captured actual '+expected+' result')
            if not entry.get('announce_capture'):raise ProtocolError('native evolution announce evidence missing')
            if policy=='accept'and(not entry['animation']or not entry['animation']['complete']):raise ProtocolError('native96-frame evolution recording missing')
            if policy=='cancel'and not entry.get('cancel_sent'):raise ProtocolError('actual evolution cancel input missing')
            before_species=[mon['species']for mon in entry['before']];after_species=[mon['species']for mon in after]
            if len(before_species)!=len(after_species):raise ProtocolError('evolution changed party size')
            changed=[i for i,(a,b)in enumerate(zip(before_species,after_species))if a!=b]
            if expected=='cancelled':
                if changed:raise ProtocolError('cancelled evolution changed actual species')
            elif len(changed)!=1 or before_species[changed[0]]!=info['from']or after_species[changed[0]]!=info['species']:
                raise ProtocolError('completed evolution differs from actual source/target species')
        for _ in range(180):
            if self.state.get('root')!='evolution':finish();return
            native=self.state['evolution'];phase=native.get('phase');result=native.get('result')
            # Party progression can immediately enter the next member's overlay
            # without changing the root name. Its announce is a new visit.
            if phase=='announce'and entry['result']is not None:finish();return
            if result in {'complete','cancelled','failed'}:
                if entry['result']not in (None,result):raise ProtocolError('native evolution terminal result changed')
                entry['result']=result;entry['observed_result_snapshot']=dict(native)
            elif result!='none':raise ProtocolError('unknown native evolution result: '+str(result))
            if phase=='announce':
                if native.get('dialog_ready'):
                    if not entry.get('announce_capture'):
                        entry['announce_capture']=prefix+'-announce';self.checkpoint(entry['announce_capture'])
                    self.send('press a')
                else:self.send('wait 3')
            elif phase=='animate':
                if policy=='cancel':
                    if not native.get('can_cancel'):raise ProtocolError('requested native evolution is not cancellable')
                    if entry.get('cancel_sent'):raise ProtocolError('actual B input did not cancel evolution')
                    entry['cancel_capture']=prefix+'-cancel-before';self.checkpoint(entry['cancel_capture'])
                    if self.state.get('root')!='evolution'or lookup(self.state,'evolution.phase')!='animate'or not lookup(self.state,'evolution.can_cancel'):
                        raise ProtocolError('native cancel window ended before B input')
                    entry['cancel_sent']=True;self.send('press b')
                elif entry['animation']is None:
                    frame=native.get('frame')
                    if type(frame)is not int or not 0<=frame<=23:raise ProtocolError('evolution entered too late for96 actual animation frames')
                    label=prefix+'-animate';entry['animation']={'name':label,'frames':96,'started':dict(native),'complete':False}
                    self.send('record '+label+' 96');entry['animation']['complete']=True
                else:self.send('wait 6')
            elif phase=='result':
                if entry['result']is None:raise ProtocolError('native result phase lacks terminal result')
                if native.get('dialog_ready'):
                    if not entry.get('result_capture'):
                        entry['result_capture']=prefix+'-'+entry['result'];self.checkpoint(entry['result_capture'])
                    if entry['result']=='failed':raise ProtocolError('actual evolution failed: '+str(native.get('failure')))
                    self.send('press a')
                else:self.send('wait 3')
            elif phase=='closed':finish();return
            else:raise ProtocolError('unknown native evolution phase: '+str(phase))
        raise ProtocolError('evolution UI exceeded bounded inputs')

    def finish_catch_pages(self):
        # BattleState opens these over a catch whose phase is already ended.
        # last_battle_outcome stays the previous fight until the ended phase
        # is the input target again and A emits battleEnd.
        battle=self.state.get('battle') or {}
        if not (battle.get('phase')=='ended' and battle.get('outcome')=='caught'
                and lookup(self.state,'last_battle_outcome.kind')!='caught'):
            return False
        root=self.state.get('root')
        if root=='dialog':
            self.dialog()
        elif root=='naming':
            # A catch decline pops back onto the ended battle. The gift helper
            # waits for a received dialog, which this path does not open.
            self.send('press b')
            if self.state.get('root')=='dialog':
                self.dialog()
            elif self.state.get('root') not in ('battle','overworld'):
                self.dismiss_nickname()
        elif root=='pokedex':
            self.send('press a')
        else:
            return False
        return True

    def battle(self,name,strategy='attack',expected=None):
        self._coverage_tries=0
        self._coverage_switch=False
        self.require(root='battle');self.await_value('battle.introPhase','ready')
        self.capture_escape=False
        before_money=self.inventory()['money'];trainer=lookup(self.state,'battle.trainerName');terminal=None;choices=[]
        trainer_id=lookup(self.state,'event.id');source=self.source_trainers.get(trainer_id)
        lab=trainer=='BLUE' and lookup(self.state,'story.stage')=='rival_fight'
        expected_payout=source['payout'] if source else LAB_RIVAL_PAYOUT if lab else None
        if lab:
            self._lab_before_money=before_money
            self._lab_messages=[]
        self.checkpoint(name+'-intro')
        for _ in range(1200):
            root=self.state.get('root')
            if root=='learning':self.learning();continue
            if root=='evolution':self.evolution();continue
            if root=='party':
                members=self.party();active=lookup(self.state,'session.party.active')
                chooser=getattr(self,'choose_forced_switch',None)
                index=chooser() if chooser else next((i for i,m in enumerate(members,1)if i!=active and m['hp']>0),None)
                if index is None:raise ProtocolError('forced switch has no conscious reserve')
                self.select('party_ui.selected',index);self.send('press a');continue
            # Dex, source entry, and nickname cover the ended catch before
            # emitEnd writes last_battle_outcome. Stay in this loop until that
            # write; a later root is a real exit.
            if self.finish_catch_pages():continue
            if root!='battle':break
            battle=self.state['battle'];phase=battle['phase']
            if lab:
                message=battle.get('message')
                if isinstance(message,str) and message and message not in self._lab_messages:
                    self._lab_messages.append(message)
            for info in sequence(battle.get('legal_moves',[]),'battle.legal_moves'):self.observed_moves[info['key']]=info
            if phase=='ended':
                terminal={'kind':battle['outcome'],'player':battle['player'],'enemy':battle['enemy']};self.checkpoint(name+'-terminal');self.send('press a')
            elif phase == 'script':
                if battle.get('shift_choice'):
                    self.send('press b')
                elif battle.get('waiting'):
                    self.send('wait 12', 'press a')
                else:
                    # Animation between text boxes. A two-frame poll spends the
                    # 1200-input cap on frames that are not decisions.
                    self.send('wait 12')
            elif phase=='forcedSwitch':
                # The rules enter this phase before the controller opens Party
                # on its next update. Wait for that owner; never pick an outcome.
                self.send('wait 2')
            elif phase=='command':
                if not battle.get('inMoveSelect'):
                    if not lookup(self.state,'battle.menu.active'):
                        # A between-turn line, such as binding damage, closes
                        # the menu. A party screen still owns those buttons.
                        if self.state.get('root')=='battle' and battle.get('message'):
                            self.send('press a','wait 6')
                        else:
                            self.send('wait 2')
                        continue
                    options=sequence(lookup(self.state,'battle.menu.options'),'battle.menu.options')
                    if getattr(self,'_force_struggle',False):
                        self._force_struggle=False
                        fight=[i for i,v in enumerate(options,1)if v=='FIGHT'or isinstance(v,dict)and v.get('action')=='fight']
                        if len(fight)!=1:raise ProtocolError('battle requires exactly one real FIGHT action')
                        self.select('battle.menu.selected',fight[0]);self.send('press a');continue
                    if getattr(self,'_coverage_switch',False):
                        self._coverage_switch=False
                        active=lookup(self.state,'session.party.active')
                        reserve=next((i for i,mon in enumerate(self.party(),1)if i!=active and mon['hp']>0),None)
                        if reserve and self.battle_switch(reserve,options,'coverage'):continue
                    if self.battle_preparation_action(battle,options):continue
                    # Misty is a damage race. A potion here would be the stall
                    # the plan does not use. Other fights ask the journey policy.
                    medicine=battle_medicine_choice(self, battle['player'], self.inventory(), battle)
                    if medicine:
                        self.battle_medicine(medicine,options)
                        continue
                    fight=[i for i,v in enumerate(options,1)if v=='FIGHT'or isinstance(v,dict)and v.get('action')=='fight']
                    if len(fight)!=1:raise ProtocolError('battle requires exactly one real FIGHT action')
                    # A switch attempt can leave the party screen up. The next
                    # loop owns that screen; this select would wait on a menu
                    # that is not open.
                    if self.state.get('root')!='battle' or not lookup(self.state,'battle.menu.active'):
                        continue
                    self.select('battle.menu.selected',fight[0]);self.send('press a')
                else:
                    # Text-dismiss confirmed FIGHT. Cancel back to BAG or RUN.
                    if self._capture_back_to_menu(battle):
                        self.send('press b')
                        continue
                    legal=sequence(lookup(self.state,'battle.legal_moves'),'battle.legal_moves')
                    if any('effective_accuracy'not in move and not move.get('ohko')for move in legal):raise ProtocolError('actual effective_accuracy diagnostic required')
                    if self.training_mode=='capture'and self.capture_pending:
                        damaging=[move for move in legal if move_score(move,battle['player']['level'])>0]
                        selected=min(damaging,key=lambda move:(move_score(move,battle['player']['level']),move['index']))if damaging else None
                    else:selected=choose_move(legal,battle['player']['level'],(battle.get('enemy') or {}).get('hp'))
                    if selected is None and not legal:
                        # No PP left. Cancel the move list; FIGHT uses Struggle.
                        self._force_struggle=True
                        self.send('press b')
                        continue
                    if selected is None:
                        # Immune or status only. Send in a reserve, then take
                        # the listed move so the turn still resolves.
                        if getattr(self,'_coverage_tries',0)>=4:
                            selected=legal[0]
                        else:
                            self._coverage_tries=getattr(self,'_coverage_tries',0)+1
                            self._coverage_switch=True
                            self.send('press b')
                            continue
                    self.select_grid('battle.moveMenu.selected',selected['index'],lookup(self.state,'battle.moveMenu.columns'))
                    choices.append({'enemy':battle['enemy']['species'],'move':selected,'heuristic':move_score(selected,battle['player']['level'])})
                    self.send('press a')
            else:raise ProtocolError('unknown battle phase: '+str(phase))
        else:raise ProtocolError('battle exceeded1200 observed semantic inputs')
        if terminal is None:
            accepted=self._accept_battle_run(name, trainer, trainer_id, before_money, choices)
            if accepted is None:
                raise ProtocolError('battle exited without observed terminal phase')
            return accepted
        outcome=lookup(self.state,'last_battle_outcome')
        if not isinstance(outcome,dict)or outcome.get('kind')!=terminal['kind']:raise ProtocolError('missing matching terminal outcome diagnostic')
        self.summary['battles'].append({'name':name,'trainer':trainer,'trainer_id':trainer_id,'money_before':before_money,'terminal':terminal,'outcome':outcome,'choices':choices})
        self._note_segment_fight(outcome, trainer)
        if trainer and outcome.get('won'):
            if type(outcome.get('payout'))is not int or expected_payout is None or outcome['payout']!=expected_payout:raise ProtocolError('trainer payout differs from actual pinned source trainer')
            if self.inventory()['money']-before_money!=outcome.get('money_delta'):raise ProtocolError('trainer money delta diagnostic mismatch')
        if outcome.get('blackout')and name!='rival':
            if not(self.allow_blackout and expected=='loss'):raise NaturalBlackout('genuine blackout; explicit recovery required')
        if expected=='win'and not outcome.get('won')or expected=='loss'and outcome.get('won'):raise ProtocolError('unexpected actual battle result')
        if lab:
            self._lab_after_battle=True
            self.summary['lab_messages']=list(self._lab_messages)
        if name=='rival'and self.state.get('root')=='dialog':self.dialog()
        return bool(outcome.get('won')),terminal['player']['hp']<=0

    def dialog(self):
        # The yen prize and Blue's goodbye are pages, not snapshot fields.
        if getattr(self,'_witness_lab',False) and getattr(self,'_lab_after_battle',False) and self.state.get('root')=='dialog':
            if not getattr(self,'_shot_prize',False):
                self._shot_prize=True
                self.checkpoint('lab-prize-dialog')
            elif not getattr(self,'_shot_goodbye',False):
                self._shot_goodbye=True
                self.checkpoint('lab-goodbye-dialog')
        return super().dialog()

    def battle_medicine(self,item,options,target=None):
        before=self.quantity(item)
        target=lookup(self.state,'session.party.active') if target is None else target
        members=self.party()
        if type(target)is not int or not 1<=target<=len(members):raise ProtocolError('invalid actual battle medicine target')
        mon=members[target-1]
        hp,maximum=mon['hp'],mon['maxHP']
        amounts={'potion':20,'superPotion':50,'hyperPotion':200,'maxPotion':maximum,'fullRestore':maximum}
        expected_hp=None
        if item in {'revive','maxRevive'}:
            if hp!=0:raise ProtocolError('battle revive requires a fainted actual target')
            expected_hp=max(1,maximum//2) if item=='revive' else maximum
        elif item in amounts:
            if hp<=0:raise ProtocolError('battle healing cannot revive a fainted target')
            expected_hp=min(maximum,hp+amounts[item])
        if before<1:raise ProtocolError('observed battle medicine no longer in actual bag')
        bag=[i for i,value in enumerate(options,1)if value=='BAG'or isinstance(value,dict)and value.get('action')=='bag']
        if len(bag)!=1:raise ProtocolError('battle requires exactly one real BAG action')
        self.select('battle.menu.selected',bag[0]);self.send('press a');self.require(root='bag')
        slots=sequence(self.inventory()['slots'],'inventory.slots')
        index=next((i for i,row in enumerate(slots,1)if row['id']==item),None)
        if index is None:raise ProtocolError('observed battle medicine no longer in actual bag')
        self.select('bag.selected',index);self.send('press a');self.require(root='party')
        self.select('party_ui.selected',target);self.send('press a')
        self.require(root='battle',**{'inventory.quantities.'+item:before-1})
        if expected_hp is not None and self.party()[target-1]['hp']!=expected_hp:raise ProtocolError('battle medicine HP differs from exact item effect')
        self.summary['recoveries'].append({'kind':'battle-medicine','item':item,'target':target,'party':self.party()})
        self.checkpoint('brock-battle-medicine-'+str(len(self.summary['recoveries'])))

    def select_grid(self,path,index,columns):
        if type(columns)is not int or not 1<=columns<=4:raise ProtocolError('move menu requires real column count')
        visited=set()
        for _ in range(12):
            current=lookup(self.state,path)
            if current==index:return
            if type(current)is not int or current in visited:raise ProtocolError('move menu navigation cycled')
            visited.add(current);self.send('press '+('right'if(current-1)%columns!=(index-1)%columns else 'down'))
        raise ProtocolError('move menu bound exceeded')

    def advance_event(self,stop_phase=None):
        return False

    def drain(self,stop_phase=None):
        for _ in range(1200):
            # A later walk can take the ceremony back. One check per step
            # keeps the Hall script out of this bound.
            release=getattr(self,'_release_drain',None)
            if release is not None and release():return
            if self.advance_event(stop_phase):continue
            root=self.state.get('root')
            if root=='party' and not self.training_mode:
                members=self.party();active=lookup(self.state,'session.party.active')
                index=next((i for i,m in enumerate(members,1)if i!=active and m['hp']>0),None)
                if index is None:raise ProtocolError('forced switch has no conscious reserve')
                self.select('party_ui.selected',index);self.send('press a');continue
            if root=='battle':
                if lookup(self.state,'battle.trainerName'):self.battle('source-trainer-'+str(len(self.summary['battles'])),expected='win')
                elif self.training_mode:
                    self.training_battle()
                else:self.flee()
            elif root=='learning':self.learning()
            elif root=='evolution':self.evolution()
            elif root=='event'and lookup(self.state,'event.phase')in {'trainer-notice','trainer-approach'}:
                phase=lookup(self.state,'event.phase');key=(lookup(self.state,'event.id'),phase)
                if key not in self.event_recordings:
                    self.event_recordings.add(key);self.summary.setdefault('trainer_motion',[]).append(self.state['event'])
                    self.send('record brock-trainer-motion-'+str(len(self.event_recordings))+' 70');continue
                self.send('wait 1')
            else:
                # Base drain handles actual parcel/healing/dialog/menu semantics;
                # intercept root battle/learning by taking one bounded UI step.
                if root=='dialog':self.dialog()
                elif root=='overworld':
                    if self.state.get('overworld')=='explore'and lookup(self.state,'player.settled'):return
                    self.send('wait 3')
                elif root=='event':
                    phase=lookup(self.state,'event.phase')
                    if phase=='failed':raise ProtocolError('source event failed: '+str(lookup(self.state,'event.waiting')))
                    if phase==stop_phase:return
                    if phase=='heal-confirm':raise ProtocolError('healing requires explicit decision')
                    key=(lookup(self.state,'event.id'),phase)
                    if phase in {'move','oak-arrival','oak-departure','heal-animation'}and key not in self.event_recordings:
                        self.event_recordings.add(key);frames=40 if phase.startswith('oak-')else 24 if phase=='move'else 15*len(self.party())+56
                        self.send('record brock-event-'+str(len(self.event_recordings))+' '+str(frames));continue
                    self.send('wait 3')
                elif root in {'shop','pause','bag'}:return
                else:raise ProtocolError('unexpected Brock journey root: '+str(root))
        raise ProtocolError('event drain bound exceeded')

    def project(self,direction):
        # Story Pallet (9, 0) and (10, 0) step onto Route 1 one cell east.
        # The raw header lands on a blocked cell.
        zone=self.state['zone_id'];point=self.position()
        if zone=='pallet_town' and direction=='up' and point[1]==0 and point[0] in (9,10):
            return project_connection(self.models,zone,point,direction)
        projected=project_slice_edge(self.models,zone,point,direction,model=self.model())
        if projected is not None:
            return projected
        return project_connection(self.models,zone,point,direction)

    def cross(self,direction,zone,destination):
        # The door label stays pallet_town. Story doors publish that id.
        # The imported lab door publishes pokered:PALLET_TOWN.
        if self.project(direction)!=(zone,destination):raise ProtocolError('requested crossing differs from source header')
        before=self.state['zone_id']
        self.send('press '+direction,'wait 12');self.drain()
        self.require(zone_id=arrival_zone_id(zone,destination,origin=before),**{'player.x':destination[0],'player.y':destination[1]})

    def warp_projection(self,event):
        return project_warp_arrival(self.models,self.state['zone_id'],event,self.doors)

    def warp(self,target_id,event_id=None):
        candidates=[]
        model=self.model()
        for event in model.events['warps']:
            if event_id is not None and event['id']!=event_id:continue
            try:projection=self.warp_projection(event)
            except ProtocolError:continue
            x,y=event['x'],event['y']
            if projection[0]!=target_id:continue
            if model.collision[y][x]:
                # The slice overlay shuts a door whose map was not loaded.
                # A projected destination is the source door, which is passable.
                if (x,y) not in getattr(model,'overlay_blocked',()):continue
                model.collision[y][x]=0
            candidates.append((event,projection))
        if not candidates:raise ProtocolError('no supported source warp to '+target_id)
        # Adjacent warp cells can have different reachable approaches. A sign
        # below one Forest exit makes its Manhattan-nearest cell reachable only
        # through the other warp, which would already change maps. Choose an
        # actual source-valid route with all other warp cells still blocked.
        reachable=[]
        model=self.model()
        interior=self.state['zone_id']not in {PARCEL_NAMES['Route1'],PARCEL_NAMES['ViridianCity'],MAPS['Route2'],MAPS['ViridianForest'],MAPS['PewterCity']}
        for event,projection in candidates:
            point=(event['x'],event['y'])
            try:route=model.path(self.position(),{point},self.occupied(),allow_warps={point})
            except ProtocolError as error:
                if str(error).startswith('no source-valid '):continue
                raise
            reentry=None
            if not route and not (interior and event['y']==model.height-1):
                # Arrival suppression intentionally requires a new real step.
                # Plan a reversible, ordinary step off this exact warp; another
                # reachable warp may still be cheaper and is considered below.
                exits=[]
                for direction,(dx,dy) in DIRECTIONS.items():
                    step=model.terrain_step(point,direction)
                    if step is None or step.kind!='walk' or step.destination in (model.warps|model.signs|self.occupied()):continue
                    back=next((model.terrain_step(step.destination,d)for d,(bx,by)in DIRECTIONS.items()if (bx,by)==(-dx,-dy)),None)
                    if back is not None and back.kind=='walk' and back.destination==point:exits.append((step,back))
                if not exits:continue
                first,back=min(exits,key=lambda pair:int(model.grass[pair[0].destination[1]][pair[0].destination[0]]))
                reentry=first.destination;route=[first,back] # Cost includes both real steps.
            cost=sum((2 if step.kind=='ledge'else 1)+8*int(model.grass[step.destination[1]][step.destination[0]])for step in route)
            reachable.append((cost,event,projection,reentry))
        if not reachable:raise ProtocolError('no reachable source warp to '+target_id)
        _,event,projection,reentry=min(reachable,key=lambda entry:entry[0])
        if reentry is not None:self.navigate(reentry)
        self.navigate((event['x'],event['y']),transition=target_id)
        if self.state['zone_id']!=target_id:
            if not interior or event['y']!=self.model().height-1:raise ProtocolError('step warp failed to activate')
            self.send('press down','wait 15');self.drain()
        self.require(zone_id=target_id,**{'player.x':projection[1][0],'player.y':projection[1][1]})

    def center(self,city):
        self._heal_at(city,leave=True)

    def _heal_at(self,city,leave):
        center=MAPS['PewterPokecenter']if city==MAPS['PewterCity']else PARCEL_NAMES['ViridianPokecenter']
        if self.state['zone_id']==city:self.warp(center)
        self.interact(source_id=center+':objects:1',stop_phase='heal-confirm')
        self.select('event.menu.selected',1);self.send('press a');self.drain()
        for member in self.party():
            if member['hp']!=member['maxHP']or member['status']not in {'none',None}or member['pp']!=member['maxPP']:raise ProtocolError('real Center healing failed')
        self.summary['recoveries'].append({'kind':'Center','zone':center,'checkpoint':lookup(self.state,'session.checkpoint')})
        if leave:self.warp(city)

    def require_shop_stock(self,clerk,item):
        require_shop_stock(clerk,item)

    def buy_item(self,clerk,item,count,unit_price):
        self.require_shop_stock(clerk,item)
        before=self.inventory()['money'];quantity=self.quantity(item)
        if before<unit_price*count:raise ProtocolError('observed money cannot fund requested source shop recovery')
        self.interact(source_id=clerk);self.require(root='shop',**{'shop.phase':'mode'})
        self.select('shop.menu.selected',1);self.send('press a');visited=set()
        for _ in range(20):
            current=lookup(self.state,'shop.item')
            if current==item:break
            if current in visited:raise ProtocolError('required item absent from actual source stock')
            visited.add(current);self.send('press down')
        else:raise ProtocolError('shop browse bound exceeded')
        self.send('press a');self.require(**{'shop.phase':'quantity'})
        for _ in range(count-1):self.send('press up')
        self.require(**{'shop.quantity':count});self.send('press a');self.require(**{'shop.phase':'confirm'})
        self.select('shop.menu.selected',1);self.send('press a');self.require(**{'shop.phase':'result'})
        if self.quantity(item)!=quantity+count or self.inventory()['money']!=before-unit_price*count:raise ProtocolError('shop purchase not reflected atomically')
        self.send('press a','press b','press b');self.drain()

    def medicine(self,item):
        quantity=self.quantity(item)
        if quantity<=0:raise ProtocolError('required field medicine absent')
        # Closing the bag consumes B until both buttons are up. Another press
        # in that window never opens the pause menu, so the next item waits.
        self.send('wait 8','press b');self.pause_option('ITEM');self.send('press a')
        index=next(i for i,s in enumerate(sequence(self.inventory()['slots'],'inventory.slots'),1)if s['id']==item)
        self.select('bag.selected',index);self.send('press a');self.require(**{'bag.phase':'actions'})
        self.select('bag.menu.selected',1);self.send('press a');self.require(root='party')
        self.select('party_ui.selected',lookup(self.state,'session.party.active'));self.send('press a');self.require(root='bag',**{'bag.phase':'message'})
        if self.quantity(item)!=quantity-1:raise ProtocolError('field medicine did not consume exactly one real item')
        self.send('press a','press b');self.drain();self.require(root='overworld')
        self.summary['recoveries'].append({'kind':'field-medicine','item':item,'party':self.party()})

    def field_recover(self):
        mon=lookup(self.state,'pokemon')
        if mon['status']in {'poison','badPoison'}and self.quantity('antidote'):self.medicine('antidote');mon=lookup(self.state,'pokemon')
        if mon['hp']*3<mon['maxHP']*2 and self.quantity('potion'):self.medicine('potion');mon=lookup(self.state,'pokemon')
        damage_pp=sum(mon['pp'].get(key,0)for key,info in self.observed_moves.items()if info.get('category')in {'physical','special'}and info.get('power',0)>0)
        if mon['hp']*3<mon['maxHP']*2 or mon['status']not in {'none',None}or damage_pp<8:
            original=self.state['zone_id'];point=self.position()
            if original==MAPS['ViridianForest']:
                self.follow_route(PARCEL_NAMES['ViridianCity'])
                self.center(PARCEL_NAMES['ViridianCity'])
                self.follow_route(original,{point})
            elif original==MAPS['PewterGym']:
                self.warp(MAPS['PewterCity']);self.center(MAPS['PewterCity']);self.warp(original)
            else:raise ProtocolError('no reviewed real-input Center recovery from current map')
            self.navigate(point)

    def interaction_target(self,name=None,source_id=None):
        if source_id:
            source=next((e for e in self.model().events['objects']if e['id']==source_id),None)
            if source is None:raise ProtocolError('unknown pinned interaction ID: '+source_id)
            npc=next((n for n in sequence(self.state.get('npcs',[]),'npcs')if n.get('source_event_id')==source_id),None)
        else:
            npc=next((n for n in sequence(self.state.get('npcs',[]),'npcs')if n.get('name')==name),None)
        if npc is None:raise ProtocolError('current interaction actor missing: '+str(source_id or name))
        return npc['x'],npc['y']

    def interact(self,name=None,source_id=None,stop_phase=None):
        # A sight approach, battle return or wandering step can relocate the
        # actor while we navigate. Every real step replans the target as well
        # as the path; never face an obsolete empty cell.
        trainer=source_id in self.source_trainers
        previously_defeated=trainer and self.defeated(source_id)
        zone=self.state['zone_id']
        for _ in range(self.config.get('max_steps',5000)):
            self.require(root='overworld',overworld='explore',**{'player.settled':True})
            if self.state['zone_id']!=zone:raise ProtocolError('interaction left its source map')
            if trainer and not previously_defeated and self.defeated(source_id):return
            target=self.interaction_target(name,source_id);approaches=self.model().approaches(target)
            point=self.position()
            if point not in approaches:
                route=self.model().path(point,set(approaches),self.occupied())
                self.step(route[0]);continue
            direction=approaches[point]
            if lookup(self.state,'player.facing')!=direction:
                terrain=self.model().terrain_step(point,direction)
                self.send('press '+direction,'wait 9');self.drain()
                if self.state['zone_id']!=zone:raise ProtocolError('interaction facing crossed an unexpected map boundary')
                actual=self.position()
                if actual!=point and (terrain is None or actual!=terrain.destination):
                    raise ProtocolError('interaction follow step differs from source terrain')
                continue
            self.send('press a')
            # The field A/B gesture and moving actors can defer dispatch.
            # Leave neutral frames before retrying A, so a queued interaction
            # cannot also select the first option in the newly opened menu.
            if self.state.get('root') == 'overworld':
                self.send('wait 12')
            dispatched=self.state.get('root')!='overworld'
            self.drain(stop_phase=stop_phase)
            if dispatched:return
        raise ProtocolError('moving interaction target exceeded source navigation bound')

    def repeat_trainer(self,id):
        before=self.inventory()['money'];battles=len(self.summary['battles']);self.interact(source_id=id)
        if len(self.summary['battles'])!=battles or self.inventory()['money']!=before or not self.defeated(id):raise ProtocolError('defeated trainer repeated battle/payout or lost flag')

    def occupied(self):
        cells=super().occupied()
        for npc in sequence(self.state.get('npcs',[]),'npcs'):
            motion=npc.get('motion')
            if isinstance(motion,dict)and motion.get('phase')=='moving':
                for prefix in ['origin','target']:
                    x,y=motion.get(prefix+'_x'),motion.get(prefix+'_y')
                    if type(x)is not int or type(y)is not int:raise ProtocolError('native moving NPC reservation coordinates required')
                    cells.add((x,y))
        extra=getattr(self,'_route_blocks',None)
        if extra:
            cells.update(extra.get(self.state.get('zone_id'),()))
        return cells

    def starter_index(self):
        family=FAMILIES[self.starter]
        matches=[i for i,mon in enumerate(self.party(),1)if mon['species']in family]
        if len(matches)!=1:raise ProtocolError('actual owned starter family must be unique')
        return matches[0]

    def battle_switch(self,index,options,reason):
        previous=lookup(self.state,'session.party.active');before=self.party()[previous-1]
        positions=[i for i,value in enumerate(options,1)if value=='POKEMON'or isinstance(value,dict)and value.get('action')=='party']
        if len(positions)!=1:raise ProtocolError('battle requires exactly one real POKEMON action')
        self.select('battle.menu.selected',positions[0]);self.send('press a');self.require(root='party')
        self.select('party_ui.selected',index);self.send('press a')
        if self.state.get('root')=='party':
            message=lookup(self.state,'party_ui.message')
            if not isinstance(message,str)or 'trapped'not in message.lower():raise ProtocolError('real battle switch rejected: '+str(message))
            self.send('press b');self.summary['party_changes'].append({'kind':'switch-blocked','reason':reason,'message':message})
            return False
        self.require(root='battle',**{'session.party.active':index})
        self.summary['party_changes'].append({'kind':'battle-switch','reason':reason,'from':before['species'],'to':self.party()[index-1]['species'],'party':self.party()})
        return True

    def _capture_ball_due(self, battle):
        """True when a wild capture should throw instead of swinging.

        The score is the same chip heuristic as the move pick. It changes only
        the input. Half HP, or a weakest hit that already covers the target,
        is the throw. A healthy target still takes the weak move.
        """
        if battle.get('trainerName') is not None or self.training_mode != 'capture' or not self.capture_pending:
            return False
        enemy = battle.get('enemy') or {}
        hp, maximum = enemy.get('hp'), enemy.get('maxHP')
        if type(hp) is not int or type(maximum) is not int or maximum < 1:
            return False
        damaging = [move_score(move, battle['player']['level']) for move in sequence(battle.get('legal_moves', []), 'capture legal moves') if move_score(move, battle['player']['level']) > 0]
        risky = bool(damaging) and min(damaging) >= hp
        return hp * 2 <= maximum or risky

    def _capture_back_to_menu(self, battle):
        """Leave move select when the ball, a potion, or a flee is the real choice.

        Between-turn text keeps the command menu closed. The A that dismisses
        it also confirms the default FIGHT cursor, so the main menu is never
        observed and a weakened Bellsprout is Bubbled to a KO.
        """
        if not battle.get('inMoveSelect'):
            return False
        if battle.get('trainerName') is not None or self.training_mode != 'capture' or not self.capture_pending:
            return False
        if battle_medicine_choice(self, battle['player'], self.inventory(), battle):
            return True
        if self.quantity('pokeBall') <= 0:
            return True
        return self._capture_ball_due(battle)

    def battle_preparation_action(self,battle,options):
        if battle.get('trainerName')is None and self.training_mode=='capture'and self.capture_pending:
            # A suppressed stretch is a damage race or a ball throw. A potion
            # here would be the stall the Misty plan does not use.
            if battle_medicine_choice(self, battle['player'], self.inventory(), battle):return False
            if self.quantity('pokeBall')<=0:
                self.flee();self.capture_escape=True;return True
            # Avoid deliberately knocking out a fragile target; this risk heuristic
            # changes only the real input choice, never the capture result.
            if self._capture_ball_due(battle):
                if len(self.summary['captures'])>=self.config.get('max_capture_attempts',24):raise ProtocolError('real capture attempt bound exhausted')
                before=self.quantity('pokeBall');count=len(self.party())
                positions=[i for i,value in enumerate(options,1)if value=='BAG'or isinstance(value,dict)and value.get('action')=='bag']
                if len(positions)!=1:raise ProtocolError('capture requires one real BAG action')
                self.select('battle.menu.selected',positions[0]);self.send('press a');self.require(root='bag')
                index=next((i for i,row in enumerate(sequence(self.inventory()['slots'],'inventory.slots'),1)if row['id']=='pokeBall'),None)
                if index is None:raise ProtocolError('actual capture ball disappeared')
                self.select('bag.selected',index);self.send('press a');self.require(root='battle')
                if self.quantity('pokeBall')!=before-1:raise ProtocolError('real ball did not consume exactly one')
                result=lookup(self.state,'battle.capture_result')
                if not isinstance(result,dict)or type(result.get('caught'))is not bool:raise ProtocolError('actual capture result required')
                self.summary['captures'].append({'enemy':battle['enemy'],'result':result,'before_quantity':before,'after_quantity':before-1,'party_before':count,'party_after':len(self.party())})
                if result['caught']:
                    if len(self.party())!=count+1:raise ProtocolError('caught reserve did not enter actual party')
                    self.capture_pending=False
                self.send('record brock-capture-'+str(len(self.summary['captures']))+' 48')
                return True
        active=lookup(self.state,'session.party.active');primary=self.starter_index()
        # A fainted reserve can force the real starter back before our voluntary return.
        if self.switch_back and active==primary:self.switch_back=False
        if self.switch_back and active!=primary:
            if self.party()[primary-1]['hp']<=0:
                self.switch_back=False;return False
            if self.battle_switch(primary,options,'preparation-switch'):
                self.switch_back=False;return True
            # A real trapping refusal must allow an attack, rather than reopen
            # the same rejected party menu forever.
            return False
        stages=battle['player'].get('stat_stages')
        if not isinstance(stages,dict)or type(stages.get('acc'))is not int:raise ProtocolError('actual stat_stages required for stage-reset strategy')
        key=(battle['enemy']['species'],battle['enemy']['level'],active)
        if stages['acc']<0 and key not in self.switch_reset_attempts:
            reserve=next((i for i,mon in enumerate(self.party(),1)if i!=active and mon['hp']>0),None)
            if reserve:
                self.switch_reset_attempts.add(key)
                if self.battle_switch(reserve,options,'reset-accuracy-stages'):
                    self.switch_back=True;return True
                return False
        return False

    def field_swap(self,index,target=1):
        if index==target:return
        old=[mon['species']for mon in self.party()]
        self.send('press b');self.pause_option('POKEMON');self.send('press a');self.require(root='party')
        self.select('party_ui.selected',index);self.send('press a');self.require(**{'party_ui.phase':'actions'})
        options=sequence(lookup(self.state,'party_ui.menu.options'),'party action options')
        if options.count('SWITCH')!=1:raise ProtocolError('field party must expose one SWITCH')
        self.select('party_ui.menu.selected',options.index('SWITCH')+1);self.send('press a');self.require(**{'party_ui.phase':'swap'})
        self.select('party_ui.selected',target);self.send('press a');self.require(**{'party_ui.phase':'list'})
        expected=list(old);expected[index-1],expected[target-1]=expected[target-1],expected[index-1]
        if [mon['species']for mon in self.party()]!=expected:raise ProtocolError('actual field party swap differs')
        self.send('press b');self.require(root='overworld')
        self.summary['party_changes'].append({'kind':'field-swap','from':index,'to':target,'party':self.party()})

    def training_battle(self):
        used=len(self.summary['training']);limit=self.config.get('max_training_battles',256)
        if used>=limit:raise ProtocolError('bounded real training battle budget exhausted: '+str(used)+'/'+str(limit))
        entry={'number':used+1,'limit':limit,'goal':self.training_mode,'entry':self.state,'party_before':self.party()}
        self.summary['training'].append(entry);self.switch_reset_attempts=set()
        name='preparation-'+str(used+1);before=len(self.summary['battles'])
        entry.update(completed=False,interrupted=True,outcome=None,error=None)
        try:self.battle(name,expected=None)
        except BaseException as error:
            entry['error']=str(error);raise
        finally:
            records=self.summary['battles'][before:]
            matched=records[0]if len(records)==1 and records[0].get('name')==name else None
            entry.update(completed=matched is not None,interrupted=matched is None,
                         outcome=matched['outcome']if matched else None,party_after=self.party())
        if not self.capture_pending and entry['goal']=='capture'and entry['outcome'].get('kind')!='caught':raise ProtocolError('capture party change lacks actual caught terminal outcome')

    def recover_blackout(self):
        if self.blackouts>=self.config.get('max_blackouts',1):raise ProtocolError('bounded natural blackout recovery exhausted')
        last=self.summary['battles'][-1];outcome=last['outcome'];checkpoint=lookup(self.state,'session.checkpoint')
        if not outcome.get('blackout')or outcome.get('won'):raise ProtocolError('recovery requires actual terminal blackout')
        if self.state['zone_id']!=checkpoint['zone_id']or self.position()!=(checkpoint['x'],checkpoint['y']):raise ProtocolError('blackout did not restore actual saved checkpoint')
        expected=last['money_before']//2
        if self.inventory()['money']!=expected or outcome.get('money_delta')!=expected-last['money_before']:raise ProtocolError('blackout source half-money penalty mismatch')
        if last['trainer_id']in self.source_trainers and self.defeated(last['trainer_id']):raise ProtocolError('defeated-player trainer was marked completed')
        for mon in self.party():
            if mon['hp']!=mon['maxHP']or mon['status']not in {'none',None}or mon['pp']!=mon['maxPP']:raise ProtocolError('blackout restoration incomplete')
        self.blackouts+=1;self.summary['blackouts'].append({'kind':'actual-defeat-not-victory','outcome':outcome,'checkpoint':checkpoint,'party':self.party(),'money':self.inventory()['money']})
        self.checkpoint('natural-blackout-'+str(self.blackouts))

    def reach_training_zone(self,zone):
        current=self.state['zone_id']
        if current==zone:return
        known={PARCEL_NAMES['ViridianCity'],MAPS['PewterCity'],MAPS['PewterGym'],MAPS['Route2'],MAPS['ViridianForest'],MAPS['ViridianForestSouthGate'],MAPS['ViridianForestNorthGate']}
        if current not in known or zone not in {MAPS['Route2'],MAPS['ViridianForest']}:
            raise ProtocolError('unsupported real training recovery path')
        if current not in self.models or zone not in self.models:
            raise ProtocolError('unsupported real training recovery path')
        self.follow_route(zone)

    def training_center(self,replenish=False):
        zone=self.state['zone_id'];self.training_mode=None
        city=PARCEL_NAMES['ViridianCity']
        reviewed={MAPS['ViridianForest'],MAPS['Route2'],MAPS['ViridianForestSouthGate'],MAPS['ViridianForestNorthGate'],city}
        if zone not in reviewed:raise ProtocolError('training Center route left reviewed slice')
        # A model-less double still walks the south edge. Live maps plan across warps.
        if city in self.models and zone in self.models and zone!=city:
            self.follow_route(city)
        elif zone==MAPS['ViridianForest']:
            self.warp(MAPS['ViridianForestSouthGate']);self.warp(MAPS['Route2'])
        if self.state['zone_id']==MAPS['Route2']:
            self.navigate((8,71));self.cross('down',city,(18,0))
        if self.state['zone_id']!=city:raise ProtocolError('training Center route left reviewed slice')
        self.center(PARCEL_NAMES['ViridianCity'])
        primary=self.starter_index()
        if self.party()[primary-1]['hp']>0 and lookup(self.state,'session.party.active')!=primary:
            # Healing restores HP, not the authoritative active owner. Request
            # a real POKEMON command in the next battle; never write active.
            self.switch_back=True
        if replenish:
            count=min(6,self.inventory()['money']//200)
            if count<1:raise ProtocolError('actual shop funds cannot replenish capture balls')
            self.warp(PARCEL_NAMES['ViridianMart']);self.buy_item('pokered:VIRIDIAN_MART:objects:1','pokeBall',count,200);self.warp(PARCEL_NAMES['ViridianCity'])
        self.reach_training_zone(zone)

    def train_to(self,level,capture=False):
        zone=self.state['zone_id']
        if zone not in {MAPS['Route2'],MAPS['ViridianForest']}:raise ProtocolError('training requires reviewed source grass map')
        self.training_target=level;self.capture_pending=capture and len(self.party())<2
        lane=None;visits=0
        while True:
            primary=self.party()[self.starter_index()-1]
            if primary['level']>=level and not self.capture_pending and not self.switch_back:break
            if not self.switch_back:
                self.segment_gate(battle=True)
            if len(self.summary['training'])>=self.config.get('max_training_battles',256):raise ProtocolError('real training budget exhausted before target')
            if self.state['zone_id']!=zone:self.reach_training_zone(zone);lane=None
            if self.capture_pending and self.quantity('pokeBall')==0:
                self.training_center(replenish=True);lane=None
            active=lookup(self.state,'pokemon')
            known_damage=[key for key in active['moves']if key in self.observed_moves and (self.observed_moves[key].get('power',0)>0 or key in FIXED_DAMAGE)]
            low_pp=bool(known_damage)and sum(active['pp'][key]for key in known_damage)<3
            if active['hp']*4<active['maxHP']*3 or active['status']not in {'none',None}or low_pp:
                self.training_center();lane=None
            self.training_mode='capture'if self.capture_pending else'train'
            if lane is None:lane=training_lane(self.model(),self.position(),self.occupied())
            goal=lane[1]if self.position()==lane[0]else lane[0]
            try:self.navigate(goal)
            except NaturalBlackout:self.recover_blackout();self.reach_training_zone(zone);lane=None;continue
            visits+=1
            if visits>self.config.get('max_steps',5000):raise ProtocolError('grass traversal bound exhausted')
            witnessed=any(row.get('reason')=='preparation-switch'for row in self.summary['party_changes']) or self._merged_witnesses().get('preparation_switch')
            if len(self.party())>=2 and not self.switch_back and not witnessed:
                self.training_mode=None;self.training_center();self.field_swap(next(i for i,mon in enumerate(self.party(),1)if i!=self.starter_index()));self.switch_back=True;lane=None
            elif witnessed and self.starter_index()!=1:
                self.training_mode=None;self.field_swap(self.starter_index());lane=None
        self.training_mode=None
        if level>=16 and self.config.get('evolution_policy','accept')=='accept'and self.party()[self.starter_index()-1]['species']==self.starter:raise ProtocolError('actual accepted starter evolution not observed at preparation target')
        self.summary['preparation']={'starter':self.starter,'level_target':level,'party':self.party(),'training_battles':len(self.summary['training']),'training_limit':self.config.get('max_training_battles',256)}
        self.checkpoint('prepared-level-'+str(level))

    def follow_route(self,zone,goals=None):
        """Walk one source leg at a time, then plan the next from the arrival."""
        if goals is not None:
            goals={tuple(cell) for cell in goals}
        defeated={trainer_id for trainer_id in self.source_trainers if self.defeated(trainer_id)}
        self._route_blocks=route_blocks(self.models,self.source_trainers.values(),defeated)
        try:
            for _ in range(12):
                here=self.state['zone_id']
                if here==zone and (not goals or self.position() in goals):
                    return
                plan=plan_cross_map(self.models,here,self.position(),zone,goals,trainers=self.source_trainers.values(),defeated=defeated,doors=self.doors)
                if not plan:
                    if goals:
                        self.navigate(goals)
                    return
                self._take_leg(plan[0])
            raise ProtocolError('cross-map route exceeded leg bound')
        finally:
            self._route_blocks={}

    def _take_leg(self,leg):
        if self.state['zone_id']!=leg['from_zone']:
            raise ProtocolError('cross-map leg left '+leg['from_zone'])
        if leg['kind']=='warp':
            self.warp(leg['to_zone'],event_id=leg['event_id'])
            arrival=leg['arrival']
            self.require(zone_id=leg['to_zone'],**{'player.x':arrival[0],'player.y':arrival[1]})
        elif leg['kind']=='cross':
            if self.position()!=leg['tile']:
                self.navigate(leg['tile'])
            self.cross(leg['direction'],leg['to_zone'],leg['arrival'])
        else:
            raise ProtocolError('unknown cross-map leg')

    def return_to_pewter(self):
        allowed={MAPS['ViridianForest'],MAPS['ViridianForestSouthGate'],MAPS['ViridianForestNorthGate'],MAPS['Route2'],MAPS['PewterCity']}
        if self.state['zone_id'] not in allowed:
            raise ProtocolError('unsupported real return to Pewter')
        self.follow_route(MAPS['PewterCity'])
        if self.state['zone_id']!=MAPS['PewterCity']:raise ProtocolError('unsupported real return to Pewter')
        self.center(MAPS['PewterCity'])

    def defeat_source(self,id):
        target=id.split(':objects:')[0]
        for attempt in range(self.config.get('max_blackouts',1)+1):
            try:
                self.segment_gate(battle=True)
                self.interact(source_id=id)
                if not self.defeated(id):raise ProtocolError('actual source trainer victory missing: '+id)
                return
            except NaturalBlackout:
                self.recover_blackout()
                if target==MAPS['ViridianForest']:
                    self.reach_training_zone(target);self.train_to(max(10,self.party()[self.starter_index()-1]['level']))
                elif target==MAPS['PewterGym']:
                    # Reprepare through real south connection/gates; no teleport,
                    # HP adjustment, fake party or predicted XP is used.
                    self.reach_training_zone(MAPS['ViridianForest']);self.train_to(min(20,self.config.get('training_level',TRAINING_LEVEL)+2))
                    self.return_to_pewter();self.warp(target)
                else:raise ProtocolError('no reviewed natural trainer blackout recovery route')
        raise ProtocolError('source trainer recovery attempt bound exhausted')

    def north_to_city(self):
        zone=self.state.get('zone_id')
        if zone in ('pallet_town', PALLET_ZONE_ID):
            self.navigate(pallet_north_gap(zone));self.cross('up',PARCEL_NAMES['Route1'],ROUTE1_SOUTH)
        elif zone != PARCEL_NAMES['Route1']:
            raise ProtocolError('Route 1 resume is not on Route 1 or Pallet: '+str(zone))
        self._route1_sample_and_enter()

    def _route1_sample_and_enter(self):
        if self.state.get('zone_id') != PARCEL_NAMES['Route1']:
            raise ProtocolError('Route 1 sample is not on Route 1')
        if not self.flag('EVENT_GOT_POTION_SAMPLE'):
            before=self.quantity('potion')
            self.interact(source_id='pokered:ROUTE_1:objects:1')
            if not self.flag('EVENT_GOT_POTION_SAMPLE')or self.quantity('potion')!=before+1:
                raise ProtocolError('actual source Route1 sample not received exactly once')
            self.summary['recoveries'].append({'kind':'source-gift','source_event_id':'pokered:ROUTE_1:objects:1','item':'potion','quantity':1})
            self.interact(source_id='pokered:ROUTE_1:objects:1')
            if self.quantity('potion')!=before+1:raise ProtocolError('repeated source sample duplicated medicine')
            self.checkpoint('route1-original-potion-sample')
        self.navigate((10,0));self.cross('up',PARCEL_NAMES['ViridianCity'],(20,35))

    def _segment_limit(self):
        return self.config.get('segment_seconds', SLICE_SECONDS)

    def _headroom_yield(self):
        path = self.build_evidence / 'segment-yield.json'
        return path.is_file() and not path.is_symlink()

    def _slice_due(self, battle=False):
        if self._headroom_yield():
            return True
        return should_yield(time.monotonic() - self._slice_started, battle=battle, limit=self._segment_limit())

    def _accept_battle_run(self, name, trainer, trainer_id, before_money, choices):
        """Our RUN, or a battle the enemy ended once the root is the overworld.

        capture_escape keeps the old record on any root. A wild Teleport,
        Whirlwind, Roar, or flee is a run with no win and no blackout.
        """
        outcome = lookup(self.state, 'last_battle_outcome')
        if not isinstance(outcome, dict) or outcome.get('kind') != 'run':
            return None
        if self.capture_escape:
            terminal = {'kind': 'run', 'evidence': 'actual RUN input returned from battle'}
        elif self.state.get('root') == 'overworld' and not outcome.get('won') and not outcome.get('blackout'):
            terminal = {'kind': 'run', 'evidence': 'enemy left'}
            species = lookup(self.state, 'field_encounter.species')
            if isinstance(species, str) and species:
                terminal['species'] = species
        else:
            return None
        self.summary['battles'].append({
            'name': name, 'trainer': trainer, 'trainer_id': trainer_id, 'money_before': before_money,
            'terminal': terminal, 'outcome': outcome, 'choices': choices})
        self._note_segment_fight(outcome, trainer)
        return False, False

    def _note_segment_fight(self, outcome, trainer):
        """Count one finished fight. A catch, a trainer win, or a full cap saves next.

        A blackout is not a save and does not count. The menu opens on the
        overworld, before another fight and before the save dialog.
        """
        if self.config.get('segment') != 'brock':
            return
        if isinstance(outcome, dict) and outcome.get('blackout'):
            return
        self._segment_fights = getattr(self, '_segment_fights', 0) + 1
        kind = outcome.get('kind') if isinstance(outcome, dict) else None
        won = isinstance(outcome, dict) and bool(outcome.get('won'))
        limit = segment_fight_limit(self.config.get('segment_headroom'))
        if kind == 'caught' or (trainer and won) or (type(limit) is int and self._segment_fights >= limit):
            self._segment_yield_pending = True

    def _segment_save_due(self):
        if self.config.get('segment') != 'brock' or getattr(self, '_slice_started', None) is None:
            return False
        if self.state.get('root') != 'overworld':
            return False
        limit = segment_fight_limit(self.config.get('segment_headroom'))
        if limit == 0:
            raise ProtocolError('segment headroom cannot hold one fight and its menu save')
        if getattr(self, '_segment_yield_pending', False):
            return True
        return type(limit) is int and getattr(self, '_segment_fights', 0) >= limit

    def segment_gate(self, battle=False):
        if self.config.get('segment') != 'brock' or getattr(self, '_slice_started', None) is None:
            return
        if self.state.get('root') != 'overworld':
            return
        if self._segment_save_due():
            raise SegmentYield()
        if self._slice_due(battle=battle):
            raise SegmentYield()

    def _merged_witnesses(self):
        prior = getattr(self, '_prior_witnesses', {}) or {}
        capture = bool(prior.get('capture')) or any(row.get('result', {}).get('caught') for row in self.summary.get('captures', []))
        switch = bool(prior.get('preparation_switch')) or any(
            row.get('reason') == 'preparation-switch' and row.get('kind') == 'battle-switch'
            for row in self.summary.get('party_changes', []))
        potion = bool(prior.get('forest_potion')) or bool(getattr(self, '_forest_potion', False))
        return {'capture': capture, 'preparation_switch': switch, 'forest_potion': potion}

    def _resume_index(self, prior):
        name = LEGACY_SEGMENTS.get(prior.get('segment'), prior.get('segment'))
        if name not in PHASE_NAMES:
            raise ProtocolError('Brock segment receipt has no resume phase')
        index = PHASE_NAMES.index(name)
        if prior.get('segment_complete') is True:
            return index + 1
        return index

    def _require_menu_save_field(self):
        if self.state.get('root') != 'overworld' or self.state.get('overworld') != 'explore':
            raise ProtocolError('menu save requires the field, with no script or battle running')

    def _require_lab(self):
        money = self.inventory()['money']
        trainers = lookup(self.state, 'session.flags.trainers')
        stage = lookup(self.state, 'story.stage')
        blue = any(isinstance(npc, dict) and npc.get('name') == 'BLUE' for npc in self.state.get('npcs') or [])
        problems = lab_witness(getattr(self, '_lab_before_money', None), money, trainers, stage, blue, self.summary.get('lab_messages'))
        if problems:
            raise ProtocolError('lab witness failed: ' + ', '.join(problems))

    def _accept_witnesses(self):
        witnesses = self._merged_witnesses()
        if not witnesses['capture']:
            raise ProtocolError('natural acceptance requires actual capture')
        if not witnesses['preparation_switch']:
            raise ProtocolError('natural acceptance requires actual party change')
        primary = self.party()[self.starter_index() - 1]
        if self.config.get('training_level', TRAINING_LEVEL) >= 16 and self.config.get('evolution_policy', 'accept') == 'accept' and (primary['level'] < 16 or primary['species'] == self.starter):
            raise ProtocolError('prepared starter evolution missing')

    def _finish_slice(self, segment, complete):
        self.training_mode = None
        self._require_menu_save_field()
        self._stored_segment = segment
        self._stored_complete = complete
        if complete:
            self.save()
        else:
            self.save(label='segment-save')
        self.write_receipt()
        elapsed = round(time.monotonic() - self._slice_started, 3)
        self.summary.update(
            acceptance='Brock path completed and saved' if complete else 'segment saved for Continue',
            natural=True, forbidden_shortcuts=False, route_complete=complete, segment=segment,
            segment_complete=complete, segment_seconds=elapsed, witnesses=self._merged_witnesses())

    def segment_run(self, new_game, booted=False):
        self._slice_started = time.monotonic()
        self._segment_fights = 0
        self._segment_yield_pending = False
        limit = segment_fight_limit(self.config.get('segment_headroom'))
        if type(limit) is int:
            self.summary['segment_fight_limit'] = limit
        self._prior_witnesses = getattr(self, '_prior_witnesses', {}) or {}
        if new_game:
            self.dependencies()
            self.initializing = True
            self._witness_lab = True
            try:
                self.natural_intro()
                self._require_lab()
            finally:
                self.initializing = False
                self._witness_lab = False
            if any(self.flag(flag) for flag in FLAGS) or self.quantity('oaksParcel'):
                raise ProtocolError('new-game parcel flags/inventory were not empty')
            index = 0
        elif not booted:
            raise ProtocolError('segment continue requires the title Continue preamble')
        else:
            index = getattr(self, '_resume_at', None)
            if type(index) is not int:
                raise ProtocolError('Brock segment resume index missing')
        resume = PHASE_NAMES[index] if index < len(PHASE_NAMES) else PHASE_NAMES[-1]
        complete = index >= len(PHASE_NAMES)
        try:
            while index < len(PHASE_NAMES):
                resume = PHASE_NAMES[index]
                self._phase = resume
                self.segment_gate()
                self._run_phase(resume)
                index += 1
                if resume == 'brock':
                    self._accept_witnesses()
                if index >= len(PHASE_NAMES):
                    complete = True
                    break
                if resume in SLICE_ENDS or self._slice_due():
                    resume = PHASE_NAMES[index]
                    complete = False
                    break
                resume = PHASE_NAMES[index]
        except SegmentYield:
            complete = False
            resume = getattr(self, '_phase', resume)
        self._finish_slice(resume, complete)

    def _run_phase(self, name):
        method = {
            'parcel-received': self._phase_parcel_received,
            'parcel-delivered': self._phase_parcel_delivered,
            'parcel-ready': self._phase_parcel_ready,
            'viridian-houses': self._phase_viridian_houses,
            'route2-capture': self._phase_route2_capture,
            'forest-approach': self._phase_forest_approach,
            'prepared': self._phase_prepared,
            'pewter-houses': self._phase_pewter_houses,
            'gym-jr': self._phase_gym_jr,
            'brock': self._phase_brock,
        }.get(name)
        if method is None and name in FOREST_BY_PHASE:
            self._phase_forest_trainer(FOREST_BY_PHASE[name])
            return
        if method is None:
            raise ProtocolError('unknown Brock segment phase: ' + str(name))
        method()

    def _phase_parcel_received(self):
        if self.flag('EVENT_GOT_OAKS_PARCEL') and self.quantity('oaksParcel') == 1 and self.state.get('zone_id') == PARCEL_NAMES['ViridianCity'] and getattr(self, '_parcel_rechecked', False):
            return
        if not self.flag('EVENT_GOT_OAKS_PARCEL'):
            self._go_to_first_mart()
            if not self.flag('EVENT_GOT_OAKS_PARCEL') or self.quantity('oaksParcel') != 1:
                raise ProtocolError('natural first Mart entry did not grant exactly one parcel')
            self.checkpoint('parcel-received')
        if self.state.get('zone_id') == PARCEL_NAMES['ViridianMart']:
            self.leave_mart()
        if self.state.get('zone_id') != PARCEL_NAMES['ViridianCity']:
            raise ProtocolError('parcel receipt resume is not in Viridian: ' + str(self.state.get('zone_id')))
        self.enter_mart()
        if self.quantity('oaksParcel') != 1:
            raise ProtocolError('reentering Mart duplicated/lost parcel')
        self.leave_mart()
        self._parcel_rechecked = True

    def _go_to_first_mart(self):
        zone = self.state.get('zone_id')
        if zone in (LAB_ZONE_ID, 'oaks_lab', 'kanto_oaks_lab'):
            self.leave_lab()
            zone = self.state.get('zone_id')
        if zone in ('pallet_town', PALLET_ZONE_ID, PARCEL_NAMES['Route1']):
            self.north_to_city()
        elif zone == PARCEL_NAMES['ViridianCity']:
            pass
        elif zone == PARCEL_NAMES['ViridianMart']:
            return
        else:
            raise ProtocolError('parcel resume left the reviewed path: ' + str(zone))
        if self.state.get('zone_id') != PARCEL_NAMES['ViridianMart']:
            self.enter_mart()

    def _phase_parcel_delivered(self):
        if self.flag('EVENT_GOT_POKEDEX') and self.quantity('oaksParcel') == 0:
            return
        zone = self.state.get('zone_id')
        if zone == PARCEL_NAMES['ViridianMart']:
            self.leave_mart()
            zone = self.state.get('zone_id')
        if zone == PARCEL_NAMES['ViridianCity']:
            self.return_to_oak()
            return
        if zone == PARCEL_NAMES['Route1']:
            self.navigate(ROUTE1_SOUTH)
            self.cross('down', 'pallet_town', STORY_NORTH_GAP)
            zone = self.state.get('zone_id')
        if zone in ('pallet_town', PALLET_ZONE_ID):
            self.navigate((PALLET_LAB_DOOR['x'], PALLET_LAB_DOOR['y']), transition=PALLET_LAB_DOOR['to'])
            zone = self.state.get('zone_id')
        if zone in (LAB_ZONE_ID, 'oaks_lab', 'kanto_oaks_lab', PALLET_LAB_DOOR['to']):
            self.interact(name='OAK')
            if not self.flag('EVENT_OAK_GOT_PARCEL') or not self.flag('EVENT_GOT_POKEDEX') or self.quantity('oaksParcel') != 0:
                raise ProtocolError('Oak dialogue did not atomically consume parcel/unlock Pokédex')
            self.checkpoint('oak-pokedex-complete')
            return
        raise ProtocolError('parcel delivery resume left the reviewed path: ' + str(zone))

    def _parcel_ready_done(self):
        if not self.flag('EVENT_GOT_POKEDEX') or self.quantity('pokeBall') < 1:
            return False
        if self.quantity('antidote') >= 3:
            return True
        checkpoint = lookup(self.state, 'session.checkpoint') or {}
        if checkpoint.get('zone_id') == PARCEL_NAMES['ViridianCity'] and checkpoint.get('x') == 23 and checkpoint.get('y') == 26:
            return True
        later = {
            MAPS['Route2'], MAPS['ViridianForest'], MAPS['ViridianForestSouthGate'], MAPS['ViridianForestNorthGate'],
            MAPS['PewterCity'], MAPS['PewterGym'], MAPS['PewterMart'], MAPS['PewterPokecenter'],
        }
        later.update(house['zone'] for house in VISITS)
        return self.state.get('zone_id') in later

    def _phase_parcel_ready(self):
        if self._parcel_ready_done():
            return
        if not self.flag('EVENT_GOT_POKEDEX') or self.quantity('oaksParcel') != 0:
            raise ProtocolError('parcel-ready before the parcel was delivered')
        zone = self.state.get('zone_id')
        if zone in (LAB_ZONE_ID, 'oaks_lab', 'kanto_oaks_lab'):
            self.leave_lab()
            zone = self.state.get('zone_id')
        if zone in ('pallet_town', PALLET_ZONE_ID, PARCEL_NAMES['Route1']):
            self.north_to_city()
            self.assert_visibility(True)
        elif zone == PARCEL_NAMES['ViridianCity']:
            self.assert_visibility(True)
        elif zone == PARCEL_NAMES['ViridianPokecenter']:
            self.warp(PARCEL_NAMES['ViridianCity'])
        elif zone != PARCEL_NAMES['ViridianMart']:
            raise ProtocolError('parcel-ready resume left Viridian: ' + str(zone))
        if self.quantity('pokeBall') < 1:
            if self.state.get('zone_id') != PARCEL_NAMES['ViridianMart']:
                self.enter_mart()
            self.buy()
            self.leave_mart()
        elif self.state.get('zone_id') == PARCEL_NAMES['ViridianMart']:
            self.leave_mart()
        if self.state.get('zone_id') != PARCEL_NAMES['ViridianCity']:
            raise ProtocolError('heal resume is not in Viridian')
        if not self._parcel_ready_done():
            self.heal()

    def _phase_viridian_houses(self):
        zone = self.state.get('zone_id')
        houses = [house['zone'] for house in VISITS if house['city'] == PARCEL_NAMES['ViridianCity']]
        if zone in houses or zone in (PARCEL_NAMES['ViridianMart'], PARCEL_NAMES['ViridianPokecenter']):
            self.warp(PARCEL_NAMES['ViridianCity'])
        elif zone != PARCEL_NAMES['ViridianCity']:
            raise ProtocolError('Viridian house resume is not in the city: ' + str(zone))
        antidote = max(0, 3 - self.quantity('antidote'))
        balls = max(0, 6 - self.quantity('pokeBall'))
        if antidote or balls:
            self.warp(PARCEL_NAMES['ViridianMart'])
            if antidote:
                self.buy_item('pokered:VIRIDIAN_MART:objects:1', 'antidote', antidote, 100)
            if balls:
                self.buy_item('pokered:VIRIDIAN_MART:objects:1', 'pokeBall', balls, 200)
            self.warp(PARCEL_NAMES['ViridianCity'])
        visit_early_houses(self, PARCEL_NAMES['ViridianCity'])

    def _enter_route2(self):
        if self.state.get('zone_id') == MAPS['Route2']:
            return
        houses = [house['zone'] for house in VISITS if house['city'] == PARCEL_NAMES['ViridianCity']]
        if self.state.get('zone_id') in houses or self.state.get('zone_id') in (PARCEL_NAMES['ViridianMart'], PARCEL_NAMES['ViridianPokecenter']):
            self.warp(PARCEL_NAMES['ViridianCity'])
        if self.state.get('zone_id') != PARCEL_NAMES['ViridianCity']:
            raise ProtocolError('Route 2 resume left Viridian: ' + str(self.state.get('zone_id')))
        self.navigate((18, 0))
        self.cross('up', MAPS['Route2'], (8, 71))

    def _phase_route2_capture(self):
        self._enter_route2()
        witnesses = self._merged_witnesses()
        primary = self.party()[self.starter_index() - 1]
        if primary['level'] >= 8 and witnesses['capture'] and witnesses['preparation_switch']:
            return
        self.train_to(8, capture=not witnesses['capture'])

    def _enter_forest(self):
        zone = self.state.get('zone_id')
        if zone == MAPS['ViridianForest']:
            return
        if zone == MAPS['ViridianForestSouthGate']:
            self.warp(MAPS['ViridianForest'])
            return
        if zone != MAPS['Route2']:
            self._enter_route2()
        self.warp(MAPS['ViridianForestSouthGate'])
        self.warp(MAPS['ViridianForest'])

    def _phase_forest_approach(self):
        # The south Bug Catcher sees the tiles between the entrance and the
        # Potion. Stop on the landing tile so the save is before his fight.
        self._enter_forest()

    def _phase_forest_trainer(self, trainer):
        self._enter_forest()
        if self.defeated(trainer):
            return
        self.field_recover()
        self.defeat_source(trainer)
        if not self.defeated(trainer):
            raise ProtocolError('source Forest trainer was not actually defeated: ' + trainer)
        self.repeat_trainer(trainer)
        self.checkpoint('forest-defeated-' + trainer.rsplit(':', 1)[1])

    def _take_forest_potion(self):
        # The first Bug Catcher's sight blocks this ball. Pick it up only after
        # every forest trainer is defeated, in the fresh training slice.
        if self._merged_witnesses()['forest_potion']:
            return
        if any(not self.defeated(trainer) for trainer in FOREST):
            return
        if self.state.get('zone_id') != MAPS['ViridianForest']:
            self._enter_forest()
        self.interact(source_id='pokered:VIRIDIAN_FOREST:objects:6')
        self._forest_potion = True

    def _prepared_done(self, level):
        primary = self.party()[self.starter_index() - 1]
        if primary['level'] < level:
            return False
        if level >= 16 and self.config.get('evolution_policy', 'accept') == 'accept' and primary['species'] == self.starter:
            return False
        return True

    def _phase_prepared(self):
        level = self.config.get('training_level', TRAINING_LEVEL)
        self._take_forest_potion()
        if self._prepared_done(level):
            return
        zone = self.state.get('zone_id')
        if zone == MAPS['ViridianForestNorthGate']:
            self.warp(MAPS['ViridianForest'])
        elif zone == MAPS['ViridianForestSouthGate']:
            self.warp(MAPS['Route2'])
        elif zone not in {MAPS['Route2'], MAPS['ViridianForest']}:
            self._enter_forest()
        self.train_to(level)

    def _save_after_pewter_heal(self):
        """Heal in the Pewter Center and end the slice there.

        The menu save is the next thing after the nurse. Houses and the Gym
        are later slices, so a memory stop costs this walk rather than the
        whole leg back from Route 2.
        """
        city = MAPS['PewterCity']
        center = MAPS['PewterPokecenter']
        if self.state.get('zone_id') != city:
            self.follow_route(city)
        if self.state.get('zone_id') != city:
            raise ProtocolError('Pewter Center heal is not in Pewter')
        self._heal_at(city, leave=False)
        if self.state.get('zone_id') != center:
            raise ProtocolError('Pewter Center heal did not stay in the Center')
        raise SegmentYield()

    def _phase_pewter_houses(self):
        zone = self.state.get('zone_id')
        city = MAPS['PewterCity']
        houses = [house['zone'] for house in VISITS if house['city'] == city]
        # A resume that is already inside the Center has the post-heal save.
        # Leave, see the houses, buy potions, then the phase return saves
        # again before the Gym door.
        if zone == MAPS['PewterPokecenter'] or zone in houses or zone in {MAPS['PewterMart'], MAPS['PewterGym']}:
            self.warp(city)
        else:
            self._save_after_pewter_heal()
            return
        visit_early_houses(self, city)
        self._buy_pewter_potions()

    def _buy_pewter_potions(self):
        count = max(0, min(3 - self.quantity('potion'), self.inventory()['money'] // 300))
        if not count:
            return
        if self.state.get('zone_id') != MAPS['PewterCity']:
            self.warp(MAPS['PewterCity'])
        self.warp(MAPS['PewterMart'])
        self.buy_item('pokered:PEWTER_MART:objects:1', 'potion', count, 300)
        self.warp(MAPS['PewterCity'])

    def _phase_gym_jr(self):
        # Potions were bought in the previous slice, which menu-saved in
        # Pewter before this warp. Enter the Gym and fight.
        if not self.defeated(JR):
            if self.state.get('zone_id') != MAPS['PewterGym']:
                if self.state.get('zone_id') != MAPS['PewterCity']:
                    self.return_to_pewter()
                self.warp(MAPS['PewterGym'])
            self.defeat_source(JR)
        if not self.defeated(JR):
            raise ProtocolError('source Jr trainer victory missing')
        self.repeat_trainer(JR)
        self._heal_before_brock()

    def _heal_before_brock(self):
        if self.state.get('zone_id') == MAPS['PewterGym']:
            self.warp(MAPS['PewterCity'])
        if self.state.get('zone_id') != MAPS['PewterCity']:
            self.warp(MAPS['PewterCity'])
        self.center(MAPS['PewterCity'])

    def _phase_brock(self):
        # Gym Jr's slice already healed in Pewter and menu-saved. Warp in and fight.
        if not self.defeated(BROCK):
            if self.state.get('zone_id') != MAPS['PewterGym']:
                if self.state.get('zone_id') != MAPS['PewterCity']:
                    self.warp(MAPS['PewterCity'])
                self.warp(MAPS['PewterGym'])
            self.defeat_source(BROCK)
        if not self.defeated(BROCK) or not self.flag('BADGE_BOULDER') or not self.flag('EVENT_GOT_TM34') or self.quantity('tm34') != 1:
            raise ProtocolError('Brock reward transaction incomplete')
        self.repeat_trainer(BROCK)
        self.checkpoint('brock-badge-tm34')

    def natural(self):
        if self.config.get('segment') == 'brock':
            self.segment_run(new_game=True)
            return
        super().natural() # Initial seed reset only, exact passed parcel sequence.
        self.summary['acceptance']='parcel complete; Brock progression pending'
        self.warp(PARCEL_NAMES['ViridianCity']);self.warp(PARCEL_NAMES['ViridianMart'])
        self.buy_item('pokered:VIRIDIAN_MART:objects:1','antidote',3,100)
        self.buy_item('pokered:VIRIDIAN_MART:objects:1','pokeBall',5,200)
        self.warp(PARCEL_NAMES['ViridianCity'])
        visit_early_houses(self, PARCEL_NAMES['ViridianCity'])
        self.navigate((18,0));self.cross('up',MAPS['Route2'],(8,71))
        self.train_to(8,capture=True)
        self.warp(MAPS['ViridianForestSouthGate']);self.warp(MAPS['ViridianForest'])
        # Source visible Potion: a real interaction rather than a bag fixture.
        self.interact(source_id='pokered:VIRIDIAN_FOREST:objects:6')
        for id in FOREST:
            self.field_recover()
            if not self.defeated(id):self.defeat_source(id)
            if not self.defeated(id):raise ProtocolError('source Forest trainer was not actually defeated: '+id)
            self.repeat_trainer(id);self.checkpoint('forest-defeated-'+id.rsplit(':',1)[1])
        self.train_to(self.config.get('training_level',TRAINING_LEVEL))
        self.return_to_pewter()
        visit_early_houses(self, MAPS['PewterCity'])
        count=max(0,min(3-self.quantity('potion'),self.inventory()['money']//300))
        if count:
            self.warp(MAPS['PewterMart']);self.buy_item('pokered:PEWTER_MART:objects:1','potion',count,300);self.warp(MAPS['PewterCity'])
        self.warp(MAPS['PewterGym']);self.defeat_source(JR)
        if not self.defeated(JR):raise ProtocolError('source Jr trainer victory missing')
        self.repeat_trainer(JR);self.warp(MAPS['PewterCity']);self.center(MAPS['PewterCity']);self.warp(MAPS['PewterGym']);self.defeat_source(BROCK)
        if not self.defeated(BROCK)or not self.flag('BADGE_BOULDER')or not self.flag('EVENT_GOT_TM34')or self.quantity('tm34')!=1:raise ProtocolError('Brock reward transaction incomplete')
        self.repeat_trainer(BROCK);self.checkpoint('brock-badge-tm34')
        if not any(row['result'].get('caught')for row in self.summary['captures']):raise ProtocolError('natural acceptance requires actual capture')
        if not any(row.get('reason')=='preparation-switch'and row['kind']=='battle-switch'for row in self.summary['party_changes']):raise ProtocolError('natural acceptance requires actual party change')
        primary=self.party()[self.starter_index()-1]
        if self.config.get('training_level',TRAINING_LEVEL)>=16 and self.config.get('evolution_policy','accept')=='accept'and (primary['level']<16 or primary['species']==self.starter):raise ProtocolError('prepared starter evolution missing')
        self.save();self.write_receipt();self.summary.update(acceptance='Brock path completed and saved; restart acceptance pending',natural=True,forbidden_shortcuts=False)

    def save(self, label=None):
        # Pause is the release of a short B press, and only from an idle gesture.
        # B on the same frame A releases is interact, so the menu never opens.
        # Settle with both buttons up, tap B, then leave the release frame time to land.
        self.send('wait 8', 'press b', 'wait 2')
        self.await_value('root', 'pause', frames=12)
        self.require(root='pause', **{'pause.phase': 'menu'})
        self.pause_option('SAVE');self.send('press a');self.require(**{'pause.phase':'save'})
        self.pause_option('YES');self.send('press a');self.require(root='dialog',**{'pause.lastSave.ok':True})
        self.await_value('dialog.ready',True,frames=300)
        self.capture_presentation('brock-save-dialog'if self.defeated(BROCK)else 'parcel-save-dialog','saved-dialog')
        self.dialog();self.require(root='overworld')
        if self.defeated(BROCK):self.capture_presentation('brock-game-saved','world')
        else:self.checkpoint(label or 'parcel-game-saved')

    def capture_presentation(self,label,kind):
        from tools.harness.brock_capture import qualify,identify
        path=self.frames_dir/(label+'.png')
        if path.exists():raise ProtocolError('Brock capture label already exists in this process: '+label)
        self.checkpoint(label)
        proof=qualify(self.build_evidence,path,self.state,kind)
        proof.update(identify(self.client,self.state,label));proof['path']=path.name
        self.summary.setdefault('presentation_evidence',[]).append(proof)
        atomic_json(self.evidence/'journey-progress.json',self.summary)

    def receipt_state(self):
        return {'starter':self.starter,'zone_id':self.state['zone_id'],'player':{k:self.state['player'][k]for k in ['x','y','facing']},
                'flags':{k:boolean_map(v,k)for k,v in lookup(self.state,'session.flags').items()},
                'inventory':self.inventory(),'party':lookup(self.state,'session.party'),'checkpoint':lookup(self.state,'session.checkpoint')}

    def write_receipt(self):
        identity = self.client.identity
        packet={'schema':1,'kind':'brock-saved','build_id':identity['build_id'],'session_id':identity['session_id'],'state':self.receipt_state()}
        parent = getattr(self, '_parent_session_id', None)
        if isinstance(parent, str) and parent:
            packet['parent_session_id'] = parent
        if self.config.get('segment') == 'brock':
            packet['segment'] = getattr(self, '_stored_segment', self.summary.get('segment'))
            packet['segment_complete'] = bool(getattr(self, '_stored_complete', self.summary.get('route_complete')))
            packet['witnesses'] = self._merged_witnesses()
        from tools.harness.restarting import (
            dev_source_digest, lineage_head_of, pdx_digest, shipped_source_digest, source_hash_of,
        )
        head = lineage_head_of(identity.get('build_id'))
        if head:
            packet['lineage_head'] = head
        evidence = self.build_evidence
        build_path = evidence / 'build.json'
        meta = None
        if build_path.is_file() and not build_path.is_symlink():
            try:
                meta = json.loads(build_path.read_text())
            except (OSError, UnicodeError, ValueError):
                meta = None
        if isinstance(meta, dict):
            sdk = meta.get('sdk_version')
            if isinstance(sdk, str) and sdk and not any(char.isspace() for char in sdk) and len(sdk) <= 32:
                packet['sdk_version'] = sdk
            staged = evidence / 'Source'
            project = meta.get('project')
            try:
                if staged.is_dir() and not staged.is_symlink():
                    packet['source_sha256'] = shipped_source_digest(staged, meta.get('original_pdxinfo'))
                elif isinstance(project, str) and (Path(project) / 'Source').is_dir():
                    packet['source_sha256'] = shipped_source_digest(Path(project) / 'Source')
            except ProtocolError:
                pass
            dev_root = Path(project) / 'Source' if isinstance(project, str) else None
            if dev_root is not None and dev_root.is_dir() and not dev_root.is_symlink():
                dev_hash = dev_source_digest(dev_root)
                if dev_hash:
                    packet['dev_sha256'] = dev_hash
        if 'source_sha256' not in packet:
            source = source_hash_of(identity.get('build_id'))
            if source:
                packet['source_sha256'] = source
        bundle = evidence / 'Harness.pdx'
        if bundle.is_dir() and not bundle.is_symlink():
            try:
                packet['pdx_sha256'] = pdx_digest(bundle, shipped=True)
            except ProtocolError:
                pass
        path=self.evidence/'journey-receipt.json';atomic_json(path,packet)
        self.summary['receipt']={'path':'journey-receipt.json','sha256':hashlib.sha256(path.read_bytes()).hexdigest()}

    def present_title_menu(self):
        # A restarted Simulator is still on the intro movie at the first
        # snapshot. Copyright and the black bars ignore A for 244 frames.
        # A skips the star, and the next A ends the fight. The menu then
        # ignores input for its own short delay.
        # A long save decode plays that movie during boot. The same two
        # presses then open the menu and accept CONTINUE, so the title is
        # already on the continue-info page.
        # Save inspect ignores A. When that inspect outlasts the second
        # press, refresh leaves the screen on the title until another A
        # opens the menu.
        self.send('wait 260', 'press a', 'wait 30', 'press a')
        phase = lookup(self.state, 'title.phase')
        if phase == 'continue-info':
            return
        if phase in ('title', 'preparing'):
            if phase != 'title':
                self.await_value('title.phase', 'title', frames=900)
            self.send('press a')
        self.await_value('title.phase', 'menu', frames=900)
        self.send('wait 30')

    def confirm_saved_continue(self):
        if lookup(self.state, 'title.phase') != 'continue-info':
            options=sequence(lookup(self.state,'title.menu.options'),'title.menu.options')
            if options.count('CONTINUE')!=1:raise ProtocolError('title must expose exactly one real CONTINUE')
            self.select('title.selected',options.index('CONTINUE')+1)
            self.capture_presentation('brock-title-continue-selected','title')
            self.send('press a')
            self.await_value('title.phase', 'continue-info', frames=90)
        # CONTINUE_DELAY is 30 frames. The info page ignores A until then.
        self.send('wait 45', 'press a')
        self.await_value('root', 'overworld', frames=900)

    def continue_saved(self,prior):
        from tools.harness.restarting import current_shipped_game
        identity = dict(self.client.identity)
        evidence = self.build_evidence
        build_path = evidence / 'build.json'
        if build_path.is_file() and not build_path.is_symlink():
            try:
                meta = json.loads(build_path.read_text())
            except (OSError, UnicodeError, ValueError):
                meta = None
            if isinstance(meta, dict):
                meta = dict(meta)
                meta['bundle'] = str(evidence / 'Harness.pdx')
                shipped = current_shipped_game(meta)
                if shipped:
                    identity['shipped_game'] = shipped
        path = prior.get('_receipt_path') if isinstance(prior, dict) else None
        self._parent_session_id = continuation_parent(prior, identity, path)
        self.starter=prior['state'].get('starter')
        if self.starter not in FAMILIES:raise ProtocolError('saved starter identity missing')
        self.dependencies()
        self.present_title_menu()
        if lookup(self.state, 'title.phase') != 'continue-info':
            self.require(root='title',**{'title.phase':'menu'})
        self.confirm_saved_continue()
        actual=self.receipt_state()
        if actual!=prior['state']:
            raise ProtocolError('Continue differs from prior immutable journey receipt: '+', '.join(identity_problems(prior['state'], actual)))
        if self.config.get('segment') == 'brock':
            self._prior_witnesses = prior.get('witnesses') or {}
            self._resume_at = self._resume_index(prior)
            if self._resume_at >= len(PHASE_NAMES):
                self._stored_segment = PHASE_NAMES[-1]
                self._stored_complete = True
                self.summary.update(route_complete=True, segment=PHASE_NAMES[-1], acceptance='Brock saved state continued across actual owned process restart')
                self.write_receipt()
                return
            self.segment_run(new_game=False, booted=True)
            return
        if not all(self.defeated(id)for id in FOREST+[JR,BROCK]):raise ProtocolError('Continue lost source trainer defeat flags')
        self.repeat_trainer(BROCK);self.capture_presentation('brock-continued-no-repeat','world');self.write_receipt();self.summary.update(acceptance='Brock saved state continued across actual owned process restart',natural=True)



    def supplementary(self):
        self.dependencies();case=self.config.get('case');id=self.config.get('trainer_id',BROCK)
        definition=self.source_trainers.get(id)
        if not definition:raise ProtocolError('supplementary source trainer ID required')
        model=self.models[definition['map_id']];event=next(e for e in model.events['objects']if e['id']==id)
        occupied={(e['x'],e['y'])for e in model.events['objects']}
        entry=next(((event['x']+dx,event['y']+dy)for dx,dy in [(0,1),(1,0),(0,-1),(-1,0)]if model.inside((event['x']+dx,event['y']+dy))and not model.collision[event['y']+dy][event['x']+dx]and(event['x']+dx,event['y']+dy)not in occupied),None)
        if entry is None:raise ProtocolError('no source-valid supplementary trainer approach')
        key={'pokered:VIRIDIAN_FOREST':'kanto_viridian_forest','pokered:PEWTER_GYM':'kanto_pewter_gym'}[definition['map_id']]
        options={'intro':'skip','opening':False,'zone':key,'entry':{'x':entry[0],'y':entry[1],'facing':'up'},'player_pokemon':{'species':'squirtle','level':30}}
        if case=='tm-full-retry':
            ids=['potion','superPotion','hyperPotion','maxPotion','fullRestore','revive','maxRevive','antidote','burnHeal','iceHeal','awakening','parlyzHeal','fullHeal','ether','maxEther','elixir','maxElixir','pokeBall','greatBall','ultraBall']
            options['inventory']={'money':3000,'slots':[{'id':item,'quantity':1}for item in ids]}
        elif case=='blackout':options['player_pokemon']={'species':'squirtle','level':1,'hp':1};self.allow_blackout=True
        elif case=='failed-sight':options['zone']='kanto_viridian_forest';options['entry']={'x':25,'y':33,'facing':'up'}
        elif case!='trainer':raise ProtocolError('unknown supplementary source case')
        self.initializing=True
        try:self.reset(**options)
        finally:self.initializing=False
        self.summary.update(natural=False,supplementary=True)
        if case=='failed-sight':
            before=json.loads(json.dumps(self.state['rng']));money=self.inventory()['money'];self.send('wait 60');self.require(root='overworld',**{'event.trainer.phase':'idle'})
            if self.state['rng']!=before or self.inventory()['money']!=money or self.defeated(FOREST[0]):raise ProtocolError('failed sight changed rules/flags/money')
        elif case=='blackout':
            self.face('up');self.send('press a');self.dialog();self.battle('source-blackout',expected='loss');self.drain()
            if self.defeated(BROCK)or self.flag('BADGE_BOULDER')or self.inventory()['money']!=1500:raise ProtocolError('trainer loss changed defeat/reward flags or wrong half-money')
            checkpoint=lookup(self.state,'session.checkpoint');self.require(zone_id=checkpoint['zone_id'],**{'player.x':checkpoint['x'],'player.y':checkpoint['y']})
        else:
            self.interact(source_id=id)
            if not self.defeated(id):raise ProtocolError('actual source trainer victory missing')
            if case=='tm-full-retry':
                if not self.flag('BADGE_BOULDER')or self.flag('EVENT_GOT_TM34')or self.quantity('tm34'):raise ProtocolError('full bag consumed TM eligibility or lost badge')
                money=self.inventory()['money'];battles=len(self.summary['battles']);self.toss_single();self.interact(source_id=BROCK)
                if self.quantity('tm34')!=1 or not self.flag('EVENT_GOT_TM34')or self.inventory()['money']!=money or len(self.summary['battles'])!=battles:raise ProtocolError('TM retry duplicated battle/payout or failed receipt')
            self.repeat_trainer(id)
        self.checkpoint('supplementary-'+case);self.summary['acceptance']='supplementary source case complete; not natural campaign acceptance'

def run(client,scenario,evidence,build_evidence=None,prior_receipt=None,capture_dir=None):
    config=scenario['journey'];journey=BrockJourney(client,evidence,config,build_evidence,capture_dir)
    try:
        if config.get('name')=='brock-natural':journey.natural()
        elif config.get('name')=='brock-continue':journey.continue_saved(prior_receipt)
        elif config.get('name')=='brock-source-supplementary':journey.supplementary()
        else:raise ProtocolError('unsupported bounded Brock journey name')
    except BaseException as error:
        journey.summary.update(ok=False,intro_outcome=journey.summary.get('outcome'),journey_outcome='failed',error=str(error),last_snapshot=journey.state);atomic_json(Path(evidence)/'journey-summary.json',journey.summary);raise
    journey.summary.update(ok=True,intro_outcome=journey.summary.get('outcome'),journey_outcome='complete',last_snapshot=journey.state);atomic_json(Path(evidence)/'journey-summary.json',journey.summary);return journey.summary
