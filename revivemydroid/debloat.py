"""`droidclean debloat <list>`: disable packages for user 0, in batches, with the safety checks."""
from __future__ import annotations

import sys

from . import pm, safety
from .device import Device
from .record import Session


class Refused(RuntimeError):
    pass


def err(msg: str) -> None:
    print(msg, file=sys.stderr)


def plan(dev: Device, pkgs: list[str], allow_risky: bool = False, force_home: bool = False) -> list[str]:
    """Run every check and return the packages that will actually be disabled."""
    st = pm.state(dev)
    core = safety.core(pkgs) + [p for p in pkgs if p in st["apex"] and not safety.core([p])]
    if core:
        raise Refused("refusing the list: it disables core Android, Mainline, telephony or OEM framework packages, "
                      "and without them the phone may not boot, call or install apps:\n  "
                      + "\n  ".join(core) + "\nTake these lines out (or comment them) and run it again. "
                      "Nothing was changed on the device.")
    risky = safety.risky(pkgs)
    if risky and not allow_risky:
        err("Skipping packages that look like telephony, carrier, setup or update plumbing (ask the user, "
            "then pass --allow-risky to include them):\n  " + "\n  ".join(risky))
        pkgs = [p for p in pkgs if p not in risky]
    overlays = [p for p in pkgs if p in st["overlay"]]
    if overlays and not allow_risky:
        err("Skipping resource overlays (they restyle another package; switching one off can change how the "
            "system looks or behaves):\n  " + "\n  ".join(overlays))
        pkgs = [p for p in pkgs if p not in overlays]
    missing = [p for p in pkgs if p not in st["installed"] and p not in st["removed_for_user"]]
    if missing:
        err(f"Not installed on this device, skipped: {', '.join(missing)}")
    already = [p for p in pkgs if p in st["disabled"] or p in st["removed_for_user"]]
    if already:
        err(f"Already disabled, skipped: {', '.join(already)}")
    todo = [p for p in pkgs if p not in missing and p not in already]

    if safety.PLAY_STORE in todo:
        err("note: disabling the Play Store stops app updates, including security fixes for the apps you keep.")

    roles = pm.critical_roles(dev)
    home = pm.pkg_of(pm.home_owner(dev))
    for p in list(todo):
        if p not in roles:
            continue
        if p == home and not force_home:
            others = [c for c in pm.home_candidates(dev) if pm.pkg_of(c) not in todo]
            if others:
                err(f"note: {p} is the current launcher; {pm.pkg_of(others[0])} will take over Home.")
                continue
            err(f"Skipping {p}: it is the current launcher and nothing else could answer Home. Install a "
                "launcher first (`droidclean launcher install`), or pass --force-home.")
            todo.remove(p)
        elif p != home:
            err(f"Skipping {p}: it is the {roles[p]}. Pick another default first if you want it gone.")
            todo.remove(p)
    if dev.sdk and dev.sdk < 24 and home is None:
        err("warning: this Android version cannot say which app answers Home, so the Home guard checked nothing.")
    return todo


def debloat(dev: Device, session: Session, pkgs: list[str], batch: int = 5, pause: bool = False,
            uninstall_fallback: bool = False, allow_risky: bool = False, force_home: bool = False,
            dry_run: bool = False, screenshots: str | None = None) -> dict:
    todo = plan(dev, pkgs, allow_risky, force_home)
    if dry_run:
        print("Would disable:\n  " + "\n  ".join(todo) if todo else "Nothing to disable.")
        return {"disabled": [], "failed": [], "planned": todo}
    disabled, removed, failed = [], [], []
    for i in range(0, len(todo), batch):
        chunk = todo[i:i + batch]
        for p in chunk:
            cid = session.add({"kind": "pkg", "pkg": p, "action": "disable", "before": "enabled"})
            # One pm call per shell invocation: a chained command can stop after the first.
            r = dev.run(f"pm disable-user --user 0 {p}")
            if "new state: disabled" in r.out:
                continue
            if uninstall_fallback:
                session.update(cid, action="uninstall")
                u = dev.run(f"pm uninstall -k --user 0 {p}")
                if "Success" in u.out:
                    continue
            why = (r.out.strip().splitlines() or ["no output"])[-1]
            session.update(cid, failed=why)
            failed.append((p, why))
        # Trust the package manager's own list, not the exit status.
        st = pm.state(dev)
        for p in chunk:
            if p in st["disabled"]:
                disabled.append(p)
                print(f"disabled  {p}")
            elif p in st["removed_for_user"]:
                removed.append(p)
                print(f"removed for user 0 (restorable)  {p}")
            elif p not in [f[0] for f in failed]:
                failed.append((p, "still enabled after pm disable-user"))
        if screenshots:
            shot = f"{screenshots.rstrip('/')}/debloat-batch-{i // batch + 1}.png"
            dev.screencap(shot)
            print(f"screenshot: {shot}")
        if pause and i + batch < len(todo):
            input("Check the phone still works (open the dialer, keyboard, an app you use). Enter for the next batch… ")
    for p, why in failed:
        err(f"FAILED    {p}: {why}")
    if todo and not disabled and not removed:
        err("Every package was refused. Some firmware blocks `pm disable-user` from the shell; try again with "
            "--uninstall-for-user (removes the app for user 0 only, restorable with `droidclean restore`).")
    if disabled or removed:
        dev.run("sync")
        print("Android writes package state to disk about ten seconds after a change: wait 15 s before "
              "rebooting, then compare `droidclean sh 'pm list packages -d'` with what was disabled.")
    return {"disabled": disabled, "removed": removed, "failed": failed, "planned": todo}

