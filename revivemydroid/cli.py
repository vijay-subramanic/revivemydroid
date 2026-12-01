"""droidclean: debloat and speed up an old Android phone or tablet over ADB, without root."""
from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

from . import __version__, background, bench, debloat, discover, launcher, lists, report, restore, tweaks
from .backup import backup, warn_device
from .device import DeviceError, device_info, find_adb, open_device
from .record import NoSession, Session, backups_root


def _dev(a):
    return open_device(a.serial, a.host)


def _session(a, dev):
    return Session.latest(backups_root(a.backups), dev.device_id)


def cmd_connect(a):
    if a.pair:
        adb = find_adb()
        if not adb:
            raise DeviceError("pairing needs the adb binary (Android platform-tools)")
        code = input("Pairing code shown under Developer options > Wireless debugging > Pair device: ").strip()
        subprocess.run([adb, "pair", a.pair, code], check=True)
        if not a.host:
            print("Paired. Now connect with --host <ip>:<port shown on the Wireless debugging screen>.")
            return
    dev = _dev(a)
    info = device_info(dev)
    for k, v in info.items():
        print(f"{k:12} {v}")
    warn_device(info)


def cmd_backup(a):
    backup(_dev(a), backups_root(a.backups))


def cmd_discover(a):
    dev = _dev(a)
    groups = discover.classify(dev, Path(a.lists) if a.lists else None)
    discover.print_groups(groups)
    if a.out:
        Path(a.out).write_text(discover.draft(dev, groups))
        print(f"\nDraft list written to {a.out}: review every line, then `droidclean debloat {a.out}`.")


def cmd_debloat(a):
    pkgs = lists.load(a.list)
    dev = _dev(a)
    s = _session(a, dev)
    debloat.debloat(dev, s, pkgs, batch=a.batch, pause=a.pause, uninstall_fallback=a.uninstall_for_user,
                    allow_risky=a.allow_risky, force_home=a.force_home, dry_run=a.dry_run, screenshots=a.screenshots)


def cmd_background(a):
    dev = _dev(a)
    if a.suggest:
        text = background.suggest(dev)
        if a.list:
            Path(a.list).write_text(text)
            print(f"Draft written to {a.list}: uncomment the apps to restrict, then run it.")
        else:
            print(text)
        return
    if not a.list:
        raise SystemExit("background: give a list file, or --suggest [file] to draft one")
    background.restrict(dev, _session(a, dev), lists.load(a.list), dry_run=a.dry_run)


def cmd_tweaks(a):
    if a.list_profiles:
        for name in tweaks.available():
            print(f"{name:22} {tweaks.load(name).get('description', '')}")
        return
    prof = tweaks.load(a.profile)
    dev = _dev(a)
    tweaks.apply(dev, _session(a, dev), prof, dry_run=a.dry_run)


def cmd_launcher(a):
    if a.action == "build":
        launcher.build()
        return
    dev = _dev(a)
    s = _session(a, dev)
    if a.action == "install":
        apk = Path(a.apk) if a.apk else repo_apk()
        launcher.install(dev, s, apk)
        if not a.no_home:
            launcher.set_home(dev, s)
    elif a.action == "set-home":
        launcher.set_home(dev, s, a.component or launcher.COMPONENT)


def repo_apk() -> Path:
    from .paths import repo_dir
    apk = repo_dir("launcher") / launcher.APK
    return apk if apk.is_file() else launcher.build()


def cmd_bench(a):
    root = backups_root(a.backups)
    if a.action == "compare":
        dev_serial = None if a.before and a.after else _dev(a).device_id
        sessions = Session.all(root, dev_serial) if dev_serial else []
        b = Path(a.before) if a.before else bench.find(sessions, "before")
        af = Path(a.after) if a.after else bench.find(sessions, "after")
        if not b or not af:
            raise SystemExit("bench compare: need a `before` and an `after` measurement (droidclean bench --label ...)")
        print(bench.table(bench.compare(bench.load(b), bench.load(af))))
        return
    dev = _dev(a)
    s = _session(a, dev)
    result = bench.measure(dev, a.apps.split(",") if a.apps else None, runs=a.runs, reboot=a.reboot)
    result["label"] = a.label
    out = s.write_json(f"bench-{a.label}-{time.strftime('%H%M%S')}.json", result)
    for k, v in result.items():
        print(f"{k:18} {v}")
    print(f"saved {out}")


def cmd_restore(a):
    dev = _dev(a)
    root = backups_root(a.backups)
    if a.record:
        sessions = [Session(Path(a.record))]
    elif a.all:
        sessions = Session.all(root, dev.device_id)
    else:
        sessions = [Session.latest(root, dev.device_id)]
    if not restore.restore(dev, sessions, a.only, a.dry_run) and not a.dry_run:
        print("Nothing left to restore in that record.")


def cmd_report(a):
    root = backups_root(a.backups)
    if a.record:
        s = Session(Path(a.record))
        sessions = [s]
    else:
        dev = _dev(a)
        sessions = Session.all(root, dev.device_id)
        s = Session.latest(root, dev.device_id)
    md = report.build(s, sessions)
    (s.path / "REPORT.md").write_text(md)
    print(md)
    print(f"(saved to {s.path / 'REPORT.md'})")


def cmd_sh(a):
    if not a.command:
        raise SystemExit("sh: give a command to run on the device")
    cmd = " ".join(a.command)
    try:
        r = _dev(a).run(cmd, timeout=a.timeout, retry=False)
    except DeviceError:
        if a.command[0] == "reboot":
            print("rebooting")
            return
        raise
    if r.out:
        print(r.out)
    sys.exit(r.rc)


