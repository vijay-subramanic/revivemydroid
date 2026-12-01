# Tweaks

Profiles live in [`tweaks/`](../tweaks/) as JSON. `droidclean tweaks --profile <name>` applies one, and
`droidclean restore --only tweaks` puts every changed value back. A profile can `extend` another.

## safe

| Change | Why | Cost |
|---|---|---|
| Window, transition and animator scales 1.0 → 0.5 | Every screen change waits half as long. The single most noticeable change on an old phone | None |
| `wifi_scan_always_enabled` → 0 | Stops Wi-Fi scanning for location while Wi-Fi is off | Location is slightly less precise indoors |
| `ble_scan_always_enabled` → 0 | Stops Bluetooth scanning for location while Bluetooth is off | Same |
| `pm trim-caches 999G` | Frees every app's cache on a nearly full phone; a full `/data` slows everything | Apps rebuild caches (a few slower first launches) |
| `cmd package bg-dexopt-job` | Runs the compilation Android normally waits for an idle, charging night to do | 5-30 minutes of CPU; keep it plugged in |

## aggressive (extends safe)

| Change | Why | Cost |
|---|---|---|
| Animation scales → 0 | No animations at all | A few apps show frozen spinners; transitions feel abrupt |
| `max_cached_processes` → 16 (`activity_manager_constants` on 8-9, `device_config` on 10+) | Fewer apps kept in memory, less memory pressure and swap | Switching back to an app reloads it more often |
| `cached_apps_freezer` → enabled (11+) | Cached apps get no CPU at all | Already on by default on many 12+ phones |

On Android 10+ Google Play Services can sync `device_config` values back from the server. If
`max_cached_processes` reverts, that is why. It is not a failure of the tool.

## private-dns-adguard (opt-in)

Sets Private DNS to `dns.adguard-dns.com` (Android 9+). It blocks most ad and tracker domains in every app.
It doesn't block YouTube ads. Skip it if your router already filters DNS (Pi-hole, AdGuard Home, NextDNS):
Private DNS goes around the router. Undo: `droidclean restore --only tweaks`.

## Deliberately not included

| Popular tweak | Why not |
|---|---|
| Forcing GPU rendering, `debug.hwui.renderer`, `debug.composition.type` | Most of these are ignored on modern Android or need a reboot. Wrong values cause visual glitches, and `setprop debug.*` doesn't survive a reboot anyway |
| "RAM boosters", task killers | Android relaunches what you kill, which costs more battery and CPU than leaving it cached |
| `cmd package compile -m speed -a` | Uses far more storage than `speed-profile`, which old phones don't have |
| Background process limit (Developer options) | There is no stable shell interface, and it resets at reboot |
| Disabling `com.google.android.gms` components | Push notifications, location and sign-in break in ways that are hard to trace |
| `settings put global zram_enabled 0` | zram is what keeps a 2 GB phone usable |

## Writing a profile

```json
{
 "name": "mine",
 "extends": "safe",
 "settings": [{"ns": "global", "key": "...", "value": "...", "min_sdk": 26, "max_sdk": 33, "why": "..."}],
 "device_config": [{"namespace": "...", "key": "...", "value": "...", "min_sdk": 29, "why": "..."}],
 "actions": [{"id": "...", "cmd": "...", "min_sdk": 24, "timeout": 600, "why": "..."}]
}
```

Keys and values are checked against a conservative character set before anything is sent. Actions run
as given and have nothing to undo, so keep them to commands that only clear or rebuild state.
