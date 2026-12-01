"""`droidclean background <list>`: keep apps installed but stop them running when not on screen.

Per app, as far as the Android version allows:
  - app op RUN_ANY_IN_BACKGROUND (Android 9+) or RUN_IN_BACKGROUND (7-8) set to `ignore`: the
    "Background restriction" switch in the app's battery settings.
  - App Standby bucket `restricted` (11+) or `rare` (9-10): jobs and alarms run rarely.
  - Removed from the user's battery-optimisation allowlist (Doze whitelist), if it is on it.
The old value of each is recorded first. The system can move an app back up a standby bucket when
it is used, which is expected: the bucket is a nudge, the app op is the hard switch.
"""
from __future__ import annotations

import re
import sys

from . import pm, safety
from .device import Device
from .record import Session

BUCKETS = {10: "active", 20: "working_set", 30: "frequent", 40: "rare", 45: "restricted", 50: "never"}


def appops_cmd(dev: Device) -> str:
    return "cmd appops" if dev.sdk >= 26 else "appops"


def bg_op(dev: Device) -> str:
    return "RUN_ANY_IN_BACKGROUND" if dev.sdk >= 28 else "RUN_IN_BACKGROUND"


def get_op(dev: Device, pkg: str, op: str) -> str:
    out = dev.sh(f"{appops_cmd(dev)} get {pkg} {op}")
    m = re.search(rf"{op}: (\w+)", out)
    return m.group(1) if m else "default"


def get_bucket(dev: Device, pkg: str) -> int | None:
    out = dev.sh(f"am get-standby-bucket {pkg}").strip()
    return int(out) if out.isdigit() else None


def user_whitelist(dev: Device) -> set[str]:
    out = dev.sh("cmd deviceidle whitelist" if dev.sdk >= 26 else "dumpsys deviceidle whitelist")
    return {m.group(1) for m in re.finditer(r"^user,([\w.]+),", out, re.M)}


def suggest(dev: Device) -> str:
    """A draft list of the third-party apps, every line commented out for the user to choose."""
    roles = pm.critical_roles(dev)
    lines = ["# Apps to restrict in the background. Uncomment the ones you rarely use and don't need",
             "# notifications from in real time (messaging apps arrive late when restricted).",
             "# Apply: droidclean background <this file>    Undo: droidclean restore --only background", ""]
    for p in sorted(pm.packages(dev, "-3") - set(roles)):
        lines.append(f"# {p}")
    if set(roles) & pm.packages(dev, "-3"):
        lines += ["", "# Left out because they hold a role the phone needs:"]
        lines += [f"#   {p}: {r}" for p, r in roles.items() if p in pm.packages(dev, "-3")]
    return "\n".join(lines) + "\n"


def restrict(dev: Device, session: Session, pkgs: list[str], dry_run: bool = False) -> list[str]:
    roles = pm.critical_roles(dev)
    installed = pm.packages(dev)
    op = bg_op(dev)
    target_bucket = "restricted" if dev.sdk >= 30 else "rare"
    allow = user_whitelist(dev) if dev.sdk >= 23 else set()
    done = []
    for p in pkgs:
        if safety.NO_BACKGROUND_RE.match(p) or safety.core([p]):
            print(f"Skipping {p}: push, sync or the system need it running.", file=sys.stderr)
            continue
        if p in roles:
            print(f"Skipping {p}: it is the {roles[p]}.", file=sys.stderr)
            continue
        if p not in installed:
            print(f"Skipping {p}: not installed (or disabled).", file=sys.stderr)
            continue
        if dry_run:
            print(f"would restrict  {p}")
            continue
        if dev.sdk >= 24:
            session.add({"kind": "appops", "pkg": p, "op": op, "before": get_op(dev, p, op)})
            dev.run(f"{appops_cmd(dev)} set {p} {op} ignore")
        if dev.sdk >= 28:
            before = get_bucket(dev, p)
            if before is not None:
                session.add({"kind": "bucket", "pkg": p, "before": before})
                dev.run(f"am set-standby-bucket {p} {target_bucket}")
        if p in allow:
            session.add({"kind": "deviceidle", "pkg": p, "before": "whitelisted"})
            dev.run(f"cmd deviceidle whitelist -{p}" if dev.sdk >= 26 else f"dumpsys deviceidle whitelist -{p}")
        now = get_op(dev, p, op) if dev.sdk >= 24 else "n/a"
        print(f"restricted  {p}  ({op}={now}" + (f", bucket={target_bucket}" if dev.sdk >= 28 else "") + ")")
        done.append(p)
    return done
