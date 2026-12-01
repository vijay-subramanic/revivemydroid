"""`droidclean restore`: undo a session's change record, newest change first."""
from __future__ import annotations

import sys
import time

from . import pm
from .background import BUCKETS, appops_cmd
from .device import Device
from .record import Session

GROUPS = {"debloat": {"pkg"}, "background": {"appops", "bucket", "deviceidle"},
          "tweaks": {"setting", "device_config", "action"}, "launcher": {"home", "install"}}


def undo(dev: Device, c: dict) -> str:
    k = c["kind"]
    if k == "pkg":
        if c.get("action") == "uninstall":
            r = dev.run(f"cmd package install-existing {c['pkg']}")
            if not r.ok or "installed" not in r.out:
                r = dev.run(f"pm install-existing {c['pkg']}")
            return f"reinstalled for user 0  {c['pkg']}"
        dev.run(f"pm enable {c['pkg']}")
        return f"enabled  {c['pkg']}"
    if k == "setting":
        pm.put_setting(dev, c["ns"], c["key"], c["before"])
        return f"setting  {c['ns']} {c['key']} -> {c['before']}"
    if k == "device_config":
        if c["before"] is None:
            dev.run(f"device_config delete {c['namespace']} {c['key']}")
        else:
            dev.run(f"device_config put {c['namespace']} {c['key']} {pm.quote(c['before'])}")
        return f"device_config  {c['namespace']}/{c['key']} -> {c['before']}"
    if k == "appops":
        dev.run(f"{appops_cmd(dev)} set {c['pkg']} {c['op']} {c['before']}")
        return f"app op  {c['pkg']} {c['op']} -> {c['before']}"
    if k == "bucket":
        dev.run(f"am set-standby-bucket {c['pkg']} {BUCKETS.get(c['before'], 'active')}")
        return f"standby bucket  {c['pkg']} -> {BUCKETS.get(c['before'], c['before'])}"
    if k == "deviceidle":
        dev.run(f"cmd deviceidle whitelist +{c['pkg']}")
        return f"battery-optimisation allowlist  +{c['pkg']}"
    if k == "home":
        if c.get("before"):
            set_home(dev, c["before"])
            return f"home  -> {c['before']}"
        return "home  (no previous Home recorded; left as is)"
    if k == "install":
        dev.run(f"pm uninstall {c['pkg']}")
        return f"uninstalled  {c['pkg']}"
    if k == "action":
        return f"nothing to undo for  {c['action']}"
    return f"unknown change kind {k!r}, skipped"


def set_home(dev: Device, component: str) -> None:
    pkg = pm.pkg_of(component)
    if dev.sdk >= 29:
        dev.run(f"cmd role add-role-holder android.app.role.HOME {pkg} 0")
    dev.run(f"cmd package set-home-activity {component}")


def restore(dev: Device, sessions: list[Session], only: str | None = None, dry_run: bool = False) -> int:
    kinds = GROUPS[only] if only else None
    count = 0
    for s in reversed(sessions):
        for c in reversed(s.changes()):
            if c.get("restored") or (kinds and c["kind"] not in kinds):
                continue
            if dry_run:
                print(f"would undo #{c['id']} {c['kind']} {c.get('pkg') or c.get('key') or c.get('action')}")
                continue
            try:
                msg = undo(dev, c)
            except Exception as e:  # keep going: one failure should not strand the rest
                print(f"FAILED to undo #{c['id']} {c['kind']}: {e}", file=sys.stderr)
                continue
            s.update(c["id"], restored=time.strftime("%Y-%m-%dT%H:%M:%S"))
            print(msg)
            count += 1
    if count and not dry_run:
        dev.run("sync")
        st = pm.state(dev)
        still = [c["pkg"] for s in sessions for c in s.changes()
                 if c["kind"] == "pkg" and c.get("restored") and (c["pkg"] in st["disabled"]
                                                                  or c["pkg"] in st["removed_for_user"])]
        if still:
            print("Still disabled after restore: " + ", ".join(still), file=sys.stderr)
        print(f"Restored {count} change(s). Reboot once so every app picks the old state up.")
    return count
