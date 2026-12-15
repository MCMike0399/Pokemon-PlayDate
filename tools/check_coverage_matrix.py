"""Validate the coverage matrix. --release prints a lane punch list and fails while any finding remains."""
import argparse,hashlib,json,re,sys
from pathlib import Path
sys.dont_write_bytecode=True

def showdown_move_id(key):
    root = Path(__file__).resolve().parents[1]
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    from tools.inventory.mechanics_showdown import showdown_move_id as _move_id
    return _move_id(key)
FACETS=('campaign_path','regional_fidelity','full_mechanics')
IMPLEMENTATIONS={'indexed','partial','integrated','not_applicable'}
VERIFICATIONS={'unreviewed','unrun','source_only','host','sdk_scoped','native_scoped','accepted_milestone'}

def evidence_bytes_match(project, proof):
    if 'historical_source_commit' in proof:
        return True
    path = Path(project) / proof['path']
    if not path.is_file():
        return False
    return hashlib.sha256(path.read_bytes()).hexdigest() == proof.get('sha256')

PROSE_SUFFIXES = frozenset({'.md', '.markdown', '.txt', '.rst'})

def registered_test_path(test_id):
    parts = str(test_id).split('.')
    if len(parts) < 3:
        return None
    return '.'.join(parts[:-2]).replace('.', '/') + '.py'

def registered_test(project, test_id, rel):
    expected = registered_test_path(test_id)
    if expected is None or Path(rel).as_posix() != expected:
        return False
    path = Path(project) / 'tools/test_classes.json'
    try:
        tests = json.loads(path.read_text()).get('tests') or {}
    except (OSError, json.JSONDecodeError):
        return False
    return test_id in tests

def behavioral_covers(proof, project):
    """Covers close a facet only from a hashed behavioral artifact.

    A registered test id may name its covers beside the test file. Any other
    artifact has to be a JSON evidence file that itself holds the covers.
    Prose, and covers that exist only on the matrix record, do not qualify.
    """
    if project is None:
        return []
    rel = Path(str(proof.get('path') or ''))
    if rel.suffix.lower() in PROSE_SUFFIXES:
        return []
    if not evidence_bytes_match(project, proof):
        return []
    test_id = proof.get('test_id')
    if isinstance(test_id, str) and registered_test(project, test_id, rel):
        covers = proof.get('covers')
        return covers if isinstance(covers, list) else []
    if rel.suffix.lower() != '.json':
        return []
    try:
        body = json.loads((Path(project) / rel).read_text())
    except (OSError, json.JSONDecodeError):
        return []
    covers = body.get('covers') if isinstance(body, dict) else None
    return covers if isinstance(covers, list) else []

def proof_qualifies(proof, row, facet_name, facet, project=None):
    covers = behavioral_covers(proof, project)
    if not isinstance(covers, list):
        return False
    inventory = row.get('inventory_ids') or []
    for cover in covers:
        if not isinstance(cover, dict):
            continue
        named = cover.get('inventory_ids')
        if cover.get('row') != row['id'] or cover.get('behavior') != facet_name:
            continue
        if cover.get('implementation') != facet.get('implementation'):
            continue
        if isinstance(named, list) and named == inventory:
            return True
    return False

SPECIES_FRAGMENT = Path('docs/validation/pokedex-evidence/fragment.json')

def load_species_fragment(project):
    if project is None:
        return None
    path = Path(project) / SPECIES_FRAGMENT
    if not path.is_file():
        return None
    return json.loads(path.read_text())

def evidence_root_for(project, matrix, evidence_root):
    """Injected matrices do not read the working tree's fragments.

    The committed matrix is the real release. Any other matrix reads a fragment
    only from --evidence-root.
    """
    if evidence_root is not None:
        return Path(evidence_root)
    real = Path(project) / 'docs/validation/coverage-current.json'
    try:
        if Path(matrix).resolve() == real.resolve():
            return Path(project)
    except OSError:
        return None
    return None

def species_method_ids(root, proof):
    path = Path(root) / proof['path']
    if not path.is_file():
        return None
    methods = json.loads(path.read_text()).get('game')
    if not isinstance(methods, list):
        return None
    return sorted({item for item in methods if isinstance(item, str) and item})

def _append_evidence(facet, evidence_ids):
    for evidence_id in evidence_ids:
        if evidence_id not in facet['evidence']:
            facet['evidence'].append(evidence_id)

def load_coverage_routing(project):
    path = Path(project) / 'docs/plans/lane-manifest.json'
    if not path.is_file():
        return {}
    routing = json.loads(path.read_text()).get('coverage_routing') or {}
    if routing and routing.get('schema') != 1:
        raise ValueError('coverage_routing schema is not 1')
    return routing

def unknown_fragment_findings(data, fragment):
    rows = {row['id']: row for row in data.get('rows') or []}
    found = []
    seen = set()

    def note(row_id, facet_name):
        if not row_id or not facet_name:
            return
        key = (row_id, facet_name)
        if key in seen:
            return
        row = rows.get(row_id)
        if row is not None and facet_name in row:
            return
        seen.add(key)
        found.append(finding(
            'W0-3c', 'structural_assert', '%s %s' % (row_id, facet_name),
            'Fragment names an unknown facet.',
        ))

    patch = fragment.get('system_update') or {}
    if patch.get('id'):
        note(patch['id'], 'campaign_path')
    for update in fragment.get('row_updates') or []:
        note(update.get('id'), update.get('facet') or 'campaign_path')
    for item in fragment.get('pending_species_proofs') or []:
        note(item.get('id'), item.get('facet'))
    return found

