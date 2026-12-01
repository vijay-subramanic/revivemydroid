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
