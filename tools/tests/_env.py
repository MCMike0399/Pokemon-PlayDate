"""Host-test lookups for the cloud environment contract.

`tools/cloud/env.sh` exports `PLAYDATE_SDK_PATH`, `POKERED_REFERENCE_DIR`,
`KANTO_REFERENCE`, and `PARCEL_BUNDLE_SOURCE` when the parcel manifest
exists. Lua is `lua5.4` or `lua` on `PATH`. A missing required value raises
`MissingEnvironment` with one line that names it. `COMMON_ABILITIES_ORACLE`
is optional: unset skips the caller, and a present value must be a directory.
Nothing here substitutes a machine path, and nothing here treats a missing
value as success.
"""

from __future__ import annotations

import os
import shutil
import tempfile
import unittest
from pathlib import Path


class MissingEnvironment(AssertionError):
    """The named contract variable, or the Lua binary, is missing."""


def require_dir(name: str) -> Path:
    raw = os.environ.get(name)
    if raw is None or not str(raw).strip():
        raise MissingEnvironment(f"{name} is unset")
    path = Path(str(raw).strip()).expanduser()
    if not path.is_dir():
        raise MissingEnvironment(f"{name} is not a directory: {path}")
    return path


def playdate_sdk() -> Path:
    return require_dir("PLAYDATE_SDK_PATH")


def pokered_reference() -> Path:
    return require_dir("POKERED_REFERENCE_DIR")


def kanto_reference() -> Path:
    return require_dir("KANTO_REFERENCE")


def parcel_bundle_source() -> Path:
    return require_dir("PARCEL_BUNDLE_SOURCE")


def lua_binary() -> str:
    for name in ("lua5.4", "lua"):
        found = shutil.which(name)
        if found:
            return found
    raise MissingEnvironment("Lua binary not found on PATH (lua5.4 or lua)")


def common_abilities_oracle() -> Path:
    """Optional Showdown abilities tree.

    Unset skips the calling test. A set value that is not a directory fails
    closed, the same way the required contract variables do.
    """
    name = "COMMON_ABILITIES_ORACLE"
    raw = os.environ.get(name)
    if raw is None or not str(raw).strip():
        raise unittest.SkipTest(f"{name} is unset")
    return require_dir(name)


def _label(label: str) -> str:
    safe = "".join(ch if ch.isalnum() or ch in "-_." else "-" for ch in label)
    return safe or "scratch"


def scratch_dir(label: str) -> Path:
    """A new writable directory. The label is a name, not a filesystem root."""
    return Path(tempfile.mkdtemp(prefix=f"pokemon-{_label(label)}-"))


def scratch_file(name: str) -> Path:
    return scratch_dir("file") / name


def stable_scratch(label: str) -> Path:
    """A stable path under the process temp directory, without a baked-in root."""
    return Path(tempfile.gettempdir()) / _label(label)
