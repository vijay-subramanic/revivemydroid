"""ADB transport.

The system `adb` is used when it can be found (PATH, $ANDROID_HOME, the usual SDK folders). Without it,
a device reachable over the network is driven with the pure-Python `adb-shell` package instead, which
also gets around macOS Local Network privacy blocking a stock adb binary ("No route to host").

Every shell call goes through `Device.run`, which returns the output and the remote exit status. The
status is read from a marker echoed after the command, so both transports and old adbd versions (which
do not pass the exit status through) behave the same.
"""
from __future__ import annotations

import contextlib
import os
import re
import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

RC_MARK = "__droidclean_rc="
_RC_RE = re.compile(r"\n?" + RC_MARK + r"(\d+)\s*$")


class DeviceError(RuntimeError):
    pass


@dataclass
class Result:
    out: str
    rc: int

    @property
    def ok(self) -> bool:
        return self.rc == 0


def find_adb() -> str | None:
    found = shutil.which("adb")
    if found:
        return found
    homes = [os.environ.get("ANDROID_HOME"), os.environ.get("ANDROID_SDK_ROOT"),
             str(Path.home() / "Library/Android/sdk"), str(Path.home() / "Android/Sdk"),
             str(Path(os.environ.get("LOCALAPPDATA", "")) / "Android/Sdk")]
    for home in homes:
        if not home:
            continue
        for name in ("adb", "adb.exe"):
            p = Path(home) / "platform-tools" / name
            if p.is_file() and os.access(p, os.X_OK):
                return str(p)
    return None


class Device:
    """Base class: subclasses implement `_raw_shell`, `push`, `pull` and `install`."""

    serial: str = "?"

    def __init__(self) -> None:
        self._props: dict[str, str] | None = None

    # -- transport ---------------------------------------------------------------------------
    def _raw_shell(self, cmd: str, timeout: float, retry: bool = True) -> str:
        raise NotImplementedError

    def push(self, local: str, remote: str) -> None:
        raise NotImplementedError

    def pull(self, remote: str, local: str) -> None:
        raise NotImplementedError

    def screencap(self, local: str) -> None:
        remote = "/data/local/tmp/droidclean-screen.png"
        self.run(f"screencap -p {remote}")
        self.pull(remote, local)
        self.run(f"rm -f {remote}")

    def reconnect(self) -> None:
        pass

    # -- shell helpers -----------------------------------------------------------------------
    def run(self, cmd: str, timeout: float = 120, retry: bool = True) -> Result:
        """`retry=False` for a command that must not run twice, such as `reboot`."""
        raw = self._raw_shell(f"{cmd}; echo {RC_MARK}$?", timeout, retry)
        raw = raw.replace("\r\n", "\n")
        m = _RC_RE.search(raw)
        if not m:
            return Result(raw.strip("\n"), 255)
        return Result(raw[: m.start()].strip("\n"), int(m.group(1)))

    def sh(self, cmd: str, timeout: float = 120) -> str:
        return self.run(cmd, timeout).out

    def getprop(self, name: str) -> str:
        if self._props is None:
            self._props = parse_getprop(self.sh("getprop"))
        return self._props.get(name, "")

    @property
    def device_id(self) -> str:
        """The phone's own serial number. Backups are filed under it, so a phone keeps its sessions whether it
        is reached over USB (`ZX1234`), Wireless debugging (`192.168.1.5:41234`, a new port every time) or
        `adb tcpip` (`192.168.1.5:5555`)."""
        return self.getprop("ro.serialno") or self.getprop("ro.boot.serialno") or self.serial

    @property
    def sdk(self) -> int:
        try:
            return int(self.getprop("ro.build.version.sdk"))
        except ValueError:
            return 0

    def wait_for_boot(self, timeout: float = 300) -> float:
        """Poll until sys.boot_completed=1; returns the seconds waited."""
        start = time.monotonic()
        while time.monotonic() - start < timeout:
            try:
                self.reconnect()
                if self.sh("getprop sys.boot_completed", timeout=10).strip() == "1":
                    self._props = None
                    return time.monotonic() - start
            except Exception:
                pass
            time.sleep(2)
        raise DeviceError(f"device did not finish booting within {timeout:.0f}s")


def parse_getprop(text: str) -> dict[str, str]:
    props = {}
    for m in re.finditer(r"^\[([^\]]+)\]: \[(.*)\]$", text, re.M):
        props[m.group(1)] = m.group(2)
    return props