def apply_species_fragment(data, fragment, project, evidence_root=None):
    """Merge a dex evidence fragment. Campaign notes and the evidence catalog only. promote stays false."""
    root = evidence_root or project
    routing = load_coverage_routing(project)
    owner = (routing.get('kind_owner') or {}).get('species') or 'M1-DEX-EVIDENCE'
    if fragment.get('lane') not in {owner, 'M1-DEX', 'M1-DEX-EVIDENCE'}:
        raise ValueError('species fragment lane must be the dex evidence lane')
    patch = fragment.get('system_update') or {}
    if patch.get('promote') is not False:
        raise ValueError('species evidence must not promote acceptance')
    pending = fragment.get('pending_species_proofs') or []
    for item in pending:
        if item.get('promote') is not False:
            raise ValueError('pending species proof %s must not promote' % item.get('id'))
        if item.get('facet') not in ('regional_fidelity', 'full_mechanics'):
            raise ValueError('pending species proof %s facet is not regional_fidelity or full_mechanics' % item.get('id'))
    data = json.loads(json.dumps(data))
    evidence = fragment.get('evidence') or {}
    data.setdefault('evidence', {}).update(evidence)
    by_id = {row['id']: row for row in data['rows']}
    for update in fragment.get('row_updates') or []:
        if update.get('facet') != 'campaign_path':
            raise ValueError('species fragment updates campaign_path only')
        row = by_id.get(update['id'])
        if row is None or update.get('facet') not in row:
            continue
        if row.get('kind') != 'species':
            raise ValueError('species fragment row is not a species: %s' % update['id'])
        facet = row['campaign_path']
        _append_evidence(facet, update.get('evidence_add') or [])
        facet['notes'] = update['notes']
        for evidence_id in update.get('evidence_add') or []:
            proof = evidence.get(evidence_id)
            if not proof:
                continue
            named = species_method_ids(root, proof)
            if named:
                row['inventory_ids'] = named
    system = by_id.get(patch.get('id')) if patch else None
    if system is not None and 'campaign_path' in system:
        facet = system['campaign_path']
        _append_evidence(facet, patch.get('evidence_add') or [])
        facet['notes'] = patch['notes']
    return data

def validate(data,project,check_current=True):
 project=Path(project);sys.path.insert(0,str(project))
 from tools.harness.run import fingerprint
 from tools.verify_moves.parse_lua import read_moves,read_table
 assert data['schema_version']==1
 if check_current:assert fingerprint(project)==data['snapshot']['source_sha256'],'matrix stale: Source fingerprint differs; regenerate/review, never relabel evidence'
 assert data['schedule']['layers_independent']is True and data['schedule']['all_grind_rows_retained']is True
 allowed_row={'id','kind','title','owner','dependencies','due_milestone','source','campaign_path','regional_fidelity','full_mechanics','notes','staged','capabilities','inventory_ids'}
 rows=data['rows'];assert all(set(row)<=allowed_row for row in rows),'unknown row field'
 ids={r['id']for r in rows};assert len(ids)==len(rows),'duplicate row id'
 for row in rows:
  assert row['owner']in data['owners'],'unknown owner'
  assert set(row['due_milestone'])==set(FACETS)
  assert all(m in data['milestones']for m in row['due_milestone'].values()),'unknown due milestone'
  assert set(row['dependencies'])<=ids,'missing dependency'
  if 'inventory_ids' in row:
   named=row['inventory_ids']
   assert isinstance(named,list) and named==sorted(set(named)) and all(isinstance(item,str) and item for item in named),'inventory_ids'
  if row['kind']=='map_slot':
   assert 'inventory_ids' in row,'map slot has no inventory ids'
  for key in FACETS:
   f=row[key];assert set(f)=={'implementation','verification','evidence','notes'},'facet shape'
   assert f['implementation']in IMPLEMENTATIONS and f['verification']in VERIFICATIONS,'facet state'
   assert f['evidence']and set(f['evidence'])<=set(data['evidence']),'unknown evidence'
   if f['verification']=='accepted_milestone':
    assert row['id']in data.get('accepted_milestone_rows',[]),'no explicit current milestone acceptance'
    assert all(data['evidence'][e]['kind']not in('historical','private_verified','source','production')for e in f['evidence']),'private/source/history cannot qualify main milestone'
    assert any(proof_qualifies(data['evidence'][e],row,key,f,project)for e in f['evidence']),'acceptance evidence does not name the row, behavior, implementation, and inventory ids'
 # Dependencies are acceptance requirements, not bidirectional map connections.
 done=set();active=set();by={r['id']:r for r in rows}
 def visit(id):
  assert id not in active,'dependency cycle'
  if id in done:return
  active.add(id)
  for dep in by[id]['dependencies']:visit(dep)
  active.remove(id);done.add(id)
 for id in ids:visit(id)
 for id,proof in data['evidence'].items():
  path=Path(proof['path']);assert not path.is_absolute()and'..'not in path.parts,'unsafe evidence path'
  actual=project/path;assert actual.is_file(),'missing evidence file: '+id
  assert re.fullmatch(r'[0-9a-f]{64}',proof['sha256']),'invalid evidence hash: '+id
  if 'historical_source_commit' in proof:
   # Frozen declarations describe their old candidate, not each later Source tree.
   assert path.parts[0]=='Source' and proof['kind']in('production','source') and re.fullmatch(r'[0-9a-f]{40}',proof['historical_source_commit']),'invalid historical declaration'
  else:
   assert hashlib.sha256(actual.read_bytes()).hexdigest()==proof['sha256'],'evidence file changed: '+id
 inventory=json.loads((project/'tools/references/kanto-inventory.json').read_text())
 assert {r['source']['constant']for r in rows if r['kind']=='map_slot'}=={m['constant']for m in inventory['maps']},'map inventory differs'
 assert {r['title']for r in rows if r['kind']=='audio_source'}=={m['path']for m in inventory['audio_files']},'audio inventory differs'
 moves=read_moves(project/'Source/battle/moves.lua')
 runtime_moves=set(re.findall(r'^moveData\.(\w+)\s*=\s*Move\{', (project/'Source/data/fieldMoveBattleData.lua').read_text(),re.M))
 assert not set(moves)&runtime_moves,'duplicate runtime move'
 assert {r['source']['canonical_key']for r in rows if r['kind']=='move'}==set(moves)|runtime_moves,'move inventory differs'
 items=set(read_table(project/'Source/data/items.lua','ItemData')['definitions'])
 items.update(re.findall(r'^ItemData\.definitions\.(\w+)\s*=\s*\{',(project/'Source/data/lightBall.lua').read_text(),re.M))
 pickup_items=set(re.findall(r'^ItemData\.definitions\.(\w+)\s*=\s*\{',(project/'Source/data/pickupData.lua').read_text(),re.M))
 assert not set(items)&pickup_items,'duplicate Pickup item'
 assert {r['source']['canonical_key']for r in rows if r['kind']=='item'}==set(items)|pickup_items,'item inventory differs'
 for key in ('protect', 'solarBeam', 'skullBash', 'bide'):
  assert by['move:' + key]['full_mechanics']['implementation'] == 'integrated', 'stale false-missing handler claim'
 assert data['snapshot']['source_sha256']!=data['staged_source_snapshots'][0]['source_sha256'],'current/historical snapshots conflated'
 return {'ok':True,'rows':len(rows),'map_slots':len(inventory['maps']),'audio_sources':len(inventory['audio_files']),'moves':len(moves)+len(runtime_moves),'generated_moves':len(moves),'runtime_moves':len(runtime_moves),'items':len(items)+len(pickup_items),'pickup_items':len(pickup_items)}

