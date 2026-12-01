"""`droidclean tweaks --profile <name>`: apply a declarative profile from tweaks/<name>.json.

A profile holds:
  "settings":      [{"ns": "global|secure|system", "key", "value", "min_sdk"?, "max_sdk"?, "why"}]
  "device_config": [{"namespace", "key", "value", "min_sdk"?, "why"}]          (Android 10+)
  "actions":       [{"id", "cmd", "min_sdk"?, "timeout"?, "why"}]               (one-off, nothing to undo)
Settings and device_config values are recorded before they change, so `droidclean restore` puts them back.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from . import pm
from .device import Device, DeviceError
from .paths import repo_dir
from .record import Session

SAFE_VALUE_RE = re.compile(r"^[\w.,:=@/+-]*$")
KEY_RE = re.compile(r"^[\w.-]+$")


class ProfileError(ValueError):
    pass


def profiles_dir() -> Path:
    return repo_dir("tweaks")


def available() -> list[str]:
    return sorted(p.stem for p in profiles_dir().glob("*.json"))


def load(name_or_path: str) -> dict:
    p = Path(name_or_path)
    if not p.suffix:
        p = profiles_dir() / f"{name_or_path}.json"
    if not p.is_file():
        raise ProfileError(f"no tweak profile {name_or_path!r}; available: {', '.join(available())}")
    prof = json.loads(p.read_text())
    if prof.get("extends"):
        prof = merge(load(prof["extends"]), prof)
    for s in prof.get("settings", []):
        if s["ns"] not in ("global", "secure", "system") or not KEY_RE.match(s["key"]) \
                or not SAFE_VALUE_RE.match(str(s["value"])):
            raise ProfileError(f"{p}: refusing setting {s!r}: unexpected namespace, key or value")
    for d in prof.get("device_config", []):
        if not KEY_RE.match(d["namespace"]) or not KEY_RE.match(d["key"]) or not SAFE_VALUE_RE.match(str(d["value"])):
            raise ProfileError(f"{p}: refusing device_config {d!r}")
    return prof


def merge(base: dict, over: dict) -> dict:
    """`over` on top of `base`: an item with the same setting key (or action id) replaces the base's."""
    out = {**base, **{k: v for k, v in over.items() if k not in ("settings", "device_config", "actions")}}
    keys = {"settings": lambda i: (i["ns"], i["key"]), "device_config": lambda i: (i["namespace"], i["key"]),
            "actions": lambda i: i["id"]}
    for section, key in keys.items():
        merged = {key(i): i for i in base.get(section, [])}
        merged.update({key(i): i for i in over.get(section, [])})
        out[section] = list(merged.values())
    return out


def _applies(item: dict, sdk: int) -> bool:
    return item.get("min_sdk", 0) <= sdk <= item.get("max_sdk", 99)


def apply(dev: Device, session: Session, prof: dict, dry_run: bool = False) -> list[str]:
    sdk = dev.sdk
    lines: list[str] = []

    def say(line: str) -> None:
        lines.append(line)
        print(line, flush=True)
    for s in prof.get("settings", []):
        if not _applies(s, sdk):
            continue
        before = pm.get_setting(dev, s["ns"], s["key"])
        value = str(s["value"])
        if before == value:
            say(f"unchanged  {s['ns']} {s['key']} = {value}")
            continue
        if not dry_run:
            session.add({"kind": "setting", "ns": s["ns"], "key": s["key"], "before": before, "after": value})
            pm.put_setting(dev, s["ns"], s["key"], value)
        verb = "would set" if dry_run else "set"
        say(f"{verb}  {s['ns']} {s['key']}: {before} -> {value}  ({s.get('why', '')})")
    for d in prof.get("device_config", []):
        if not _applies(d, max(sdk, 0)) or sdk < 29:
            continue
        before = dev.sh(f"device_config get {d['namespace']} {d['key']}").strip()
        before = None if before in ("null", "") else before
        if not dry_run:
            session.add({"kind": "device_config", "namespace": d["namespace"], "key": d["key"],
                         "before": before, "after": str(d["value"])})
            dev.run(f"device_config put {d['namespace']} {d['key']} {d['value']}")
        say(f"{'would set' if dry_run else 'set'}  device_config {d['namespace']}/{d['key']}: "
                     f"{before} -> {d['value']}  ({d.get('why', '')})")
    for a in prof.get("actions", []):
        if not _applies(a, sdk):
            continue
        if dry_run:
            say(f"would run  {a['cmd']}  ({a.get('why', '')})")
            continue
        session.add({"kind": "action", "action": a["id"], "cmd": a["cmd"]})
        print(f"running  {a['cmd']}  ({a.get('why', '')}) ...", flush=True)
        try:
            # Not re-sent if the connection drops: a job such as bg-dexopt keeps running on the device
            # without us, and starting it again would only queue it twice.
            r = dev.run(a["cmd"], timeout=a.get("timeout", 600), retry=False)
        except DeviceError as e:
            say(f"lost the connection during  {a['cmd']}  ({e}); the device carries on with it by itself")
            continue
        tail = (r.out.strip().splitlines() or [""])[-1][:120]
        say(f"ran  {a['cmd']}: {'ok' if r.ok else 'exit ' + str(r.rc)} {tail}".rstrip())
    return lines
