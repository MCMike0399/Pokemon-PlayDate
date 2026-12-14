"""Validate the coverage matrix. --release prints a lane punch list and fails while any finding remains."""
import argparse,hashlib,json,re,sys
from pathlib import Path
sys.dont_write_bytecode=True
FACETS=('campaign_path','regional_fidelity','full_mechanics')
IMPLEMENTATIONS={'indexed','partial','integrated','not_applicable'}
VERIFICATIONS={'unreviewed','unrun','source_only','host','sdk_scoped','native_scoped','accepted_milestone'}

def validate(data,project,check_current=True):
 project=Path(project);sys.path.insert(0,str(project))
 from tools.harness.run import fingerprint
 from tools.verify_moves.parse_lua import read_moves,read_table
 assert data['schema_version']==1
 if check_current:assert fingerprint(project)==data['snapshot']['source_sha256'],'matrix stale: Source fingerprint differs; regenerate/review, never relabel evidence'
 assert data['schedule']['layers_independent']is True and data['schedule']['all_grind_rows_retained']is True
 allowed_row={'id','kind','title','owner','dependencies','due_milestone','source','campaign_path','regional_fidelity','full_mechanics','notes','staged','capabilities'}
 rows=data['rows'];assert all(set(row)<=allowed_row for row in rows),'unknown row field'
 ids={r['id']for r in rows};assert len(ids)==len(rows),'duplicate row id'
 for row in rows:
  assert row['owner']in data['owners'],'unknown owner'
  assert set(row['due_milestone'])==set(FACETS)
  assert all(m in data['milestones']for m in row['due_milestone'].values()),'unknown due milestone'
  assert set(row['dependencies'])<=ids,'missing dependency'
  for key in FACETS:
   f=row[key];assert set(f)=={'implementation','verification','evidence','notes'},'facet shape'
   assert f['implementation']in IMPLEMENTATIONS and f['verification']in VERIFICATIONS,'facet state'
   assert f['evidence']and set(f['evidence'])<=set(data['evidence']),'unknown evidence'
   if f['verification']=='accepted_milestone':
    assert row['id']in data.get('accepted_milestone_rows',[]),'no explicit current milestone acceptance'
    assert all(data['evidence'][e]['kind']not in('historical','private_verified','source','production')for e in f['evidence']),'private/source/history cannot qualify main milestone'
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
 for key in('protect','solarBeam','skullBash','bide'):
  row=by['move:'+key];assert row['full_mechanics']['implementation']=='integrated'and row['full_mechanics']['verification']=='sdk_scoped','stale false-missing handler claim'
 assert by['move:mirrorMove']['full_mechanics']['verification']=='source_only'
 assert data['snapshot']['source_sha256']!=data['staged_source_snapshots'][0]['source_sha256'],'current/historical snapshots conflated'
 return {'ok':True,'rows':len(rows),'map_slots':len(inventory['maps']),'audio_sources':len(inventory['audio_files']),'moves':len(moves)+len(runtime_moves),'generated_moves':len(moves),'runtime_moves':len(runtime_moves),'items':len(items)+len(pickup_items),'pickup_items':len(pickup_items),'no_completion_claim':True}

