"""`droidclean discover`: sort the installed packages and draft a debloat list to review.

Known packages come from lists/common/*.txt and lists/oem/*.txt, where each line carries a tag:

  removable (active in the draft):    telemetry, ads, preload, carrier
  ask the user first (commented out): oem-dup, assistant, cloud, store, games, media, optional
  known but risky (commented out):    caution, or any line commented out in the source list

System packages not in any list whose names look like analytics or ads are listed for review, never
added as active lines: a name says little about what a manufacturer package really does.
"""
from __future__ import annotations

import re
import time
from pathlib import Path

from . import lists, pm, safety
from .device import Device, device_info
from .paths import repo_dir

REMOVABLE = {"telemetry", "ads", "preload", "carrier"}
ASK = {"oem-dup", "assistant", "cloud", "store", "games", "media", "optional"}
HEURISTIC_RE = re.compile(r"(analytic|telemetry|tracker|tracking|feedback|bugreport|crashreport|diagnos|\.logger"
                          r"|\.ads?\b|adservice|\.msa\b|joyose|beacon|survey|promotion|recommend|\.stats?\b"
                          r"|facebook|\.dmp\b|ironsource|appmanager|appcloud|appselector)", re.I)


def known(lists_dir: Path | None = None) -> dict[str, tuple[lists.Entry, str]]:
    base = lists_dir or repo_dir("lists")
    found: dict[str, tuple[lists.Entry, str]] = {}
    for f in sorted(base.glob("**/*.txt")):
        for e in lists.parse(f.read_text(encoding="utf-8"), include_commented=True):
            if lists.PKG_RE.match(e.pkg):
                found.setdefault(e.pkg, (e, str(f.relative_to(base))))
    return found


def classify(dev: Device, lists_dir: Path | None = None) -> dict[str, list[tuple[str, str]]]:
    st = pm.state(dev)
    roles = pm.critical_roles(dev)
    db = known(lists_dir)
    groups: dict[str, list[tuple[str, str]]] = {k: [] for k in
                                                ("removable", "ask", "risky", "review", "critical", "disabled")}
    for p in sorted(st["installed"] | st["removed_for_user"]):
        if p in st["disabled"] or p in st["removed_for_user"]:
            groups["disabled"].append((p, "already disabled"))
            continue
        if p in roles:
            groups["critical"].append((p, roles[p]))
            continue
        if p in st["overlay"]:
            continue
        if p in st["apex"]:
            groups["critical"].append((p, "Mainline module (updated by Google Play system updates)"))
            continue
        if safety.core([p]):
            groups["critical"].append((p, "core Android / telephony / OEM framework"))
            continue
        if p in db:
            e, src = db[p]
            note = f"[{e.tag or 'untagged'}] {e.note} ({src})".strip()
            if not e.active or e.tag == "caution" or safety.risky([p]):
                groups["risky"].append((p, note))
            elif e.tag in REMOVABLE:
                groups["removable"].append((p, note))
            else:
                groups["ask"].append((p, note))
        elif p in st["system"] and HEURISTIC_RE.search(p):
            groups["review"].append((p, "name looks like analytics/ads; check `dumpsys package` first"))
    groups["third_party_count"] = [(str(len(st["third_party"])), "")]
    return groups


def draft(dev: Device, groups: dict) -> str:
    info = device_info(dev)
    out = [f"# {info['manufacturer']} {info['model']} ({info['device']}), Android {info['android']} "
           f"(SDK {info['sdk']}), {info['skin']}",
           f"# Fingerprint {info['fingerprint']}",
           f"# Drafted by `droidclean discover` on {time.strftime('%Y-%m-%d')}. REVIEW EVERY LINE before applying.",
           "#",
           "# Apply: droidclean debloat <this file>      Undo: droidclean restore --only debloat",
           "# Everything is DISABLED for user 0, not uninstalled. Comment out any line you want to keep.",
           "", "# --- Telemetry, ads, preloads and carrier apps (listed as removable in lists/) ---"]
    out += [f"{p:<55} # {n}" for p, n in groups["removable"]]
    out += ["", "# --- Ask the user: uncomment what they don't use ---"]
    out += [f"# {p:<53} # {n}" for p, n in groups["ask"]]
    out += ["", "# --- Known but risky on some firmware: only with a reason, and --allow-risky ---"]
    out += [f"# {p:<53} # {n}" for p, n in groups["risky"]]
    out += ["", "# --- Not in any list, name looks like analytics/ads: check before uncommenting ---"]
    out += [f"# {p:<53} # {n}" for p, n in groups["review"]]
    out += ["", "# --- Kept: the phone needs these ---"]
    out += [f"#   {p}: {n}" for p, n in groups["critical"]]
    return "\n".join(out) + "\n"


def print_groups(groups: dict) -> None:
    titles = {"removable": "Removable (telemetry, ads, preloads, carrier)", "ask": "Ask the user first",
              "risky": "Known but risky", "review": "Unlisted, name looks like analytics/ads",
              "critical": "Kept (core or role holders)", "disabled": "Already disabled"}
    for key, title in titles.items():
        items = groups[key]
        print(f"\n{title}: {len(items)}")
        for p, n in items[:200]:
            print(f"  {p:<55} {n}")
    print(f"\nThird-party apps you installed: {groups['third_party_count'][0][0]} "
          "(never debloated; see `droidclean background --suggest`)")