LANE_ORDER = (
    'W0-0', 'W0-1', 'W0-2', 'W0-3a', 'W0-3b', 'W0-3c', 'W0-4a', 'W0-4b', 'W0-4c', 'W0-5', 'W0-6', 'W0-7',
    'M1-SAVE-A', 'M1-SAVE-B', 'M1-BATRULE', 'M1-MOVE-DATA', 'M1-ITEM', 'M1-HELD', 'M1-MOVE-BEHAVIOR', 'M1-ABILITY',
    'M1-BATUI', 'M1-PARTY-A', 'M1-BAG', 'M1-PC-DEX-UI', 'M1-DEX-EVIDENCE', 'M1-FRONT', 'M1-LEAGUE', 'M1-HALL', 'M1-AUD-DATA', 'M1-AUD-CUES',
    'M1-RESIDENCY', 'M1-HARNESS', 'M1-JOURNEY',
    'M2-A', 'M2-A0', 'M2-A1', 'M2-A2', 'M2-A3', 'M2-A4',
    'M2-B', 'M2-B-SILPH', 'M2-B-SAFFRON', 'M2-C1', 'M2-C2', 'M2-C3', 'M2-D1', 'M2-D2', 'M2-E', 'M2-F1',
    'M2-F2', 'M2-F2-CORNER', 'M2-F2-SERVICES', 'M2-F3', 'M2-G',
    'M3-MEAS', 'M3-LAT-1', 'M3-LAT-2', 'M3-LAT-3', 'M3-DEV', 'M3-SOAK',
    'M4-FREEZE', 'M4-NAT', 'M4-DEVICE', 'M4-REG', 'M5',
)
PLAN_LANES = frozenset(LANE_ORDER)
CHECK_ORDER = (
    'missing_inventory', 'unresolved_dependency', 'reachable_unimplemented', 'unexplained_exclusion',
    'missing_acceptance', 'stale_acceptance', 'structural_assert', 'unassigned_deficiency', 'open_defect',
)
OPEN_VERDICTS = frozenset({'unimplemented', 'partial', 'wrong'})
DATA_DIFFS = ('power:', 'accuracy:', 'pp:', 'type:', 'category:', 'priority:', 'critStage:', 'drain:', 'recoil:', 'multihit:')
DISQUALIFIED_EVIDENCE = frozenset({'historical', 'private_verified', 'source', 'production'})
CLAIMED_VERIFICATION = frozenset({'sdk_scoped', 'native_scoped', 'host', 'accepted_milestone'})
LEAGUE_MAPS = frozenset({
    'AGATHAS_ROOM', 'BRUNOS_ROOM', 'CHAMPIONS_ROOM', 'HALL_OF_FAME', 'INDIGO_PLATEAU', 'INDIGO_PLATEAU_LOBBY',
    'LANCES_ROOM', 'LORELEIS_ROOM',
})
POSTGAME_MAPS = frozenset({'CERULEAN_CAVE_1F', 'CERULEAN_CAVE_2F', 'CERULEAN_CAVE_B1F', 'NAME_RATERS_HOUSE'})
SURF_MAPS = frozenset({'ROUTE_19', 'ROUTE_20', 'ROUTE_21'})
LATE_MAPS = frozenset({'ROUTE_22', 'ROUTE_22_GATE', 'ROUTE_23', 'VIRIDIAN_GYM'})
SAFFRON_MAPS = frozenset({'FIGHTING_DOJO', 'COPYCATS_HOUSE_1F', 'COPYCATS_HOUSE_2F', 'MR_PSYCHICS_HOUSE', 'ROUTE_16_FLY_HOUSE'})
SYSTEM_LANES = {
    'system:harness': 'M1-HARNESS',
    'system:source-art': 'M4-REG',
    'system:world-authority': 'M1-RESIDENCY',
    'system:party-domain': 'M1-PARTY-A',
    'system:battle-owner': 'M1-BATRULE',
    'system:save-continue': 'M1-SAVE-A',
    'system:safe-newgame-recovery': 'M1-SAVE-B',
    'system:current-reward-correctness': 'M1-BATRULE',
    'system:natural-all3-freeze': 'M4-NAT',
    'system:original-progression': 'M2-A0',
    'system:pokedex-availability': 'M1-PC-DEX-UI',
    'system:npc-trades': 'M2-F1',
    'system:hm-cut': 'M2-A0',
    'system:hm-flash': 'M2-A0',
    'system:hm-fly': 'M2-B-SAFFRON',
    'system:hm-surf-strength': 'M2-C1',
    'system:fishing-cycling-safari': 'M2-A0',
    'system:puzzles-key-blockers': 'M2-B-SILPH',
    'system:gyms-obedience': 'M2-A0',
    'system:league-credits': 'M1-LEAGUE',
    'system:postgame-legends': 'M2-E',
    'system:naming': 'M1-FRONT',
    'system:options': 'M1-FRONT',
    'system:audio': 'M1-AUD-DATA',
    'system:balance': 'M4-FREEZE',
    'system:resource': 'M1-RESIDENCY',
    'system:device': 'M3-DEV',
    'system:release': 'M4-REG',
}
def finding(lane, code, subject, detail):
    return {'lane': lane, 'code': code, 'subject': subject, 'detail': detail}


