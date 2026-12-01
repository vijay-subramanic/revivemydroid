"""`droidclean report`: a Markdown summary of a session."""
from __future__ import annotations

from . import bench
from .record import Session


def build(session: Session, sessions: list[Session]) -> str:
    info = session.info()
    changes = session.changes()
    live = [c for c in changes if not c.get("restored") and not c.get("failed")]
    out = [f"# droidclean report: {info.get('manufacturer', '')} {info.get('model', '')}".rstrip(), "",
           f"Android {info.get('android')} (SDK {info.get('sdk')}), {info.get('skin')}, `{info.get('device')}`  ",
           f"Session `{session.path}`", ""]
    pkgs = [c for c in live if c["kind"] == "pkg"]
    if pkgs:
        out += [f"## Disabled packages ({len(pkgs)})", ""]
        out += [f"- `{c['pkg']}`" + (" (removed for user 0)" if c.get("action") == "uninstall" else "") for c in pkgs]
        out.append("")
    bg = sorted({c["pkg"] for c in live if c["kind"] in ("appops", "bucket", "deviceidle")})
    if bg:
        out += [f"## Restricted in the background ({len(bg)})", ""] + [f"- `{p}`" for p in bg] + [""]
    st = [c for c in live if c["kind"] in ("setting", "device_config")]
    if st:
        out += ["## Settings changed", "", "| Setting | Before | After |", "|---|---|---|"]
        for c in st:
            name = f"{c['ns']} {c['key']}" if c["kind"] == "setting" else f"device_config {c['namespace']}/{c['key']}"
            out.append(f"| `{name}` | {c['before']} | {c['after']} |")
        out.append("")
    acts = [c for c in live if c["kind"] == "action"]
    if acts:
        out += ["## One-off actions", ""] + [f"- `{c['cmd']}`" for c in acts] + [""]
    home = [c for c in live if c["kind"] == "home"]
    if home:
        out += ["## Launcher", "", f"Home: `{home[-1]['before']}` → `{home[-1]['after']}`", ""]
    failed = [c for c in changes if c.get("failed")]
    if failed:
        out += ["## Refused by the device", ""] + [f"- `{c['pkg']}`: {c['failed']}" for c in failed] + [""]
    b, a = bench.find(sessions, "before"), bench.find(sessions, "after")
    if b and a:
        out += ["## Before and after", "", bench.table(bench.compare(bench.load(b), bench.load(a))), ""]
    out += ["## Undo", "", "```", f"droidclean restore --record {session.path}", "```", ""]
    return "\n".join(out)