class AdbDevice(Device):
    """Drives the device through the system adb binary."""

    def __init__(self, adb: str, serial: str) -> None:
        super().__init__()
        self.adb = adb
        self.serial = serial

    def _adb(self, *args: str, timeout: float = 120, check: bool = True) -> subprocess.CompletedProcess:
        try:
            p = subprocess.run([self.adb, "-s", self.serial, *args], capture_output=True, text=True,
                               timeout=timeout, errors="replace")
        except subprocess.TimeoutExpired as e:
            raise DeviceError(f"adb {' '.join(args[:2])} timed out after {timeout:.0f}s") from e
        if check and p.returncode != 0:
            raise DeviceError((p.stderr or p.stdout).strip() or f"adb {args[0]} failed")
        return p

    def _raw_shell(self, cmd: str, timeout: float, retry: bool = True) -> str:
        # No exit marker means the connection dropped, not that the command failed (a loose USB cable,
        # the adb server restarting, the device going `offline` for a moment). Wait for the device and
        # send the command again: the pm, settings and appops commands droidclean sends set a state,
        # so sending one twice does no harm.
        attempts = 3 if retry else 1
        for attempt in range(attempts):
            p = self._adb("shell", cmd, timeout=timeout, check=False)
            if RC_MARK in p.stdout:
                return p.stdout
            if attempt < attempts - 1:
                self.reconnect()
                with contextlib.suppress(subprocess.TimeoutExpired):
                    subprocess.run([self.adb, "-s", self.serial, "wait-for-device"], capture_output=True, timeout=60)
                time.sleep(2)
        raise DeviceError((p.stderr or p.stdout).strip() or "adb shell failed")

    def push(self, local: str, remote: str) -> None:
        self._adb("push", local, remote, timeout=600)

    def pull(self, remote: str, local: str) -> None:
        self._adb("pull", remote, local, timeout=600)

    def screencap(self, local: str) -> None:
        p = subprocess.run([self.adb, "-s", self.serial, "exec-out", "screencap", "-p"],
                           capture_output=True, timeout=60)
        if p.returncode != 0 or not p.stdout.startswith(b"\x89PNG"):
            return super().screencap(local)
        Path(local).write_bytes(p.stdout)

    def reconnect(self) -> None:
        if ":" in self.serial:
            with contextlib.suppress(subprocess.TimeoutExpired):
                subprocess.run([self.adb, "connect", self.serial], capture_output=True, timeout=15)


class AdbShellDevice(Device):
    """Drives a network device through the adb-shell package (no adb binary needed)."""

    def __init__(self, host: str, port: int) -> None:
        super().__init__()
        self.host, self.port = host, port
        self.serial = f"{host}:{port}"
        self._dev = None
        self.reconnect()

    def reconnect(self) -> None:
        try:
            from adb_shell.adb_device import AdbDeviceTcp
            from adb_shell.auth.keygen import keygen
            from adb_shell.auth.sign_pythonrsa import PythonRSASigner
        except ImportError as e:
            raise DeviceError("no adb binary found and the adb-shell package is not installed: "
                              "pip install 'adb-shell' rsa, or install Android platform-tools") from e
        key = Path.home() / ".android" / "adbkey"
        if not key.exists():
            key.parent.mkdir(parents=True, exist_ok=True)
            keygen(str(key))
        signer = PythonRSASigner(Path(str(key) + ".pub").read_text(), key.read_text())
        dev = AdbDeviceTcp(self.host, self.port, default_transport_timeout_s=10)
        print(f"Connecting to {self.serial}: accept \"Allow USB debugging?\" on the device if it asks.")
        dev.connect(rsa_keys=[signer], auth_timeout_s=60)
        self._dev = dev

    def _raw_shell(self, cmd: str, timeout: float, retry: bool = True) -> str:
        return self._dev.shell(cmd, timeout_s=timeout, read_timeout_s=timeout, decode=True) or ""

    def push(self, local: str, remote: str) -> None:
        self._dev.push(local, remote, read_timeout_s=600)

    def pull(self, remote: str, local: str) -> None:
        self._dev.pull(remote, local, read_timeout_s=600)