A1_EXACT = frozenset({'PALLET_TOWN', 'BLUES_HOUSE', 'OAKS_LAB', 'ROUTE_1', 'ROUTE_2', 'ROUTE_3', 'ROUTE_4'})
A1_PREFIX = ('REDS_HOUSE_', 'VIRIDIAN_', 'PEWTER_', 'MUSEUM_', 'MT_MOON_')
A2_EXACT = frozenset({
    'BIKE_SHOP', 'BILLS_HOUSE', 'POKEMON_FAN_CLUB', 'ROUTE_5', 'ROUTE_6', 'ROUTE_11', 'ROUTE_24', 'ROUTE_25',
    'UNDERGROUND_PATH_NORTH_SOUTH', 'UNDERGROUND_PATH_ROUTE_5', 'UNDERGROUND_PATH_ROUTE_6', 'UNDERGROUND_PATH_ROUTE_6_COPY',
})
A2_PREFIX = ('CERULEAN_', 'VERMILION_', 'SS_ANNE_', 'DIGLETTS_CAVE', 'ROUTE_5_', 'ROUTE_6_', 'ROUTE_11_')
A3_EXACT = frozenset({
    'MR_FUJIS_HOUSE', 'CELADON_CHIEF_HOUSE', 'CELADON_CITY', 'CELADON_GYM', 'CELADON_POKECENTER',
    'ROUTE_7', 'ROUTE_8', 'ROUTE_9', 'ROUTE_10',
})
A3_PREFIX = (
    'ROCK_TUNNEL_', 'LAVENDER_', 'POKEMON_TOWER_', 'ROCKET_HIDEOUT_', 'ROUTE_7_', 'ROUTE_8_', 'ROUTE_9_', 'ROUTE_10_',
    'UNDERGROUND_PATH_ROUTE_7', 'UNDERGROUND_PATH_ROUTE_8', 'UNDERGROUND_PATH_WEST_EAST',
)
A4_EXACT = frozenset({'WARDENS_HOUSE'})
A4_PREFIX = ('FUCHSIA_', 'SAFARI_ZONE_', 'ROUTE_12', 'ROUTE_13', 'ROUTE_14', 'ROUTE_15', 'ROUTE_16', 'ROUTE_17', 'ROUTE_18')

def _prefixed(name, prefixes):
    return any(name.startswith(prefix) for prefix in prefixes)

