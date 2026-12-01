# Troubleshooting

## Every `pm` or `settings` command is refused

- **Xiaomi/Redmi/POCO:** turn on Developer options → **USB debugging (Security settings)**. It needs a
  SIM and a Mi account sign-in on some versions.
- **Oppo/Realme/OnePlus (ColorOS):** turn on **Disable permission monitoring** in Developer options.
- **"Shell cannot change component state for X to 3":** the OEM protects that package. Leave it, or try
  `--uninstall-for-user`, which removes it for user 0 only and stays restorable.
- **Fire OS 5:** every route is refused. Nothing can be done over ADB there.

## The phone boot-loops after a debloat

1. Wait: the first boot after a big change can take several minutes while Android re-optimises apps.
2. If it keeps looping and ADB comes up during boot (it often does), run `droidclean restore`. It works
   as soon as `adb devices` shows the phone, even before the boot finishes.
3. If ADB never comes up: boot to recovery and wipe data. Disabled packages live in `/data`, so a factory
   reset re-enables everything, and so does any reset.
4. Open an issue with the list you applied, so the package can go into the core list in `safety.py`.

## Home did not switch to the new launcher

- Press Home: Android may ask which launcher to use. Pick **Revive Home** and **Always**.
- Some OEM skins (MIUI before 12.5, some ColorOS builds) only accept a third-party Home from Settings →
  Apps → Default apps → Home app.
- `droidclean restore --only launcher` puts the old Home back and uninstalls the launcher.

## Packages came back after a reboot

Some firmware re-enables packages from its own list at every boot. Note those in your device list's
header. Re-disabling them after every boot isn't worth it.

## `adb` says "No route to host" on macOS

macOS Local Network privacy is blocking the adb binary. Set `DROIDCLEAN_PY_ADB=1` to use the Python ADB
client instead.

## Device keeps going `offline`

Try a different USB cable or port, preferably a data cable straight into the computer. droidclean waits
for the device and re-sends a command whose connection dropped (never `reboot`), but a cable that drops
every minute will still make a session painful.

## The adb server keeps dying on macOS

If `adb devices` comes back empty a second after `daemon started successfully`, and the server log
(`$TMPDIR/adb.$(id -u).log`) ends in `libunwind: stepWithCompactEncoding - invalid compact unwind
encoding` or `adb server killed by remote request`, the adb server is crashing in its mDNS or macOS USB
code. Turn both off, then restart it:

```sh
export ADB_MDNS=0 ADB_MDNS_AUTO_CONNECT=0 ADB_LIBUSB=1
adb kill-server; adb start-server
```

Android Studio also starts and stops its own adb server: quit it while droidclean is running.

## Wireless debugging keeps turning itself off

Android switches Wireless debugging off when the phone drops off Wi-Fi, which a locked phone in power
saving does every so often, and opens it again on a new port. Keep the screen on and unlocked, or use a
USB cable.

## An app starts slower after the cleanup

Check whether it was updated during the session (`droidclean sh "dumpsys package <pkg> | grep
lastUpdateTime"`). An updated app runs uncompiled until Android's idle-time optimisation reaches it, which
can take a day. `droidclean sh "cmd package compile -m speed-profile -f <pkg>"` compiles it now; measure
again afterwards.
