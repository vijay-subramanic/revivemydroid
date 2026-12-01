"""`droidclean bench`: measure the device so a before/after comparison shows what changed.

Metrics: available RAM, process counts, 1-minute load, free storage, cold-start time of a few apps
(median of N runs of `am start -W -S`), and, with --reboot, seconds from `reboot` to boot_completed.
Numbers move with what the phone happens to be doing, so take both measurements the same way: screen
on, on the home screen, a minute after unlocking.
"""
from __future__ import annotations

import contextlib
import json
import re
import statistics
import time
from pathlib import Path

from . import pm
from .device import Device, DeviceError
from .record import Session

DEFAULT_APPS = ["com.android.settings", "com.android.chrome", "com.google.android.dialer", "com.android.dialer",
                "com.google.android.contacts", "com.android.contacts", "com.google.android.apps.messaging",
                "com.android.mms", "com.google.android.calculator", "com.android.calculator2",
                "com.sec.android.app.popupcalculator", "com.miui.calculator"]


BOOT_SETTLE = 180
NOISE = 0.10


def meminfo(dev: Device) -> dict:
    vals = {}
    for m in re.finditer(r"^(\w+):\s+(\d+) kB", dev.sh("cat /proc/meminfo"), re.M):
        vals[m.group(1)] = int(m.group(2))
    total = vals.get("MemTotal", 0)
    avail = vals.get("MemAvailable", vals.get("MemFree", 0) + vals.get("Cached", 0))
    return {"mem_total_mb": round(total / 1024), "mem_available_mb": round(avail / 1024),
            "swap_used_mb": round((vals.get("SwapTotal", 0) - vals.get("SwapFree", 0)) / 1024)}


def processes(dev: Device) -> dict:
    out = dev.sh("ps -A -o USER,NAME" if dev.sdk >= 26 else "ps")
    rows = [line.split() for line in out.splitlines()[1:] if line.strip()]
    apps = [r for r in rows if r and re.match(r"u\d+_a\d+", r[0])]
    return {"processes": len(rows), "app_processes": len(apps)}


def storage(dev: Device) -> dict:
    out = dev.sh("df -k /data")
    line = out.strip().splitlines()[-1].split() if out.strip() else []
    nums = [x for x in line if x.isdigit()]
    if len(nums) >= 3:
        return {"data_free_mb": round(int(nums[2]) / 1024)}
    return {}


def loadavg(dev: Device) -> dict:
    parts = dev.sh("cat /proc/loadavg").split()
    try:
        return {"load_1m": float(parts[0])}
    except (IndexError, ValueError):
        return {}


def launch_component(dev: Device, pkg: str) -> str | None:
    out = dev.sh(f"cmd package resolve-activity --brief -a android.intent.action.MAIN "
                 f"-c android.intent.category.LAUNCHER {pkg}")
    comps = pm.components(out)
    return comps[-1] if comps else None


def cold_start(dev: Device, pkg: str, runs: int = 3) -> float | None:
    comp = launch_component(dev, pkg)
    if not comp:
        return None
    times = []
    for _ in range(runs):
        out = dev.sh(f"am start -W -S -n {comp}", timeout=60)
        m = re.search(r"TotalTime: (\d+)", out) or re.search(r"WaitTime: (\d+)", out)
        if m:
            times.append(int(m.group(1)))
        dev.run("input keyevent KEYCODE_HOME")
        time.sleep(1.5)
    dev.run(f"am force-stop {pkg}")
    return statistics.median(times) if times else None


def pick_apps(dev: Device, wanted: list[str] | None) -> list[str]:
    installed = pm.packages(dev, "-e")
    if wanted:
        return [p for p in wanted if p in installed]
    chosen = []
    for p in DEFAULT_APPS:
        if p in installed and p not in chosen:
            chosen.append(p)
        if len(chosen) == 3:
            break
    return chosen


