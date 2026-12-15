"""Resolve pinned Showdown gen5 move, ability, and item tables.

The pin is pokemon-showdown 9b136a8c8cdb860a8ab96fa063f906604e352547.
Gen5 is the base table plus the gen8, gen7, gen6, and gen5 mods, in that
order. A later field replaces an earlier one. A later `undefined` drops it.
"""
import hashlib
import json
import re
import urllib.request
from pathlib import Path

REV = "9b136a8c8cdb860a8ab96fa063f906604e352547"
ROOT = Path(__file__).resolve().parents[2]

MOVE_KEYS = (
    "ps_data_moves.ts",
    "ps_data_mods_gen8_moves.ts",
    "ps_data_mods_gen7_moves.ts",
    "ps_data_mods_gen6_moves.ts",
    "ps_data_mods_gen5_moves.ts",
)
ABILITY_KEYS = (
    "ps_data_abilities.ts",
    "ps_data_mods_gen8_abilities.ts",
    "ps_data_mods_gen7_abilities.ts",
    "ps_data_mods_gen6_abilities.ts",
    "ps_data_mods_gen5_abilities.ts",
)
ITEM_FILES = (
    "ps_data_items.ts",
    "ps_data_mods_gen8_items.ts",
    "ps_data_mods_gen7_items.ts",
    "ps_data_mods_gen6_items.ts",
    "ps_data_mods_gen5_items.ts",
)


class SourceError(ValueError):
    pass


def _pins(path):
    data = json.loads(path.read_text())
    files = data["files"]
    return files


def ability_pins():
    return _pins(ROOT / "tools/references/early-abilities-sources.json")


def item_pins():
    return _pins(ROOT / "tools/references/traits-sources.json")


def load_text(cache, key, spec, fetch):
    dest = Path(cache) / key
    if dest.is_file():
        raw = dest.read_bytes()
    elif fetch:
        try:
            with urllib.request.urlopen(spec["url"], timeout=60) as response:
                raw = response.read()
        except OSError as error:
            raise SourceError(f"fetch failed {key}: {error}") from error
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(raw)
    else:
        raise SourceError(f"missing pinned input {dest}; pass --fetch")
    digest = hashlib.sha256(raw).hexdigest()
    if digest != spec["sha256"]:
        raise SourceError(f"checksum mismatch {key}")
    return raw.decode()


def _scan_string(text, index, quote):
    i = index + 1
    n = len(text)
    while i < n:
        char = text[i]
        if char == "\\":
            i += 2
            continue
        if char == quote:
            return i + 1
        i += 1
    raise SourceError("unterminated string")


def _scan_object(text, open_index):
    if text[open_index] != "{":
        raise SourceError("expected object")
    i = open_index + 1
    n = len(text)
    depth = 1
    while i < n and depth:
        char = text[i]
        if char == "/" and i + 1 < n and text[i + 1] == "/":
            newline = text.find("\n", i)
            i = n if newline < 0 else newline
            continue
        if char == "/" and i + 1 < n and text[i + 1] == "*":
            end = text.find("*/", i + 2)
            i = n if end < 0 else end + 2
            continue
        if char in "\"'`":
            i = _scan_string(text, i, char)
            continue
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
        i += 1
    if depth:
        raise SourceError("unterminated object")
    return text[open_index:i]


def entries(text):
    found = {}
    for match in re.finditer(r"(?m)^[\t ](\w+)\s*:\s*\{", text):
        body = _scan_object(text, match.end() - 1)
        found[match.group(1)] = body
    if not found:
        raise SourceError("no Showdown entries")
    return found


def _skip_ws_comments(text, index):
    n = len(text)
    i = index
    while i < n:
        if text[i] in " \t\r\n":
            i += 1
            continue
        if text.startswith("//", i):
            newline = text.find("\n", i)
            i = n if newline < 0 else newline + 1
            continue
        if text.startswith("/*", i):
            end = text.find("*/", i + 2)
            i = n if end < 0 else end + 2
            continue
        break
    return i


def _literal(text, index):
    i = _skip_ws_comments(text, index)
    if text.startswith("undefined", i):
        return {"kind": "undefined"}, i + len("undefined")
    if text.startswith("null", i):
        return {"kind": "null"}, i + len("null")
    if text.startswith("true", i):
        return {"kind": "bool", "value": True}, i + 4
    if text.startswith("false", i):
        return {"kind": "bool", "value": False}, i + 5
    number = re.match(r"-?\d+", text[i:])
    if number:
        return {"kind": "number", "value": int(number.group())}, i + number.end()
    if i < len(text) and text[i] in "\"'":
        end = _scan_string(text, i, text[i])
        raw = text[i + 1:end - 1]
        return {"kind": "string", "value": raw}, end
    if i < len(text) and text[i] == "[":
        depth = 0
        j = i
        while j < len(text):
            if text[j] in "\"'":
                j = _scan_string(text, j, text[j])
                continue
            if text[j] == "[":
                depth += 1
            elif text[j] == "]":
                depth -= 1
                if depth == 0:
                    inner = text[i + 1:j]
                    nums = [int(part) for part in re.findall(r"-?\d+", inner)]
                    return {"kind": "array", "values": nums, "raw": inner.strip()}, j + 1
            j += 1
        raise SourceError("unterminated array")
    if i < len(text) and text[i] == "{":
        body = _scan_object(text, i)
        return {"kind": "object", "fields": top_fields(body)}, i + len(body)
    if re.match(r"(?:async\s+)?[A-Za-z_]\w*\s*\(", text[i:]) or text.startswith("function", i) or (
        text[i:i + 1] == "(" and "=>" in text[i:i + 80]
    ):
        return {"kind": "function"}, _skip_function(text, i)
    return {"kind": "other"}, i