def map_lane(name):
    if name in LEAGUE_MAPS:
        return 'M1-LEAGUE'
    if name in POSTGAME_MAPS:
        return 'M2-E'
    if name in SURF_MAPS or name.startswith('SEAFOAM_ISLANDS'):
        return 'M2-C1'
    if name.startswith('CINNABAR_') or name.startswith('POKEMON_MANSION'):
        return 'M2-C2'
    if name == 'POWER_PLANT':
        return 'M2-C3'
    if name.startswith('VICTORY_ROAD') or name in LATE_MAPS:
        return 'M2-D1'
    if name.startswith('SILPH_CO'):
        return 'M2-B-SILPH'
    if name.startswith('SAFFRON_') or name in SAFFRON_MAPS:
        return 'M2-B-SAFFRON'
    if name in {'GAME_CORNER', 'GAME_CORNER_PRIZE_ROOM'}:
        return 'M2-F2-CORNER'
    if name.startswith('CELADON_MART') or name.startswith('CELADON_MANSION') or name in {'CELADON_DINER', 'CELADON_HOTEL'}:
        return 'M2-F2-SERVICES'
    if name == 'DAYCARE':
        return 'M2-F1'
    if name in A1_EXACT or _prefixed(name, A1_PREFIX):
        return 'M2-A1'
    if name in A2_EXACT or _prefixed(name, A2_PREFIX):
        return 'M2-A2'
    if name in A3_EXACT or _prefixed(name, A3_PREFIX):
        return 'M2-A3'
    if name in A4_EXACT or _prefixed(name, A4_PREFIX):
        return 'M2-A4'
    return 'M2-A0'


def entry_lane(entry):
    if entry.get('map') == 'DAYCARE' or (entry.get('category') == 'gift' and entry.get('kind') == 'npc_trade'):
        return 'M2-F1'
    if entry.get('category') == 'gift':
        return 'M2-F3'
    return map_lane(entry.get('map') or '')


def row_lane(row, routing=None):
    routing = routing or {}
    kind_owner = routing.get('kind_owner') or {}
    system_owner = routing.get('system_owner') or {}
    kind = row['kind']
    if kind == 'system' and row['id'] in system_owner:
        return system_owner[row['id']]
    if kind in kind_owner:
        return kind_owner[kind]
    if kind == 'map_slot':
        return map_lane(row['source']['constant'])
    if kind == 'move':
        return 'M1-MOVE-BEHAVIOR'
    if kind == 'item':
        return 'M1-ITEM'
    if kind == 'ability':
        return 'M1-ABILITY'
    if kind == 'held_native':
        return 'M1-HELD'
    if kind == 'species':
        return 'M1-DEX-EVIDENCE'
    if kind == 'audio_source':
        return 'M1-AUD-DATA'
    if kind == 'system':
        return SYSTEM_LANES.get(row['id'], 'W0-3c')
    return 'W0-3c'


def slot_class(name):
    if name.startswith('UNUSED'):
        return 'unused'
    if name.endswith('_COPY'):
        return 'copy'
    if name in {'TRADE_CENTER', 'COLOSSEUM'}:
        return 'cable'
    return 'playable'


def exclusion_reason(entry):
    name = entry.get('map') or ''
    kind = entry.get('kind') or ''
    if name.startswith('UNUSED') or name.endswith('_COPY'):
        return 'The map is an unused or copy slot.'
    if name in {'TRADE_CENTER', 'COLOSSEUM'} or kind in {'cable_club', 'link_receptionist'}:
        return 'Cable Club is a recorded release exclusion.'
    if kind == 'unused_card_key_table':
        return 'The card-key coordinate table is unused.'
    return None


def mechanics_lane(entry):
    kind = entry['kind']
    if kind == 'ability':
        return 'M1-ABILITY'
    if kind == 'held_item':
        return 'M1-HELD'
    if kind == 'item':
        return 'M1-ITEM'
    status = entry.get('status') or {}
    diffs = status.get('diffs') or []
    uncovered = status.get('uncovered_callbacks') or []
    behavioral = uncovered or status.get('support_gap') or any(not diff.startswith(DATA_DIFFS) for diff in diffs) or not diffs
    return 'M1-MOVE-BEHAVIOR' if behavioral else 'M1-MOVE-DATA'


def source_fingerprint(project):
    project = Path(project)
    sys.path.insert(0, str(project))
    from tools.harness.run import fingerprint
    return fingerprint(project)


def dependency_findings(rows, routing=None):
    by = {row['id']: row for row in rows}
    found = []
    for row in rows:
        for dep in row['dependencies']:
            if dep not in by:
                found.append(finding(row_lane(row, routing), 'unresolved_dependency', row['id'], f'Dependency {dep} is not a coverage row.'))
    color = {}

    def walk(row_id):
        color[row_id] = 1
        for dep in by[row_id]['dependencies']:
            if dep not in by:
                continue
            if color.get(dep) == 1:
                found.append(finding(row_lane(by[row_id], routing), 'unresolved_dependency', row_id, f'Dependency {dep} is part of a cycle.'))
            elif dep not in color:
                walk(dep)
        color[row_id] = 2

    for row_id in by:
        if row_id not in color:
            walk(row_id)
    return found


def parse_open_defects(text):
    defects = []
    in_open = False
    for line in text.splitlines():
        if line.startswith('## Open defects'):
            in_open = True
            continue
        if in_open and line.startswith('## '):
            break
        if not in_open or not line.startswith('|'):
            continue
        cells = [cell.strip() for cell in line.strip().strip('|').split('|')]
        if len(cells) < 6 or cells[0] in {'Id', '---'} or cells[0].startswith('---'):
            continue
        defects.append({'id': cells[0], 'owner': cells[1], 'check': cells[2], 'evidence': cells[5]})
    return defects


def plan_lane(owner, recognize=None):
    if owner in PLAN_LANES:
        return owner
    matches = [lane for lane in (recognize or []) if lane.startswith(owner) and len(lane) > len(owner)]
    if len(matches) == 1:
        return matches[0]
    if owner == 'M3-LAT':
        return 'M3-MEAS'
    return None


