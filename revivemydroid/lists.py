"""Debloat/background list files: one package per line, `#` comments, BOM and CRLF tolerated.

A line may carry a category tag in its comment, which `discover` uses:

    com.facebook.appmanager   # [preload] Facebook App Manager, updates Facebook apps silently
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

PKG_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z0-9_]+)+$")
TAG_RE = re.compile(r"#\s*\[([\w-]+)\]\s*(.*)$")


class ListError(ValueError):
    pass


@dataclass
class Entry:
    pkg: str
    line: int
    tag: str = ""
    note: str = ""
    active: bool = True  # False for a commented-out entry ("# com.x.y  # [caution] ...")


def _lines(text: str) -> list[str]:
    if text.startswith("﻿"):
        text = text[1:]
    return text.replace("\r\n", "\n").replace("\r", "\n").split("\n")


def parse(text: str, include_commented: bool = False) -> list[Entry]:
    entries = []
    for n, raw in enumerate(_lines(text), 1):
        line = raw.strip()
        active = True
        if line.startswith("#"):
            if not include_commented:
                continue
            # "# com.x.y  # [tag] note" is a known package left off on purpose; "# prose" is not.
            line = line.lstrip("#").strip()
            first = line.split()[0] if line.split() else ""
            if not PKG_RE.match(first):
                continue
            active = False
        if not line:
            continue
        body, _, comment = line.partition("#")
        tokens = body.split()
        if not tokens:
            continue
        tag, note = "", comment.strip()
        m = TAG_RE.search("#" + comment) if comment else None
        if m:
            tag, note = m.group(1).lower(), m.group(2).strip()
        entries.append(Entry(tokens[0], n, tag, note, active))
    return entries


def validate(entries: list[Entry], source: str = "list") -> list[str]:
    """Every entry must be a bare package name: the name goes into a shell command on the device."""
    bad = [f"line {e.line}: {e.pkg!r}" for e in entries if not PKG_RE.match(e.pkg)]
    if bad:
        raise ListError(f"refusing {source}: not a package name:\n  " + "\n  ".join(bad)
                        + "\nNothing was changed on the device.")
    return [e.pkg for e in entries]


def load(path: str | Path) -> list[str]:
    p = Path(path)
    try:
        text = p.read_text(encoding="utf-8")
    except OSError as e:
        raise ListError(f"cannot read the list: {p} ({e.strerror})") from e
    pkgs = validate(parse(text), str(p))
    if not pkgs:
        raise ListError(f"refusing {p}: no package names in it (every line is a comment or blank), "
                        "so there is nothing to do. Nothing was changed on the device.")
    seen: set[str] = set()
    return [x for x in pkgs if not (x in seen or seen.add(x))]
