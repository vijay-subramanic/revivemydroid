# revivemydroid

**Make an old Android phone or tablet fast again.** Disable the bloatware, stop apps running in the
background, apply safe performance tweaks, optionally swap in a tiny launcher, and measure the
difference. Over ADB, from a computer.

**No root. Nothing uninstalled. Everything recorded, and one command to undo it all.**

Inspired by [cleanyourtv](https://github.com/gathin23/cleanyourtv), which does the same for Android TVs.

## How it works

| Step | What happens |
|---|---|
| **Back up** | Package lists, every setting, system properties and role holders go to `backups/<serial>/<time>/`. Nothing else runs until a backup exists. |
| **Measure** | Available RAM, process counts, load, free storage, app cold-start times and, optionally, boot time. |
| **Debloat** | Telemetry, ad services, carrier junk and preload installers, plus whatever else you choose, are disabled with `pm disable-user`. Core Android, telephony and OEM framework packages are refused. |
| **Restrict** | Apps you keep but rarely use stop running in the background (app op, standby bucket, battery allowlist). |
| **Tweak** | Declarative profiles: shorter animations, no background location scanning, cleared caches, idle-time compilation run now, and optional DNS ad-blocking. |
| **Launcher** | Optional: a 55 KB home screen with a search box, an app grid and a dock. No feeds, widgets or network access. |
| **Compare** | The before and after numbers in one table, plus a Markdown report with the undo command. |

Every change goes into a change record **before** it is sent to the device, together with the value it
replaces, so `droidclean restore` can undo even a run that died halfway.

## Quick start: with a coding assistant

1. On the phone: Settings → About phone → tap **Build number** 7 times → Developer options → **USB
   debugging** on (on Xiaomi, also **USB debugging (Security settings)**).
2. On the computer: `git clone https://github.com/vijay-subramanic/revivemydroid && cd revivemydroid`,
   open it in Claude Code (or Codex, Gemini CLI, …), paste [`PROMPT.md`](PROMPT.md) and fill in the model.
3. Accept "Allow USB debugging?" on the phone, and answer the checklist: which apps you use, whether to
   keep the voice assistant, the OEM store, cloud backup and so on.

The assistant uses `droidclean` for every change, so the safety checks and the undo record are always in
the loop.

## Quick start: by hand

Needs Python 3.9+ and [Android platform-tools](https://developer.android.com/tools/releases/platform-tools)
(`brew install android-platform-tools`, or `apt install adb`). For a phone on Wi-Fi, the Python ADB
client that gets installed with the tool works without `adb`.

```sh
python3 -m venv .venv && . .venv/bin/activate && pip install -e .

droidclean connect                       # what is it?
droidclean backup                        # required first
droidclean bench --label before
droidclean discover --out my-phone.txt   # draft list: review every line
droidclean debloat my-phone.txt --pause  # batches of 5, waits between them
droidclean background --suggest bg.txt   # uncomment apps to restrict, then:
droidclean background bg.txt
droidclean tweaks --profile safe
droidclean launcher install              # optional
droidclean sh reboot                     # wait 15 s after the last change first
droidclean bench --label after
droidclean bench compare
droidclean report
```

Undo:

```sh
droidclean restore                       # everything in the latest session
droidclean restore --only debloat        # or: background, tweaks, launcher
droidclean restore --all                 # every session for this device
droidclean restore --record backups/<serial>/<time>
```

## What it will not do

- **Uninstall system apps.** Packages are disabled for user 0. With `--uninstall-for-user` (only when a
  device refuses to disable something), the app is removed for user 0 but stays in the system image, and
  `restore` reinstalls it.
- **Touch core packages.** `android`, System UI, Settings, Phone, Telecom, the providers, permission
  controller, package installer, network stack, WebView, Play Services, IMS/carrier config, and OEM
  framework packages such as `com.miui.securitycenter` (MIUI won't boot without it). A list naming one is
  refused as a whole. See [`revivemydroid/safety.py`](revivemydroid/safety.py).
- **Leave you without a launcher, keyboard, dialer or SMS app.** The current holder of each role is
  skipped. The launcher only goes when another one could take Home.
- **Run lists with anything but package names in them.** Each name goes into a shell command on the
  phone, so one bad line refuses the whole list.

## Commands

| Command | |
|---|---|
| `connect [--pair IP:PORT] [--host IP[:PORT]]` | Connect over USB or Wi-Fi and show model, Android version, skin |
| `backup` | Snapshot everything and open a session |
| `discover [--out FILE]` | Sort installed packages using [`lists/`](lists/) and draft a debloat list |
| `debloat LIST [--batch N] [--pause] [--screenshots DIR] [--dry-run]` | Disable a list's packages |
| `background LIST \| --suggest [FILE]` | Restrict apps in the background |
| `tweaks [--profile safe\|aggressive\|private-dns-adguard] [--list] [--dry-run]` | Apply a profile from [`tweaks/`](tweaks/) |
| `launcher build\|install\|set-home` | The bundled launcher, or make any launcher Home |
| `bench [--label L] [--reboot] [--apps a,b]` / `bench compare` | Measure, and compare before and after |
| `restore [--only GROUP] [--all] [--record DIR]` | Undo |
| `report` | Markdown summary with the before/after table |
| `sh CMD…` / `screenshot [FILE]` | Shell and screenshots over the same connection |

Device selection: `--serial`, or `--host ip[:port]`, or `$DEVICE_SERIAL` / `$DEVICE_HOST`, or the only
attached device.

## Supported devices

Android 7.0 (SDK 24) and newer phones and tablets: Samsung One UI, Xiaomi MIUI/HyperOS, Oppo ColorOS,
Realme UI, OnePlus OxygenOS, Vivo Funtouch/OriginOS, Huawei/Honor EMUI, Motorola, LG, Sony, Nokia and
stock Android. Some features need newer versions:

| Feature | Needs |
|---|---|
| Debloat, restore | Android 7+ (5-6 mostly work, but the Home guard can't check anything) |
| App op background restriction | 7+ (`RUN_IN_BACKGROUND`), 9+ (`RUN_ANY_IN_BACKGROUND`) |
| Standby buckets | 9+ (`rare`), 11+ (`restricted`) |
| Private DNS ad-blocking | 9+ |
| Launcher | 7+ |

Fire OS: debloating partly works, the launcher can't take Home. Android TV: use
[cleanyourtv](https://github.com/gathin23/cleanyourtv).

Tested per-device lists live in [`devices/`](devices/). Add yours: see [`devices/README.md`](devices/README.md).

## Docs

- [PROMPT.md](PROMPT.md): the prompt for coding assistants
- [docs/TWEAKS.md](docs/TWEAKS.md): what each tweak does, and why some popular ones aren't here
- [docs/BENCHMARK.md](docs/BENCHMARK.md): what is measured and how to read it
- [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md): refusals, boot loops, Home not switching
- [docs/DOS-AND-DONTS.md](docs/DOS-AND-DONTS.md)
- [CONTRIBUTING.md](CONTRIBUTING.md)

## License

MIT. The launcher uses only the Android framework, with no third-party code.
