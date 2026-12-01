"""`droidclean launcher build|install|set-home`: the bundled lightweight launcher."""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

from . import pm
from .device import Device, DeviceError
from .paths import repo_dir
from .record import Session
from .restore import set_home as _set_home

PACKAGE = "io.github.revivemydroid.launcher"
COMPONENT = f"{PACKAGE}/.HomeActivity"
APK = Path("app/build/outputs/apk/debug/app-debug.apk")
JBR = ["/Applications/Android Studio.app/Contents/jbr/Contents/Home",
       str(Path.home() / "Applications/Android Studio.app/Contents/jbr/Contents/Home"),
       "/opt/android-studio/jbr", str(Path.home() / "android-studio/jbr"),
       r"C:\Program Files\Android\Android Studio\jbr"]


def java_home() -> str | None:
    if os.environ.get("JAVA_HOME"):
        return os.environ["JAVA_HOME"]
    for j in JBR:
        if Path(j, "bin").is_dir():
            return j
    try:
        out = subprocess.run(["/usr/libexec/java_home"], capture_output=True, text=True, timeout=10)
        if out.returncode == 0 and out.stdout.strip():
            return out.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return None


def build() -> Path:
    src = repo_dir("launcher")
    jh = java_home()
    if not jh:
        raise DeviceError("no JDK found: install JDK 17+ (or Android Studio, whose bundled JBR works) and set "
                          "JAVA_HOME. The launcher also needs the Android SDK (ANDROID_HOME or local.properties).")
    env = {**os.environ, "JAVA_HOME": jh}
    if not env.get("ANDROID_HOME") and not (src / "local.properties").is_file():
        for sdk in (Path.home() / "Library/Android/sdk", Path.home() / "Android/Sdk"):
            if sdk.is_dir():
                env["ANDROID_HOME"] = str(sdk)
                break
    gradlew = src / ("gradlew.bat" if os.name == "nt" else "gradlew")
    print(f"Building the launcher with JAVA_HOME={jh} ...", flush=True)
    p = subprocess.run([str(gradlew), "--no-daemon", "-q", "assembleDebug"], cwd=src, env=env)
    if p.returncode != 0:
        raise DeviceError("launcher build failed (see the Gradle output above)")
    apk = src / APK
    print(f"Built {apk} ({apk.stat().st_size // 1024} KB)")
    return apk


def install(dev: Device, session: Session, apk: Path) -> None:
    if dev.sdk < 24:
        raise DeviceError(f"the launcher needs Android 7 (SDK 24); this device is SDK {dev.sdk}")
    was_installed = PACKAGE in pm.packages(dev)
    remote = "/data/local/tmp/droidclean-launcher.apk"
    dev.push(str(apk), remote)
    # `pm install` over the shell, not `adb install`: on Android 14 the latter can wait on an
    # on-screen confirmation forever.
    r = dev.run(f"pm install -r {remote}", timeout=300)
    dev.run(f"rm -f {remote}")
    if "Success" not in r.out:
        raise DeviceError(f"install failed: {r.out.strip()}")
    if not was_installed:
        session.add({"kind": "install", "pkg": PACKAGE})
    print(f"Installed {PACKAGE}")


def set_home(dev: Device, session: Session, component: str = COMPONENT) -> bool:
    before = pm.home_owner(dev)
    if before == component:
        print(f"{component} is already Home")
        return True
    session.add({"kind": "home", "before": before, "after": component})
    _set_home(dev, component)
    dev.run("input keyevent KEYCODE_HOME")
    time.sleep(2)
    # resolve-activity and set-home-activity can both say yes while Home still opens something else:
    # only what is resumed on screen counts.
    resumed = dev.sh("dumpsys activity activities | grep -E 'mResumedActivity|topResumedActivity|ResumedActivity:'")
    ok = pm.pkg_of(component) in resumed
    if ok:
        print(f"Home is now {component} (was {before}). The old launcher stays installed and enabled.")
    else:
        print(f"Home did not switch: the screen shows\n{resumed.strip()}\nPress Home on the phone and pick "
              f"the new launcher with 'Always', or undo with `droidclean restore --only launcher`.",
              file=sys.stderr)
    return ok
