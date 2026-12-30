"""Visit the early houses the Brock path already stands outside.

Viridian's nickname and school houses are entered after the mart, before
Route 2. Pewter's Nidoran and speech houses are entered after the return
from the forest, before the gym. Cerulean trade is not on this path.
Pallet, Oak's Lab, and Blue's House stay parked: this module adds no
Pallet door and no Pallet coordinate.

The dialog snapshot has no page text. Each talk records the authored
fragment and requires event.audio_gaps to show the cry, or no cry when
the line has none. The host test checks the fragment against the
authored page. Nothing here launches the Simulator.
"""
import hashlib
import json
from pathlib import Path

from tools.harness.journeys import lookup
from tools.harness.parcel_journey import Geometry, ProtocolError, REVISION, sequence

PARKED = frozenset({
    "pokered:PALLET_TOWN",
    "pokered:OAKS_LAB",
    "pokered:BLUES_HOUSE",
})

# Fragments are the rendered page. # in the source is the POKé glyph.
VISITS = (
    {
        "city": "pokered:VIRIDIAN_CITY",
        "zone": "pokered:VIRIDIAN_NICKNAME_HOUSE",
        "map": "VIRIDIAN_NICKNAME_HOUSE",
        "file": "data/zRemainder/ViridianNicknameHouse.json",
        "talks": (
            ("pokered:VIRIDIAN_NICKNAME_HOUSE:objects:1", "Coming up with", None),
            ("pokered:VIRIDIAN_NICKNAME_HOUSE:objects:2", "My Daddy loves", None),
            ("pokered:VIRIDIAN_NICKNAME_HOUSE:objects:3", "SPEARY: Tetweet!", "spearow"),
            ("pokered:VIRIDIAN_NICKNAME_HOUSE:objects:4", "Name: SPEARY", None),
        ),
    },
    {
        "city": "pokered:VIRIDIAN_CITY",
        "zone": "pokered:VIRIDIAN_SCHOOL_HOUSE",
        "map": "VIRIDIAN_SCHOOL_HOUSE",
        "file": "data/zRemainder/ViridianSchoolHouse.json",
        "talks": (
            ("pokered:VIRIDIAN_SCHOOL_HOUSE:objects:1", "Whew! I'm trying", None),
            ("pokered:VIRIDIAN_SCHOOL_HOUSE:objects:2", "blackboard", None),
        ),
    },
    {
        "city": "pokered:PEWTER_CITY",
        "zone": "pokered:PEWTER_NIDORAN_HOUSE",
        "map": "PEWTER_NIDORAN_HOUSE",
        "file": "data/zRemainder/PewterNidoranHouse.json",
        "talks": (
            ("pokered:PEWTER_NIDORAN_HOUSE:objects:1", "NIDORAN: Bowbow!", "nidoranM"),
            ("pokered:PEWTER_NIDORAN_HOUSE:objects:2", "NIDORAN sit!", None),
            ("pokered:PEWTER_NIDORAN_HOUSE:objects:3", "Our POKéMON's an", None),
        ),
    },
    {
        "city": "pokered:PEWTER_CITY",
        "zone": "pokered:PEWTER_SPEECH_HOUSE",
        "map": "PEWTER_SPEECH_HOUSE",
        "file": "data/zRemainder/PewterSpeechHouse.json",
        "talks": (
            ("pokered:PEWTER_SPEECH_HOUSE:objects:1", "POKéMON learn new", None),
            ("pokered:PEWTER_SPEECH_HOUSE:objects:2", "POKéMON become", None),
        ),
    },
)


def geometry_from_source(data, blocked=None):
    """Pad a house the way the Pewter importer pads a source map."""
    blocked = blocked or {}
    zone = data.get("id")
    if data.get("source_revision") != REVISION or zone not in {house["zone"] for house in VISITS}:
        raise ProtocolError("not an early house map: " + str(zone))
    width, height = data["dimensions"]["cells"]
    runtime_width = max(13, width)
    pad = (runtime_width - width) // 2
    if len(data["collision"]) != height or len(data["tile_ids"]) != height:
        raise ProtocolError("early house dimensions mismatch")
    collision = [[1] * runtime_width for _ in range(height)]
    grass = [[False] * runtime_width for _ in range(height)]
    feet = [[None] * runtime_width for _ in range(height)]
    for y in range(height):
        if len(data["collision"][y]) != width or len(data["tile_ids"][y]) != width:
            raise ProtocolError("early house row mismatch")
        for x, identity in enumerate(data["tile_ids"][y]):
            if type(identity) is not int or not 1 <= identity <= len(data["grids"]):
                raise ProtocolError("invalid early house tile reference")
            terrain = data["grids"][identity - 1]["terrain"]
            value = data["collision"][y][x]
            if type(value) is not int or value != int(not terrain["land_passable"]):
                raise ProtocolError("early house collision disagreement")
            cell = str(y * runtime_width + x + pad + 1)
            collision[y][x + pad] = 1 if cell in blocked else value
            grass[y][x + pad] = terrain["grass"]
            feet[y][x + pad] = terrain["foot_tile"]
    events = {
        kind: [dict(event, x=event["x"] + pad) for event in entries]
        for kind, entries in data["events"].items()
    }
    model = Geometry(
        zone, collision, grass, feet,
        data["directional_rules"]["ledges"],
        data["directional_rules"]["forbidden_tile_pairs"],
        events,
    )
    model.source_data = data
    model.padding = pad
    model.counter_feet = tuple(data["tileset"]["counter_tiles"])
    return model


