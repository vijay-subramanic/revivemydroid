"""What droidclean refuses to touch.

CORE: disabling any of these can stop the phone booting, or break calls, SMS or app installs. A list
that names one is refused as a whole, with no override: take the line out and run it again.

RISKY: packages whose names suggest telephony, carrier or setup plumbing. They are left out of a run
unless `--allow-risky` is passed, after the user has been asked.

Role holders (the current launcher, keyboard, dialer, SMS app, WebView provider) are skipped at run
time rather than refused, because which app holds a role differs per phone: see `pm.critical_roles`.
"""
from __future__ import annotations

import re

CORE_RE = re.compile(
    r"^("
    r"android|android\.ext\.(services|shared)"
    r"|com\.android\.(systemui|shell|phone|settings|server\.telecom|location\.fused|keychain|externalstorage"
    r"|inputdevices|bluetooth|ims|carrierconfig|networkstack.*|wifi\..*|cellbroadcast.*|sdksandbox|webview"
    r"|providers\..*)"
    r"|com\.(google\.)?android\.(permissioncontroller|packageinstaller|ext\.services|ext\.shared|modulemetadata"
    r"|networkstack.*|sdksandbox|captiveportallogin|cellbroadcast.*|webview|trichromelibrary.*|overlay\.modules.*)"
    r"|com\.google\.android\.(gms|gsf)"
    # Version holders for the Play system update train: ordinary system apps, not APEX files.
    r"|com\.google\.mainline\..*"
    # OEM framework and security packages the system will not boot or run apps without.
    r"|com\.miui\.(securitycenter|securitycore|core|rom|system)|com\.xiaomi\.(misettings)"
    r"|com\.samsung\.android\.providers\.media|com\.sec\.android\.provider\..*"
    r"|com\.sec\.imsservice|com\.samsung\.android\.(ims|imsservice)"
    r"|com\.huawei\.(systemserver|systemmanager)|com\.hihonor\.systemserver"
    r"|com\.(coloros|oplus|oppo)\.(safecenter|securitypermission)"
    r"|org\.codeaurora\.ims|com\.mediatek\.ims|com\.qualcomm\.qti\.(ims|telephonyservice)"
    r")$"
)
# Providers that are fine to disable: an empty calendar or dictionary does not stop the phone booting.
CORE_OK_RE = re.compile(r"^com\.android\.providers\.(calendar|userdictionary|partnerbookmarks)$")

RISKY_RE = re.compile(r"(\.ims\b|telephony|carrier|\.stk$|\.radio|modem|setupwizard|provision|framework"
                      r"|overlay|\.biometrics|fingerprint|faceunlock|\.keyguard|lockscreen|\.ota\b|update)",
                      re.I)

# Never restricted in the background either: push, sync and the store all stop working without them.
NO_BACKGROUND_RE = re.compile(r"^(com\.google\.android\.(gms|gsf)|com\.android\.vending"
                              r"|com\.android\.(systemui|phone|bluetooth|shell))$")

PLAY_STORE = "com.android.vending"


def core(pkgs: list[str]) -> list[str]:
    return [p for p in pkgs if CORE_RE.match(p) and not CORE_OK_RE.match(p)]


def risky(pkgs: list[str]) -> list[str]:
    return [p for p in pkgs if RISKY_RE.search(p) and not CORE_RE.match(p)]
