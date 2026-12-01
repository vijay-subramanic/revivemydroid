"""An in-memory phone that answers the shell commands droidclean sends."""
from __future__ import annotations

import shlex
from pathlib import Path

from revivemydroid.device import RC_MARK, Device

HOME_LAUNCHER = "com.sec.android.app.launcher/.LauncherActivity"


class FakeDevice(Device):
    def __init__(self, sdk: int = 33, packages: dict[str, str] | None = None) -> None:
        super().__init__()
        self.serial = "FAKE123"
        self.props = {"ro.build.version.sdk": str(sdk), "ro.build.version.release": "13",
                      "ro.product.manufacturer": "samsung", "ro.product.brand": "samsung",
                      "ro.product.model": "SM-A105F", "ro.product.device": "a10", "ro.build.version.oneui": "50101",
                      "ro.build.fingerprint": "samsung/a10/a10:13/x/y:user/release-keys", "ro.adb.secure": "1",
                      "ro.build.characteristics": "phone", "sys.boot_completed": "1"}
        # name -> "system" | "user"
        self.pkgs = packages or {
            "android": "system", "com.android.systemui": "system", "com.android.settings": "system",
            "com.google.android.gms": "system", "com.android.vending": "system",
            "com.sec.android.app.launcher": "system", "com.samsung.android.honeyboard": "system",
            "com.google.android.dialer": "system", "com.google.android.apps.messaging": "system",
            "com.google.android.webview": "system", "com.facebook.appmanager": "system",
            "com.facebook.services": "system", "com.facebook.system": "system",
            "com.samsung.android.bixby.agent": "system", "com.samsung.android.game.gamehome": "system",
            "com.samsung.android.app.tips": "system", "com.samsung.android.protected": "system",
            "com.samsung.android.analytics.x": "system", "com.android.chrome": "system",
            "com.whatsapp": "user", "com.spotify.music": "user",
        }
        self.disabled: set[str] = set()
        self.removed: set[str] = set()
        self.protected = {"com.samsung.android.protected"}
        self.settings = {"global": {"window_animation_scale": "1.0", "transition_animation_scale": "1.0",
                                    "wifi_scan_always_enabled": "1"},
                         "secure": {"default_input_method":
                                    "com.samsung.android.honeyboard/.service.HoneyBoardService"},
                         "system": {}}
        self.device_config: dict[str, str] = {}
        self.appops: dict[tuple[str, str], str] = {}
        self.buckets = {"com.whatsapp": 10, "com.spotify.music": 20}
        self.whitelist = {"com.spotify.music"}
        self.home_apps = {"com.sec.android.app.launcher": HOME_LAUNCHER}
        self.preferred_home: str | None = None
        self.log: list[str] = []

    # -- state helpers -------------------------------------------------------------------------
    def installed(self) -> set[str]:
        return set(self.pkgs) - self.removed

    def enabled(self, p: str) -> bool:
        return p in self.installed() and p not in self.disabled

    def home(self) -> str | None:
        if self.preferred_home and self.enabled(self.preferred_home.split("/")[0]):
            return self.preferred_home
        live = [c for p, c in self.home_apps.items() if self.enabled(p)]
        return live[0] if len(live) == 1 else (live[0] if live else None)

    def path(self, p: str) -> str:
        if p.endswith("auto_generated_rro_product__"):
            return f"/product/overlay/{p}.apk"
        if p == "com.google.android.adservices.api":
            return "/apex/com.android.adservices/priv-app/AdServicesApk/AdServicesApk.apk"
        return f"/system/app/{p}/base.apk"

    # -- transport -----------------------------------------------------------------------------
    def _raw_shell(self, cmd: str, timeout: float, retry: bool = True) -> str:
        suffix = f"; echo {RC_MARK}$?"
        assert cmd.endswith(suffix)
        cmd = cmd[: -len(suffix)]
        self.log.append(cmd)
        out, rc = self.answer(cmd)
        return (out + "\n" if out else "") + f"{RC_MARK}{rc}\n"

    def push(self, local: str, remote: str) -> None:
        self.log.append(f"push {local} {remote}")

    def pull(self, remote: str, local: str) -> None:
        Path(local).write_bytes(b"\x89PNG fake")

    def answer(self, cmd: str) -> tuple[str, int]:  # noqa: C901 - a dispatcher
        if cmd.startswith("dumpsys activity activities"):
            return f"  mResumedActivity: ActivityRecord{{1 u0 {self.home()} t1}}", 0
        a = shlex.split(cmd)
        j = " ".join(a)
        if j == "getprop":
            return "\n".join(f"[{k}]: [{v}]" for k, v in self.props.items()), 0
        if a[0] == "getprop" and len(a) == 2:
            return self.props.get(a[1], ""), 0
        if a[:3] == ["pm", "list", "packages"]:
            flags = set(a[3:]) - {"--user", "0"}
            if "--apex-only" in flags:
                apex = [p for p in self.pkgs if p.startswith("com.google.mainline.")]
                return "\n".join(f"package:{p}" for p in apex), 0
            names = set(self.pkgs) if "-u" in flags else self.installed()
            if "-d" in flags:
                names = {p for p in names if p in self.disabled}
            if "-e" in flags:
                names = {p for p in names if p not in self.disabled}
            if "-s" in flags:
                names = {p for p in names if self.pkgs[p] == "system"}
            if "-3" in flags:
                names = {p for p in names if self.pkgs[p] == "user"}
            if "-f" in flags:
                return "\n".join(f"package:{self.path(p)}={p}" for p in sorted(names)), 0
            return "\n".join(f"package:{p}" for p in sorted(names)), 0
        if a[:4] == ["pm", "disable-user", "--user", "0"]:
            p = a[4]
            if p in self.protected:
                return (f"Exception occurred while executing 'disable-user':\njava.lang.SecurityException: "
                        f"Shell cannot change component state for {p} to 3"), 255
            self.disabled.add(p)
            return f"Package {p} new state: disabled-user", 0
        if a[:2] == ["pm", "enable"]:
            self.disabled.discard(a[2])
            return f"Package {a[2]} new state: enabled", 0
        if a[:5] == ["pm", "uninstall", "-k", "--user", "0"]:
            self.removed.add(a[5])
            return "Success", 0
        if a[:2] == ["pm", "uninstall"]:
            self.pkgs.pop(a[2], None)
            self.home_apps.pop(a[2], None)
            return "Success", 0
        if a[:3] == ["cmd", "package", "install-existing"]:
            self.removed.discard(a[3])
            return f"Package {a[3]} installed for user: 0", 0
        if a[:3] == ["pm", "install", "-r"]:
            self.pkgs["io.github.revivemydroid.launcher"] = "user"
            self.home_apps["io.github.revivemydroid.launcher"] = "io.github.revivemydroid.launcher/.HomeActivity"
            return "Success", 0
        if a[:3] == ["cmd", "package", "resolve-activity"] and "android.intent.category.HOME" in a:
            h = self.home()
            return (f"priority=0 preferredOrder=0 match=0x108000 specificIndex=-1 isDefault=true\n{h}" if h
                    else "No activity found"), 0
        if a[:3] == ["cmd", "package", "query-activities"] and "android.intent.category.HOME" in a:
            comps = [c for p, c in self.home_apps.items() if self.enabled(p)]
            comps.append("com.android.settings/.FallbackHome")
            return "\n".join(f"priority=0\n{c}" for c in comps), 0
        if a[:3] == ["cmd", "package", "resolve-activity"] and "android.intent.category.LAUNCHER" in a:
            p = a[-1]
            return (f"priority=0\n{p}/.Main", 0) if self.enabled(p) else ("No activity found", 0)
        if a[:3] == ["cmd", "package", "set-home-activity"]:
            self.preferred_home = a[3]
            return "Success", 0
        if a[:2] == ["cmd", "role"]:
            if a[2] == "get-role-holders":
                role = a[3].rsplit(".", 1)[1]
                holder = {"DIALER": "com.google.android.dialer", "SMS": "com.google.android.apps.messaging",
                          "HOME": (self.home() or "").split("/")[0]}.get(role, "")
                return holder, 0
            if a[2] == "add-role-holder":
                comp = self.home_apps.get(a[4])
                if comp:
                    self.preferred_home = comp
                return "", 0
        if a[:2] == ["telecom", "get-default-dialer"]:
            return "com.google.android.dialer", 0
        if j == "dumpsys webviewupdate":
            return "Current WebView package (name, version): (com.google.android.webview, 120.0)", 0
        if a[0] == "settings":
            ns = a[2] if len(a) > 2 else ""
            if a[1] == "get":
                return self.settings[ns].get(a[3], "null"), 0
            if a[1] == "put":
                self.settings[ns][a[3]] = a[4]
                return "", 0
            if a[1] == "delete":
                self.settings[ns].pop(a[3], None)
                return "Deleted 1 rows", 0
            if a[1] == "list":
                return "\n".join(f"{k}={v}" for k, v in sorted(self.settings[ns].items())), 0
        if a[0] == "device_config":
            if a[1] == "get":
                return self.device_config.get(f"{a[2]}/{a[3]}", "null"), 0
            if a[1] == "put":
                self.device_config[f"{a[2]}/{a[3]}"] = a[4]
                return "", 0
            if a[1] == "delete":
                self.device_config.pop(f"{a[2]}/{a[3]}", None)
                return "", 0
            if a[1] == "list":
                return "\n".join(f"{k}={v}" for k, v in self.device_config.items()), 0
        if a[:2] == ["cmd", "appops"] or a[0] == "appops":
            b = a[1:] if a[0] == "cmd" else a
            if b[1] == "get":
                v = self.appops.get((b[2], b[3]))
                return (f"{b[3]}: {v}" if v else "No operations."), 0
            if b[1] == "set":
                self.appops[(b[2], b[3])] = b[4]
                return "", 0
        if a[:2] == ["am", "get-standby-bucket"]:
            return str(self.buckets.get(a[2], 10)), 0
        if a[:2] == ["am", "set-standby-bucket"]:
            names = {"active": 10, "working_set": 20, "frequent": 30, "rare": 40, "restricted": 45}
            self.buckets[a[2]] = names[a[3]]
            return "", 0
        if a[:3] == ["cmd", "deviceidle", "whitelist"]:
            if len(a) == 3:
                return "\n".join(["system,com.google.android.gms,10100"]
                                 + [f"user,{p},10200" for p in sorted(self.whitelist)]), 0
            op, p = a[3][0], a[3][1:]
            (self.whitelist.add if op == "+" else self.whitelist.discard)(p)
            return f"{'Added' if op == '+' else 'Removed'}: {p}", 0
        if j == "cat /proc/meminfo":
            free = 1500000 + 100000 * len(self.disabled)
            return f"MemTotal:        2900000 kB\nMemFree:          200000 kB\nMemAvailable:    {free} kB\n" \
                   "Cached:           500000 kB\nSwapTotal:       1000000 kB\nSwapFree:         600000 kB", 0
        if a[0] == "ps":
            n = 40 - len(self.disabled)
            return "USER NAME\n" + "\n".join(["root init"] * 300 + [f"u0_a{i} app{i}" for i in range(n)]), 0
        if a[:2] == ["df", "-k"]:
            return ("Filesystem 1K-blocks Used Available Use% Mounted on\n"
                    "/dev/block/dm-5 25000000 20000000 5000000 80% /data"), 0
        if j == "cat /proc/uptime":
            return "5000.00 9000.00", 0
        if a[:2] == ["wm", "dismiss-keyguard"]:
            return "", 0
        if j == "cat /proc/loadavg":
            return "3.10 2.50 2.00 1/900 12345", 0
        if a[:3] == ["am", "start", "-W"]:
            return f"Starting: Intent\nStatus: ok\nLaunchState: COLD\nTotalTime: {900 - 20 * len(self.disabled)}\n" \
                   "WaitTime: 950\nComplete", 0
        if a[0] in ("input", "sync", "rm", "screencap", "reboot") or a[:2] == ["am", "force-stop"]:
            return "", 0
        if a[:2] == ["pm", "trim-caches"] or a[:3] == ["cmd", "package", "bg-dexopt-job"]:
            return "Success", 0
        return f"/system/bin/sh: {a[0]}: not found", 127