def attach_house_models(journey):
    missing = [house for house in VISITS if house["zone"] not in journey.models]
    if not missing:
        return
    build = Path(journey.build_evidence)
    manifest = json.loads((build / "source-manifest.json").read_text(encoding="utf-8"))
    for house in missing:
        relative = house["file"]
        path = build / "Source" / relative
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != manifest.get(relative):
            raise ProtocolError("compiled source data hash mismatch: " + relative)
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("id") != house["zone"] or data.get("source_map_constant") != house["map"]:
            raise ProtocolError("early house identity mismatch: " + house["zone"])
        journey.models[house["zone"]] = geometry_from_source(data)


def _target(journey, source_id):
    source = next((event for event in journey.model().events["objects"] if event["id"] == source_id), None)
    if source is None:
        raise ProtocolError("unknown early house object: " + source_id)
    for npc in sequence(journey.state.get("npcs", []), "npcs"):
        if npc.get("source_event_id") == source_id:
            return npc["x"], npc["y"]
    return source["x"], source["y"]


def talk(journey, source_id, fragment, cry):
    """Enter the dialog, then require the cry gap the authored line names."""
    zone = journey.state["zone_id"]
    opened = False
    for _ in range(journey.config.get("max_steps", 1000)):
        if journey.state.get("root") == "dialog":
            opened = True
            break
        journey.require(root="overworld", overworld="explore", **{"player.settled": True})
        if journey.state.get("zone_id") != zone:
            raise ProtocolError("house talk left " + zone)
        approaches = journey.model().approaches(_target(journey, source_id))
        point = journey.position()
        if point not in approaches:
            route = journey.model().path(point, set(approaches), journey.occupied())
            journey.step(route[0])
            continue
        direction = approaches[point]
        if lookup(journey.state, "player.facing") != direction:
            journey.send("press " + direction, "wait 9")
            continue
        journey.send("press a")
        if journey.state.get("root") == "overworld":
            journey.send("wait 12")
        if journey.state.get("root") != "dialog":
            journey.send("wait 3")
        if journey.state.get("root") == "dialog":
            opened = True
            break
        raise ProtocolError("house talk did not open a dialog for " + source_id)
    if not opened:
        raise ProtocolError("house talk could not reach " + source_id)
    if lookup(journey.state, "event.id") != source_id:
        raise ProtocolError("house dialog is not " + source_id)
    # Snapshot dialog is active/line/instance/ready. It has no page text.
    journey.dialog()
    gaps = lookup(journey.state, "event.audio_gaps")
    if not isinstance(gaps, list):
        raise ProtocolError("house cry check needs event.audio_gaps for " + source_id)
    species = [row.get("species") for row in gaps if isinstance(row, dict) and row.get("cue") == "cry"]
    if cry is None and species:
        raise ProtocolError("house talk cried unexpectedly: " + source_id)
    if cry is not None and cry not in species:
        raise ProtocolError("house cry %s missing for %s" % (cry, source_id))
    journey.summary.setdefault("early_houses", []).append({
        "id": source_id,
        "text": fragment,
        "cry": cry,
        "audio_gaps": species,
    })


def visit_early_houses(journey, city_id):
    """Use the city door, talk, check the cry, and leave. No new Pallet walk."""
    if city_id in PARKED:
        raise ProtocolError("early house visit does not add a Pallet walk")
    houses = [house for house in VISITS if house["city"] == city_id]
    if not houses:
        raise ProtocolError("no early house visit for " + str(city_id))
    if journey.state.get("zone_id") != city_id:
        raise ProtocolError("early house visit starts in the city, not " + str(journey.state.get("zone_id")))
    attach_house_models(journey)
    for house in houses:
        journey.warp(house["zone"])
        journey.require(zone_id=house["zone"])
        for source_id, fragment, cry in house["talks"]:
            talk(journey, source_id, fragment, cry)
        journey.warp(city_id)
        journey.require(zone_id=city_id)
        journey.checkpoint("early-house-" + house["map"].lower().replace("_", "-"))