def crosswalk_from_register(register_text, recognize=None):
    rows = []
    for defect in parse_open_defects(register_text or ''):
        rows.append({
            'id': defect['id'],
            'lane': plan_lane(defect['owner'], recognize),
            'register_owner': defect['owner'],
            'summary': defect['check'],
            'evidence': defect['evidence'],
        })
    return rows


def defect_findings(register_text, recognize=None):
    if not register_text:
        return [finding('unassigned', 'unassigned_deficiency', 'defect-register', 'The W0-2 defect register is missing.')]
    found = []
    for row in crosswalk_from_register(register_text, recognize):
        if not row['lane']:
            found.append(finding('unassigned', 'unassigned_deficiency', row['id'], f'Register owner {row["register_owner"]} is not a plan lane.'))
            continue
        note = row['summary']
        if row['register_owner'] != row['lane']:
            note = f'{note} Register owner {row["register_owner"]} is linked to {row["lane"]}.'
        found.append(finding(row['lane'], 'open_defect', row['id'], f'{note} Evidence is {row["evidence"]}.'))
    return found


def coverage_keys(rows):
    keys = {'move': set(), 'item': set(), 'ability': set(), 'held_item': set()}
    maps = {}
    for row in rows:
        if row['kind'] == 'move':
            keys['move'].add(showdown_move_id(row['source']['canonical_key']))
        elif row['kind'] == 'item':
            keys['item'].add(row['source']['canonical_key'])
        elif row['kind'] == 'ability':
            keys['ability'].add(row['id'].split(':', 1)[1])
        elif row['kind'] == 'held_native':
            keys['held_item'].add(row['source'].get('canonical_key'))
        elif row['kind'] == 'map_slot':
            maps[row['source']['constant']] = row
    return keys, maps, {row['id'] for row in rows}


def _mechanics_rows(rows):
    found = {}
    for row in rows:
        kind = row['kind']
        if kind == 'move':
            found[('move', showdown_move_id(row['source']['canonical_key']))] = row
        elif kind == 'item':
            found[('item', row['source']['canonical_key'])] = row
        elif kind == 'ability':
            found[('ability', row['id'].split(':', 1)[1])] = row
        elif kind == 'held_native':
            found[('held_item', row['source'].get('canonical_key'))] = row
    return found


def covered_inventory(rows):
    found = {}
    for row in rows or []:
        for ident in row.get('inventory_ids') or []:
            found.setdefault(ident, row)
    return found


def facet_accepted(data, project, row, facet_name):
    facet = row.get(facet_name) or {}
    if facet.get('verification') != 'accepted_milestone':
        return False
    if row.get('id') not in set(data.get('accepted_milestone_rows') or []):
        return False
    evidence = data.get('evidence') or {}
    for evidence_id in facet.get('evidence') or []:
        proof = evidence.get(evidence_id)
        if not isinstance(proof, dict) or proof.get('kind') in DISQUALIFIED_EVIDENCE:
            continue
        if not evidence_bytes_match(project, proof):
            continue
        if proof_qualifies(proof, row, facet_name, facet, project):
            return True
    return False


def _world_gap(entry, row, data, project, lane, missing_detail):
    if exclusion_reason(entry):
        return None
    if row is None:
        return finding(lane, 'missing_inventory', entry['id'], missing_detail)
    if data is not None and facet_accepted(data, project, row, 'full_mechanics'):
        return None
    verification = (row.get('full_mechanics') or {}).get('verification') or 'unreviewed'
    return finding(
        lane, 'missing_acceptance', entry['id'],
        f"Covered by {row['id']}. full_mechanics verification is {verification}.",
    )


def world_findings(world, maps, rows=None, data=None, project=None):
    covered = covered_inventory(rows)
    found = []
    for item in world.get('unmatched_bindings') or []:
        found.append(finding('W0-3c', 'unresolved_dependency', item.get('id', 'unmatched'), 'A SourceEvents binding has no world inventory entry.'))
    seen = set()
    for entry in world['entries']:
        if entry['category'] != 'map':
            continue
        seen.add(entry['map'])
        gap = _world_gap(entry, covered.get(entry['id']), data, project, entry_lane(entry), 'The world map has no coverage row.')
        if gap:
            found.append(gap)
    for name in sorted(set(maps) - seen):
        found.append(finding(map_lane(name), 'missing_inventory', f'map:{name}', 'The coverage map has no world inventory entry.'))
    for entry in world['entries']:
        if entry['category'] == 'map':
            continue
        detail = f"{entry['category']} {entry['kind']} on {entry.get('map')} has no coverage row."
        gap = _world_gap(entry, covered.get(entry['id']), data, project, entry_lane(entry), detail)
        if gap:
            found.append(gap)
    return found


def _behavioral_claim(row, data, project):
    verification = row['full_mechanics']['verification']
    if verification == 'accepted_milestone':
        return data is not None and facet_accepted(data, project, row, 'full_mechanics')
    return verification in CLAIMED_VERIFICATION