def _skip_function(text, index):
    i = index
    n = len(text)
    while i < n and text[i] != "(" and text[i] != "{":
        i += 1
    if i < n and text[i] == "(":
        depth = 0
        while i < n:
            if text[i] in "\"'`":
                i = _scan_string(text, i, text[i])
                continue
            if text[i] == "(":
                depth += 1
            elif text[i] == ")":
                depth -= 1
                if depth == 0:
                    i += 1
                    break
            i += 1
    i = _skip_ws_comments(text, i)
    if i < n and text[i] == "{":
        body = _scan_object(text, i)
        return i + len(body)
    return i


def top_fields(body):
    """Fields of one object literal. `body` includes the outer braces."""
    assert body.startswith("{") and body.endswith("}")
    inner = body[1:-1]
    fields = {}
    i = 0
    n = len(inner)
    depth = 0
    while i < n:
        i = _skip_ws_comments(inner, i)
        if i >= n:
            break
        char = inner[i]
        if char in "\"'`":
            i = _scan_string(inner, i, char)
            continue
        if char == "{":
            depth += 1
            i += 1
            continue
        if char == "}":
            depth -= 1
            i += 1
            continue
        if depth == 0:
            name = re.match(r"[A-Za-z_]\w*", inner[i:])
            if name:
                key = name.group()
                j = _skip_ws_comments(inner, i + name.end())
                if j < n and inner[j] == ":":
                    value, after = _literal(inner, j + 1)
                    if value["kind"] != "other":
                        fields[key] = value
                        i = after
                        continue
                if j < n and inner[j] == "(":
                    fields[key] = {"kind": "function"}
                    i = _skip_function(inner, i)
                    continue
        i += 1
    return fields


def _plain(value):
    kind = value["kind"]
    if kind == "number":
        return value["value"]
    if kind == "bool":
        return value["value"]
    if kind == "string":
        return value["value"]
    if kind == "array":
        return value["values"]
    if kind == "null" or kind == "undefined":
        return None
    if kind == "function":
        return {"function": True}
    if kind == "object":
        return {key: _plain(item) for key, item in value["fields"].items()}
    return None


def project_entry(body):
    fields = top_fields(body)
    plain = {}
    functions = []
    for key, value in fields.items():
        if value["kind"] == "function" or (
            value["kind"] == "object" and any(
                item["kind"] == "function" for item in value["fields"].values()
            )
        ):
            if value["kind"] == "function":
                functions.append(key)
            else:
                functions.extend(
                    name for name, item in value["fields"].items() if item["kind"] == "function"
                )
        plain[key] = _plain(value)
    plain["_functions"] = sorted(set(functions))
    return plain


def resolve_chain(texts):
    resolved = {}
    for text in texts:
        for ident, body in entries(text).items():
            projected = project_entry(body)
            inherit = projected.get("inherit") is True
            projected.pop("inherit", None)
            functions = projected.pop("_functions", [])
            if inherit and ident in resolved:
                base = dict(resolved[ident])
                base_functions = set(base.get("_functions") or [])
                for key, value in projected.items():
                    if value is None:
                        base.pop(key, None)
                        base_functions.discard(key)
                    else:
                        base[key] = value
                for name in functions:
                    base_functions.add(name)
                base["_functions"] = sorted(base_functions)
                resolved[ident] = base
            else:
                projected["_functions"] = functions
                resolved[ident] = projected
    return resolved


def load_moves(cache, fetch=True):
    pins = ability_pins()
    texts = [load_text(cache, key, pins[key], fetch) for key in MOVE_KEYS]
    return resolve_chain(texts)


def load_abilities(cache, fetch=True):
    pins = ability_pins()
    texts = [load_text(cache, key, pins[key], fetch) for key in ABILITY_KEYS]
    return resolve_chain(texts)


def load_items(cache, fetch=True):
    pins = item_pins()
    texts = []
    for key in ITEM_FILES:
        spec = pins[key]
        vendored = ROOT / "tools/references/traits" / key
        if vendored.is_file() and hashlib.sha256(vendored.read_bytes()).hexdigest() == spec["sha256"]:
            texts.append(vendored.read_text())
        else:
            texts.append(load_text(cache, key, spec, fetch))
    return resolve_chain(texts)


def normalize_name(name):
    return re.sub(r"[^a-z0-9]", "", name.lower())


# Local camelCase and display names that are not the Showdown id.
# Keys are normalize_name of the local key or display name.
MOVE_ID_ALIASES = {
    "vicegrip": "visegrip",
}


def showdown_move_id(key):
    """Showdown move id: lowercase letters and digits, then the rename table."""
    return MOVE_ID_ALIASES.get(normalize_name(key), normalize_name(key))
