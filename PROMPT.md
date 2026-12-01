# The prompt

Paste everything below the line into Claude Code (or another coding assistant with shell access), run
from a clone of this repo, with the phone connected by USB or on the same Wi-Fi. Fill in the model.

Before you start, on the phone: Settings → About phone → tap **Build number** seven times (on Xiaomi:
**MIUI version**; on Samsung: Software information → Build number), go back → Developer options → turn
on **USB debugging**. On Xiaomi also turn on **USB debugging (Security settings)**, or every `pm` and
`settings` command is refused. Keep the phone unlocked during the session.

---

I want to clean up my old Android phone/tablet so it runs faster: disable the bloatware, stop apps
running in the background that don't need to, apply safe performance tweaks, and measure the difference.
My device is: <MODEL HERE>. Work on the real device, step by step, and ask me before anything that
depends on how I use the phone.

Use this repo's `droidclean` CLI for everything that changes the device (`pip install -e .` in a venv
if `droidclean` is not on PATH), not hand-written `pm` or `settings` commands: it holds the safety
checks, the backup and the change record that `droidclean restore` undoes. If you are not in a clone of
this repo, clone `https://github.com/vijay-subramanic/revivemydroid` first and work from there.

Connect
- `droidclean connect`. Over USB, tell me when "Allow USB debugging?" will appear so I can accept it.
  Over Wi-Fi on Android 11+, ask me for the pairing code and port under Developer options → Wireless
  debugging → Pair device with pairing code, then `droidclean connect --pair <ip>:<pair port> --host
  <ip>:<connect port>`. On Android 10 and older over Wi-Fi, connect by USB once and run `adb tcpip 5555`.
- If the stock `adb` fails with "No route to host" on macOS while the port is open, that is macOS Local
  Network privacy: set `DROIDCLEAN_PY_ADB=1` and droidclean uses the Python ADB client instead.
- If it says Fire OS, explain that the launcher half won't work and debloating may be refused, and ask
  whether to go on. If there is no ADB at all (KaiOS, HarmonyOS NEXT), stop: nothing here applies.
- Note the Android version (SDK level) and skin that `connect` prints: several steps depend on them.

Back up and measure first
- `droidclean backup`. Nothing else runs until a backup exists; the tool enforces this.
- `droidclean bench --label before` (add `--reboot` if I agree to a reboot now, so boot time is compared
  too). Keep the phone on the home screen and don't use it while it measures.

Find the bloat
- `droidclean discover --out my-phone.txt`, then read the draft with me. It has four parts:
  removable (telemetry, ad services, preload installers, carrier junk: active), ask-the-user (OEM
  duplicates, assistants, cloud, stores, games, ordinary apps: commented out), risky (commented out),
  and unlisted packages whose names look like analytics (commented out).
- Ask me with a checklist which of the ask-the-user apps I use; uncomment only what I don't tick. Ask
  separately about: the voice assistant (Google app / Bixby / Jovi), the OEM app store (my OEM's own apps
  stop updating without it), OEM cloud backup, Samsung Pay / Google Wallet, and Find My Mobile.
- For an unlisted package, check it with `droidclean sh dumpsys package <name>` (activities, services,
  permissions) before suggesting it, and say what you found. Never launch a package to see what it is if
  its name says factory, test, diag or engineer mode.
- If `devices/<brand>-<model>/debloat.txt` exists for this exact model and build, show it to me and
  prefer it: it has been applied and reboot-checked on that phone.

Debloat
- `droidclean debloat my-phone.txt --batch 5 --screenshots shots/`. It refuses lists that touch core
  Android, telephony or OEM framework packages, and skips the current launcher, keyboard, dialer, SMS
  app and WebView provider. Don't work around a refusal by hand: tell me what was refused and why.
- After each run, check the screenshots, and ask me to open the dialer, the keyboard and one app I use
  daily. If anything broke, `droidclean restore --only debloat` and bisect with a smaller list.
- If every package is refused ("Shell cannot change component state" or a SecurityException), first
  check Xiaomi's "USB debugging (Security settings)". Otherwise offer `--uninstall-for-user`: it removes
  the app for user 0 only, and `droidclean restore` reinstalls it from the system image.
- Packages that look like telephony, carrier, setup or update plumbing are skipped unless
  `--allow-risky`: ask me before using it, one package at a time, and say what breaks if it is wrong.

Background
- `droidclean background --suggest bg.txt` drafts my installed apps, all commented out. Ask me which ones
  I rarely use and don't need instant notifications from (messaging apps arrive late when restricted),
  uncomment those, then `droidclean background bg.txt`.

Tweaks
- `droidclean tweaks --profile safe --dry-run`, show me the result, then apply it without `--dry-run`.
  The safe profile halves animations, stops background Wi-Fi/Bluetooth scanning for location, clears app
  caches and runs Android's idle-time compilation now (can take 5-30 minutes on an old phone; keep it
  plugged in).
- Offer `--profile aggressive` and explain the trade: no animations at all, and fewer apps kept in memory,
  so switching back to an app reloads it more often. Apply it only if I say yes.
- Offer ad-blocking DNS (`--profile private-dns-adguard`, Android 9+). Say that it doesn't block YouTube
  ads, and ask first whether my router already filters DNS (Pi-hole, AdGuard Home, NextDNS on the router):
  Private DNS goes around it. Check a browser still loads pages afterwards.

Launcher (optional)
- If the stock launcher is heavy (feeds, widgets, ads in the app drawer, or it lags), offer the bundled
  launcher: `droidclean launcher install`. It builds with Gradle if no APK is there (needs JDK 17+ and
  the Android SDK; Android Studio's bundled JBR works), installs it, makes it Home and checks what is on
  screen. The old launcher stays enabled as a fallback; don't disable it unless I ask.
- If Home did not switch, ask me to press Home and pick the new launcher with "Always".

Finish
- Wait 15 seconds after the last change (Android writes package state to disk about ten seconds after a
  change), then reboot: `droidclean sh reboot`. When it is back, check `droidclean sh pm list packages -d`
  against what was disabled: some firmware re-enables packages at boot. Note those rather than fighting.
- `droidclean bench --label after` (with `--reboot` if the before run had it), then `droidclean bench
  compare` and `droidclean report`. Show me the table. Be honest about noise: differences under ~10% in
  cold-start times are within run-to-run variation on an old phone.
- Tell me the undo command from the report (`droidclean restore`), and where the backup folder is.
- Switch off Wireless debugging if it was used, and remind me to switch USB debugging off and revoke the
  authorisation (Developer options → Revoke USB debugging authorizations) once I am happy.
- If this is a model with no `devices/` folder yet, offer to write one (`devices/README.md` says how) so
  the next person with this phone gets a tested list.