def mechanics_findings(entries, keys, rows=None, data=None, project=None):
    found = []
    indexed = _mechanics_rows(rows or [])
    present = {kind: set() for kind in keys}
    for entry in entries:
        kind = entry['kind']
        key = entry['key']
        joined = showdown_move_id(key) if kind == 'move' else key
        if kind not in keys:
            found.append(finding('W0-3c', 'missing_inventory', f'{kind}:{key}', f'Mechanics kind {kind} has no coverage rows.'))
            continue
        present[kind].add(joined)
        lane = mechanics_lane(entry)
        if joined not in keys[kind]:
            found.append(finding(lane, 'missing_inventory', f'{kind}:{key}', 'The mechanics entry has no coverage row.'))
        verdict = (entry.get('status') or {}).get('verdict')
        if entry.get('reachable') and verdict in OPEN_VERDICTS:
            name = entry.get('name') or key
            found.append(finding(lane, 'reachable_unimplemented', f'{kind}:{key}', f'Reachable {name} verdict is {verdict}.'))
        proof = indexed.get((kind, joined))
        if entry.get('reachable') and proof is not None and not _behavioral_claim(proof, data, project):
            name = entry.get('name') or key
            verification = proof['full_mechanics']['verification']
            found.append(finding(
                lane, 'missing_acceptance', f'{kind}:{key}',
                f'Reachable {name} has no behavioral evidence. full_mechanics verification is {verification}.',
            ))
    for kind, have in keys.items():
        for key in sorted(have - present[kind]):
            lane = {'move': 'M1-MOVE-BEHAVIOR', 'item': 'M1-ITEM', 'ability': 'M1-ABILITY', 'held_item': 'M1-HELD'}[kind]
            found.append(finding(lane, 'missing_inventory', f'{kind}:{key}', 'The coverage row has no mechanics inventory entry.'))
    return found


def matrix_release_findings(data, project, routing=None):
    if routing is None:
        routing = load_coverage_routing(project)
    found = []
    rows = data['rows']
    try:
        digest = source_fingerprint(project)
    except Exception as error:
        found.append(finding('W0-3c', 'stale_acceptance', 'snapshot', f'Source fingerprint could not be read. {error}'))
        digest = None
    if digest is not None and data['snapshot']['source_sha256'] != digest:
        found.append(finding('W0-3c', 'stale_acceptance', 'snapshot', 'The matrix source fingerprint does not match this Source tree.'))
    found.extend(dependency_findings(rows, routing))
    stale_ids = set()
    for evidence_id, proof in data['evidence'].items():
        if 'historical_source_commit' in proof:
            continue
        if not evidence_bytes_match(project, proof):
            stale_ids.add(evidence_id)
    accepted_rows = set(data.get('accepted_milestone_rows') or [])
    for row in rows:
        lane = row_lane(row, routing)
        for facet_name in FACETS:
            facet = row[facet_name]
            cited_stale = [evidence_id for evidence_id in facet['evidence'] if evidence_id in stale_ids]
            if cited_stale:
                found.append(finding(
                    lane, 'stale_acceptance', f"{row['id']} {facet_name}",
                    'Evidence ' + ', '.join(cited_stale) + ' is missing or its bytes no longer match the recorded hash.',
                ))
            notes = (facet.get('notes') or '').strip()
            if facet['implementation'] == 'not_applicable' and not notes:
                found.append(finding(lane, 'unexplained_exclusion', f"{row['id']} {facet_name}", 'not_applicable has no exclusion note.'))
            needs = facet['implementation'] == 'integrated' or facet['verification'] in CLAIMED_VERIFICATION
            if not needs:
                continue
            if facet_accepted(data, project, row, facet_name):
                continue
            if facet['verification'] != 'accepted_milestone':
                found.append(finding(
                    lane, 'missing_acceptance', f"{row['id']} {facet_name}",
                    f"{facet_name} verification is {facet['verification']} on {facet['implementation']} implementation.",
                ))
                continue
            if row['id'] not in accepted_rows:
                found.append(finding(lane, 'stale_acceptance', f"{row['id']} {facet_name}", 'accepted_milestone is not listed in accepted_milestone_rows.'))
            elif not cited_stale:
                proofs = [data['evidence'].get(evidence_id) for evidence_id in facet['evidence']]
                disqualified = next((
                    (evidence_id, proof) for evidence_id, proof in zip(facet['evidence'], proofs)
                    if isinstance(proof, dict) and proof.get('kind') in DISQUALIFIED_EVIDENCE
                ), None)
                if disqualified:
                    evidence_id, proof = disqualified
                    found.append(finding(lane, 'stale_acceptance', f"{row['id']} {facet_name}", f'Evidence {evidence_id} kind {proof["kind"]} cannot qualify a release milestone.'))
                else:
                    found.append(finding(
                        lane, 'stale_acceptance', f"{row['id']} {facet_name}",
                        'Acceptance evidence does not name this row, behavior, implementation, and inventory ids.',
                    ))
            found.append(finding(
                lane, 'missing_acceptance', f"{row['id']} {facet_name}",
                f"{facet_name} verification is {facet['verification']} on {facet['implementation']} implementation.",
            ))
        if row['kind'] != 'map_slot':
            continue
        name = row['source']['constant']
        kind = slot_class(name)
        campaign = row['campaign_path']
        if kind == 'playable' and campaign['implementation'] not in {'integrated', 'not_applicable'}:
            found.append(finding(lane, 'reachable_unimplemented', row['id'], f"Playable map campaign implementation is {campaign['implementation']}."))
        elif kind != 'playable':
            note = (campaign.get('notes') or '').strip()
            if not (campaign['implementation'] == 'not_applicable' and note):
                label = {'copy': 'Copy slot', 'unused': 'Unused slot', 'cable': 'Cable Club'}[kind]
                found.append(finding(lane, 'unexplained_exclusion', row['id'], f'{label} has campaign implementation {campaign["implementation"]} without an exclusion note.'))
    return found


