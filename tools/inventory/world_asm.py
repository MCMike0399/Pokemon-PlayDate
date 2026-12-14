"""Read pinned pokered assembly without depending on installed event bindings."""

import re
from pathlib import Path

REVISION = "af519899719f0754965776faac0e836a3b906e6d"

_LABEL = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*):{1,2}(?:\s|$)")
_LOCAL = re.compile(r"^\.([A-Za-z0-9_]+):")
_JUMP = re.compile(r"^(?:jr|jp|call|predef_jump|farcall|predef)\s+(?:(?:n?z|n?c|eq|ne),)?\s*([A-Za-z_][A-Za-z0-9_]*)", re.I)
_JUMP_ONLY = re.compile(r"^(?:jr|jp)\s+(?:(?:n?z|n?c|eq|ne),)?\s*([A-Za-z_][A-Za-z0-9_]*)", re.I)


class AsmError(ValueError):
    pass


def strip_comment(line):
    return line.split(";", 1)[0].strip()


def comment_of(line):
    return line.split(";", 1)[1].strip() if ";" in line else ""


def integer(token):
    token = token.strip()
    try:
        return int(token[1:], 16) if token.startswith("$") else int(token, 10)
    except ValueError as error:
        raise AsmError(f"unsupported numeric expression: {token}") from error


def _condition(clean):
    match = re.fullmatch(r"IF DEF\((_RED|_BLUE|_DEBUG)\)", clean)
    if match:
        return match[1] == "_BLUE"
    return None


def blue_lines(text):
    """Keep lines that assemble for retail Blue. Red and debug branches drop out."""
    result = []
    stack = []
    active = True
    for line in text.splitlines():
        clean = strip_comment(line)
        condition = _condition(clean)
        if condition is not None:
            stack.append((active, condition))
            active = active and condition
            continue
        if clean == "ELSE":
            if not stack:
                raise AsmError("unmatched version ELSE")
            parent, condition = stack[-1]
            condition = not condition
            stack[-1] = (parent, condition)
            active = parent and condition
            continue
        if clean == "ENDC":
            if not stack:
                raise AsmError("unmatched version ENDC")
            active, _condition_taken = stack.pop()
            continue
        if re.match(r"(IF|ELIF)\b", clean):
            raise AsmError("unsupported version conditional: " + clean)
        if active:
            result.append(line)
    if stack:
        raise AsmError("unterminated version conditional")
    return result


def read_text(root, relative):
    path = Path(root) / relative
    if not path.is_file():
        raise AsmError(f"missing {relative}")
    return blue_lines(path.read_text(encoding="utf-8"))


def records(lines, macro):
    found = []
    pattern = re.compile(re.escape(macro) + r"(?:\s+(.*))?$")
    for line_number, line in enumerate(lines, 1):
        match = pattern.fullmatch(strip_comment(line))
        if not match:
            continue
        args = [part.strip() for part in (match[1] or "").split(",") if part.strip()]
        found.append({"args": args, "line": line_number, "comment": comment_of(line)})
    return found


def labels(lines):
    """Global label bodies, with local labels kept inside the parent body."""
    found = {}
    name = None
    bucket = []
    start = None

    def close():
        if name is not None:
            found[name] = {"line": start, "lines": bucket}

    for line_number, line in enumerate(lines, 1):
        match = _LABEL.match(line)
        if match:
            close()
            name = match[1]
            start = line_number
            bucket = []
            continue
        if name is not None:
            bucket.append((line_number, line))
    close()
    return found


def closure(label_name, table, depth=4, limit=16, calls=True):
    """Labels reachable from label_name, staying inside this file.

    calls=False follows only jr/jp, so a text routine does not pull in every
    map script it calls.
    """
    if label_name not in table:
        return []
    pattern = _JUMP if calls else _JUMP_ONLY
    seen = []
    queue = [(label_name, 0)]
    while queue and len(seen) < limit:
        current, level = queue.pop(0)
        if current in seen or current not in table:
            continue
        seen.append(current)
        if level >= depth:
            continue
        for _line_number, line in table[current]["lines"]:
            match = pattern.match(strip_comment(line))
            if not match:
                continue
            target = match[1]
            if target not in seen and target in table:
                queue.append((target, level + 1))
    return seen


def body_text(table, names):
    rows = []
    for name in names:
        for line_number, line in table[name]["lines"]:
            rows.append((line_number, strip_comment(line), comment_of(line)))
    return rows