def measure(dev: Device, apps: list[str] | None = None, runs: int = 3, reboot: bool = False,
            settle: int = 20) -> dict:
    result: dict = {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "sdk": dev.sdk}
    if reboot:
        print("Rebooting to time the boot ...", flush=True)
        dev.run("sync")
        start = time.monotonic()
        with contextlib.suppress(DeviceError):  # the connection drops as the device goes down
            dev.run("reboot", timeout=15, retry=False)
        time.sleep(5)
        dev.wait_for_boot()
        result["boot_seconds"] = round(time.monotonic() - start, 1)
        print(f"booted in {result['boot_seconds']} s", flush=True)
    wait_after_boot(dev)
    dev.run("input keyevent KEYCODE_WAKEUP")
    if dev.sdk >= 26:
        dev.run("wm dismiss-keyguard")  # a swipe lock only; a PIN still needs the user
    dev.run("input keyevent KEYCODE_HOME")
    time.sleep(settle)
    result.update(meminfo(dev))
    result.update(processes(dev))
    result.update(loadavg(dev))
    result.update(storage(dev))
    result["cold_start_ms"] = {}
    for p in pick_apps(dev, apps):
        print(f"cold-starting {p} x{runs} ...", flush=True)
        try:
            ms = cold_start(dev, p, runs)
        except DeviceError as e:
            print(f"  skipped {p}: {e}", flush=True)
            continue
        if ms is not None:
            result["cold_start_ms"][p] = ms
    if not result["cold_start_ms"]:
        print("warning: no app cold start could be measured. Is the phone locked with a PIN? Unlock it and run "
              "this again.", flush=True)
    return result


def uptime(dev: Device) -> float:
    try:
        return float(dev.sh("cat /proc/uptime").split()[0])
    except (IndexError, ValueError):
        return 0.0


def wait_after_boot(dev: Device, minimum: float = BOOT_SETTLE) -> None:
    """Android keeps compiling, syncing and restoring for a few minutes after boot; measuring then makes
    any change look worse. Wait until the device has been up for `minimum` seconds."""
    up = uptime(dev)
    if 0 < up < minimum:
        print(f"The device booted {up:.0f} s ago; waiting {minimum - up:.0f} s for boot-time work to settle ...",
              flush=True)
        time.sleep(minimum - up)


# Metric, label, and whether a bigger number is better.
METRICS = [("mem_available_mb", "Available RAM (MB)", True), ("processes", "Processes", False),
           ("app_processes", "App processes", False), ("load_1m", "Load (1 min)", False),
           ("swap_used_mb", "Swap used (MB)", False), ("data_free_mb", "Free storage (MB)", True),
           ("boot_seconds", "Boot time (s)", False)]


def compare(before: dict, after: dict) -> list[tuple[str, str, str, str]]:
    rows = []

    def row(label, b, a, higher_better):
        if b is None or a is None:
            return
        delta = a - b
        pct = f" ({delta / b * 100:+.0f}%)" if b else ""
        # Old phones vary run to run by more than most single tweaks change: call small moves noise.
        if not b or abs(delta / b) < NOISE:
            mark = " (within noise)" if delta else ""
        else:
            mark = " better" if (delta > 0) == higher_better else " worse"
        rows.append((label, f"{b:g}", f"{a:g}", f"{delta:+g}{pct}{mark}"))

    for key, label, hb in METRICS:
        row(label, before.get(key), after.get(key), hb)
    for app, b in before.get("cold_start_ms", {}).items():
        row(f"Cold start {app} (ms)", b, after.get("cold_start_ms", {}).get(app), False)
    return rows


def table(rows: list[tuple[str, str, str, str]]) -> str:
    out = ["| Metric | Before | After | Change |", "|---|---:|---:|---|"]
    out += [f"| {a} | {b} | {c} | {d} |" for a, b, c, d in rows]
    return "\n".join(out)


def find(sessions: list[Session], label: str) -> Path | None:
    for s in reversed(sessions):
        hits = sorted(s.path.glob(f"bench-{label}*.json"))
        if hits:
            return hits[-1]
    return None


def load(p: Path) -> dict:
    return json.loads(p.read_text())
