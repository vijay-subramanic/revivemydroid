"""`droidclean backup`: snapshot the device before anything changes, and open a session."""
from __future__ import annotations

from pathlib import Path

from . import pm
from .device import Device, device_info
from .record import Session


def backup(dev: Device, root: Path) -> Session:
    info = device_info(dev)
    s = Session.create(root, dev.device_id)
    s.write_json("session.json", info)
    snapshots = {
        "getprop.txt": "getprop",
        "packages-all.txt": "pm list packages -f -u --user 0",
        "packages-disabled.txt": "pm list packages -d --user 0",
        "packages-third-party.txt": "pm list packages -3 --user 0",
        "packages-system.txt": "pm list packages -s --user 0",
        "settings-global.txt": "settings list global",
        "settings-secure.txt": "settings list secure",
        "settings-system.txt": "settings list system",
    }
    if dev.sdk >= 29:
        snapshots["device-config.txt"] = "device_config list"
    for name, cmd in snapshots.items():
        (s.path / name).write_text(dev.sh(cmd, timeout=180) + "\n")
    s.write_json("roles.json", {"home": pm.home_owner(dev), "critical": pm.critical_roles(dev)})
    print(f"{info['manufacturer']} {info['model']} ({info['device']}), Android {info['android']} "
          f"(SDK {info['sdk']}), {info['skin']}, {info['form']}")
    print(f"Backup saved to {s.path}/")
    print(f"Undo everything recorded in this session later with: droidclean restore --record {s.path}")
    warn_device(info)
    return s


def warn_device(info: dict) -> None:
    if info["skin"] == "Fire OS":
        print("note: Fire OS refuses a third-party launcher as Home, and Fire OS 5 refuses `pm disable-user`"
              " for every package: expect only part of this to work.")
    if info["adb_secure"] in ("", "0"):
        print("warning: ro.adb.secure is 0 or unset, so network ADB here gives a shell to anyone on the same "
              "network without asking. Switch debugging off when you are done.")
    if info["sdk"] and info["sdk"] < 24:
        print(f"warning: SDK {info['sdk']} is older than Android 7, which droidclean is tested against: "
              "`cmd package` does not exist there, so the Home guard cannot check anything.")
