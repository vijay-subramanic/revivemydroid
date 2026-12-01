"""Package, role and settings queries shared by the commands."""
from __future__ import annotations

import re

from .device import Device

COMPONENT_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)+)/(\S+)$")
HOME_ARGS = "-a android.intent.action.MAIN -c android.intent.category.HOME"
# Apps that answer HOME without being a launcher anyone can use: setup wizards and the Settings
# FallbackHome placeholder shown while no launcher is enabled.
NOT_A_LAUNCHER_RE = re.compile(r"(setupwizard|setupwraith|provision|FallbackHome|\.settings/|"
                               r"CryptKeeper|ResolverActivity)", re.I)


def _pkgs(out: str) -> set[str]:
    return {line[8:].strip() for line in out.splitlines() if line.startswith("package:")}


def packages(dev: Device, flags: str = "") -> set[str]:
    """`pm list packages <flags>` for user 0 as a set of names."""
    return _pkgs(dev.sh(f"pm list packages {flags} --user 0".replace("  ", " ")))


def package_paths(dev: Device, flags: str = "") -> dict[str, str]:
    out = dev.sh(f"pm list packages -f {flags} --user 0".replace("  ", " "))
    paths = {}
    for line in out.splitlines():
        if line.startswith("package:") and "=" in line:
            path, _, name = line[8:].strip().rpartition("=")
            paths[name] = path
    return paths


def state(dev: Device) -> dict[str, set[str]]:
    everything = packages(dev, "-u")
    installed = packages(dev)
    paths = package_paths(dev, "-u")
    # Mainline modules ship inside APEX files and are updated by Google Play system updates; resource
    # overlays (RROs) restyle another package. Neither is an app, and neither is safe to switch off.
    apex = {p for p, path in paths.items() if path.startswith("/apex/")}
    if dev.sdk >= 29:
        apex |= packages(dev, "--apex-only")
    overlay = {p for p, path in paths.items() if "/overlay/" in path or "auto_generated_rro" in p}
    return {
        "installed": installed,
        "disabled": packages(dev, "-d"),
        "system": packages(dev, "-s"),
        "third_party": packages(dev, "-3"),
        "removed_for_user": everything - installed,
        "apex": apex,
        "overlay": overlay,
    }


def components(out: str) -> list[str]:
    found = []
    for line in out.splitlines():
        m = COMPONENT_RE.match(line.strip())
        if m:
            found.append(line.strip())
    return found


def home_owner(dev: Device) -> str | None:
    """The component that answers the Home button right now, or None if the device cannot say."""
    comps = components(dev.sh(f"cmd package resolve-activity --brief {HOME_ARGS}"))
    if comps and "ResolverActivity" not in comps[-1]:
        return comps[-1]
    if dev.sdk >= 29:
        holders = role_holders(dev, "HOME")
        if holders:
            return holders[0]
    return None


def home_candidates(dev: Device) -> list[str]:
    """Usable launchers (not wizards or placeholders) that can answer HOME right now."""
    comps = components(dev.sh(f"cmd package query-activities --brief {HOME_ARGS}"))
    return [c for c in comps if not NOT_A_LAUNCHER_RE.search(c)]


def role_holders(dev: Device, role: str) -> list[str]:
    if dev.sdk < 29:
        return []
    out = dev.run(f"cmd role get-role-holders android.app.role.{role}")
    if not out.ok:
        return []
    return [line.strip() for line in out.out.splitlines() if re.fullmatch(r"[\w.]+", line.strip())]


def pkg_of(component_or_pkg: str | None) -> str | None:
    if not component_or_pkg or component_or_pkg == "null":
        return None
    return component_or_pkg.split("/")[0]


def get_setting(dev: Device, ns: str, key: str) -> str | None:
    v = dev.sh(f"settings get {ns} {key}").strip()
    return None if v == "null" else v


def put_setting(dev: Device, ns: str, key: str, value: str | None) -> None:
    if value is None:
        dev.run(f"settings delete {ns} {key}")
    else:
        dev.run(f"settings put {ns} {key} {quote(value)}")


def quote(value: str) -> str:
    return "'" + value.replace("'", "'\\''") + "'"


def critical_roles(dev: Device) -> dict[str, str]:
    """Package -> the role it holds, for apps the phone cannot be without."""
    roles: dict[str, str] = {}
    home = pkg_of(home_owner(dev))
    if home:
        roles[home] = "home screen (launcher)"
    ime = pkg_of(get_setting(dev, "secure", "default_input_method"))
    if ime:
        roles[ime] = "keyboard (input method)"
    for role, label in (("DIALER", "phone app (dialer)"), ("SMS", "SMS app")):
        for p in role_holders(dev, role):
            roles.setdefault(p, label)
    if dev.sdk < 29:
        sms = get_setting(dev, "secure", "sms_default_application")
        if sms:
            roles.setdefault(sms, "SMS app")
        dialer = dev.sh("telecom get-default-dialer").strip()
        if re.fullmatch(r"[\w.]+\.[\w.]+", dialer):
            roles.setdefault(dialer, "phone app (dialer)")
    m = re.search(r"Current WebView package \(name, version\): \(([\w.]+),", dev.sh("dumpsys webviewupdate"))
    if m:
        roles.setdefault(m.group(1), "WebView provider (apps render web pages with it)")
    return roles