def cmd_screenshot(a):
    _dev(a).screencap(a.out)
    print(a.out)


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="droidclean", description=__doc__)
    p.add_argument("--version", action="version", version=f"droidclean {__version__}")
    p.add_argument("--serial", help="adb serial (default: $DEVICE_SERIAL, or the only device attached)")
    p.add_argument("--host", help="device IP[:port] for network ADB (default: $DEVICE_HOST)")
    p.add_argument("--backups", help="backup folder (default: ./backups or $DROIDCLEAN_BACKUPS)")
    sub = p.add_subparsers(dest="cmd", required=True, metavar="command")

    c = sub.add_parser("connect", help="connect and show what the device is")
    c.add_argument("--pair", metavar="IP:PORT", help="pair first (Android 11+ Wireless debugging)")
    c.set_defaults(fn=cmd_connect)

    sub.add_parser("backup", help="snapshot packages, settings and props; opens a session").set_defaults(fn=cmd_backup)

    c = sub.add_parser("discover", help="sort installed packages and draft a debloat list")
    c.add_argument("--out", help="write a draft list here")
    c.add_argument("--lists", help="folder of known lists (default: the repo's lists/)")
    c.set_defaults(fn=cmd_discover)

    c = sub.add_parser("debloat", help="disable the packages in a list (for user 0, never uninstalled)")
    c.add_argument("list")
    c.add_argument("--batch", type=int, default=5, help="packages per batch (default 5)")
    c.add_argument("--pause", action="store_true", help="wait for Enter between batches")
    c.add_argument("--screenshots", metavar="DIR", help="save a screenshot after each batch")
    c.add_argument("--uninstall-for-user", action="store_true",
                   help="if disable is refused, remove for user 0 instead (restorable)")
    c.add_argument("--allow-risky", action="store_true", help="include telephony/setup/update-looking packages")
    c.add_argument("--force-home", action="store_true", help="disable the launcher even with no other Home")
    c.add_argument("--dry-run", action="store_true")
    c.set_defaults(fn=cmd_debloat)

    c = sub.add_parser("background", help="restrict apps from running in the background")
    c.add_argument("list", nargs="?")
    c.add_argument("--suggest", action="store_true", help="draft a list of your apps (to the file, or stdout)")
    c.add_argument("--dry-run", action="store_true")
    c.set_defaults(fn=cmd_background)

    c = sub.add_parser("tweaks", help="apply a performance profile from tweaks/")
    c.add_argument("--profile", default="safe", help="safe (default), aggressive, private-dns-adguard, or a path")
    c.add_argument("--list", dest="list_profiles", action="store_true", help="list the profiles")
    c.add_argument("--dry-run", action="store_true")
    c.set_defaults(fn=cmd_tweaks)

    c = sub.add_parser("launcher", help="build/install the lightweight launcher, or set Home")
    c.add_argument("action", choices=["build", "install", "set-home"])
    c.add_argument("--apk", help="install this APK instead of the bundled launcher")
    c.add_argument("--component", help="set-home: pkg/.Activity to make Home")
    c.add_argument("--no-home", action="store_true", help="install only, don't make it Home")
    c.set_defaults(fn=cmd_launcher)

    c = sub.add_parser("bench", help="measure RAM, processes, app cold starts (and boot); or compare")
    c.add_argument("action", nargs="?", choices=["run", "compare"], default="run")
    c.add_argument("--label", default="before", help="before | after | anything (default before)")
    c.add_argument("--apps", help="comma-separated packages to cold-start (default: Settings + 2 common apps)")
    c.add_argument("--runs", type=int, default=3)
    c.add_argument("--reboot", action="store_true", help="also time a reboot")
    c.add_argument("--before", help="compare: path to a bench JSON")
    c.add_argument("--after", help="compare: path to a bench JSON")
    c.set_defaults(fn=cmd_bench)

    c = sub.add_parser("restore", help="undo recorded changes (latest session by default)")
    c.add_argument("--record", help="a session folder under backups/")
    c.add_argument("--all", action="store_true", help="every session for this device, newest first")
    c.add_argument("--only", choices=sorted(restore.GROUPS))
    c.add_argument("--dry-run", action="store_true")
    c.set_defaults(fn=cmd_restore)

    c = sub.add_parser("report", help="Markdown summary of the latest session")
    c.add_argument("--record", help="a session folder under backups/")
    c.set_defaults(fn=cmd_report)

    c = sub.add_parser("sh", help="run a shell command on the device (same connection logic)")
    c.add_argument("--timeout", type=float, default=120)
    # Everything after the first word belongs to the device's command, its own flags included.
    c.add_argument("command", nargs=argparse.REMAINDER)
    c.set_defaults(fn=cmd_sh)

    c = sub.add_parser("screenshot", help="save a screenshot of the device")
    c.add_argument("out", nargs="?", default="screen.png")
    c.set_defaults(fn=cmd_screenshot)
    return p


def main(argv: list[str] | None = None) -> None:
    a = parser().parse_args(argv)
    try:
        a.fn(a)
    except (DeviceError, NoSession, lists.ListError, debloat.Refused, tweaks.ProfileError) as e:
        print(f"droidclean: {e}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        print("\ninterrupted: everything done so far is in the change record; `droidclean restore` undoes it.",
              file=sys.stderr)
        sys.exit(130)


if __name__ == "__main__":
    main()
