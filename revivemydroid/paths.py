"""Where the repo's data folders (lists/, tweaks/, launcher/) are."""
from __future__ import annotations

import os
from pathlib import Path


def repo_dir(name: str) -> Path:
    """`name` next to the package in a clone, or under $DROIDCLEAN_HOME."""
    base = os.environ.get("DROIDCLEAN_HOME")
    if base:
        return Path(base) / name
    return Path(__file__).resolve().parent.parent / name
