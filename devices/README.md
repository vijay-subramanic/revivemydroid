# Tested device lists

One folder per model and firmware family, named `<brand>-<model>` in lower case
(`samsung-galaxy-a10`, `xiaomi-redmi-note-8`). Each holds:

| File | What |
|---|---|
| `debloat.txt` | The list as applied, with a header saying what was tested (see the template) |
| `device.json` | Model, Android version, skin, build, and one line of notes |
| `README.md` | Optional: before/after numbers from `droidclean report`, anything odd about this phone |

Start from [`_template/`](_template/). Before opening a pull request:

1. Apply the list with `droidclean debloat`, reboot once, and check `pm list packages -d` shows every
   line still disabled. Note any that the firmware re-enabled.
2. Check the dialer can call, SMS sends, the camera opens, the keyboard types, Wi-Fi and Bluetooth
   connect, and the Play Store installs an app.
3. Comment out every line you didn't apply yourself. A list with untested lines doesn't get merged.
4. Paste the `droidclean report` table into `README.md` if you have one.
