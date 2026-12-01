# Known-package lists

`droidclean discover` reads every `.txt` here to sort what is installed on a phone. These are **not**
lists to apply blind: they are knowledge, one line per package, with a tag that says what kind of thing
it is. The tested, apply-as-is lists live in [`../devices/`](../devices/).

```
com.facebook.appmanager   # [preload] Facebook App Manager: installs and updates Facebook apps silently
# com.samsung.android.lool  # [caution] Device Care: battery and storage settings break without it
```

| Tag | Meaning | In the draft `discover` writes |
|---|---|---|
| `telemetry` | Analytics, diagnostics upload, usage profiling | active |
| `ads` | Ad delivery, "suggested apps", lock-screen ad carousels | active |
| `preload` | Invisible installer/stub services that pull in more apps | active |
| `carrier` | Carrier apps with no function the phone needs | active |
| `oem-dup` | OEM duplicate of something Android or Google already does (cleaner, feed page) | ask |
| `assistant` | Voice assistants and their wake-word services | ask |
| `cloud` | OEM cloud sync and backup | ask |
| `store` | OEM app/theme stores (disabling stops updates to that OEM's apps) | ask |
| `games` | Game launchers and game overlays | ask |
| `media` / `optional` | Ordinary apps someone might use | ask |
| `caution` | Known to break something on some firmware: the note says what | commented out |

A line that is commented out (`# com.x.y  # [tag] ...`) is known but left off on purpose.

## Adding a package

Only add names you have seen on a real device, with `dumpsys package <name>` or the app's own screen
telling you what it is. Say what breaks without it, if anything. When you are not sure, add it commented
out with `[caution]` and the reason.