LANE_ORDER = (
    'W0-0', 'W0-1', 'W0-2', 'W0-3a', 'W0-3b', 'W0-3c', 'W0-4a', 'W0-4b', 'W0-4c', 'W0-5', 'W0-6', 'W0-7',
    'M1-SAVE-A', 'M1-SAVE-B', 'M1-BATRULE', 'M1-MOVE-DATA', 'M1-ITEM', 'M1-HELD', 'M1-MOVE-BEHAVIOR', 'M1-ABILITY',
    'M1-BATUI', 'M1-PARTY-A', 'M1-BAG', 'M1-PC-DEX', 'M1-FRONT', 'M1-LEAGUE', 'M1-HALL', 'M1-AUD-DATA', 'M1-AUD-CUES',
    'M1-RESIDENCY', 'M1-HARNESS',
    'M2-A', 'M2-B', 'M2-C1', 'M2-C2', 'M2-C3', 'M2-D1', 'M2-D2', 'M2-E', 'M2-F1', 'M2-F2', 'M2-F3', 'M2-G',
    'M3-MEAS', 'M3-LAT-1', 'M3-LAT-2', 'M3-LAT-3', 'M3-DEV', 'M3-SOAK',
    'M4-FREEZE', 'M4-NAT', 'M4-DEVICE', 'M4-REG', 'M5',
)
PLAN_LANES = frozenset(LANE_ORDER)
OWNER_ALIASES = {'M3-LAT': 'M3-MEAS'}
CHECK_ORDER = (
    'missing_inventory', 'unresolved_dependency', 'reachable_unimplemented', 'unexplained_exclusion',
    'missing_acceptance', 'stale_acceptance', 'unassigned_deficiency', 'open_defect',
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
CELADON_SERVICE_MAPS = frozenset({'GAME_CORNER', 'GAME_CORNER_PRIZE_ROOM', 'CELADON_DINER', 'CELADON_HOTEL'})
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
    'system:original-progression': 'M2-A',
    'system:pokedex-availability': 'M1-PC-DEX',
    'system:npc-trades': 'M2-F1',
    'system:hm-cut': 'M2-A',
    'system:hm-flash': 'M2-A',
    'system:hm-fly': 'M2-B',
    'system:hm-surf-strength': 'M2-C1',
    'system:fishing-cycling-safari': 'M2-A',
    'system:puzzles-key-blockers': 'M2-B',
    'system:gyms-obedience': 'M2-A',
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
DEFECT_CROSSWALK = [
    {'id': 'route8-shift-cancel', 'lane': 'M1-BATUI', 'register_owner': 'M1-BATUI', 'summary': 'Cancel during a forced shift clears shiftSeen and calls updateShiftMenu.', 'evidence': 'Source/battle/battleScene.lua:199'},
    {'id': 'name-rater-rename', 'lane': 'M1-FRONT', 'register_owner': 'M1-FRONT', 'summary': 'Name Rater asks how about it and then renames without the answer step, so the nickname is not written.', 'evidence': 'Source/game/namingState.lua:347'},
    {'id': 'credits-hishida', 'lane': 'M1-HALL', 'register_owner': 'M1-HALL', 'summary': 'TATSUYA HISHIDA renders in column 9, past the screen.', 'evidence': 'Source/game/creditsDraw.lua:371'},
    {'id': 'hall-slide', 'lane': 'M1-HALL', 'register_owner': 'M1-HALL', 'summary': 'The Hall slide subtracts 256 when a 56px sprite straddles the screen edge.', 'evidence': 'Source/game/endgameStory.lua:337'},
    {'id': 'lorelei-1337', 'lane': 'M1-SAVE-A', 'register_owner': 'M1-SAVE-A', 'summary': 'Continue refused save sequence 1337 after Lorelei left the actor at (6, 2).', 'evidence': 'save sha256 e5d213ac71d7ce9ad42bc4b5990f1e60adbcde2d837ad6c2468a5042ba578396'},
    {'id': 'cerulean-door-inflate', 'lane': 'M1-RESIDENCY', 'register_owner': 'M1-RESIDENCY', 'summary': 'The Cerulean City door into CERULEAN_CAVE_1F failed inflate because memory ran out.', 'evidence': 'pokered:CERULEAN_CITY:warps:7'},
    {'id': 'oak-pc', 'lane': 'M1-PC-DEX', 'register_owner': 'M1-PC-DEX', 'summary': "PROF.OAK'S PC still reports that the service is not available.", 'evidence': 'Source/game/pcState.lua:59'},
    {'id': 'guard-spec-dire-hit', 'lane': 'M1-ITEM', 'register_owner': 'M1-ITEM', 'summary': 'Guard Spec and Dire Hit stay unsupported, and Celadon Mart 5F sells both.', 'evidence': 'Source/battle/battle.lua:2250'},
    {'id': 'item-effects-unsupported', 'lane': 'M1-ITEM', 'register_owner': 'M1-ITEM', 'summary': '94 of 125 item definitions set effect to unsupported.', 'evidence': 'Source/data/items.lua'},
    {'id': 'kanto-provenance', 'lane': 'W0-4c', 'register_owner': 'W0-4c', 'summary': 'Five Kanto provenance hashes differ from the qualified manifest.', 'evidence': 'tools/generate_region_registrations.py:110'},
    {'id': 'device-latency-2026-11-08', 'lane': 'M3-MEAS', 'register_owner': 'M3-LAT', 'summary': 'The 2026-11-08 hardware build missed the title, save, and door limits. The register groups those phases as M3-LAT, and the plan measurement owner is M3-MEAS.', 'evidence': 'docs/validation/progress.md:1797'},
    {'id': 'catalog-memory-247d60a9', 'lane': 'M1-HARNESS', 'register_owner': 'M1-HARNESS', 'summary': 'The contracts command died after battle-rewards-v1 on commit 247d60a9.', 'evidence': 'docs/validation/lane-k-inherited-reds.md:7'},
    {'id': 'mewtwo-catch-diagnostic', 'lane': 'M2-E', 'register_owner': 'M2-E', 'summary': 'A Master Ball catch did not reach a save because the ended-phase kind did not match.', 'evidence': 'commit a968d48f'},
]


def finding(lane, code, subject, detail):
    return {'lane': lane, 'code': code, 'subject': subject, 'detail': detail}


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
    if name.startswith('SAFFRON_') or name.startswith('SILPH_CO') or name in SAFFRON_MAPS:
        return 'M2-B'
    if name.startswith('CELADON_MART') or name.startswith('CELADON_MANSION') or name in CELADON_SERVICE_MAPS:
        return 'M2-F2'
    if name == 'DAYCARE':
        return 'M2-F1'
    return 'M2-A'


def entry_lane(entry):
    if entry.get('map') == 'DAYCARE' or (entry.get('category') == 'gift' and entry.get('kind') == 'npc_trade'):
        return 'M2-F1'
    if entry.get('category') == 'gift':
        return 'M2-F3'
    if entry.get('category') == 'hidden_coin':
        return 'M2-F2'
    return map_lane(entry.get('map') or '')


def row_lane(row):
    kind = row['kind']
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
        return 'M1-PC-DEX'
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


def dependency_findings(rows):
    by = {row['id']: row for row in rows}
    found = []
    for row in rows:
        for dep in row['dependencies']:
            if dep not in by:
                found.append(finding(row_lane(row), 'unresolved_dependency', row['id'], f'Dependency {dep} is not a coverage row.'))
    color = {}

    def walk(row_id):
        color[row_id] = 1
        for dep in by[row_id]['dependencies']:
            if dep not in by:
                continue
            if color.get(dep) == 1:
                found.append(finding(row_lane(by[row_id]), 'unresolved_dependency', row_id, f'Dependency {dep} is part of a cycle.'))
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


def defect_findings(data, register_text):
    found = []
    published = data.get('defect_crosswalk')
    if published != DEFECT_CROSSWALK:
        found.append(finding('unassigned', 'unassigned_deficiency', 'defect_crosswalk', 'The matrix defect crosswalk does not match the W0-2 register link.'))
    linked = {row['id']: row for row in DEFECT_CROSSWALK}
    if register_text is not None:
        for defect in parse_open_defects(register_text):
            if defect['id'] in linked:
                continue
            owner = OWNER_ALIASES.get(defect['owner'], defect['owner'])
            if owner not in PLAN_LANES:
                found.append(finding('unassigned', 'unassigned_deficiency', defect['id'], f'Register owner {defect["owner"]} is not a plan lane.'))
                continue
            linked[defect['id']] = {
                'id': defect['id'], 'lane': owner, 'register_owner': defect['owner'],
                'summary': defect['check'], 'evidence': defect['evidence'],
            }
    for row in linked.values():
        if row['lane'] not in PLAN_LANES:
            found.append(finding('unassigned', 'unassigned_deficiency', row['id'], f'Lane {row["lane"]} is not a plan lane.'))
            continue
        owner = row['register_owner']
        note = row['summary']
        if owner != row['lane']:
            note = f'{note} Register owner {owner} is linked to {row["lane"]}.'
        found.append(finding(row['lane'], 'open_defect', row['id'], f'{note} Evidence is {row["evidence"]}.'))
    return found


def coverage_keys(rows):
    keys = {'move': set(), 'item': set(), 'ability': set(), 'held_item': set()}
    maps = {}
    for row in rows:
        if row['kind'] == 'move':
            keys['move'].add(row['source']['canonical_key'])
        elif row['kind'] == 'item':
            keys['item'].add(row['source']['canonical_key'])
        elif row['kind'] == 'ability':
            keys['ability'].add(row['id'].split(':', 1)[1])
        elif row['kind'] == 'held_native':
            keys['held_item'].add(row['source'].get('canonical_key'))
        elif row['kind'] == 'map_slot':
            maps[row['source']['constant']] = row
    return keys, maps


def world_findings(world, maps):
    found = []
    for item in world.get('unmatched_bindings') or []:
        found.append(finding('W0-3c', 'unresolved_dependency', item.get('id', 'unmatched'), 'A SourceEvents binding has no world inventory entry.'))
    seen = set()
    for entry in world['entries']:
        if entry['category'] != 'map':
            continue
        seen.add(entry['map'])
        if entry['map'] in maps or exclusion_reason(entry):
            continue
        found.append(finding(entry_lane(entry), 'missing_inventory', entry['id'], 'The world map has no coverage row.'))
    for name in sorted(set(maps) - seen):
        found.append(finding(map_lane(name), 'missing_inventory', f'map:{name}', 'The coverage map has no world inventory entry.'))
    for entry in world['entries']:
        if entry['category'] == 'map' or exclusion_reason(entry):
            continue
        found.append(finding(
            entry_lane(entry), 'missing_inventory', entry['id'],
            f"{entry['category']} {entry['kind']} on {entry.get('map')} has no coverage row.",
        ))
    return found


def mechanics_findings(entries, keys):
    found = []
    present = {kind: set() for kind in keys}
    for entry in entries:
        kind = entry['kind']
        key = entry['key']
        if kind not in keys:
            found.append(finding('W0-3c', 'missing_inventory', f'{kind}:{key}', f'Mechanics kind {kind} has no coverage rows.'))
            continue
        present[kind].add(key)
        lane = mechanics_lane(entry)
        if key not in keys[kind]:
            found.append(finding(lane, 'missing_inventory', f'{kind}:{key}', 'The mechanics entry has no coverage row.'))
        verdict = (entry.get('status') or {}).get('verdict')
        if entry.get('reachable') and verdict in OPEN_VERDICTS:
            name = entry.get('name') or key
            found.append(finding(lane, 'reachable_unimplemented', f'{kind}:{key}', f'Reachable {name} verdict is {verdict}.'))
    for kind, have in keys.items():
        for key in sorted(have - present[kind]):
            lane = {'move': 'M1-MOVE-BEHAVIOR', 'item': 'M1-ITEM', 'ability': 'M1-ABILITY', 'held_item': 'M1-HELD'}[kind]
            found.append(finding(lane, 'missing_inventory', f'{kind}:{key}', 'The coverage row has no mechanics inventory entry.'))
    return found


def matrix_release_findings(data, project):
    found = []
    rows = data['rows']
    try:
        digest = source_fingerprint(project)
    except Exception as error:
        found.append(finding('W0-3c', 'stale_acceptance', 'snapshot', f'Source fingerprint could not be read. {error}'))
        digest = None
    if digest is not None and data['snapshot']['source_sha256'] != digest:
        found.append(finding('W0-3c', 'stale_acceptance', 'snapshot', 'The matrix source fingerprint does not match this Source tree.'))
    found.extend(dependency_findings(rows))
    for evidence_id, proof in data['evidence'].items():
        if 'historical_source_commit' in proof:
            continue
        path = project / proof['path']
        if (not path.is_file()) or hashlib.sha256(path.read_bytes()).hexdigest() != proof['sha256']:
            found.append(finding('W0-3c', 'stale_acceptance', evidence_id, 'Acceptance evidence is missing or its bytes no longer match the recorded hash.'))
    for row in rows:
        lane = row_lane(row)
        for facet_name in FACETS:
            facet = row[facet_name]
            notes = (facet.get('notes') or '').strip()
            if facet['implementation'] == 'not_applicable' and not notes:
                found.append(finding(lane, 'unexplained_exclusion', f"{row['id']} {facet_name}", 'not_applicable has no exclusion note.'))
            needs = facet['implementation'] == 'integrated' or facet['verification'] in CLAIMED_VERIFICATION
            if not needs:
                continue
            if facet['verification'] != 'accepted_milestone':
                found.append(finding(
                    lane, 'missing_acceptance', f"{row['id']} {facet_name}",
                    f"{facet_name} verification is {facet['verification']} on {facet['implementation']} implementation.",
                ))
                continue
            if row['id'] not in set(data.get('accepted_milestone_rows') or []):
                found.append(finding(lane, 'stale_acceptance', f"{row['id']} {facet_name}", 'accepted_milestone is not listed in accepted_milestone_rows.'))
            for evidence_id in facet['evidence']:
                proof = data['evidence'][evidence_id]
                if proof['kind'] in DISQUALIFIED_EVIDENCE:
                    found.append(finding(lane, 'stale_acceptance', f"{row['id']} {facet_name}", f'Evidence {evidence_id} kind {proof["kind"]} cannot qualify a release milestone.'))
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
    keys, maps = coverage_keys(data['rows'])
    found = matrix_release_findings(data, project)
    if world is None:
        found.append(finding('W0-3c', 'missing_inventory', 'inventory-world', 'World inventory file is missing.'))
    else:
        found.extend(world_findings(world, maps))
    if mechanics is None:
        found.append(finding('W0-3c', 'missing_inventory', 'inventory-mechanics', 'Mechanics inventory file is missing.'))
    else:
        found.extend(mechanics_findings(mechanics['entries'], keys))
    found.extend(defect_findings(data, register_text))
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


def publish_crosswalk(path):
    text = path.read_text()
    line = '  "defect_crosswalk": ' + json.dumps(DEFECT_CROSSWALK, separators=(', ', ': ')) + ',\n'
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
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args(argv)
    if args.write:
        publish_crosswalk(args.matrix)
    data = json.loads(args.matrix.read_text())
    if not args.release:
        print(json.dumps(validate(data, args.project)))
        return 0
    world_path = args.world or (args.project / 'docs/validation/inventory-world.json')
    mechanics_path = args.mechanics or (args.project / 'docs/validation/inventory-mechanics.json')
    register_path = args.defect_register or (args.project / 'docs/validation/defect-register.md')
    register_text = register_path.read_text() if register_path.is_file() else None
    found = collect_release(data, args.project, load_optional(world_path), load_optional(mechanics_path), register_text)
    text = render(found)
    if args.write:
        (args.project / 'docs/validation/coverage-current.md').write_text(text)
    sys.stdout.write(text)
    return 1 if found else 0


if __name__ == '__main__':
    sys.exit(main())