def _adb_devices(adb: str, wait: float = 15) -> list[str]:
    """Serials in the `device` state. A device that is `offline` (just plugged in, or the adb server has
    just started) usually comes up within seconds, so wait for it rather than report nothing attached."""
    subprocess.run([adb, "start-server"], capture_output=True, timeout=30)
    deadline = time.monotonic() + wait
    while True:
        out = subprocess.run([adb, "devices"], capture_output=True, text=True, timeout=20).stdout
        serials, pending = [], []
        for line in out.splitlines()[1:]:
            parts = line.split()
            if len(parts) < 2:
                continue
            if parts[1] == "device":
                serials.append(parts[0])
            elif parts[1] in ("offline", "authorizing", "unauthorized"):
                pending.append((parts[0], parts[1]))
        if serials or not pending:
            return serials
        if time.monotonic() > deadline:
            serial, why = pending[0]
            if why == "unauthorized":
                raise DeviceError(f"{serial} is unauthorized: accept \"Allow USB debugging?\" on the device")
            raise DeviceError(f"{serial} stays {why}: unplug and replug it, or toggle USB debugging")
        time.sleep(1)


def split_host(host: str) -> tuple[str, int]:
    if re.fullmatch(r"[^:\s]+:\d+", host):
        h, p = host.rsplit(":", 1)
        return h, int(p)
    return host, 5555


def open_device(serial: str | None = None, host: str | None = None) -> Device:
    """Open the device named by --serial/--host or $DEVICE_SERIAL/$DEVICE_HOST, else the only one attached."""
    serial = serial or os.environ.get("DEVICE_SERIAL")
    host = host or os.environ.get("DEVICE_HOST")
    adb = find_adb()
    if host:
        h, port = split_host(host)
        if adb and not os.environ.get("DROIDCLEAN_PY_ADB"):
            p = subprocess.run([adb, "connect", f"{h}:{port}"], capture_output=True, text=True, timeout=30)
            if "connected" in p.stdout and "cannot" not in p.stdout:
                return AdbDevice(adb, f"{h}:{port}")
            print(f"adb connect failed ({p.stdout.strip() or p.stderr.strip()}); trying the Python client.")
        return AdbShellDevice(h, port)
    if not adb:
        raise DeviceError("no adb binary found: install Android platform-tools, or use --host <ip> for a "
                          "device on the network (the Python adb-shell client needs no adb binary)")
    serials = _adb_devices(adb)
    if serial:
        return AdbDevice(adb, serial)
    if not serials:
        raise DeviceError("no device attached: plug it in with USB debugging on, or pass --host <ip>")
    if len(serials) > 1:
        raise DeviceError(f"several devices attached ({', '.join(serials)}): pick one with --serial")
    return AdbDevice(adb, serials[0])


SKINS = [
    ("ro.miui.ui.version.name", "MIUI/HyperOS"),
    ("ro.mi.os.version.name", "HyperOS"),
    ("ro.build.version.oneui", "One UI"),
    ("ro.build.version.emui", "EMUI"),
    ("ro.build.version.magic", "MagicOS"),
    ("ro.build.version.oplusrom", "ColorOS/OxygenOS"),
    ("ro.build.version.opporom", "ColorOS"),
    ("ro.vivo.os.version", "Funtouch/OriginOS"),
    ("ro.build.version.realmeui", "realme UI"),
    ("ro.oxygen.version", "OxygenOS"),
    ("ro.lge.swversion", "LG UX"),
    ("ro.build.version.joyui", "JoyUI"),
]


def device_info(dev: Device) -> dict:
    skin = "stock-like"
    for prop, name in SKINS:
        v = dev.getprop(prop)
        if v:
            skin = f"{name} {v}".strip()
            break
    if dev.getprop("ro.build.version.name").startswith("Fire OS") or dev.getprop("ro.product.manufacturer") == "Amazon":
        skin = "Fire OS"
    chars = dev.getprop("ro.build.characteristics")
    return {
        "serial": dev.device_id,
        "connection": dev.serial,
        "manufacturer": dev.getprop("ro.product.manufacturer"),
        "brand": dev.getprop("ro.product.brand"),
        "model": dev.getprop("ro.product.model"),
        "device": dev.getprop("ro.product.device"),
        "android": dev.getprop("ro.build.version.release"),
        "sdk": dev.sdk,
        "skin": skin,
        "form": "tablet" if "tablet" in chars else ("tv" if "tv" in chars else "phone"),
        "fingerprint": dev.getprop("ro.build.fingerprint"),
        "adb_secure": dev.getprop("ro.adb.secure"),
    }
