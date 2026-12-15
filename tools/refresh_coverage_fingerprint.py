#!/usr/bin/env python3
"""Refresh the coverage snapshot fingerprint without relabeling rows.

The live snapshot's commit, source_sha256, and scope name the current Source
tree. previous_snapshot, evidence, and every acceptance status stay as they
are. A second run leaves the file untouched once the fingerprint matches.
"""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

SCOPE = (
    'Source identity after {reason}. Snapshot identifies this tree only. '
    'No row is promoted. Previous snapshot source_sha256 {previous}.'
)


def source_fingerprint(project):
    from tools.harness.run import fingerprint
    return fingerprint(Path(project))


def refresh_text(text, fingerprint, revision, reason):
    """Return matrix text whose live snapshot names this fingerprint.

    The same text comes back when the snapshot already matches. Rows,
    evidence, and the nested previous snapshot are not rewritten.
    """
    data = json.loads(text)
    current = data['snapshot']['source_sha256']
    if current == fingerprint:
        return text
    if not revision or not reason:
        raise SystemExit('a stale snapshot needs a revision and --reason')
    head = _snapshot_head(text)
    _found_start, _found_end, found = _first_string(head, 'source_sha256')
    if found != current:
        raise SystemExit('snapshot source_sha256 is not the live field')
    scope = SCOPE.format(reason=reason, previous=current)
    head = _replace_first(head, 'commit', revision)
    head = _replace_first(head, 'source_sha256', fingerprint)
    head = _replace_first(head, 'scope', scope)
    text = _replace_snapshot_head(text, head)
    updated = json.loads(text)
    if updated['snapshot']['source_sha256'] != fingerprint or updated['snapshot']['commit'] != revision:
        raise SystemExit('refresh did not write the live snapshot')
    if updated['snapshot']['previous_snapshot'] != data['snapshot']['previous_snapshot']:
        raise SystemExit('refresh changed the nested previous snapshot')
    for key, value in data['snapshot'].items():
        if key in ('commit', 'source_sha256', 'scope', 'previous_snapshot'):
            continue
        if updated['snapshot'][key] != value:
            raise SystemExit('refresh changed snapshot.' + key)
    for key, value in data.items():
        if key != 'snapshot' and updated.get(key) != value:
            raise SystemExit('refresh changed ' + key)
    return text


def _snapshot_head(text):
    """The live snapshot fields, before the nested previous_snapshot object."""
    marker = '"snapshot":'
    start = text.index(marker)
    previous = text.index('"previous_snapshot"', start)
    return text[start:previous]


def _replace_snapshot_head(text, head):
    marker = '"snapshot":'
    start = text.index(marker)
    previous = text.index('"previous_snapshot"', start)
    return text[:start] + head + text[previous:]


def _first_string(text, key):
    needle = '"%s": "' % key
    start = text.index(needle) + len(needle)
    index = start
    while index < len(text):
        if text[index] == '\\':
            index += 2
            continue
        if text[index] == '"':
            return start, index, text[start:index]
        index += 1
    raise SystemExit('unclosed snapshot field ' + key)


def _replace_first(text, key, value):
    start, end, _old = _first_string(text, key)
    return text[:start] + json.dumps(value)[1:-1] + text[end:]


def source_dirty(project):
    result = subprocess.run(
        ['git', 'status', '--porcelain', '--', 'Source'],
        cwd=project, capture_output=True, text=True,
    )
    if result.returncode != 0:
        return False
    return bool(result.stdout.strip())


def resolve_revision(project, revision):
    if revision:
        return revision
    result = subprocess.run(
        ['git', 'rev-parse', 'HEAD'],
        cwd=project, capture_output=True, text=True,
    )
    if result.returncode != 0:
        raise SystemExit('pass --revision when the project is not a git checkout')
    return result.stdout.strip()


def write_atomic(path, text):
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(text)
    os.replace(temporary, path)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project', type=Path, default=ROOT)
    parser.add_argument('--matrix', type=Path)
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--revision')
    parser.add_argument('--reason')
    args = parser.parse_args(argv)
    project = args.project.resolve()
    matrix = args.matrix or (project / 'docs/validation/coverage-current.json')
    digest = source_fingerprint(project)
    text = matrix.read_text()
    if args.check:
        current = json.loads(text)['snapshot']['source_sha256']
        if current != digest:
            parser.exit(1, 'coverage snapshot is stale: Source fingerprint differs\n')
        return 0
    if source_dirty(project):
        raise SystemExit('commit Source changes before refreshing the snapshot')
    revision = resolve_revision(project, args.revision)
    refreshed = refresh_text(text, digest, revision, args.reason)
    if refreshed != text:
        write_atomic(matrix, refreshed)
    return 0


if __name__ == '__main__':
    sys.exit(main())