def collect_release(data, project, world, mechanics, register_text):
    routing = load_coverage_routing(project)
    keys, maps, row_ids = coverage_keys(data['rows'])
    found = matrix_release_findings(data, project, routing)
    if world is None:
        found.append(finding('W0-3c', 'missing_inventory', 'inventory-world', 'World inventory file is missing.'))
    else:
        found.extend(world_findings(world, maps, data['rows'], data, project))
    if mechanics is None:
        found.append(finding('W0-3c', 'missing_inventory', 'inventory-mechanics', 'Mechanics inventory file is missing.'))
    else:
        found.extend(mechanics_findings(mechanics['entries'], keys, data['rows'], data, project))
    found.extend(defect_findings(register_text, routing.get('recognize_lanes')))
    order = {lane: index for index, lane in enumerate(LANE_ORDER)}
    found.sort(key=lambda item: (order.get(item['lane'], len(order)), item['code'], item['subject']))
    return found


def render(found):
    lines = ['# Coverage release punch list', '']
    if not found:
        lines.append('Release passes. Findings: 0.')
        lines.append('')
        return '\n'.join(lines)
    lines.append(f'Release fails. Findings: {len(found)}.')
    lines.append('')
    lines.append('## Totals by check')
    lines.append('')
    lines.append('| Check | Findings |')
    lines.append('| --- | ---: |')
    by_code = {}
    for item in found:
        by_code[item['code']] = by_code.get(item['code'], 0) + 1
    for code in CHECK_ORDER:
        lines.append(f'| {code} | {by_code.get(code, 0)} |')
    lines.append('')
    lines.append('## Totals by lane')
    lines.append('')
    lines.append('| Lane | Findings |')
    lines.append('| --- | ---: |')
    by_lane = {}
    for item in found:
        by_lane[item['lane']] = by_lane.get(item['lane'], 0) + 1
    lane_names = [lane for lane in LANE_ORDER if lane in by_lane]
    if 'unassigned' in by_lane:
        lane_names.append('unassigned')
    for lane in lane_names:
        lines.append(f'| {lane} | {by_lane[lane]} |')
    lines.append('')
    current = None
    for item in found:
        if item['lane'] != current:
            if current is not None:
                lines.append('')
            current = item['lane']
            lines.append(f'## {current}')
            lines.append('')
        lines.append(f"- `{item['code']}` `{item['subject']}`. {item['detail']}")
    lines.append('')
    return '\n'.join(lines)


def publish_crosswalk(path, rows):
    text = path.read_text()
    line = '  "defect_crosswalk": ' + json.dumps(rows, separators=(', ', ': ')) + ',\n'
    marker = '  "defect_crosswalk": '
    if marker in text:
        pieces = []
        for existing in text.splitlines(keepends=True):
            pieces.append(line if existing.startswith(marker) else existing)
        path.write_text(''.join(pieces))
        return
    needle = '  "schema_version": 1,\n'
    if needle not in text:
        raise SystemExit('matrix has no schema_version line')
    path.write_text(text.replace(needle, needle + line, 1))


def load_optional(path):
    if path is None or not path.is_file():
        return None
    return json.loads(path.read_text())


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project', type=Path, required=True)
    parser.add_argument('--matrix', type=Path, required=True)
    parser.add_argument('--release', action='store_true')
    parser.add_argument('--world', type=Path)
    parser.add_argument('--mechanics', type=Path)
    parser.add_argument('--defect-register', type=Path)
    parser.add_argument('--evidence-root', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args(argv)
    register_path = args.defect_register or (args.project / 'docs/validation/defect-register.md')
    register_text = register_path.read_text() if register_path.is_file() else None
    if args.write:
        publish_crosswalk(args.matrix, crosswalk_from_register(register_text or '', load_coverage_routing(args.project).get('recognize_lanes')))
    data = json.loads(args.matrix.read_text())
    evidence_root = evidence_root_for(args.project, args.matrix, args.evidence_root)
    fragment = load_species_fragment(evidence_root)
    fragment_gaps = []
    if fragment is not None:
        fragment_gaps = unknown_fragment_findings(data, fragment)
        data = apply_species_fragment(data, fragment, args.project, evidence_root)
    if not args.release:
        print(json.dumps(validate(data, args.project)))
        return 0
    structural = None
    try:
        validate(data, args.project)
    except AssertionError as error:
        message = str(error)
        if not message.startswith(('evidence file changed:', 'acceptance evidence does not name')):
            structural = message
    world_path = args.world or (args.project / 'docs/validation/inventory-world.json')
    mechanics_path = args.mechanics or (args.project / 'docs/validation/inventory-mechanics.json')
    found = collect_release(data, args.project, load_optional(world_path), load_optional(mechanics_path), register_text)
    if structural:
        found.append(finding('W0-3c', 'structural_assert', 'validate', structural))
    if fragment_gaps:
        found.extend(fragment_gaps)
    if structural or fragment_gaps:
        lane_order = {lane: index for index, lane in enumerate(LANE_ORDER)}
        found.sort(key=lambda item: (lane_order.get(item['lane'], len(lane_order)), item['code'], item['subject']))
    text = render(found)
    if args.write:
        (args.project / 'docs/validation/coverage-current.md').write_text(text)
    sys.stdout.write(text)
    return 1 if found else 0


if __name__ == '__main__':
    sys.exit(main())

