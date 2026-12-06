#!/usr/bin/env python3
"""Rebuild the Hall continue save with the flags a champion has already set.

The published envelope stays the SaveStore format: compact payload JSON and
the FNV-1a checksum over ``schema\\nsequence\\npayload``. This tool sets
flags. It does not hand-edit the pin.

pokered citations, from the scripts this port already follows:

- ``scripts/ViridianMart.asm`` gives Oak's Parcel and sets
  ``EVENT_GOT_OAKS_PARCEL``. ``Source/game/sourceEventHandlers.lua`` hands
  that parcel to Oak and sets ``EVENT_OAK_GOT_PARCEL`` and
  ``EVENT_GOT_POKEDEX``.
- ``scripts/ViridianCity.asm`` shows the sleepy old man before
  ``EVENT_GOT_POKEDEX`` and the awake old man after it. The tutorial gate
  is that same flag (``docs/plans/tutorial-escort/README.md``).
- Daisy gives the Town Map only after the dex
  (``Source/game/fieldItems.lua``).
- A finished save has the eight badges, Brock defeated
  (``TrainerEvents.BROCK`` is ``pokered:PEWTER_GYM:objects:1``), the
  Viridian gym badge from Giovanni, the Cerulean rocket gone, the S.S.
  Ticket, and one fossil. ``tools/tests/postgame_route.py`` treats those
  actors as already gone. ``HallOfFameResetEventsAndSaveScript`` clears the
  indigo range; those false flags stay false.
- ``Source/game/ceruleanStory.lua`` adds ``ssTicket`` in the same
  transaction that sets ``EVENT_GOT_SS_TICKET``. The ticket stays in the
  bag. ``Source/game/fieldItems.lua`` does the same for the Town Map.
  ``EVENT_GOT_DOME_FOSSIL`` is the fossil still in hand: this party has
  no revived fossil Pokémon and ``wFossilItem`` is 0.
- ``VermilionStory.captainReward`` adds ``hm01`` and sets
  ``EVENT_GOT_HM01``. ``Source/data/machineData.lua`` maps that HM to
  Cut and does not list it for Blastoise. ``Source/battle/moves.lua``
  has no ``cut`` factory, so the codec cannot store the move. The bag
  keeps HM01. A known HM move is the same kind of gift: this Blastoise
  knows Surf, so the bag also keeps HM03.
- Oak takes the parcel. ``EVENT_GOT_OAKS_PARCEL`` stays true and the
  bag does not keep ``oaksParcel``.
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tools/tests/fixtures/lane-h-hall-continue-8e72131f.json"

# Appended in this order when they are not already keys.
QUEST_FLAGS = (
    "EVENT_GOT_OAKS_PARCEL",
    "EVENT_OAK_GOT_PARCEL",
    "EVENT_GOT_POKEDEX",
    "EVENT_GOT_TOWN_MAP",
    "TOGGLE_CERULEAN_ROCKET",
    "EVENT_GOT_SS_TICKET",
    "EVENT_MET_BILL",
    "EVENT_MET_BILL_2",
    "EVENT_LEFT_BILLS_HOUSE_AFTER_HELPING",
    "EVENT_GOT_DOME_FOSSIL",
    "EVENT_GOT_HM01",
    "EVENT_BEAT_VIRIDIAN_GYM_GIOVANNI",
    "BADGE_BOULDER",
    "BADGE_CASCADE",
    "BADGE_THUNDER",
    "BADGE_RAINBOW",
    "BADGE_MARSH",
    "BADGE_VOLCANO",
    "BADGE_EARTH",
)
BROCK = "pokered:PEWTER_GYM:objects:1"
# The published party is one Blastoise and the bag was empty. A catch needs
# a ball the marts sell. Twenty is one stack, not a Master Ball.
CATCH_BALL = {"id": "pokeBall", "quantity": 20}
# A set flag that still owns one key item. Oak's parcel is not in this
# list: the flag survives the handoff and the item does not.
KEPT_FLAG_ITEMS = (
    ("EVENT_GOT_SS_TICKET", "ssTicket"),
    ("EVENT_GOT_TOWN_MAP", "townMap"),
    ("EVENT_GOT_DOME_FOSSIL", "domeFossil"),
    ("EVENT_GOT_HM01", "hm01"),
)
# machineData.lua definitions. Cut is HM01. The party move, when one is
# known, requires the same flag and the same unconsumed item.
HM_MOVES = (
    ("cut", "EVENT_GOT_HM01", "hm01"),
    ("fly", "EVENT_GOT_HM02", "hm02"),
    ("surf", "EVENT_GOT_HM03", "hm03"),
    ("strength", "EVENT_GOT_HM04", "hm04"),
    ("flash", "EVENT_GOT_HM05", "hm05"),
)


def fnv(data):
    """SaveStore._checksum. Unsigned low 32 bits match the signed SDK hex."""
    value = 2166136261
    for byte in data:
        value = ((value ^ byte) * 16777619) & 0xffffffff
    return f"{value:08x}"


def bound_checksum(schema, sequence, payload):
    if not isinstance(sequence, str) or not sequence.isdecimal():
        raise ValueError("sequence must be a canonical decimal")
    body = f"{int(schema)}\n{sequence}\n{payload}".encode()
    return fnv(body)


def ensure_one(slots, item_id):
    """Key items are unique. One slot, quantity 1."""
    found = None
    for slot in slots:
        if slot.get("id") == item_id:
            if found is not None:
                raise ValueError("duplicate key item " + item_id)
            found = slot
    if found is None:
        slots.append({"id": item_id, "quantity": 1})
    else:
        found["quantity"] = 1
        if list(found) != ["id", "quantity"]:
            replacement = {"id": item_id, "quantity": 1}
            index = slots.index(found)
            slots[index] = replacement


def kept_items(payload):
    """Flags and known HM moves that still own a bag slot."""
    wanted = []
    flags = payload["questFlags"]
    for flag, item in KEPT_FLAG_ITEMS:
        if flags.get(flag) is True:
            wanted.append(item)
    known = set()
    for mon in payload.get("party", {}).get("members") or []:
        for move in mon.get("moves") or []:
            known.add(move)
    for move, flag, item in HM_MOVES:
        if move in known:
            flags[flag] = True
            wanted.append(item)
    ordered = []
    for item in wanted:
        if item not in ordered:
            ordered.append(item)
    return ordered


def champion_hall_save(raw):
    """Return the envelope bytes with champion story flags set."""
    if isinstance(raw, str):
        raw = raw.encode()
    envelope = json.loads(raw.decode("utf-8"))
    payload = json.loads(envelope["payload"])
    if not isinstance(payload.get("questFlags"), dict):
        raise ValueError("questFlags object required")
    for flag in QUEST_FLAGS:
        payload["questFlags"][flag] = True
    trainers = payload.get("trainerFlags")
    if trainers == [] or trainers is None:
        trainers = {}
    if not isinstance(trainers, dict):
        raise ValueError("trainerFlags object required")
    trainers[BROCK] = True
    payload["trainerFlags"] = trainers
    slots = payload["inventory"]["slots"]
    if not isinstance(slots, list):
        raise ValueError("inventory slots required")
    for slot in slots:
        if slot.get("id") == CATCH_BALL["id"]:
            slot["quantity"] = CATCH_BALL["quantity"]
            break
    else:
        slots.append(dict(CATCH_BALL))
    for item in kept_items(payload):
        ensure_one(slots, item)
    encoded = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
    envelope["payload"] = encoded
    envelope["checksum"] = bound_checksum(envelope["schema"], envelope["sequence"], encoded)
    return json.dumps(envelope, separators=(",", ":"), ensure_ascii=False).encode()


def main():
    FIXTURE.write_bytes(champion_hall_save(FIXTURE.read_bytes()))


if __name__ == "__main__":
    main()
